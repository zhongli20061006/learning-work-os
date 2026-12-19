import asyncio
import json

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from src.content_sharing import require_owned_project
from src.database import write_transaction
from src.dependencies import SessionDep
from src.errors import AppError
from src.lifecycle.access import require_run_access, visible_content
from src.models import Approval, Artifact, ArtifactVersion, ExecutionRun, RunEvent
from src.runtime.lifecycle import lifecycle_status, request_shutdown
from src.runtime.progress import attach_chat_progress
from src.runtime.queue import TERMINAL, approval_within_boundary, cancel_run, decide_approval
from src.runtime.sandbox import probe_sandbox, runtime_status
from src.serialization import serialize

router = APIRouter()


class Decision(BaseModel):
    decision: str = Field(pattern="^(accept|decline)$")


class ShutdownRequest(BaseModel):
    model_config = {"extra": "forbid"}


@router.get("/runtime/lifecycle")
async def lifecycle(request: Request):
    return await lifecycle_status(request.app.state.db, request.app.state.settings)


@router.post("/runtime/shutdown", status_code=202)
async def shutdown(request: Request, body: ShutdownRequest):
    return await request_shutdown(request.app.state.db, request.app.state.settings)


async def _owned_run(session, run_id: str, *, action="read"):
    run = await session.get(ExecutionRun, run_id)
    if not run:
        raise AppError("not_found", "Run was not found.", 404)
    await require_owned_project(session, run.project_id)
    if action is not None:
        await require_run_access(session, run, action=action)
    return run


@router.get("/runtime/status")
async def status(request: Request):
    return await runtime_status(request.app.state.db, request.app.state.settings)


@router.post("/runtime/probe")
async def probe(request: Request):
    return await probe_sandbox(request.app.state.db, request.app.state.settings, verify_control_api=True)


@router.get("/runs/{run_id}")
async def get_run(run_id: str, session: SessionDep):
    run = await _owned_run(session, run_id)
    result = serialize(run)
    await attach_chat_progress(session, [result])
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
    async with write_transaction(session):
        await _owned_run(session, run_id, action=None)
        run = await cancel_run(session, run_id)
    result = serialize(run)
    try:
        await require_run_access(session, run)
    except AppError as error:
        if error.code != "CONTENT_LIFECYCLE_CLOSED":
            raise
        # Cancellation remains available for legacy active runs, but it is not
        # an alternative body-reading endpoint for closed content.
        result.update(input_data={}, result={}, error=None)
    return result


@router.get("/runs/{run_id}/artifacts")
async def artifacts(run_id: str, session: SessionDep):
    await _owned_run(session, run_id)
    items = await session.scalars(select(Artifact).where(
        Artifact.source_run_id == run_id).order_by(Artifact.created_at))
    result = []
    for artifact in await visible_content(session, "artifact", items, action="share"):
        value = serialize(artifact)
        version = await session.get(ArtifactVersion, artifact.current_version_id) if artifact.current_version_id else None
        value["content"] = version.content if version else None
        value["version"] = serialize(version) if version else None
        result.append(value)
    return result


@router.post("/approvals/{approval_id}/decision")
async def approval_decision(approval_id: str, body: Decision, session: SessionDep):
    async with write_transaction(session):
        approval = await session.get(Approval, approval_id)
        if not approval:
            raise AppError("not_found", "Approval was not found.", 404)
        await _owned_run(session, approval.run_id, action="reference")
        approval = await decide_approval(session, approval_id, body.decision)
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
        session.info["data_dir"] = request.app.state.settings.data_dir
        await _owned_run(session, run_id)

    async def stream():
        cursor = after
        while not await request.is_disconnected():
            async with request.app.state.db.session() as session:
                session.info["data_dir"] = request.app.state.settings.data_dir
                current = await session.get(ExecutionRun, run_id)
                if current:
                    try:
                        await require_run_access(session, current)
                    except AppError as error:
                        if error.code == "CONTENT_LIFECYCLE_CLOSED":
                            break
                        raise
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
