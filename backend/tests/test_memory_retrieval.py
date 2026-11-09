"""Behavior of scoped lexical retrieval through the real chat and egress boundaries."""
import pytest
from sqlalchemy import select
from test_b2_materials import make_project
from test_b6_memory_scope import entry_for
from test_learning_activities import action, body

from src.errors import AppError
from src.models import ContextSnapshot, ExecutionRun, MemoryAuditEvent


async def start_chat(client):
    project, space, _ = await make_project(client)
    discussion = await action(client, f"/spaces/{space['id']}/learning-activities",
                              body({"kind": "exploration", "title": "检索测试"}))
    return project, space, discussion["session"]["id"]


async def ask(client, session_id, content, request_id="query"):
    reply = await client.post(f"/sessions/{session_id}/messages", json={
        "content": content, "request_id": request_id,
        "expected_session_revision": 1, "expected_activity_revision": 1,
    })
    assert reply.status_code == 201, reply.text
    return reply.json()


async def settle(client, reply):
    async with client.b2_db.session() as db:
        run = await db.get(ExecutionRun, reply["run"]["id"])
        run.status = "failed"
        await db.commit()


async def test_missing_index_explains_empty_memory_without_legacy_fallback(b2_client):
    project, _, session_id = await start_chat(b2_client)
    async with b2_client.b2_db.session() as db:
        db.add(entry_for(project))
        await db.commit()
    reply = await ask(b2_client, session_id, "结合")
    async with b2_client.b2_db.session() as db:
        snapshot = await db.get(ContextSnapshot, reply["run"]["context_snapshot_id"])
        assert snapshot.resolved_context["confirmed_memory"] == []
    assert reply["message"]["memory_coverage"]["status"] == "unavailable"


async def test_scope_before_top_k_and_stale_index_never_authorizes_egress(b2_client, monkeypatch):
    from src.agents.chat_context import chat_payload
    from src.memory import retrieval
    from src.memory.egress import OutboundBody

    client = b2_client
    project, space, session_id = await start_chat(client)
    other = (await client.post(f"/projects/{project['id']}/spaces", json={
        "name": "不同主题", "capabilities": ["learning"],
    })).json()
    async with client.b2_db.session() as db:
        target = entry_for(project, context_space_id=space["id"])
        target.content = "实验测定结合亲和力"
        db.add(target)
        for i in range(24):
            foreign = entry_for(project, candidate_id=f"foreign-{i}", context_space_id=other["id"])
            foreign.content = "亲和力"
            db.add(foreign)
        await db.commit()
        memory_id = target.id

    assert await retrieval.rebuild_index(client.b2_db, client.b2_data_dir)
    reply = await ask(client, session_id, "请解释亲和力")
    assert reply["message"]["memory_coverage"]["included_count"] == 1
    assert reply["message"]["memory_coverage"]["candidate_count"] == 1
    run_id = reply["run"]["id"]
    async with client.b2_db.session() as db:
        run = await db.get(ExecutionRun, run_id)
        snapshot = await db.get(ContextSnapshot, run.context_snapshot_id)
        assert [ref["memory_id"] for ref in snapshot.resolved_context["memory_refs"]] == [memory_id]
        payload = await chat_payload(db, snapshot, trigger_message_id=reply["message"]["id"])
        run.status = "running"
        await db.commit()
    async with OutboundBody(client.b2_db, run_id, "local-audit", payload) as stream:
        chunks = [chunk async for chunk in stream]
    assert len(chunks) == 1 and "实验测定结合亲和力".encode() in chunks[0]
    async with client.b2_db.session() as db:
        events = list(await db.scalars(select(MemoryAuditEvent).where(MemoryAuditEvent.memory_id == memory_id)))
        assert {event.action for event in events} == {"validated", "outbound_started"}
        assert all(event.source_refs == [] for event in events)

    changed = await client.patch(f"/memory/{memory_id}", json={
        "content": "改版后的结合说明", "request_id": "revise", "expected_revision": 1,
    })
    assert changed.status_code == 200, changed.text
    with pytest.raises(AppError, match="记忆"):
        async with OutboundBody(client.b2_db, run_id, "blocked", payload):
            pytest.fail("stale frozen memory reached the outbound body")
    await settle(client, reply)
    stale = await ask(client, session_id, "亲和力", "stale")
    assert stale["message"]["memory_coverage"]["status"] == "no_valid_match"
    assert stale["message"]["memory_coverage"]["excluded"]["store"] == 1
    await settle(client, stale)

    def fail_publish(*_):
        raise PermissionError("synthetic publish failure")

    with monkeypatch.context() as scoped:
        scoped.setattr(retrieval.os, "replace", fail_publish)
        assert not await retrieval.rebuild_index(client.b2_db, client.b2_data_dir)
    still_stale = await ask(client, session_id, "亲和力", "stale-after-failure")
    assert still_stale["message"]["memory_coverage"]["status"] == "no_valid_match"
    await settle(client, still_stale)
    assert await retrieval.rebuild_index(client.b2_db, client.b2_data_dir)
    current = await ask(client, session_id, "结合", "rebuilt")
    assert current["message"]["memory_coverage"]["status"] == "matched"
    await settle(client, current)
    removed = await client.delete(f"/memory/{memory_id}", params={"request_id": "revoke", "expected_revision": 2})
    assert removed.status_code == 204, removed.text
    revoked = await ask(client, session_id, "结合", "revoked")
    assert revoked["message"]["memory_coverage"]["status"] == "no_valid_match"


async def test_bound_practice_assist_uses_topic_without_personal_memory(b2_client):
    from test_practice_conversation import start_practice
    from test_practice_interaction import make

    from src.identity.service import get_default_workspace
    from src.memory.retrieval import rebuild_index
    from src.runtime.practice_interaction_handler import assist_payload

    client = b2_client
    practice, space = await make(client)
    activity = await start_practice(client, practice, space)
    theme = activity["session"]
    async with client.b2_db.session() as db:
        workspace = await get_default_workspace(db)
        project = {"id": practice["project_id"], "workspace_id": workspace.id}
        topic = entry_for(project, context_space_id=space["id"])
        topic.content = "结合代码中的公开示例"
        personal = entry_for(project, candidate_id="personal", user_id=workspace.owner_user_id)
        personal.layer = "personal"
        personal.content = "结合个人偏好"
        db.add_all([topic, personal])
        await db.commit()
        topic_id = topic.id
    assert await rebuild_index(client.b2_db, client.b2_data_dir)
    reply = await client.post(f"/practices/{practice['id']}/assist", json={
        "expected_revision": 0, "step_id": "edit", "file_id": "main", "action": "hint",
        "question": "什么是结合？", "request_id": "assist-memory", "session_id": theme["id"],
        "expected_session_revision": theme["revision"], "expected_activity_revision": activity["revision"],
    })
    assert reply.status_code == 201, reply.text
    assert reply.json()["message"]["memory_coverage"]["included_count"] == 1
    async with client.b2_db.session() as db:
        run = await db.get(ExecutionRun, reply.json()["id"])
        snapshot = await db.get(ContextSnapshot, run.context_snapshot_id)
        assert [ref["memory_id"] for ref in snapshot.resolved_context["memory_refs"]] == [topic_id]
        payload = await assist_payload(db, snapshot, run, data_dir=client.b2_data_dir)
    context = payload["input"][0]["content"]
    assert "结合代码中的公开示例" in context
    assert "结合个人偏好" not in context
    assert "required_fragments" not in context
