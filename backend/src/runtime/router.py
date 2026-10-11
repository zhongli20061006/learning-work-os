import asyncio
import json

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from src.dependencies import SessionDep
from src.errors import AppError
from src.models import Approval, Artifact, ArtifactVersion, ExecutionRun, RunEvent
from src.runtime.queue import TERMINAL, approval_within_boundary, cancel_run, decide_approval
from src.runtime.sandbox import probe_sandbox, runtime_status
from src.serialization import serialize

router = APIRouter()


class Decision(BaseModel):
    decision: str = Field(pattern="^(accept|decline)$")


@router.get("/runtime/status")
async def status(request: Request):
    return await runtime_status(request.app.state.db, request.app.state.settings)


@router.post("/runtime/probe")
async def probe(request: Request):
    return await probe_sandbox(request.app.state.db, request.app.state.settings, verify_control_api=True)


@router.get("/runs/{run_id}")
async def get_run(run_id: str, session: SessionDep):
    run = await session.get(ExecutionRun, run_id)
    if not run:
        raise AppError("not_found", "Run was not found.", 404)
    result = serialize(run)
    result["approvals"] = []
    for approval in await session.scalars(
        select(Approval).where(Approval.run_id == run.id).order_by(Approval.created_at)
    ):
        entry = serialize(approval)
        entry["can_accept"] = approval_within_boundary(run, approval)
        result["approvals"].append(entry)
    return result


@router.post("/runs/{run_id}/cancel")
async def cancel(run_id: str, session: SessionDep):
    run = await cancel_run(session, run_id)
    await session.commit()
    return serialize(run)


@router.get("/runs/{run_id}/artifacts")
async def artifacts(run_id: str, session: SessionDep):
    if not await session.get(ExecutionRun, run_id):
        raise AppError("not_found", "Run was not found.", 404)
    items = await session.scalars(select(Artifact).where(
        Artifact.source_run_id == run_id).order_by(Artifact.created_at))
    result = []
    for artifact in items:
        value = serialize(artifact)
        version = await session.get(ArtifactVersion, artifact.current_version_id) if artifact.current_version_id else None
        value["content"] = version.content if version else None
        value["version"] = serialize(version) if version else None
        result.append(value)
    return result


@router.post("/approvals/{approval_id}/decision")
async def approval_decision(approval_id: str, body: Decision, session: SessionDep):
    approval = await decide_approval(session, approval_id, body.decision)
    await session.commit()
    return serialize(approval)


@router.get("/runs/{run_id}/events")
async def events(run_id: str, request: Request, after: int = 0):
    last_event = request.headers.get("last-event-id")
    if last_event:
        try:
            after = max(after, int(last_event))
        except ValueError as exc:
            raise AppError("invalid_cursor", "Last-Event-ID must be an integer.") from exc
    if after < 0:
        raise AppError("invalid_cursor", "Event cursor cannot be negative.")
    async with request.app.state.db.session() as session:
        if not await session.get(ExecutionRun, run_id):
            raise AppError("not_found", "Run was not found.", 404)

    async def stream():
        cursor = after
        while not await request.is_disconnected():
            async with request.app.state.db.session() as session:
                current = await session.get(ExecutionRun, run_id)
                rows = list(
                    await session.scalars(
                        select(RunEvent)
                        .where(RunEvent.run_id == run_id, RunEvent.seq > cursor)
                        .order_by(RunEvent.seq)
                    )
                )
            for event in rows:
                cursor = event.seq
                yield f"id: {cursor}\nevent: run_event\ndata: {json.dumps(serialize(event), ensure_ascii=False)}\n\n"
            if not current or current.status in TERMINAL:
                break
            yield ": heartbeat\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
