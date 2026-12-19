"""Read-only recovery and explicit resume writes, independent of the B5 pointer."""
import asyncio
from copy import deepcopy
from pathlib import Path

from sqlalchemy import delete, select

from src.database import write_transaction
from src.errors import AppError
from src.learning.activities import _hash, _owned_space_read, canonical_target, validate_target
from src.learning.resume_contracts import ResumePut
from src.lifecycle.access import require_content_access
from src.models import (
    LearningActivity,
    LearningResumeRequest,
    LearningResumeState,
    Material,
    MaterialDocument,
    MaterialParseResult,
    Practice,
    Session,
    utcnow,
)
from src.projects.service import lock_project

UNAVAILABLE_SOURCE_CODES = {"CONTENT_LIFECYCLE_CLOSED", "CONTENT_LIFECYCLE_READ_ONLY", "CONTEXT_UNAVAILABLE",
                            "RESUME_SESSION_MISMATCH", "NOT_FOUND"}


async def _locator(session, space, target, locator, *, data_dir):
    if target["kind"] == "practice":
        if locator is None:
            return None
        from src.models import PracticeInteractionConfig, PracticeWorkspace

        config = await session.get(PracticeInteractionConfig, target["practice_id"])
        workspace = await session.get(PracticeWorkspace, target["practice_id"])
        definition = config.definition if config else {}
        if (locator["kind"] != "practice" or locator["workspace_revision"] > (workspace.revision if workspace else 0)
                or locator.get("step_id") and not any(step["id"] == locator["step_id"] for step in definition.get("steps", []))
                or locator.get("file_id") and not any(file["id"] == locator["file_id"] for file in definition.get("files", []))):
            raise AppError("RESUME_SOURCE_CHANGED", "原练习步骤或文件已不可用。", 409)
        return locator
    if target["kind"] != "material":
        if locator:
            raise AppError("INPUT_INVALID", "Only reading targets accept a source locator.", 422)
        return None
    from src.materials import access, library

    material = await session.get(Material, target["material_id"])
    if not library.is_uploaded(material):
        if locator:
            from src.materials.service import read_snapshot_file

            manifest = material.manifest or {}
            entry = manifest.get(locator.get("path"))
            if (locator["kind"] != "text" or not entry or entry.get("sha256") != locator["source_sha256"]
                    or locator.get("start_line", 1) > entry.get("line_count", 0)):
                raise AppError("RESUME_SOURCE_CHANGED", "原资料文件或行位置已不可用。", 409)
            await asyncio.to_thread(read_snapshot_file, material, locator["path"])
        return locator
    document, _ = await access.require_uploaded_read(session, material, space_id=space.id)
    if locator is None:
        locator = {"kind": "source", "source_sha256": document.source_sha256}
        if document.current_parse_result_id:
            locator["parse_result_id"] = document.current_parse_result_id
    if locator["source_sha256"] != document.source_sha256:
        raise AppError("RESUME_SOURCE_CHANGED", "原资料版本已变化，请从资料库明确选择。", 409)
    await asyncio.to_thread(library.verify_original_files, Path(data_dir), document, material.manifest or {})
    if locator["kind"] == "text":
        entry = (material.manifest or {}).get(locator["path"])
        if not entry or locator.get("start_line", 1) > entry.get("line_count", 0):
            raise AppError("RESUME_SOURCE_CHANGED", "原文本文件不可用。", 409)
    result_id = locator.get("parse_result_id")
    if not result_id:
        if locator["kind"] != "source" and locator["kind"] != "text":
            raise AppError("RESUME_SOURCE_CHANGED", "缺少准确解析版本。", 409)
        return locator
    result = await session.get(MaterialParseResult, result_id)
    if (not result or result.material_id != material.id or result.source_sha256 != document.source_sha256
            or result.status not in {"ready", "partial"}):
        raise AppError("RESUME_SOURCE_CHANGED", "原解析版本不可用。", 409)
    body = await asyncio.to_thread(library.read_parse_result_file, Path(data_dir), result)
    value = body.get("document", {})
    kind = locator["kind"]
    valid = kind in {"source", "text"}
    if kind == "pdf_page":
        valid = document.media_kind == "pdf" and locator["page"] <= int(value.get("page_count", 0))
    elif kind == "docx_block":
        valid = document.media_kind == "docx" and any(
            block.get("block_id") == locator["block_id"] for block in value.get("blocks", []))
    elif kind == "pptx_slide":
        valid = document.media_kind == "pptx" and any(
            slide.get("slide") == locator["slide"] for slide in value.get("slides", []))
    elif kind == "xlsx_sheet":
        valid = document.media_kind == "xlsx" and any(
            sheet.get("name") == locator["sheet"] for sheet in value.get("sheets", []))
    if not valid:
        raise AppError("RESUME_SOURCE_CHANGED", "原文位置不在该解析版本内。", 409)
    return locator


