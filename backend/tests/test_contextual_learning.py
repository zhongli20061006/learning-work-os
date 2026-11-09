"""Frozen Session context is scoped to confirmed object versions and approved memory."""

import hashlib
import importlib
import json
import sqlite3
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, func, select

from src.database import Database
from src.dependencies import get_session
from src.errors import AppError
from src.models import ContextSnapshot, ExecutionRun, Message, Session
from src.runtime.domain_handlers import model_input


@pytest.fixture
async def context_client(tmp_path):
    database = Database(f"sqlite+aiosqlite:///{(tmp_path / 'context.db').as_posix()}")
    await database.create_tables()
    app = FastAPI()
    app.state.db = database
    app.state.settings = SimpleNamespace(data_dir=tmp_path / "data")
    for name in (
        "identity", "projects", "spaces", "sessions", "learning",
        "practices", "materials", "memory", "work", "navigator", "runtime",
        "model_gateway",
    ):
        router = importlib.import_module(f"src.{name}.router").router
        app.include_router(router, prefix="/api/v1")
    app.include_router(importlib.import_module("src.content_sharing").router, prefix="/api/v1")

    async def isolated_session():
        async with database.session() as session:
            yield session

    app.dependency_overrides[get_session] = isolated_session

    @app.exception_handler(AppError)
    async def app_error(_request, exc):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1") as client:
        client.context_db = database
        yield client
    await database.close()


async def create_project_and_space(client):
    response = await client.post("/projects", json={"title": "Python", "goal": "Learn functions"})
    assert response.status_code == 201, response.text
    project = response.json()
    spaces = (await client.get(f"/projects/{project['id']}/spaces")).json()
    return project, next(space for space in spaces if "learning" in space["capabilities"])


async def create_node(client, space):
    graph = (await client.get(f"/spaces/{space['id']}/graph")).json()["graph"]
    candidate = await client.post(f"/graphs/{graph['id']}/versions", json={
        "base_version_id": None,
        "nodes": [{"client_key": "function", "title": "Functions",
                   "objective": "Write a function with a clear return value",
                   "knowledge_points": ["parameters", "return"]}],
        "edges": [],
    })
    assert candidate.status_code == 201, candidate.text
    version = candidate.json()
    confirmed = await client.post(f"/graph-versions/{version['id']}/decision", json={
        "decision": "confirm", "expected_active_version_id": None,
    })
    assert confirmed.status_code == 200, confirmed.text
    return graph, confirmed.json(), confirmed.json()["nodes"][0]


