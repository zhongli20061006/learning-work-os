import asyncio
from pathlib import Path

from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError

from src.errors import AppError
from src.lifecycle.access import require_content_access, require_lifecycle_access
from src.materials import parse_state
from src.models import (
    Approval,
    ExecutionRun,
    PracticeAttempt,
    Project,
    RunEvent,
    Session,
    Task,
    new_id,
)
from src.security import redact_secrets

ACTIVE_WORKER_STATUSES = frozenset({"running", "awaiting_approval"})
TERMINAL = {"succeeded", "failed", "cancelled", "interrupted", "awaiting_review"}


async def require_publishable_run(
    session,
    run_id: str,
    worker,
    *,
    statuses: frozenset[str] = frozenset({"running"}),
) -> ExecutionRun:
    """Re-verify inside the caller's write transaction that this Run is still owned and uncancelled."""
    current = await session.get(ExecutionRun, run_id, populate_existing=True)
    if current is None or current.cancel_requested or current.status in TERMINAL:
        raise asyncio.CancelledError()
    worker_id = getattr(worker, "id", None)
    if worker_id is not None:
        if current.worker_id != worker_id or current.status not in statuses:
            raise asyncio.CancelledError()
    return current
KINDS = {"chat", "roadmap", "hint", "explain", "proposal", "exercise", "exercise_generate", "coding",
         "graph_generate", "mastery_assess", "navigator", "node_practice_generate", "practice_review",
         "practice_assist", "material_parse", "learning_handoff"}


async def add_event(session, run_id: str, event_type: str, payload: dict | None = None) -> RunEvent:
    seq = (
        select(func.coalesce(func.max(RunEvent.seq), 0) + 1)
        .where(RunEvent.run_id == run_id)
        .scalar_subquery()
    )
    event_id = new_id()
    await session.execute(
        insert(RunEvent).values(
            id=event_id,
            run_id=run_id,
            seq=seq,
            type=event_type,
            payload=redact_secrets(payload or {}),
        )
    )
    return await session.get(RunEvent, event_id)


async def create_run(
    session,
    project_id: str,
    kind: str,
    input_data: dict,
    task_id: str | None = None,
    permission_level: int = 0,
    session_id: str | None = None,
    context_snapshot_id: str | None = None,
    agent_definition_id: str | None = None,
) -> ExecutionRun:
    if kind not in KINDS or permission_level not in {0, 1}:
        raise AppError("invalid_run", "Unsupported run kind or permission level.")
    if not await session.get(Project, project_id):
        raise AppError("not_found", "Project was not found.", 404)
    if session_id:
        bound_session = await session.get(Session, session_id)
        if not bound_session or bound_session.project_id != project_id:
            raise AppError("context_unavailable", "Session does not belong to this project.", 404)
        await require_lifecycle_access(session, "session", session_id, action="reference")
        if kind in {"chat", "practice_assist"}:
            active = await session.scalar(select(ExecutionRun.id).where(
                ExecutionRun.session_id == session_id, ExecutionRun.kind.in_({"chat", "practice_assist"}),
                ExecutionRun.status.in_({"queued", "running", "awaiting_approval", "awaiting_review"})))
            if active:
                raise AppError("session_busy", "此讨论已有待处理请求，请等待完成或明确取消。", 409)
    if kind == "coding" and permission_level == 1:
        active_writer = await session.scalar(
            select(ExecutionRun).where(
                ExecutionRun.project_id == project_id,
                ExecutionRun.kind == "coding",
                ExecutionRun.permission_level == 1,
                ExecutionRun.status.in_(["queued", "running", "awaiting_approval", "awaiting_review"]),
            )
        )
        if active_writer:
            raise AppError(
                "project_busy", "This project already has a write run pending execution or review.", 409
            )
    if task_id:
        task = await session.get(Task, task_id)
        if not task or task.project_id != project_id:
            raise AppError("not_found", "Task was not found in this project.", 404)
        await require_content_access(session, "task", task, action="reference")
        active = await session.scalar(
            select(ExecutionRun).where(
                ExecutionRun.task_id == task_id,
                ExecutionRun.status.in_(["queued", "running", "awaiting_approval", "awaiting_review"]),
            )
        )
        if active:
            raise AppError("task_busy", "This task already has an active run.", 409)
    run = ExecutionRun(
        project_id=project_id,
        task_id=task_id,
        session_id=session_id,
        context_snapshot_id=context_snapshot_id,
        agent_definition_id=agent_definition_id,
        kind=kind,
        input_data=input_data,
        permission_level=permission_level,
    )
    session.add(run)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(
            "project_busy", "The project already has a write run pending execution or review.", 409
        ) from exc
    await add_event(session, run.id, "queued", {"kind": kind})
    return run


