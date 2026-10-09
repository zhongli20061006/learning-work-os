"""Context-bound chats use confirmed lessons without exposing reference answers."""

import json
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, inspect, text

from src.config import ROOT
from src.database import Database
from src.dependencies import get_session
from src.errors import AppError
from src.learning.router import router as learning_router
from src.models import (
    Conversation,
    ExecutionRun,
    Exercise,
    LearningState,
    MemoryCandidate,
    MemoryEntry,
    Message,
    RoadmapVersion,
)
from src.projects.router import router as projects_router
from src.runtime.handlers import model_input
from src.runtime.queue import create_run


@pytest.fixture
async def context_client(tmp_path):
    database = Database(f"sqlite+aiosqlite:///{(tmp_path / 'context.db').as_posix()}")
    await database.create_tables()
    app = FastAPI()
    app.include_router(projects_router)
    app.include_router(learning_router)

    async def isolated_session():
        async with database.session() as session:
            yield session

    app.dependency_overrides[get_session] = isolated_session

    @app.exception_handler(AppError)
    async def app_error(_request, exc):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        client.context_db = database
        yield client
    await database.close()


async def create_project(client, title="Python"):
    response = await client.post("/projects", json={"title": title, "goal": "Learn functions"})
    assert response.status_code == 201, response.text
    return response.json()


async def create_roadmap(client, project_id, *, confirmed=True, node_id="functions"):
    response = await client.post(
        f"/projects/{project_id}/roadmaps",
        json={
            "title": "Function lessons",
            "nodes": [{"id": node_id, "title": "Functions", "description": "Arguments and return values"}],
        },
    )
    assert response.status_code == 201, response.text
    roadmap = response.json()
    if confirmed:
        response = await client.post(f"/roadmaps/{roadmap['id']}/decision", json={"decision": "confirm"})
        assert response.status_code == 200, response.text
        roadmap = response.json()
    return roadmap


def binding(roadmap, node_id="functions"):
    return {"kind": "learning_node", "roadmap_id": roadmap["id"], "node_id": node_id}


async def test_project_conversation_defaults_and_explicit_empty_context_persist(context_client):
    project = await create_project(context_client)
    for payload in ({}, {"context": {}}):
        response = await context_client.post(f"/projects/{project['id']}/conversations", json=payload)
        assert response.status_code == 201, response.text
        assert response.json()["context"] == {}
    overview = (await context_client.get(f"/projects/{project['id']}/overview")).json()
    assert [item["context"] for item in overview["conversations"]] == [{}, {}]


async def test_node_conversation_can_bind_old_confirmed_version_and_binding_stays_fixed(context_client):
    project = await create_project(context_client)
    old_roadmap = await create_roadmap(context_client, project["id"])
    new_roadmap = await create_roadmap(context_client, project["id"], node_id="classes")
    context = binding(old_roadmap)
    response = await context_client.post(
        f"/projects/{project['id']}/conversations", json={"title": "Function help", "context": context}
    )
    assert response.status_code == 201, response.text
    conversation = response.json()
    assert conversation["context"] == context
    sent = await context_client.post(f"/conversations/{conversation['id']}/messages", json={"content": "?"})
    assert sent.status_code == 201, sent.text
    changed = await context_client.post(
        f"/conversations/{conversation['id']}/messages",
        json={"content": "?", "context": binding(new_roadmap, "classes")},
    )
    assert changed.status_code == 422
    overview = (await context_client.get(f"/projects/{project['id']}/overview")).json()
    assert overview["project"]["active_roadmap_id"] == new_roadmap["id"]
    assert overview["conversations"][0]["context"] == context


