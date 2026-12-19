"""B5-A: material dependency closure protects lifecycle and future input."""

from types import SimpleNamespace

import pytest
from test_b2_materials import make_project, upload_one

from src.models import ContentLifecycle, ContextSnapshot, ExecutionRun, Message
from src.runtime.domain_handlers import model_input


async def test_work_proposal_does_not_acquire_unused_chat_history_dependencies(b2_client):
    project, space, _ = await make_project(b2_client, "Work scope preservation")
    upload = await upload_one(b2_client, space["id"])
    material_id = upload.json()["material"]["id"]
    created = (await b2_client.post(f"/spaces/{space['id']}/sessions", json={"title": "Work source"})).json()["session"]
    async with b2_client.b2_db.session() as session:
        snapshot = ContextSnapshot(project_id=project["id"], space_id=space["id"], session_id=created["id"],
                                   scope="session", focus={}, resolved_context={
                                       "source_dependencies": {"version": 1, "material_ids": [material_id],
                                                               "memory_refs": [], "snapshot_ids": []},
                                   })
        session.add(snapshot)
        await session.flush()
        session.add(Message(session_id=created["id"], seq=1, context_snapshot_id=snapshot.id,
                            role="assistant", content="UNUSED_CHAT_ANSWER"))
        await session.commit()
    generated = await b2_client.post(f"/projects/{project['id']}/proposals/generate", json={
        "space_id": space["id"], "session_id": created["id"], "goal": "Independent work proposal",
    })
    assert generated.status_code == 201, generated.text
    async with b2_client.b2_db.session() as session:
        frozen = await session.get(ContextSnapshot, generated.json()["context_snapshot_id"])
        assert frozen.resolved_context["source_dependencies"]["material_ids"] == []
        assert frozen.resolved_context["conversation_context"]["messages"] == []


@pytest.mark.parametrize("state", ["queued", "running", "awaiting_approval", "awaiting_review"])
async def test_referenced_chat_is_in_material_preview_and_blocks_delete(b2_client, state):
    project, space, _ = await make_project(b2_client, "Source closure")
    uploaded = await upload_one(b2_client, space["id"])
    assert uploaded.status_code == 201, uploaded.text
    material_id = uploaded.json()["material"]["id"]
    before = (await b2_client.get(f"/materials/{material_id}/lifecycle-impact")).json()
    async with b2_client.b2_db.session() as session:
        snapshot = ContextSnapshot(project_id=project["id"], space_id=space["id"], scope="space",
                                   focus={"kind": "space", "space_id": space["id"]},
                                   resolved_context={"source_references": [{"material_id": material_id}]})
        session.add(snapshot)
        await session.flush()
        run = ExecutionRun(project_id=project["id"], kind="chat", status=state,
                           context_snapshot_id=snapshot.id, input_data={})
        session.add(run)
        await session.commit()
    preview = (await b2_client.get(f"/materials/{material_id}/lifecycle-impact")).json()
    assert preview["active_runs"] == [{"run_id": run.id, "kind": "chat", "status": state}]
    assert preview["dependency_digest"] != before["dependency_digest"]
    assert preview["blockers"]
    deleted = await b2_client.post(f"/content-lifecycle/material/{material_id}", json={
        "state": "deleted", "expected_revision": 1, "dependency_digest": preview["dependency_digest"],
    })
    assert deleted.status_code == 409, deleted.text