@pytest.mark.parametrize("unavailable", [False, True])
async def test_legacy_focus_is_canonical_in_all_session_reads_without_database_writes(context_client, unavailable):
    project, space = await create_project_and_space(context_client)
    _graph, version, node = await create_node(context_client, space)
    created = (await context_client.post(f"/spaces/{space['id']}/sessions", json={"title": "Old node history"})).json()["session"]
    legacy = {"type": "node", "graph_version_id": version["id"],
              "node_id": node["node_id"], "node_revision_id": node["node_revision_id"]}
    if unavailable:
        legacy = {"type": "space", "space_id": space["id"], "context_unavailable": True}
    async with context_client.context_db.session() as session:
        theme = await session.get(Session, created["id"])
        theme.current_focus, theme.revision, theme.status = legacy, 7, "paused"
        snapshot = ContextSnapshot(project_id=project["id"], space_id=space["id"], session_id=theme.id,
                                   scope="session", focus=legacy, resolved_context={}, evidence_refs=[])
        session.add(snapshot)
        await session.flush()
        session.add(Message(session_id=theme.id, seq=1, context_snapshot_id=snapshot.id,
                            role="user", content="Preserve my original question"))
        await session.commit()

    database_path = context_client.context_db.engine.url.database

    def database_digest():
        with sqlite3.connect(f"file:{database_path}?mode=ro", uri=True) as connection:
            return hashlib.sha256("\n".join(connection.iterdump()).encode()).hexdigest()

    before = database_digest()
    writes = []

    def detect_write(_connection, _cursor, statement, _parameters, _context, _many):
        if statement.split(maxsplit=1)[0].upper() in {"INSERT", "UPDATE", "DELETE", "REPLACE", "CREATE", "DROP", "ALTER"}:
            writes.append(statement)

    event.listen(context_client.context_db.engine.sync_engine, "before_cursor_execute", detect_write)
    try:
        detail = await context_client.get(f"/sessions/{created['id']}")
        listing = await context_client.get(f"/spaces/{space['id']}/sessions")
        project_overview = await context_client.get(f"/projects/{project['id']}/overview")
        space_overview = await context_client.get(f"/spaces/{space['id']}/overview")
        shared = await context_client.get(f"/shared-content/session/{created['id']}")
        candidates = await context_client.get("/shared-content", params={"kind": "session"})
        messages = await context_client.get(f"/sessions/{created['id']}/messages")
    finally:
        event.remove(context_client.context_db.engine.sync_engine, "before_cursor_execute", detect_write)
    for response in (detail, listing, project_overview, space_overview, shared, candidates, messages):
        assert response.status_code == 200, response.text
    assert writes == []
    assert database_digest() == before
    canonical = {key: value for key, value in legacy.items() if key != "type"}
    canonical["kind"] = legacy["type"]
    themes = [detail.json()["session"], listing.json()[0], project_overview.json()["recent_sessions"][0],
              space_overview.json()["sessions"][0], shared.json()["content"], candidates.json()[0]["content"]]
    for theme in themes:
        assert theme["current_focus"] == canonical
        assert (theme["id"], theme["revision"], theme["status"]) == (created["id"], 7, "paused")
    assert detail.json()["focus"] == canonical
    assert messages.json()[0]["content"] == "Preserve my original question"
    async with context_client.context_db.session() as session:
        assert (await session.get(Session, created["id"])).current_focus == legacy
        assert (await session.get(ContextSnapshot, snapshot.id)).focus == legacy


async def test_legacy_focus_cannot_bind_a_node_from_another_space(context_client):
    _project, space = await create_project_and_space(context_client)
    _other_project, other_space = await create_project_and_space(context_client)
    _graph, version, node = await create_node(context_client, other_space)
    async with context_client.context_db.session() as session:
        before = await session.scalar(select(func.count()).select_from(ContextSnapshot))
    response = await context_client.post(f"/spaces/{space['id']}/sessions", json={
        "focus": {"type": "node", "graph_version_id": version["id"],
                  "node_id": node["node_id"], "node_revision_id": node["node_revision_id"]},
    })
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CONTEXT_UNAVAILABLE"
    async with context_client.context_db.session() as session:
        assert await session.scalar(select(func.count()).select_from(ContextSnapshot)) == before
        assert await session.scalar(select(func.count()).select_from(Session)) == 0


async def test_space_session_and_manual_graph_creation_retain_origin_without_ai(context_client):
    from src.models import Message, Session, SessionAssociation

    project, space = await create_project_and_space(context_client)
    response = await context_client.post(f"/spaces/{space['id']}/sessions", json={"title": "Manual session"})
    assert response.status_code == 201, response.text
    created = response.json()["session"]
    assert created["project_id"] == project["id"] and created["space_id"] == space["id"]
    assert created["revision"] == 1 and created["status"] == "active"
    assert (await context_client.get(f"/sessions/{created['id']}")).json()["session"] == created
    async with context_client.context_db.session() as session:
        assert await session.scalar(select(func.count()).select_from(ExecutionRun)) == 0
        assert await session.scalar(select(func.count()).select_from(Message)) == 0
        assert (await session.get(Session, created["id"])).revision == 1
        associations = list(await session.scalars(select(SessionAssociation).where(SessionAssociation.session_id == created["id"])))
        assert len(associations) == 1 and associations[0].space_id == space["id"]
    assert (await context_client.delete(f"/projects/{project['id']}")).status_code == 409

    graph_project, graph_space = await create_project_and_space(context_client)
    graph, version, first_node = await create_node(context_client, graph_space)
    candidate = await context_client.post(f"/graphs/{graph['id']}/versions", json={
        "base_version_id": version["id"],
        "nodes": [{"client_key": "existing", "node_id": first_node["node_id"],
                   "title": first_node["title"], "objective": first_node["objective"],
                   "knowledge_points": first_node["knowledge_points"]},
                  {"client_key": "new", "title": "Types", "objective": "Explain types"}],
        "edges": [{"source_key": "existing", "target_key": "new", "kind": "prerequisite"}],
    })
    assert candidate.status_code == 201, candidate.text
    draft = candidate.json()
    assert draft["status"] == "draft" and len(draft["nodes"]) == 2
    assert (await context_client.get(f"/spaces/{graph_space['id']}/graph")).json()["active_version"]["id"] == version["id"]
    assert (await context_client.delete(f"/projects/{graph_project['id']}")).status_code == 409


