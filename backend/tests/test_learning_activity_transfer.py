"""Version transfer exercises actual activity, session and resume routes with isolated SQLite."""

import json
from types import SimpleNamespace

from test_learning_activities import action, body, setup_space

from src.errors import AppError
from src.history.router import router as history_router
from src.models import ContextSnapshot, ExecutionRun
from src.runtime.domain_handlers import handle_model


async def version(client, graph, *, base=None, node_id=None, title="循环", objective="能用循环"):
    candidate = await client.post(f"/graphs/{graph['id']}/versions", json={
        "base_version_id": base, "nodes": [{"client_key": "a", "node_id": node_id, "title": title,
                                             "objective": objective, "knowledge_points": ["循环"]}], "edges": [],
    })
    assert candidate.status_code == 201, candidate.text
    row = candidate.json()
    confirmation = await client.post(f"/graph-versions/{row['id']}/decision", json={
        "decision": "confirm", "expected_active_version_id": base,
    })
    assert confirmation.status_code == 200, confirmation.text
    node = row["nodes"][0]
    return {"kind": "node", "graph_version_id": row["id"], "node_id": node["node_id"],
            "node_revision_id": node["node_revision_id"]}


async def setup_transfer(client, *, objective="能用循环"):
    _, space = await setup_space(client)
    graph = (await client.get(f"/spaces/{space['id']}/graph")).json()["graph"]
    source = await version(client, graph)
    path = f"/spaces/{space['id']}/learning-activities"
    started = await action(client, path, body(source))
    target = await version(client, graph, base=source["graph_version_id"], node_id=source["node_id"],
                           title="循环与应用", objective=objective)
    return space, path, source, target, started


def transfer_body(started, target, *, session_revision=None, activity_revision=0):
    theme = started["session"]
    return {"target": target, "source_session_id": theme["id"], "request_id": "move",
            "expected_session_revision": session_revision or theme["revision"],
            "expected_source_activity_revision": started["revision"],
            "expected_activity_revision": activity_revision}


async def test_transfer_keeps_original_message_version_and_history(b2_client):
    client = b2_client
    space, path, source, target, started = await setup_transfer(client)
    theme = started["session"]
    question = await client.post(f"/sessions/{theme['id']}/messages", json={
        "content": "我怎么检查循环终止条件？", "request_id": "original-question",
        "expected_session_revision": theme["revision"], "expected_activity_revision": started["revision"],
    })
    assert question.status_code == 201, question.text
    run_id = question.json()["run"]["id"]
    before = (await client.get(f"/sessions/{theme['id']}")).json()["session"]
    listed = await client.get(path + "/transfer", params={"target": json.dumps(target)})
    assert listed.status_code == 200, listed.text
    assert listed.json()["target_revision"] == 0
    candidate, = listed.json()["discussions"]
    assert candidate["session_id"] == theme["id"]
    assert candidate["source_target"] == source
    assert candidate["revision"] == before["revision"]
    payload = transfer_body(started, target, session_revision=before["revision"])
    moved = await client.post(path + "/transfer", json=payload)
    assert moved.status_code == 200, moved.text
    result = moved.json()
    assert result["session"]["id"] == theme["id"]
    assert result["session"]["activity_target"] == target
    assert result["session"]["revision"] == before["revision"] + 1
    assert result["session"]["prior_activity_targets"] == [source]
    assert result["current_session_id"] == theme["id"] and "send" in result["legal_actions"]
    assert (await client.post(path + "/transfer", json=payload)).json()["replayed"] is True
    resume = (await client.get(f"/spaces/{space['id']}/learning-resume")).json()
    assert resume["target"] == target and resume["sessions"]["node"]["id"] == theme["id"]

    historical = (await client.get(path + "/current", params={"target": json.dumps(source)})).json()
    assert historical["current_session_id"] is None and historical["revision"] == 2
    old_view, = historical["history"]
    assert old_view["id"] == theme["id"] and old_view["activity_target"] == source
    assert old_view["activity_revision"] == historical["revision"] and old_view["legal_actions"] == []
    replay = await action(client, path, body(source))
    assert replay["replayed"] and replay["session"]["id"] == theme["id"] and "send" not in replay["legal_actions"]
    assert replay["session"]["is_current_activity_session"] is False
    stale = await client.post(path + "/sessions", json=body(source, historical["revision"],
        mode="continue_existing", request_id="wrong-origin", session_id=theme["id"],
        expected_session_revision=result["session"]["revision"]))
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "ACTIVITY_SESSION_MISMATCH"

    class DelayedGateway:
        async def stream(self, *_args, **_kwargs):
            response = {"type": "response.completed", "response": {"id": "local-only", "status": "completed",
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "检查终止条件"}]}]}}
            yield "data: " + json.dumps(response) + "\n\n"

    async with client.b2_db.session() as db:
        run = await db.get(ExecutionRun, run_id)
        assert (await db.get(ContextSnapshot, run.context_snapshot_id)).focus["graph_version_id"] == source["graph_version_id"]
    await handle_model(SimpleNamespace(db=client.b2_db, gateway=DelayedGateway(), data_dir=client.b2_data_dir), run)
    rows = (await client.get(f"/sessions/{theme['id']}/messages")).json()
    assert [row["content"] for row in rows] == ["我怎么检查循环终止条件？", "检查终止条件"]
    assert all(row["context_snapshot"]["focus"]["graph_version_id"] == source["graph_version_id"] for row in rows)
    sent = await client.post(f"/sessions/{theme['id']}/messages", json={
        "content": "我已经看到新路线了。", "request_id": "new-question",
        "expected_session_revision": result["session"]["revision"], "expected_activity_revision": result["revision"],
    })
    assert sent.status_code == 201, sent.text
    assert sent.json()["message"]["context_snapshot"]["focus"]["graph_version_id"] == target["graph_version_id"]
    client.b2_app.include_router(history_router, prefix="/api/v1")
    before_transfer, = (await client.get("/history", params={
        "type": "run", "activity_id": started["activity"]["id"],
    })).json()["items"]
    after_transfer, = (await client.get("/history", params={
        "type": "run", "activity_id": result["activity"]["id"],
    })).json()["items"]
    assert before_transfer["id"] == run_id
    assert before_transfer["detail_target"]["source"]["graph_version_id"] == source["graph_version_id"]
    assert after_transfer["id"] == sent.json()["run"]["id"]
    assert after_transfer["detail_target"]["source"]["graph_version_id"] == target["graph_version_id"]