@pytest.mark.parametrize(
    "context",
    [
        None,
        [],
        "functions",
        {"kind": "project"},
        {"kind": "lesson", "roadmap_id": "r", "node_id": "n"},
        {"kind": "learning_node", "roadmap_id": "r"},
        {"kind": "learning_node", "node_id": "n"},
        {"kind": "learning_node", "roadmapId": "r", "nodeId": "n"},
        {"kind": "learning_node", "roadmap_id": "r", "node_id": 1},
        {"kind": "learning_node", "roadmap_id": 1, "node_id": "n"},
        {"kind": "learning_node", "roadmap_id": "", "node_id": "n"},
        {"kind": "learning_node", "roadmap_id": "r", "node_id": ""},
        {"kind": "learning_node", "roadmap_id": "r", "node_id": "n", "title": "override"},
    ],
)
async def test_create_conversation_rejects_noncanonical_context(context_client, context):
    project = await create_project(context_client)
    response = await context_client.post(
        f"/projects/{project['id']}/conversations", json={"context": context}
    )
    assert response.status_code == 422, response.text


async def test_node_conversation_rejects_cross_project_missing_draft_and_inexact_nodes(context_client):
    project = await create_project(context_client)
    other = await create_project(context_client, "Other")
    roadmap = await create_roadmap(context_client, project["id"])
    foreign = await create_roadmap(context_client, other["id"])
    draft = await create_roadmap(context_client, project["id"], confirmed=False)
    invalid = [
        (binding(foreign), 404),
        ({"kind": "learning_node", "roadmap_id": "missing", "node_id": "functions"}, 404),
        (binding(draft), 409),
        (binding(roadmap, "missing"), 404),
        (binding(roadmap, " functions "), 404),
    ]
    for context, status in invalid:
        response = await context_client.post(
            f"/projects/{project['id']}/conversations", json={"context": context}
        )
        assert response.status_code == status, response.text
    overview = (await context_client.get(f"/projects/{project['id']}/overview")).json()
    assert overview["conversations"] == []


async def test_node_chat_assembles_saved_state_and_safe_exercises_without_leaking_other_context(context_client):
    project = await create_project(context_client)
    other = await create_project(context_client, "UNRELATED_PROJECT")
    old_roadmap = await create_roadmap(context_client, project["id"])
    active = await create_roadmap(context_client, project["id"], node_id="classes")
    await create_roadmap(context_client, other["id"])
    response = await context_client.post(
        f"/projects/{project['id']}/conversations", json={"context": binding(old_roadmap)}
    )
    assert response.status_code == 201, response.text
    conversation = response.json()
    database = context_client.context_db
    async with database.session() as session:
        session.add_all(
            [
                LearningState(project_id=project["id"], node_id="functions", status="needs_review", notes="Return confuses me"),
                LearningState(project_id=other["id"], node_id="functions", status="mastered", notes="FOREIGN_STATE"),
                Exercise(project_id=project["id"], node_id="functions", title="Return a sum", instructions="Add two arguments", starter_code="def add(a, b): pass", solution="SECRET_SOLUTION", test_code="SECRET_TESTS"),
                Exercise(project_id=project["id"], node_id="classes", title="OTHER_NODE_EXERCISE", instructions="other", starter_code="", solution="", test_code=""),
                Exercise(project_id=other["id"], node_id="functions", title="FOREIGN_EXERCISE", instructions="other", starter_code="", solution="", test_code=""),
                MemoryEntry(project_id=project["id"], layer="learning", content="Use concrete examples", source="user", candidate_id="confirmed-local"),
                MemoryEntry(project_id=other["id"], layer="personal", content="Prefer Chinese", source="user", candidate_id="confirmed-personal"),
                MemoryEntry(project_id=other["id"], layer="project", content="FOREIGN_MEMORY", source="user", candidate_id="confirmed-other"),
                MemoryEntry(project_id=project["id"], layer="learning", content="DELETED_MEMORY", source="user", candidate_id="deleted", deleted=True),
                MemoryCandidate(project_id=project["id"], layer="learning", content="PENDING_MEMORY", status="pending"),
            ]
        )
        await session.commit()
    sent = await context_client.post(f"/conversations/{conversation['id']}/messages", json={"content": "?"})
    assert sent.status_code == 201, sent.text
    async with database.session() as session:
        run = await session.get(ExecutionRun, sent.json()["run"]["id"])
    payload = await model_input(SimpleNamespace(db=database), run)
    context_item = payload["input"][0]
    assert context_item["role"] == "user"
    assert "untrusted data" in context_item["content"]
    context = json.loads(context_item["content"].split("\n", 1)[1])
    assert context["project"] == {"id": project["id"], "title": "Python", "goal": "Learn functions", "stage": "learning"}
    assert context["mode"] == "learning"
    assert context["active_roadmap"]["id"] == active["id"]
    assert context["bound_roadmap"]["id"] == old_roadmap["id"]
    assert context["bound_roadmap"]["version"] == 1
    assert context["learning_node"] == old_roadmap["nodes"][0]
    assert context["learning_state"]["status"] == "needs_review"
    assert context["learning_state"]["notes"] == "Return confuses me"
    assert len(context["exercises"]) == 1
    assert context["exercises"][0]["starter_code"] == "def add(a, b): pass"
    assert "solution" not in context["exercises"][0] and "test_code" not in context["exercises"][0]
    assert {item["content"] for item in context["confirmed_memory"]} == {"Use concrete examples", "Prefer Chinese"}
    serialized = json.dumps(payload)
    for forbidden in ("SECRET_SOLUTION", "SECRET_TESTS", "FOREIGN_STATE", "FOREIGN_EXERCISE", "OTHER_NODE_EXERCISE", "FOREIGN_MEMORY", "DELETED_MEMORY", "PENDING_MEMORY", "UNRELATED_PROJECT"):
        assert forbidden not in serialized
    assert payload["input"][-1] == {"role": "user", "content": "?"}
    assert "instructions" not in payload