async def test_session_focus_freezes_confirmed_learning_node_and_mastery(context_client):
    _project, space = await create_project_and_space(context_client)
    graph, version, node = await create_node(context_client, space)
    response = await context_client.post(f"/spaces/{space['id']}/sessions", json={
        "title": "Function practice",
        "focus": {"kind": "node", "space_id": space["id"],
                  "graph_version_id": version["id"], "node_id": node["node_id"],
                  "node_revision_id": node["node_revision_id"]},
    })
    assert response.status_code == 201, response.text
    session = response.json()["session"]
    assert session["current_focus"]["node_id"] == node["node_id"]
    assert response.json()["focus"]["graph_version_id"] == version["id"]

    async with context_client.context_db.session() as db_session:
        snapshots = list(await db_session.scalars(select(ContextSnapshot)))
        assert len(snapshots) == 1
        frozen = snapshots[0]
        assert frozen.session_id == session["id"]
        assert frozen.focus["graph_version_id"] == version["id"]
        assert frozen.resolved_context["node"]["title"] == "Functions"
        assert frozen.resolved_context["mastery"] == {"level": "unknown", "revision": 0}
        assert frozen.resolved_context["graph"]["id"] == graph["id"]


async def test_chat_freezes_selected_evidence_project_mastery_and_tutor_role(context_client):
    from src.identity.service import ensure_identity
    from src.models import AgentDefinition, Assessment, MasteryState, SessionEvidence, Space

    project, space = await create_project_and_space(context_client)
    _graph, version, node = await create_node(context_client, space)
    session_response = await context_client.post(f"/spaces/{space['id']}/sessions", json={
        "title": "Scoped tutor",
        "focus": {"kind": "node", "graph_version_id": version["id"],
                  "node_id": node["node_id"], "node_revision_id": node["node_revision_id"]},
    })
    assert session_response.status_code == 201, session_response.text
    theme = session_response.json()["session"]

    async with context_client.context_db.session() as db_session:
        user, _workspace = await ensure_identity(db_session)
        db_session.add_all([
            MasteryState(project_id=project["id"], user_id=user.id, node_id=node["node_id"],
                         competency_version=1, scope_key="general", level="mastered", revision=4),
            MasteryState(project_id=project["id"], user_id=user.id, node_id=node["node_id"],
                         competency_version=1, scope_key=f"project:{project['id']}", level="learning", revision=2),
        ])
        evidence = Assessment(
            project_id=project["id"], node_id=node["node_id"],
            node_revision_id=node["node_revision_id"], kind="self_report",
            findings={"summary": "User selected evidence"}, confirmed_by_user=True,
            confirmation_revision=3,
        )
        db_session.add(evidence)
        await db_session.flush()
        db_session.add(SessionEvidence(session_id=theme["id"], assessment_id=evidence.id))
        (await db_session.get(Session, theme["id"])).revision += 1
        combined_space = await db_session.get(Space, space["id"])
        combined_space.capabilities = ["learning", "work"]
        await db_session.commit()
        evidence_id = evidence.id
        theme["revision"] += 1

    sent = await context_client.post(f"/sessions/{theme['id']}/messages", json={
        "content": "Explain this node", "request_id": "scoped-context-one",
        "expected_session_revision": theme["revision"],
    })
    assert sent.status_code == 201, sent.text
    async with context_client.context_db.session() as db_session:
        run = await db_session.get(ExecutionRun, sent.json()["run"]["id"])
        snapshot = await db_session.get(ContextSnapshot, run.context_snapshot_id)
        agent = await db_session.get(AgentDefinition, run.agent_definition_id)
        assert snapshot.resolved_context["mastery"] == {"level": "learning", "revision": 2}
        assert [item["assessment_id"] for item in snapshot.evidence_refs] == [evidence_id]
        assert snapshot.evidence_refs[0]["confirmation_revision"] == 3
        assert agent.role == "tutor"
        (await db_session.get(Assessment, evidence_id)).confirmed_by_user = False
        snapshots_before = await db_session.scalar(select(func.count()).select_from(ContextSnapshot))
        runs_before = await db_session.scalar(select(func.count()).select_from(ExecutionRun))
        messages_before = await db_session.scalar(select(func.count()).select_from(Message))
        await db_session.commit()

    refused = await context_client.post(f"/sessions/{theme['id']}/messages", json={
        "content": "Use the revoked evidence", "request_id": "scoped-context-two",
        "expected_session_revision": theme["revision"],
    })
    assert refused.status_code == 409, refused.text
    async with context_client.context_db.session() as db_session:
        assert await db_session.scalar(select(func.count()).select_from(ContextSnapshot)) == snapshots_before
        assert await db_session.scalar(select(func.count()).select_from(ExecutionRun)) == runs_before
        assert await db_session.scalar(select(func.count()).select_from(Message)) == messages_before


