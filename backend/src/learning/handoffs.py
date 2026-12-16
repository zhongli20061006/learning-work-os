"""Build, generate and adopt a bounded Learning handoff with checkable sources."""

import json

from fastapi import APIRouter, Query, Request
from pydantic import ValidationError
from sqlalchemy import select

from src.agents.registry import resolve_agent
from src.database import write_transaction
from src.dependencies import SessionDep
from src.errors import AppError
from src.learning.activities import _hash, _owned_space_read, canonical_target, target_focus, validate_target
from src.learning.activity_contracts import NodeTarget
from src.learning.handoff_contracts import HandoffSections
from src.learning.handoff_sources import (
    MAX_SOURCE_BYTES,
    HandoffGenerate,
    HandoffSelection,
    active_target,
    list_sources,
    node_goal,
    resolve_source,
    source_discussion,
    unavailable,
)
from src.models import ContextSnapshot, ExecutionRun, LearningHandoffAdoption, LearningNodeRevision, Session
from src.practices.service import existing_request
from src.projects.service import lock_project
from src.runtime.queue import create_run
from src.security import redact_secrets, redact_text

router = APIRouter(tags=["learning handoff"])
HANDOFF_KIND = "learning_handoff"


def source_metadata(snapshot):
    return (snapshot.resolved_context or {}).get("learning_handoff_source") if snapshot else None


async def _preview(db, space, selection, *, data_dir, require_latest=True, check_revision=True, origin=None):
    if require_latest:
        target, _, node = await active_target(db, space, selection.target)
    else:
        target, _ = await validate_target(db, space, selection.target, reference=True)
        node = await db.get(LearningNodeRevision, target["node_revision_id"])
    theme, old = await source_discussion(db, space, selection.source_session_id, origin=origin)
    if check_revision and theme.revision != selection.expected_source_revision:
        raise unavailable()
    if old["kind"] == "node" and old["node_id"] == target["node_id"]:
        old_node = await db.get(LearningNodeRevision, old["node_revision_id"])
        if (old_node.competency_version == node.competency_version
                and old_node.objective == node.objective and old_node.knowledge_points == node.knowledge_points):
            raise AppError("HANDOFF_SAME_COMPETENCY", "这是同一能力，请使用继续原讨论。", 409)
    rows = [await resolve_source(db, space, theme, old, ref, data_dir=data_dir) for ref in selection.sources]
    value = {"old_goal": redact_text(await node_goal(db, old, theme.title)),
             "new_goal": redact_text(node.objective),
             "sources": [{key: value for key, value in row.items() if key != "version"} for row in rows]}
    if len(json.dumps(value, ensure_ascii=False).encode("utf-8")) > MAX_SOURCE_BYTES:
        raise AppError("HANDOFF_SOURCE_LIMIT", "交接来源超过 48,000 字节。请减少本次所选内容。", 422)
    token = _hash([space.id, theme.id, old, target, value, [row.get("version") for row in rows]])
    return {**value, "preview_token": token, "source_target": old}


def provider_payload(preview):
    data = {key: preview[key] for key in ("old_goal", "new_goal", "sources")}
    return {"input": [{"role": "user", "content": json.dumps(data, ensure_ascii=False)}],
            "reasoning": {"effort": "low"}, "max_output_tokens": 4096}


async def validated_preview(db, snapshot, *, data_dir, require_latest=False):
    saved = source_metadata(snapshot)
    if not snapshot or not saved or saved.get("version") != 1 or not snapshot.space_id:
        raise unavailable()
    space = await _owned_space_read(db, snapshot.space_id, active=True)
    selection = HandoffSelection.model_validate(saved["selection"])
    if (snapshot.project_id != space.project_id or snapshot.session_id != selection.source_session_id
            or canonical_target(snapshot.focus) != canonical_target(selection.target)):
        raise unavailable()
    preview = await _preview(db, space, selection, data_dir=data_dir, require_latest=require_latest,
                             check_revision=False, origin=saved.get("source_target"))
    if preview["preview_token"] != saved["preview_token"]:
        raise unavailable()
    return preview