async def _validate(session, space, target, node_target, sessions, *, strict=False):
    target, title = await validate_target(session, space, target, reference=strict)
    if node_target:
        if target["kind"] not in {"practice", "material"}:
            raise AppError("RESUME_TARGET_MISMATCH", "当前目标不能另带容器节点。", 409)
        node_target, _ = await validate_target(session, space, node_target, reference=strict)
        if target["kind"] == "practice":
            practice = await session.get(Practice, target["practice_id"])
            if practice.node_id != node_target["node_id"] or practice.node_revision_id != node_target["node_revision_id"]:
                raise AppError("RESUME_TARGET_MISMATCH", "练习不属于这个准确节点版本。", 409)
    projected = {}
    for role, position in sessions.items():
        theme = await session.get(Session, position["id"], populate_existing=True)
        if not theme or theme.space_id != space.id or theme.project_id != space.project_id:
            raise AppError("RESUME_SESSION_MISMATCH", "原讨论不属于当前 Space。", 409)
        focus = theme.current_focus or {}
        bound = await session.get(LearningActivity, theme.learning_activity_id) if theme.learning_activity_id else None
        actual = bound.canonical_target if bound else focus
        wanted = node_target if role == "node" and node_target else target
        if (role == "node" and wanted["kind"] != "node"
                or role == "practice" and target["kind"] != "practice"
                or role == "discussion" and target["kind"] not in {"material", "exploration"}):
            raise AppError("RESUME_SESSION_MISMATCH", "讨论角色与续学目标不一致。", 409)
        if role == "discussion" and target["kind"] == "exploration" and not bound:
            raise AppError("RESUME_SESSION_MISMATCH", "探索讨论缺少准确活动身份。", 409)
        keys = {"node": ("kind", "node_id", "graph_version_id", "node_revision_id"),
                "practice": ("kind", "practice_id"), "material": ("kind", "material_id"),
                "exploration": ("kind", "exploration_id")}[wanted["kind"]]
        if any(actual.get(key) != wanted.get(key) for key in keys):
            raise AppError("RESUME_SESSION_MISMATCH", "原讨论的目标或版本不匹配。", 409)
        await require_content_access(session, "session", theme)
        if strict and theme.revision != position["revision"]:
            raise AppError("VERSION_CONFLICT", "讨论已变化，请保留当前输入后刷新。", 409)
        projected[role] = {"id": theme.id, "revision": theme.revision, "status": theme.status}
    return target, node_target, title, projected


