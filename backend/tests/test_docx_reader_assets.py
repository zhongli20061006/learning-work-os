"""DOCX presentation additions keep bounded extraction and frozen source identity."""

import hashlib
import io
import json
import random
import zipfile
from types import SimpleNamespace

import docx
import pytest
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image
from test_b2_materials import make_project, run_parse
from test_b4_office import _parse_office

from src.materials import library
from src.materials.readers import limits
from src.materials.readers.office import extract_office
from src.models import MaterialParseResult


def image_bytes(size=(8, 6), *, noisy=False, fmt="PNG"):
    image = (Image.frombytes("RGB", size, random.Random(17).randbytes(size[0] * size[1] * 3))
             if noisy else Image.new("RGB", size, "navy"))
    buffer = io.BytesIO()
    image.save(buffer, format=fmt)
    return buffer.getvalue()


def rich_docx(*, image=None, image_count=1):
    document = docx.Document()
    document.add_heading("第一章", level=1)
    style = document.styles.add_style("Inherited outline", 1)
    style.base_style = document.styles["Heading 2"]
    document.add_paragraph("子标题", style=style)
    paragraph = document.add_paragraph("图前")
    for _ in range(image_count):
        paragraph.add_run().add_picture(io.BytesIO(image or image_bytes()))
    paragraph.add_run("图后")
    table = document.add_table(rows=2, cols=3)
    table.cell(0, 0).text = "合并"
    table.cell(0, 0).merge(table.cell(0, 1))
    table.cell(0, 2).text = "纵向"
    table.cell(0, 2).merge(table.cell(1, 2))
    table.cell(1, 0).text = "重复"
    table.cell(1, 1).text = "重复"
    output = io.BytesIO()
    document.save(output)
    # Keep pixel-limit cases inside the unchanged OOXML compression-ratio gate.
    stored = io.BytesIO()
    with zipfile.ZipFile(output) as source, zipfile.ZipFile(stored, "w", compression=zipfile.ZIP_STORED) as target:
        for item in source.infolist():
            target.writestr(item.filename, source.read(item))
    return stored.getvalue()


async def test_real_bounded_docx_preserves_structure_inline_order_and_assets(tmp_path):
    original = tmp_path / "rich.docx"
    original.write_bytes(rich_docx())
    result = await extract_office("docx", original)
    assert result.status == "ready", result.diagnostics
    document = result.document
    assert document["reader_structure_version"] == 1
    blocks = document["blocks"]
    assert [block["block_id"] for block in blocks] == [1, 2, 3, 4]
    assert blocks[0]["heading_level"] == 1
    assert blocks[1]["heading_level"] == 2
    assert blocks[2]["text"] == "图前图后"
    assert [inline["kind"] for inline in blocks[2]["inlines"]] == ["text", "image", "text"]
    assert blocks[2]["inlines"][0]["text"] == "图前"
    assert blocks[2]["inlines"][2]["text"] == "图后"
    asset = document["assets"][0]
    assert (asset["block_id"], asset["mime"], asset["width"], asset["height"]) == (3, "image/png", 8, 6)
    assert asset["sha256"] == hashlib.sha256(image_bytes()).hexdigest()
    cells = blocks[3]["cells"]
    assert cells[0][0]["col_span"] == 2 and cells[0][1]["covered"] is True
    assert cells[0][2]["row_span"] == 2 and cells[1][2]["covered"] is True
    assert blocks[3]["rows"][1][:2] == ["重复", "重复"]
    assert result.diagnostics["limits_verified"] is True
    assert result.diagnostics["peak_memory_mb"] < 512


@pytest.mark.parametrize("content,count,reason", [
    (image_bytes(), 21, "image_count_limit"),
    (image_bytes((450, 450), noisy=True), 1, "image_byte_limit"),
    (image_bytes((350, 350), noisy=True), 3, "image_total_byte_limit"),
    (image_bytes((5000, 4001)), 1, "image_pixel_limit"),
    (image_bytes(fmt="GIF"), 1, "image_format_unsupported"),
], ids=["count", "per-image-bytes", "total-bytes", "pixels", "unsupported-gif"])
async def test_image_limits_produce_partial_without_relaxing_worker_budget(tmp_path, content, count, reason):
    path = tmp_path / "limited.docx"
    path.write_bytes(rich_docx(image=content, image_count=count))
    result = await extract_office("docx", path)
    assert result.status == "partial", result.diagnostics
    assert result.diagnostics["reader_omissions"][reason] >= 1
    assert len(result.document["assets"]) <= 20
    assert sum(asset["byte_size"] for asset in result.document["assets"]) <= 1024 * 1024
    assert result.diagnostics["limits"] == {
        "memory_mb": 512, "wall_seconds": 30, "max_output_bytes": 4 * 1024 * 1024,
    }


