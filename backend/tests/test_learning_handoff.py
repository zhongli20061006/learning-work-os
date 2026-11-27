"""B7 contracts over isolated ASGI/SQLite. No provider requests."""

import json

import httpx
import pytest
from sqlalchemy import func, select
from test_domain_api import graph_version
from test_learning_activities import action, body, setup_space

from src.agents.chat_context import chat_payload
from src.errors import AppError
from src.memory.egress import validate_outbound_context
from src.model_gateway.service import Gateway
from src.models import (
    Artifact,
    ArtifactVersion,
    Assessment,
    ContentLifecycle,
    ContextSnapshot,
    ExecutionRun,
    Message,
    Practice,
    PracticeAttempt,
    Session,
)
from src.runtime.worker import Worker


async def test_handoff_preview_resolves_exact_visible_sources_and_is_required(b2_client):
    project, space = await setup_space(b2_client)
    _, route = await graph_version(b2_client, space)
    assert (await b2_client.post(f"/graph-versions/{route['id']}/decision", json={"decision": "confirm"})).status_code == 200
    node = route["nodes"][0]
    target = {"kind": "node", "graph_version_id": route["id"], "node_id": node["node_id"],
              "node_revision_id": node["node_revision_id"]}
    activity_path = f"/spaces/{space['id']}/learning-activities"
    source = (await action(b2_client, activity_path, body({"kind": "exploration", "title": "旧目标"})))["session"]
    sent = await b2_client.post(f"/sessions/{source['id']}/messages", json={"content": "我已理解返回值",
        "request_id": "handoff-source", "expected_session_revision": source["revision"], "expected_activity_revision": 1})
    assert sent.status_code == 201, sent.text
    message_id = sent.json()["message"]["id"]
    async with b2_client.b2_db.session() as db:
        practice = Practice(project_id=project["id"], space_id=space["id"], title="练习", instructions="练习返回值")
        evidence = Assessment(project_id=project["id"], session_id=source["id"], kind="tutor_evaluation",
                              findings={"feedback": "逐步检查"}, confirmed_by_user=False)
        db.add_all([practice, evidence])
        await db.flush()
        attempt = PracticeAttempt(practice_id=practice.id, session_id=source["id"], status="succeeded",
            submission={"code": "secret-file-sentinel"}, exit_code=0)
        db.add(attempt)
        await db.commit()
        attempt_id, evidence_id = attempt.id, evidence.id

    revision = (await b2_client.get(f"/sessions/{source['id']}")).json()["session"]["revision"]
    path = f"/spaces/{space['id']}/learning-handoffs"
    preview_request = {"target": target, "source_session_id": source["id"],
        "expected_source_revision": revision,
        "sources": [{"kind": "message", "id": message_id}, {"kind": "attempt", "id": attempt_id}]}
    preview = await b2_client.post(path + "/preview", json=preview_request)
    assert preview.status_code == 200, preview.text
    assert "我已理解返回值" in str(preview.json())
    assert "secret-file-sentinel" not in preview.text
    forbidden = await b2_client.post(path + "/preview", json={**preview_request,
        "sources": [{"kind": "assessment", "id": evidence_id}]})
    assert forbidden.status_code == 409
    async with b2_client.b2_db.session() as db:
        (await db.get(Message, message_id)).content = "different boundary"
        await db.commit()
    result = await b2_client.post(path, json={**preview_request, "request_id": "generate-handoff",
        "preview_token": preview.json()["preview_token"]})
    assert result.status_code == 409 and result.json()["error"]["code"] == "HANDOFF_SOURCE_CHANGED"


