"""Learning owns planning pointers, provenance, CAS and immutable graph revisions."""

import asyncio
import hashlib
import json

from fastapi import APIRouter
from pydantic import ValidationError
from sqlalchemy import func, select, update

from src.agents.registry import resolve_agent
from src.content_sharing import require_owned_space, retain_content
from src.database import begin_immediate, write_transaction
from src.dependencies import SessionDep
from src.errors import AppError
from src.identity.service import ensure_identity, get_default_workspace
from src.learning.planning_contracts import (
    PlanningCandidate,
    PlanningDecision,
    PlanningGenerate,
    PlanningStart,
)
from src.lifecycle.access import public_message, require_content_access, require_run_access
from src.models import (
    ContextSnapshot,
    ExecutionRun,
    LearningGraph,
    LearningGraphVersion,
    Message,
    Project,
    Session,
    SessionAssociation,
    SessionDraft,
    Space,
)
from src.models.learning import LearningPlanRequest, LearningPlanSession, LearningPlanWorkspace
from src.projects.service import lock_project
from src.runtime.queue import create_run
from src.serialization import serialize

router = APIRouter(tags=["learning"])


async def _graph(session, graph_id, *, write=False):
    graph = await session.get(LearningGraph, graph_id)
    workspace = (await ensure_identity(session))[1] if write else await get_default_workspace(session)
    if not graph or not workspace or graph.workspace_id != workspace.id or not graph.space_id:
        raise AppError("NOT_FOUND", "Learning planning graph was not found.", 404)
    space = await require_owned_space(session, graph.space_id, active=write)
    await require_content_access(session, "graph", graph, action="write" if write else "read")
    if write:
        project = await lock_project(session, space.project_id)
        await session.refresh(project)
        await session.refresh(space)
        await session.refresh(graph)
        await require_owned_space(session, space.id, active=True)
        await require_content_access(session, "graph", graph, action="write")
    return graph, space


async def _theme(session, workspace, graph, *, write=False):
    theme = await session.get(Session, workspace.session_id)
    binding = await session.get(LearningPlanSession, workspace.session_id)
    space = await session.get(Space, graph.space_id)
    if (not theme or not binding or binding.graph_id != graph.id or theme.space_id != graph.space_id
            or not space or theme.project_id != space.project_id):
        raise AppError("CONTEXT_UNAVAILABLE", "Planning Session binding is unavailable.", 409)
    await require_content_access(session, "session", theme, action="write" if write else "read")
    if write and theme.status != "active":
        raise AppError("SESSION_READ_ONLY", "规划讨论已暂停或完成；请显式继续或开始新一轮讨论。", 409)
    return theme


async def _version(session, graph, version_id, *, reference=False):
    if not version_id:
        return None
    version = await session.get(LearningGraphVersion, version_id)
    if not version or version.graph_id != graph.id:
        raise AppError("NOT_FOUND", "Candidate does not belong to this learning graph.", 404)
    receipts = list(await session.scalars(select(LearningPlanRequest).where(
        LearningPlanRequest.graph_id == graph.id,
        LearningPlanRequest.operation.in_(["candidate", "model-result"]),
        LearningPlanRequest.result_refs["candidate_version_id"].as_string() == version_id)))
    for receipt in receipts:
        origin = await session.get(Session, receipt.session_id)
        if not origin:
            raise AppError("CONTEXT_UNAVAILABLE", "Candidate source Session is unavailable.", 409)
        await require_content_access(session, "session", origin, action="reference" if reference else "read")
    runs = await session.scalars(select(ExecutionRun).where(
        ExecutionRun.kind == "graph_generate", ExecutionRun.result["graph_version_id"].as_string() == version_id))
    for run in runs:
        await require_run_access(session, run, action="reference" if reference else "read")
    return version


async def require_planning_version_access(session, version, *, reference=False):
    """Extend existing graph reads only for new planning versions with provenance."""
    if version.goal is not None:
        graph = await session.get(LearningGraph, version.graph_id)
        await _version(session, graph, version.id, reference=reference)