async def cancel_run(session, run_id: str) -> ExecutionRun:
    run = await session.get(ExecutionRun, run_id, populate_existing=True)
    if not run:
        raise AppError("not_found", "Run was not found.", 404)
    if run.status in TERMINAL - {"awaiting_review"}:
        return run
    run.cancel_requested = True
    stage = None
    if run.status in {"queued", "awaiting_approval", "awaiting_review"}:
        run.status = "cancelled"
        run.worker_id = None
        for approval in await session.scalars(
            select(Approval).where(Approval.run_id == run.id, Approval.status == "pending")
        ):
            approval.status = "expired"
        if run.input_data.get("attempt_id"):
            attempt = await session.get(PracticeAttempt, run.input_data["attempt_id"])
            if attempt:
                attempt.status = "cancelled"
        if run.kind == "material_parse":
            stage = await parse_state.settle(session, run, "cancelled", reason="cancel_requested")
        if run.task_id:
            task = await session.get(Task, run.task_id)
            if task:
                task.status = "planned"
    await add_event(session, run.id, "cancel_requested",
                    {"status": run.status, **({"material_stage": stage} if stage else {})})
    return run


async def finish_run_related(session, run, status):
    """Keep task, attempt and approval outcomes with their Run when it stops."""
    if run.task_id:
        task = await session.get(Task, run.task_id)
        if task:
            task.status = "planned" if status in {"failed", "cancelled", "interrupted"} else status
    if run.input_data.get("attempt_id"):
        attempt = await session.get(PracticeAttempt, run.input_data["attempt_id"])
        if attempt:
            attempt.status = status
    if run.kind == "material_parse":
        # The document stage is only moved by the Run that still owns it.
        reason = ("Worker restarted during parse." if status == "interrupted"
                  else getattr(run, "error", None))
        await parse_state.settle(session, run, status, reason=reason)
    for approval in await session.scalars(
        select(Approval).where(Approval.run_id == run.id, Approval.status == "pending")
    ):
        approval.status = "expired"


def _inside(root: str | None, path: str) -> bool:
    if not root:
        return False
    base = Path(root).resolve()
    target = Path(path)
    if not target.is_absolute():
        target = base / target
    return target.resolve().is_relative_to(base)


def approval_within_boundary(run: ExecutionRun, approval: Approval) -> bool:
    payload = approval.payload
    if run.permission_level == 0:
        return False
    if approval.kind == "command":
        # A command escalation bypasses sandbox enforcement. Never grant it.
        return False
    if approval.kind == "fileChange":
        paths = payload.get("paths") or payload.get("grantRoot")
        if isinstance(paths, str):
            paths = [paths]
        return bool(paths) and all(_inside(run.workspace_path, path) for path in paths)
    if approval.kind == "permissions":
        permissions = payload.get("permissions", {})
        if not isinstance(permissions, dict) or set(permissions) - {"network", "fileSystem"}:
            return False
        network = permissions.get("network")
        network_granted = False
        if network is not None:
            if not isinstance(network, dict) or set(network) != {"enabled"}:
                return False
            if network["enabled"] is True:
                network_granted = (run.input_data or {}).get("network_enabled") is True
                if not network_granted:
                    return False
            elif network["enabled"] is not False:
                return False
        filesystem = permissions.get("fileSystem") or {}
        if not isinstance(filesystem, dict) or set(filesystem) - {
            "read",
            "write",
            "entries",
            "globScanMaxDepth",
        }:
            return False
        paths = []
        for key in ("read", "write"):
            values = filesystem.get(key) or []
            if not isinstance(values, list) or not all(
                isinstance(path, str) and Path(path).is_absolute() for path in values
            ):
                return False
            paths.extend(values)
        entries = filesystem.get("entries") or []
        if not isinstance(entries, list):
            return False
        for entry in entries:
            if (
                not isinstance(entry, dict)
                or set(entry) != {"access", "path"}
                or entry["access"] not in {"read", "write", "deny"}
            ):
                return False
            path = entry["path"]
            if (
                not isinstance(path, dict)
                or set(path) != {"type", "path"}
                or path["type"] != "path"
                or not isinstance(path["path"], str)
                or not Path(path["path"]).is_absolute()
            ):
                return False
            paths.append(path["path"])
        return (bool(paths) or network_granted) and all(_inside(run.workspace_path, path) for path in paths)
    return False


async def decide_approval(session, approval_id: str, decision: str) -> Approval:
    if decision not in {"accept", "decline"}:
        raise AppError("invalid_decision", "Decision must be accept or decline.")
    approval = await session.get(Approval, approval_id, populate_existing=True)
    if not approval:
        raise AppError("not_found", "Approval was not found.", 404)
    run = await session.get(ExecutionRun, approval.run_id, populate_existing=True)
    if approval.status != "pending" or not run or run.status != "awaiting_approval" or run.cancel_requested:
        raise AppError("approval_expired", "Approval is no longer pending for an active run.", 409)
    if decision == "accept" and not approval_within_boundary(run, approval):
        raise AppError(
            "approval_boundary",
            "This request exceeds the approved workspace boundary or network policy; it cannot be granted.",
            403,
        )
    approval.status = "decided"
    approval.decision = decision
    await add_event(session, run.id, "approval_decided", {"approval_id": approval.id, "decision": decision})
    return approval


events = add_event