async def test_handoff_run_and_explicit_adoption_preserve_provenance_and_revoke_consumption(b2_client):
    client = b2_client
    _, space = await setup_space(client)
    _, route = await graph_version(client, space)
    assert (await client.post(f"/graph-versions/{route['id']}/decision", json={"decision": "confirm"})).status_code == 200
    node = route["nodes"][0]
    target = {"kind": "node", "graph_version_id": route["id"], "node_id": node["node_id"],
              "node_revision_id": node["node_revision_id"]}
    base = f"/spaces/{space['id']}"
    activity_path = base + "/learning-activities"
    source = (await action(client, activity_path, body({"kind": "exploration", "title": "Original"})))["session"]
    sent = await client.post(f"/sessions/{source['id']}/messages", json={"content": "I practiced returning a value",
        "request_id": "original-message", "expected_session_revision": source["revision"], "expected_activity_revision": 1})
    assert sent.status_code == 201, sent.text
    message_id = sent.json()["message"]["id"]
    source_ref = f"message:{message_id}"
    sections = {"observed_actions": [{"text": "Practiced return values", "source_refs": [source_ref]}],
        "supported_findings": [], "unresolved_questions": [], "relevant_foundations": [], "suggested_first_check": []}
    path = base + "/learning-handoffs"
    selection = {"target": target, "source_session_id": source["id"], "expected_source_revision": source["revision"],
                 "sources": [{"kind": "message", "id": message_id}]}
    preview = await client.post(path + "/preview", json=selection)
    assert preview.status_code == 200, preview.text
    generation = {**selection, "request_id": "gen", "preview_token": preview.json()["preview_token"]}
    queued = await client.post(path, json=generation)
    assert queued.status_code == 201, queued.text
    run_id = queued.json()["id"]
    assert (await client.post(path, json=generation)).json()["id"] == run_id
    discovered = await client.get(path + "/sources", params={"target": json.dumps(target)})
    assert discovered.json()["handoffs"][0]["id"] == run_id

    async with client.b2_db.session() as db:
        assert await db.scalar(select(func.count()).select_from(Session)) == 1
        (await db.get(ExecutionRun, run_id)).status = "running"
        await db.commit()

    requests = []

    async def provider(request):
        requests.append(json.loads(await request.aread()))
        return httpx.Response(200, json={"id": "synthetic", "status": "completed",
            "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(sections)}]}],
            "usage": {"input_tokens": 200, "output_tokens": 60}})

    gateway = Gateway(client.b2_db, api_key="synthetic", transport=httpx.MockTransport(provider))
    worker = Worker(client.b2_db, data_dir=client.b2_data_dir, gateway=gateway)
    await worker.execute(run_id)
    result = await client.get(path + "/" + run_id)
    assert result.status_code == 200 and result.json()["sections"] == sections, result.text
    assert len(requests) == 1 and "I practiced returning a value" in json.dumps(requests[0])
    async with client.b2_db.session() as db:
        assert await db.scalar(select(func.count()).select_from(Session)) == 1

    sections["observed_actions"][0]["text"] = "Correction: reviewed the return value"
    adoption = body(target, mode="new_round", request_id="adopt", handoff={"run_id": run_id, "sections": sections})
    adopted = await action(client, activity_path, adoption)
    theme = adopted["session"]
    assert theme["id"] != source["id"]
    assert (await action(client, activity_path, adoption))["session"]["id"] == theme["id"]
    discovered = await client.get(path + "/sources", params={"target": json.dumps(target)})
    assert discovered.json()["handoffs"] == []
    duplicate = await client.post(activity_path + "/sessions", json={**adoption, "request_id": "new-adopt-id",
        "expected_activity_revision": 1})
    assert duplicate.status_code == 409
    next_message = await client.post(f"/sessions/{theme['id']}/messages", json={"content": "Where next?",
        "request_id": "following-question", "expected_session_revision": theme["revision"], "expected_activity_revision": 1})
    assert next_message.status_code == 201, next_message.text
    run = next_message.json()["run"]
    async with client.b2_db.session() as db:
        snapshot = await db.get(ContextSnapshot, run["context_snapshot_id"])
        model_input = await chat_payload(db, snapshot, trigger_message_id=next_message.json()["message"]["id"],
                                         data_dir=client.b2_data_dir)
        assert "Correction: reviewed the return value" in model_input["input"][0]["content"]
        assert "Correction:" not in json.dumps(snapshot.resolved_context)
        chat = await db.get(ExecutionRun, run["id"])
        chat.status = "running"
        artifact = Artifact(project_id=chat.project_id, session_id=chat.session_id,
                            source_run_id=chat.id, kind="answer")
        db.add(artifact)
        await db.flush()
        artifact_id = artifact.id
        db.add(ArtifactVersion(artifact_id=artifact.id, version=1, content="derived sentinel",
                               content_hash="fixture", source_run_id=chat.id))
        db.add(Message(session_id=chat.session_id, seq=2, context_snapshot_id=snapshot.id,
                       content="derived sentinel", role="assistant", run_id=chat.id))
        await db.commit()
        before = await client.get(f"/artifacts/{artifact_id}/versions")
        assert before.status_code == 200 and "derived sentinel" in before.text
        db.add(ContentLifecycle(kind="session", content_id=source["id"], state="redacted", dependency_digest="fixture"))
        await db.commit()
    assert (await client.get(path + "/" + run_id)).status_code == 410
    assert (await client.get(f"/artifacts/{artifact_id}/versions")).status_code == 410
    after = await client.get(f"/sessions/{theme['id']}/messages")
    assert after.status_code == 200 and "derived sentinel" not in after.text
    with pytest.raises(AppError) as error:
        await validate_outbound_context(client.b2_db, run["id"], data_dir=client.b2_data_dir)
    assert error.value.status == 410