async def test_work_chat_with_no_saved_learning_state_has_project_and_mode_context(context_client):
    project = await create_project(context_client)
    roadmap = await create_roadmap(context_client, project["id"])
    conversation = (
        await context_client.post(f"/projects/{project['id']}/conversations", json={"mode": "work"})
    ).json()
    sent = await context_client.post(f"/conversations/{conversation['id']}/messages", json={"content": "Plan delivery"})
    async with context_client.context_db.session() as session:
        run = await session.get(ExecutionRun, sent.json()["run"]["id"])
    payload = await model_input(SimpleNamespace(db=context_client.context_db), run)
    context = json.loads(payload["input"][0]["content"].split("\n", 1)[1])
    assert context["mode"] == "work"
    assert context["active_roadmap"]["id"] == roadmap["id"]
    assert context["bound_roadmap"] is None
    assert context["learning_node"] is None
    assert context["learning_state"] is None
    assert context["exercises"] == []


async def test_bound_node_without_saved_progress_keeps_state_unknown(context_client):
    project = await create_project(context_client)
    roadmap = await create_roadmap(context_client, project["id"])
    response = await context_client.post(
        f"/projects/{project['id']}/conversations", json={"context": binding(roadmap)}
    )
    assert response.status_code == 201, response.text
    sent = await context_client.post(f"/conversations/{response.json()['id']}/messages", json={"content": "?"})
    async with context_client.context_db.session() as session:
        run = await session.get(ExecutionRun, sent.json()["run"]["id"])
    payload = await model_input(SimpleNamespace(db=context_client.context_db), run)
    context = json.loads(payload["input"][0]["content"].split("\n", 1)[1])
    assert context["learning_node"]["id"] == "functions"
    assert context["learning_state"] is None
    assert context["exercises"] == []


@pytest.mark.parametrize("failure", ["deleted", "draft", "foreign", "node_missing", "malformed"])
async def test_runtime_fails_when_bound_context_becomes_unavailable(context_client, failure):
    project = await create_project(context_client)
    other = await create_project(context_client, "Other")
    roadmap = await create_roadmap(context_client, project["id"])
    response = await context_client.post(f"/projects/{project['id']}/conversations", json={"context": binding(roadmap)})
    assert response.status_code == 201, response.text
    sent = await context_client.post(f"/conversations/{response.json()['id']}/messages", json={"content": "?"})
    database = context_client.context_db
    async with database.session() as session:
        stored = await session.get(RoadmapVersion, roadmap["id"])
        if failure == "deleted":
            await session.delete(stored)
        elif failure == "draft":
            stored.status = "draft"
        elif failure == "foreign":
            stored.project_id = other["id"]
        elif failure == "node_missing":
            stored.nodes = [{"id": "different", "title": "Other", "description": "Other"}]
        else:
            conversation = await session.get(Conversation, response.json()["id"])
            conversation.context = {"node_id": "functions"}
        await session.commit()
        run = await session.get(ExecutionRun, sent.json()["run"]["id"])
    with pytest.raises(AppError) as error:
        await model_input(SimpleNamespace(db=database), run)
    assert error.value.code == "context_unavailable"


