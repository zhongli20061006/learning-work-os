"""03-C Office readers: package validation first, then bounded extraction and references."""

import io
import zipfile

import pytest
from test_b2_materials import make_project, run_parse, upload_one
from test_b3_references import _reading_session

from src.materials import readers
from src.materials.readers import limits


def docx_bytes() -> bytes:
    import docx

    document = docx.Document()
    document.add_heading("第一章 标题", level=1)
    document.add_paragraph("正文第一段，包含可引用的文字。")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "项目"
    table.cell(0, 1).text = "说明"
    table.cell(1, 0).text = "沙箱"
    table.cell(1, 1).text = "子进程有界读取"
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def pptx_bytes() -> bytes:
    import pptx
    from pptx.util import Inches

    presentation = pptx.Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[5])
    slide.shapes.title.text = "演示标题"
    box = slide.shapes.add_textbox(Inches(1), Inches(2), Inches(4), Inches(1))
    box.text_frame.text = "第二页之前的要点"
    buffer = io.BytesIO()
    presentation.save(buffer)
    return buffer.getvalue()


def xlsx_bytes() -> bytes:
    import openpyxl

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "成绩"
    sheet["A1"] = "姓名"
    sheet["B1"] = "分数"
    sheet["A2"] = "张三"
    sheet["B2"] = 92
    sheet["B3"] = "=SUM(B2:B2)"
    sheet["A4"] = 0
    sheet["B4"] = False
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


async def _parse_office(client, space_id: str, *, name: str, content: bytes, request_id: str):
    uploaded = await upload_one(client, space_id, name=name, content=content, request_id=f"{request_id}-up")
    assert uploaded.status_code == 201, uploaded.text
    material = uploaded.json()["material"]
    document = uploaded.json()["document"]
    queued = await client.post(f"/materials/{material['id']}/parse", json={
        "space_id": space_id, "request_id": f"{request_id}-parse",
    })
    assert queued.status_code == 201, queued.text
    await run_parse(client, queued.json()["run"]["id"])
    detail = await client.get(f"/materials/{material['id']}/parse-results/{queued.json()['result']['id']}")
    assert detail.status_code == 200, detail.text
    return material, document, queued.json()["result"]["id"], detail.json()


async def test_docx_extracts_ordered_blocks_and_a_verified_block_reference(b2_client):
    _project, space, _spaces = await make_project(b2_client, "DOCX")
    material, document, result_id, payload = await _parse_office(
        b2_client, space["id"], name="notes.docx", content=docx_bytes(), request_id="docx")
    body = payload["body"]
    assert payload["result"]["status"] == "ready"
    assert body["reader"]["name"] == "python-docx" and body["reader"]["version"] == "1.2.0"
    blocks = body["document"]["blocks"]
    assert [block["kind"] for block in blocks] == ["heading", "paragraph", "table"]
    assert blocks[0]["style"].lower().startswith("heading")
    assert blocks[1]["text"] == "正文第一段，包含可引用的文字。"
    assert blocks[2]["rows"][1] == ["沙箱", "子进程有界读取"]
    assert body["document"]["diagnostics"]["peak_memory_mb"] < limits.MEMORY_MB
    state = await b2_client.get(f"/materials/{material['id']}/document?space_id={space['id']}")
    assert state.json()["document"]["current_parse_result_id"] == result_id

    session = await _reading_session(b2_client, space["id"])
    saved = await b2_client.put(f"/sessions/{session['id']}/drafts/message_composer/default", json={
        "content": "解释这个表格", "expected_revision": 0, "expected_references_revision": 0,
        "source_references": [{
            "material_id": material["id"], "source_sha256": document["source_sha256"],
            "parse_result_id": result_id, "quote": "子进程有界读取",
            "locator": {"kind": "docx_block", "block_id": 3},
        }],
    })
    assert saved.status_code == 200, saved.text
    reference = saved.json()["references"][0]
    assert reference["kind"] == "docx_block"
    assert reference["locator"]["block_kind"] == "table"
    assert reference["text_verified"] is True and reference["source_text"] == "子进程有界读取"