async def test_node_session_focus_switches_between_confirmed_node_revisions(context_client):
    project, space = await create_project_and_space(context_client)
    graph, version, node = await create_node(context_client, space)
    second = await context_client.post(f"/graphs/{graph['id']}/versions", json={
        "base_version_id": version["id"],
        "nodes": [{"client_key": "types", "title": "Types", "objective": "Explain types",
                   "knowledge_points": ["ints"]}],
        "edges": [],
    })
    assert second.status_code == 201, second.text
    second_version = (await context_client.post(f"/graph-versions/{second.json()['id']}/decision", json={
        "decision": "confirm", "expected_active_version_id": version["id"],
    })).json()
    second_node = second_version["nodes"][0]

    created = await context_client.post(f"/spaces/{space['id']}/sessions", json={
        "title": "Node learning", "focus": {"kind": "node", "graph_version_id": version["id"],
                                             "node_id": node["node_id"],
                                             "node_revision_id": node["node_revision_id"]},
    })
    assert created.status_code == 201, created.text
    session = created.json()["session"]
    assert session["current_focus"]["kind"] == "node"

    # Re-entering node learning points the same Session at another confirmed node.
    moved = await context_client.patch(f"/sessions/{session['id']}", json={
        "focus": {"kind": "node", "graph_version_id": second_version["id"],
                  "node_id": second_node["node_id"],
                  "node_revision_id": second_node["node_revision_id"]},
        "expected_revision": session["revision"],
    })
    assert moved.status_code == 200, moved.text
    moved_session = moved.json()
    assert moved_session["current_focus"]["node_id"] == second_node["node_id"]
    assert moved_session["current_focus"]["graph_version_id"] == second_version["id"]
    assert moved_session["current_focus"]["node_revision_id"] == second_node["node_revision_id"]
    assert moved_session["revision"] == session["revision"] + 1

    # The client cannot smuggle server-owned or unknown fields into the focus.
    rejected = await context_client.patch(f"/sessions/{session['id']}", json={
        "focus": {"kind": "node", "graph_version_id": second_version["id"],
                  "node_id": second_node["node_id"],
                  "node_revision_id": second_node["node_revision_id"],
                  "revision": 99, "context_unavailable": False},
        "expected_revision": moved_session["revision"],
    })
    assert rejected.status_code == 200, rejected.text
    assert set(rejected.json()["current_focus"]) == {
        "kind", "space_id", "graph_version_id", "node_id", "node_revision_id",
    }
    reloaded = (await context_client.get(f"/sessions/{session['id']}")).json()
    assert reloaded["focus"]["node_id"] == second_node["node_id"]
    assert reloaded["session"]["revision"] == moved_session["revision"] + 1
    async with context_client.context_db.session() as db_session:
        stored = (await db_session.get(Session, session["id"])).current_focus
    assert "revision" not in stored and "context_unavailable" not in stored

    # A node from another Space's confirmed version cannot be focused here.
    other_project, other_space = await create_project_and_space(context_client)
    _other_graph, other_version, other_node = await create_node(context_client, other_space)
    crossed = await context_client.patch(f"/sessions/{session['id']}", json={
        "focus": {"kind": "node", "graph_version_id": other_version["id"],
                  "node_id": other_node["node_id"],
                  "node_revision_id": other_node["node_revision_id"]},
        "expected_revision": reloaded["session"]["revision"],
    })
    assert crossed.status_code == 404, crossed.text
    assert (await context_client.get(f"/sessions/{session['id']}")).json()["focus"]["node_id"] == second_node["node_id"]

    stale = await context_client.patch(f"/sessions/{session['id']}", json={
        "focus": {"kind": "node", "graph_version_id": version["id"], "node_id": node["node_id"],
                  "node_revision_id": node["node_revision_id"]},
        "expected_revision": session["revision"],
    })
    assert stale.status_code == 409, stale.text
    async with context_client.context_db.session() as db_session:
        snapshots = list(await db_session.scalars(select(ContextSnapshot).where(
            ContextSnapshot.session_id == session["id"])))
    # A rejected focus change never reaches a snapshot; the stale revision is dropped.
    assert [snapshot.focus["node_id"] for snapshot in snapshots] == [
        node["node_id"], second_node["node_id"], second_node["node_id"],
    ]
    assert all(set(snapshot.focus) == {
        "kind", "space_id", "graph_version_id", "node_id", "node_revision_id",
    } for snapshot in snapshots)