def checked_sections(value, preview, *, model_output):
    refs = {row["source_id"] for row in preview["sources"]}
    try:
        sections = HandoffSections.model_validate(redact_secrets(value)).model_dump()
        if any(not set(row["source_refs"]) <= refs for rows in sections.values() for row in rows):
            raise ValueError("Unknown source reference")
        if len(json.dumps(sections, ensure_ascii=False).encode("utf-8")) > 12_000:
            raise ValueError("Summary exceeds its byte limit")
        return sections
    except (ValidationError, ValueError) as exc:
        raise AppError("MODEL_OUTPUT_INVALID" if model_output else "HANDOFF_SUMMARY_INVALID",
                       "交接小结需要有效原始出处并符合长度限制。", 502 if model_output else 422) from exc


@router.get("/spaces/{space_id}/learning-handoffs/sources")
async def handoff_sources(space_id: str, session: SessionDep, request: Request,
                          target: str = Query(max_length=4000), source_session_id: str | None = Query(default=None, max_length=36)):
    try:
        destination = NodeTarget.model_validate_json(target)
    except ValidationError as exc:
        raise AppError("INPUT_INVALID", "交接目标须为准确的学习节点。", 422) from exc
    space = await _owned_space_read(session, space_id, active=True)
    canonical, title, _node = await active_target(session, space, destination)
    sessions = []
    identifiers = list(await session.scalars(select(Session.id).where(Session.space_id == space.id,
        Session.project_id == space.project_id, Session.learning_activity_id.is_not(None))
        .order_by(Session.updated_at.desc(), Session.id).limit(100)))
    if source_session_id and source_session_id not in identifiers:
        identifiers.append(source_session_id)
    for identifier in identifiers:
        try:
            theme, _ = await source_discussion(session, space, identifier)
        except AppError:
            continue
        sessions.append({"id": theme.id, "title": redact_text(theme.title), "revision": theme.revision,
                         "status": theme.status})
    rows = []
    if source_session_id:
        theme, source = await source_discussion(session, space, source_session_id)
        rows = await list_sources(session, space, theme, source, data_dir=request.app.state.settings.data_dir)
    saved = await session.scalars(select(ExecutionRun).join(ContextSnapshot,
        ContextSnapshot.id == ExecutionRun.context_snapshot_id).outerjoin(LearningHandoffAdoption,
        LearningHandoffAdoption.run_id == ExecutionRun.id).where(
            ExecutionRun.project_id == space.project_id, ExecutionRun.kind == HANDOFF_KIND,
            ContextSnapshot.space_id == space.id, LearningHandoffAdoption.run_id.is_(None),
            ContextSnapshot.focus["graph_version_id"].as_string() == canonical["graph_version_id"],
            ContextSnapshot.focus["node_id"].as_string() == canonical["node_id"],
            ContextSnapshot.focus["node_revision_id"].as_string() == canonical["node_revision_id"],
        ).order_by(ExecutionRun.created_at.desc(), ExecutionRun.id).limit(20))
    handoffs = []
    for run in saved:
        try:
            await source_discussion(session, space, run.session_id)
        except AppError:
            continue
        handoffs.append({"id": run.id, "status": run.status, "created_at": run.created_at})
    return {"sessions": sessions, "target_title": redact_text(title), "sources": rows, "handoffs": handoffs}


@router.post("/spaces/{space_id}/learning-handoffs/preview")
async def preview_handoff(space_id: str, payload: HandoffSelection, session: SessionDep, request: Request):
    space = await _owned_space_read(session, space_id, active=True)
    return await _preview(session, space, payload, data_dir=request.app.state.settings.data_dir)


@router.post("/spaces/{space_id}/learning-handoffs", status_code=201)
async def generate_handoff(space_id: str, payload: HandoffGenerate, session: SessionDep, request: Request):
    async with write_transaction(session):
        return await _generate_handoff(space_id, payload, session, request)