async def test_pptx_and_xlsx_extraction_and_references(b2_client):
    _project, space, _spaces = await make_project(b2_client, "PPTX XLSX")
    pptx_material, pptx_document, pptx_result, payload = await _parse_office(
        b2_client, space["id"], name="deck.pptx", content=pptx_bytes(), request_id="pptx")
    slides = payload["body"]["document"]["slides"]
    assert slides and slides[0]["slide"] == 1
    title = next(shape for shape in slides[0]["shapes"] if shape.get("text") == "演示标题")
    assert title["shape_id"] > 0

    xlsx_material, xlsx_document, xlsx_result, payload = await _parse_office(
        b2_client, space["id"], name="grades.xlsx", content=xlsx_bytes(), request_id="xlsx")
    sheet = payload["body"]["document"]["sheets"][0]
    assert sheet["name"] == "成绩"
    cells = {cell["ref"]: cell for cell in sheet["cells"]}
    assert cells["A2"]["value"] == "张三"
    assert cells["B3"]["formula"] == "=SUM(B2:B2)"
    assert "cached" not in cells["B3"]  # openpyxl writes no cached value; never invented
    assert cells["A4"]["value"] == "0"
    assert cells["B4"]["value"] == "False"

    session = await _reading_session(b2_client, space["id"])
    saved = await b2_client.put(f"/sessions/{session['id']}/drafts/message_composer/default", json={
        "content": "对照检查", "expected_revision": 0, "expected_references_revision": 0,
        "source_references": [
            {"material_id": pptx_material["id"], "source_sha256": pptx_document["source_sha256"],
             "parse_result_id": pptx_result, "quote": "演示标题",
             "locator": {"kind": "pptx_shape", "slide": 1, "shape_id": title["shape_id"]}},
            {"material_id": xlsx_material["id"], "source_sha256": xlsx_document["source_sha256"],
             "parse_result_id": xlsx_result, "quote": "张三",
             "locator": {"kind": "xlsx_range", "sheet": "成绩", "range": "A2:B2"}},
            {"material_id": xlsx_material["id"], "source_sha256": xlsx_document["source_sha256"],
             "parse_result_id": xlsx_result, "quote": "0 False",
             "locator": {"kind": "xlsx_range", "sheet": "成绩", "range": "A4:B4"}},
        ],
    })
    assert saved.status_code == 200, saved.text
    references = saved.json()["references"]
    assert references[0]["kind"] == "pptx_shape" and references[0]["text_verified"] is True
    assert references[0]["locator"]["shape_name"]
    assert references[1]["kind"] == "xlsx_range" and references[1]["text_verified"] is True
    assert references[1]["locator"]["cells"] == 2
    assert references[2]["text_verified"] is True and references[2]["source_text"] == "0 False"

    missing = await b2_client.put(f"/sessions/{session['id']}/drafts/message_composer/default", json={
        "content": "对照检查", "expected_revision": 1, "expected_references_revision": 1,
        "source_references": [
            {"material_id": pptx_material["id"], "source_sha256": pptx_document["source_sha256"],
             "parse_result_id": pptx_result, "quote": "",
             "locator": {"kind": "pptx_shape", "slide": 2, "shape_id": 1}},
        ],
    })
    assert missing.status_code == 409
    assert missing.json()["error"]["code"] == "REFERENCE_UNAVAILABLE"


@pytest.mark.parametrize("name", ["macro.docx", "missing.docx", "ratio.docx"])
async def test_office_package_rejections_happen_before_reading(b2_client, name):
    """Macro parts, dangling relationship targets and unsafe ratios never reach a reader."""
    _project, space, _spaces = await make_project(b2_client, f"Reject {name}")
    with zipfile.ZipFile(io.BytesIO(docx_bytes())) as source:
        parts = {item.filename: source.read(item) for item in source.infolist()}
    if name == "macro.docx":
        parts["word/vbaProject.bin"] = b"macro"
    elif name == "missing.docx":
        rels = parts["word/_rels/document.xml.rels"].decode("utf-8")
        parts["word/_rels/document.xml.rels"] = rels.replace(
            'Target="styles.xml"', 'Target="missing-part.xml"').encode("utf-8")
    else:
        parts["word/media/filler.bin"] = b"\x00" * (2 * 1024 * 1024)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as target:
        for part, data in parts.items():
            target.writestr(part, data)
    rejected = await upload_one(b2_client, space["id"], name=name, content=buffer.getvalue(),
                                request_id=f"reject-{name}")
    assert rejected.status_code in {422, 413}, rejected.text
    library = await b2_client.get(f"/spaces/{space['id']}/materials/library")
    assert library.json()["items"] == []


async def test_corrupt_office_is_rejected_at_upload(b2_client):
    _project, space, _spaces = await make_project(b2_client, "Corrupt office")
    uploaded = await upload_one(b2_client, space["id"], name="broken.xlsx",
                                content=b"PK\x03\x04not really a workbook",
                                request_id="broken-xlsx")
    assert uploaded.status_code == 422
    assert readers.supports("xlsx") is True