async def test_model_input_uses_only_confirmed_memory_and_never_practice_answers(context_client):
    project, space = await create_project_and_space(context_client)
    practice_response = await context_client.post(f"/spaces/{space['id']}/practices", json={
        "type": "coding", "title": "Add values", "instructions": "Implement add",
        "coding_config": {"language": "python", "starter_code": "def add(a, b): pass",
                           "solution": "SECRET_SOLUTION", "test_code": "SECRET_TEST_SOURCE"},
    })
    assert practice_response.status_code == 201, practice_response.text
    practice = practice_response.json()
    session_response = await context_client.post(f"/spaces/{space['id']}/sessions", json={
        "title": "Add values", "focus": {"kind": "practice", "practice_id": practice["id"]},
    })
    assert session_response.status_code == 201, session_response.text
    session = session_response.json()["session"]

    pending = await context_client.post(f"/projects/{project['id']}/memory-candidates", json={"request_id": "candidate-389",
        "layer": "project", "content": "PENDING_MEMORY",
    })
    confirmed = await context_client.post(f"/projects/{project['id']}/memory-candidates", json={"request_id": "candidate-392",
        "layer": "project", "content": "CONFIRMED_MEMORY",
    })
    assert pending.status_code == confirmed.status_code == 201
    await context_client.post(f"/memory-candidates/{confirmed.json()['id']}/decision", json={"decision": "confirm", "expected_revision": 1, "request_id": "confirm"})

    sent = await context_client.post(f"/sessions/{session['id']}/messages", json={
        "content": "Give me a hint", "request_id": "one", "expected_session_revision": session["revision"],
    })
    assert sent.status_code == 201, sent.text
    async with context_client.context_db.session() as db_session:
        run = await db_session.get(ExecutionRun, sent.json()["run"]["id"])
    payload = await model_input(SimpleNamespace(db=context_client.context_db), run)
    serialized = json.dumps(payload, ensure_ascii=False)
    assert "CONFIRMED_MEMORY" in serialized
    for private_value in ("PENDING_MEMORY", "SECRET_SOLUTION", "SECRET_TEST_SOURCE"):
        assert private_value not in serialized
    context = json.loads(payload["input"][0]["content"].split("\n", 1)[1])
    assert context["frozen_context"]["practice"]["id"] == practice["id"]


