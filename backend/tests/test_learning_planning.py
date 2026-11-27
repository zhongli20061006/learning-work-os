"""Planning tests use isolated SQLite and never call a model or native executor."""

import pytest
from sqlalchemy import func, select
from test_domain_api import domain_client as _domain_client
from test_domain_api import graph_version, new_project

from src.models import ContextSnapshot, ExecutionRun, LearningGraph, LearningGraphVersion, Session


@pytest.fixture
async def planning_client(tmp_path):
    async for client in _domain_client.__wrapped__(tmp_path):
        yield client


async def setup_plan(client):
    project, space, _ = await new_project(client)
    graph = (await client.get(f"/spaces/{space['id']}/graph")).json()["graph"]
    return project, space, graph, f"/graphs/{graph['id']}/planning"


def candidate(revision=1, source=None, request_id="save-1", title="基础", goal="学会 C++"):
    return {"expected_revision": revision, "source_candidate_version_id": source,
            "request_id": request_id, "goal": goal, "nodes": [
                {"client_key": "a", "title": title, "objective": "能写程序", "knowledge_points": ["变量"]}
            ], "edges": []}


async def start(client, path, revision=0, request_id="start", new=False):
    response = await client.post(path, json={"expected_revision": revision,
        "request_id": request_id, "start_new_session": new})
    assert response.status_code == 200, response.text
    return response.json()


async def test_candidates_compare_with_selected_baseline_without_losing_mastery(planning_client):
    client = planning_client
    _, space, graph, path = await setup_plan(client)
    _, active = await graph_version(client, space)
    assert (await client.post(f"/graph-versions/{active['id']}/decision", json={"decision": "confirm"})).status_code == 200
    node = active["nodes"][0]
    assert (await client.patch(f"/nodes/{node['node_id']}/mastery", json={
        "node_revision_id": node["node_revision_id"], "level": "applied", "expected_revision": 0,
    })).status_code == 200
    await start(client, path)

    async def save(revision, source, objective, *, title="Functions"):
        body = candidate(revision, source, f"baseline-{revision}", title)
        body["nodes"] = [{"client_key": "f", "node_id": node["node_id"], "title": title,
                          "objective": objective, "knowledge_points": ["return"]}]
        response = await client.post(path + "/candidates", json=body)
        assert response.status_code == 201, response.text
        return response.json()["candidate"]

    draft_b = await save(1, active["id"], "Use async functions")
    same_b = await save(2, draft_b["id"], "Use async functions", title="Async")
    assert same_b["nodes"][0]["competency_version"] == draft_b["nodes"][0]["competency_version"]
    draft_c = await save(3, active["id"], "Use generators")
    assert draft_c["nodes"][0]["competency_version"] > draft_b["nodes"][0]["competency_version"]
    decision = await client.post(path + "/decision", json={"expected_revision": 4,
        "candidate_version_id": draft_c["id"], "expected_active_version_id": active["id"], "decision": "reject"})
    assert decision.status_code == 200, decision.text

    restored = await save(5, active["id"], "Use functions")
    assert restored["nodes"][0]["node_revision_id"] == node["node_revision_id"]
    assert restored["nodes"][0]["mastery"]["level"] == "applied"
    assert (await client.get(f"/graphs/{graph['id']}/versions")).status_code == 200


async def test_planning_get_is_pure_and_start_is_idempotent(planning_client):
    _, _, _, path = await setup_plan(planning_client)
    async with planning_client.db.session() as db:
        before = await db.scalar(select(func.count()).select_from(Session))
    response = await planning_client.get(path)
    assert response.status_code == 200, response.text
    assert response.json()["workspace"] is None
    async with planning_client.db.session() as db:
        assert await db.scalar(select(func.count()).select_from(Session)) == before
    first = await start(planning_client, path)
    assert await start(planning_client, path) == first
    assert first["workspace"]["revision"] == 1
    conflict = await planning_client.post(path, json={"expected_revision": 0,
        "request_id": "start", "start_new_session": True})
    assert conflict.status_code == 409


