"""B6-A Store writes use isolated ASGI/SQLite, never a provider or persistent store."""

import json

import pytest
from sqlalchemy import event, func, select

from src.errors import AppError
from src.models import ContextSnapshot, ExecutionRun, MemoryCandidate, MemoryEntry, Message


async def project_space(client, title="Memory Store"):
    created = await client.post("/projects", json={"title": title})
    assert created.status_code == 201, created.text
    project = created.json()
    spaces = (await client.get(f"/projects/{project['id']}/spaces")).json()
    return project, spaces[0]


async def candidate(client, project, *, request_id="create", content="PRIVATE_MEMORY_BODY", **scope):
    response = await client.post(f"/projects/{project['id']}/memory-candidates", json={
        "layer": "project", "content": content, "request_id": request_id, **scope,
    })
    assert response.status_code == 201, response.text
    return response.json()


async def confirm(client, item, request_id="confirm"):
    body = {"decision": "confirm", "expected_revision": item["revision"], "request_id": request_id}
    response = await client.post(f"/memory-candidates/{item['id']}/decision", json=body)
    assert response.status_code == 200, response.text
    return response.json(), body


async def store_counts(client):
    from src.models import MemoryAuditEvent, MemoryOperationRequest

    async with client.b2_db.session() as session:
        return tuple([await session.scalar(select(func.count()).select_from(model)) for model in (
            MemoryCandidate, MemoryEntry, MemoryAuditEvent, MemoryOperationRequest, Message, ExecutionRun,
        )])


async def message_source(client, project, space):
    response = await client.post(f"/spaces/{space['id']}/sessions", json={"title": "Source discussion"})
    assert response.status_code == 201, response.text
    theme = response.json()["session"]
    async with client.b2_db.session() as session:
        snapshot = ContextSnapshot(project_id=project["id"], space_id=space["id"], session_id=theme["id"],
            scope="session", focus={"kind": "space", "space_id": space["id"]}, evidence_refs=[],
            resolved_context={"memory_refs": [], "confirmed_memory": [], "source_dependencies": {
                "version": 1, "material_ids": [], "memory_refs": [], "snapshot_ids": []}}, source="test_history")
        session.add(snapshot)
        await session.flush()
        message = Message(session_id=theme["id"], seq=1, role="user", content="I prefer concise examples.",
                          context_snapshot_id=snapshot.id)
        session.add(message)
        await session.commit()
        return theme, message.id


async def test_memory_writes_require_request_and_revision(b2_client):
    project, _ = await project_space(b2_client)
    missing = await b2_client.post(f"/projects/{project['id']}/memory-candidates", json={
        "layer": "project", "content": "Must be explicit",
    })
    assert missing.status_code == 422, missing.text
    item = await candidate(b2_client, project)
    missing = await b2_client.post(f"/memory-candidates/{item['id']}/decision", json={"decision": "confirm"})
    assert missing.status_code == 422, missing.text
    decided, _ = await confirm(b2_client, item)
    path = f"/memory/{decided['memory_entry_id']}"
    assert (await b2_client.patch(path, json={"content": "no version"})).status_code == 422
    assert (await b2_client.delete(path)).status_code == 422


async def test_topic_cas_replay_tombstone_and_audit_have_one_transaction(b2_client):
    project, space = await project_space(b2_client)
    item = await candidate(b2_client, project, context_space_id=space["id"])
    replay = await candidate(b2_client, project, context_space_id=space["id"])
    assert replay["id"] == item["id"]
    decided, confirm_body = await confirm(b2_client, item)
    identifier = decided["memory_entry_id"]
    path = f"/memory/{identifier}"
    edit = {"content": "PRIVATE_CHANGED_BODY", "expected_revision": 1, "request_id": "edit"}
    changed = await b2_client.patch(path, json=edit)
    assert changed.status_code == 200, changed.text
    assert changed.json()["revision"] == 2 and changed.json()["context_space_id"] == space["id"]
    before = await store_counts(b2_client)
    assert (await b2_client.patch(path, json=edit)).json()["revision"] == 2
    assert await store_counts(b2_client) == before
    stale = await b2_client.patch(path, json={**edit, "request_id": "stale"})
    assert stale.status_code == 409, stale.text
    conflict = await b2_client.patch(path, json={**edit, "content": "different payload"})
    assert conflict.status_code == 409, conflict.text
    deleted = await b2_client.delete(path, params={"expected_revision": 2, "request_id": "delete"})
    assert deleted.status_code == 204, deleted.text
    before = await store_counts(b2_client)
    assert (await b2_client.delete(path, params={"expected_revision": 2, "request_id": "delete"})).status_code == 204
    assert (await b2_client.post(f"/memory-candidates/{item['id']}/decision", json=confirm_body)).status_code == 200
    assert await store_counts(b2_client) == before
    async with b2_client.b2_db.session() as session:
        entry = await session.get(MemoryEntry, identifier)
        assert entry.status == "revoked" and entry.deleted and entry.revision == 3
        assert entry.content == "" and entry.history == [] and entry.index_dirty
    audit = await b2_client.get(path + "/audit", params={"limit": 2})
    assert audit.status_code == 200, audit.text
    assert len(audit.json()["items"]) == 2 and audit.json()["next_cursor"]
    later = await b2_client.get(path + "/audit", params={"limit": 2, "cursor": audit.json()["next_cursor"]})
    assert later.status_code == 200, later.text
    events = audit.json()["items"] + later.json()["items"]
    assert {row["action"] for row in events} >= {"confirm", "modify", "revoke"}
    assert "PRIVATE_MEMORY_BODY" not in json.dumps(events) and "PRIVATE_CHANGED_BODY" not in json.dumps(events)


