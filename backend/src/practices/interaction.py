"""Single owner for bounded practice state/checks and user-reviewed code proposals."""
import hashlib
from copy import deepcopy

from fastapi import APIRouter, Request
from sqlalchemy import func, select, update

from src.agents.registry import resolve_agent
from src.database import write_transaction
from src.dependencies import SessionDep
from src.errors import AppError
from src.lifecycle.access import public_message, require_content_access, require_run_access
from src.models import (
    ExecutionRun,
    Message,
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
    async with write_transaction(session):
        return await _put_workspace(practice_id, payload, session)


async def _put_workspace(practice_id: str, payload: SaveWorkspace, session: SessionDep):
    practice = await require_practice(session, practice_id, active=True)
    await lock_project(session, practice.project_id)
    practice, _, definition = await interaction(session, practice_id, active=True)
    current = await workspace(session, practice.id, definition)
    expect_revision(current, payload.expected_revision)
    state = validate_state(definition, payload.state)
    result = await save_state(session, practice.id, current, state)
    from src.learning.resume import checkpoint_practice_save

    await checkpoint_practice_save(session, practice, result["revision"], state, payload.resume_file_id)
    await session.commit()
    return result


@router.post("/practices/{practice_id}/interaction/check")
async def check_step(practice_id: str, payload: CheckStep, session: SessionDep):
    async with write_transaction(session):
        return await _check_step(practice_id, payload, session)


async def _check_step(practice_id: str, payload: CheckStep, session: SessionDep):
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
async def assist(practice_id: str, payload: AssistInput, request: Request, session: SessionDep):
    async with write_transaction(session):
        return await _assist(practice_id, payload, request, session)


async def _assist(practice_id: str, payload: AssistInput, request: Request, session: SessionDep):
    practice = await require_practice(session, practice_id)
    await lock_project(session, practice.project_id)
    request_data = {"practice_id": practice.id, **payload.model_dump(exclude={"request_id"}, exclude_none=True)}
    previous = await existing_request(session, practice.project_id, "practice_assist", payload.request_id, request_data)
    if previous:
        await require_run_access(session, previous)
        if not previous.session_id:
            return serialize(previous)
        from src.learning.activities import activity_session_metadata
        from src.sessions.router import _composer_state

        theme = await session.get(Session, previous.session_id)
        message_id = previous.input_data.get("message_id")
        message = await session.get(Message, message_id) if message_id else None
        if (not theme or theme.project_id != practice.project_id or theme.space_id != practice.space_id
                or not message or message.session_id != theme.id or message.run_id != previous.id
                or message.context_snapshot_id != previous.context_snapshot_id or message.role != "user"):
            raise AppError("CONTEXT_UNAVAILABLE", "Practice conversation identity is unavailable.", 409)
        metadata = await activity_session_metadata(session, theme)
        # A retry acknowledges the original submission but projects the current
        # composer, including edits made since submission; it never clears again.
        return {**serialize(previous), "message": await public_message(session, message), "session_revision": theme.revision,
                "activity_revision": metadata["activity_revision"], "draft_cleared": False,
                "draft_state": await _composer_state(session, theme.id)}
    practice, config, definition = await interaction(session, practice_id, active=True)
    if not payload.session_id or payload.expected_session_revision is None or payload.expected_activity_revision is None:
        raise AppError("SESSION_ACTIVITY_REQUIRED", "请先显式开始此练习讨论，再提交协作请求。", 409)
    from src.learning.activities import require_current_session
    from src.models.learning_activity import LearningActivity

    theme = await session.get(Session, payload.session_id)
    if not theme or theme.project_id != practice.project_id or theme.space_id != practice.space_id:
        raise AppError("CONTEXT_UNAVAILABLE", "Practice Session is unavailable.", 404)
    activity = await session.get(LearningActivity, theme.learning_activity_id) if theme.learning_activity_id else None
    if (not activity or activity.kind != "practice"
            or activity.canonical_target.get("practice_id") != practice.id):
        raise AppError("SESSION_ACTIVITY_REQUIRED", "请显式选择此练习的准确讨论。", 409)
    await require_current_session(session, theme, payload.expected_activity_revision)
    if theme.revision != payload.expected_session_revision:
        raise AppError("VERSION_CONFLICT", "讨论已变化，请保留问题并重新读取。", 409)
    current = await workspace(session, practice.id, definition)
    expect_revision(current, payload.expected_revision)
    step = next((s for s in definition.steps if s.id == payload.step_id), None)
    if not step or payload.file_id is not None and payload.file_id not in step.file_ids:
        raise AppError("INPUT_INVALID", "AI context must be a current step and its file.", 422)
    if payload.selected_text and (not payload.file_id or payload.selected_text not in current["state"]["files"][payload.file_id]):
        raise AppError("INPUT_INVALID", "Selected text does not belong to this saved file.", 422)
    from pathlib import Path

    from src.materials.reference_context import resolve_reference_context
    from src.memory.audit import record_retrieval
    from src.memory.retrieval import memory_fields, retrieve
    from src.sessions.router import (
        _composer_row,
        _composer_state,
        _reference_allowance,
        _references_revision,
        _references_row,
    )

    data_dir = Path(request.app.state.settings.data_dir)
    allowance, _ = await _reference_allowance(session, theme, data_dir)
    resolution = await resolve_reference_context(session, theme, data_dir=data_dir,
        explicit_references=payload.source_references, plan_token=payload.reference_plan_token,
        selected_keys=payload.selected_reference_keys, expected_policy_revision=payload.reference_policy_revision,
        reference_budget_bytes=allowance)
    snapshot = await freeze_review_context(session, practice, theme.id)
    snapshot.source = "practice_assist"
    snapshot.resolved_context = {**snapshot.resolved_context, "interaction": {"definition": config.definition, "workspace": current, "request": request_data},
                                 "source_references": resolution.source_references, "reference_plan": resolution.reference_plan}
    from src.agents.dependencies import freeze_conversation, snapshot_material_ids

    question = payload.question.strip() or {"hint": "请给我提示", "explain": "请解释当前步骤",
                                           "suggest_change": "请提出修改建议"}[payload.action]
    node_id = (snapshot.resolved_context.get("node") or {}).get("node_id")
    if node_id:
        snapshot.focus = {**snapshot.focus, "node_id": node_id}
    memories, coverage = await retrieve(session, data_dir, payload.question, project_id=practice.project_id,
                                       space_id=practice.space_id, session_id=theme.id, node_id=node_id,
                                       allow_personal=False)
    fields = memory_fields(memories)
    conversation = await freeze_conversation(session, session_id=theme.id, project_id=practice.project_id, data_dir=data_dir)
    snapshot.resolved_context = {**snapshot.resolved_context, **fields, "memory_coverage": coverage,
        "conversation_context": conversation, "source_dependencies": {"version": 1,
            "material_ids": sorted(snapshot_material_ids(snapshot.resolved_context) | set(conversation["material_ids"])),
            "memory_refs": [*fields["memory_refs"], *conversation["memory_refs"]], "snapshot_ids": conversation["snapshot_ids"]}}
    seq = int(await session.scalar(select(func.coalesce(func.max(Message.seq), 0)).where(
        Message.session_id == theme.id)) or 0) + 1
    message = Message(session_id=theme.id, seq=seq, context_snapshot_id=snapshot.id,
                      request_id=payload.request_id, role="user", content=question)
    session.add(message)
    await session.flush()
    agent = await resolve_agent(session, "tutor")
    run = await create_run(session, practice.project_id, "practice_assist", {"practice_id": practice.id,
        "request_id": payload.request_id, "request": request_data, "message_id": message.id},
        session_id=theme.id, context_snapshot_id=snapshot.id, agent_definition_id=agent.id)
    message.run_id = run.id
    await record_retrieval(session, run, snapshot)
    from src.model_gateway.service import preflight_budget
    from src.runtime.practice_interaction_handler import assist_payload

    budget = await preflight_budget(session, "practice_assist", await assist_payload(
        session, snapshot, run, data_dir=data_dir))
    if not budget["allowed"]:
        raise AppError("REFERENCE_CONFIRMATION_REQUIRED", "完整练习上下文超过预算，请减少引用或问题后重新确认。", 409)
    draft_cleared = False
    if payload.expected_draft_revision is not None:
        draft = await _composer_row(session, theme.id)
        if (draft.revision if draft else 0) == payload.expected_draft_revision:
            if draft:
                draft.content = ""
                draft.revision += 1
            draft_cleared = True
    if payload.expected_references_revision is not None:
        refs = await _references_row(session, theme.id)
        if refs and _references_revision(refs) == payload.expected_references_revision:
            refs.content = "[]"
            refs.revision += 1
    theme.revision += 1
    from src.learning.resume import checkpoint_discussion

    await checkpoint_discussion(session, theme)
    await session.commit()
    return {**serialize(run), "message": await public_message(session, message), "session_revision": theme.revision,
            "activity_revision": payload.expected_activity_revision, "draft_cleared": draft_cleared,
            "draft_state": await _composer_state(session, theme.id)}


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
    async with write_transaction(session):
        return await _decide_edit(practice_id, proposal_id, payload, session)


async def _decide_edit(practice_id: str, proposal_id: str, payload: EditDecision, session: SessionDep):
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