async def is_planning_managed(session, version_id):
    return bool(await session.scalar(select(LearningPlanRequest.id).where(
        LearningPlanRequest.operation.in_(["candidate", "model-result"]),
        LearningPlanRequest.result_refs["candidate_version_id"].as_string() == version_id).limit(1)))


def _conflict(workspace, message="Planning revision changed."):
    state = {"revision": workspace.revision if workspace else 0,
             "candidate_version_id": workspace.candidate_version_id if workspace else None}
    raise AppError("PLANNING_CONFLICT", message + " Latest: " + json.dumps(state), 409)


def _check(workspace, graph, expected):
    if not workspace or workspace.revision != expected:
        _conflict(workspace)
    if workspace.base_active_version_id != graph.active_version_id:
        _conflict(workspace, "Active graph baseline changed; reopen a new discussion explicitly.")


async def _advance(session, workspace, **values):
    revision = workspace.revision
    result = await session.execute(update(LearningPlanWorkspace).where(
        LearningPlanWorkspace.graph_id == workspace.graph_id,
        LearningPlanWorkspace.revision == revision).values(**values, revision=revision + 1))
    if result.rowcount != 1:
        _conflict(workspace)
    await session.refresh(workspace)


def _refs(workspace):
    return {"workspace": serialize(workspace), "session_id": workspace.session_id,
            "candidate_version_id": workspace.candidate_version_id,
            "active_version_id": workspace.base_active_version_id}


async def _pack(session, graph, refs):
    from src.learning.router import _version_detail
    from src.lifecycle.access import visible_content
    from src.lifecycle.sessions import session_value
    bindings = list(await session.scalars(select(LearningPlanSession).where(LearningPlanSession.graph_id == graph.id)))
    themes = [await session.get(Session, binding.session_id) for binding in bindings]
    themes = await visible_content(session, "session", [theme for theme in themes if theme])
    planning_sessions = [{"session": await session_value(session, theme), "started_from_version_id": next(
        binding.started_from_version_id for binding in bindings if binding.session_id == theme.id)} for theme in themes]
    if not refs:
        return {"workspace": None, "session": None, "candidate": None, "active_version": None, "sessions": planning_sessions}
    theme = await session.get(Session, refs["session_id"])
    await require_content_access(session, "session", theme)
    candidate = await _version(session, graph, refs.get("candidate_version_id"))
    active = await _version(session, graph, refs.get("active_version_id"))
    return {"workspace": refs["workspace"], "session": await session_value(session, theme),
            "candidate": await _version_detail(session, candidate) if candidate else None,
            "active_version": await _version_detail(session, active) if active else None,
            "sessions": planning_sessions}


def _hash(payload):
    data = payload.model_dump()
    if isinstance(payload, PlanningGenerate):
        # Keep existing generate receipts replayable when the options are unused.
        if not payload.record_in_discussion:
            data.pop("record_in_discussion")
        if payload.expected_draft_revision is None:
            data.pop("expected_draft_revision")
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


async def _replay(session, graph, operation, payload):
    receipt = await session.scalar(select(LearningPlanRequest).where(
        LearningPlanRequest.graph_id == graph.id, LearningPlanRequest.operation == operation,
        LearningPlanRequest.request_id == payload.request_id))
    if receipt:
        if receipt.request_hash != _hash(payload):
            raise AppError("IDEMPOTENCY_CONFLICT", "同一 request_id 不能绑定不同规划请求。", 409)
        if operation == "generate":
            run = await session.get(ExecutionRun, receipt.result_refs["run_id"])
            await require_run_access(session, run)
            return serialize(run)
        return await _pack(session, graph, receipt.result_refs)
    return None


def _receipt(session, graph, workspace, operation, payload, refs):
    session.add(LearningPlanRequest(graph_id=graph.id, session_id=workspace.session_id,
        operation=operation, request_id=payload.request_id, request_hash=_hash(payload), result_refs=refs))


