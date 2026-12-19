"""B6-A credentials never widen legacy or topic memory scopes."""

import hashlib
from copy import deepcopy

import pytest
from test_b2_materials import make_project

from src.errors import AppError
from src.memory import service
from src.memory.service import MemoryLease, confirmed_for_project, memory_ref, validate_memory_refs
from src.models import MemoryEntry, Session


def entry_for(project, **values):
    return MemoryEntry(project_id=project["id"], workspace_id=project["workspace_id"],
        layer="project", content="bounded memory", source="user", candidate_id=values.pop("candidate_id", "candidate"),
        revision=1, status="confirmed", deleted=False, **values)


def legacy_ref(entry):
    return {"memory_id": entry.id, "revision": entry.revision,
        "content_sha256": hashlib.sha256(entry.content.encode()).hexdigest(),
        "scope": {key: getattr(entry, key) for key in
                  ("layer", "project_id", "workspace_id", "user_id", "session_id", "node_id")}}


def test_new_memory_credentials_are_versioned_and_bind_topic_and_source_metadata():
    entry = MemoryEntry(id="memory", project_id="project", workspace_id="workspace", layer="project",
        content="bounded", revision=1)
    entry.context_space_id = "space"
    entry.source_refs = []
    ref = memory_ref(entry)
    assert ref["format_version"] == 2
    assert ref["scope"]["context_space_id"] == "space"
    assert "sources_sha256" in ref


async def test_old_null_scope_credentials_stay_valid_but_cannot_authorize_topic(b2_client):
    project, space, _ = await make_project(b2_client, "Legacy credentials")
    async with b2_client.b2_db.session() as session:
        entry = entry_for(project)
        session.add(entry)
        await session.commit()
        old = legacy_ref(entry)
        await validate_memory_refs(session, [old], project_id=project["id"])
        entry.context_space_id = space["id"]
        await session.commit()
        with pytest.raises(AppError) as failure:
            await validate_memory_refs(session, [old], project_id=project["id"], space_id=space["id"])
        assert failure.value.code == "MEMORY_CONTEXT_CHANGED"


async def test_topic_batch_validation_needs_exact_owned_space_and_unknown_format_rejects(b2_client):
    project, space, _ = await make_project(b2_client, "Topic scope")
    second = (await b2_client.post(f"/projects/{project['id']}/spaces", json={"name": "Other", "capabilities": ["learning"]})).json()
    async with b2_client.b2_db.session() as session:
        entry = entry_for(project, context_space_id=space["id"])
        session.add(entry)
        await session.commit()
        ref = memory_ref(entry)
        await validate_memory_refs(session, [ref], project_id=project["id"], space_id=space["id"])
        for wrong_space in (None, second["id"]):
            with pytest.raises(AppError):
                await validate_memory_refs(session, [ref], project_id=project["id"], space_id=wrong_space)
        unknown = deepcopy(ref)
        unknown["format_version"] = 999
        with pytest.raises(AppError):
            await validate_memory_refs(session, [unknown], project_id=project["id"], space_id=space["id"])
        # A does not activate retrieval or silently feed all scoped entries to old selectors.
        assert await confirmed_for_project(session, project["id"]) == []


async def test_source_closure_cannot_cross_an_outbound_memory_lease(b2_client, monkeypatch):
    project, space, _ = await make_project(b2_client, "Source closure ordering")
    async with b2_client.b2_db.session() as session:
        source = Session(project_id=project["id"], space_id=space["id"], title="Source", status="active")
        session.add(source)
        await session.commit()
        source_id = source.id
    impact = await b2_client.get(f"/sessions/{source_id}/lifecycle-impact", params={"operation": "archive"})
    assert impact.status_code == 200, impact.text
    body = {"state": "archived", "expected_revision": 1, "expected_session_revision": 1,
            "dependency_digest": impact.json()["dependency_digest"]}
    path = f"/content-lifecycle/session/{source_id}"
    monkeypatch.setattr(service, "MEMORY_EGRESS_WAIT_SECONDS", 0.03)
    async with MemoryLease(b2_client.b2_db.engine):
        blocked = await b2_client.post(path, json=body)
        assert blocked.status_code == 409
        assert blocked.json()["error"]["code"] == "MEMORY_COORDINATION_BUSY"
    closed = await b2_client.post(path, json=body)
    assert closed.status_code == 200, closed.text
