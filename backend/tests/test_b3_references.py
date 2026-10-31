"""03-B source references: verification, draft CAS, sending and source closure."""

import base64
from types import SimpleNamespace

import pytest
from sqlalchemy import delete
from test_b2_materials import make_project, run_parse, upload_one
from test_b3_readers import text_pdf

from src.errors import AppError
from src.models import (
    ContentLifecycle,
    ExecutionRun,
    MaterialDocument,
    MaterialParseResult,
    Space,
    SpaceMaterial,
)

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8/5+hHgAHggJ/PzWvWQAAAABJRU5ErkJggg=="
)


async def _reading_session(client, space_id: str) -> dict:
    response = await client.post(f"/spaces/{space_id}/sessions", json={"title": "引用讨论"})
    assert response.status_code == 201, response.text
    return response.json()["session"]


async def _parsed_pdf(client, space_id: str, request_id: str = "ref-pdf") -> dict:
    uploaded = await upload_one(client, space_id, name="paper.pdf", content=text_pdf("Alpha page text", "Beta page text"),
                                request_id=f"{request_id}-upload")
    assert uploaded.status_code == 201, uploaded.text
    material = uploaded.json()["material"]
    document = uploaded.json()["document"]
    queued = await client.post(f"/materials/{material['id']}/parse", json={
        "space_id": space_id, "request_id": f"{request_id}-parse",
    })
    assert queued.status_code == 201, queued.text
    await run_parse(client, queued.json()["run"]["id"])
    return {"material": material, "document": document, "result_id": queued.json()["result"]["id"]}


def _pdf_reference(parsed: dict, page: int = 1, quote: str = "Alpha page text") -> dict:
    return {
        "material_id": parsed["material"]["id"],
        "source_sha256": parsed["document"]["source_sha256"],
        "parse_result_id": parsed["result_id"],
        "quote": quote,
        "locator": {"kind": "pdf_page", "page": page},
    }


async def test_draft_stores_verified_page_references_with_draft_cas(b2_client):
    _project, space, _spaces = await make_project(b2_client, "Reference draft")
    parsed = await _parsed_pdf(b2_client, space["id"])
    session = await _reading_session(b2_client, space["id"])
    saved = await b2_client.put(f"/sessions/{session['id']}/drafts/message_composer/default", json={
        "content": "请解释这一段",
        "expected_revision": 0,
        "source_references": [_pdf_reference(parsed)],
        "expected_references_revision": 0,
    })
    assert saved.status_code == 200, saved.text
    state = saved.json()
    assert state["content"] == "请解释这一段" and state["revision"] == 1
    assert state["references_revision"] == 1
    reference = state["references"][0]
    assert reference["kind"] == "pdf_page"
    assert reference["locator"]["page"] == 1 and reference["locator"]["page_count"] == 2
    assert reference["text_verified"] is True and reference["source_text"] == "Alpha page text"
    loaded = await b2_client.get(f"/sessions/{session['id']}/drafts/message_composer/default")
    assert loaded.json()["references"] == state["references"]
    assert loaded.json()["references_revision"] == 1

    # An unverified quote degrades to a page-level fact instead of being rejected.
    degraded = await b2_client.put(f"/sessions/{session['id']}/drafts/message_composer/default", json={
        "content": "请解释这一段",
        "expected_revision": 1,
        "source_references": [_pdf_reference(parsed, quote="not on this page")],
        "expected_references_revision": 1,
    })
    assert degraded.status_code == 200, degraded.text
    reference = degraded.json()["references"][0]
    assert reference["text_verified"] is False and reference["source_text"] is None
    assert reference["locator"]["page"] == 1

    # The internal reference target never becomes directly writable.
    blocked = await b2_client.put(
        f"/sessions/{session['id']}/drafts/message_composer/default.source_references.v1",
        json={"content": "[]", "expected_revision": 0},
    )
    assert blocked.status_code == 422

    # An existing reference draft must not be cleared without its own expected version.
    conflict = await b2_client.put(f"/sessions/{session['id']}/drafts/message_composer/default", json={
        "content": "请解释这一段",
        "expected_revision": 2,
        "source_references": [],
    })
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "REFERENCES_CONFLICT"