@router.get("/graphs/{graph_id}/planning")
async def get_planning(graph_id: str, session: SessionDep):
    graph, _ = await _graph(session, graph_id)
    workspace = await session.get(LearningPlanWorkspace, graph.id)
    if workspace:
        await _theme(session, workspace, graph)
    return await _pack(session, graph, _refs(workspace) if workspace else None)


@router.post("/graphs/{graph_id}/planning")
async def start_planning(graph_id: str, payload: PlanningStart, session: SessionDep):
    async with write_transaction(session):
        return await _start_planning(graph_id, payload, session)


async def _start_planning(graph_id: str, payload: PlanningStart, session: SessionDep):
    graph, space = await _graph(session, graph_id, write=True)
    replay = await _replay(session, graph, "start", payload)
    if replay is not None:
        return replay
    workspace = await session.get(LearningPlanWorkspace, graph.id)
    if (workspace.revision if workspace else 0) != payload.expected_revision:
        _conflict(workspace)
    if workspace and not payload.start_new_session:
        await _theme(session, workspace, graph)
    else:
        await _version(session, graph, graph.active_version_id, reference=True)
        theme = Session(project_id=space.project_id, space_id=space.id, title="路线共创 · " + graph.title[:180],
            status="active", revision=1, current_focus={"kind": "space", "space_id": space.id})
        session.add(theme)
        await session.flush()
        session.add(SessionAssociation(session_id=theme.id, space_id=space.id))
        session.add(LearningPlanSession(session_id=theme.id, graph_id=graph.id,
            started_from_version_id=graph.active_version_id))
        await retain_content(session, "session", theme)
        if workspace:
            await _advance(session, workspace, session_id=theme.id, candidate_version_id=graph.active_version_id,
                           base_active_version_id=graph.active_version_id)
        else:
            workspace = LearningPlanWorkspace(graph_id=graph.id, session_id=theme.id, revision=1,
                candidate_version_id=graph.active_version_id, base_active_version_id=graph.active_version_id)
            session.add(workspace)
            await session.flush()
    refs = _refs(workspace)
    _receipt(session, graph, workspace, "start", payload, refs)
    await session.commit()
    return await _pack(session, graph, refs)


async def _save(session, graph, workspace, payload, *, source="manual", source_version=None):
    from src.learning.router import GraphCandidate, create_graph_candidate
    raw = GraphCandidate(base_version_id=workspace.base_active_version_id,
        nodes=[item.model_dump() for item in payload.nodes], edges=[item.model_dump() for item in payload.edges])
    detail = await create_graph_candidate(graph.id, raw, session, source=source, commit=False,
                                          source_version=source_version)
    version = await session.get(LearningGraphVersion, detail["id"])
    version.goal = payload.goal
    await _advance(session, workspace, candidate_version_id=version.id)
    return version, detail


@router.post("/graphs/{graph_id}/planning/candidates", status_code=201)
async def save_candidate(graph_id: str, payload: PlanningCandidate, session: SessionDep):
    async with write_transaction(session):
        return await _save_candidate(graph_id, payload, session)


async def _save_candidate(graph_id: str, payload: PlanningCandidate, session: SessionDep):
    graph, _ = await _graph(session, graph_id, write=True)
    replay = await _replay(session, graph, "candidate", payload)
    if replay is not None:
        return replay
    workspace = await session.get(LearningPlanWorkspace, graph.id)
    _check(workspace, graph, payload.expected_revision)
    await _theme(session, workspace, graph, write=True)
    source = await _version(session, graph, payload.source_candidate_version_id, reference=True)
    await _save(session, graph, workspace, payload, source_version=source)
    refs = _refs(workspace)
    _receipt(session, graph, workspace, "candidate", payload, refs)
    await session.commit()
    return await _pack(session, graph, refs)


