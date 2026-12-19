import asyncio
import hashlib
import json
from pathlib import Path

from sqlalchemy import or_, select

from src.errors import AppError
from src.models import MemoryEntry, Project, Space
from src.runtime.processes import ServiceLock

MEMORY_EGRESS_WAIT_SECONDS = 5


class MemoryLease:
    """One OS lock per SQLite database, shared by API and Worker processes.

    Mutation takes this before its first DB read/write. Outbound body transmission
    takes it before its last revalidation and releases it as soon as the body is
    handed to the transport, before waiting for model response headers.
    """

    def __init__(self, bind):
        database = bind.url.database
        if not database or database == ":memory:":
            raise AppError("MEMORY_COORDINATION_UNAVAILABLE", "Memory egress requires a file-backed store.", 503)
        self.lock = ServiceLock(Path(database).resolve().with_suffix(".memory-egress.lock"))

    async def __aenter__(self):
        deadline = asyncio.get_running_loop().time() + MEMORY_EGRESS_WAIT_SECONDS
        while True:
            try:
                self.lock.acquire()
                return self
            except RuntimeError:
                if asyncio.get_running_loop().time() >= deadline:
                    raise AppError("MEMORY_COORDINATION_BUSY", "记忆正在撤销或发送，请稍后明确重试。", 409) from None
                await asyncio.sleep(0.01)

    def release(self):
        self.lock.release()

    async def __aexit__(self, *_):
        self.release()


def _legacy_memory_ref(entry):
    return {"memory_id": entry.id, "revision": entry.revision,
            "content_sha256": hashlib.sha256(entry.content.encode("utf-8")).hexdigest(),
            "scope": {key: getattr(entry, key) for key in (
                "layer", "project_id", "workspace_id", "user_id", "session_id", "node_id")}}


def memory_ref(entry):
    ref = _legacy_memory_ref(entry)
    ref["format_version"] = 2
    ref["scope"]["context_space_id"] = getattr(entry, "context_space_id", None)
    sources = json.dumps(getattr(entry, "source_refs", None) or [], sort_keys=True,
                         ensure_ascii=False, separators=(",", ":"))
    ref["sources_sha256"] = hashlib.sha256(sources.encode()).hexdigest()
    return ref


async def validate_memory_refs(session, references, *, project_id, session_id=None, node_id=None, space_id=None,
                               data_dir=None):
    if not isinstance(references, list):
        raise AppError("MEMORY_CONTEXT_CHANGED", "冻结记忆凭据无效，请重新提交。", 409)
    if not references:
        return
    project = await session.get(Project, project_id)
    from src.identity.service import get_default_workspace

    workspace = await get_default_workspace(session)
    space = await session.get(Space, space_id) if space_id else None
    if (not project or not workspace or project.workspace_id != workspace.id
            or space_id and (not space or space.project_id != project_id)):
        raise AppError("MEMORY_CONTEXT_CHANGED", "记忆请求作用域已失效。", 409)
    ids = [item.get("memory_id") for item in references if isinstance(item, dict)]
    rows = {item.id: item for item in await session.scalars(
        select(MemoryEntry).where(MemoryEntry.id.in_(ids)).execution_options(populate_existing=True))} if ids else {}
    for ref in references:
        entry = rows.get(ref.get("memory_id")) if isinstance(ref, dict) else None
        if (entry is None or entry.deleted or entry.status != "confirmed" or project is None
                or entry.workspace_id != project.workspace_id
                or (entry.layer == "personal" and entry.user_id != workspace.owner_user_id)
                or (entry.layer != "personal" and entry.project_id != project_id)
                or (entry.layer == "session" and entry.session_id != session_id)
                or (entry.layer == "learning" and entry.node_id != node_id)
                or (entry.context_space_id is not None and (entry.context_space_id != space_id
                    or space.status != "active" or space.lifecycle_state != "active"))):
            raise AppError("MEMORY_CONTEXT_CHANGED", "记忆已撤销、改版或作用域失效，请重新检查上下文后提交。", 409)
        version = ref.get("format_version")
        if version is None:
            valid = entry.context_space_id is None and not entry.source_refs and _legacy_memory_ref(entry) == ref
        else:
            valid = version == 2 and memory_ref(entry) == ref
        if not valid:
            raise AppError("MEMORY_CONTEXT_CHANGED", "记忆凭据格式、范围或版本已改变。", 409)
        from src.memory.sources import validate_memory_sources

        try:
            await validate_memory_sources(session, entry, data_dir=data_dir)
        except AppError as exc:
            raise AppError("MEMORY_CONTEXT_CHANGED", "记忆来源已关闭或无法核验。", 409) from exc


def strip_memory_arrays(value):
    """Legacy nested snapshots cannot smuggle identity-free memory into a request."""
    if isinstance(value, dict):
        return {key: strip_memory_arrays(item) for key, item in value.items() if key != "confirmed_memory"}
    if isinstance(value, list):
        return [strip_memory_arrays(item) for item in value]
    return value


async def validate_frozen_memory(session, resolved, *, project_id, session_id=None, node_id=None, space_id=None,
                                 data_dir=None):
    if "memory_refs" not in resolved:
        return []
    refs = resolved["memory_refs"]
    await validate_memory_refs(session, refs, project_id=project_id, session_id=session_id, node_id=node_id,
                               space_id=space_id, data_dir=data_dir)
    memories = resolved.get("confirmed_memory", [])
    if (not isinstance(memories, list) or len(memories) != len(refs)
            or any(not isinstance(item, dict) or item.get("memory_id") != ref["memory_id"]
                   or item.get("revision") != ref["revision"]
                   or hashlib.sha256(str(item.get("content", "")).encode()).hexdigest() != ref["content_sha256"]
                   for item, ref in zip(memories, refs, strict=True))):
        raise AppError("MEMORY_CONTEXT_CHANGED", "冻结记忆正文与版本不一致。", 409)
    return memories


async def confirmed_for_project(session, project_id: str, *, session_id: str | None = None,
                                node_id: str | None = None, data_dir=None) -> list[MemoryEntry]:
    """Personal/project memories are shared by scope; narrower layers require an exact focus."""
    query = select(MemoryEntry).where(MemoryEntry.deleted.is_(False), MemoryEntry.status == "confirmed").where(
        or_(MemoryEntry.layer == "personal", MemoryEntry.project_id == project_id)
    )
    # B6-A defines scope and revocation, but does not activate a RAG selector.
    # Legacy full-list consumers must never acquire newly scoped topic entries.
    query = query.where(MemoryEntry.context_space_id.is_(None))
    from src.identity.service import get_default_workspace

    workspace = await get_default_workspace(session)
    if workspace is None:
        return []
    query = query.where(MemoryEntry.workspace_id == workspace.id,
                        or_(MemoryEntry.layer != "personal", MemoryEntry.user_id == workspace.owner_user_id))
    if session_id is None:
        query = query.where(MemoryEntry.layer != "session")
    else:
        query = query.where(or_(MemoryEntry.layer != "session", MemoryEntry.session_id == session_id))
    if node_id is None:
        query = query.where(MemoryEntry.layer != "learning")
    else:
        query = query.where(or_(MemoryEntry.layer != "learning", MemoryEntry.node_id == node_id))
    rows = await session.scalars(query.order_by(MemoryEntry.created_at))
    from src.memory.sources import validate_memory_sources

    available = []
    for row in rows:
        try:
            await validate_memory_sources(session, row, data_dir=data_dir)
        except AppError:
            continue
        available.append(row)
    return available