async def test_evidence_selection_validates_without_creating_a_context_snapshot(context_client):
    project, space = await create_project_and_space(context_client)
    created = await context_client.post(f"/spaces/{space['id']}/sessions", json={"title": "Evidence"})
    assert created.status_code == 201
    session = created.json()["session"]
    async with context_client.context_db.session() as db_session:
        before = await db_session.scalar(select(func.count()).select_from(ContextSnapshot))
    response = await context_client.patch(f"/sessions/{session['id']}/evidence", json={
        "assessment_ids": [], "expected_revision": session["revision"],
    })
    assert response.status_code == 200, response.text
    async with context_client.context_db.session() as db_session:
        after = await db_session.scalar(select(func.count()).select_from(ContextSnapshot))
    assert after == before == 0


GENERATED_EXERCISE = json.dumps(
    {
        "title": "Functions practice",
        "instructions": "Implement the function described by the node objective",
        "starter_code": "def add(a, b):\n    pass\n",
        "solution": "def add(a, b):\n    return a + b\n",
        "test_code": (
            "import unittest\nfrom solution import add\n"
            "class TestAdd(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(1, 2), 3)\n"
        ),
    }
)


def exercise_stream(text):
    events = [
        {"type": "response.output_text.delta", "delta": text},
        {
            "type": "response.completed",
            "response": {
                "id": "provider-node-practice",
                "status": "completed",
                "output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}],
                "usage": {"input_tokens": 30, "output_tokens": 20},
            },
        },
    ]
    return "".join("event: " + event["type"] + "\ndata: " + json.dumps(event) + "\n\n" for event in events)


