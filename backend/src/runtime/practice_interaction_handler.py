"""Model assistance records suggestions; it never applies edits or runs code."""

from pydantic import ValidationError
from sqlalchemy import func, select

from src.database import write_transaction
from src.errors import AppError
from src.lifecycle.access import require_run_access
from src.model_gateway.service import Gateway, response_text
from src.models import ContextSnapshot, ExecutionRun, Message, PracticeEditProposal, Session
from src.practices.interaction import interaction, text_hash, validate_state
from src.practices.interaction_contracts import AssistResult
from src.projects.service import lock_project
from src.runtime.domain_handlers import parse_json_output
from src.runtime.queue import add_event, require_publishable_run
from src.security import redact_secrets


async def assist_model_input(worker, run):
    async with worker.db.session() as session:
        await require_run_access(session, run, action="reference")
        practice, _, _ = await interaction(session, run.input_data["practice_id"], active=True)
        snapshot = await session.get(ContextSnapshot, run.context_snapshot_id)
        if not snapshot or snapshot.project_id != practice.project_id or snapshot.space_id != practice.space_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Practice context is unavailable.", 409)
        return await assist_payload(session, snapshot, run, data_dir=getattr(worker, "data_dir", None))


async def assist_payload(session, snapshot, run, *, data_dir=None):
    import json

    frozen = snapshot.resolved_context
    value = frozen.get("interaction")
    if not value or value["request"]["practice_id"] != run.input_data.get("practice_id"):
        raise AppError("CONTEXT_UNAVAILABLE", "Practice interaction context is unavailable.", 409)
    public_request = {key: value["request"][key] for key in (
        "practice_id", "action", "question", "step_id", "file_id", "selected_text") if key in value["request"]}
    context = {"practice": frozen.get("practice"), "node": frozen.get("node"),
               "definition": value["definition"], "workspace": value["workspace"], "request": public_request}
    history = []
    if run.session_id:
        from src.agents.dependencies import conversation_input

        history, coverage = await conversation_input(session, snapshot,
            trigger_message_id=run.input_data.get("message_id"), data_dir=data_dir)
        context["history_coverage"] = coverage
    context["source_references"] = frozen.get("source_references", [])
    if "memory_coverage" in frozen and frozen.get("memory_refs"):
        from src.memory.service import validate_frozen_memory

        context["confirmed_memory"] = await validate_frozen_memory(
            session, frozen, project_id=snapshot.project_id, session_id=snapshot.session_id,
            node_id=snapshot.focus.get("node_id"), space_id=snapshot.space_id, data_dir=data_dir,
        )
    return {"input": [{"role": "user", "content": json.dumps(context, ensure_ascii=False)}, *history],
            "max_output_tokens": 4096, "reasoning": {"effort": "low"}}


async def handle_practice_assist(worker, run):
    payload = await assist_model_input(worker, run)
    gateway = worker.gateway or Gateway(worker.db, configuration=worker.settings)
    response = await gateway.respond(run.id, "practice_assist", payload, request_id="run:" + run.id)
    if response.get("status", "completed") != "completed":
        raise AppError("MODEL_INCOMPLETE", "Practice assistance did not complete.", 502)
    try:
        result = AssistResult.model_validate(redact_secrets(parse_json_output(response_text(response))))
    except ValidationError as exc:
        raise AppError("MODEL_OUTPUT_INVALID", "Practice assistance fields are invalid.", 502) from exc
    async with worker.db.session() as session:
        async with write_transaction(session):
            existing = await session.get(ExecutionRun, run.id, populate_existing=True)
            if existing is not None and existing.status == "succeeded":
                return
            current = await require_publishable_run(session, run.id, worker)
            await lock_project(session, run.project_id)
            await require_run_access(session, current, action="reference")
            practice, _, definition = await interaction(session, current.input_data["practice_id"], active=True)
            snapshot = await session.get(ContextSnapshot, current.context_snapshot_id)
            frozen = snapshot.resolved_context["interaction"]
            if result.changes and frozen["request"]["action"] != "suggest_change":
                raise AppError("MODEL_OUTPUT_INVALID", "Only explicit change requests may propose file edits.", 502)
            changes = []
            state = frozen["workspace"]["state"]
            valid_step = next(s for s in definition.steps if s.id == frozen["request"]["step_id"])
            for change in result.changes:
                if change.file_id not in valid_step.file_ids or any(c["file_id"] == change.file_id for c in changes):
                    raise AppError("MODEL_OUTPUT_INVALID", "AI edits must reference current step files exactly once.", 502)
                before = state["files"][change.file_id]
                changes.append({"file_id": change.file_id, "before_hash": text_hash(before), "before_text": before, "text": change.text})
            proposed_state = {**state, "files": {**state["files"], **{c["file_id"]: c["text"] for c in changes}}}
            validate_state(definition, proposed_state)
            public = {"message": result.message}
            if changes:
                proposal = PracticeEditProposal(practice_id=practice.id, source_run_id=current.id,
                    base_workspace_revision=frozen["workspace"]["revision"], changes=changes, status="proposed")
                session.add(proposal)
                await session.flush()
                public["proposal_id"] = proposal.id
            if current.session_id:
                theme = await session.get(Session, current.session_id)
                trigger = await session.get(Message, current.input_data.get("message_id"))
                if (not theme or not trigger or trigger.session_id != theme.id or trigger.run_id != current.id
                        or theme.project_id != current.project_id or trigger.context_snapshot_id != current.context_snapshot_id):
                    raise AppError("CONTEXT_UNAVAILABLE", "Practice conversation identity changed.", 409)
                seq = int(await session.scalar(select(func.coalesce(func.max(Message.seq), 0)).where(
                    Message.session_id == theme.id)) or 0) + 1
                message = Message(session_id=theme.id, seq=seq, context_snapshot_id=current.context_snapshot_id,
                                  role="assistant", content=result.message, run_id=current.id)
                session.add(message)
                await session.flush()
                public["message_id"] = message.id
            current.result = public
            current.status = "succeeded"
            await add_event(session, current.id, "succeeded", public)
