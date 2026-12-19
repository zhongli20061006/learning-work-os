"""Resolve explicit B7 source selections at the owning domains."""

import json
from typing import Literal

from pydantic import Field, model_validator
from sqlalchemy import or_, select

from src.agents.dependencies import validate_snapshot_sources
from src.errors import AppError
from src.learning.activities import TRANSFER_ORIGIN, canonical_target, validate_target
from src.learning.activity_contracts import NodeTarget
from src.learning.handoff_contracts import Identity
from src.lifecycle.access import public_message, require_content_access
from src.models import (
    Assessment,
    ContextSnapshot,
    LearningActivity,
    LearningActivityRequest,
    LearningGraph,
    LearningGraphVersion,
    LearningNodeRevision,
    Message,
    Practice,
    PracticeAttempt,
    PracticeInteractionConfig,
    PracticeStepCheck,
    PracticeWorkspace,
    Session,
)
from src.practices.interaction_contracts import Definition
from src.practices.service import require_attempt_access, require_practice
from src.projects.service import InputModel
from src.security import redact_secrets, redact_text

MAX_SOURCE_BYTES = 48_000


class HandoffSource(InputModel):
    kind: Literal["message", "note", "attempt", "step_check", "assessment", "file"]
    id: Identity
    file_id: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def file_identity(self):
        if (self.kind == "file") != (self.file_id is not None):
            raise ValueError("Exactly file sources require a file identity.")
        return self

    @property
    def key(self):
        return f"file:{self.id}:{self.file_id}" if self.file_id else f"{self.kind}:{self.id}"


class HandoffSelection(InputModel):
    target: NodeTarget
    source_session_id: Identity
    expected_source_revision: int = Field(ge=1)
    sources: list[HandoffSource] = Field(min_length=1, max_length=120)

    @model_validator(mode="after")
    def unique_sources(self):
        if len({source.key for source in self.sources}) != len(self.sources):
            raise ValueError("Each source may appear only once.")
        if sum(source.kind == "message" for source in self.sources) > 100:
            raise ValueError("Select at most 100 messages.")
        return self


class HandoffGenerate(HandoffSelection):
    preview_token: str = Field(pattern=r"^[0-9a-f]{64}$")
    request_id: str = Field(min_length=1, max_length=100)


def unavailable():
    return AppError("HANDOFF_SOURCE_CHANGED", "所选交接来源已变更、不可引用或不属于原讨论。", 409)


async def active_target(db, space, target):
    canonical, title = await validate_target(db, space, target, reference=True)
    version = await db.get(LearningGraphVersion, canonical["graph_version_id"])
    graph = await db.get(LearningGraph, version.graph_id, populate_existing=True)
    if graph.active_version_id != version.id:
        raise AppError("HANDOFF_TARGET_CHANGED", "请切回当前已启用的新目标并重新预览交接。", 409)
    node = await db.get(LearningNodeRevision, canonical["node_revision_id"])
    return canonical, title, node


async def source_discussion(db, space, identifier, *, origin=None):
    theme = await db.get(Session, identifier, populate_existing=True)
    if not theme or theme.project_id != space.project_id or theme.space_id != space.id or not theme.learning_activity_id:
        raise unavailable()
    activity = await db.get(LearningActivity, theme.learning_activity_id)
    if not activity or activity.space_id != space.id or activity.project_id != space.project_id:
        raise unavailable()
    await require_content_access(db, "session", theme, action="reference")
    current = canonical_target(activity.canonical_target)
    if origin and origin != current:
        previous = await db.scalars(select(LearningActivity.canonical_target).join(
            LearningActivityRequest, LearningActivityRequest.activity_id == LearningActivity.id).where(
                LearningActivityRequest.space_id == space.id, LearningActivityRequest.session_id == theme.id,
                LearningActivityRequest.operation == TRANSFER_ORIGIN, LearningActivity.space_id == space.id,
                LearningActivity.project_id == space.project_id))
        if origin not in [canonical_target(target) for target in previous]:
            raise unavailable()
    target = origin or current
    await validate_target(db, space, target, reference=True)
    return theme, target


