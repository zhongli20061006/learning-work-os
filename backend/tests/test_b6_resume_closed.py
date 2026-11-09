"""A successful Practice save remains restorable after a secondary Tutor closes."""

from test_b2_materials import create_active_node, make_project
from test_learning_activities import action, body
from test_practice_conversation import start_practice
from test_practice_interaction import config


async def test_practice_save_discards_closed_secondary_node_session(b2_client):
    client = b2_client
    project, space, _ = await make_project(client, "Closed secondary discussion")
    node_id, version_id, revision_id = await create_active_node(client, project["id"], space["id"])
    target = {"kind": "node", "node_id": node_id, "graph_version_id": version_id,
              "node_revision_id": revision_id}
    node = await action(client, f"/spaces/{space['id']}/learning-activities", body(target))
    node_session_id = node["session"]["id"]
    created = await client.post(f"/spaces/{space['id']}/practices", json={
        "type": "quiz", "title": "Independent saved practice", "instructions": "Public instructions",
        "node_id": node_id, "node_revision_id": revision_id, "interaction_config": config(),
    })
    assert created.status_code == 201, created.text
    practice = created.json()
    chosen = await start_practice(client, practice, space)
    path = f"/spaces/{space['id']}/learning-resume"
    before = (await client.get(path)).json()
    assert before["sessions"]["node"]["id"] == node_session_id
    assert before["sessions"]["practice"]["id"] == chosen["session"]["id"]

    for state, operation in (("archived", "archive"), ("redacted", "request_delete")):
        lifecycle = await client.get(f"/sessions/{node_session_id}/lifecycle")
        assert lifecycle.status_code == 200, lifecycle.text
        preview = await client.get(f"/sessions/{node_session_id}/lifecycle-impact",
                                   params={"operation": operation})
        assert preview.status_code == 200, preview.text
        assert preview.json()["blockers"] == []
        closed = await client.post(f"/content-lifecycle/session/{node_session_id}", json={
            "state": state, "expected_revision": lifecycle.json()["revision"],
            "expected_session_revision": lifecycle.json()["session_revision"],
            "dependency_digest": preview.json()["dependency_digest"],
        })
        assert closed.status_code == 200, closed.text

    assert (await client.get(f"/sessions/{node_session_id}")).status_code == 410
    state = {"active_step_id": "edit", "responses": {}, "files": {"main": "int main(){return 6;}"}}
    saved = await client.put(f"/practices/{practice['id']}/workspace", json={
        "expected_revision": 0, "resume_file_id": "main", "state": state,
    })
    assert saved.status_code == 200, saved.text
    assert (await client.get(f"/practices/{practice['id']}/workspace")).json()["state"] == state
    resumed = await client.get(path)
    assert resumed.status_code == 200, resumed.text
    latest = resumed.json()
    assert latest["available"] is True, latest
    assert latest["revision"] > before["revision"]
    assert latest["target"] == {"kind": "practice", "practice_id": practice["id"]}
    assert latest["locator"] == {
        "kind": "practice", "workspace_revision": saved.json()["revision"], "step_id": "edit", "file_id": "main",
    }
    assert "node" not in latest["sessions"]
    assert latest["sessions"]["practice"]["id"] == chosen["session"]["id"]
