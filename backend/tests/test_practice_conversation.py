"""Practice collaboration uses one accurate conversation and one transaction."""

import json

import pytest
from sqlalchemy import func, select
from test_contextual_learning import context_client as context_client
from test_practice_interaction import make

from src.errors import AppError
from src.models import ContextSnapshot, ExecutionRun, Message


async def start_practice(client, practice, space):
    result = await client.post(f"/spaces/{space['id']}/learning-activities/sessions", json={
        "target": {"kind": "practice", "practice_id": practice["id"]}, "mode": "reuse_or_start",
        "expected_activity_revision": 0, "request_id": "practice-start",
    })
    assert result.status_code == 200, result.text
    return result.json()


async def test_three_rounds_share_persistent_messages_and_keep_private_answers_out(context_client, tmp_path):
    from test_node_practice import execute

    practice, space = await make(context_client)
    activity = await start_practice(context_client, practice, space)
    theme = activity["session"]
    requests = []
    for turn in range(3):
        detail = (await context_client.get(f"/sessions/{theme['id']}")).json()
        sent = await context_client.post(f"/practices/{practice['id']}/assist", json={
            "expected_revision": 0, "step_id": "edit", "file_id": "main", "action": "hint",
            "question": f"Question {turn}", "request_id": f"practice-turn-{turn}",
            "session_id": theme["id"], "expected_session_revision": detail["session"]["revision"],
            "expected_activity_revision": activity["revision"],
        })
        assert sent.status_code == 201, sent.text
        run = await execute(context_client, tmp_path, sent.json()["id"],
                            {"message": f"Public answer {turn}", "changes": []}, requests)
        assert run.status == "succeeded", run.error
        history = (await context_client.get(f"/sessions/{theme['id']}/messages")).json()
        assert [message["role"] for message in history] == ["user", "assistant"] * (turn + 1)
        assert history[-1]["run_id"] == run.id and history[-1]["content"] == f"Public answer {turn}"
        if turn:
            assert f"Public answer {turn - 1}" in json.dumps(requests[-1])
    assert "required_fragments" not in json.dumps(requests)
    assert "grading" not in json.dumps([request["input"] for request in requests])
    assert "confirmed_memory" not in json.dumps([request["input"] for request in requests])
    assert (await context_client.get(f"/sessions/{theme['id']}" )).json()["session"]["id"] == theme["id"]


async def counts(client):
    async with client.context_db.session() as session:
        return tuple([await session.scalar(select(func.count()).select_from(model))
                      for model in (Message, ContextSnapshot, ExecutionRun)])


async def test_assist_replay_returns_current_draft_ack_without_clearing_new_input(context_client):
    practice, space = await make(context_client)
    activity = await start_practice(context_client, practice, space)
    theme = activity["session"]
    draft_path = f"/sessions/{theme['id']}/drafts/message_composer/default"
    saved = await context_client.put(draft_path, json={"content": "First question", "expected_revision": 0})
    assert saved.status_code == 200, saved.text
    body = {
        "expected_revision": 0, "step_id": "edit", "file_id": "main", "action": "hint",
        "question": "First question", "request_id": "lost-assist-ack", "session_id": theme["id"],
        "expected_session_revision": theme["revision"], "expected_activity_revision": activity["revision"],
        "expected_draft_revision": saved.json()["revision"],
    }
    path = f"/practices/{practice['id']}/assist"
    submitted = await context_client.post(path, json=body)
    assert submitted.status_code == 201, submitted.text
    first = submitted.json()
    assert first["draft_cleared"] is True and first["draft_state"]["content"] == ""
    before_replay = await counts(context_client)
    replayed = await context_client.post(path, json=body)
    assert replayed.status_code == 201, replayed.text
    ack = replayed.json()
    assert ack["draft_state"] == first["draft_state"]
    assert ack["id"] == first["id"] and ack["message"]["id"] == first["message"]["id"]
    assert ack["session_revision"] == first["session_revision"]
    assert ack["activity_revision"] == activity["revision"]
    assert ack["draft_cleared"] is False
    assert await counts(context_client) == before_replay

    next_draft = await context_client.put(draft_path, json={
        "content": "Next question already edited", "expected_revision": ack["draft_state"]["revision"],
    })
    assert next_draft.status_code == 200, next_draft.text
    repeated = await context_client.post(path, json=body)
    assert repeated.status_code == 201, repeated.text
    assert repeated.json()["draft_state"] == next_draft.json()
    assert repeated.json()["draft_cleared"] is False
    assert (await context_client.get(draft_path)).json() == next_draft.json()
    assert await counts(context_client) == before_replay