async def node_goal(db, target, fallback):
    if target["kind"] == "node":
        row = await db.get(LearningNodeRevision, target["node_revision_id"])
        return row.objective
    return fallback


def _row(ref, label, text, *, version=None):
    result = {"ref": ref.model_dump(exclude_none=True), "source_id": ref.key, "label": redact_text(label)}
    result["text"] = redact_text(text) if isinstance(text, str) else json.dumps(redact_secrets(text), ensure_ascii=False)
    if version is not None:
        result["version"] = version
    return result


def _practice_matches(practice, space, target):
    return (practice.project_id == space.project_id and practice.space_id == space.id
            and ((target["kind"] == "node" and (practice.node_id, practice.node_revision_id)
                  == (target["node_id"], target["node_revision_id"]))
                 or (target["kind"] == "practice" and practice.id == target["practice_id"])))


def _assessment_matches(row, space, theme, target):
    return (row.project_id == space.project_id and row.confirmed_by_user
            and (row.session_id == theme.id or (target["kind"] == "node"
                 and (row.node_id, row.node_revision_id) == (target["node_id"], target["node_revision_id"]))))


async def resolve_source(db, space, theme, target, ref, *, data_dir):
    if ref.kind == "message":
        message = await db.get(Message, ref.id, populate_existing=True)
        if not message or message.session_id != theme.id or message.role not in {"assistant", "user"}:
            raise unavailable()
        public = await public_message(db, message)
        if public.get("body_hidden"):
            raise unavailable()
        if message.role == "assistant":
            snapshot = await db.get(ContextSnapshot, message.context_snapshot_id)
            # A later handoff must use original evidence instead of distilling a previous handoff.
            if not snapshot or (snapshot.resolved_context or {}).get("learning_handoff"):
                raise unavailable()
            await validate_snapshot_sources(db, snapshot, data_dir=data_dir)
        return _row(ref, f"{'用户' if message.role == 'user' else '导师'}消息 · {message.seq}", public["content"])
    if ref.kind in {"note", "assessment"}:
        row = await db.get(Assessment, ref.id, populate_existing=True)
        if not row or not _assessment_matches(row, space, theme, target):
            raise unavailable()
        await require_content_access(db, "evidence", row, action="reference")
        if row.context_snapshot_id:
            snapshot = await db.get(ContextSnapshot, row.context_snapshot_id)
            if snapshot and (snapshot.resolved_context or {}).get("learning_handoff"):
                raise unavailable()
            await validate_snapshot_sources(db, snapshot, data_dir=data_dir)
        if ref.kind == "note":
            note = row.findings.get("notes")
            if row.kind != "self_report" or not isinstance(note, str) or not note.strip():
                raise unavailable()
            return _row(ref, "学习笔记 · " + row.created_at, note, version=row.confirmation_revision)
        if row.kind not in {"practice_test", "tutor_evaluation"}:
            raise unavailable()
        fields = ("summary", "strengths", "improvements", "next_steps", "limitations", "feedback", "passed")
        return _row(ref, "已确认评阅 · " + row.created_at,
                    {key: row.findings[key] for key in fields if key in row.findings}, version=row.confirmation_revision)
    if ref.kind == "attempt":
        attempt = await db.get(PracticeAttempt, ref.id, populate_existing=True)
        if not attempt or attempt.status not in {"succeeded", "failed", "cancelled", "interrupted"}:
            raise unavailable()
        practice = await require_practice(db, attempt.practice_id, active=True)
        if not _practice_matches(practice, space, target) and (attempt.session_id != theme.id or practice.space_id != space.id):
            raise unavailable()
        await require_attempt_access(db, attempt, practice, action="reference")
        return _row(ref, f"练习提交 · {practice.title}", {"title": practice.title, "status": attempt.status,
                    "exit_code": attempt.exit_code})
    check = await db.get(PracticeStepCheck, ref.id) if ref.kind == "step_check" else None
    if ref.kind == "step_check" and not check:
        raise unavailable()
    practice = await require_practice(db, check.practice_id if check else ref.id, active=True)
    if not _practice_matches(practice, space, target):
        raise unavailable()
    config = await db.get(PracticeInteractionConfig, practice.id)
    if config is None:
        raise unavailable()
    definition = Definition.model_validate(config.definition)
    if check:
        step = next((step for step in definition.steps if step.id == check.step_id), None)
        if step is None:
            raise unavailable()
        return _row(ref, f"步骤检查 · {practice.title} · {check.step_id}", {"step": step.prompt,
            "passed": check.feedback.get("passed"), "feedback": check.feedback.get("message"),
            "workspace_revision": check.workspace_revision})
    file = next((file for file in definition.files if file.id == ref.file_id), None)
    workspace = await db.get(PracticeWorkspace, practice.id, populate_existing=True)
    content = (workspace.state.get("files") or {}).get(ref.file_id) if workspace else None
    if not file or not isinstance(content, str):
        raise unavailable()
    return _row(ref, f"已保存文件 · {practice.title} · {file.path}", content, version=workspace.revision)