async def test_transfer_rejects_changed_competency_or_stale_pointers(b2_client):
    client = b2_client
    _, path, source, target, started = await setup_transfer(client, objective="能用递归")
    assert (await client.get(path + "/transfer", params={"target": json.dumps(target)})).json()["discussions"] == []
    assert (await client.post(path + "/transfer", json=transfer_body(started, target))).status_code == 409
    assert (await client.get(path + "/current", params={"target": json.dumps(source)})).json()["revision"] == 1

    _, path, source, target, started = await setup_transfer(client)
    current = await action(client, path, body(target, request_id="other-round"))
    stale = await client.post(path + "/transfer", json=transfer_body(started, target))
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "ACTIVITY_CONFLICT"
    theme_id = started["session"]["id"]
    pause = await client.patch(f"/sessions/{theme_id}", json={"status": "paused", "expected_revision": 1})
    assert pause.status_code == 200, pause.text
    good = transfer_body(started, target, session_revision=pause.json()["revision"], activity_revision=current["revision"])
    assert (await client.post(path + "/transfer", json={**good, "expected_source_activity_revision": 2})).status_code == 409
    final = await client.post(path + "/transfer", json=good)
    assert final.status_code == 200, final.text
    assert {item["id"] for item in final.json()["history"]} == {started["session"]["id"], current["session"]["id"]}
    assert final.json()["session"]["status"] == "active"
    assert final.json()["session"]["revision"] == pause.json()["revision"] + 1


async def test_transfer_rolls_back_bindings_and_receipts_when_checkpoint_fails(b2_client, monkeypatch):
    from src.learning import activity_transfer

    client = b2_client
    _, path, source, target, started = await setup_transfer(client)
    payload = transfer_body(started, target)

    async def fail_after_pointer_updates(*_args):
        raise AppError("RESUME_CONFLICT", "Synthetic checkpoint failure.", 409)

    with monkeypatch.context() as changes:
        changes.setattr(activity_transfer, "checkpoint_discussion", fail_after_pointer_updates)
        response = await client.post(path + "/transfer", json=payload)
    assert response.status_code == 409 and response.json()["error"]["code"] == "RESUME_CONFLICT"
    origin = (await client.get(path + "/current", params={"target": json.dumps(source)})).json()
    assert origin == started
    destination = (await client.get(path + "/current", params={"target": json.dumps(target)})).json()
    assert destination["activity"] is None and destination["history"] == []
    retry = await client.post(path + "/transfer", json=payload)
    assert retry.status_code == 200, retry.text
    assert retry.json()["replayed"] is False
