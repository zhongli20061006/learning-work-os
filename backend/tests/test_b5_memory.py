"""B5-A: frozen memory must remain revocable up to outbound body transmission."""

import asyncio
import json
import subprocess
import sys
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select
from test_b2_materials import make_project

from src.errors import AppError
from src.models import Budget, ContextSnapshot, ExecutionRun, MemoryEntry, RunEvent, SessionDraft, UsageRecord
from src.runtime.domain_handlers import model_input


async def confirmed_memory(client, project, content="FROZEN_MEMORY", layer="project"):
    candidate = await client.post(f"/projects/{project['id']}/memory-candidates", json={
        "layer": layer, "content": content, "request_id": "create-" + content,
    })
    assert candidate.status_code == 201, candidate.text
    decision = await client.post(f"/memory-candidates/{candidate.json()['id']}/decision",
                                json={"decision": "confirm", "expected_revision": 1, "request_id": "confirm-" + content})
    assert decision.status_code == 200, decision.text
    return decision.json()["memory_entry_id"]


async def queued_chat(client, space, request_id="memory-chat"):
    created = await client.post(f"/spaces/{space['id']}/sessions", json={"title": "Memory"})
    assert created.status_code == 201, created.text
    theme = created.json()["session"]
    sent = await client.post(f"/sessions/{theme['id']}/messages", json={
        "content": "A question", "request_id": request_id,
        "expected_session_revision": theme["revision"],
    })
    assert sent.status_code == 201, sent.text
    async with client.b2_db.session() as session:
        run = await session.get(ExecutionRun, sent.json()["run"]["id"])
    return theme, run


@pytest.mark.parametrize("change", ["delete", "edit"])
async def test_changed_frozen_memory_stops_queued_input(b2_client, change):
    project, space, _ = await make_project(b2_client, "Memory revocation")
    identifier = await confirmed_memory(b2_client, project)
    _theme, run = await queued_chat(b2_client, space)
    if change == "delete":
        response = await b2_client.delete(f"/memory/{identifier}", params={"expected_revision": 1, "request_id": "delete"})
    else:
        response = await b2_client.patch(f"/memory/{identifier}", json={"content": "EDITED_MEMORY", "expected_revision": 1, "request_id": "edit"})
    assert response.status_code in {200, 204}
    with pytest.raises(AppError) as failure:
        await model_input(SimpleNamespace(db=b2_client.b2_db), run)
    assert failure.value.code == "MEMORY_CONTEXT_CHANGED"


async def test_worker_consumes_only_frozen_memory_and_strips_legacy_arrays(b2_client):
    project, space, _ = await make_project(b2_client, "No live additions")
    identifier = await confirmed_memory(b2_client, project)
    _theme, run = await queued_chat(b2_client, space)
    await confirmed_memory(b2_client, project, "LATE_MEMORY")
    payload = await model_input(SimpleNamespace(db=b2_client.b2_db), run)
    encoded = json.dumps(payload)
    assert "FROZEN_MEMORY" in encoded and "LATE_MEMORY" not in encoded
    async with b2_client.b2_db.session() as session:
        frozen = await session.get(ContextSnapshot, run.context_snapshot_id)
        assert frozen.resolved_context["memory_refs"][0]["memory_id"] == identifier
        value = dict(frozen.resolved_context)
        value.pop("memory_refs")
        value["legacy"] = {"confirmed_memory": [{"content": "NESTED_LEGACY_MEMORY"}]}
        frozen.resolved_context = value
        await session.commit()
    legacy = json.dumps(await model_input(SimpleNamespace(db=b2_client.b2_db), run))
    assert "FROZEN_MEMORY" not in legacy and "NESTED_LEGACY_MEMORY" not in legacy


@pytest.mark.parametrize("kind,target,body", [
    ("message_composer", "default", {"content": "blocked", "expected_revision": 0}),
    ("practice_code", "practice", {"content": "blocked", "expected_revision": 0}),
    ("message_composer", "default/references", {
        "source_references": [], "expected_references_revision": 0,
    }),
])
async def test_completed_session_rejects_all_drafts_without_writes(b2_client, kind, target, body):
    _project, space, _ = await make_project(b2_client, "Completed drafts")
    created = (await b2_client.post(f"/spaces/{space['id']}/sessions", json={"title": "Done"})).json()["session"]
    completed = await b2_client.patch(f"/sessions/{created['id']}", json={
        "status": "completed", "expected_revision": created["revision"],
    })
    assert completed.status_code == 200, completed.text
    response = await b2_client.put(f"/sessions/{created['id']}/drafts/{kind}/{target}", json=body)
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "SESSION_COMPLETED"
    async with b2_client.b2_db.session() as session:
        assert list(await session.scalars(select(SessionDraft))) == []