async def generate_from_material(client, tmp_path, project, space, body):
    """Request a generated practice and execute the queued run to completion."""
    from src.model_gateway.service import Gateway
    from src.runtime.worker import Worker

    source = tmp_path / "generated-source"
    source.mkdir(exist_ok=True)
    (source / "main.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    imported = await client.post(f"/spaces/{space['id']}/materials/import", json={"path": str(source)})
    assert imported.status_code == 201, imported.text
    material = imported.json()
    requested = await client.post(
        f"/materials/{material['id']}/practices/generate",
        json={"space_id": space["id"], "path": "main.py", "goal": "Practise functions", **body},
    )
    if requested.status_code != 201:
        return requested, None, None
    requests = []

    def response(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, text=exercise_stream(GENERATED_EXERCISE))

    gateway = Gateway(client.context_db, api_key="test", transport=httpx.MockTransport(response))
    worker = Worker(client.context_db, data_dir=tmp_path, gateway=gateway)
    assert await worker.claim() == requested.json()["id"]
    await worker.execute(requested.json()["id"])
    async with client.context_db.session() as db_session:
        run = await db_session.get(ExecutionRun, requested.json()["id"])
    return requested, run, requests


async def test_generated_practice_from_node_is_bound_to_that_node(context_client, tmp_path):
    """A practice requested from a capability node must persist the node binding
    and appear in that node's panel."""
    from src.models import Practice

    project, space = await create_project_and_space(context_client)
    _graph, version, node = await create_node(context_client, space)

    _requested, run, requests = await generate_from_material(
        context_client,
        tmp_path,
        project,
        space,
        {"node_id": node["node_id"], "node_revision_id": node["node_revision_id"]},
    )
    assert run.status == "succeeded", run.error
    node_request = json.loads(requests[0]["input"][-1]["content"])
    assert node_request["node_id"] == node["node_id"]
    assert node_request["node_revision_id"] == node["node_revision_id"]
    assert node_request["node_objective"] == node["objective"]

    async with context_client.context_db.session() as db_session:
        practice = await db_session.get(Practice, run.result["practice_id"])
        assert practice.node_id == node["node_id"]
        assert practice.node_revision_id == node["node_revision_id"]
        assert practice.space_id == space["id"]

    overview = (await context_client.get(f"/spaces/{space['id']}/overview")).json()
    panel = [
        item
        for item in overview["practices"]
        if item["node_revision_id"] == node["node_revision_id"]
    ]
    assert [item["id"] for item in panel] == [practice.id]
    assert panel[0]["node_id"] == node["node_id"]
    assert (await context_client.get(f"/spaces/{space['id']}/graph")).json()["active_version"]["id"] == version["id"]


@pytest.mark.parametrize("case", ["other_space", "draft_only", "revision_mismatch", "partial"])
async def test_generated_practice_rejects_node_outside_the_confirmed_version(context_client, tmp_path, case):
    """Only a node in this Space's current confirmed version may be bound."""
    project, space = await create_project_and_space(context_client)
    graph, version, node = await create_node(context_client, space)
    body = {"node_id": node["node_id"], "node_revision_id": node["node_revision_id"]}
    if case == "other_space":
        _other_project, other_space = await create_project_and_space(context_client)
        _other_graph, _other_version, other_node = await create_node(context_client, other_space)
        body = {"node_id": other_node["node_id"], "node_revision_id": other_node["node_revision_id"]}
    elif case == "draft_only":
        draft = await context_client.post(f"/graphs/{graph['id']}/versions", json={
            "base_version_id": version["id"],
            "nodes": [{"client_key": "types", "title": "Types", "objective": "Explain types"}],
            "edges": [],
        })
        assert draft.status_code == 201, draft.text
        draft_node = draft.json()["nodes"][0]
        body = {"node_id": draft_node["node_id"], "node_revision_id": draft_node["node_revision_id"]}
    elif case == "revision_mismatch":
        body = {"node_id": node["node_id"], "node_revision_id": "not-a-revision"}
    elif case == "partial":
        body = {"node_id": node["node_id"]}

    requested, run, _requests = await generate_from_material(context_client, tmp_path, project, space, body)
    if case == "partial":
        assert requested.status_code == 422, requested.text
        assert "both node and node revision" in requested.json()["error"]["message"]
        return
    # A foreign binding must never produce a bound practice, whether it is
    # refused when the request is made or when the run is executed.
    if requested.status_code == 422:
        assert "active graph version" in requested.json()["error"]["message"]
    else:
        assert requested.status_code == 201, requested.text
        assert run.status == "failed"
        assert "active graph version" in (run.error or "")
    overview = (await context_client.get(f"/spaces/{space['id']}/overview")).json()
    assert overview["practices"] == []


async def test_generated_practice_without_a_node_binding_is_unchanged(context_client, tmp_path):
    """The existing three-argument path keeps producing an unbound practice."""
    from src.models import Practice

    project, space = await create_project_and_space(context_client)
    _graph, _version, _node = await create_node(context_client, space)
    requested, run, requests = await generate_from_material(context_client, tmp_path, project, space, {})
    assert requested.status_code == 201, requested.text
    assert run.status == "succeeded", run.error
    node_request = json.loads(requests[0]["input"][-1]["content"])
    assert node_request.get("node_id") is None
    assert node_request.get("node_revision_id") is None
    async with context_client.context_db.session() as db_session:
        practice = await db_session.get(Practice, run.result["practice_id"])
        assert practice.node_id is None and practice.node_revision_id is None
        assert practice.source == "model"
    overview = (await context_client.get(f"/spaces/{space['id']}/overview")).json()
    assert [item["id"] for item in overview["practices"]] == [practice.id]
    assert overview["practices"][0]["node_revision_id"] is None