async def get_resume(session, space_id, *, data_dir):
    space = await _owned_space_read(session, space_id)
    row = await session.get(LearningResumeState, space_id, populate_existing=True)
    if row is None:
        return {"revision": 0, "target": None, "node_target": None, "locator": None, "sessions": {},
                "available": False, "reason": None, "legal_actions": []}
    value = {"revision": row.revision, "target": deepcopy(row.target), "node_target": deepcopy(row.node_target),
             "locator": deepcopy(row.locator), "sessions": deepcopy(row.sessions), "updated_at": row.updated_at}
    try:
        await _owned_space_read(session, space_id, active=True)
        _, _, title, sessions = await _validate(session, space, row.target, row.node_target, row.sessions)
        await _locator(session, space, row.target, row.locator, data_dir=data_dir)
        return {**value, "title": title, "sessions": sessions, "available": True, "reason": None,
                "legal_actions": ["open"]}
    except AppError as exc:
        return {**value, "available": False, "reason": exc.code, "legal_actions": []}


async def _set_position(session, space, target, locator, node_target, sessions):
    row = await session.get(LearningResumeState, space.id, populate_existing=True)
    if row:
        row.target, row.locator, row.node_target, row.sessions = target, locator, node_target, sessions
        row.revision += 1
        row.updated_at = utcnow()
    else:
        row = LearningResumeState(space_id=space.id, project_id=space.project_id, target=target,
                                  locator=locator, node_target=node_target, sessions=sessions, revision=1)
        session.add(row)
    await session.flush()
    return row


async def put_resume(session, space_id, payload: ResumePut, *, data_dir):
    async with write_transaction(session):
        return await _put_resume(session, space_id, payload, data_dir=data_dir)


async def _put_resume(session, space_id, payload: ResumePut, *, data_dir):
    try:
        space = await _owned_space_read(session, space_id, active=True)
        await lock_project(session, space.project_id)
        space = await _owned_space_read(session, space_id, active=True)
        digest = _hash(payload.model_dump(exclude_none=True))
        receipt = await session.scalar(select(LearningResumeRequest).where(
            LearningResumeRequest.space_id == space_id, LearningResumeRequest.request_id == payload.request_id))
        if receipt:
            if receipt.request_hash != digest:
                raise AppError("IDEMPOTENCY_CONFLICT", "同一续学请求不能改写其参数。", 409)
            result = await get_resume(session, space_id, data_dir=data_dir)
            await session.rollback()
            return {**result, "replayed": True}
        current = await session.get(LearningResumeState, space_id, populate_existing=True)
        if (current.revision if current else 0) != payload.expected_revision:
            raise AppError("RESUME_CONFLICT", "其他页面已更新续学位置，当前输入仍保留。", 409)
        sessions = payload.sessions.model_dump(exclude_none=True)
        if current and payload.node_target and not sessions:
            container = canonical_target(payload.node_target)
            if current.target == container or current.node_target == container:
                roles = {"node", "discussion"} if current.target == canonical_target(payload.target) else {"node"}
                sessions = {key: value for key, value in current.sessions.items() if key in roles}
        target, node, _title, _ = await _validate(session, space, payload.target, payload.node_target, sessions, strict=True)
        locator = await _locator(session, space, target,
                                 payload.locator.model_dump(exclude_none=True) if payload.locator else None,
                                 data_dir=data_dir)
        row = await _set_position(session, space, target, locator, node, sessions)
        session.add(LearningResumeRequest(space_id=space_id, request_id=payload.request_id,
                                         request_hash=digest, result_revision=row.revision))
        await session.flush()
        old = select(LearningResumeRequest.id).where(LearningResumeRequest.space_id == space_id).order_by(
            LearningResumeRequest.created_at.desc(), LearningResumeRequest.id.desc()).offset(256)
        await session.execute(delete(LearningResumeRequest).where(LearningResumeRequest.id.in_(old)))
        result = await get_resume(session, space_id, data_dir=data_dir)
        await session.commit()
        return result
    except BaseException:
        await session.rollback()
        raise