async def test_manual_versions_are_immutable_goal_frozen_and_cas(planning_client):
    _, _, graph, path = await setup_plan(planning_client)
    await start(planning_client, path)
    first = await planning_client.post(path + "/candidates", json=candidate())
    assert first.status_code == 201, first.text
    assert (await planning_client.post(path + "/candidates", json=candidate())).json() == first.json()
    v1 = first.json()["candidate"]
    assert v1["goal"] == "学会 C++"
    second = await planning_client.post(path + "/candidates", json=candidate(2, v1["id"], "save-2", "进阶"))
    assert second.status_code == 201, second.text
    v2 = second.json()["candidate"]
    assert v2["id"] != v1["id"] and v2["base_version_id"] is None
    old = await planning_client.post(path + "/candidates", json=candidate(2, v1["id"], "stale"))
    assert old.status_code == 409 and "3" in old.text
    async with planning_client.db.session() as db:
        assert (await db.get(LearningGraph, graph["id"])).active_version_id is None
        assert (await db.get(LearningGraphVersion, v1["id"])).status == "draft"
    override = await planning_client.post(f"/graph-versions/{v2['id']}/decision", json={
        "decision": "confirm", "expected_active_version_id": None, "goal": "伪造目标"})
    assert override.status_code == 409
    confirmed = await planning_client.post(path + "/decision", json={"expected_revision": 3,
        "candidate_version_id": v2["id"], "expected_active_version_id": None, "decision": "confirm"})
    assert confirmed.status_code == 200, confirmed.text
    async with planning_client.db.session() as db:
        saved = await db.get(LearningGraph, graph["id"])
        assert saved.active_version_id == v2["id"] and saved.goal == "学会 C++"


@pytest.mark.parametrize("mutation", ["cycle", "dangling", "duplicate", "empty_goal", "extra", "foreign_node"])
async def test_invalid_planning_candidate_rejected(planning_client, mutation):
    _, _, _, path = await setup_plan(planning_client)
    await start(planning_client, path)
    body = candidate()
    if mutation == "cycle":
        body["edges"] = [{"source_key": "a", "target_key": "a", "kind": "prerequisite"}]
    elif mutation == "dangling":
        body["edges"] = [{"source_key": "a", "target_key": "b", "kind": "contains"}]
    elif mutation == "duplicate":
        body["nodes"] *= 2
    elif mutation == "empty_goal":
        body["goal"] = "   "
    elif mutation == "extra":
        body["status"] = "confirmed"
    else:
        body["nodes"][0]["node_id"] = "missing"
    result = await planning_client.post(path + "/candidates", json=body)
    assert result.status_code == 422, result.text
    assert (await planning_client.get(path)).json()["workspace"]["revision"] == 1


async def test_completed_session_new_round_preserves_history_paused_is_read_only(planning_client):
    _, _, _, path = await setup_plan(planning_client)
    first = await start(planning_client, path)
    sid = first["session"]["id"]
    async with planning_client.db.session() as db:
        (await db.get(Session, sid)).status = "completed"
        await db.commit()
    assert (await planning_client.get(path)).json()["session"]["status"] == "completed"
    assert (await planning_client.post(path + "/candidates", json=candidate())).status_code == 409
    second = await start(planning_client, path, 1, "new-round", True)
    assert second["session"]["id"] != sid
    assert (await planning_client.get(f"/sessions/{sid}")).json()["session"]["status"] == "completed"
    async with planning_client.db.session() as db:
        (await db.get(Session, second["session"]["id"])).status = "paused"
        await db.commit()
    assert (await planning_client.get(path)).status_code == 200
    assert (await planning_client.post(path + "/candidates", json=candidate(2))).status_code == 409


async def test_generate_freezes_selected_candidate_and_rejects_late_write(planning_client):
    from src.learning.planning import apply_generated_candidate
    _, _, graph, path = await setup_plan(planning_client)
    initial = await start(planning_client, path)
    saved = (await planning_client.post(path + "/candidates", json=candidate())).json()
    v1 = saved["candidate"]["id"]
    body = {"expected_revision": 2, "candidate_version_id": v1, "feedback": "增加实作", "request_id": "ai-1"}
    result = await planning_client.post(path + "/generate", json=body)
    assert result.status_code == 201, result.text
    run_id = result.json()["id"]
    assert (await planning_client.post(path + "/generate", json=body)).json()["id"] == run_id
    async with planning_client.db.session() as db:
        run = await db.get(ExecutionRun, run_id)
        snapshot = await db.get(ContextSnapshot, run.context_snapshot_id)
        assert snapshot.resolved_context["planning"]["candidate"]["id"] == v1
        assert snapshot.resolved_context["planning"]["revision"] == 2
        assert run.session_id == initial["session"]["id"]
    saved2 = await planning_client.post(path + "/candidates", json=candidate(2, v1, "manual-after-ai"))
    assert saved2.status_code == 201
    async with planning_client.db.session() as db:
        run = await db.get(ExecutionRun, run_id)
        with pytest.raises(Exception, match="revision"):
            await apply_generated_candidate(db, run, {"goal": "学会 C++", "nodes": candidate()["nodes"], "edges": []})
    latest = (await planning_client.get(path)).json()
    assert latest["workspace"]["candidate_version_id"] == saved2.json()["candidate"]["id"]
    async with planning_client.db.session() as db:
        assert (await db.get(LearningGraph, graph["id"])).active_version_id is None