async def resolve_planning_context(session, theme, *, write=True):
    """Return trusted selected content; caller focus and JSON never supply graph data."""
    binding = await session.get(LearningPlanSession, theme.id)
    if not binding:
        return None
    graph, _ = await _graph(session, binding.graph_id)
    workspace = await session.get(LearningPlanWorkspace, graph.id)
    if not workspace or workspace.session_id != theme.id:
        raise AppError("PLANNING_CONFLICT", "此讨论已是历史；请在当前规划讨论中继续。", 409)
    await _theme(session, workspace, graph, write=write)
    _check(workspace, graph, workspace.revision)
    from src.learning.router import _version_detail
    candidate = await _version(session, graph, workspace.candidate_version_id, reference=True)
    active = await _version(session, graph, workspace.base_active_version_id, reference=True)
    return {"graph_id": graph.id, "revision": workspace.revision,
            "base_active_version_id": workspace.base_active_version_id,
            "candidate": await _version_detail(session, candidate) if candidate else None,
            "active_version": await _version_detail(session, active) if active else None}


async def _freeze_discussion(session, session_id):
    """Freeze a bounded visible conversation, without importing drafts or nested snapshots."""
    rows = list(await session.scalars(select(Message).where(
        Message.session_id == session_id, Message.role.in_(["user", "assistant"])
    ).order_by(Message.seq.desc()).limit(41)))
    remaining = 32_000
    discussion = []
    truncated = len(rows) > 40
    for message in rows[:40]:
        if remaining <= 0:
            truncated = True
            break
        value = await public_message(session, message)
        content = value["content"]
        if len(content) > remaining:
            content = content[:remaining]
            truncated = True
        discussion.append({"message_id": message.id, "role": message.role, "content": content})
        remaining -= len(content)
    return list(reversed(discussion)), truncated


async def _add_discussion_message(session, run, role, content, *, request_id=None):
    seq = await session.scalar(select(func.coalesce(func.max(Message.seq), 0) + 1).where(
        Message.session_id == run.session_id))
    message = Message(session_id=run.session_id, seq=seq, context_snapshot_id=run.context_snapshot_id,
        request_id=request_id, role=role, content=content, run_id=run.id)
    session.add(message)
    await session.flush()
    return message


async def _clear_sent_draft(session, session_id, expected_revision):
    if expected_revision is None:
        return
    draft = await session.scalar(select(SessionDraft).where(
        SessionDraft.session_id == session_id, SessionDraft.kind == "message_composer",
        SessionDraft.target_id == "default"))
    if draft is None and expected_revision == 0:
        session.add(SessionDraft(session_id=session_id, kind="message_composer", target_id="default",
            content="", revision=1))
    elif draft is not None and draft.revision == expected_revision:
        draft.content = ""
        draft.revision += 1


@router.post("/graphs/{graph_id}/planning/generate", status_code=201)
async def generate_candidate(graph_id: str, payload: PlanningGenerate, session: SessionDep):
    from src.agents.context import freeze_context
    from src.learning.router import _version_detail

    await begin_immediate(session)
    graph, space = await _graph(session, graph_id, write=True)
    replay = await _replay(session, graph, "generate", payload)
    if replay is not None:
        return replay
    workspace = await session.get(LearningPlanWorkspace, graph.id)
    _check(workspace, graph, payload.expected_revision)
    await _theme(session, workspace, graph, write=True)
    candidate = await _version(session, graph, payload.candidate_version_id, reference=True)
    project = await session.get(Project, space.project_id)
    goal = ((candidate.goal if candidate else None) or graph.goal or project.goal or payload.feedback).strip()
    if not goal:
        raise AppError("INPUT_INVALID", "请描述你本次的学习目标。", 422)
    message_request_id = f"plan-gen:{payload.request_id}"
    if payload.record_in_discussion:
        active_run = await session.scalar(select(ExecutionRun.id).where(
            ExecutionRun.session_id == workspace.session_id,
            ExecutionRun.kind.in_(("graph_generate", "chat")),
            ExecutionRun.status.in_(("queued", "running", "awaiting_approval", "awaiting_review")),
            ExecutionRun.cancel_requested.is_(False),
        ).limit(1))
        if active_run:
            raise AppError("session_busy", "此讨论已有进行中的任务，请等待完成或取消后再发送。", 409)
        if await session.scalar(select(Message.id).where(
            Message.session_id == workspace.session_id, Message.request_id == message_request_id,
        )):
            raise AppError("REQUEST_ID_CONFLICT", "此讨论已使用该请求编号。", 409)
    snapshot = await freeze_context(session, space.project_id, space.id, workspace.session_id,
                                    source="graph_planning")
    agent = await resolve_agent(session, "tutor")
    run = await create_run(session, space.project_id, "graph_generate", {
        "graph_id": graph.id, "goal": goal, "base_version_id": workspace.base_active_version_id,
        "session_id": workspace.session_id, "planning_revision": workspace.revision,
        "candidate_version_id": payload.candidate_version_id, "feedback": payload.feedback,
        "planning_request_id": payload.request_id,
        **({"record_in_discussion": True} if payload.record_in_discussion else {}),
    }, session_id=workspace.session_id, context_snapshot_id=snapshot.id, agent_definition_id=agent.id)
    if payload.record_in_discussion:
        await _add_discussion_message(session, run, "user", payload.feedback, request_id=message_request_id)
        await _clear_sent_draft(session, workspace.session_id, payload.expected_draft_revision)
    # Freeze the explicit selected candidate and the visible discussion, including this send.
    planning = dict(snapshot.resolved_context["planning"])
    planning["candidate"] = await _version_detail(session, candidate) if candidate else None
    planning["discussion"], planning["discussion_truncated"] = await _freeze_discussion(session, workspace.session_id)
    snapshot.resolved_context = {**snapshot.resolved_context, "planning": planning}
    _receipt(session, graph, workspace, "generate", payload, {"run_id": run.id})
    await session.commit()
    return serialize(run)


