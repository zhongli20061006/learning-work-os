"""Messages freeze the Session-local approved reference set before enqueue."""

import pytest
from sqlalchemy import delete, event, func, select
from test_b2_materials import make_project
from test_b3_references import _parsed_pdf, _pdf_reference, _reading_session
from test_b5_reference_context import seed_message

from src.models import AgentDefinition, ContextSnapshot, ExecutionRun, Message, ProviderConfig, UsageRecord


@pytest.mark.parametrize("include_preview_token", [False, True])
async def test_trimmed_message_preserves_the_draft_reference_plan(b2_client, include_preview_token):
    _project, space, _ = await make_project(b2_client, "Reference preview whitespace")
    parsed = await _parsed_pdf(b2_client, space["id"], "whitespace")
    theme = await _reading_session(b2_client, space["id"])
    path = f"/sessions/{theme['id']}"
    content = "Explain this page  \n\n"
    saved = await b2_client.put(f"{path}/drafts/message_composer/default", json={
        "content": content, "expected_revision": 0,
        "source_references": [_pdf_reference(parsed)], "expected_references_revision": 0,
    })
    assert saved.status_code == 200, saved.text
    draft = saved.json()
    preview = (await b2_client.get(f"{path}/reference-context")).json()
    assert not preview["requires_confirmation"]
    body = {
        "content": content.strip(), "request_id": "trimmed-reference",
        "expected_session_revision": theme["revision"], "expected_draft_revision": draft["revision"],
        "expected_references_revision": draft["references_revision"],
        "reference_policy_revision": preview["policy_revision"],
    }
    if include_preview_token:
        body.update(reference_plan_token=preview["plan_token"],
                    selected_reference_keys=[item["key"] for item in preview["included"]])
    reply = await b2_client.post(f"{path}/messages", json=body)
    assert reply.status_code == 201, reply.text
    assert reply.json()["message"]["content"] == content.strip()
    async with b2_client.b2_db.session() as session:
        snapshot = await session.get(ContextSnapshot, reply.json()["message"]["context_snapshot_id"])
        assert snapshot.resolved_context["source_references"] == [item["reference"] for item in preview["included"]]


async def test_message_without_explicit_confirmation_rejects_an_over_limit_plan(b2_client):
    _project, space, _ = await make_project(b2_client, "Reference plan confirmation")
    theme = await _reading_session(b2_client, space["id"])
    for index in range(5):
        parsed = await _parsed_pdf(b2_client, space["id"], f"needs-confirmation-{index}")
        await seed_message(b2_client, theme["id"], [
            _pdf_reference(parsed), _pdf_reference(parsed, page=2, quote="Beta"),
        ], seq=index + 1)
    path = f"/sessions/{theme['id']}"
    preview = (await b2_client.get(f"{path}/reference-context")).json()
    assert preview["requires_confirmation"]
    reply = await b2_client.post(f"{path}/messages", json={
        "content": "Explain these pages", "request_id": "unconfirmed-reference",
        "expected_session_revision": theme["revision"], "reference_policy_revision": preview["policy_revision"],
    })
    assert reply.status_code == 409, reply.text
    assert reply.json()["error"]["code"] == "REFERENCE_CONFIRMATION_REQUIRED"
    async with b2_client.b2_db.session() as session:
        assert await session.scalar(select(func.count()).select_from(ExecutionRun).where(
            ExecutionRun.session_id == theme["id"])) == 0


async def test_reference_preview_never_repairs_missing_agents_or_writes(b2_client):
    _project, space, _ = await make_project(b2_client, "Pure reference preview")
    theme = await _reading_session(b2_client, space["id"])
    async with b2_client.b2_db.session() as session:
        await session.execute(delete(AgentDefinition).where(AgentDefinition.role == "navigator"))
        await session.commit()
    writes = []

    def record_write(_connection, _cursor, statement, _parameters, _context, _many):
        if statement.split(maxsplit=1)[0].upper() in {"INSERT", "UPDATE", "DELETE", "REPLACE"}:
            writes.append(statement.split(maxsplit=2)[:2])

    engine = b2_client.b2_db.engine.sync_engine
    event.listen(engine, "before_cursor_execute", record_write)
    try:
        preview = await b2_client.get(f"/sessions/{theme['id']}/reference-context")
        assert preview.status_code == 200, preview.text
        assert not writes
    finally:
        event.remove(engine, "before_cursor_execute", record_write)


async def test_full_payload_budget_rejection_leaves_no_message_snapshot_run_or_usage(b2_client):
    _project, space, _ = await make_project(b2_client, "Full request budget")
    theme = await _reading_session(b2_client, space["id"])
    async with b2_client.b2_db.session() as session:
        before = await session.scalar(select(func.count()).select_from(ContextSnapshot))
        session.add(ProviderConfig(provider="deepseek", run_token_limit=5, max_output_tokens=1))
        await session.commit()
    result = await b2_client.post(f"/sessions/{theme['id']}/messages", json={
        "content": "This complete request exceeds the configured budget", "request_id": "over-budget",
        "expected_session_revision": theme["revision"],
    })
    assert result.status_code == 409, result.text
    async with b2_client.b2_db.session() as session:
        assert await session.scalar(select(func.count()).select_from(ContextSnapshot)) == before
        for model in (Message, ExecutionRun, UsageRecord):
            assert await session.scalar(select(func.count()).select_from(model)) == 0


async def test_second_message_inherits_first_sent_reference_without_explicit_resend(b2_client):
    _project, space, _ = await make_project(b2_client, "Inherited API sources")
    parsed = await _parsed_pdf(b2_client, space["id"], "inherit-api")
    theme = await _reading_session(b2_client, space["id"])
    first = await b2_client.post(f"/sessions/{theme['id']}/messages", json={
        "content": "Explain this page", "request_id": "first-ref", "expected_session_revision": theme["revision"],
        "source_references": [_pdf_reference(parsed)],
    })
    assert first.status_code == 201, first.text
    async with b2_client.b2_db.session() as session:
        (await session.get(ExecutionRun, first.json()["run"]["id"])).status = "succeeded"
        await session.commit()
    body = {"content": "Continue", "request_id": "second-ref", "expected_session_revision": theme["revision"]}
    second = await b2_client.post(f"/sessions/{theme['id']}/messages", json=body)
    assert second.status_code == 201, second.text
    async with b2_client.b2_db.session() as session:
        snapshot = await session.get(ContextSnapshot, second.json()["message"]["context_snapshot_id"])
        assert snapshot.resolved_context.get("source_references"), "Sent sources must continue in the same Session"
        assert snapshot.resolved_context["source_references"][0]["material_id"] == parsed["material"]["id"]
    replay = await b2_client.post(f"/sessions/{theme['id']}/messages", json=body)
    assert replay.status_code == 201 and replay.json()["message"]["id"] == second.json()["message"]["id"]
    history = (await b2_client.get(f"/sessions/{theme['id']}/messages")).json()
    assert len(history) == 2
    assert history[-1]["context_snapshot"]["resolved_context"]["source_references"]
    assert history[-1]["source_references"][0]["material_id"] == parsed["material"]["id"]
    async with b2_client.b2_db.session() as session:
        assert len(list(await session.scalars(select(Message).where(Message.session_id == theme["id"])))) == 2