async def test_reference_verification_rejects_mismatched_sources(b2_client):
    _project, space, _spaces = await make_project(b2_client, "Reference checks")
    parsed = await _parsed_pdf(b2_client, space["id"], "checks")
    session = await _reading_session(b2_client, space["id"])

    async def save(reference: dict):
        return await b2_client.put(f"/sessions/{session['id']}/drafts/message_composer/default", json={
            "content": "检查", "expected_revision": 0,
            "source_references": [reference], "expected_references_revision": 0,
        })

    out_of_range = await save(_pdf_reference(parsed, page=3))
    assert out_of_range.status_code == 409
    assert out_of_range.json()["error"]["code"] == "REFERENCE_UNAVAILABLE"

    wrong_hash = dict(_pdf_reference(parsed), source_sha256="0" * 64)
    changed = await save(wrong_hash)
    assert changed.status_code == 409 and changed.json()["error"]["code"] == "REFERENCE_CHANGED"

    other_project, other_space, _other = await make_project(b2_client, "Reference checks two")
    other_session = await _reading_session(b2_client, other_space["id"])
    cross_project = await b2_client.put(f"/sessions/{other_session['id']}/drafts/message_composer/default", json={
        "content": "跨项目", "expected_revision": 0,
        "source_references": [_pdf_reference(parsed)], "expected_references_revision": 0,
    })
    assert cross_project.status_code == 404
    assert cross_project.json()["error"]["code"] == "REFERENCE_UNAVAILABLE"
    assert other_project["id"] != _project["id"]

    unknown = await save({**_pdf_reference(parsed), "material_id": "00000000-0000-0000-0000-000000000000"})
    assert unknown.status_code == 404

    page_without_result = await save({**_pdf_reference(parsed), "parse_result_id": None})
    assert page_without_result.status_code == 409


async def test_image_region_reference_uses_original_dimensions(b2_client):
    _project, space, _spaces = await make_project(b2_client, "Image reference")
    uploaded = await upload_one(b2_client, space["id"], name="pixel.png", content=PNG, request_id="image-ref")
    assert uploaded.status_code == 201, uploaded.text
    document = uploaded.json()["document"]
    material = uploaded.json()["material"]
    session = await _reading_session(b2_client, space["id"])

    def region(display_width: int, display_height: int, orientation: int = 1) -> dict:
        return {
            "material_id": material["id"],
            "source_sha256": document["source_sha256"],
            "parse_result_id": None,
            "quote": "",
            "locator": {"kind": "image_region", "x": 0, "y": 0, "width": 1, "height": 1,
                        "display_width": display_width, "display_height": display_height,
                        "orientation": orientation},
        }

    saved = await b2_client.put(f"/sessions/{session['id']}/drafts/message_composer/default", json={
        "content": "这个区域怎么理解", "expected_revision": 0,
        "source_references": [region(1, 1)], "expected_references_revision": 0,
    })
    assert saved.status_code == 200, saved.text
    reference = saved.json()["references"][0]
    assert reference["kind"] == "image_region"
    assert reference["locator"] == {
        "kind": "image_region", "x": 0, "y": 0, "width": 1, "height": 1,
        "display_width": 1, "display_height": 1, "original_width": 1, "original_height": 1,
        "orientation": 1,
    }
    assert reference["text_verified"] is False and reference["source_text"] is None

    wrong_size = await b2_client.put(f"/sessions/{session['id']}/drafts/message_composer/default", json={
        "content": "这个区域怎么理解", "expected_revision": 1,
        "source_references": [region(999, 1)], "expected_references_revision": 1,
    })
    assert wrong_size.status_code == 409 and wrong_size.json()["error"]["code"] == "REFERENCE_CHANGED"