@pytest.mark.parametrize("legacy_context", [
    {},
    {"source_dependencies": {"version": 1}, "confirmed_memory": [{"content": "IDENTITY_FREE_MEMORY"}]},
    {"source_dependencies": {"version": 1}, "legacy": {"confirmed_memory": [{"content": "NESTED_MEMORY"}]}},
])
async def test_future_input_excludes_unverifiable_assistant_but_preserves_user(b2_client, legacy_context):
    project, space, _ = await make_project(b2_client, "Historical input")
    created = (await b2_client.post(f"/spaces/{space['id']}/sessions", json={"title": "Legacy"})).json()["session"]
    async with b2_client.b2_db.session() as session:
        snapshot = ContextSnapshot(project_id=project["id"], space_id=space["id"], scope="session",
                                   session_id=created["id"], focus={}, resolved_context=legacy_context)
        session.add(snapshot)
        await session.flush()
        session.add_all([
            Message(session_id=created["id"], seq=1, context_snapshot_id=snapshot.id,
                    role="user", content="INDEPENDENT_QUESTION"),
            Message(session_id=created["id"], seq=2, context_snapshot_id=snapshot.id,
                    role="assistant", content="UNVERIFIABLE_DERIVED_TEXT"),
        ])
        await session.commit()
    response = await b2_client.post(f"/sessions/{created['id']}/messages", json={
        "content": "FOLLOW_UP", "expected_session_revision": 1, "request_id": "follow-up",
    })
    assert response.status_code == 201, response.text
    async with b2_client.b2_db.session() as session:
        run = await session.get(ExecutionRun, response.json()["run"]["id"])
    payload = await model_input(SimpleNamespace(db=b2_client.b2_db, data_dir=b2_client.b2_data_dir), run)
    contents = str(payload)
    assert "UNVERIFIABLE_DERIVED_TEXT" not in contents
    assert "INDEPENDENT_QUESTION" in contents and "FOLLOW_UP" in contents
    history = (await b2_client.get(f"/sessions/{created['id']}/messages")).json()
    assert history[1]["content"] == "UNVERIFIABLE_DERIVED_TEXT"


async def test_closed_multisource_answer_and_transitive_answer_leave_future_input(b2_client):
    from src.agents.dependencies import freeze_conversation

    project, space, _ = await make_project(b2_client, "Dependency closure")
    uploads = [await upload_one(b2_client, space["id"], request_id=f"source-{i}") for i in range(2)]
    material_ids = [response.json()["material"]["id"] for response in uploads]
    created = (await b2_client.post(f"/spaces/{space['id']}/sessions", json={"title": "Sources"})).json()["session"]
    async with b2_client.b2_db.session() as session:
        original = ContextSnapshot(project_id=project["id"], space_id=space["id"], scope="session",
                                   session_id=created["id"], focus={}, resolved_context={
                                       "source_dependencies": {"version": 1, "material_ids": material_ids,
                                                               "memory_refs": [], "snapshot_ids": []},
                                   })
        session.add(original)
        await session.flush()
        derived = ContextSnapshot(project_id=project["id"], space_id=space["id"], scope="session",
                                  session_id=created["id"], focus={}, resolved_context={
                                      "source_dependencies": {"version": 1, "material_ids": material_ids,
                                                              "memory_refs": [], "snapshot_ids": [original.id]},
                                  })
        session.add(derived)
        await session.flush()
        messages = [Message(session_id=created["id"], seq=1, context_snapshot_id=original.id,
                            role="user", content="ORIGINAL_QUESTION"),
                    Message(session_id=created["id"], seq=2, context_snapshot_id=original.id,
                            role="assistant", content="MULTI_SOURCE_ANSWER"),
                    Message(session_id=created["id"], seq=3, context_snapshot_id=derived.id,
                            role="assistant", content="DERIVED_ANSWER")]
        session.add_all(messages)
        await session.commit()
        valid = await freeze_conversation(session, session_id=created["id"], project_id=project["id"],
                                          data_dir=b2_client.b2_data_dir)
        assert [entry["id"] for entry in valid["messages"]] == [message.id for message in messages]
        assert valid["material_ids"] == sorted(material_ids)
        session.add(ContentLifecycle(kind="material", content_id=material_ids[0], state="deleted",
                                     dependency_digest="synthetic-source-closure"))
        await session.commit()
        closed = await freeze_conversation(session, session_id=created["id"], project_id=project["id"],
                                           data_dir=b2_client.b2_data_dir)
        assert [entry["id"] for entry in closed["messages"]] == [messages[0].id]
        assert {entry["message_id"] for entry in closed["excluded"]} == {messages[1].id, messages[2].id}
        assert closed["material_ids"] == []
    history = (await b2_client.get(f"/sessions/{created['id']}/messages")).json()
    assert [message["content"] for message in history] == ["ORIGINAL_QUESTION", "MULTI_SOURCE_ANSWER", "DERIVED_ANSWER"]
