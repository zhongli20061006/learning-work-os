"""Validate provenance in its own scope; never expose a source body to consumers."""

import hashlib
from contextvars import ContextVar

from src.content_sharing import require_owned_project, require_owned_space
from src.errors import AppError
from src.identity.service import get_default_workspace
from src.lifecycle.access import require_content_access
from src.models import ContextSnapshot, Message, Session

_validating = ContextVar("memory_source_validation", default=frozenset())


def content_hash(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


async def _message(session, theme, identifier, *, data_dir=None):
    project = await require_owned_project(session, theme.project_id, active=True)
    space = await require_owned_space(session, theme.space_id, active=True)
    if space.project_id != project.id:
        raise AppError("MEMORY_SOURCE_UNAVAILABLE", "记忆来源归属无法核验。", 409)
    await require_content_access(session, "session", theme, action="reference")
    message = await session.get(Message, identifier)
    if not message or message.session_id != theme.id or message.role not in {"user", "assistant"}:
        raise AppError("MEMORY_SOURCE_UNAVAILABLE", "请选择当前讨论中可读的来源消息。", 409)
    snapshot = await session.get(ContextSnapshot, message.context_snapshot_id)
    if not snapshot or snapshot.project_id != project.id or snapshot.session_id != theme.id or snapshot.space_id != space.id:
        raise AppError("MEMORY_SOURCE_UNAVAILABLE", "记忆来源快照归属无法核验。", 409)
    from src.agents.dependencies import snapshot_material_ids, validate_snapshot_sources
    from src.lifecycle.access import require_lifecycle_access
    from src.models import Material

    if message.role == "assistant":
        await validate_snapshot_sources(session, snapshot, data_dir=data_dir)
    material_ids = sorted(snapshot_material_ids(snapshot))
    for material_id in material_ids:
        material = await session.get(Material, material_id)
        if not material or material.project_id != project.id:
            raise AppError("MEMORY_SOURCE_UNAVAILABLE", "记忆的资料来源不可用。", 409)
        await require_lifecycle_access(session, "material", material_id, action="reference")
    return message, snapshot, material_ids


async def build_message_source(session, theme, message_id, content, *, data_dir=None):
    if message_id is None:
        return []
    message, snapshot, material_ids = await _message(session, theme, message_id, data_dir=data_dir)
    start = message.content.find(content)
    if start < 0:
        raise AppError("MEMORY_SOURCE_SELECTION_INVALID", "记忆内容须为所选消息的原文；独立记录请明确取消消息来源。", 422)
    return [{"kind": "message", "schema_version": 1, "project_id": theme.project_id,
             "space_id": theme.space_id, "session_id": theme.id, "message_id": message.id,
             "message_role": message.role, "context_snapshot_id": snapshot.id,
             "activity_id": theme.learning_activity_id, "message_sha256": content_hash(message.content),
             "selection_start": start, "selection_end": start + len(content),
             "selection_sha256": content_hash(content), "material_ids": material_ids}]


async def require_sources(session, references, *, data_dir=None):
    if not isinstance(references, list) or len(references) > 8:
        raise AppError("MEMORY_SOURCE_UNAVAILABLE", "记忆来源格式不可核验。", 409)
    for ref in references:
        if not isinstance(ref, dict) or ref.get("kind") != "message" or ref.get("schema_version") != 1:
            raise AppError("MEMORY_SOURCE_UNAVAILABLE", "记忆来源版本不可核验。", 409)
        theme = await session.get(Session, ref.get("session_id")) if ref.get("session_id") else None
        if (not theme or theme.project_id != ref.get("project_id") or theme.space_id != ref.get("space_id")
                or theme.learning_activity_id != ref.get("activity_id")):
            raise AppError("MEMORY_SOURCE_UNAVAILABLE", "记忆来源身份已改变。", 409)
        message, snapshot, material_ids = await _message(session, theme, ref.get("message_id"), data_dir=data_dir)
        start, end = ref.get("selection_start"), ref.get("selection_end")
        if (message.role != ref.get("message_role") or snapshot.id != ref.get("context_snapshot_id")
                or content_hash(message.content) != ref.get("message_sha256")
                or type(start) is not int or type(end) is not int or not 0 <= start < end <= len(message.content)
                or content_hash(message.content[start:end]) != ref.get("selection_sha256")
                or material_ids != ref.get("material_ids")):
            raise AppError("MEMORY_SOURCE_UNAVAILABLE", "记忆来源正文或范围已改变。", 409)


async def validate_memory_sources(session, entry, *, data_dir=None):
    references = entry.source_refs or []
    if not references:
        return
    workspace = await get_default_workspace(session)
    if not workspace or entry.workspace_id != workspace.id:
        raise AppError("MEMORY_SOURCE_UNAVAILABLE", "记忆来源不可跨用户工作区读取。", 409)
    seen = _validating.get()
    marker = (type(entry).__name__, entry.id)
    if marker in seen or len(seen) >= 32:
        raise AppError("MEMORY_SOURCE_UNAVAILABLE", "记忆来源链循环或超过核验上限。", 409)
    token = _validating.set(seen | {marker})
    try:
        await require_sources(session, references, data_dir=data_dir)
    finally:
        _validating.reset(token)
