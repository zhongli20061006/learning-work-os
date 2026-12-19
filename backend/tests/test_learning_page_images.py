"""B8 controlled page-image verification, independent budget, zero-base64 audit and closure tests."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import struct
import zlib
from types import SimpleNamespace

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from pypdf import PdfWriter
from sqlalchemy import select

from src.config import Settings
from src.control_access import CONTROL_HEADER
from src.errors import AppError
from src.main import create_app
from src.model_gateway.service import Gateway
from src.models import (
    ArtifactVersion,
    Budget,
    ContextSnapshot,
    ExecutionRun,
    PageImageBudget,
    RunEvent,
    UsageRecord,
)
from src.runtime.domain_handlers import handle_model
from src.security import redact_text


def _png_bytes(width: int = 32, height: int = 24, *, color: tuple[int, int, int] = (40, 120, 90)) -> bytes:
    raw = b"".join(b"\x00" + bytes(color) * width for _ in range(height))

    def chunk(kind: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def _pdf_bytes(pages: int = 2) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=400, height=500)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _sse_response(text_out: str, *, input_tokens: int = 1200, output_tokens: int = 120, cached: int = 0) -> bytes:
    completed = {
        "id": "resp-b8-test",
        "status": "completed",
        "output_text": text_out,
        "output": [{"type": "message", "content": [{"type": "output_text", "text": text_out}]}],
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "input_tokens_details": {"cached_tokens": cached},
        },
    }
    return (
        f"data: {json.dumps({'type': 'response.output_text.delta', 'delta': text_out}, ensure_ascii=False)}\n\n"
        f"data: {json.dumps({'type': 'response.completed', 'response': completed}, ensure_ascii=False)}\n\n"
    ).encode("utf-8")


async def _setup_space_and_material(client: AsyncClient, headers: dict, *, filename: str, content: bytes, mime: str):
    project = (await client.post("/api/v1/projects", json={"title": "B8 Test", "goal": "Vision"}, headers=headers)).json()
    space = (
        await client.post(
            f"/api/v1/projects/{project['id']}/spaces",
            json={"name": "Reading Space", "preset": "learning", "capabilities": ["learning", "reading"]},
            headers=headers,
        )
    ).json()
    upload = await client.post(
        f"/api/v1/spaces/{space['id']}/materials/uploads",
        data={"kind": "file", "request_id": f"up-{filename}", "name": filename, "paths": json.dumps([filename])},
        files=[("files", (filename, content, mime))],
        headers=headers,
    )
    assert upload.status_code == 201, upload.text
    uploaded = upload.json()
    sess = (
        await client.post(
            f"/api/v1/spaces/{space['id']}/sessions",
            json={"title": "Visual Study"},
            headers=headers,
        )
    ).json()["session"]
    return project, space, uploaded["material"], uploaded["document"], sess


@pytest.mark.asyncio
async def test_b8_pdf_page_image_end_to_end_independent_budget_zero_base64_audit_and_followup(tmp_path):
    cfg = Settings(data_dir=tmp_path / "data")
    app = create_app(cfg)
    async with app.router.lifespan_context(app):
        headers = {CONTROL_HEADER: app.state.control_capability}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            _proj, space, material, doc, sess = await _setup_space_and_material(
                client, headers, filename="lecture.pdf", content=_pdf_bytes(2), mime="application/pdf"
            )
            # 1. Preflight reports default deepseek-flash vision capability & 1,000,000 token / 300 call daily pool.
            pre = await client.get(
                f"/api/v1/spaces/{space['id']}/materials/{material['id']}/page-image/preflight",
                params={"page": 2},
                headers=headers,
            )
            assert pre.status_code == 200, pre.text
            pre_body = pre.json()
            assert pre_body["model"] == "deepseek-flash"
            assert pre_body["vision_supported"] is True
            assert pre_body["budget"]["token_limit"] == 1_000_000
            assert pre_body["budget"]["call_limit"] == 300
            assert pre_body["material"]["page_count"] == 2

            # 2. Forged page number > actual page_count is rejected.
            png = _png_bytes(64, 48)
            forged = await client.post(
                f"/api/v1/spaces/{space['id']}/materials/{material['id']}/page-image/question",
                data={
                    "session_id": sess["id"],
                    "expected_session_revision": str(sess["revision"]),
                    "request_id": "req-forged-page",
                    "question": "第99页写了什么？",
                    "source_sha256": doc["source_sha256"],
                    "source_kind": "pdf_page",
                    "locator": json.dumps({"kind": "pdf_page", "page": 99}),
                    "detail": "high",
                },
                files={"image": ("page99.png", png, "image/png")},
                headers=headers,
            )
            assert forged.status_code == 409

            # 3. Valid PDF page-image question succeeds and replays idempotently.
            form_data = {
                "session_id": sess["id"],
                "expected_session_revision": str(sess["revision"]),
                "request_id": "req-page-2",
                "question": "请解释这张图里的公式。",
                "source_sha256": doc["source_sha256"],
                "source_kind": "pdf_page",
                "locator": json.dumps({"kind": "pdf_page", "page": 2}),
                "detail": "high",
                "expected_model": "deepseek-flash",
            }
            wrong_model = await client.post(
                f"/api/v1/spaces/{space['id']}/materials/{material['id']}/page-image/question",
                data={**form_data, "expected_model": "deepseek-v4-flash"},
                files={"image": ("page2.png", png, "image/png")}, headers=headers,
            )
            assert wrong_model.status_code == 409
            assert wrong_model.json()["error"]["code"] == "PAGE_IMAGE_MODEL_CHANGED"
            asked = await client.post(
                f"/api/v1/spaces/{space['id']}/materials/{material['id']}/page-image/question",
                data=form_data,
                files={"image": ("page2.png", png, "image/png")},
                headers=headers,
            )
            assert asked.status_code == 201, asked.text
            body = asked.json()
            assert body["replayed"] is False
            assert body["page_image"]["pixel_provenance"] == "client_rendered_pdf_page"
            assert body["page_image"]["image_sha256"] == hashlib.sha256(png).hexdigest()
            assert body["page_image"]["source_sha256"] == doc["source_sha256"]
            assert body["message"]["page_image"]["delivery_status"] == "pending"
            assert body["message"]["source_references"][0]["locator"]["page"] == 2
            assert body["message"]["source_references"][0]["text_verified"] is False
            run_id = body["run"]["id"]

            replay = await client.post(
                f"/api/v1/spaces/{space['id']}/materials/{material['id']}/page-image/question",
                data=form_data,
                files={"image": ("page2.png", png, "image/png")},
                headers=headers,
            )
            assert replay.status_code == 201
            assert replay.json()["replayed"] is True
            assert replay.json()["run"]["id"] == run_id

            conflict = await client.post(
                f"/api/v1/spaces/{space['id']}/materials/{material['id']}/page-image/question",
                data={**form_data, "question": "换成另一个问题"},
                files={"image": ("page2.png", png, "image/png")},
                headers=headers,
            )
            assert conflict.status_code == 409

            # 4. Execute Worker handle_model against MockTransport and verify wire payload + zero-base64 audit.
            captured: list[dict] = []

            def handler(req: httpx.Request) -> httpx.Response:
                captured.append(json.loads(req.content.decode("utf-8")))
                return httpx.Response(200, content=_sse_response("这是一张绿色测试图，包含第2页说明。"), headers={"content-type": "text/event-stream"})

            gateway = Gateway(app.state.db, api_key="test-key", transport=httpx.MockTransport(handler), configuration=cfg)
            worker = SimpleNamespace(db=app.state.db, gateway=gateway, settings=cfg, data_dir=cfg.data_dir)
            async with app.state.db.session() as db:
                run = await db.get(ExecutionRun, run_id)
                run.status = "running"
                await db.commit()
            await handle_model(worker, run)
            delivered = (await client.get(f"/api/v1/sessions/{sess['id']}/messages", headers=headers)).json()
            assert delivered[0]["page_image"]["delivery_status"] == "sent"

            assert len(captured) == 1
            wire_user = captured[0]["input"][-1]
            assert isinstance(wire_user["content"], list)
            img_part = next(p for p in wire_user["content"] if p.get("type") == "input_image")
            expected_b64 = base64.b64encode(png).decode("ascii")
            assert img_part["image_url"] == f"data:image/png;base64,{expected_b64}"
            assert img_part["detail"] == "high"
            assert "_audit" not in img_part

            # Zero base64 in UsageRecord, ContextSnapshot, RunEvent, ArtifactVersion!
            async with app.state.db.session() as db:
                usage_row = await db.scalar(select(UsageRecord).where(UsageRecord.run_id == run_id))
                assert usage_row is not None
                assert usage_row.purpose == "chat_page_image"
                assert usage_row.status == "settled"
                assert expected_b64 not in json.dumps(usage_row.request_payload)
                assert "data:image/" not in json.dumps(usage_row.request_payload)
                audit_input = usage_row.request_payload["input"][-1]["content"]
                redacted_part = next(p for p in audit_input if p.get("type") == "input_image_redacted")
                assert redacted_part["attachment"]["image_sha256"] == hashlib.sha256(png).hexdigest()
                for snap in await db.scalars(select(ContextSnapshot)):
                    assert expected_b64 not in json.dumps(snap.resolved_context)
                for ev in await db.scalars(select(RunEvent)):
                    assert expected_b64 not in json.dumps(ev.payload)
                for av in await db.scalars(select(ArtifactVersion)):
                    assert expected_b64 not in av.content
                img_budget = await db.scalar(select(PageImageBudget))
                text_budget = await db.scalar(select(Budget))
                assert img_budget is not None
                assert img_budget.used_tokens == 1320
                assert img_budget.reserved_tokens == 0
                assert img_budget.used_calls == 1
                assert img_budget.reserved_calls == 0
                assert text_budget is None or text_budget.used_tokens == 0

            # 5. Follow-up ordinary text turn does NOT re-send image pixels!
            follow = await client.post(
                f"/api/v1/sessions/{sess['id']}/messages",
                json={
                    "content": "继续追问一下细节。",
                    "request_id": "req-followup-1",
                    "expected_session_revision": sess["revision"],
                },
                headers=headers,
            )
            assert follow.status_code == 201, follow.text
            follow_run_id = follow.json()["run"]["id"]
            async with app.state.db.session() as db:
                follow_run = await db.get(ExecutionRun, follow_run_id)
                follow_run.status = "running"
                await db.commit()
            await handle_model(worker, follow_run)
            assert len(captured) == 2
            assert expected_b64 not in json.dumps(captured[1])
            assert "input_image" not in json.dumps(captured[1])
            assert '"page": 2' in captured[1]["input"][0]["content"]

            # 6. GET /usage exposes independent page_image_budget.
            usage_api = (await client.get("/api/v1/usage", headers=headers)).json()
            assert usage_api["page_image_budget"]["used_calls"] == 1
            assert usage_api["page_image_budget"]["used_tokens"] == 1320
            assert usage_api["page_image_budget"]["remaining_calls"] == 299


@pytest.mark.asyncio
async def test_page_image_projection_failure_and_hidden_discussion(tmp_path, monkeypatch):
    from src.materials import page_images
    from src.models import ContentLifecycle, MaterialPageImage

    cfg = Settings(data_dir=tmp_path / "data")
    app = create_app(cfg)
    async with app.router.lifespan_context(app):
        headers = {CONTROL_HEADER: app.state.control_capability}
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://127.0.0.1") as client:
            _, space, material, doc, discussion = await _setup_space_and_material(
                client, headers, filename="geometry.png", content=_png_bytes(64, 48), mime="image/png"
            )
            resource = f"/api/v1/spaces/{space['id']}/materials/{material['id']}"
            form = {
                "session_id": discussion["id"], "expected_session_revision": str(discussion["revision"]),
                "request_id": "projection-fails", "question": "这幅图画了什么？", "source_kind": "image_full",
                "source_sha256": doc["source_sha256"],
            }

            async def fail_projection(*args):
                raise RuntimeError("synthetic response projection failure")

            with monkeypatch.context() as patch:
                patch.setattr(page_images, "public_message", fail_projection)
                failed = await client.post(f"{resource}/page-image/question", data=form, headers=headers)
            assert failed.status_code == 500
            async with app.state.db.session() as db:
                assert await db.scalar(select(MaterialPageImage)) is None
            assert not list(cfg.data_dir.glob("materials/*/page_images/*"))

            response = await client.post(f"{resource}/page-image/question", data=form, headers=headers)
            assert response.status_code == 201, response.text
            attachment = response.json()["page_image"]["attachment_id"]
            attachment_path = f"{resource}/page-images/{attachment}"
            assert (await client.get(attachment_path, headers=headers)).status_code == 200
            async with app.state.db.session() as db:
                db.add(ContentLifecycle(kind="session", content_id=discussion["id"], state="redacted",
                                        dependency_digest="a" * 64))
                await db.commit()
            assert (await client.get(attachment_path, headers=headers)).status_code == 410


@pytest.mark.asyncio
async def test_b8_unsupported_model_budgets_limits_unknown_usage_and_material_closure(tmp_path):
    cfg = Settings(data_dir=tmp_path / "data")
    app = create_app(cfg)
    async with app.router.lifespan_context(app):
        headers = {CONTROL_HEADER: app.state.control_capability}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            img_bytes = _png_bytes(80, 60, color=(10, 20, 30))
            _proj, space, material, doc, sess = await _setup_space_and_material(
                client, headers, filename="diagram.png", content=img_bytes, mime="image/png"
            )

            # 1. Unsupported model is rejected before enqueue.
            upd = await client.put("/api/v1/settings", json={"model": "deepseek-chat"}, headers=headers)
            assert upd.status_code == 200
            assert upd.json()["vision_supported"] is False
            rejected_model = await client.post(
                f"/api/v1/spaces/{space['id']}/materials/{material['id']}/page-image/question",
                data={
                    "session_id": sess["id"],
                    "expected_session_revision": str(sess["revision"]),
                    "request_id": "req-unsupported-model",
                    "question": "图里有什么？",
                    "source_sha256": doc["source_sha256"],
                    "source_kind": "image_full",
                    "locator": json.dumps({"kind": "image_full"}),
                    "detail": "low",
                },
                headers=headers,
            )
            assert rejected_model.status_code == 409
            assert rejected_model.json()["error"]["code"] == "MODEL_VISION_UNSUPPORTED"

            # Restore deepseek-flash and set tight call limit = 1 for budget test.
            upd2 = await client.put(
                "/api/v1/settings",
                json={"model": "deepseek-flash", "daily_page_image_call_limit": 1, "daily_page_image_token_limit": 1_000_000},
                headers=headers,
            )
            assert upd2.status_code == 200 and upd2.json()["vision_supported"] is True

            # 2. Fake PNG bytes & out-of-bounds crop rejected.
            fake = await client.post(
                f"/api/v1/spaces/{space['id']}/materials/{material['id']}/page-image/question",
                data={
                    "session_id": sess["id"],
                    "expected_session_revision": str(sess["revision"]),
                    "request_id": "req-fake",
                    "question": "看图",
                    "source_sha256": doc["source_sha256"],
                    "source_kind": "image_full",
                    "locator": json.dumps({"kind": "image_full"}),
                },
                files={"image": ("fake.png", b"not-an-image", "image/png")},
                headers=headers,
            )
            assert fake.status_code == 422

            oob = await client.post(
                f"/api/v1/spaces/{space['id']}/materials/{material['id']}/page-image/question",
                data={
                    "session_id": sess["id"],
                    "expected_session_revision": str(sess["revision"]),
                    "request_id": "req-oob",
                    "question": "看图",
                    "source_sha256": doc["source_sha256"],
                    "source_kind": "image_region",
                    "locator": json.dumps({
                        "kind": "image_region", "x": 70, "y": 0, "width": 50, "height": 20,
                        "display_width": 80, "display_height": 60, "orientation": 1,
                    }),
                },
                files={"image": ("crop.png", _png_bytes(50, 20), "image/png")},
                headers=headers,
            )
            assert oob.status_code == 409

            # 3. Valid image_full (omitting upload uses verified original bytes) + provider 500 retains unknown_usage!
            asked = await client.post(
                f"/api/v1/spaces/{space['id']}/materials/{material['id']}/page-image/question",
                data={
                    "session_id": sess["id"],
                    "expected_session_revision": str(sess["revision"]),
                    "request_id": "req-img-full",
                    "question": "分析整张图片",
                    "source_sha256": doc["source_sha256"],
                    "source_kind": "image_full",
                    "locator": json.dumps({"kind": "image_full"}),
                    "detail": "low",
                },
                headers=headers,
            )
            assert asked.status_code == 201, asked.text
            assert asked.json()["page_image"]["pixel_provenance"] == "original_image_bytes"
            run_id = asked.json()["run"]["id"]
            attachment_id = asked.json()["page_image"]["attachment_id"]

            def fail_handler(_req: httpx.Request) -> httpx.Response:
                return httpx.Response(500, json={"error": "upstream"})

            gateway = Gateway(app.state.db, api_key="test-key", transport=httpx.MockTransport(fail_handler), configuration=cfg)
            worker = SimpleNamespace(db=app.state.db, gateway=gateway, settings=cfg, data_dir=cfg.data_dir)
            async with app.state.db.session() as db:
                run = await db.get(ExecutionRun, run_id)
                run.status = "running"
                await db.commit()
            with pytest.raises(AppError):
                await handle_model(worker, run)
            async with app.state.db.session() as db:
                run = await db.get(ExecutionRun, run_id)
                run.status = "failed"
                await db.commit()
                usage_row = await db.scalar(select(UsageRecord).where(UsageRecord.run_id == run_id))
                assert usage_row.status == "unknown_usage"
                img_budget = await db.scalar(select(PageImageBudget))
                assert img_budget.reserved_calls == 1
                assert img_budget.reserved_tokens > 0
            delivered = (await client.get(f"/api/v1/sessions/{sess['id']}/messages", headers=headers)).json()
            assert delivered[0]["page_image"]["delivery_status"] == "unknown"

            # Second page-image request blocked by daily_page_image_call_limit = 1 (unknown_usage held the slot!).
            blocked_budget = await client.post(
                f"/api/v1/spaces/{space['id']}/materials/{material['id']}/page-image/question",
                data={
                    "session_id": sess["id"],
                    "expected_session_revision": str(sess["revision"]),
                    "request_id": "req-img-second",
                    "question": "第二次发图",
                    "source_sha256": doc["source_sha256"],
                    "source_kind": "image_full",
                    "locator": json.dumps({"kind": "image_full"}),
                },
                headers=headers,
            )
            assert blocked_budget.status_code == 429

            # Raise call limit and test material closure blocking egress before first byte!
            await client.put("/api/v1/settings", json={"daily_page_image_call_limit": 5}, headers=headers)
            queued2 = await client.post(
                f"/api/v1/spaces/{space['id']}/materials/{material['id']}/page-image/question",
                data={
                    "session_id": sess["id"],
                    "expected_session_revision": str(sess["revision"]),
                    "request_id": "req-img-closed",
                    "question": "删除前排队",
                    "source_sha256": doc["source_sha256"],
                    "source_kind": "image_region",
                    "locator": json.dumps({
                        "kind": "image_region", "x": 10, "y": 10, "width": 30, "height": 20,
                        "display_width": 80, "display_height": 60, "orientation": 1,
                    }),
                    "detail": "high",
                },
                files={"image": ("crop.png", _png_bytes(30, 20), "image/png")},
                headers=headers,
            )
            assert queued2.status_code == 201
            run2_id = queued2.json()["run"]["id"]
            # Mark run2 running, then close material lifecycle directly and verify egress is blocked (0 HTTP calls!).
            async with app.state.db.session() as db:
                run2 = await db.get(ExecutionRun, run2_id)
                run2.status = "running"
                await db.commit()
            impact = (await client.get(f"/api/v1/materials/{material['id']}/lifecycle-impact?operation=delete", headers=headers)).json()
            assert any(b["code"] == "MATERIAL_RUN_ACTIVE" for b in impact["blockers"])
            # Simulate material closed while queued/before egress:
            from src.models import ContentLifecycle

            async with app.state.db.session() as db:
                lc = await db.scalar(select(ContentLifecycle).where(ContentLifecycle.kind == "material", ContentLifecycle.content_id == material["id"]))
                if lc is None:
                    lc = ContentLifecycle(
                        kind="material",
                        content_id=material["id"],
                        state="deleted",
                        revision=2,
                        dependency_digest="test-digest",
                    )
                    db.add(lc)
                else:
                    lc.state = "deleted"
                await db.commit()

            calls_made = []
            gw_block = Gateway(
                app.state.db,
                api_key="test-key",
                transport=httpx.MockTransport(lambda req: calls_made.append(req) or httpx.Response(200)),
                configuration=cfg,
            )
            worker_block = SimpleNamespace(db=app.state.db, gateway=gw_block, settings=cfg, data_dir=cfg.data_dir)
            with pytest.raises(AppError) as exc_info:
                await handle_model(worker_block, run2)
            assert exc_info.value.code == "CONTENT_LIFECYCLE_CLOSED"
            assert calls_made == []

            # Controlled attachment read is also blocked when material is deleted, and message hides attachment.
            read_img = await client.get(
                f"/api/v1/spaces/{space['id']}/materials/{material['id']}/page-images/{attachment_id}",
                headers=headers,
            )
            assert read_img.status_code == 410
            msgs = (await client.get(f"/api/v1/sessions/{sess['id']}/messages", headers=headers)).json()
            assert any(m.get("page_image", {}).get("hidden") is True for m in msgs)

            # Data URL redaction safeguard in security.redact_text.
            sample_b64 = "data:image/png;base64," + "A" * 120
            assert "AAAA" not in redact_text(f"prefix {sample_b64} suffix")
            assert "[REDACTED_DATA_URL]" in redact_text(f"prefix {sample_b64} suffix")


def _large_valid_png(width: int = 500, height: int = 480) -> bytes:
    """Create a valid PNG around ~720 KiB using uncompressed zlib blocks (no external deps)."""
    def chunk(tag: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    row = b"\x00" + (b"\x5a\xa5\x3c" * width)
    raw = row * height
    idat = zlib.compress(raw, level=0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


@pytest.mark.asyncio
async def test_b8_large_png_accounting_request_byte_cap_text_smuggle_and_settings(tmp_path):
    cfg = Settings(data_dir=tmp_path / "data")
    app = create_app(cfg)
    async with app.router.lifespan_context(app):
        headers = {CONTROL_HEADER: app.state.control_capability}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            # 1. Settings validation for independent page-image budget.
            bad_settings = await client.put("/api/v1/settings", json={"daily_page_image_token_limit": 0}, headers=headers)
            assert bad_settings.status_code == 422
            bad_calls = await client.put("/api/v1/settings", json={"daily_page_image_call_limit": 0}, headers=headers)
            assert bad_calls.status_code == 422

            # Set small text budget (20_000) vs 1_000_000 page-image budget.
            ok_settings = await client.put(
                "/api/v1/settings",
                json={
                    "model": "deepseek-flash",
                    "daily_token_limit": 20_000,
                    "run_token_limit": 20_000,
                    "max_output_tokens": 2_000,
                    "daily_page_image_token_limit": 1_000_000,
                    "daily_page_image_call_limit": 300,
                },
                headers=headers,
            )
            assert ok_settings.status_code == 200
            assert ok_settings.json()["daily_page_image_token_limit"] == 1_000_000
            assert ok_settings.json()["daily_page_image_call_limit"] == 300

            big_png = _large_valid_png()
            assert 500_000 < len(big_png) < 1_024 * 1_024
            _project, space, material, doc, sess = await _setup_space_and_material(
                client, headers, filename="dense.png", content=big_png, mime="image/png"
            )

            # 2. Controlled ~720 KiB PNG (~960 KB base64) passes preflight & Gateway with image token accounting
            # (NOT raw base64 byte count ~960k tokens!) and does NOT consume ordinary text Budget.
            asked = await client.post(
                f"/api/v1/spaces/{space['id']}/materials/{material['id']}/page-image/question",
                data={
                    "session_id": sess["id"],
                    "expected_session_revision": str(sess["revision"]),
                    "request_id": "req-big-png",
                    "question": "解释这张大图的结构",
                    "source_sha256": doc["source_sha256"],
                    "source_kind": "image_full",
                    "locator": json.dumps({"kind": "image_full"}),
                    "detail": "high",
                },
                headers=headers,
            )
            assert asked.status_code == 201, asked.text
            run_id = asked.json()["run"]["id"]

            def ok_handler(request: httpx.Request) -> httpx.Response:
                assert len(request.content) < 2_000_000
                return httpx.Response(
                    200,
                    content=_sse_response("已识别大图内容。", input_tokens=1180, output_tokens=64),
                    headers={"content-type": "text/event-stream"},
                )

            gateway = Gateway(app.state.db, api_key="test-key", transport=httpx.MockTransport(ok_handler), configuration=cfg)
            worker = SimpleNamespace(db=app.state.db, gateway=gateway, settings=cfg, data_dir=cfg.data_dir)
            async with app.state.db.session() as db:
                run = await db.get(ExecutionRun, run_id)
                run.status = "running"
                await db.commit()
            await handle_model(worker, run)

            async with app.state.db.session() as db:
                text_budget = await db.scalar(select(Budget))
                img_budget = await db.scalar(select(PageImageBudget))
                assert text_budget is None or text_budget.used_tokens == 0
                assert img_budget is not None and img_budget.used_calls == 1 and img_budget.used_tokens == 1244

            # 3. Full UTF-8 JSON request > 2_000_000 bytes is rejected BEFORE any HTTP call.
            async with app.state.db.session() as db:
                r_over = ExecutionRun(project_id=_project["id"], kind="chat", status="running", input_data={})
                r_smug = ExecutionRun(project_id=_project["id"], kind="chat", status="running", input_data={})
                r_badp = ExecutionRun(project_id=_project["id"], kind="chat", status="running", input_data={})
                db.add_all([r_over, r_smug, r_badp])
                await db.commit()
                r_over_id, r_smug_id, r_badp_id = r_over.id, r_smug.id, r_badp.id

            http_calls = []
            gw_guard = Gateway(
                app.state.db,
                api_key="test-key",
                transport=httpx.MockTransport(lambda req: http_calls.append(req) or httpx.Response(200)),
                configuration=cfg,
            )
            huge_b64 = base64.b64encode(big_png).decode("ascii")
            oversized_payload = {
                "input": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "input_text", "text": "x" * 1_100_000},
                            {
                                "type": "input_image",
                                "image_url": f"data:image/png;base64,{huge_b64}",
                                "detail": "high",
                                "_audit": {"attachment_id": "a1", "image_sha256": "0" * 64},
                            },
                        ],
                    }
                ],
                "max_output_tokens": 512,
            }
            with pytest.raises(AppError) as exc_large:
                async for _ in gw_guard.stream(r_over_id, "chat_page_image", oversized_payload):
                    pass
            assert exc_large.value.status == 413
            assert http_calls == []

            # 4. Smuggling a base64 data URL inside ordinary text chat MUST NOT bypass text token budget.
            smuggle_payload = {
                "input": [{"role": "user", "content": "data:image/png;base64," + ("A" * 60_000)}],
                "max_output_tokens": 256,
            }
            with pytest.raises(AppError) as exc_smuggle:
                async for _ in gw_guard.stream(r_smug_id, "chat", smuggle_payload):
                    pass
            assert exc_smuggle.value.status == 429
            assert http_calls == []

            # 5. Passing an input_image content part under ordinary chat purpose is rejected.
            bad_purpose_payload = {
                "input": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "input_text", "text": "hi"},
                            {
                                "type": "input_image",
                                "image_url": f"data:image/png;base64,{huge_b64[:200]}",
                                "detail": "low",
                                "_audit": {"attachment_id": "a2"},
                            },
                        ],
                    }
                ],
                "max_output_tokens": 256,
            }
            with pytest.raises(AppError) as exc_bad_purpose:
                async for _ in gw_guard.stream(r_badp_id, "chat", bad_purpose_payload):
                    pass
            assert exc_bad_purpose.value.code == "PAGE_IMAGE_INVALID"
            assert http_calls == []
