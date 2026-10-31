"""Standalone Office text worker. One argv request in, one bounded JSON result out.

Runs as a short-lived child interpreter inside a Windows Job Object: it imports only the
pinned readers (python-docx / python-pptx / openpyxl) and never application code. Every
loop is bounded by the request budgets so a hostile package cannot stream forever.
"""

from __future__ import annotations

import json
import sys


def _bounded(value: str, limit: int) -> tuple[str, bool]:
    if limit <= 0:
        return "", bool(value)
    if len(value) <= limit:
        return value, False
    return value[:limit], True


def _text_of(value) -> str:
    try:
        return "" if value is None else str(value)
    except Exception:
        return ""


def _docx(request: dict) -> dict:
    import docx

    document = docx.Document(request["path"])
    max_blocks = int(request["max_blocks"])
    max_block_chars = int(request["max_block_chars"])
    max_total_chars = int(request["max_total_chars"])

    body = document.element.body
    blocks: list[dict] = []
    remaining = max_total_chars
    truncated = 0
    paragraph_index = 0
    table_index = 0
    # Body children keep the authored order of paragraphs and tables.
    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            if len(blocks) >= max_blocks or remaining <= 0:
                truncated += 1
                continue
            paragraph = document.paragraphs[paragraph_index] if paragraph_index < len(document.paragraphs) else None
            paragraph_index += 1
            text = _text_of(paragraph.text if paragraph is not None else child.text)
            text, cut = _bounded(text, min(max_block_chars, remaining))
            remaining -= len(text)
            truncated += 1 if cut else 0
            style = _text_of(paragraph.style.name if paragraph is not None and paragraph.style is not None else "")
            block = {"block_id": len(blocks) + 1, "kind": "paragraph", "text": text, "chars": len(text)}
            if style and style.lower().startswith(("heading", "标题")):
                block["kind"] = "heading"
                block["style"] = style
            blocks.append(block)
        elif tag == "tbl":
            if len(blocks) >= max_blocks or remaining <= 0:
                truncated += 1
                continue
            table = document.tables[table_index] if table_index < len(document.tables) else None
            table_index += 1
            rows: list[list[str]] = []
            row_count = 0
            if table is not None:
                for row in table.rows:
                    if remaining <= 0:
                        truncated += 1
                        break
                    cells = []
                    for cell in row.cells:
                        cell_text, cut = _bounded(_text_of(cell.text), min(max_block_chars, remaining))
                        remaining -= len(cell_text)
                        truncated += 1 if cut else 0
                        cells.append(cell_text)
                    rows.append(cells)
                    row_count += 1
            blocks.append({"block_id": len(blocks) + 1, "kind": "table", "rows": rows,
                           "row_count": row_count, "chars": sum(len(cell) for row in rows for cell in row)})
    return {
        "version": str(getattr(docx, "__version__", "") or ""),
        "blocks": blocks,
        "counts": {"blocks": len(blocks), "chars": sum(block["chars"] for block in blocks)},
        "diagnostics": {"truncated": truncated} if truncated else {},
    }


def _shape_entry(shape, group_path: list[int]) -> dict | None:
    kind = "text"
    text = ""
    shape_id = int(getattr(shape, "shape_id", 0) or 0)
    name = _text_of(getattr(shape, "name", ""))
    if getattr(shape, "has_table", False):
        kind = "table"
        rows = []
        for row in shape.table.rows:
            rows.append([_text_of(cell.text) for cell in row.cells])
        return {"shape_id": shape_id, "name": name, "kind": kind, "group": group_path or None,
                "text": "", "rows": rows}
    if getattr(shape, "has_text_frame", False) and shape.text_frame is not None:
        text = _text_of(shape.text_frame.text)
    elif hasattr(shape, "text"):
        text = _text_of(getattr(shape, "text"))
    else:
        kind = "unsupported"
    if not text and kind == "text":
        kind = "empty"
    return {"shape_id": shape_id, "name": name, "kind": kind, "group": group_path or None, "text": text}


def _pptx(request: dict) -> dict:
    import pptx

    presentation = pptx.Presentation(request["path"])
    max_slides = int(request["max_slides"])
    max_shapes = int(request["max_shapes"])
    max_block_chars = int(request["max_block_chars"])
    max_total_chars = int(request["max_total_chars"])

    slides: list[dict] = []
    remaining = max_total_chars
    shape_budget = max_shapes
    truncated = 0

    def collect(shapes, group_path: list[int]) -> list[dict]:
        nonlocal remaining, shape_budget, truncated
        entries = []
        for shape in shapes:
            if shape_budget <= 0 or remaining <= 0:
                truncated += 1
                continue
            if getattr(shape, "shape_type", None) is not None and hasattr(shape, "shapes"):
                entries.extend(collect(shape.shapes, [*group_path, int(getattr(shape, "shape_id", 0) or 0)]))
                continue
            shape_budget -= 1
            entry = _shape_entry(shape, group_path)
            if entry is None:
                continue
            if entry.get("kind") == "table":
                entry["chars"] = sum(len(cell) for row in entry["rows"] for cell in row)
                entry["rows"] = [[_bounded(cell, max_block_chars)[0] for cell in row] for row in entry["rows"]]
            else:
                entry["text"], cut = _bounded(entry.get("text") or "", min(max_block_chars, remaining))
                entry["chars"] = len(entry["text"])
                truncated += 1 if cut else 0
            remaining -= entry["chars"]
            entries.append(entry)
        return entries

    for index, slide in enumerate(presentation.slides):
        if index >= max_slides or remaining <= 0:
            truncated += 1
            break
        shapes = collect(slide.shapes, [])
        slides.append({"slide": index + 1, "shapes": shapes})
    return {
        "version": str(getattr(pptx, "__version__", "") or ""),
        "slides": slides,
        "counts": {"slides": len(slides),
                   "shapes": sum(len(slide["shapes"]) for slide in slides),
                   "chars": sum(sum(shape["chars"] for shape in slide["shapes"]) for slide in slides)},
        "diagnostics": {"truncated": truncated} if truncated else {},
    }