async def _generate_handoff(space_id: str, payload: HandoffGenerate, session: SessionDep, request: Request):
    from src.model_gateway.service import preflight_budget

    space = await _owned_space_read(session, space_id, active=True)
    await lock_project(session, space.project_id)
    space = await _owned_space_read(session, space_id, active=True)
    data_dir = request.app.state.settings.data_dir
    signature = {"space_id": space.id, "digest": _hash(payload.model_dump(exclude={"request_id"}, exclude_none=True))}
    run = await existing_request(session, space.project_id, HANDOFF_KIND, payload.request_id, signature)
    if run:
        return {"id": run.id, "status": run.status}
    preview = await _preview(session, space, payload, data_dir=data_dir)
    if preview["preview_token"] != payload.preview_token:
        raise unavailable()
    budget = await preflight_budget(session, HANDOFF_KIND, provider_payload(preview))
    if not budget["allowed"]:
        raise AppError("HANDOFF_BUDGET", "本次交接超过当前模型用量上限。请缩小来源范围。", 409)
    selection = payload.model_dump(exclude={"preview_token", "request_id"}, exclude_none=True)
    snapshot = ContextSnapshot(project_id=space.project_id, space_id=space.id, session_id=payload.source_session_id,
        scope="session", focus=target_focus(canonical_target(payload.target), space.id), evidence_refs=[], source=HANDOFF_KIND,
        resolved_context={"learning_handoff_source": {"version": 1, "selection": selection,
            "preview_token": payload.preview_token, "source_target": preview["source_target"]},
            "source_dependencies": {"version": 1, "material_ids": [],
            "memory_refs": [], "snapshot_ids": []}, "memory_refs": []})
    session.add(snapshot)
    await session.flush()
    agent = await resolve_agent(session, "tutor")
    run = await create_run(session, space.project_id, HANDOFF_KIND, {"request_id": payload.request_id, "request": signature},
                           session_id=payload.source_session_id, context_snapshot_id=snapshot.id, agent_definition_id=agent.id)
    await session.commit()
    return {"id": run.id, "status": run.status}


async def _run_in_space(db, space, run_id):
    run = await db.get(ExecutionRun, run_id, populate_existing=True)
    snapshot = await db.get(ContextSnapshot, run.context_snapshot_id) if run and run.context_snapshot_id else None
    if not run or run.kind != HANDOFF_KIND or run.project_id != space.project_id or not snapshot or snapshot.space_id != space.id:
        raise AppError("NOT_FOUND", "未找到这个空间的交接。", 404)
    return run, snapshot


@router.get("/spaces/{space_id}/learning-handoffs/{run_id}")
async def read_handoff(space_id: str, run_id: str, session: SessionDep, request: Request):
    space = await _owned_space_read(session, space_id)
    run, snapshot = await _run_in_space(session, space, run_id)
    preview = await validated_preview(session, snapshot, data_dir=request.app.state.settings.data_dir)
    adopted = await session.get(LearningHandoffAdoption, run.id)
    response = {"id": run.id, "status": run.status, "error": redact_text(run.error) if run.error else None,
                **{key: preview[key] for key in ("old_goal", "new_goal", "sources")}}
    if adopted:
        response["adopted_session_id"] = adopted.session_id
    if run.status == "succeeded":
        response["sections"] = checked_sections(run.result.get("sections"), preview, model_output=True)
    return response


async def adopt_handoff(db, space, theme, canonical, selection, *, data_dir):
    run, snapshot = await _run_in_space(db, space, selection.run_id)
    if run.status != "succeeded" or canonical_target(snapshot.focus) != canonical:
        raise AppError("HANDOFF_TARGET_CHANGED", "交接未完成或目标版本已变化。", 409)
    if await db.get(LearningHandoffAdoption, run.id):
        raise AppError("HANDOFF_ALREADY_ADOPTED", "该小结已用于开启一个新讨论。", 409)
    preview = await validated_preview(db, snapshot, data_dir=data_dir, require_latest=True)
    checked_sections(run.result.get("sections"), preview, model_output=True)
    sections = checked_sections(selection.sections.model_dump(), preview, model_output=False)
    db.add(LearningHandoffAdoption(run_id=run.id, session_id=theme.id, sections=sections))
    await db.flush()


async def adopted_context(db, theme, space, *, data_dir):
    if theme is None or space is None:
        return None
    adopted = await db.scalar(select(LearningHandoffAdoption).where(LearningHandoffAdoption.session_id == theme.id))
    if not adopted:
        return None
    run, snapshot = await _run_in_space(db, space, adopted.run_id)
    if run.status != "succeeded":
        raise unavailable()
    preview = await validated_preview(db, snapshot, data_dir=data_dir)
    return {"run_id": run.id, "old_goal": preview["old_goal"], "new_goal": preview["new_goal"],
            "sections": checked_sections(adopted.sections, preview, model_output=False)}


async def validate_adopted_context(db, snapshot, *, data_dir):
    stored = (snapshot.resolved_context or {}).get("learning_handoff")
    if stored is None:
        return None
    theme = await db.get(Session, snapshot.session_id) if snapshot.session_id else None
    space = await _owned_space_read(db, snapshot.space_id, active=True)
    current = await adopted_context(db, theme, space, data_dir=data_dir)
    if not current or stored != {"run_id": current["run_id"], "sha256": _hash(current)}:
        raise unavailable()
    return current
