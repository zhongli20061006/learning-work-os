"""Exact history destinations from saved learning provenance; no worker/model calls."""

import pytest
from test_domain_api import domain_client as _domain_client
from test_learning_planning import candidate, setup_plan, start

from src.models import ContextSnapshot, ExecutionRun, Practice, Session


@pytest.fixture
async def history_client(tmp_path):
    from src.history.router import router
    async for client in _domain_client.__wrapped__(tmp_path):
        client._transport.app.include_router(router, prefix="/api/v1")
        yield client


async def all_history(client, kind="all"):
    result = await client.get(f"/history?type={kind}&limit=100")
    assert result.status_code == 200, result.text
    return {item["id"]: item for item in result.json()["items"]}


async def test_planning_history_restores_exact_discussion_and_candidate_without_resuming(history_client):
    _, _, graph, path = await setup_plan(history_client)
    initial = await start(history_client, path)
    saved = (await history_client.post(path + "/candidates", json=candidate())).json()
    sid = initial["session"]["id"]
    async with history_client.db.session() as db:
        (await db.get(Session, sid)).status = "completed"
        await db.commit()
    records = await all_history(history_client, "session")
    target = records[sid]["detail_target"]
    assert target["tab"] == "planning"
    assert target["session_id"] == sid
    assert target["graph_version_id"] == saved["candidate"]["id"]
    assert not records[sid]["can_continue"]
    async with history_client.db.session() as db:
        assert (await db.get(Session, sid)).status == "completed"
    assert (await history_client.get(path)).json()["workspace"]["revision"] == 2


async def test_planning_run_history_follows_result_candidate_not_latest_pointer(history_client):
    project, _, _, path = await setup_plan(history_client)
    initial = await start(history_client, path)
    v1 = (await history_client.post(path + "/candidates", json=candidate())).json()["candidate"]
    async with history_client.db.session() as db:
        run = ExecutionRun(project_id=project["id"], session_id=initial["session"]["id"], kind="graph_generate",
            status="succeeded", input_data={"planning_revision": 2, "candidate_version_id": None},
            result={"graph_version_id": v1["id"], "text": "PRIVATE_RUN_BODY"})
        db.add(run)
        await db.commit()
        rid = run.id
    await history_client.post(path + "/candidates", json=candidate(2, v1["id"], "later"))
    records = await all_history(history_client, "run")
    target = records[rid]["detail_target"]["source"]
    assert target["tab"] == "planning"
    assert target["session_id"] == initial["session"]["id"]
    assert target["graph_version_id"] == v1["id"]
    assert "PRIVATE_RUN_BODY" not in str(records)


async def setup_practice_history(client):
    project, space, graph, _ = await setup_plan(client)
    version = (await client.post(f"/graphs/{graph['id']}/versions", json={"nodes": candidate()["nodes"], "edges": []})).json()
    assert (await client.post(f"/graph-versions/{version['id']}/decision", json={"decision": "confirm"})).status_code == 200
    node = version["nodes"][0]
    focus = {"kind": "node", "graph_version_id": version["id"], "node_id": node["node_id"],
             "node_revision_id": node["node_revision_id"], "space_id": space["id"]}
    async with client.db.session() as db:
        theme = Session(project_id=project["id"], space_id=space["id"], title="节点练习讨论",
                        status="paused", current_focus=focus)
        practice = Practice(project_id=project["id"], space_id=space["id"], title="变量操作练习",
            type="quiz", instructions="PRIVATE_PRACTICE_BODY", node_id=node["node_id"], node_revision_id=node["node_revision_id"])
        db.add_all([theme, practice])
        await db.flush()
        snapshot = ContextSnapshot(project_id=project["id"], space_id=space["id"], session_id=theme.id,
            scope="session", focus=focus, resolved_context={"private": "PRIVATE_SNAPSHOT_BODY"}, evidence_refs=[])
        db.add(snapshot)
        await db.flush()
        runs = []
        for kind in ("node_practice_generate", "practice_assist", "practice_review"):
            run = ExecutionRun(project_id=project["id"], session_id=theme.id, context_snapshot_id=snapshot.id,
                kind=kind, status="succeeded", input_data={"practice_id": practice.id} if kind != "node_practice_generate" else {},
                result={"practice_id": practice.id, "private": "PRIVATE_RUN_BODY"})
            db.add(run)
            runs.append(run)
        await db.flush()
        practice.source_run_id = runs[0].id
        await db.commit()
        return project, space, version, node, theme.id, practice.id, [run.id for run in runs]


async def test_practice_runs_restore_exact_practice_node_and_frozen_version(history_client):
    project, space, version, node, sid, pid, runs = await setup_practice_history(history_client)
    records = await all_history(history_client, "run")
    for rid in runs:
        target = records[rid]["detail_target"]["source"]
        assert target["practice_id"] == pid
        assert target["tab"] == "map"
        assert target["node_id"] == node["node_id"]
        assert target["graph_version_id"] == version["id"]
        assert target["session_id"] == sid
        assert target["project_id"] == project["id"] and target["space_id"] == space["id"]
    assert "PRIVATE_" not in str(records)
    async with history_client.db.session() as db:
        assert (await db.get(Session, sid)).status == "paused"


async def test_foreign_practice_reference_is_not_turned_into_a_history_deep_link(history_client):
    project, _, _, _, sid, _, _ = await setup_practice_history(history_client)
    _, foreign_space, _, _ = await setup_plan(history_client)
    async with history_client.db.session() as db:
        foreign = Practice(project_id=foreign_space["project_id"], space_id=foreign_space["id"],
            title="不应引用的练习", type="quiz", instructions="PRIVATE_FOREIGN_BODY")
        db.add(foreign)
        await db.flush()
        run = ExecutionRun(project_id=project["id"], session_id=sid, kind="practice_assist", status="succeeded",
                           input_data={"practice_id": foreign.id}, result={})
        db.add(run)
        await db.commit()
        rid = run.id
    records = await all_history(history_client, "run")
    assert not records[rid]["detail_target"]["source"].get("practice_id")
    assert "PRIVATE_FOREIGN_BODY" not in str(records)


async def test_historical_planning_session_retains_its_own_last_candidate(history_client):
    _, _, _, path = await setup_plan(history_client)
    initial = await start(history_client, path)
    first = (await history_client.post(path + "/candidates", json=candidate())).json()["candidate"]
    next_round = await start(history_client, path, 2, "next-round", True)
    await history_client.post(path + "/candidates", json=candidate(3, first["id"], "next-candidate", "第二轮内容"))
    records = await all_history(history_client, "session")
    assert records[initial["session"]["id"]]["detail_target"]["graph_version_id"] == first["id"]
    assert records[next_round["session"]["id"]]["detail_target"]["graph_version_id"] != first["id"]