async def test_memory_revision_advances_on_edit_and_delete(b2_client):
    project, _space, _ = await make_project(b2_client, "Memory versions")
    identifier = await confirmed_memory(b2_client, project)
    first = (await b2_client.get(f"/projects/{project['id']}/memory")).json()[0]
    assert first["revision"] == 1
    edit = await b2_client.patch(f"/memory/{identifier}", json={"content": "new", "expected_revision": 1, "request_id": "edit"})
    assert edit.status_code == 200 and edit.json()["revision"] == 2
    noop = await b2_client.patch(f"/memory/{identifier}", json={"content": "new", "expected_revision": 2, "request_id": "noop"})
    assert noop.json()["revision"] == 2
    assert (await b2_client.delete(f"/memory/{identifier}", params={"expected_revision": 2, "request_id": "delete"})).status_code == 204
    async with b2_client.b2_db.session() as session:
        entry = await session.get(MemoryEntry, identifier)
        assert entry.revision == 3 and entry.deleted and entry.status == "revoked"


@pytest.mark.parametrize("streaming", [False, True])
async def test_gateway_rechecks_personal_memory_after_payload_was_built(b2_client, streaming):
    from src.model_gateway.service import Gateway

    owner, _owner_space, _ = await make_project(b2_client, "Personal owner")
    identifier = await confirmed_memory(b2_client, owner, layer="personal")
    _project, space, _ = await make_project(b2_client, "Another project")
    _theme, run = await queued_chat(b2_client, space)
    payload = await model_input(SimpleNamespace(db=b2_client.b2_db), run)
    async with b2_client.b2_db.session() as session:
        (await session.get(ExecutionRun, run.id)).status = "running"
        await session.commit()
    assert (await b2_client.delete(f"/memory/{identifier}", params={"expected_revision": 1, "request_id": "delete"})).status_code == 204
    calls = []
    gateway = Gateway(b2_client.b2_db, api_key="example", transport=httpx.MockTransport(
        lambda request: calls.append(request) or httpx.Response(200, json={})))
    with pytest.raises(AppError) as failure:
        if streaming:
            _ = [chunk async for chunk in gateway.stream(run.id, "chat", payload, request_id="stale")]
        else:
            await gateway.respond(run.id, "chat", payload, request_id="stale")
    assert failure.value.code == "MEMORY_CONTEXT_CHANGED"
    assert calls == []


async def test_revocation_after_reservation_releases_budget_without_outbound(b2_client, monkeypatch):
    from src.model_gateway.service import Gateway

    project, space, _ = await make_project(b2_client, "Race before send")
    identifier = await confirmed_memory(b2_client, project)
    _theme, run = await queued_chat(b2_client, space)
    payload = await model_input(SimpleNamespace(db=b2_client.b2_db), run)
    async with b2_client.b2_db.session() as session:
        (await session.get(ExecutionRun, run.id)).status = "running"
        await session.commit()
    calls = []
    gateway = Gateway(b2_client.b2_db, api_key="example", transport=httpx.MockTransport(
        lambda request: calls.append(request) or httpx.Response(200, json={})))
    reserve = gateway.reserve

    async def reserve_then_revoke(*args, **kwargs):
        record = await reserve(*args, **kwargs)
        assert (await b2_client.delete(f"/memory/{identifier}", params={"expected_revision": 1, "request_id": "delete"})).status_code == 204
        return record

    monkeypatch.setattr(gateway, "reserve", reserve_then_revoke)
    with pytest.raises(AppError, match="记忆"):
        await gateway.respond(run.id, "chat", payload, request_id="reserved-race")
    assert calls == []
    async with b2_client.b2_db.session() as session:
        usage = await session.scalar(select(UsageRecord))
        assert usage.status == "released" and usage.reserved_tokens == 0
        assert (await session.scalar(select(Budget))).reserved_tokens == 0