async def test_new_assist_requires_explicit_activity_without_writes(context_client):
    practice, _space = await make(context_client)
    before = await counts(context_client)
    response = await context_client.post(f"/practices/{practice['id']}/assist", json={
        "expected_revision": 0, "step_id": "edit", "file_id": "main", "action": "hint",
        "question": "Explain this code", "request_id": "missing-binding",
    })
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "SESSION_ACTIVITY_REQUIRED"
    assert await counts(context_client) == before


async def test_chat_and_assist_exclude_each_other_in_same_session(context_client):
    from src.runtime.queue import create_run

    practice, space = await make(context_client)
    theme = (await context_client.post(f"/spaces/{space['id']}/sessions", json={"title": "Single writer"})).json()["session"]
    async with context_client.context_db.session() as session:
        await create_run(session, practice["project_id"], "chat", {}, session_id=theme["id"])
        await session.commit()
        with pytest.raises(AppError) as error:
            await create_run(session, practice["project_id"], "practice_assist", {}, session_id=theme["id"])
        assert error.value.code == "session_busy"


@pytest.mark.parametrize("failure_stage", ["enqueue", "completion"])
async def test_assist_failure_does_not_leave_partial_messages_or_proposals(context_client, tmp_path, failure_stage):
    from sqlalchemy import event
    from test_node_practice import execute

    from src.models import PracticeEditProposal, Session

    practice, space = await make(context_client)
    activity = await start_practice(context_client, practice, space)
    theme = activity["session"]
    before = await counts(context_client)

    def fail_transaction(_connection, _cursor, statement, _parameters, _context, _many):
        target = "INSERT INTO execution_run" if failure_stage == "enqueue" else "INSERT INTO message"
        if statement.startswith(target):
            raise RuntimeError("Injected transaction failure")

    engine = context_client.context_db.engine.sync_engine
    if failure_stage == "enqueue":
        event.listen(engine, "before_cursor_execute", fail_transaction)
    try:
        body = {"expected_revision": 0, "step_id": "edit", "file_id": "main", "action": "suggest_change",
                "question": "Atomic request", "request_id": "atomic-assist", "session_id": theme["id"],
                "expected_session_revision": theme["revision"], "expected_activity_revision": activity["revision"]}
        if failure_stage == "enqueue":
            with pytest.raises(RuntimeError, match="Injected"):
                await context_client.post(f"/practices/{practice['id']}/assist", json=body)
            assert await counts(context_client) == before
            async with context_client.context_db.session() as session:
                assert (await session.get(Session, theme["id"])).revision == theme["revision"]
        else:
            sent = await context_client.post(f"/practices/{practice['id']}/assist", json=body)
            assert sent.status_code == 201, sent.text
            event.listen(engine, "before_cursor_execute", fail_transaction)
            result = await execute(context_client, tmp_path, sent.json()["id"], {"message": "A public suggestion",
                "changes": [{"file_id": "main", "text": "int main(){return 6;}"}]}, [])
            assert result.status == "failed"
            async with context_client.context_db.session() as session:
                assert not list(await session.scalars(select(PracticeEditProposal)))
                history = list(await session.scalars(select(Message).where(Message.session_id == theme["id"])))
                assert [message.role for message in history] == ["user"]
    finally:
        event.remove(engine, "before_cursor_execute", fail_transaction)
