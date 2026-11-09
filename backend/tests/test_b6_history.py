"""B6-C run origins and role-specific history destinations remain read-only."""

from sqlalchemy import select
from test_v032_history import history_client as history_client
from test_v032_history import setup_practice_history

from src.models import ContextSnapshot, ExecutionRun, Proposal, Session, Space, Task
from src.models.learning_activity import LearningActivity


async def test_learning_run_scope_and_pagination_use_the_same_source(history_client):
    client = history_client
    project, space, _, _, sid, _, runs = await setup_practice_history(client)
    params = {"type": "run", "project_id": project["id"], "space_id": space["id"], "limit": 1}
    seen = []
    while True:
        page = await client.get("/history", params=params)
        assert page.status_code == 200, page.text
        payload = page.json()
        for item in payload["items"]:
            assert item["origin"]["space_id"] == item["detail_target"]["source"]["space_id"] == space["id"]
            seen.append(item["id"])
        if not payload["next_cursor"]:
            break
        params["cursor"] = payload["next_cursor"]
    assert set(seen) == set(runs)
    assert len(seen) == len(runs)
    async with client.db.session() as db:
        assert (await db.get(Session, sid)).status == "paused"


async def test_conflicting_snapshot_and_session_keep_project_scope_with_reason(history_client):
    client = history_client
    project, space, _, _, _, _, runs = await setup_practice_history(client)
    async with client.db.session() as db:
        other = Space(project_id=project["id"], name="Other", capabilities=["learning"])
        db.add(other)
        await db.flush()
        run = await db.get(ExecutionRun, runs[1])
        snapshot = await db.get(ContextSnapshot, run.context_snapshot_id)
        snapshot.space_id = other.id
        await db.commit()
    page = await client.get("/history", params={"type": "run", "limit": 100})
    assert page.status_code == 200, page.text
    item = next(item for item in page.json()["items"] if item["id"] == runs[1])
    assert item["origin"]["space_id"] is None
    assert item["source_unavailable_reason"] == "RUN_SOURCE_CONFLICT"
    assert item["detail_target"]["source"]["view"] is None
    scoped = await client.get("/history", params={"type": "run", "project_id": project["id"], "space_id": space["id"]})
    assert runs[1] not in {item["id"] for item in scoped.json()["items"]}


async def test_project_only_and_task_only_runs_have_precise_origins(history_client):
    client = history_client
    project, space, _, _, _, _, _ = await setup_practice_history(client)
    async with client.db.session() as db:
        proposal = Proposal(project_id=project["id"], space_id=space["id"], title="Proposal",
                            goal="", acceptance_criteria="")
        db.add(proposal)
        await db.flush()
        task = Task(project_id=project["id"], workspace_id=project["workspace_id"], space_id=space["id"],
                    proposal_id=proposal.id, title="Task", instructions="", acceptance_criteria="",
                    creation_kind="proposal", origin="proposal")
        db.add(task)
        await db.flush()
        plain = ExecutionRun(project_id=project["id"], kind="navigator", status="succeeded", input_data={}, result={})
        scoped = ExecutionRun(project_id=project["id"], task_id=task.id, kind="coding", status="succeeded", input_data={}, result={})
        db.add_all([plain, scoped])
        await db.commit()
        plain_id, scoped_id = plain.id, scoped.id
    response = await client.get("/history", params={"type": "run", "limit": 100})
    items = {item["id"]: item for item in response.json()["items"]}
    assert items[plain_id]["origin"]["space_id"] is None
    assert items[scoped_id]["origin"]["space_id"] == space["id"]


async def test_practice_history_uses_practice_session_role_and_activity_filters(history_client):
    client = history_client
    project, space, _, node, sid, pid, runs = await setup_practice_history(client)
    async with client.db.session() as db:
        activity = LearningActivity(project_id=project["id"], space_id=space["id"], kind="practice",
            canonical_target={"kind": "practice", "practice_id": pid}, activity_key="a" * 64, title="Practice")
        db.add(activity)
        await db.flush()
        theme = await db.get(Session, sid)
        theme.learning_activity_id = activity.id
        theme.current_focus = {"kind": "practice", "practice_id": pid, "space_id": space["id"]}
        await db.commit()
        aid = activity.id
    response = await client.get("/history", params={"type": "learning", "activity_id": aid,
                                                   "activity_kind": "practice", "limit": 1})
    assert response.status_code == 200, response.text
    first = response.json()
    assert len(first["items"]) == 1
    assert first["next_cursor"]
    all_rows = await client.get("/history", params={"type": "learning", "activity_id": aid, "limit": 100})
    assert {item["id"] for item in all_rows.json()["items"]} == {sid, *runs}
    for item in all_rows.json()["items"]:
        target = item["detail_target"].get("source", item["detail_target"])
        assert item["activity_id"] == aid and item["activity_kind"] == "practice"
        assert target["practice_session_id"] == sid
        assert target.get("session_id") is None
        assert target["practice_id"] == pid
        if target.get("node_id"):
            assert target["node_revision_id"] == node["node_revision_id"]
    mismatch = await client.get("/history", params={"type": "learning", "activity_id": aid,
        "activity_kind": "node", "cursor": first["next_cursor"]})
    assert mismatch.status_code == 400
    async with client.db.session() as db:
        assert (await db.get(Session, sid)).status == "paused"
        assert len(list(await db.scalars(select(LearningActivity)))) == 1


async def test_snapshot_session_is_an_exact_source_when_run_has_no_session(history_client):
    client = history_client
    project, space, _, _, sid, _, runs = await setup_practice_history(client)
    async with client.db.session() as db:
        run = await db.get(ExecutionRun, runs[1])
        run.session_id = None
        await db.commit()
    response = await client.get("/history", params={
        "type": "run", "project_id": project["id"], "space_id": space["id"], "limit": 100,
    })
    assert response.status_code == 200, response.text
    item = next(item for item in response.json()["items"] if item["id"] == runs[1])
    assert item["origin"]["space_id"] == space["id"]
    assert item["detail_target"]["source"]["session_id"] == sid


async def test_different_practice_in_same_space_is_a_source_conflict(history_client):
    client = history_client
    _, _, _, _, sid, _, runs = await setup_practice_history(client)
    async with client.db.session() as db:
        theme = await db.get(Session, sid)
        theme.current_focus = {"kind": "practice", "practice_id": "different-identity"}
        await db.commit()
    response = await client.get("/history", params={"type": "run", "limit": 100})
    assert response.status_code == 200, response.text
    item = next(item for item in response.json()["items"] if item["id"] == runs[1])
    assert item["source_unavailable_reason"] == "RUN_SOURCE_CONFLICT"
    assert item["origin"]["space_id"] is None
    assert item["detail_target"]["source"]["view"] is None