def _xlsx(request: dict) -> dict:
    import openpyxl

    path = request["path"]
    max_sheets = int(request["max_sheets"])
    max_cells = int(request["max_cells"])
    max_rows = int(request["max_rows"])
    max_block_chars = int(request["max_block_chars"])
    max_total_chars = int(request["max_total_chars"])

    # One shared budget across both views: formulas and cached values are read from the
    # same original hash, never recomputed.
    formulas = openpyxl.load_workbook(path, read_only=True, keep_links=False, data_only=False)
    cached = openpyxl.load_workbook(path, read_only=True, keep_links=False, data_only=True)
    sheets: list[dict] = []
    cell_budget = max_cells
    remaining = max_total_chars
    truncated = 0
    try:
        for index, sheet in enumerate(formulas.worksheets):
            if index >= max_sheets or cell_budget <= 0 or remaining <= 0:
                truncated += 1
                break
            cached_sheet = cached[sheet.title] if sheet.title in cached.sheetnames else None
            cells: list[dict] = []
            rows_read = 0
            dimension = _text_of(getattr(sheet, "calculate_dimension", lambda: "")() or "")
            for row_index, row in enumerate(sheet.iter_rows(), start=1):
                if row_index > max_rows or cell_budget <= 0 or remaining <= 0:
                    truncated += 1
                    break
                rows_read = row_index
                cached_row = None
                if cached_sheet is not None:
                    try:
                        cached_row = next(cached_sheet.iter_rows(min_row=row_index, max_row=row_index))
                    except StopIteration:
                        cached_row = None
                for column_index, cell in enumerate(row, start=1):
                    if cell_budget <= 0 or remaining <= 0:
                        truncated += 1
                        break
                    formula_value = cell.value
                    if formula_value is None:
                        continue
                    cell_budget -= 1
                    entry: dict = {"ref": _text_of(getattr(cell, "coordinate", "")) or f"{row_index}:{column_index}"}
                    is_formula = bool(getattr(cell, "data_type", "") == "f") or (
                        isinstance(formula_value, str) and formula_value.startswith("="))
                    if is_formula:
                        entry["formula"], cut = _bounded(str(formula_value), max_block_chars)
                        truncated += 1 if cut else 0
                        cached_value = None
                        if cached_row is not None and column_index - 1 < len(cached_row):
                            cached_value = cached_row[column_index - 1].value
                        if cached_value is not None:
                            entry["cached"], cut = _bounded(_text_of(cached_value), max_block_chars)
                            truncated += 1 if cut else 0
                    else:
                        entry["value"], cut = _bounded(_text_of(formula_value), max_block_chars)
                        truncated += 1 if cut else 0
                    remaining -= len(entry.get("value") or entry.get("formula") or "")
                    cells.append(entry)
            sheets.append({"name": sheet.title, "dimension": dimension, "rows_read": rows_read,
                           "cells": cells, "truncated": rows_read >= max_rows or cell_budget <= 0})
    finally:
        formulas.close()
        cached.close()
    return {
        "version": str(getattr(openpyxl, "__version__", "") or ""),
        "sheets": sheets,
        "counts": {"sheets": len(sheets), "cells": sum(len(sheet["cells"]) for sheet in sheets),
                   "chars": sum(len(cell.get("value") or cell.get("formula") or "")
                                for sheet in sheets for cell in sheet["cells"])},
        "diagnostics": {"truncated": truncated} if truncated else {},
    }


def extract(request: dict) -> dict:
    kind = str(request["kind"])
    if kind == "docx":
        return {"extractor": "python-docx", "document": _docx(request)}
    if kind == "pptx":
        return {"extractor": "python-pptx", "document": _pptx(request)}
    if kind == "xlsx":
        return {"extractor": "openpyxl", "document": _xlsx(request)}
    raise ValueError(f"unsupported office kind: {kind}")


def main() -> int:
    try:
        request = json.loads(sys.argv[1])
        payload = extract(request)
    except Exception as exc:  # report one bounded diagnostic instead of a traceback
        sys.stdout.write(json.dumps({"error": {"type": type(exc).__name__, "detail": str(exc)[:500]}}))
        return 0
    sys.stdout.write(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
