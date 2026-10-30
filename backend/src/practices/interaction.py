"""Single owner for bounded practice state/checks and user-reviewed code proposals."""
import hashlib
from copy import deepcopy

from fastapi import APIRouter
from sqlalchemy import select, update

from src.agents.registry import resolve_agent
from src.dependencies import SessionDep
from src.errors import AppError
from src.lifecycle.access import require_content_access, require_run_access
from src.models import (
    ExecutionRun,
    PracticeAttempt,
    PracticeEditProposal,
    PracticeInteractionConfig,
    PracticeStepCheck,
    PracticeWorkspace,
    Session,
)
from src.practices.interaction_contracts import (
    AssistInput,
    CheckStep,
    Definition,
    EditDecision,
    SaveWorkspace,
    WorkspaceState,
)
from src.practices.service import (
    existing_request,
    freeze_review_context,
    require_attempt_access,
    require_practice,
)
from src.projects.service import lock_project
from src.runtime.queue import create_run
from src.serialization import serialize

router = APIRouter(tags=["practice-interaction"])


def text_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def interaction(session, practice_id, *, active=False):
    practice = await require_practice(session, practice_id, active=active)
    config = await session.get(PracticeInteractionConfig, practice.id)
    if not config:
        raise AppError("NOT_FOUND", "This practice has no interactive definition.", 404)
    return practice, config, Definition.model_validate(config.definition)


async def workspace(session, practice_id, definition):
    row = await session.get(PracticeWorkspace, practice_id, populate_existing=True)
    return {"revision": row.revision, "state": deepcopy(row.state)} if row else {"revision": 0, "state": {
        "active_step_id": definition.steps[0].id, "responses": {}, "files": {f.id: f.starter_text for f in definition.files}}}


def validate_state(definition, state):
    state = WorkspaceState.model_validate(state).model_dump()
    steps = {s.id: s for s in definition.steps}
    if (state["active_step_id"] is not None and state["active_step_id"] not in steps
            or not set(state["responses"]) <= set(steps)
            or set(state["files"]) != {f.id for f in definition.files}
            or any(len(t) > 32000 for t in state["files"].values())
            or sum(map(len, state["files"].values())) > 100000):
        raise AppError("INPUT_INVALID", "Workspace does not match the saved practice definition.", 422)
    for step_id, value in state["responses"].items():
        step = steps[step_id]
        options = {c.id for c in step.choices}
        if step.kind == "choice_prediction":
            valid = isinstance(value, str) and value in options
        elif step.kind == "step_lab":
            valid = isinstance(value, list) and len(value) <= 20 and all(isinstance(x, str) for x in value) and len(value) == len(set(value)) and set(value) <= options
        else:
            valid = isinstance(value, str) and len(value) <= 32000
        if not valid:
            raise AppError("INPUT_INVALID", "Invalid step response.", 422)
    return state


def expect_revision(current, expected):
    if current["revision"] != expected:
        raise AppError("VERSION_CONFLICT", "Practice changed; keep your input and reload before saving.", 409)


async def save_state(session, practice_id, current, state):
    next_revision = current["revision"] + 1
    if current["revision"] == 0:
        session.add(PracticeWorkspace(practice_id=practice_id, revision=next_revision, state=state))
    else:
        result = await session.execute(update(PracticeWorkspace).where(PracticeWorkspace.practice_id == practice_id,
            PracticeWorkspace.revision == current["revision"]).values(revision=next_revision, state=state))
        if result.rowcount != 1:
            raise AppError("VERSION_CONFLICT", "Practice changed while saving.", 409)
    await session.flush()
    return {"revision": next_revision, "state": state}


@router.get("/practices/{practice_id}/interaction")
async def get_interaction(practice_id: str, session: SessionDep):
    practice, config, _ = await interaction(session, practice_id)
    proposals = []
    for proposal in await session.scalars(select(PracticeEditProposal).where(PracticeEditProposal.practice_id == practice.id).order_by(PracticeEditProposal.created_at.desc()).limit(50)):
        source = await session.get(ExecutionRun, proposal.source_run_id)
        if not source or source.project_id != practice.project_id or source.input_data.get("practice_id") != practice.id:
            continue
        await require_run_access(session, source)
        proposals.append(serialize(proposal))
    checks = list(await session.scalars(select(PracticeStepCheck).where(PracticeStepCheck.practice_id == practice.id).order_by(PracticeStepCheck.created_at.desc()).limit(100)))
    return {"schema_version": config.schema_version, "definition": config.definition, "proposals": proposals,
            "checks": [{"id": c.id, "step_id": c.step_id, "workspace_revision": c.workspace_revision, "created_at": c.created_at, **c.feedback} for c in checks]}