async def test_foreign_candidate_and_external_active_change_conflict(planning_client):
    _, _, graph, path = await setup_plan(planning_client)
    await start(planning_client, path)
    _, _, _, other_path = await setup_plan(planning_client)
    await start(planning_client, other_path)
    foreign = (await planning_client.post(other_path + "/candidates", json=candidate())).json()["candidate"]
    bad = await planning_client.post(path + "/candidates", json=candidate(source=foreign["id"]))
    assert bad.status_code == 404
    old = await planning_client.post(f"/graphs/{graph['id']}/versions", json={"nodes": candidate()["nodes"], "edges": []})
    assert old.status_code == 201
    assert (await planning_client.post(f"/graph-versions/{old.json()['id']}/decision", json={"decision": "confirm"})).status_code == 200
    result = await planning_client.post(path + "/candidates", json=candidate(request_id="active-changed"))
    assert result.status_code == 409


async def test_planning_chat_uses_saved_candidate_and_never_generates_implicitly(planning_client):
    from src.models import Message
    _, _, _, path = await setup_plan(planning_client)
    initial = await start(planning_client, path)
    saved = (await planning_client.post(path + "/candidates", json=candidate())).json()
    sid = initial["session"]["id"]
    sent = await planning_client.post(f"/sessions/{sid}/messages", json={"content": "我每周有三小时",
        "request_id": "discussion-only", "expected_session_revision": 1})
    assert sent.status_code == 201, sent.text
    async with planning_client.db.session() as db:
        message = await db.get(Message, sent.json()["message"]["id"])
        snapshot = await db.get(ContextSnapshot, message.context_snapshot_id)
        assert snapshot.resolved_context["planning"]["candidate"]["id"] == saved["candidate"]["id"]
        assert snapshot.resolved_context["planning"]["candidate"]["nodes"][0]["title"] == "基础"
        assert await db.scalar(select(func.count()).select_from(LearningGraphVersion)) == 1
        assert await db.scalar(select(func.count()).select_from(ExecutionRun).where(ExecutionRun.kind == "graph_generate")) == 0


async def test_generated_candidate_success_keeps_input_and_updates_pointer_once(planning_client):
    from src.learning.planning import apply_generated_candidate
    _, _, _, path = await setup_plan(planning_client)
    await start(planning_client, path)
    initial = (await planning_client.post(path + "/candidates", json=candidate())).json()
    run_response = await planning_client.post(path + "/generate", json={"expected_revision": 2,
        "candidate_version_id": initial["candidate"]["id"], "feedback": "添加练习", "request_id": "success"})
    assert run_response.status_code == 201
    async with planning_client.db.session() as db:
        run = await db.get(ExecutionRun, run_response.json()["id"])
        result = await apply_generated_candidate(db, run, {"goal": "能写 C++ 程序", "nodes": candidate()["nodes"], "edges": []})
        run.result = result
        run.status = "succeeded"
        await db.commit()
        assert result["graph_version_id"] != initial["candidate"]["id"]
        assert result["planning_revision"] == 3
    latest = (await planning_client.get(path)).json()
    assert latest["candidate"]["goal"] == "能写 C++ 程序"
    assert latest["workspace"]["candidate_version_id"] == result["graph_version_id"]


async def test_redacted_candidate_source_and_cross_session_context_are_rejected(planning_client):
    from src.agents.context import freeze_context
    from src.models import ContentLifecycle
    _, _, _, path = await setup_plan(planning_client)
    initial = await start(planning_client, path)
    old_candidate = (await planning_client.post(path + "/candidates", json=candidate())).json()["candidate"]
    sid = initial["session"]["id"]
    await start(planning_client, path, 2, "round-2", True)
    async with planning_client.db.session() as db:
        old = await db.get(Session, sid)
        with pytest.raises(Exception, match="历史"):
            await freeze_context(db, old.project_id, old.space_id, old.id)
    async with planning_client.db.session() as db:
        db.add(ContentLifecycle(kind="session", content_id=sid, state="redacted", revision=1, dependency_digest="test"))
        await db.commit()
    versions = (await planning_client.get(path)).json()
    assert all(item["session"]["id"] != sid for item in versions["sessions"])
    assert (await planning_client.get(path.replace("/planning", "/versions"))).json() == []
    response = await planning_client.post(path + "/candidates", json=candidate(3, old_candidate["id"], "hidden-source"))
    assert response.status_code == 410, response.text