async def validate_generated_candidate(session, run, parsed):
    from src.learning.router import GraphCandidate, validate_graph_candidate

    data = run.input_data
    planned = data.get("planning_revision") is not None
    if not isinstance(parsed, dict) or (planned and set(parsed) - {"goal", "nodes", "edges"}):
        raise AppError("MODEL_OUTPUT_INVALID", "模型路线包含未支持的字段。", 502)
    nodes = parsed.get("nodes")
    if isinstance(nodes, list):
        nodes = [dict(node) if isinstance(node, dict) else node for node in nodes]
        for node in nodes:
            if isinstance(node, dict) and isinstance(node.get("knowledge_points"), list):
                node["knowledge_points"] = [
                    point.strip() if isinstance(point, str) else point
                    for point in node["knowledge_points"] if not isinstance(point, str) or point.strip()
                ]
    edges = parsed.get("edges")
    if edges is None:
        edges = []
    try:
        if planned:
            payload = PlanningCandidate(expected_revision=data["planning_revision"],
                source_candidate_version_id=data.get("candidate_version_id"), request_id=run.id,
                goal=parsed.get("goal", data["goal"]), nodes=nodes, edges=edges)
        else:
            # Preserve the older endpoint's node fields and default missing client keys.
            if isinstance(nodes, list):
                nodes = [
                    {"client_key": str(node.get("client_key") or f"node-{index}"), "node_id": node.get("node_id"),
                     "title": node.get("title"), "objective": node.get("objective"),
                     "knowledge_points": node.get("knowledge_points", [])}
                    if isinstance(node, dict) else node for index, node in enumerate(nodes)
                ]
            payload = GraphCandidate(base_version_id=data.get("base_version_id"), nodes=nodes, edges=edges)
        await validate_graph_candidate(session, payload, graph_id=data["graph_id"], project_id=run.project_id)
    except ValidationError:
        raise AppError("MODEL_OUTPUT_INVALID", "模型路线不符合有界节点/关系合同。", 502) from None
    except AppError as exc:
        if exc.code != "GRAPH_INVALID":
            raise
        raise AppError("MODEL_OUTPUT_INVALID", "模型路线不符合节点与依赖关系规则。", 502) from None
    return payload