async def test_light_confirmation_is_idempotent_and_source_closure_is_enforced(b2_client):
    project, space = await project_space(b2_client)
    theme, message_id = await message_source(b2_client, project, space)
    path = f"/sessions/{theme['id']}/memory-confirmations"
    body = {"source_message_id": message_id, "content": "concise examples", "scope": "personal",
            "expected_session_revision": theme["revision"], "request_id": "remember-source"}
    response = await b2_client.post(path, json=body)
    assert response.status_code == 201, response.text
    entry_value = response.json()
    assert entry_value["layer"] == "personal" and entry_value["context_space_id"] is None
    assert entry_value["source_refs"][0]["message_id"] == message_id
    assert "concise examples" not in json.dumps(entry_value["source_refs"])
    before = await store_counts(b2_client)
    assert (await b2_client.post(path, json=body)).json()["id"] == entry_value["id"]
    assert await store_counts(b2_client) == before
    bad = await b2_client.post(path, json={**body, "request_id": "fake-excerpt", "content": "not in source"})
    assert bad.status_code == 422, bad.text
    independent = await b2_client.post(path, json={**body, "request_id": "independent",
        "source_message_id": None, "content": "An independent preference"})
    assert independent.status_code == 201, independent.text
    assert independent.json()["source_refs"] == []
    from src.memory.sources import validate_memory_sources
    from src.models import ContentLifecycle

    async with b2_client.b2_db.session() as session:
        entry = await session.get(MemoryEntry, entry_value["id"])
        await validate_memory_sources(session, entry)
        session.add(ContentLifecycle(kind="session", content_id=theme["id"], state="archived",
                                     dependency_digest="synthetic-source-close"))
        await session.commit()
    async with b2_client.b2_db.session() as session:
        with pytest.raises(AppError):
            await validate_memory_sources(session, await session.get(MemoryEntry, entry_value["id"]))
        await validate_memory_sources(session, await session.get(MemoryEntry, independent.json()["id"]))


@pytest.mark.parametrize("failure_table", ["memory_audit_event", "memory_operation_request"])
async def test_light_confirmation_failure_rolls_back_store_audit_and_receipt(b2_client, failure_table):
    project, space = await project_space(b2_client)
    theme, _ = await message_source(b2_client, project, space)
    before = await store_counts(b2_client)

    def fail(_connection, _cursor, statement, _parameters, _context, _many):
        if statement.startswith("INSERT INTO " + failure_table):
            raise RuntimeError("Injected memory transaction failure")

    engine = b2_client.b2_db.engine.sync_engine
    event.listen(engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="Injected memory"):
            await b2_client.post(f"/sessions/{theme['id']}/memory-confirmations", json={
                "content": "Explicit topic fact", "scope": "topic", "expected_session_revision": 1,
                "request_id": "atomic-failure",
            })
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    assert await store_counts(b2_client) == before


async def test_topic_scope_and_audit_cursor_cannot_cross_targets(b2_client):
    project, space = await project_space(b2_client)
    other_project, other_space = await project_space(b2_client, "Other project")
    for scope in ({"layer": "project", "context_space_id": other_space["id"]},
                  {"layer": "personal", "context_space_id": space["id"]}):
        denied = await b2_client.post(f"/projects/{project['id']}/memory-candidates", json={
            "content": "wrong scope", "request_id": "bad-scope", **scope,
        })
        assert denied.status_code in {409, 422}, denied.text
    first, _ = await confirm(b2_client, await candidate(b2_client, project))
    second, _ = await confirm(b2_client, await candidate(b2_client, other_project, request_id="second"), "second-confirm")
    changed = await b2_client.patch(f"/memory/{first['memory_entry_id']}", json={
        "content": "changed", "expected_revision": 1, "request_id": "one-edit",
    })
    assert changed.status_code == 200, changed.text
    page = await b2_client.get(f"/memory/{first['memory_entry_id']}/audit", params={"limit": 1})
    assert page.status_code == 200 and page.json()["next_cursor"], page.text
    denied = await b2_client.get(f"/memory/{second['memory_entry_id']}/audit", params={
        "cursor": page.json()["next_cursor"], "limit": 1,
    })
    assert denied.status_code == 422, denied.text