@router.get("/practices/{practice_id}/workspace")
async def get_workspace(practice_id: str, session: SessionDep):
    practice, _, definition = await interaction(session, practice_id)
    return await workspace(session, practice.id, definition)


@router.put("/practices/{practice_id}/workspace")
async def put_workspace(practice_id: str, payload: SaveWorkspace, session: SessionDep):
    practice = await require_practice(session, practice_id, active=True)
    await lock_project(session, practice.project_id)
    practice, _, definition = await interaction(session, practice_id, active=True)
    current = await workspace(session, practice.id, definition)
    expect_revision(current, payload.expected_revision)
    state = validate_state(definition, payload.state)
    result = await save_state(session, practice.id, current, state)
    await session.commit()
    return result


@router.post("/practices/{practice_id}/interaction/check")
async def check_step(practice_id: str, payload: CheckStep, session: SessionDep):
    practice = await require_practice(session, practice_id, active=True)
    await lock_project(session, practice.project_id)
    practice, config, definition = await interaction(session, practice_id, active=True)
    previous = await session.scalar(select(PracticeStepCheck).where(PracticeStepCheck.practice_id == practice.id, PracticeStepCheck.request_id == payload.request_id))
    body = payload.model_dump(exclude={"request_id"})
    if previous:
        if previous.input != body:
            raise AppError("IDEMPOTENCY_CONFLICT", "Step request already used for different input.", 409)
        return {"id": previous.id, "step_id": previous.step_id, "workspace_revision": previous.workspace_revision, **previous.feedback}
    current = await workspace(session, practice.id, definition)
    expect_revision(current, payload.expected_revision)
    step = next((s for s in definition.steps if s.id == payload.step_id), None)
    if not step:
        raise AppError("INPUT_INVALID", "Unknown practice step.", 422)
    rule = config.grading[step.id]
    if step.kind == "code_task":
        saved = "\n".join(current["state"]["files"][key] for key in step.file_ids)
        passed = all(fragment in saved for fragment in rule["required_fragments"])
    else:
        saved = current["state"]["responses"].get(step.id)
        expected = rule["answer"]
        passed = (set(saved or []) == set(expected if isinstance(expected, list) else [expected])
                  if step.kind == "step_lab" else saved == expected)
    if saved != payload.response:
        raise AppError("VERSION_CONFLICT", "Save this response before checking it.", 409)
    feedback = {"passed": passed, "message": ("当前步骤的规则检查符合要求。" if passed else "还需要调整，请结合当前步骤再试一次。") + ("仅检查文本片段，未编译或执行代码。" if step.kind == "code_task" else "不自动改变掌握度。")}
    check = PracticeStepCheck(practice_id=practice.id, workspace_revision=current["revision"], step_id=step.id, request_id=payload.request_id, input=body, feedback=feedback)
    session.add(check)
    await session.flush()
    result = {"id": check.id, "step_id": check.step_id, "workspace_revision": check.workspace_revision, **feedback}
    await session.commit()
    return result


@router.post("/practices/{practice_id}/assist", status_code=201)
async def assist(practice_id: str, payload: AssistInput, session: SessionDep):
    practice = await require_practice(session, practice_id, active=True)
    await lock_project(session, practice.project_id)
    practice, config, definition = await interaction(session, practice_id, active=True)
    request = {"practice_id": practice.id, **payload.model_dump(exclude={"request_id"})}
    previous = await existing_request(session, practice.project_id, "practice_assist", payload.request_id, request)
    if previous:
        await require_run_access(session, previous)
        return serialize(previous)
    current = await workspace(session, practice.id, definition)
    expect_revision(current, payload.expected_revision)
    step = next((s for s in definition.steps if s.id == payload.step_id), None)
    if not step or payload.file_id is not None and payload.file_id not in step.file_ids:
        raise AppError("INPUT_INVALID", "AI context must be a current step and its file.", 422)
    if payload.selected_text and (not payload.file_id or payload.selected_text not in current["state"]["files"][payload.file_id]):
        raise AppError("INPUT_INVALID", "Selected text does not belong to this saved file.", 422)
    snapshot = await freeze_review_context(session, practice)
    snapshot.source = "practice_assist"
    snapshot.resolved_context = {**snapshot.resolved_context, "interaction": {"definition": config.definition, "workspace": current, "request": request}}
    agent = await resolve_agent(session, "tutor")
    run = await create_run(session, practice.project_id, "practice_assist", {"practice_id": practice.id,
        "request_id": payload.request_id, "request": request}, context_snapshot_id=snapshot.id, agent_definition_id=agent.id)
    await session.commit()
    return serialize(run)


