"""Trusted source identities shared by lifecycle checks and model input."""

import asyncio
import hashlib
import json

from sqlalchemy import select

from src.errors import AppError
from src.models import ContextSnapshot, ExecutionRun, Material, Message, Proposal, Task


def content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def snapshot_material_ids(snapshot, *, focus=None) -> set[str]:
    """Read only explicit server-owned source fields, never arbitrary model JSON."""
    if snapshot is None:
        return set()
    if isinstance(snapshot, ContextSnapshot):
        focus = snapshot.focus
        value = snapshot.resolved_context or {}
    else:
        value = snapshot
        focus = focus or value.get("focus") or {}
    identifiers = set()
    if (focus.get("kind") or focus.get("type")) == "material" and focus.get("material_id"):
        identifiers.add(str(focus["material_id"]))
    material = value.get("material") or {}
    if isinstance(material, dict) and material.get("id"):
        identifiers.add(str(material["id"]))
    for reference in value.get("source_references") or []:
        if isinstance(reference, dict) and reference.get("material_id"):
            identifiers.add(str(reference["material_id"]))
    page_image = value.get("page_image_attachment") or {}
    if isinstance(page_image, dict) and page_image.get("material_id"):
        identifiers.add(str(page_image["material_id"]))
    dependencies = value.get("source_dependencies") or {}
    if isinstance(dependencies, dict) and dependencies.get("version") == 1:
        identifiers.update(str(identifier) for identifier in dependencies.get("material_ids", []) if identifier)
    conversation = value.get("conversation_context") or {}
    if isinstance(conversation, dict) and conversation.get("version") == 1:
        identifiers.update(str(identifier) for identifier in conversation.get("material_ids", []) if identifier)
    return identifiers


async def run_material_ids(session, run, snapshot=None) -> set[str]:
    if snapshot is None and run.context_snapshot_id:
        snapshot = await session.get(ContextSnapshot, run.context_snapshot_id)
    identifiers = snapshot_material_ids(snapshot)
    if run.kind in {"explain", "exercise_generate", "proposal", "material_parse"}:
        identifier = (run.input_data or {}).get("material_id")
        if identifier:
            identifiers.add(str(identifier))
    if run.task_id:
        task = await session.get(Task, run.task_id)
        proposal = await session.get(Proposal, task.proposal_id) if task and task.proposal_id else None
        if proposal and proposal.material_id:
            identifiers.add(proposal.material_id)
    return identifiers


async def material_active_runs(session, material_id, workspace_id) -> list[dict]:
    from src.models import Project

    rows = await session.scalars(select(ExecutionRun).join(Project).where(
        Project.workspace_id == workspace_id,
        ExecutionRun.status.in_({"queued", "running", "awaiting_approval", "awaiting_review"}),
    ).order_by(ExecutionRun.id))
    return [{"run_id": run.id, "kind": run.kind, "status": run.status}
            for run in rows if material_id in await run_material_ids(session, run)]


