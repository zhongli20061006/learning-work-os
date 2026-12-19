"""Object lifecycle access rules; ownership remains with the domain caller."""

from typing import Literal

from sqlalchemy import select

from src.errors import AppError
from src.models import (
    Assessment,
    ContentLifecycle,
    ContextSnapshot,
    ExecutionRun,
    Material,
    Proposal,
    Task,
    UsageRecord,
)
from src.projects.service import lock_project
from src.serialization import serialize

Access = Literal["read", "write", "reference", "share"]
MATERIAL_RUN_BODY_KINDS = frozenset({"explain", "material_parse", "exercise_generate"})


class MaterialRunBodyClosed(AppError):
    """The Run may be listed in history, but its body must stay closed."""

    def __init__(self):
        super().__init__("CONTENT_LIFECYCLE_CLOSED", "原资料已关闭，仅保留运行索引和用量。", 410)


async def _require_handoff_read(session, snapshot):
    if snapshot and (snapshot.resolved_context or {}).get("learning_handoff"):
        from src.learning.handoffs import validate_adopted_context

        try:
            await validate_adopted_context(session, snapshot, data_dir=session.info.get("data_dir"))
        except AppError as exc:
            raise AppError("CONTENT_LIFECYCLE_CLOSED", "交接来源不可用，派生正文已隐藏。", 410) from exc


async def is_automatic_chat_answer(session, artifact) -> bool:
    """Recognize only retained server-created answers, never unfinished Work delivery."""
    if (artifact.creator_kind != "agent" or artifact.creator_user_id is not None
            or artifact.visibility != "run_only" or artifact.kind != "answer"
            or artifact.task_id is not None or not artifact.source_run_id or not artifact.session_id):
        return False
    source = await session.get(ExecutionRun, artifact.source_run_id)
    return bool(source and source.kind == "chat" and source.status == "succeeded"
                and source.task_id is None and source.project_id == artifact.project_id
                and source.session_id == artifact.session_id)


async def content_state(session, kind: str, identifier: str) -> str:
    state = await session.scalar(select(ContentLifecycle.state).where(
        ContentLifecycle.kind == kind, ContentLifecycle.content_id == identifier,
    ))
    return state or "active"


async def require_lifecycle_access(session, kind: str, identifier: str, *, action: Access = "read"):
    state = await content_state(session, kind, identifier)
    if (kind == "material" and state == "deleted") or (kind == "session" and state == "redacted"):
        raise AppError("CONTENT_LIFECYCLE_CLOSED", "此内容正文已不可见；来源及生命周期审计仍保留。", 410)
    if action in {"write", "reference"} and state != "active":
        raise AppError("CONTENT_LIFECYCLE_READ_ONLY", "此内容仅保留历史，不能修改或用于新的业务动作。", 409)
    if action == "share" and state != "active" and not (kind == "session" and state == "archived"):
        raise AppError("CONTENT_LIFECYCLE_CLOSED", "此内容已撤回当前共享可见性，历史审计仍保留。", 410)


async def _require_material_run_body(session, run, snapshot=None):
    if run.kind not in MATERIAL_RUN_BODY_KINDS:
        return
    from src.agents.dependencies import run_material_ids

    for material_id in await run_material_ids(session, run, snapshot):
        if await content_state(session, "material", material_id) == "deleted":
            raise MaterialRunBodyClosed()


async def _content_sources(session, kind: str, item, *, verify_handoff=False):
    """Resolve persisted Origin fields and frozen Evidence, never caller text."""
    source_sessions = {getattr(item, "session_id", None)}
    evidence_sources = []
    if kind == "task" and item.proposal_id:
        proposal = await session.get(Proposal, item.proposal_id)
        if proposal:
            proposal_sessions, proposal_evidence = await _content_sources(session, "proposal", proposal,
                                                                          verify_handoff=verify_handoff)
            source_sessions.update(proposal_sessions)
            evidence_sources.extend(proposal_evidence)
    source_run_id = getattr(item, "source_run_id", None)
    source_run = await session.get(ExecutionRun, source_run_id) if source_run_id else None
    source_runs = [source_run] if source_run else []
    if kind == "proposal":
        # Proposal has no source_run FK. handle_model writes this exact ORM ID
        # after validating model fields; only that server-owned result link is
        # authoritative, never arbitrary model text or request payload.
        source_runs.extend(await session.scalars(select(ExecutionRun).where(
            ExecutionRun.project_id == item.project_id, ExecutionRun.kind == "proposal",
            ExecutionRun.result["proposal_id"].as_string() == item.id,
        )))
    snapshot_ids = {getattr(item, "context_snapshot_id", None)}
    for run in source_runs:
        if verify_handoff and kind == "artifact":
            await _require_material_run_body(session, run)
        source_sessions.add(run.session_id)
        snapshot_ids.add(run.context_snapshot_id)
    for snapshot_id in snapshot_ids - {None}:
        snapshot = await session.get(ContextSnapshot, snapshot_id)
        if not snapshot:
            continue
        if verify_handoff:
            await _require_handoff_read(session, snapshot)
        source_sessions.add(snapshot.session_id)
        for reference in snapshot.evidence_refs:
            evidence = await session.get(Assessment, reference["assessment_id"])
            if evidence:
                evidence_sources.append(evidence)
    return source_sessions - {None}, evidence_sources