async def create_interactive_review(session, practice, payload):
    """Freeze bounded structured state, preserving idempotency across newer edits."""
    revision = payload.submission.get("workspace_revision")
    if (payload.network_enabled or not payload.request_id or set(payload.submission) != {"workspace_revision"}
            or type(revision) is not int or revision < 0):
        raise AppError("INPUT_INVALID", "Interactive review needs a saved revision and request ID without execution.", 422)
    await lock_project(session, practice.project_id)
    practice, config, definition = await interaction(session, practice.id, active=True)
    request = {"mode": "interactive_review", "practice_id": practice.id, "submission": payload.submission, "session_id": payload.session_id}
    previous = await existing_request(session, practice.project_id, "practice_review", payload.request_id, request)
    if previous:
        attempt = await session.get(PracticeAttempt, previous.input_data["attempt_id"])
        await require_attempt_access(session, attempt, practice)
        return {"attempt": serialize(attempt), "run": serialize(previous)}
    current = await workspace(session, practice.id, definition)
    expect_revision(current, revision)
    if payload.session_id:
        theme = await session.get(Session, payload.session_id)
        if not theme or theme.project_id != practice.project_id or theme.space_id != practice.space_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Session is not in this Practice Space.", 404)
        await require_content_access(session, "session", theme, action="reference")
    snapshot = await freeze_review_context(session, practice, payload.session_id)
    public_practice = {**snapshot.resolved_context["practice"], "interaction": config.definition}
    snapshot.resolved_context = {**snapshot.resolved_context, "practice": public_practice}
    attempt = PracticeAttempt(practice_id=practice.id, session_id=payload.session_id, context_snapshot_id=snapshot.id,
        submission={"workspace_revision": current["revision"], "state": current["state"]}, status="queued")
    session.add(attempt)
    await session.flush()
    agent = await resolve_agent(session, "tutor")
    run = await create_run(session, practice.project_id, "practice_review", {"practice_id": practice.id, "attempt_id": attempt.id,
        "request_id": payload.request_id, "request": request}, session_id=payload.session_id, context_snapshot_id=snapshot.id, agent_definition_id=agent.id)
    attempt.run_id = run.id
    await session.commit()
    return {"attempt": serialize(attempt), "run": serialize(run)}


@router.post("/practices/{practice_id}/edit-proposals/{proposal_id}/decision")
async def decide_edit(practice_id: str, proposal_id: str, payload: EditDecision, session: SessionDep):
    practice = await require_practice(session, practice_id, active=True)
    await lock_project(session, practice.project_id)
    practice, _, definition = await interaction(session, practice_id, active=True)
    proposal = await session.get(PracticeEditProposal, proposal_id, populate_existing=True)
    if not proposal or proposal.practice_id != practice.id:
        raise AppError("NOT_FOUND", "Practice edit proposal not found.", 404)
    source = await session.get(ExecutionRun, proposal.source_run_id)
    if not source or source.project_id != practice.project_id or source.input_data.get("practice_id") != practice.id:
        raise AppError("CONTEXT_UNAVAILABLE", "Proposal source is unavailable.", 404)
    await require_run_access(session, source, action="reference")
    request = payload.model_dump()
    if proposal.status != "proposed":
        if proposal.decision_request != request:
            raise AppError("IDEMPOTENCY_CONFLICT", "This edit already has a different decision.", 409)
        return proposal.decision_result
    current = await workspace(session, practice.id, definition)
    expect_revision(current, payload.expected_revision)
    result = current
    if payload.decision == "accept":
        expect_revision(current, proposal.base_workspace_revision)
        state = deepcopy(current["state"])
        for change in proposal.changes:
            key = change["file_id"]
            if key not in state["files"] or text_hash(state["files"][key]) != change["before_hash"]:
                raise AppError("VERSION_CONFLICT", "The proposed file has been edited; keep your newer changes.", 409)
            state["files"][key] = change["text"]
        result = await save_state(session, practice.id, current, validate_state(definition, state))
        proposal.status = "accepted"
        proposal.accepted_workspace_revision = result["revision"]
    else:
        proposal.status = "rejected"
    result = {**result, "proposal": {"id": proposal.id, "status": proposal.status}}
    proposal.decision_request = request
    proposal.decision_result = result
    await session.commit()
    return result