async def test_node_chat_keeps_prior_late_reply_and_excludes_future_turns(context_client):
    project = await create_project(context_client)
    roadmap = await create_roadmap(context_client, project["id"])
    response = await context_client.post(f"/projects/{project['id']}/conversations", json={"context": binding(roadmap)})
    assert response.status_code == 201, response.text
    database = context_client.context_db
    conversation_id = response.json()["id"]
    async with database.session() as session:
        earlier = Message(conversation_id=conversation_id, role="user", content="Earlier question")
        session.add(earlier)
        await session.flush()
        earlier_run = await create_run(session, project["id"], "chat", {"conversation_id": conversation_id, "message_id": earlier.id})
        current = Message(conversation_id=conversation_id, role="user", content="?")
        session.add(current)
        await session.flush()
        run = await create_run(session, project["id"], "chat", {"conversation_id": conversation_id, "message_id": current.id})
        future = Message(conversation_id=conversation_id, role="user", content="FUTURE_QUESTION")
        session.add(future)
        await session.flush()
        future_run = await create_run(session, project["id"], "chat", {"conversation_id": conversation_id, "message_id": future.id})
        session.add_all([
            Message(conversation_id=conversation_id, role="assistant", content="Earlier delayed answer", run_id=earlier_run.id),
            Message(conversation_id=conversation_id, role="assistant", content="FUTURE_ANSWER", run_id=future_run.id),
            Message(conversation_id=conversation_id, role="system", content="UNTRUSTED_SYSTEM_MESSAGE"),
        ])
        await session.commit()
    payload = await model_input(SimpleNamespace(db=database), run)
    assert [item["content"] for item in payload["input"]][1:] == ["Earlier question", "?", "Earlier delayed answer"]
    assert "FUTURE_" not in json.dumps(payload)
    assert "UNTRUSTED_SYSTEM_MESSAGE" not in json.dumps(payload)


def test_context_migration_preserves_legacy_conversations_and_related_messages(tmp_path):
    database_file = tmp_path / "legacy-context.db"
    config = Config(str(ROOT / "backend" / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{database_file.as_posix()}")
    command.upgrade(config, "20261008_0002")
    engine = create_engine(f"sqlite:///{database_file.as_posix()}")
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO project (id,title,goal,stage,created_at,updated_at) VALUES ('p','Legacy project','Keep learning','learning','old','old')"))
        connection.execute(text("INSERT INTO conversation (id,project_id,title,mode,created_at,updated_at) VALUES ('c','p','Legacy chat','work','old','old')"))
        connection.execute(text("INSERT INTO message (id,conversation_id,role,content,created_at,updated_at) VALUES ('m','c','user','Legacy message','old','old')"))
    command.upgrade(config, "head")
    assert "context" in {column["name"] for column in inspect(engine).get_columns("conversation")}
    with engine.connect() as connection:
        conversation = connection.execute(text("SELECT title,mode,context FROM conversation WHERE id='c'")).one()
        assert conversation.title == "Legacy chat" and conversation.mode == "work"
        assert json.loads(conversation.context) == {}
        assert connection.execute(text("SELECT content FROM message WHERE id='m'")).scalar_one() == "Legacy message"
    command.downgrade(config, "20261008_0002")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT title FROM conversation WHERE id='c'")).scalar_one() == "Legacy chat"
        assert connection.execute(text("SELECT content FROM message WHERE id='m'")).scalar_one() == "Legacy message"
    engine.dispose()