@pytest.mark.parametrize("cancel", [False, True])
async def test_body_send_serializes_revocation_but_response_wait_does_not(b2_client, monkeypatch, cancel):
    from src.memory.service import MemoryLease
    from src.model_gateway.service import Gateway

    project, space, _ = await make_project(b2_client, "Body send ordering")
    identifier = await confirmed_memory(b2_client, project)
    _theme, run = await queued_chat(b2_client, space)
    payload = await model_input(SimpleNamespace(db=b2_client.b2_db), run)
    async with b2_client.b2_db.session() as session:
        (await session.get(ExecutionRun, run.id)).status = "running"
        await session.commit()
    body_started, finish_body, mutation_waiting, body_done, response_ready = [asyncio.Event() for _ in range(5)]
    enter = MemoryLease.__aenter__

    async def observed_enter(lease):
        if body_started.is_set():
            mutation_waiting.set()
        return await enter(lease)

    monkeypatch.setattr(MemoryLease, "__aenter__", observed_enter)

    class DelayedProvider(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            iterator = request.stream.__aiter__()
            first = await anext(iterator)
            assert b"FROZEN_MEMORY" in first
            body_started.set()
            await finish_body.wait()
            with pytest.raises(StopAsyncIteration):
                await anext(iterator)
            body_done.set()
            await response_ready.wait()
            return httpx.Response(200, json={"id": "ordered", "output": [],
                                           "usage": {"input_tokens": 10, "output_tokens": 1}})

    gateway = Gateway(b2_client.b2_db, api_key="example", transport=DelayedProvider())
    sending = asyncio.create_task(gateway.respond(run.id, "chat", payload, request_id="body-order"))
    deleting = None
    try:
        await asyncio.wait_for(body_started.wait(), 5)
        deleting = asyncio.create_task(b2_client.delete(f"/memory/{identifier}", params={"expected_revision": 1, "request_id": "delete"}))
        await asyncio.wait_for(mutation_waiting.wait(), 5)
        assert not deleting.done()
        if cancel:
            sending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await sending
        else:
            finish_body.set()
            await asyncio.wait_for(body_done.wait(), 5)
        deleted = await asyncio.wait_for(deleting, 5)
        assert deleted.status_code == 204
        if not cancel:
            assert not sending.done()  # Revocation is allowed while model headers are still pending.
            response_ready.set()
            assert (await sending)["id"] == "ordered"
        async with b2_client.b2_db.session() as session:
            events = list(await session.scalars(select(RunEvent).where(RunEvent.type == "context_egress_started")))
            assert len(events) == 1 and events[0].payload == {"request_id": "body-order"}
            assert (await session.get(MemoryEntry, identifier)).deleted
            if cancel:
                usage = await session.scalar(select(UsageRecord))
                assert usage.status == "unknown_usage" and usage.reserved_tokens > 0
    finally:
        finish_body.set()
        response_ready.set()
        for task in (sending, deleting):
            if task and not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)


async def test_memory_revocation_obeys_os_lock_in_another_process(b2_client, monkeypatch):
    from src.memory import service

    project, _space, _ = await make_project(b2_client, "Cross process lease")
    identifier = await confirmed_memory(b2_client, project)
    lock = service.MemoryLease(b2_client.b2_db.engine).lock.path
    script = (
        "import sys; from pathlib import Path; from src.runtime.processes import ServiceLock; "
        "lease=ServiceLock(Path(sys.argv[1])); lease.acquire(); print('held',flush=True); "
        "sys.stdin.readline(); lease.release()"
    )
    process = subprocess.Popen([sys.executable, "-B", "-c", script, str(lock)],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert await asyncio.wait_for(asyncio.to_thread(process.stdout.readline), 5) == "held\n"
        monkeypatch.setattr(service, "MEMORY_EGRESS_WAIT_SECONDS", 0.03)
        blocked = await b2_client.delete(f"/memory/{identifier}", params={"expected_revision": 1, "request_id": "delete"})
        assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "MEMORY_COORDINATION_BUSY"
        async with b2_client.b2_db.session() as session:
            assert not (await session.get(MemoryEntry, identifier)).deleted
    finally:
        process.stdin.write("release\n")
        process.stdin.flush()
        await asyncio.wait_for(asyncio.to_thread(process.wait), 5)
    assert (await b2_client.delete(f"/memory/{identifier}", params={"expected_revision": 1, "request_id": "delete"})).status_code == 204


async def test_stream_cancellation_before_body_releases_reservation_and_lease(b2_client):
    from src.model_gateway.service import Gateway

    project, space, _ = await make_project(b2_client, "Pre-body cancellation")
    identifier = await confirmed_memory(b2_client, project)
    _theme, run = await queued_chat(b2_client, space)
    payload = await model_input(SimpleNamespace(db=b2_client.b2_db), run)
    async with b2_client.b2_db.session() as session:
        (await session.get(ExecutionRun, run.id)).status = "running"
        await session.commit()
    before_body = asyncio.Event()

    class PreBodyWait(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            before_body.set()
            await asyncio.Event().wait()

    gateway = Gateway(b2_client.b2_db, api_key="example", transport=PreBodyWait())

    async def consume():
        return [item async for item in gateway.stream(run.id, "chat", payload, request_id="pre-body-cancel")]

    task = asyncio.create_task(consume())
    try:
        await asyncio.wait_for(before_body.wait(), 5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        async with b2_client.b2_db.session() as session:
            usage = await session.scalar(select(UsageRecord))
            assert usage.status == "released" and usage.reserved_tokens == 0
            assert (await session.scalar(select(Budget))).reserved_tokens == 0
        assert (await b2_client.delete(f"/memory/{identifier}", params={"expected_revision": 1, "request_id": "delete"})).status_code == 204
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