async def content_source_sessions(session, kind: str, item, *, _seen=None):
    """Use the same Origin resolution for access and active dependency checks."""
    seen = _seen if _seen is not None else set()
    key = (kind, item.id)
    if key in seen:
        return set()
    seen.add(key)
    source_sessions, evidence_sources = await _content_sources(session, kind, item)
    for evidence in evidence_sources:
        source_sessions.update(await content_source_sessions(session, "evidence", evidence, _seen=seen))
    return source_sessions


async def require_content_access(session, kind: str, item, *, action: Access = "read", _seen=None):
    if action == "write" and getattr(item, "project_id", None):
        await lock_project(session, item.project_id)
        await session.refresh(item)
    await require_lifecycle_access(session, kind, item.id, action=action)
    if kind == "session" and action == "write" and item.status == "completed":
        raise AppError("SESSION_COMPLETED", "Completed sessions remain read-only.", 409)
    seen = _seen if _seen is not None else set()
    key = (kind, item.id, action)
    if key in seen:
        return
    seen.add(key)
    if kind == "task" and item.proposal_id and action in {"write", "reference"}:
        from src.content_sharing import require_owned_space

        delivery = await require_owned_space(session, item.space_id, active=True)
        if delivery.project_id != item.project_id or "work" not in delivery.capabilities:
            raise AppError("CONTEXT_UNAVAILABLE", "任务交付空间当前不可用。", 409)
        proposal = await session.get(Proposal, item.proposal_id)
        if proposal and proposal.material_id:
            await require_lifecycle_access(session, "material", proposal.material_id, action="reference")
    if kind == "mastery_proposal":
        assessment = await session.get(Assessment, item.assessment_id)
        if assessment:
            await require_content_access(session, "evidence", assessment, action=action, _seen=seen)
    source_sessions, evidence_sources = await _content_sources(session, kind, item, verify_handoff=True)
    for source_session in source_sessions - {None}:
        # Origin is not the new object's active Context. An archived Origin
        # must not disable an independently confirmed Task or Evidence.
        await require_lifecycle_access(session, "session", source_session, action="read")
    for evidence in evidence_sources:
        # A withdrawn reference retains history; a redacted source body must
        # also disappear from results derived from its immutable snapshot.
        await require_content_access(session, "evidence", evidence, action="read", _seen=seen)


async def visible_content(session, kind: str, items, *, action: Access = "read"):
    result = []
    for item in items:
        try:
            await require_content_access(session, kind, item, action=action)
        except AppError as error:
            if error.code not in {"CONTENT_LIFECYCLE_CLOSED", "CONTENT_LIFECYCLE_READ_ONLY"}:
                raise
        else:
            result.append(item)
    return result


async def require_run_access(session, run, *, action: Access = "read"):
    from src.agents.dependencies import run_material_ids

    snapshot = await session.get(ContextSnapshot, run.context_snapshot_id) if run.context_snapshot_id else None
    if action == "read":
        await _require_handoff_read(session, snapshot)
    identifiers = {run.session_id, snapshot.session_id if snapshot else None} - {None}
    for identifier in identifiers:
        await require_lifecycle_access(session, "session", identifier, action=action)
    if run.task_id:
        task = await session.get(Task, run.task_id)
        if task:
            await require_content_access(session, "task", task, action=action)
    if action in {"write", "reference"}:
        for material_id in await run_material_ids(session, run, snapshot):
            material = await session.get(Material, material_id)
            if material is None:
                raise AppError("REFERENCE_UNAVAILABLE", "A frozen material source is unavailable.", 409)
            await require_lifecycle_access(session, "material", material_id, action="reference")
    if snapshot:
        for reference in snapshot.evidence_refs:
            evidence = await session.get(Assessment, reference["assessment_id"])
            if evidence:
                await require_content_access(session, "evidence", evidence,
                                             action="reference" if action in {"write", "reference"} else "read")
    if action in {"read", "share"}:
        await _require_material_run_body(session, run, snapshot)


async def visible_runs(session, items):
    result = []
    for item in items:
        try:
            await require_run_access(session, item)
        except AppError as error:
            if error.code != "CONTENT_LIFECYCLE_CLOSED":
                raise
        else:
            result.append(item)
    return result