async def list_sources(db, space, theme, target, *, data_dir):
    practice_condition = Practice.node_revision_id == target["node_revision_id"] if target["kind"] == "node" else (
        Practice.id == target.get("practice_id"))
    practices = list(await db.scalars(select(Practice).where(Practice.space_id == space.id,
        Practice.project_id == space.project_id, practice_condition).order_by(Practice.updated_at.desc(), Practice.id).limit(20)))
    practice_ids = [row.id for row in practices]
    messages = list(await db.scalars(select(Message.id).where(Message.session_id == theme.id,
        Message.role.in_(("user", "assistant"))).order_by(Message.seq.desc()).limit(100)))
    evidence_condition = Assessment.node_revision_id == target.get("node_revision_id") if target["kind"] == "node" else (
        Assessment.session_id == theme.id)
    evidence = await db.scalars(select(Assessment).where(Assessment.project_id == space.project_id,
        Assessment.confirmed_by_user.is_(True), or_(Assessment.session_id == theme.id, evidence_condition))
        .order_by(Assessment.created_at.desc(), Assessment.id).limit(30))
    attempts = await db.scalars(select(PracticeAttempt.id).where(or_(PracticeAttempt.session_id == theme.id,
        PracticeAttempt.practice_id.in_(practice_ids))).order_by(PracticeAttempt.created_at.desc(), PracticeAttempt.id).limit(25))
    checks = await db.scalars(select(PracticeStepCheck.id).where(PracticeStepCheck.practice_id.in_(practice_ids))
        .order_by(PracticeStepCheck.created_at.desc(), PracticeStepCheck.id).limit(25))
    refs = [HandoffSource(kind="message", id=identifier) for identifier in reversed(messages)]
    refs += [HandoffSource(kind="note" if row.kind == "self_report" else "assessment", id=row.id) for row in evidence]
    refs += [HandoffSource(kind="attempt", id=identifier) for identifier in attempts]
    refs += [HandoffSource(kind="step_check", id=identifier) for identifier in checks]
    for practice in practices:
        workspace = await db.get(PracticeWorkspace, practice.id)
        if workspace:
            refs.extend(HandoffSource(kind="file", id=practice.id, file_id=file_id)
                        for file_id in (workspace.state.get("files") or {}))
    result = []
    for ref in refs:
        try:
            row = await resolve_source(db, space, theme, target, ref, data_dir=data_dir)
        except AppError:
            continue
        result.append({key: row[key] for key in ("ref", "source_id", "label")})
    return result