async def test_reference_only_draft_write_keeps_the_message_body(b2_client):
    _project, space, _spaces = await make_project(b2_client, "Reference-only write")
    parsed = await _parsed_pdf(b2_client, space["id"], "only")
    session = await _reading_session(b2_client, space["id"])
    body = await b2_client.put(f"/sessions/{session['id']}/drafts/message_composer/default", json={
        "content": "我自己写的提问", "expected_revision": 0,
    })
    assert body.status_code == 200 and body.json()["revision"] == 1
    assert body.json()["references"] == [] and body.json()["references_revision"] == 0

    inserted = await b2_client.put(
        f"/sessions/{session['id']}/drafts/message_composer/default/references",
        json={"source_references": [_pdf_reference(parsed)], "expected_references_revision": 0},
    )
    assert inserted.status_code == 200, inserted.text
    state = inserted.json()
    assert state["content"] == "我自己写的提问" and state["revision"] == 1
    assert state["references_revision"] == 1
    assert state["references"][0]["text_verified"] is True

    stale = await b2_client.put(
        f"/sessions/{session['id']}/drafts/message_composer/default/references",
        json={"source_references": [_pdf_reference(parsed)], "expected_references_revision": 0},
    )
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "REFERENCES_CONFLICT"

    cleared = await b2_client.put(
        f"/sessions/{session['id']}/drafts/message_composer/default/references",
        json={"source_references": [], "expected_references_revision": 1},
    )
    assert cleared.status_code == 200
    assert cleared.json()["references"] == [] and cleared.json()["references_revision"] == 2
    assert cleared.json()["content"] == "我自己写的提问"


async def test_message_send_freezes_references_is_idempotent_and_hides_closed_sources(b2_client):
    _project, space, _spaces = await make_project(b2_client, "Reference send")
    parsed = await _parsed_pdf(b2_client, space["id"], "send")
    session = await _reading_session(b2_client, space["id"])
    reference = _pdf_reference(parsed)
    payload = {
        "content": "请解释 Alpha 这段",
        "request_id": "send-with-reference",
        "expected_session_revision": session["revision"],
        "expected_draft_revision": 0,
        "expected_references_revision": 0,
        "source_references": [reference],
    }
    sent = await b2_client.post(f"/sessions/{session['id']}/messages", json=payload)
    assert sent.status_code == 201, sent.text
    body = sent.json()
    assert body["draft_state"]["references"] == []
    assert body["draft_state"]["references_revision"] == 1
    messages = await b2_client.get(f"/sessions/{session['id']}/messages")
    frozen = messages.json()[0]["context_snapshot"]["resolved_context"]["source_references"][0]
    assert frozen["material_id"] == parsed["material"]["id"]
    assert frozen["text_verified"] is True and frozen["source_text"] == "Alpha page text"

    replay = await b2_client.post(f"/sessions/{session['id']}/messages", json=payload)
    assert replay.status_code == 201 and replay.json()["message"]["id"] == body["message"]["id"]
    changed = await b2_client.post(f"/sessions/{session['id']}/messages", json={
        **payload, "source_references": [_pdf_reference(parsed, quote="Beta page text", page=2)],
    })
    assert changed.status_code == 409 and changed.json()["error"]["code"] == "REQUEST_ID_CONFLICT"

    # Closing the source hides controlled text in the historical projection.
    async with b2_client.b2_db.session() as session_db:
        session_db.add(ContentLifecycle(kind="material", content_id=parsed["material"]["id"],
                                        state="deleted", reason="explicit_deleted",
                                        dependency_digest="0" * 64))
        await session_db.commit()
    hidden = (await b2_client.get(f"/sessions/{session['id']}/messages")).json()
    reference_out = hidden[0]["context_snapshot"]["resolved_context"]["source_references"][0]
    assert reference_out.get("hidden") is True
    assert reference_out.get("quote") == "" and reference_out.get("source_text") is None


