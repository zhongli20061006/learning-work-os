"""Move an existing discussion explicitly to the active revision of the same ability."""

import json

from fastapi import APIRouter, Query
from pydantic import Field, ValidationError
from sqlalchemy import select

from src.database import write_transaction
from src.dependencies import SessionDep
from src.errors import AppError
from src.learning.activities import (
    TRANSFER_ORIGIN,
    _advance,
    _find,
    _hash,
    _owned_space_read,
    _pack,
    target_focus,
    validate_activity_focus,
    validate_target,
)
from src.learning.activity_contracts import NodeTarget
from src.learning.resume import checkpoint_discussion
from src.lifecycle.access import require_content_access
from src.lifecycle.sessions import resume_session_transition
from src.models import (
    LearningActivity,
    LearningActivityCurrent,
    LearningActivityRequest,
    LearningGraph,
    LearningGraphVersion,
    LearningNodeRevision,
    Session,
)
from src.projects.service import InputModel, lock_project

router = APIRouter(tags=["learning activities"])


class DiscussionTransfer(InputModel):
    target: NodeTarget
    source_session_id: str = Field(min_length=1, max_length=36)
    expected_session_revision: int = Field(ge=1, strict=True)
    expected_source_activity_revision: int = Field(ge=1, strict=True)
    expected_activity_revision: int = Field(ge=0, strict=True)
    request_id: str = Field(min_length=1, max_length=100)


async def _destination(session, space, target):
    canonical, title = await validate_target(session, space, target, reference=True)
    version = await session.get(LearningGraphVersion, canonical["graph_version_id"])
    graph = await session.get(LearningGraph, version.graph_id)
    revision = await session.get(LearningNodeRevision, canonical["node_revision_id"])
    return canonical, title, version, revision, graph.active_version_id == version.id


async def _source(session, space, theme, target_version, target_revision):
    if (not theme or theme.space_id != space.id or theme.project_id != space.project_id
            or not theme.learning_activity_id):
        raise AppError("NOT_FOUND", "找不到这个学习空间内可继续的讨论。", 404)
    activity = await session.get(LearningActivity, theme.learning_activity_id)
    if (not activity or activity.kind != "node" or activity.space_id != space.id
            or activity.project_id != space.project_id):
        raise AppError("ACTIVITY_SESSION_MISMATCH", "原讨论没有可验证的节点活动。", 409)
    await require_content_access(session, "session", theme, action="reference")
    if theme.status not in {"active", "paused"}:
        raise AppError("SESSION_COMPLETED", "已完成的讨论仅供回看。", 409)
    canonical, _title = await validate_target(session, space, activity.canonical_target, reference=True)
    source_version = await session.get(LearningGraphVersion, canonical["graph_version_id"])
    revision = await session.get(LearningNodeRevision, canonical["node_revision_id"])
    if (source_version.graph_id != target_version.graph_id or source_version.version >= target_version.version
            or revision.node_id != target_revision.node_id or revision.competency_version != target_revision.competency_version
            or revision.objective != target_revision.objective or revision.knowledge_points != target_revision.knowledge_points):
        raise AppError("COMPETENCY_CHANGED", "只有同一节点的同一能力可以跨路线版本继续原讨论。", 409)
    await validate_activity_focus(session, theme, theme.current_focus)
    pointer = await session.get(LearningActivityCurrent, activity.id, populate_existing=True)
    if pointer is None:
        raise AppError("ACTIVITY_CONFLICT", "原活动当前讨论记录不可用。", 409)
    return activity, pointer, source_version


@router.get("/spaces/{space_id}/learning-activities/transfer")
async def list_transfer_discussions(space_id: str, session: SessionDep, target: str = Query(max_length=4000)):
    try:
        node_target = NodeTarget.model_validate(json.loads(target))
    except (ValueError, ValidationError) as exc:
        raise AppError("INPUT_INVALID", "请选择准确的新路线节点版本。", 422) from exc
    space = await _owned_space_read(session, space_id)
    canonical, _title, version, revision, active = await _destination(session, space, node_target)
    activity = await _find(session, space_id, canonical)
    pointer = await session.get(LearningActivityCurrent, activity.id) if activity else None
    result = {"target_revision": pointer.revision if pointer else 0, "discussions": []}
    if not active:
        return result
    await _owned_space_read(session, space_id, active=True)
    rows = list(await session.scalars(select(Session).join(
        LearningActivity, LearningActivity.id == Session.learning_activity_id,
    ).where(
        Session.space_id == space_id, Session.project_id == space.project_id,
        Session.status.in_(("active", "paused")), LearningActivity.space_id == space_id,
        LearningActivity.canonical_target["node_id"].as_string() == revision.node_id,
        LearningActivity.canonical_target["graph_version_id"].as_string() != version.id,
    ).order_by(Session.updated_at.desc(), Session.id).limit(50)))
    for theme in rows:
        try:
            old_activity, old_pointer, old_version = await _source(session, space, theme, version, revision)
        except AppError as exc:
            if exc.status not in {404, 409, 410}:
                raise
            continue
        result["discussions"].append({"session_id": theme.id, "title": theme.title, "revision": theme.revision,
            "status": theme.status, "source_activity_revision": old_pointer.revision,
            "source_target": old_activity.canonical_target, "source_version": old_version.version})
    return result


