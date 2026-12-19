"""Revoke frozen context before the first outbound request-body byte is yielded."""

import json

import httpx

from src.database import write_transaction
from src.errors import AppError
from src.lifecycle.access import require_run_access
from src.memory.service import MemoryLease, validate_frozen_memory
from src.models import ContextSnapshot, ExecutionRun
from src.runtime.queue import add_event


async def validate_outbound_context(db, run_id, *, data_dir=None):
    async with db.session() as session:
        run = await session.get(ExecutionRun, run_id)
        if run is None or run.cancel_requested or run.status not in {"running", "awaiting_approval"}:
            raise AppError("run_unavailable", "Model calls require an active, uncancelled run.", 409)
        await require_run_access(session, run, action="reference")
        snapshot = await session.get(ContextSnapshot, run.context_snapshot_id) if run.context_snapshot_id else None
        if run.context_snapshot_id and snapshot is None:
            raise AppError("CONTEXT_UNAVAILABLE", "The frozen context is unavailable.", 409)
        if snapshot:
            await validate_frozen_memory(
                session, snapshot.resolved_context or {}, project_id=run.project_id,
                session_id=run.session_id, node_id=(snapshot.focus or {}).get("node_id"), space_id=snapshot.space_id,
                data_dir=data_dir,
            )
            if (snapshot.resolved_context or {}).get("source_dependencies", {}).get("version") == 1:
                from src.agents.dependencies import validate_outbound_snapshot_sources

                await validate_outbound_snapshot_sources(session, snapshot, data_dir=data_dir)


class OutboundBody(httpx.AsyncByteStream):
    """Lease ends after body send, also on construction/send cancellation or failure.

    HTTPX consumes this stream while transmitting the body, then requests the next
    chunk. The finally releases the OS lock before it waits for response headers.
    No SQLite transaction is held while the transport sends bytes.
    """

    def __init__(self, db, run_id, request_id, payload, *, data_dir=None):
        self.db, self.run_id, self.request_id = db, run_id, request_id
        self.data_dir = data_dir
        self.body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.lease = MemoryLease(db.engine)
        self.started = False

    async def __aenter__(self):
        await self.lease.__aenter__()
        try:
            await validate_outbound_context(self.db, self.run_id, data_dir=self.data_dir)
        except BaseException:
            self.lease.release()
            raise
        return self

    async def __aiter__(self):
        try:
            # Audit contains only identity/order, never memory or request text.
            async with self.db.session() as session:
                async with write_transaction(session):
                    run = await session.get(ExecutionRun, self.run_id)
                    if run is None or run.cancel_requested or run.status not in {"running", "awaiting_approval"}:
                        raise AppError("run_unavailable", "Model calls require an active, uncancelled run.", 409)
                    from src.memory.audit import record_outbound_retrieval

                    await record_outbound_retrieval(session, self.run_id)
                    await add_event(session, self.run_id, "context_egress_started", {"request_id": self.request_id})
            self.started = True
            yield self.body
        finally:
            self.lease.release()

    async def aclose(self):
        self.lease.release()

    async def __aexit__(self, *_):
        await self.aclose()