def test_planning_migration_preserves_synthetic_history_and_roundtrips_empty_additions(tmp_path):
    from alembic import command
    from test_domain_migrations import connect, legacy_fixture, migration_config, tables

    path = legacy_fixture(tmp_path / "planning-history.db")
    config = migration_config(path)
    previous = "20261016_0015_node_resources"
    planning = "20261023_0016_plan_workspace"
    command.upgrade(config, previous)
    with connect(path) as db:
        columns = {table: [column[1] for column in db.execute(f'PRAGMA table_info("{table}")')]
                   for table in tables(db) - {"alembic_version"}}
        before = {table: sorted((tuple(row) for row in db.execute(f'SELECT * FROM "{table}"')), key=repr)
                  for table in columns}
    command.upgrade(config, planning)


    with connect(path) as db:
        after = {table: sorted((tuple(row) for row in db.execute(
            f'SELECT {",".join(chr(34) + name + chr(34) for name in names)} FROM "{table}"')), key=repr)
                 for table, names in columns.items()}
        assert before == after
        assert {"learning_plan_workspace", "learning_plan_session", "learning_plan_request"} <= tables(db)
        assert db.execute("SELECT count(*) FROM learning_graph_version WHERE goal IS NOT NULL").fetchone()[0] == 0
        assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        assert not list(db.execute("PRAGMA foreign_key_check"))
    command.downgrade(config, previous)
    with connect(path) as db:
        assert {table: sorted((tuple(row) for row in db.execute(f'SELECT * FROM "{table}"')), key=repr)
                for table in columns} == before
        assert "learning_plan_workspace" not in tables(db)
    command.upgrade(config, planning)


async def test_legacy_decision_cannot_bypass_planning_workspace_owner(planning_client):
    _, _, _, path = await setup_plan(planning_client)
    await start(planning_client, path)
    saved = (await planning_client.post(path + "/candidates", json=candidate())).json()
    version = saved["candidate"]
    result = await planning_client.post(f"/graph-versions/{version['id']}/decision", json={
        "decision": "confirm", "expected_active_version_id": None})
    assert result.status_code == 409, result.text
    assert version["planning_managed"] is True
    latest = (await planning_client.get(path)).json()
    assert latest["workspace"]["revision"] == 2 and latest["workspace"]["base_active_version_id"] is None
    assert latest["candidate"]["status"] == "draft"


async def test_space_archived_while_waiting_for_project_lock_rejects_planning_write(planning_client, monkeypatch):
    from src.learning import planning
    from src.models import Space

    _, space, _, path = await setup_plan(planning_client)
    await start(planning_client, path)
    original_lock = planning.lock_project
    changed = False

    async def archive_before_acquiring_lock(session, project_id):
        nonlocal changed
        if not changed:
            changed = True
            # A separate real transaction changes the persisted lifecycle after the
            # first read, immediately before this writer acquires its Project lock.
            async with planning_client.db.session() as other:
                (await other.get(Space, space["id"])).lifecycle_state = "archived"
                await other.commit()
        return await original_lock(session, project_id)

    monkeypatch.setattr(planning, "lock_project", archive_before_acquiring_lock)
    result = await planning_client.post(path + "/candidates", json=candidate())
    assert result.status_code == 409, result.text
    async with planning_client.db.session() as db:
        assert await db.scalar(select(func.count()).select_from(LearningGraphVersion)) == 0


async def test_generate_freezes_visible_discussion_and_ignores_later_messages(planning_client):
    from src.models import Message

    _, _, _, path = await setup_plan(planning_client)
    initial = await start(planning_client, path)
    sid = initial["session"]["id"]
    sent = await planning_client.post(f"/sessions/{sid}/messages", json={
        "content": "已有 Python 基础，每周三小时，只学 C++ 入门", "request_id": "frozen-discussion",
        "expected_session_revision": initial["session"]["revision"]})
    assert sent.status_code == 201
    generated = await planning_client.post(path + "/generate", json={
        "expected_revision": 1, "candidate_version_id": None, "feedback": "生成一版草案", "request_id": "freeze-graph"})
    assert generated.status_code == 201, generated.text
    async with planning_client.db.session() as db:
        run = await db.get(ExecutionRun, generated.json()["id"])
        snapshot = await db.get(ContextSnapshot, run.context_snapshot_id)
        discussion = snapshot.resolved_context["planning"]["discussion"]
        assert [item["content"] for item in discussion] == ["已有 Python 基础，每周三小时，只学 C++ 入门"]
        assert all(set(item) == {"message_id", "role", "content"} for item in discussion)
        db.add(Message(session_id=sid, seq=2, role="user", content="LATER_MESSAGE_MUST_NOT_ENTER_FROZEN_INPUT",
                       context_snapshot_id=snapshot.id))
        await db.commit()
        assert "LATER_MESSAGE" not in str(snapshot.resolved_context)
