"""Append-only Store metadata and bounded, target-bound audit pagination."""

import base64
import binascii
import json
from copy import deepcopy

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.sqlite import insert

from src.errors import AppError
from src.memory.sources import content_hash
from src.models import MemoryAuditEvent, new_id
from src.runtime.queue import add_event
from src.serialization import serialize

SCOPE_FIELDS = ("layer", "project_id", "workspace_id", "user_id", "session_id", "node_id", "context_space_id")


async def _record_consumption(session, run, snapshot, action):
    from src.identity.service import get_default_workspace

    refs = snapshot.resolved_context["memory_refs"]
    if not refs:
        return
    workspace = await get_default_workspace(session)
    for ref in refs:
        statement = insert(MemoryAuditEvent).values(
            id=new_id(), workspace_id=workspace.id, actor_user_id=workspace.owner_user_id,
            project_id=run.project_id, memory_id=ref["memory_id"], operation="retrieval",
            action=action, request_id=f"{run.id}:{ref['memory_id']}", to_revision=ref["revision"],
            content_sha256=ref["content_sha256"], scope=ref["scope"], source_refs=[],
        ).on_conflict_do_nothing(index_elements=["workspace_id", "operation", "request_id", "action"])
        await session.execute(statement)


async def record_retrieval(session, run, snapshot):
    await add_event(session, run.id, "memory_retrieval", snapshot.resolved_context["memory_coverage"])
    await _record_consumption(session, run, snapshot, "validated")


async def record_outbound_retrieval(session, run_id):
    from src.models import ContextSnapshot, ExecutionRun

    run = await session.get(ExecutionRun, run_id)
    snapshot = await session.get(ContextSnapshot, run.context_snapshot_id) if run and run.context_snapshot_id else None
    if snapshot and "memory_coverage" in snapshot.resolved_context:
        await _record_consumption(session, run, snapshot, "outbound_started")


def append_event(session, row, *, workspace, operation, request_id, action, from_revision=None,
                 entry_id=None, reason=None, previous_hash=None):
    is_entry = hasattr(row, "candidate_id")
    session.add(MemoryAuditEvent(
        workspace_id=workspace.id, actor_user_id=workspace.owner_user_id,
        project_id=row.project_id, candidate_id=row.candidate_id if is_entry else row.id,
        memory_id=row.id if is_entry else entry_id, operation=operation, action=action, request_id=request_id,
        from_revision=from_revision, to_revision=row.revision,
        content_sha256=previous_hash or content_hash(row.content),
        scope={key: getattr(row, key) for key in SCOPE_FIELDS},
        source_refs=deepcopy(row.source_refs or []), reason=reason,
    ))


async def audit_page(session, entry, *, limit=30, cursor=None):
    query = select(MemoryAuditEvent).where(
        MemoryAuditEvent.workspace_id == entry.workspace_id,
        or_(MemoryAuditEvent.memory_id == entry.id, MemoryAuditEvent.candidate_id == entry.candidate_id),
    )
    if cursor:
        try:
            value = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
            if (set(value) != {"memory_id", "created_at", "id"} or value["memory_id"] != entry.id
                    or not all(isinstance(value[key], str) for key in value)):
                raise ValueError("scope")
        except (ValueError, TypeError, binascii.Error, UnicodeError) as exc:
            raise AppError("INPUT_INVALID", "审计游标无效或不属于该记忆。", 422) from exc
        query = query.where(or_(MemoryAuditEvent.created_at < value["created_at"], and_(
            MemoryAuditEvent.created_at == value["created_at"], MemoryAuditEvent.id < value["id"])))
    rows = list(await session.scalars(query.order_by(MemoryAuditEvent.created_at.desc(), MemoryAuditEvent.id.desc()).limit(limit + 1)))
    next_cursor = None
    if len(rows) > limit:
        last = rows[limit - 1]
        next_cursor = base64.urlsafe_b64encode(json.dumps({"memory_id": entry.id,
            "created_at": last.created_at, "id": last.id}, separators=(",", ":")).encode()).decode().rstrip("=")
    return {"items": [serialize(row) for row in rows[:limit]], "next_cursor": next_cursor}
