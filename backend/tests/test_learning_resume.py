"""Server resume is an explicit, versioned locator and never a Session coordinator."""
from sqlalchemy import func, select
from test_b2_materials import create_active_node, make_project

from src.models import ContextSnapshot, ExecutionRun, Session


async def setup(client):
    project, space, _ = await make_project(client, "Resume")
    node, version, revision = await create_active_node(client, project["id"], space["id"])
    return space, {"kind": "node", "node_id": node, "graph_version_id": version, "node_revision_id": revision}


async def counts(client):
    async with client.b2_db.session() as db:
        return [await db.scalar(select(func.count()).select_from(model)) for model in
                (Session, ContextSnapshot, ExecutionRun)]


async def test_resume_get_is_pure_and_cas_replay_never_rewinds(b2_client):
    client = b2_client
    space, target = await setup(client)
    path = f"/spaces/{space['id']}/learning-resume"
    before = await counts(client)
    empty = await client.get(path)
    assert empty.status_code == 200, empty.text
    assert empty.json()["revision"] == 0 and empty.json()["target"] is None
    body = {"target": target, "locator": None, "event": "reading",
            "expected_revision": 0, "request_id": "first"}
    first = await client.put(path, json=body)
    assert first.status_code == 200, first.text
    assert first.json()["revision"] == 1
    second = await client.put(path, json={**body, "request_id": "second", "expected_revision": 1})
    assert second.status_code == 200
    replay = await client.put(path, json=body)
    assert replay.status_code == 200 and replay.json()["revision"] == 2
    assert replay.json()["replayed"] is True
    assert (await client.put(path, json={**body, "request_id": "stale"})).status_code == 409
    assert (await client.put(path, json={**body, "event": "open"})).status_code == 409
    assert await counts(client) == before
    assert (await client.get(path)).json()["revision"] == 2


async def test_discussion_and_practice_save_keep_role_identity_and_history_readonly(b2_client):
    from test_learning_activities import action, body
    from test_practice_conversation import start_practice
    from test_practice_interaction import config

    client = b2_client
    space, target = await setup(client)
    activity_path = f"/spaces/{space['id']}/learning-activities"
    node = await action(client, activity_path, body(target))
    practice = await client.post(f"/spaces/{space['id']}/practices", json={
        "type": "quiz", "title": "双讨论", "instructions": "公开说明", "node_id": target["node_id"],
        "node_revision_id": target["node_revision_id"], "interaction_config": config(),
    })
    assert practice.status_code == 201, practice.text
    practice = practice.json()
    chosen = await start_practice(client, practice, space)
    path = f"/spaces/{space['id']}/learning-resume"
    resume = (await client.get(path)).json()
    assert resume["target"] == {"kind": "practice", "practice_id": practice["id"]}
    assert resume["node_target"] == target
    assert resume["sessions"]["node"]["id"] == node["session"]["id"]
    assert resume["sessions"]["practice"]["id"] == chosen["session"]["id"]
    wrong = await client.put(path, json={"target": resume["target"], "node_target": target,
        "sessions": {"node": {"id": chosen["session"]["id"], "revision": 1}},
        "event": "open", "request_id": "wrong-role", "expected_revision": resume["revision"]})
    assert wrong.status_code == 409
    assert (await client.get(path)).json()["revision"] == resume["revision"]
    await client.get(f"/sessions/{node['session']['id']}")
    await client.get(activity_path + "/current", params={"target": __import__("json").dumps(target)})
    assert (await client.get(path)).json()["revision"] == resume["revision"]
    saved = await client.put(f"/practices/{practice['id']}/workspace", json={
        "expected_revision": 0, "resume_file_id": "main",
        "state": {"active_step_id": "edit", "responses": {}, "files": {"main": "int main(){return 6;}"}},
    })
    assert saved.status_code == 200, saved.text
    latest = (await client.get(path)).json()
    assert latest["locator"] == {"kind": "practice", "workspace_revision": 1, "step_id": "edit", "file_id": "main"}
    assert latest["sessions"]["node"]["id"] == node["session"]["id"]
    assert latest["sessions"]["practice"]["id"] == chosen["session"]["id"]
    # Viewing an old discussion does not advance resume or choose it for sending.
    second = await action(client, activity_path, body(target, 1, "new_round", "second-node"))
    before_view = (await client.get(path)).json()
    await action(client, activity_path, body(target, 2, "select_existing", "view-old",
        session_id=node["session"]["id"], expected_session_revision=1))
    assert (await client.get(path)).json()["revision"] == before_view["revision"]
    assert second["session"]["id"] != node["session"]["id"]