async def _validate_direct_sources(session, snapshot, *, data_dir, cache):
    from src.lifecycle.access import require_lifecycle_access
    from src.materials.references import revalidate_frozen_source_references
    from src.memory.service import validate_frozen_memory, validate_memory_refs
    from src.models import Assessment

    resolved = snapshot.resolved_context or {}
    dependencies = resolved.get("source_dependencies") or {}
    if dependencies.get("version") != 1:
        raise AppError("DEPENDENCIES_UNVERIFIABLE", "Historical source coverage is unavailable.", 409)
    if resolved.get("learning_handoff") or resolved.get("learning_handoff_source"):
        from src.learning.handoffs import validate_adopted_context, validated_preview

        if resolved.get("learning_handoff_source"):
            await validated_preview(session, snapshot, data_dir=data_dir, require_latest=True)
        else:
            await validate_adopted_context(session, snapshot, data_dir=data_dir)
    if resolved.get("confirmed_memory") and "memory_refs" not in resolved:
        raise AppError("DEPENDENCIES_UNVERIFIABLE", "Historical memory identity is unavailable.", 409)
    nested = list(resolved.values())
    while nested:
        value = nested.pop()
        if isinstance(value, dict):
            if value.get("confirmed_memory"):
                raise AppError("DEPENDENCIES_UNVERIFIABLE", "Nested historical memory identity is unavailable.", 409)
            nested.extend(value.values())
        elif isinstance(value, list):
            nested.extend(value)
    focus = snapshot.focus or {}
    await validate_frozen_memory(session, resolved, project_id=snapshot.project_id,
                                 session_id=snapshot.session_id, node_id=focus.get("node_id"), space_id=snapshot.space_id,
                                 data_dir=data_dir)
    if any(reference not in dependencies.get("memory_refs", []) for reference in resolved.get("memory_refs", [])):
        raise AppError("DEPENDENCIES_UNVERIFIABLE", "Historical memory coverage is incomplete.", 409)
    for material_id in snapshot_material_ids(snapshot):
        if material_id in cache["materials"]:
            continue
        material = await session.get(Material, material_id)
        if material is None or material.project_id != snapshot.project_id:
            raise AppError("REFERENCE_UNAVAILABLE", "A historical source is unavailable.", 409)
        await require_lifecycle_access(session, "material", material_id, action="reference")
        cache["materials"].add(material_id)
    references = resolved.get("source_references") or []
    if references:
        await revalidate_frozen_source_references(
            session, project_id=snapshot.project_id, space_id=snapshot.space_id,
            references=references, data_dir=data_dir,
        )
    if resolved.get("page_image_attachment"):
        from src.materials.page_images import validate_page_image_attachment

        await validate_page_image_attachment(session, snapshot, data_dir=data_dir)
    material_value = resolved.get("material") or {}
    if material_value.get("id") and material_value.get("path"):
        from src.materials.service import read_snapshot_file

        material = await session.get(Material, material_value["id"])
        entry = (material.manifest or {}).get(material_value["path"]) if material else None
        if not entry or entry.get("sha256") != material_value.get("sha256"):
            raise AppError("REFERENCE_CHANGED", "A historical material version changed.", 409)
        await asyncio.to_thread(read_snapshot_file, material, material_value["path"])
    for reference in dependencies.get("memory_refs", []):
        key = json.dumps(reference, sort_keys=True)
        if key in cache["memories"]:
            continue
        scope = reference.get("scope") or {}
        await validate_memory_refs(session, [reference], project_id=snapshot.project_id,
                                   session_id=scope.get("session_id"), node_id=scope.get("node_id"), space_id=snapshot.space_id,
                                   data_dir=data_dir)
        cache["memories"].add(key)
    for reference in snapshot.evidence_refs or []:
        evidence = await session.get(Assessment, reference.get("assessment_id"))
        if (evidence is None or not evidence.confirmed_by_user
                or evidence.confirmation_revision != reference.get("confirmation_revision")):
            raise AppError("CONTEXT_UNAVAILABLE", "Historical evidence changed.", 409)
        await require_lifecycle_access(session, "evidence", evidence.id, action="reference")


def _validation_cache():
    return {"snapshots": set(), "errors": {}, "materials": set(), "memories": set()}


async def validate_outbound_snapshot_sources(session, snapshot, *, data_dir=None):
    """Current legacy memory is stripped; historical derived sources stay strict."""
    from src.memory.service import strip_memory_arrays, validate_frozen_memory

    resolved = snapshot.resolved_context or {}
    memories = await validate_frozen_memory(session, resolved, project_id=snapshot.project_id,
        session_id=snapshot.session_id, node_id=(snapshot.focus or {}).get("node_id"), space_id=snapshot.space_id,
        data_dir=data_dir)
    cleaned = strip_memory_arrays(resolved)
    cleaned["confirmed_memory"] = memories
    # This transient projection mirrors the actual outbound memory projection.
    # The immutable database snapshot and all historical ancestor checks remain intact.
    projected = ContextSnapshot(id=snapshot.id, project_id=snapshot.project_id, space_id=snapshot.space_id,
        session_id=snapshot.session_id, scope=snapshot.scope, focus=snapshot.focus,
        evidence_refs=snapshot.evidence_refs, resolved_context=cleaned)
    await validate_snapshot_sources(session, projected, data_dir=data_dir)


async def validate_snapshot_sources(session, snapshot, *, data_dir=None, _cache=None):
    """Iteratively recheck the closure; cache only within one assembly operation."""
    if snapshot is None:
        raise AppError("DEPENDENCIES_UNVERIFIABLE", "Historical source identity is unavailable.", 409)
    cache = _cache if _cache is not None else _validation_cache()
    pending, visited = [snapshot], set()
    try:
        while pending:
            source = pending.pop()
            if source.id in cache["errors"]:
                raise cache["errors"][source.id]
            if source.id in cache["snapshots"] or source.id in visited:
                continue
            if source.project_id != snapshot.project_id or source.session_id != snapshot.session_id:
                raise AppError("DEPENDENCIES_UNVERIFIABLE", "Historical source identity is unavailable.", 409)
            visited.add(source.id)
            await _validate_direct_sources(session, source, data_dir=data_dir, cache=cache)
            dependencies = (source.resolved_context or {}).get("source_dependencies") or {}
            for identifier in dependencies.get("snapshot_ids", []):
                if identifier in visited or identifier in cache["snapshots"]:
                    continue
                ancestor = await session.get(ContextSnapshot, identifier)
                if ancestor is None:
                    raise AppError("DEPENDENCIES_UNVERIFIABLE", "Historical source identity is unavailable.", 409)
                pending.append(ancestor)
    except AppError as error:
        cache["errors"][snapshot.id] = error
        raise
    cache["snapshots"].update(visited)