@pytest.mark.parametrize("change", ["deleted", "original_bytes", "result_source", "reading", "association"])
async def test_model_input_revalidates_frozen_document_sources(b2_client, change):
    from src.materials.library import safe_original_path
    from src.runtime.domain_handlers import model_input

    _project, space, _spaces = await make_project(b2_client, "Queued reference validation")
    parsed = await _parsed_pdf(b2_client, space["id"], "queued-check")
    theme = await _reading_session(b2_client, space["id"])
    sent = await b2_client.post(f"/sessions/{theme['id']}/messages", json={
        "content": "Explain the source", "request_id": "queued-message",
        "expected_session_revision": theme["revision"],
        "source_references": [_pdf_reference(parsed)],
    })
    assert sent.status_code == 201, sent.text
    worker = SimpleNamespace(db=b2_client.b2_db, data_dir=b2_client.b2_data_dir)
    async with b2_client.b2_db.session() as session:
        run = await session.get(ExecutionRun, sent.json()["run"]["id"])
    before = await model_input(worker, run)
    assert "Alpha page text" in before["input"][0]["content"]

    async with b2_client.b2_db.session() as session:
        material_id = parsed["material"]["id"]
        if change == "deleted":
            session.add(ContentLifecycle(kind="material", content_id=material_id, state="deleted",
                                         reason="test closure", dependency_digest="0" * 64))
        elif change == "original_bytes":
            document = await session.get(MaterialDocument, material_id)
            original = safe_original_path(b2_client.b2_data_dir, document)
            original.write_bytes(original.read_bytes() + b"\nchanged after queue\n")
        elif change == "result_source":
            result = await session.get(MaterialParseResult, parsed["result_id"])
            result.source_sha256 = "0" * 64
        elif change == "reading":
            reading = await session.get(Space, space["id"])
            reading.capabilities = [value for value in reading.capabilities if value != "reading"]
        else:
            await session.execute(delete(SpaceMaterial).where(
                SpaceMaterial.material_id == material_id, SpaceMaterial.space_id == space["id"],
            ))
        await session.commit()
    with pytest.raises(AppError) as failure:
        await model_input(worker, run)
    assert failure.value.code == {
        "deleted": "CONTENT_LIFECYCLE_CLOSED", "original_bytes": "MATERIAL_CHANGED",
        "result_source": "REFERENCE_CHANGED", "reading": "CONTEXT_UNAVAILABLE",
        "association": "CONTEXT_UNAVAILABLE",
    }[change]


async def test_model_input_preserves_a_readable_frozen_result_after_current_advances(b2_client):
    from src.runtime.domain_handlers import model_input

    _project, space, _spaces = await make_project(b2_client, "Frozen result remains readable")
    parsed = await _parsed_pdf(b2_client, space["id"], "frozen-result")
    theme = await _reading_session(b2_client, space["id"])
    sent = await b2_client.post(f"/sessions/{theme['id']}/messages", json={
        "content": "Explain the frozen page", "request_id": "frozen-message",
        "expected_session_revision": theme["revision"],
        "source_references": [_pdf_reference(parsed)],
    })
    assert sent.status_code == 201, sent.text
    material_id = parsed["material"]["id"]
    queued = await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "new-current-parse",
    })
    assert queued.status_code == 201, queued.text
    await run_parse(b2_client, queued.json()["run"]["id"])
    async with b2_client.b2_db.session() as session:
        document = await session.get(MaterialDocument, material_id)
        assert document.current_parse_result_id == queued.json()["result"]["id"]
        assert document.current_parse_result_id != parsed["result_id"]
        run = await session.get(ExecutionRun, sent.json()["run"]["id"])
    payload = await model_input(SimpleNamespace(db=b2_client.b2_db, data_dir=b2_client.b2_data_dir), run)
    assert parsed["result_id"] in payload["input"][0]["content"]
    assert "Alpha page text" in payload["input"][0]["content"]