async def public_snapshot(session, snapshot):
    """Hide closed source bodies in a response copy, keeping the stored snapshot."""
    value = serialize(snapshot)
    references = []
    for reference in snapshot.evidence_refs:
        evidence = await session.get(Assessment, reference["assessment_id"])
        hidden = evidence is None
        if evidence:
            try:
                await require_content_access(session, "evidence", evidence)
            except AppError as error:
                if error.code != "CONTENT_LIFECYCLE_CLOSED":
                    raise
                hidden = True
        references.append({**{key: field for key, field in reference.items() if key != "findings"}, "body_hidden": True}
                          if hidden else dict(reference))
    value["evidence_refs"] = references
    resolved = value.get("resolved_context")
    if isinstance(resolved, dict) and ("learning_handoff" in resolved or "learning_handoff_source" in resolved):
        resolved = {key: field for key, field in resolved.items()
                    if key not in {"learning_handoff", "learning_handoff_source"}}
        value["resolved_context"] = resolved
    if isinstance(resolved, dict) and "memory_coverage" in resolved:
        resolved = {key: field for key, field in resolved.items()
                    if key not in {"confirmed_memory", "memory_refs"}}
        value["resolved_context"] = resolved
    if isinstance(resolved, dict) and ("source_references" in resolved or "page_image_attachment" in resolved):
        from src.materials.references import hidden_material_ids, public_references

        hidden_materials: set[str] = set()
        for material_id in hidden_material_ids(resolved):
            material = await session.get(Material, material_id)
            if material is None:
                hidden_materials.add(material_id)
                continue
            try:
                await require_content_access(session, "material", material)
            except AppError as error:
                if error.code != "CONTENT_LIFECYCLE_CLOSED":
                    raise
                hidden_materials.add(material_id)
        value["resolved_context"] = {
            **resolved,
            "source_references": public_references(resolved, hidden=hidden_materials),
        }
        resolved = value["resolved_context"]
    if isinstance(resolved, dict) and isinstance(resolved.get("page_image_attachment"), dict):
        attachment = dict(resolved["page_image_attachment"])
        material_id = str(attachment.get("material_id") or "")
        hidden_img = not material_id
        if material_id:
            material = await session.get(Material, material_id)
            if material is None:
                hidden_img = True
            else:
                try:
                    await require_content_access(session, "material", material)
                except AppError as error:
                    if error.code != "CONTENT_LIFECYCLE_CLOSED":
                        raise
                    hidden_img = True
        attachment["hidden"] = hidden_img
        value["resolved_context"] = {**resolved, "page_image_attachment": attachment}
    return value


async def _page_image_delivery_status(session, run_id: str | None) -> str:
    run = await session.get(ExecutionRun, run_id) if run_id else None
    if not run:
        return "unknown"
    usage = await session.scalar(select(UsageRecord).where(UsageRecord.request_id == f"run:{run_id}"))
    if usage and (usage.status == "settled" or (usage.response_payload or {}).get("id")):
        return "sent"
    if run.status in {"queued", "running", "awaiting_approval"}:
        return "pending"
    if (usage and usage.status in {"reserved", "unknown_usage"}) or run.status == "succeeded":
        return "unknown"
    return "not_sent"


async def public_message(session, message, *, context=None):
    value = serialize(message)
    if context is None:
        snapshot = await session.get(ContextSnapshot, message.context_snapshot_id)
        context = await public_snapshot(session, snapshot) if snapshot else None
    value["context_snapshot"] = context
    value["source_references"] = ((context or {}).get("resolved_context") or {}).get("source_references", [])
    page_image = ((context or {}).get("resolved_context") or {}).get("page_image_attachment")
    if page_image is not None and message.role == "user":
        value["page_image"] = {**page_image, "delivery_status": await _page_image_delivery_status(session, message.run_id)}
    if message.role == "user":
        coverage = ((context or {}).get("resolved_context") or {}).get("memory_coverage")
        if coverage is not None:
            value["memory_coverage"] = coverage
    if message.role == "assistant":
        snapshot = await session.get(ContextSnapshot, message.context_snapshot_id)
        try:
            await _require_handoff_read(session, snapshot)
        except AppError:
            value.update(content="[交接来源已不可用，此回答仅保留历史索引。]", body_hidden=True,
                         future_context={"available": False, "reason": "CONTENT_LIFECYCLE_CLOSED"})
            return value
        resolved = snapshot.resolved_context if snapshot else {}
        dependencies = (resolved or {}).get("source_dependencies") or {}
        reason = None if dependencies.get("version") == 1 else "DEPENDENCIES_UNVERIFIABLE"
        if reason is None:
            from src.agents.dependencies import snapshot_material_ids
            from src.memory.service import validate_memory_refs

            try:
                for identifier in snapshot_material_ids(snapshot):
                    await require_lifecycle_access(session, "material", identifier, action="reference")
                    if not await session.get(Material, identifier):
                        raise AppError("REFERENCE_UNAVAILABLE", "Source is unavailable.", 409)
                for reference in dependencies.get("memory_refs", []):
                    scope = reference.get("scope") or {}
                    await validate_memory_refs(session, [reference], project_id=snapshot.project_id,
                        session_id=scope.get("session_id"), node_id=scope.get("node_id"), space_id=snapshot.space_id)
            except AppError as error:
                reason = error.code
        value["future_context"] = {"available": reason is None, "reason": reason}
    if message.role == "assistant" and context and any(ref.get("body_hidden") for ref in context["evidence_refs"]):
        value.update(content="[来源正文已隐藏，此回答仅保留历史索引。]", body_hidden=True)
    return value