async def freeze_conversation(session, *, session_id, project_id, data_dir=None) -> dict:
    """Freeze exact prior public messages; exclude unverifiable derived bodies."""
    result = {"version": 1, "messages": [], "excluded": [], "material_ids": [],
              "memory_refs": [], "snapshot_ids": []}
    materials, snapshots, memories = set(), set(), {}
    cache = _validation_cache()
    rows = await session.scalars(select(Message).where(Message.session_id == session_id)
                                 .order_by(Message.seq))
    for row in rows:
        if row.role not in {"user", "assistant"}:
            continue
        source = await session.get(ContextSnapshot, row.context_snapshot_id)
        if source is None or source.session_id != session_id or source.project_id != project_id:
            result["excluded"].append({"message_id": row.id, "reason": "DEPENDENCIES_UNVERIFIABLE"})
            continue
        if row.role == "assistant":
            try:
                await validate_snapshot_sources(session, source, data_dir=data_dir, _cache=cache)
            except AppError as error:
                result["excluded"].append({"message_id": row.id, "reason": error.code})
                continue
            dependencies = (source.resolved_context or {}).get("source_dependencies") or {}
            materials.update(snapshot_material_ids(source))
            # Keep roots; their frozen edges retain the complete ancestor closure.
            snapshots.difference_update(dependencies.get("snapshot_ids", []))
            snapshots.add(source.id)
            for reference in dependencies.get("memory_refs", []):
                key = (reference.get("memory_id"), reference.get("revision"), reference.get("content_sha256"))
                memories[key] = reference
        result["messages"].append({"id": row.id, "role": row.role,
                                   "context_snapshot_id": row.context_snapshot_id,
                                   "content_sha256": content_hash(row.content)})
    result.update(material_ids=sorted(materials), snapshot_ids=sorted(snapshots), memory_refs=list(memories.values()))
    return result


async def conversation_input(session, snapshot, *, trigger_message_id, data_dir=None):
    """Consume only the frozen history and the exact triggering user message."""
    conversation = (snapshot.resolved_context or {}).get("conversation_context") or {}
    frozen = conversation.get("messages", []) if conversation.get("version") == 1 else []
    excluded = list(conversation.get("excluded") or [])
    inputs = []
    cache = _validation_cache()
    trigger = await session.get(Message, trigger_message_id) if trigger_message_id else None
    if (trigger is None or trigger.session_id != snapshot.session_id or trigger.role != "user"
            or trigger.context_snapshot_id != snapshot.id):
        raise AppError("CONTEXT_UNAVAILABLE", "The triggering message is unavailable.", 409)
    if conversation.get("version") != 1:
        # Old queued requests retain user questions, never unverifiable assistant bodies.
        rows = await session.scalars(select(Message).where(Message.session_id == snapshot.session_id,
                                                           Message.seq < trigger.seq).order_by(Message.seq))
        for row in rows:
            if row.role == "user":
                inputs.append({"role": "user", "content": row.content})
            elif row.role == "assistant":
                excluded.append({"message_id": row.id, "reason": "DEPENDENCIES_UNVERIFIABLE"})
    for descriptor in frozen:
        row = await session.get(Message, descriptor.get("id"))
        if (row is None or row.session_id != snapshot.session_id or row.seq >= trigger.seq
                or row.role != descriptor.get("role") or row.context_snapshot_id != descriptor.get("context_snapshot_id")
                or content_hash(row.content) != descriptor.get("content_sha256")):
            raise AppError("CONTEXT_UNAVAILABLE", "A frozen historical message changed.", 409)
        if row.role == "assistant":
            source = await session.get(ContextSnapshot, row.context_snapshot_id)
            try:
                await validate_snapshot_sources(session, source, data_dir=data_dir, _cache=cache)
            except AppError as error:
                excluded.append({"message_id": row.id, "reason": error.code})
                continue
        inputs.append({"role": row.role, "content": row.content})
    inputs.append({"role": "user", "content": trigger.content})
    return inputs, {"version": 1, "excluded": excluded}
