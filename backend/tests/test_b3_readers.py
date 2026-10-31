"""03-B PDF reader: bounded worker, frozen parser identity, explicit no-text handling."""

import io

import pytest
from test_b2_materials import (  # shared isolated app fixture and helpers
    make_project,
    parse_state,
    run_parse,
    upload_one,
)

from src.materials import readers
from src.materials.readers import limits, sandbox


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def text_pdf(*pages: str) -> bytes:
    """Build a minimal, valid PDF whose pages draw the given text in Helvetica."""
    font_id = 3
    bodies: dict[int, bytes] = {
        1: b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        3: b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    }
    page_ids: list[int] = []
    next_id = 4
    for text in pages:
        page_id, content_id = next_id, next_id + 1
        next_id += 2
        page_ids.append(page_id)
        stream = f"BT /F1 18 Tf 72 720 Td ({_escape(text)}) Tj ET".encode("latin-1")
        bodies[page_id] = (
            f"{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>\nendobj\n"
        ).encode()
        bodies[content_id] = (
            f"{content_id} 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream\nendobj\n"
        )
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    bodies[2] = f"2 0 obj\n<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>\nendobj\n".encode()

    out = bytearray(b"%PDF-1.4\n")
    offsets: dict[int, int] = {}
    for number in sorted(bodies):
        offsets[number] = len(out)
        out += bodies[number]
    total = max(bodies) + 1
    xref = len(out)
    out += f"xref\n0 {total}\n".encode()
    out += b"0000000000 65535 f \n"
    for number in range(1, total):
        out += f"{offsets[number]:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {total} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def encrypted_pdf() -> bytes:
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt("secret")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


async def test_pdf_parse_extracts_pages_inside_the_bounded_worker(b2_client):
    _project, space, _spaces = await make_project(b2_client, "PDF reader")
    pdf = text_pdf("First page text", "Second page text")
    uploaded = await upload_one(b2_client, space["id"], name="paper.pdf", content=pdf, request_id="pdf-upload")
    assert uploaded.status_code == 201, uploaded.text
    material_id = uploaded.json()["material"]["id"]
    queued = await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "pdf-parse",
    })
    assert queued.status_code == 201, queued.text
    body = queued.json()
    result_id = body["result"]["id"]
    assert body["result"]["parser_name"] == "pypdf"
    assert body["result"]["parser_version"] == "6.4.2"

    run = await run_parse(b2_client, body["run"]["id"])
    assert run.status == "succeeded", run.error
    detail = await b2_client.get(f"/materials/{material_id}/parse-results/{result_id}")
    assert detail.status_code == 200, detail.text
    payload = detail.json()
    assert payload["result"]["status"] == "ready"
    document = payload["body"]["document"]
    assert document["kind"] == "pdf" and document["page_count"] == 2
    assert [page["page"] for page in document["pages"]] == [1, 2]
    assert "First page text" in document["pages"][0]["text"]
    assert "Second page text" in document["pages"][1]["text"]
    assert document["extractor"] == {"name": "pypdf", "version": "6.4.2"}
    assert payload["body"]["reader"]["limits"]["memory_mb"] == limits.MEMORY_MB
    diagnostics = document["diagnostics"]
    assert diagnostics["limits_verified"] is True
    assert diagnostics["peak_memory_mb"] is not None and diagnostics["peak_memory_mb"] < limits.MEMORY_MB
    state = await parse_state(b2_client, material_id)
    assert state["status"] == "ready" and state["current"] == result_id


async def test_pdf_pages_without_text_are_explicit_and_partial(b2_client):
    _project, space, _spaces = await make_project(b2_client, "PDF no text")
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buffer = io.BytesIO()
    writer.write(buffer)
    uploaded = await upload_one(b2_client, space["id"], name="scan.pdf", content=buffer.getvalue(),
                                request_id="scan-upload")
    material_id = uploaded.json()["material"]["id"]
    queued = await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "scan-parse",
    })
    await run_parse(b2_client, queued.json()["run"]["id"])
    result_id = queued.json()["result"]["id"]
    detail = await b2_client.get(f"/materials/{material_id}/parse-results/{result_id}")
    payload = detail.json()
    assert payload["result"]["status"] == "partial"
    pages = payload["body"]["document"]["pages"]
    assert pages and pages[0]["status"] == "no_text"
    assert not (pages[0].get("text") or "").strip()
    state = await parse_state(b2_client, material_id)
    assert state["status"] == "partial" and state["current"] == result_id


async def test_encrypted_pdf_is_unsupported_and_keeps_the_old_current(b2_client):
    _project, space, _spaces = await make_project(b2_client, "PDF encrypted")
    uploaded = await upload_one(b2_client, space["id"], name="locked.pdf", content=encrypted_pdf(),
                                request_id="locked-upload")
    material_id = uploaded.json()["material"]["id"]
    queued = await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "locked-parse",
    })
    await run_parse(b2_client, queued.json()["run"]["id"])
    detail = await b2_client.get(f"/materials/{material_id}/parse-results/{queued.json()['result']['id']}")
    payload = detail.json()
    assert payload["result"]["status"] == "unsupported"
    assert payload["body"]["document"]["diagnostics"]["reason"] == "encrypted"
    state = await parse_state(b2_client, material_id)
    assert state["status"] == "unsupported"
    assert state["current"] is None


