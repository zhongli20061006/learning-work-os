"""Model assistance records suggestions; it never applies edits or runs code."""
import asyncio

from pydantic import ValidationError

from src.errors import AppError
from src.lifecycle.access import require_run_access
from src.model_gateway.service import Gateway, response_text
from src.models import ContextSnapshot, ExecutionRun, PracticeEditProposal
from src.practices.interaction import interaction, text_hash, validate_state
from src.practices.interaction_contracts import AssistResult
from src.projects.service import lock_project
from src.runtime.domain_handlers import parse_json_output
from src.runtime.queue import add_event
from src.security import redact_secrets


async def assist_model_input(worker, run):
    async with worker.db.session() as session:
        await require_run_access(session, run, action="reference")
        practice, _, _ = await interaction(session, run.input_data["practice_id"], active=True)
        snapshot = await session.get(ContextSnapshot, run.context_snapshot_id)
        if not snapshot or snapshot.project_id != practice.project_id or snapshot.space_id != practice.space_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Practice context is unavailable.", 409)
        frozen = snapshot.resolved_context
        value = frozen.get("interaction")
        if not value or value["request"]["practice_id"] != practice.id:
            raise AppError("CONTEXT_UNAVAILABLE", "Practice interaction context is unavailable.", 409)
        # Select public fields independently of snapshot producers. No grading or memory.
        import json
        context = {"practice": frozen.get("practice"), "node": frozen.get("node"),
                   "definition": value["definition"], "workspace": value["workspace"], "request": value["request"]}
        return {"input": [{"role": "user", "content": json.dumps(context, ensure_ascii=False)}],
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
        await lock_project(session, run.project_id)
        current = await session.get(ExecutionRun, run.id, populate_existing=True)
        if current.cancel_requested:
            raise asyncio.CancelledError()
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
        current.result = public
        current.status = "succeeded"
        await add_event(session, current.id, "succeeded", public)
        await session.commit()
