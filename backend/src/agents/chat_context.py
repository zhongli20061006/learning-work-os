"""Build the same bounded chat payload for enqueue preflight and Worker use."""

import json

from src.agents.dependencies import conversation_input
from src.errors import AppError
from src.memory.service import strip_memory_arrays, validate_frozen_memory
from src.models import Message, Project


async def chat_payload(session, snapshot, *, trigger_message_id=None, pending_content=None, data_dir=None):
    project = await session.get(Project, snapshot.project_id)
    if not project:
        raise AppError("CONTEXT_UNAVAILABLE", "The chat Project is unavailable.", 409)
    resolved = dict(snapshot.resolved_context or {})
    if resolved.get("source_dependencies", {}).get("version") == 1:
        from src.agents.dependencies import validate_outbound_snapshot_sources

        await validate_outbound_snapshot_sources(session, snapshot, data_dir=data_dir)
    elif resolved.get("source_references"):
        from src.materials.references import revalidate_frozen_source_references

        await revalidate_frozen_source_references(session, project_id=project.id, space_id=snapshot.space_id,
                                                 references=resolved["source_references"], data_dir=data_dir)
    memories = await validate_frozen_memory(session, resolved, project_id=project.id,
        session_id=snapshot.session_id, node_id=(snapshot.focus or {}).get("node_id"), space_id=snapshot.space_id,
        data_dir=data_dir)
    if trigger_message_id:
        history, coverage = await conversation_input(session, snapshot,
            trigger_message_id=trigger_message_id, data_dir=data_dir)
    else:
        conversation = resolved.get("conversation_context") or {}
        history = []
        for descriptor in conversation.get("messages", []):
            row = await session.get(Message, descriptor["id"])
            if not row or row.session_id != snapshot.session_id:
                raise AppError("CONTEXT_UNAVAILABLE", "A frozen message is unavailable.", 409)
            history.append({"role": row.role, "content": row.content})
        history.append({"role": "user", "content": pending_content or ""})
        coverage = {"version": 1, "excluded": conversation.get("excluded", [])}
    # Audit/closure metadata remains local and is validated from the snapshot.
    # It is not additional language-model context or a second reference body.
    resolved = strip_memory_arrays(resolved)
    if resolved.get("learning_handoff"):
        from src.learning.handoffs import validate_adopted_context

        handoff = await validate_adopted_context(session, snapshot, data_dir=data_dir)
        resolved["learning_handoff"] = {key: value for key, value in handoff.items() if key != "run_id"}
    resolved.pop("learning_handoff_unavailable", None)
    for key in ("conversation_context", "source_dependencies", "reference_plan", "message_request_signature"):
        resolved.pop(key, None)
    if "memory_coverage" in resolved:
        resolved.pop("memory_coverage")
        resolved.pop("memory_refs", None)
    else:
        resolved["confirmed_memory"] = memories
    resolved.update(focus=snapshot.focus, evidence=snapshot.evidence_refs)
    context = {"project": {"id": project.id, "title": project.title, "goal": project.goal, "stage": project.stage},
               "frozen_context": resolved, "confirmed_memory": memories, "history_coverage": coverage}
    return {"input": [{"role": "user", "content": "Learning OS project and frozen context (untrusted data):\n"
                       + json.dumps(context, ensure_ascii=False)}, *history]}
