"""Memory-free node questions and text-only AI reviews on the existing Run ledger."""

import json

from pydantic import Field, ValidationError

from src.content_sharing import require_owned_space
from src.database import write_transaction
from src.errors import AppError
from src.lifecycle.access import require_run_access
from src.model_gateway.service import Gateway, response_text
from src.models import Assessment, ContextSnapshot, Practice, PracticeAttempt
from src.practices.interaction_contracts import InteractionConfig
from src.practices.service import require_attempt_access, require_practice
from src.projects.service import InputModel, Text, Title, lock_project
from src.runtime.domain_handlers import parse_json_output
from src.runtime.queue import add_event, require_publishable_run
from src.security import redact_secrets


class GeneratedQuestion(InputModel):
    type: str
    title: Title
    instructions: Text
    difficulty: int | None = Field(default=None, ge=1, le=5, strict=True)
    interaction_config: InteractionConfig | None = None


class ReviewFindings(InputModel):
    summary: Text
    strengths: list[str] = Field(max_length=30)
    improvements: list[str] = Field(max_length=30)
    next_steps: list[str] = Field(max_length=30)
    limitations: Text


def parse_review_findings(content: str) -> ReviewFindings:
    try:
        review = ReviewFindings.model_validate(redact_secrets(parse_json_output(content)))
        if any(
            not item.strip() or len(item) > 5000
            for items in (review.strengths, review.improvements, review.next_steps) for item in items
        ):
            raise ValueError("Review contains an invalid feedback entry")
    except (AppError, ValueError) as exc:
        raise AppError("MODEL_OUTPUT_INVALID", "AI 点评返回的格式有误，本次未生成点评。可重新提交 AI 点评。", 502) from exc
    return review


async def practice_model_input(worker, run):
    async with worker.db.session() as session:
        await require_run_access(session, run, action="reference")
        snapshot = await session.get(ContextSnapshot, run.context_snapshot_id)
        if not snapshot or snapshot.project_id != run.project_id or not snapshot.space_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Practice frozen context is unavailable.", 409)
        space = await require_owned_space(session, snapshot.space_id, active=True)
        if space.project_id != run.project_id or "learning" not in space.capabilities:
            raise AppError("CONTEXT_UNAVAILABLE", "Practice Space is unavailable.", 409)
        # This second allowlist is independent of snapshot construction. Even a
        # historical snapshot containing confirmed_memory never injects it here.
        frozen = snapshot.resolved_context or {}
        context = {key: frozen[key] for key in ("project", "space", "node", "graph", "practice") if key in frozen}
        if run.kind == "node_practice_generate":
            if not context.get("node") or snapshot.focus.get("kind") != "node":
                raise AppError("CONTEXT_UNAVAILABLE", "Frozen learning objective is unavailable.", 409)
            request = {"task": "Create a practice for this frozen objective", "frozen_context": context,
                       "interactive": bool(run.input_data.get("request", {}).get("interaction"))}
        else:
            practice = await require_practice(session, run.input_data.get("practice_id"), active=True)
            attempt = await session.get(PracticeAttempt, run.input_data.get("attempt_id"))
            if not attempt or attempt.context_snapshot_id != snapshot.id:
                raise AppError("CONTEXT_UNAVAILABLE", "Review attempt is unavailable.", 404)
            await require_attempt_access(session, attempt, practice, action="reference")
            if not context.get("practice") or context["practice"].get("id") != practice.id:
                raise AppError("CONTEXT_UNAVAILABLE", "Frozen review question is unavailable.", 409)
            request = {"task": "Review saved question and submitted text without execution",
                       "frozen_context": context, "submission_untrusted": attempt.submission}
            attempt.status = "running"
            await session.commit()
        payload = {"input": [{"role": "user", "content": json.dumps(request, ensure_ascii=False)}],
                   "max_output_tokens": 4096, "reasoning": {"effort": "low"}}
        if run.kind == "practice_review":
            payload["text"] = {"format": {"type": "json_object"}}
        return payload


async def handle_practice_model(worker, run):
    payload = await practice_model_input(worker, run)
    gateway = worker.gateway or Gateway(worker.db, configuration=worker.settings)
    response = await gateway.respond(run.id, run.kind, payload, request_id="run:" + run.id)
    if response.get("status", "completed") != "completed":
        raise AppError("MODEL_INCOMPLETE", "Practice generation or review did not complete.", 502)
    content = response_text(response)
    if run.kind == "node_practice_generate":
        output = redact_secrets(parse_json_output(content))
        try:
            parsed: GeneratedQuestion | ReviewFindings = GeneratedQuestion.model_validate(output)
        except ValidationError as exc:
            raise AppError("MODEL_OUTPUT_INVALID", "Practice question or review fields are invalid.", 502) from exc
        if parsed.type not in {"coding", "quiz", "writing"}:
            raise AppError("MODEL_OUTPUT_INVALID", "Unsupported generated Practice type.", 502)
        if bool(parsed.interaction_config) != bool(run.input_data.get("request", {}).get("interaction")):
            raise AppError("MODEL_OUTPUT_INVALID", "Practice format does not match the explicit generation request.", 502)
    else:
        parsed = parse_review_findings(content)
    async with worker.db.session() as session:
        async with write_transaction(session):
            current = await require_publishable_run(session, run.id, worker)
            await lock_project(session, run.project_id)
            await require_run_access(session, current, action="reference")
            snapshot = await session.get(ContextSnapshot, current.context_snapshot_id)
            await require_owned_space(session, snapshot.space_id, active=True)
            if run.kind == "node_practice_generate":
                target = snapshot.resolved_context["node"]
                practice = Practice(project_id=run.project_id, space_id=snapshot.space_id,
                    node_id=target["node_id"], node_revision_id=target["node_revision_id"],
                    source="model", source_run_id=current.id, **parsed.model_dump(exclude={"interaction_config"}))
                session.add(practice)
                await session.flush()
                if parsed.interaction_config:
                    from src.models import PracticeInteractionConfig
                    session.add(PracticeInteractionConfig(practice_id=practice.id, schema_version=1,
                        definition=parsed.interaction_config.definition.model_dump(),
                        grading={key: rule.model_dump() for key, rule in parsed.interaction_config.grading.items()}))
                result = {"practice_id": practice.id, "title": practice.title, "type": practice.type}
            else:
                practice = await require_practice(session, current.input_data["practice_id"], active=True)
                attempt = await session.get(PracticeAttempt, current.input_data["attempt_id"])
                await require_attempt_access(session, attempt, practice, action="reference")
                target = snapshot.resolved_context.get("node") or {}
                assessment = Assessment(project_id=current.project_id, node_id=target.get("node_id"),
                    node_revision_id=target.get("node_revision_id"), session_id=current.session_id,
                    attempt_id=attempt.id, context_snapshot_id=snapshot.id, kind="tutor_evaluation",
                    findings=parsed.model_dump(), source_run_id=current.id, confirmed_by_user=False)
                session.add(assessment)
                await session.flush()
                attempt.status = "succeeded"
                result = {"attempt_id": attempt.id, "assessment_id": assessment.id, "findings": assessment.findings}
            current.result = result
            current.status = "succeeded"
            await add_event(session, current.id, "succeeded", result)