async def test_new_send_checkpoint_is_atomic_and_replay_does_not_advance(b2_client):
    from test_learning_activities import action, body

    client = b2_client
    space, target = await setup(client)
    chosen = await action(client, f"/spaces/{space['id']}/learning-activities", body(target))
    path = f"/spaces/{space['id']}/learning-resume"
    before = (await client.get(path)).json()
    message = {"content": "公开问题", "request_id": "send", "expected_session_revision": 1,
               "expected_activity_revision": 1}
    reply = await client.post(f"/sessions/{chosen['session']['id']}/messages", json=message)
    assert reply.status_code == 201, reply.text
    sent = (await client.get(path)).json()
    assert sent["revision"] == before["revision"] + 1
    replay = await client.post(f"/sessions/{chosen['session']['id']}/messages", json=message)
    assert replay.status_code == 201
    assert replay.json()["run"]["id"] == reply.json()["run"]["id"]
    assert (await client.get(path)).json()["revision"] == sent["revision"]


async def test_material_send_keeps_exact_source_when_secondary_tutor_is_closed(b2_client):
    from test_b2_materials import upload_one
    from test_learning_activities import action, body

    client = b2_client
    space, target = await setup(client)
    activity_path = f"/spaces/{space['id']}/learning-activities"
    node = await action(client, activity_path, body(target))
    upload = await upload_one(client, space["id"])
    material = upload.json()["material"]
    reading = {"kind": "material", "material_id": material["id"]}
    discussion = await action(client, activity_path, body(reading, request_id="reading"))
    path = f"/spaces/{space['id']}/learning-resume"
    current = (await client.get(path)).json()
    saved = await client.put(path, json={"target": reading, "node_target": target,
        "sessions": {"node": {"id": node["session"]["id"], "revision": 1},
                     "discussion": {"id": discussion["session"]["id"], "revision": 1}},
        "event": "reading", "request_id": "compose", "expected_revision": current["revision"]})
    assert saved.status_code == 200, saved.text
    original = saved.json()["locator"]
    assert original["source_sha256"]
    identifier = node["session"]["id"]
    for state, operation in (("archived", "archive"), ("redacted", "request_delete")):
        lifecycle = (await client.get(f"/sessions/{identifier}/lifecycle")).json()
        impact = (await client.get(f"/sessions/{identifier}/lifecycle-impact", params={"operation": operation})).json()
        closed = await client.post(f"/content-lifecycle/session/{identifier}", json={
            "state": state, "expected_revision": lifecycle["revision"],
            "expected_session_revision": lifecycle["session_revision"], "dependency_digest": impact["dependency_digest"]})
        assert closed.status_code == 200, closed.text
    message = await client.post(f"/sessions/{discussion['session']['id']}/messages", json={
        "content": "继续阅读此文件", "request_id": "read-message", "expected_session_revision": 1,
        "expected_activity_revision": 1})
    assert message.status_code == 201, message.text
    latest = (await client.get(path)).json()
    assert latest["available"] is True and latest["locator"] == original
    assert "node" not in latest["sessions"] and latest["sessions"]["discussion"]["id"] == discussion["session"]["id"]