async def test_corrupt_pdf_reports_a_bounded_unsupported_result(b2_client):
    _project, space, _spaces = await make_project(b2_client, "PDF corrupt")
    uploaded = await upload_one(b2_client, space["id"], name="broken.pdf",
                                content=b"%PDF-1.4\nnot really a pdf at all\n", request_id="broken-upload")
    material_id = uploaded.json()["material"]["id"]
    queued = await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "broken-parse",
    })
    await run_parse(b2_client, queued.json()["run"]["id"])
    detail = await b2_client.get(f"/materials/{material_id}/parse-results/{queued.json()['result']['id']}")
    payload = detail.json()
    assert payload["result"]["status"] == "unsupported"
    diagnostics = payload["body"]["document"]["diagnostics"]
    assert diagnostics.get("reason")
    assert len(str(diagnostics.get("detail", ""))) <= 500


async def test_reader_sandbox_enforces_wall_clock_output_and_memory(tmp_path):
    worker = tmp_path / "probe_worker.py"
    worker.write_text(
        "import json, sys, time\n"
        "request = json.loads(sys.argv[1])\n"
        "mode = request['mode']\n"
        "if mode == 'sleep':\n"
        "    time.sleep(request['seconds'])\n"
        "    print(json.dumps({'ok': True}))\n"
        "elif mode == 'memory':\n"
        "    blocks = []\n"
        "    for _ in range(request['blocks']):\n"
        "        blocks.append(bytearray(16 * 1024 * 1024))\n"
        "    print(json.dumps({'ok': True, 'blocks': len(blocks)}))\n"
        "else:\n"
        "    print(json.dumps({'ok': True, 'padding': 'x' * request['chars']}))\n",
        encoding="utf-8",
    )
    timeout = await sandbox.run_json_worker(worker, {"mode": "sleep", "seconds": 5}, wall_seconds=1)
    assert timeout.ok is False and timeout.diagnostics["error"] == "wall_timeout"
    assert timeout.limits_verified is True

    oversized = await sandbox.run_json_worker(worker, {"mode": "big", "chars": 200_000}, max_output_bytes=1000)
    assert oversized.ok is False and oversized.diagnostics["error"] == "output_too_large"

    memory = await sandbox.run_json_worker(worker, {"mode": "memory", "blocks": 40}, memory_mb=64, wall_seconds=30)
    assert memory.ok is False
    assert memory.limits_verified is True
    assert str(memory.diagnostics["error"]).startswith("worker_exit")
    assert memory.peak_memory_mb is None or memory.peak_memory_mb < 96


@pytest.mark.parametrize("failure", ["setup", "assignment"])
async def test_reader_sandbox_rejects_failed_resource_control(tmp_path, monkeypatch, failure):
    import asyncio

    worker = tmp_path / "resource_probe.py"
    worker.write_text("import json, time\ntime.sleep(1)\nprint(json.dumps({'ok': True}))\n", encoding="utf-8")
    spawned = []
    create_process = asyncio.create_subprocess_exec

    async def track_process(*args, **kwargs):
        process = await create_process(*args, **kwargs)
        spawned.append(process)
        return process

    class FailedJob:
        error = "set_job_limits_failed:5" if failure == "setup" else None

        def __init__(self, _memory_mb):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def assign(self, _pid):
            self.error = "assign_job_failed:5"
            return False

        def kill(self):
            pass  # An unassigned child cannot be killed through this Job.

        def peak_memory_mb(self):
            return None

    monkeypatch.setattr(sandbox, "ProcessJob", FailedJob)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", track_process)
    outcome = await sandbox.run_json_worker(worker, {}, wall_seconds=3)
    assert outcome.ok is False
    assert outcome.limits_verified is False
    assert outcome.diagnostics["error"] == "resource_control_unavailable"
    if failure == "setup":
        assert spawned == []
    else:
        assert len(spawned) == 1 and spawned[0].returncode is not None
        assert spawned[0].returncode != 0  # Terminated, rather than accepted after normal completion.


@pytest.mark.parametrize("budget", ["PDF_MAX_PAGES", "PDF_MAX_PAGE_CHARS", "PDF_MAX_TOTAL_CHARS"])
async def test_pdf_resource_truncation_is_partial(b2_client, monkeypatch, budget):
    monkeypatch.setattr(limits, budget, 1 if budget == "PDF_MAX_PAGES" else 5)
    _project, space, _spaces = await make_project(b2_client, "PDF bounded partial")
    uploaded = await upload_one(b2_client, space["id"], name="limited.pdf",
                                content=text_pdf("First page text", "Second page text"),
                                request_id="limited-up")
    material_id = uploaded.json()["material"]["id"]
    queued = await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "limited-parse",
    })
    await run_parse(b2_client, queued.json()["run"]["id"])
    detail = await b2_client.get(f"/materials/{material_id}/parse-results/{queued.json()['result']['id']}")
    assert detail.json()["result"]["status"] == "partial"


def test_parser_identity_matches_the_pinned_reader():
    assert readers.parser_identity("pdf") == ("pypdf", "6.4.2")
    assert readers.parser_identity("text") == ("local-material-reader", "1")
    assert readers.supports("pdf") is True
    assert readers.supports("docx") is True  # 03-C adds the Office readers
    assert readers.supports("image") is False