@router.post("/spaces/{space_id}/learning-activities/transfer")
async def transfer_discussion(space_id: str, payload: DiscussionTransfer, session: SessionDep):
    async with write_transaction(session):
        return await _transfer_discussion(space_id, payload, session)


async def _transfer_discussion(space_id: str, payload: DiscussionTransfer, session: SessionDep):
    try:
        space = await _owned_space_read(session, space_id, active=True)
        await lock_project(session, space.project_id)
        await session.refresh(space)
        await _owned_space_read(session, space_id, active=True)
        if payload.target.space_id is not None and payload.target.space_id != space_id:
            raise AppError("CONTEXT_UNAVAILABLE", "该节点不属于当前学习空间。", 409)
        digest = _hash(payload.model_dump(exclude={"target": {"space_id"}}))
        receipt = await session.scalar(select(LearningActivityRequest).where(
            LearningActivityRequest.space_id == space_id, LearningActivityRequest.operation == "transfer",
            LearningActivityRequest.request_id == payload.request_id))
        if receipt:
            if receipt.request_hash != digest:
                raise AppError("IDEMPOTENCY_CONFLICT", "同一请求标识不能用于不同的跨版本继续。", 409)
            activity = await session.get(LearningActivity, receipt.activity_id)
            await validate_target(session, space, activity.canonical_target)
            result = await _pack(session, space, activity, receipt.session_id, replayed=True)
            await session.rollback()
            return result

        canonical, title, version, revision, active = await _destination(session, space, payload.target)
        if not active:
            raise AppError("VERSION_CONFLICT", "只能将原讨论继续到当前启用的路线版本。", 409)
        theme = await session.get(Session, payload.source_session_id, populate_existing=True)
        old_activity, old_pointer, _old_version = await _source(session, space, theme, version, revision)
        if theme.revision != payload.expected_session_revision:
            raise AppError("VERSION_CONFLICT", "原讨论已变化，请重新读取后继续。", 409)
        if old_pointer.revision != payload.expected_source_activity_revision:
            raise AppError("ACTIVITY_CONFLICT", "原活动已变化，请重新读取后继续。", 409)
        activity = await _find(session, space_id, canonical)
        pointer = await session.get(LearningActivityCurrent, activity.id, populate_existing=True) if activity else None
        if (pointer.revision if pointer else 0) != payload.expected_activity_revision:
            raise AppError("ACTIVITY_CONFLICT", "新活动已变化，请重新读取后继续。", 409)
        if not activity:
            activity = LearningActivity(project_id=space.project_id, space_id=space_id, kind="node",
                                        canonical_target=canonical, activity_key=_hash(canonical), title=title[:200])
            session.add(activity)
            await session.flush()

        if theme.status == "paused":
            await resume_session_transition(session, theme, payload.expected_session_revision)
        else:
            theme.revision += 1
        # The composite FK requires releasing the old pointer before changing the binding.
        old_selection = old_pointer.current_session_id
        await _advance(session, old_pointer, None if old_selection == theme.id else old_selection,
                       payload.expected_source_activity_revision)
        theme.learning_activity_id = activity.id
        theme.current_focus = target_focus(canonical, space_id)
        await session.flush()
        if pointer:
            await _advance(session, pointer, theme.id, payload.expected_activity_revision)
        else:
            session.add(LearningActivityCurrent(activity_id=activity.id, current_session_id=theme.id, revision=1))
        session.add_all([LearningActivityRequest(space_id=space_id, operation=operation, request_id=payload.request_id,
            request_hash=digest, activity_id=identifier, session_id=theme.id)
            for operation, identifier in ((TRANSFER_ORIGIN, old_activity.id), ("transfer", activity.id))])
        await checkpoint_discussion(session, theme)
        await session.flush()
        result = await _pack(session, space, activity, theme.id)
        await session.commit()
        return result
    except BaseException:
        await session.rollback()
        raise