async def test_docx_output_budget_returns_partial_not_unbounded_json(tmp_path):
    document = docx.Document()
    for _ in range(75):
        document.add_paragraph("甲" * 20000)
    path = tmp_path / "large-text.docx"
    document.save(path)
    # An authored, highly repetitive XML is permitted for this worker test only;
    # store ZIP members to avoid the independent package-compression-ratio rejection.
    with zipfile.ZipFile(path) as source:
        parts = {item.filename: source.read(item) for item in source.infolist()}
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as output:
        for name, content in parts.items():
            output.writestr(name, content)
    result = await extract_office("docx", path)
    assert result.status == "partial", result.diagnostics
    assert result.diagnostics["reader_omissions"]["output_byte_limit"] >= 1
    assert len(json.dumps(result.document, ensure_ascii=False).encode()) <= limits.MAX_OUTPUT_BYTES
    assert result.document["blocks"][0]["block_id"] == 1


async def test_asset_api_freezes_versions_and_rejects_cross_source_closed_and_tampering(b2_client):
    _project, space, _ = await make_project(b2_client, "Reader assets")
    material, _document, result_id, payload = await _parse_office(
        b2_client, space["id"], name="rich.docx", content=rich_docx(), request_id="rich")
    body = payload["body"]
    asset = body["document"]["assets"][0]
    assert "data_base64" not in json.dumps(body)
    url = f"/materials/{material['id']}/parse-results/{result_id}/assets/{asset['asset_id']}"
    response = await b2_client.get(url, params={"space_id": space["id"]})
    assert response.status_code == 200, response.text
    assert response.content == image_bytes()
    assert response.headers["content-type"] == "image/png"
    assert "no-store" in response.headers["cache-control"]
    assert response.headers["x-content-type-options"] == "nosniff"
    queued = await b2_client.post(f"/materials/{material['id']}/parse", json={
        "space_id": space["id"], "request_id": "new-version",
    })
    await run_parse(b2_client, queued.json()["run"]["id"])
    assert queued.json()["result"]["id"] != result_id
    assert (await b2_client.get(url)).content == response.content
    assert (await b2_client.get(url.rsplit("/", 1)[0] + "/not-an-asset")).status_code == 404
    other, _, other_result, _ = await _parse_office(
        b2_client, space["id"], name="other.docx", content=rich_docx(), request_id="other")
    cross = f"/materials/{other['id']}/parse-results/{result_id}/assets/{asset['asset_id']}"
    assert (await b2_client.get(cross)).status_code == 404
    _, other_space, _ = await make_project(b2_client, "Unrelated")
    assert (await b2_client.get(url, params={"space_id": other_space["id"]})).status_code == 409
    # Original and result integrity are independently checked.
    original = next((b2_client.b2_data_dir / "materials" / material["id"] / "original").iterdir())
    before = original.read_bytes()
    original.write_bytes(b"changed")
    assert (await b2_client.get(url)).status_code == 409
    original.write_bytes(before)
    async with b2_client.b2_db.session() as session:
        result = await session.get(MaterialParseResult, result_id)
        assert "data_base64" not in json.dumps(library.read_parse_result_file(b2_client.b2_data_dir, result))
        path = b2_client.b2_data_dir / "materials" / material["id"] / result.result_relpath
        stored = path.read_bytes()
        path.write_bytes(stored + b" ")
        assert (await b2_client.get(url)).status_code == 409
        path.write_bytes(stored)
        # Even a correctly hashed JSON envelope cannot advertise different asset bytes.
        modified = json.loads(stored)
        modified["document"]["assets"][0]["sha256"] = "0" * 64
        encoded = json.dumps(modified, ensure_ascii=False).encode()
        path.write_bytes(encoded)
        original_hash = result.result_sha256
        result.result_sha256 = hashlib.sha256(encoded).hexdigest()
        await session.commit()
        invalid_asset = await b2_client.get(url)
        assert invalid_asset.status_code == 409
        assert invalid_asset.json()["error"]["code"] == "PARSE_ASSET_CHANGED"
        path.write_bytes(stored)
        result.result_sha256 = original_hash
        source_hash = result.source_sha256
        result.source_sha256 = "f" * 64
        await session.commit()
        assert (await b2_client.get(url)).status_code == 409
        result.source_sha256 = source_hash
        await session.commit()
    preview = await b2_client.get(f"/materials/{material['id']}/lifecycle-impact")
    deleted = await b2_client.post(f"/content-lifecycle/material/{material['id']}", json={
        "state": "deleted", "expected_revision": 1,
        "dependency_digest": preview.json()["dependency_digest"],
    })
    assert deleted.status_code == 200, deleted.text
    assert (await b2_client.get(url)).status_code == 410
    # Closing the reading Space also closes assets of the still-active other material.
    changed = await b2_client.patch(f"/spaces/{space['id']}", json={
        "status": "archived", "expected_revision": space["revision"],
    })
    assert changed.status_code == 200, changed.text
    other_url = f"/materials/{other['id']}/parse-results/{other_result}/assets/{asset['asset_id']}"
    assert (await b2_client.get(other_url)).status_code == 409