def _candidate_summary(version, detail, previous):
    def node_content(route):
        return {node["node_id"]: (node["title"], node["objective"], node["knowledge_points"])
                for node in route.get("nodes", [])}

    def relationships(route):
        return {(edge["source_node_id"], edge["target_node_id"], edge["kind"])
                for edge in route.get("edges", [])}

    before, after = node_content(previous), node_content(detail)
    old_edges, new_edges = relationships(previous), relationships(detail)
    modified = sum(before[key] != after[key] for key in before.keys() & after.keys())
    return (
        f"已生成路线版本 {version.version}。\n目标：{version.goal}\n"
        f"包含 {len(after)} 个节点、{len(new_edges)} 条关系。"
        f"与本次基线相比，节点新增 {len(after.keys() - before.keys())}、修改 {modified}、"
        f"移除 {len(before.keys() - after.keys())}；关系新增 {len(new_edges - old_edges)}、"
        f"移除 {len(old_edges - new_edges)}。"
    )


async def apply_generated_candidate(session, run, parsed):
    """Publish a validated candidate and the discussion reply under the same CAS."""
    payload = parsed if isinstance(parsed, PlanningCandidate) else await validate_generated_candidate(session, run, parsed)
    graph, _ = await _graph(session, run.input_data["graph_id"], write=True)
    await session.refresh(run)
    if run.cancel_requested or run.status in {"cancelled", "interrupted", "failed"}:
        raise asyncio.CancelledError()
    workspace = await session.get(LearningPlanWorkspace, graph.id)
    _check(workspace, graph, run.input_data["planning_revision"])
    theme = await _theme(session, workspace, graph, write=True)
    if theme.id != run.session_id or run.input_data["base_version_id"] != graph.active_version_id:
        _conflict(workspace, "Planning Session or active baseline changed after generation.")
    await require_run_access(session, run, action="reference")
    source = await _version(session, graph, run.input_data.get("candidate_version_id"), reference=True)
    version, detail = await _save(session, graph, workspace, payload, source="model", source_version=source)
    _receipt(session, graph, workspace, "model-result", payload, _refs(workspace))
    result = {"graph_id": graph.id, "graph_version_id": version.id, "goal": version.goal,
              "status": "draft", "planning_revision": workspace.revision}
    if run.input_data.get("record_in_discussion"):
        snapshot = await session.get(ContextSnapshot, run.context_snapshot_id)
        planning = snapshot.resolved_context["planning"]
        previous = planning["candidate"] or planning["active_version"] or {}
        message = await _add_discussion_message(session, run, "assistant", _candidate_summary(version, detail, previous))
        result["message_id"] = message.id
    return result


@router.post("/graphs/{graph_id}/planning/decision")
async def decide_candidate(graph_id: str, payload: PlanningDecision, session: SessionDep):
    async with write_transaction(session):
        return await _decide_candidate(graph_id, payload, session)


async def _decide_candidate(graph_id: str, payload: PlanningDecision, session: SessionDep):
    from src.learning.router import GraphDecision, decide_graph_version
    graph, _ = await _graph(session, graph_id, write=True)
    workspace = await session.get(LearningPlanWorkspace, graph.id)
    version = await _version(session, graph, payload.candidate_version_id, reference=True)
    if not workspace:
        _conflict(workspace)
    await _theme(session, workspace, graph, write=True)
    if payload.expected_active_version_id != version.base_version_id:
        _conflict(workspace, "The candidate decision baseline does not match its frozen active baseline.")
    # Exact repeat after a successful decision is harmless; it cannot change a goal.
    desired = "confirmed" if payload.decision == "confirm" else "rejected"
    if (workspace.revision == payload.expected_revision + 1 and workspace.candidate_version_id == version.id
            and version.status == desired and (desired == "rejected" or graph.active_version_id == version.id)):
        return await _pack(session, graph, _refs(workspace))
    _check(workspace, graph, payload.expected_revision)
    if version.id != workspace.candidate_version_id:
        _conflict(workspace, "Only the current editing candidate may be decided.")
    await decide_graph_version(version.id, GraphDecision(decision=payload.decision,
        expected_active_version_id=payload.expected_active_version_id), session, commit=False)
    await _advance(session, workspace, base_active_version_id=graph.active_version_id)
    await session.commit()
    return await _pack(session, graph, _refs(workspace))