async def checkpoint_discussion(session, theme):
    """Caller owns the Project transaction and invokes this only for new explicit actions."""
    if not theme.learning_activity_id:
        return
    activity = await session.get(LearningActivity, theme.learning_activity_id)
    if not activity:
        raise AppError("RESUME_SESSION_MISMATCH", "讨论活动不可用。", 409)
    space = await _owned_space_read(session, theme.space_id, active=True)
    if not {"learning", "reading"}.intersection(space.capabilities):
        return
    current = await session.get(LearningResumeState, space.id, populate_existing=True)
    target = activity.canonical_target
    role = "node" if activity.kind == "node" else "practice" if activity.kind == "practice" else "discussion"
    sessions = {}
    node = None
    locator = None
    if current:
        if current.target == target:
            sessions = deepcopy(current.sessions)
            node, locator = deepcopy(current.node_target), deepcopy(current.locator)
        elif activity.kind == "node" and current.node_target == target:
            target, node, locator = current.target, current.node_target, current.locator
            sessions = deepcopy(current.sessions)
        elif activity.kind == "practice" and current.target.get("kind") == "node":
            practice = await session.get(Practice, target["practice_id"])
            if (practice.node_id == current.target.get("node_id")
                    and practice.node_revision_id == current.target.get("node_revision_id")):
                node = current.target
                sessions = {key: value for key, value in current.sessions.items() if key == "node"}
    sessions[role] = {"id": theme.id, "revision": theme.revision}
    # Existing positions may reference a closed secondary discussion. Keep only
    # this action's proven discussion if that composite can no longer be restored.
    try:
        await _validate(session, space, target, node, sessions)
    except AppError as exc:
        if exc.code not in UNAVAILABLE_SOURCE_CODES:
            raise
        locator = locator if target == activity.canonical_target else None
        target, node = activity.canonical_target, None
        sessions = {role: {"id": theme.id, "revision": theme.revision}}
        await _validate(session, space, target, node, sessions)
    if target["kind"] == "material" and locator is None:
        document = await session.get(MaterialDocument, target["material_id"])
        if document:
            locator = {"kind": "source", "source_sha256": document.source_sha256}
            if document.current_parse_result_id:
                locator["parse_result_id"] = document.current_parse_result_id
    await _set_position(session, space, target, locator, node, sessions)


async def checkpoint_practice_save(session, practice, revision, state, file_id=None):
    from src.models import PracticeInteractionConfig

    config = await session.get(PracticeInteractionConfig, practice.id)
    if file_id and not any(file["id"] == file_id for file in config.definition.get("files", [])):
        raise AppError("INPUT_INVALID", "练习续学文件不属于该定义。", 422)
    space = await _owned_space_read(session, practice.space_id, active=True)
    current = await session.get(LearningResumeState, space.id, populate_existing=True)
    target = {"kind": "practice", "practice_id": practice.id}
    sessions, node = {}, None
    if current and current.target == target:
        sessions, node = current.sessions, current.node_target
    elif (current and current.target.get("kind") == "node" and practice.node_id == current.target.get("node_id")
          and practice.node_revision_id == current.target.get("node_revision_id")):
        node = current.target
        sessions = {key: value for key, value in current.sessions.items() if key == "node"}
    locator = {"kind": "practice", "workspace_revision": revision, "step_id": state.get("active_step_id")}
    if file_id:
        locator["file_id"] = file_id
    sessions = deepcopy(sessions)
    try:
        await _validate(session, space, target, node, {})
    except AppError as exc:
        if exc.code not in UNAVAILABLE_SOURCE_CODES:
            raise
        # The newly saved Practice must itself still be valid. An obsolete
        # container cannot prevent recovery of that successful save.
        await _validate(session, space, target, None, {})
        node = None
        sessions.pop("node", None)
    for role, position in list(sessions.items()):
        try:
            await _validate(session, space, target, node, {role: position})
        except AppError as exc:
            if exc.code not in UNAVAILABLE_SOURCE_CODES:
                raise
            sessions.pop(role)
    await _set_position(session, space, target, locator, node, sessions)