async def test_direct_outline_precedence_and_unsupported_anchor_are_explicit(tmp_path):
    document = docx.Document()
    paragraph = document.add_paragraph("正文", style="Heading 1")
    outline = OxmlElement("w:outlineLvl")
    outline.set(qn("w:val"), "3")
    paragraph._p.get_or_add_pPr().append(outline)
    paragraph.add_run().add_picture(io.BytesIO(image_bytes()))
    inline = paragraph._p.xpath(".//wp:inline")[0]
    inline.tag = qn("wp:anchor")
    path = tmp_path / "anchor.docx"
    document.save(path)
    result = await extract_office("docx", path)
    assert result.status == "partial", result.diagnostics
    assert result.document["blocks"][0]["heading_level"] == 4
    assert not result.document["assets"]
    assert result.diagnostics["reader_omissions"]["floating_image_unsupported"] == 1


async def test_external_image_relationship_is_not_fetched_and_jpeg_is_supported(tmp_path):
    path = tmp_path / "jpeg.docx"
    path.write_bytes(rich_docx(image=image_bytes(fmt="JPEG")))
    parsed = await extract_office("docx", path)
    assert parsed.status == "ready", parsed.diagnostics
    assert parsed.document["assets"][0]["mime"] == "image/jpeg"
    with zipfile.ZipFile(path) as source:
        parts = {item.filename: source.read(item) for item in source.infolist()}
    import xml.etree.ElementTree as ET

    relations = ET.fromstring(parts["word/_rels/document.xml.rels"])
    relation = next(item for item in relations if item.get("Type", "").endswith("/image"))
    relation.set("Target", "https://127.0.0.1:9/never-fetch.png")
    relation.set("TargetMode", "External")
    parts["word/_rels/document.xml.rels"] = ET.tostring(relations)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as output:
        for name, content in parts.items():
            output.writestr(name, content)
    parsed = await extract_office("docx", path)
    assert parsed.status == "partial", parsed.diagnostics
    assert parsed.document["assets"] == []
    assert parsed.diagnostics["reader_omissions"]["image_relationship_unsupported"] == 1


def test_old_frozen_result_is_unchanged_and_has_no_implicit_assets(tmp_path):
    payload = {"schema_version": 1, "document": {"kind": "docx", "blocks": [
        {"block_id": 7, "kind": "paragraph", "text": "旧引用", "chars": 3},
    ]}}
    relative, digest = library.write_parse_result(tmp_path, "old-material", "old-result", payload)
    path = tmp_path / "materials" / "old-material" / relative
    before = path.read_bytes()
    frozen = SimpleNamespace(material_id="old-material", result_relpath=relative, result_sha256=digest)
    loaded = library.read_parse_result_file(tmp_path, frozen)
    assert loaded == payload and loaded["document"]["blocks"][0]["block_id"] == 7
    assert path.read_bytes() == before and "assets" not in loaded["document"]
