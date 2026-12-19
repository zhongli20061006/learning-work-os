"""Validated document source references for Tutor context (03-B).

A reference is user-supplied untrusted input: every field is re-derived from the
stored material, the frozen parse result and the original bytes before it may enter a
context snapshot. Unprovable positions degrade to a verified page-level fact instead
of silently pointing at a different result or original.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pypdf import PdfReader
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: F401  (typing aid for readers)

from src.errors import AppError
from src.materials import access, library, parse_state
from src.models import Material, MaterialParseResult

MAX_REFERENCES = 8
MAX_QUOTE_CHARS = 4096
MAX_TOTAL_QUOTE_CHARS = 16_384


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PdfPageLocator(_Strict):
    kind: Literal["pdf_page"]
    page: int = Field(ge=1)


class ImageRegionLocator(_Strict):
    kind: Literal["image_region"]
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    # Bounds in the orientation the reader displayed; the server maps them back to the
    # original pixel grid through ``orientation`` and the stored original dimensions.
    display_width: int = Field(ge=1)
    display_height: int = Field(ge=1)
    orientation: int = Field(default=1, ge=1, le=8)


class DocxBlockLocator(_Strict):
    kind: Literal["docx_block"]
    block_id: int = Field(ge=1)


class PptxShapeLocator(_Strict):
    kind: Literal["pptx_shape"]
    slide: int = Field(ge=1)
    shape_id: int = Field(ge=0)


A1_RANGE = r"^[A-Z]+[0-9]+(:[A-Z]+[0-9]+)?$"


class XlsxRangeLocator(_Strict):
    kind: Literal["xlsx_range"]
    sheet: str = Field(min_length=1, max_length=255)
    range: str = Field(min_length=1, max_length=32, pattern=A1_RANGE)


Locator = Annotated[
    Union[PdfPageLocator, ImageRegionLocator, DocxBlockLocator, PptxShapeLocator, XlsxRangeLocator],
    Field(discriminator="kind"),
]


class SourceReferenceInput(_Strict):
    material_id: str = Field(min_length=1, max_length=36)
    source_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    parse_result_id: str | None = Field(default=None, min_length=1, max_length=36)
    quote: str = Field(default="", max_length=MAX_QUOTE_CHARS)
    locator: Locator


def _normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()


def reference_signature(references: list[dict]) -> str:
    """Canonical projection of the caller-visible fields, used for replay checks."""
    projected = []
    for reference in references:
        locator = reference.get("locator") if isinstance(reference.get("locator"), dict) else {}
        kind = str(reference.get("kind") or locator.get("kind") or "")
        if kind == "pdf_page":
            position = {"page": locator.get("page")}
        elif kind == "image_region":
            position = {key: locator.get(key) for key in
                        ("x", "y", "width", "height", "display_width", "display_height", "orientation")}
        elif kind == "docx_block":
            position = {"block_id": locator.get("block_id")}
        elif kind == "pptx_shape":
            position = {"slide": locator.get("slide"), "shape_id": locator.get("shape_id")}
        elif kind == "xlsx_range":
            position = {"sheet": locator.get("sheet"), "range": locator.get("range")}
        else:
            position = {}
        projected.append({
            "material_id": reference.get("material_id"),
            "source_sha256": reference.get("source_sha256"),
            "parse_result_id": reference.get("parse_result_id"),
            "kind": kind,
            "locator": position,
            "quote": reference.get("quote") or "",
        })
        if "quote_fragments" in reference:
            projected[-1]["quote_fragments"] = [part.get("quote") or ""
                                                for part in reference["quote_fragments"]]
    return json.dumps(projected, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def source_reference_input(reference: dict, *, quote: str | None = None) -> SourceReferenceInput:
    """Convert a server-frozen projection to the existing strict format DTO."""
    locator_models = {
        "pdf_page": PdfPageLocator, "image_region": ImageRegionLocator,
        "docx_block": DocxBlockLocator, "pptx_shape": PptxShapeLocator, "xlsx_range": XlsxRangeLocator,
    }
    locator = reference["locator"]
    model = locator_models[locator["kind"]]
    return SourceReferenceInput.model_validate({
        **{key: reference.get(key) for key in ("material_id", "source_sha256", "parse_result_id")},
        "quote": (reference.get("quote") or "") if quote is None else quote,
        "locator": {key: value for key, value in locator.items() if key in model.model_fields},
    })


def canonical_reference_key(reference: dict | SourceReferenceInput) -> str:
    """Stable version+locator identity; fragment text never changes source identity."""
    value = reference if isinstance(reference, SourceReferenceInput) else source_reference_input(reference)
    projected = value.model_dump()
    projected["quote"] = ""
    if projected["locator"]["kind"] == "xlsx_range":
        bounds = projected["locator"]["range"].split(":")
        if len(bounds) == 2 and bounds[0] == bounds[1]:
            projected["locator"]["range"] = bounds[0]
    return "ref1:" + hashlib.sha256(reference_signature([projected]).encode("utf-8")).hexdigest()


async def verify_reference_fragments(session, *, project_id: str, space_id: str | None,
                                     references: list[dict], data_dir: Path | None) -> dict:
    """Verify separate fragments at one canonical locator without inventing a quote.

    The outer planner enforces the final set's 8-locator and total quote budgets.
    Every fragment still passes the existing per-quote DTO and format verifier.
    """
    if not references:
        raise AppError("REFERENCE_UNAVAILABLE", "A reference requires a recorded locator.", 409)
    identity = canonical_reference_key(references[0])
    inputs = []
    seen = set()
    for reference in references:
        if canonical_reference_key(reference) != identity:
            raise AppError("REFERENCE_CHANGED", "Reference fragments belong to different locators.", 409)
        fragments = reference.get("quote_fragments")
        if fragments is not None and (not isinstance(fragments, list) or not fragments):
            raise AppError("REFERENCE_UNAVAILABLE", "The frozen reference fragments are invalid.", 409)
        for part in fragments if fragments is not None else [reference]:
            if not isinstance(part, dict) or not isinstance(part.get("quote", ""), str):
                raise AppError("REFERENCE_UNAVAILABLE", "The frozen reference fragment is invalid.", 409)
            quote = part.get("quote") or ""
            if quote in seen:
                continue
            seen.add(quote)
            inputs.append(source_reference_input(reference, quote=quote))
    checked = []
    for value in inputs:
        checked.extend(await verify_source_references(
            session, project_id=project_id, space_id=space_id, references=[value], data_dir=data_dir,
        ))
    result = dict(checked[0])
    if len(checked) > 1 or any("quote_fragments" in reference for reference in references):
        result["quote_fragments"] = [{key: value[key] for key in ("quote", "text_verified", "source_text")}
                                     for value in checked]
    return result


def _check_quote(pages: list[dict], page_number: int, quote: str) -> tuple[bool, str | None]:
    if not quote.strip():
        return False, None
    page = next((item for item in pages if item.get("page") == page_number), None)
    if not page or page.get("status") != "text" or not isinstance(page.get("text"), str):
        return False, None
    return _quote_in(page["text"], quote)


def _quote_in(text: str, quote: str) -> tuple[bool, str | None]:
    if not quote.strip() or not text:
        return False, None
    if _normalized(quote) in _normalized(text):
        return True, quote
    return False, None


def _table_text(rows: list) -> str:
    return " ".join(" ".join(str(cell) for cell in row) for row in rows or [] if isinstance(row, list))


def _frozen_body(document_body: dict) -> dict:
    return document_body.get("document") if isinstance(document_body.get("document"), dict) else {}


def _require_result(result, kind: str):
    if result is None:
        raise AppError("REFERENCE_UNAVAILABLE",
                       f"A frozen parse result is required for a {kind} reference.", 409)
    return result


def _office_reference(material, reference: SourceReferenceInput, result, locator: dict,
                      text: str) -> dict:
    verified, source_text = _quote_in(text, reference.quote)
    return {
        "kind": locator["kind"],
        "material_id": material.id,
        "material_title": material.title,
        "source_sha256": reference.source_sha256,
        "parse_result_id": result.id,
        "locator": locator,
        "quote": reference.quote,
        "text_verified": verified,
        "source_text": source_text,
    }


_A1_CELL = re.compile(r"^([A-Z]+)([0-9]+)$")


def _column_number(letters: str) -> int:
    value = 0
    for character in letters:
        value = value * 26 + (ord(character) - 64)
    return value


def _range_bounds(value: str) -> tuple[int, int, int, int] | None:
    parts = value.split(":")
    if len(parts) == 1:
        parts = [parts[0], parts[0]]
    bounds = []
    for part in parts:
        match = _A1_CELL.match(part)
        if not match:
            return None
        bounds.append((int(match.group(2)), _column_number(match.group(1))))
    (first_row, first_column), (last_row, last_column) = bounds
    if first_row > last_row or first_column > last_column:
        return None
    return first_row, first_column, last_row, last_column


def _verified_docx(material, reference: SourceReferenceInput, result, body: dict) -> dict:
    block_id = reference.locator.block_id  # type: ignore[union-attr]
    blocks = [item for item in _frozen_body(body).get("blocks") or [] if isinstance(item, dict)]
    block = next((item for item in blocks if item.get("block_id") == block_id), None)
    if block is None:
        raise AppError("REFERENCE_UNAVAILABLE", "This frozen DOCX block is unavailable.", 409)
    text = _table_text(block.get("rows") or []) if block.get("kind") == "table" else str(block.get("text") or "")
    locator = {"kind": "docx_block", "block_id": block_id, "block_kind": block.get("kind"),
               "style": block.get("style")}
    return _office_reference(material, reference, result, locator, text)


def _verified_pptx(material, reference: SourceReferenceInput, result, body: dict) -> dict:
    slide_number = reference.locator.slide  # type: ignore[union-attr]
    shape_id = reference.locator.shape_id  # type: ignore[union-attr]
    slides = [item for item in _frozen_body(body).get("slides") or [] if isinstance(item, dict)]
    slide = next((item for item in slides if item.get("slide") == slide_number), None)
    if slide is None:
        raise AppError("REFERENCE_UNAVAILABLE", "This frozen PPTX slide is unavailable.", 409)
    shape = next((item for item in slide.get("shapes") or []
                  if isinstance(item, dict) and item.get("shape_id") == shape_id), None)
    if shape is None:
        raise AppError("REFERENCE_UNAVAILABLE", "This frozen PPTX shape is unavailable.", 409)
    text = _table_text(shape.get("rows") or []) if shape.get("kind") == "table" else str(shape.get("text") or "")
    locator = {"kind": "pptx_shape", "slide": slide_number, "shape_id": shape_id,
               "shape_name": shape.get("name"), "shape_kind": shape.get("kind")}
    return _office_reference(material, reference, result, locator, text)


def _verified_xlsx(material, reference: SourceReferenceInput, result, body: dict) -> dict:
    sheet_name = reference.locator.sheet  # type: ignore[union-attr]
    wanted = reference.locator.range  # type: ignore[union-attr]
    sheets = [item for item in _frozen_body(body).get("sheets") or [] if isinstance(item, dict)]
    sheet = next((item for item in sheets if item.get("name") == sheet_name), None)
    if sheet is None:
        raise AppError("REFERENCE_UNAVAILABLE", "This frozen worksheet is unavailable.", 409)
    bounds = _range_bounds(wanted)
    if bounds is None:
        raise AppError("INPUT_INVALID", "The selected range is not a valid A1 range.", 422)
    first_row, first_column, last_row, last_column = bounds
    matched = []
    for cell in sheet.get("cells") or []:
        if not isinstance(cell, dict):
            continue
        match = _A1_CELL.match(str(cell.get("ref") or ""))
        if not match:
            continue
        row, column = int(match.group(2)), _column_number(match.group(1))
        if first_row <= row <= last_row and first_column <= column <= last_column:
            matched.append(cell)
    if not matched:
        raise AppError("REFERENCE_UNAVAILABLE", "This frozen range has no recorded cells.", 409)
    text = " ".join(str(cell.get("value") or cell.get("formula") or "") for cell in matched)
    locator = {"kind": "xlsx_range", "sheet": sheet_name, "range": wanted,
               "dimension": sheet.get("dimension"), "cells": len(matched)}
    return _office_reference(material, reference, result, locator, text)


async def _verified_pdf(material, document, result, reference: SourceReferenceInput, data_dir: Path) -> dict:
    body = await asyncio.to_thread(library.read_parse_result_file, data_dir, result)
    block = body.get("document") if isinstance(body.get("document"), dict) else {}
    pages = [page for page in block.get("pages") or [] if isinstance(page, dict)]
    page_count = int(block.get("page_count") or 0)
    page = reference.locator.page  # type: ignore[union-attr]
    if page > page_count:
        raise AppError("REFERENCE_UNAVAILABLE", "The selected PDF page is outside this frozen result.", 409)
    verified_quote, source_text = _check_quote(pages, page, reference.quote)
    label = next((item.get("label") for item in pages if item.get("page") == page), None)
    return {
        "kind": "pdf_page",
        "material_id": material.id,
        "material_title": material.title,
        "source_sha256": reference.source_sha256,
        "parse_result_id": result.id,
        "locator": {"kind": "pdf_page", "page": page, "page_count": page_count, "label": label},
        "quote": reference.quote,
        "text_verified": verified_quote,
        "source_text": source_text,
    }


def original_pdf_page_locator(original: Path, page: int) -> dict:
    try:
        with original.open("rb") as source:
            page_count = len(PdfReader(source).pages)
    except Exception as exc:
        raise AppError("REFERENCE_UNAVAILABLE", "无法从原 PDF 核对页数。", 409) from exc
    if not 1 <= page <= page_count:
        raise AppError("REFERENCE_UNAVAILABLE", "所选 PDF 页码超出原文件实际页数。", 409)
    return {"kind": "pdf_page", "page": page, "page_count": page_count, "label": None}


async def _verified_image(material, document, reference: SourceReferenceInput, data_dir: Path) -> dict:
    original = library.safe_original_path(data_dir, document)
    dimensions = await asyncio.to_thread(library.image_dimensions, original)
    if dimensions is None:
        raise AppError("REFERENCE_UNAVAILABLE", "This original is not a readable image.", 409)
    original_width, original_height = dimensions
    locator = reference.locator
    orientation = locator.orientation  # type: ignore[union-attr]
    swapped = orientation in {5, 6, 7, 8}
    display_width, display_height = (original_height, original_width) if swapped else (original_width, original_height)
    if (locator.display_width, locator.display_height) != (display_width, display_height):  # type: ignore[union-attr]
        raise AppError("REFERENCE_CHANGED", "The selected region does not match this original image.", 409)
    if (locator.x + locator.width > display_width  # type: ignore[union-attr]
            or locator.y + locator.height > display_height):  # type: ignore[union-attr]
        raise AppError("REFERENCE_CHANGED", "The selected region is outside this original image.", 409)
    return {
        "kind": "image_region",
        "material_id": material.id,
        "material_title": material.title,
        "source_sha256": reference.source_sha256,
        "parse_result_id": None,
        "locator": {"kind": "image_region", "x": locator.x, "y": locator.y,  # type: ignore[union-attr]
                    "width": locator.width, "height": locator.height,  # type: ignore[union-attr]
                    "display_width": display_width, "display_height": display_height,
                    "original_width": original_width, "original_height": original_height,
                    "orientation": orientation},
        "quote": reference.quote,
        "text_verified": False,
        "source_text": None,
    }


async def verify_source_references(session, *, project_id: str, space_id: str | None,
                                   references: list[SourceReferenceInput] | None,
                                   data_dir: Path | None) -> list[dict]:
    """Resolve every reference against stored bytes; raise instead of guessing."""
    if not references:
        return []
    if data_dir is None:
        raise AppError("CONTEXT_UNAVAILABLE", "Source references require the material store.", 409)
    if not space_id:
        raise AppError("CONTEXT_UNAVAILABLE", "Source references require a reading Space.", 409)
    if len(references) > MAX_REFERENCES:
        raise AppError("INPUT_INVALID", f"At most {MAX_REFERENCES} source references are accepted.", 422)
    if sum(len(reference.quote) for reference in references) > MAX_TOTAL_QUOTE_CHARS:
        raise AppError("INPUT_INVALID", "Selected source text exceeds the 16 KiB limit.", 422)
    verified: list[dict] = []
    for reference in references:
        material = await session.get(Material, reference.material_id)
        if material is None or material.project_id != project_id:
            raise AppError("REFERENCE_UNAVAILABLE", "This source is unavailable in this project.", 404)
        document, _space = await access.require_uploaded_read(session, material, space_id=space_id)
        if document.source_sha256 != reference.source_sha256:
            raise AppError("REFERENCE_CHANGED", "The source original changed; reload it before quoting.", 409)
        await asyncio.to_thread(library.verify_original_files, Path(data_dir), document, material.manifest or {})
        result = None
        if reference.parse_result_id:
            result = await session.get(MaterialParseResult, reference.parse_result_id)
            if result is None or result.material_id != material.id:
                raise AppError("REFERENCE_UNAVAILABLE", "The frozen parse result is unavailable.", 404)
            if result.status not in parse_state.CURRENT_STATUSES:
                raise AppError("REFERENCE_UNAVAILABLE", "This parse result is not readable.", 409)
            if result.source_sha256 != reference.source_sha256:
                raise AppError("REFERENCE_CHANGED", "The frozen result belongs to another source digest.", 409)
        if reference.locator.kind == "pdf_page":
            if result is None and not reference.quote and document.media_kind == "pdf":
                locator = await asyncio.to_thread(original_pdf_page_locator,
                    library.safe_original_path(data_dir, document), reference.locator.page)
                verified.append({"kind": "pdf_page", "material_id": material.id, "material_title": material.title,
                    "source_sha256": document.source_sha256, "parse_result_id": None, "locator": locator,
                    "quote": "", "text_verified": False, "source_text": None})
                continue
            _require_result(result, "page")
            verified.append(await _verified_pdf(material, document, result, reference, data_dir))
        elif reference.locator.kind == "image_region":
            verified.append(await _verified_image(material, document, reference, data_dir))
        else:
            _require_result(result, "block")
            body = await asyncio.to_thread(library.read_parse_result_file, data_dir, result)
            if reference.locator.kind == "docx_block":
                verified.append(_verified_docx(material, reference, result, body))
            elif reference.locator.kind == "pptx_shape":
                verified.append(_verified_pptx(material, reference, result, body))
            else:
                verified.append(_verified_xlsx(material, reference, result, body))
    return verified


async def revalidate_frozen_source_references(session, *, project_id: str, space_id: str | None,
                                              references: list[dict], data_dir: Path | None) -> None:
    """Check the same frozen source and locator before a model call, without rewriting it."""
    try:
        total = sum(len(part.get("quote") or "") for reference in references
                    for part in reference.get("quote_fragments") or [reference])
        if len(references) > MAX_REFERENCES or total > MAX_TOTAL_QUOTE_CHARS:
            raise AppError("REFERENCE_UNAVAILABLE", "The frozen reference set exceeds its allowed budget.", 409)
        checked = [await verify_reference_fragments(
            session, project_id=project_id, space_id=space_id, references=[reference], data_dir=data_dir,
        ) for reference in references]
    except (AttributeError, KeyError, TypeError, ValidationError) as error:
        raise AppError("REFERENCE_UNAVAILABLE", "The frozen source reference is invalid.", 409) from error
    for frozen, current in zip(references, checked, strict=True):
        if (frozen.get("text_verified") != current.get("text_verified")
                or frozen.get("quote") != current.get("quote")
                or frozen.get("source_text") != current.get("source_text")
                or frozen.get("quote_fragments") != current.get("quote_fragments")):
            raise AppError("REFERENCE_CHANGED", "The frozen source text no longer matches its result.", 409)


def snapshot_source_references(snapshot_value: dict) -> list[dict]:
    references = snapshot_value.get("source_references") or []
    if not isinstance(references, list):
        return []
    # Existing 0026 snapshots recorded original-only PDF locations on the attachment.
    image = snapshot_value.get("page_image_attachment")
    if not references and isinstance(image, dict) and image.get("source_kind") == "pdf_page" and not image.get("parse_result_id"):
        return [{key: image.get(key) for key in ("material_id", "material_title", "source_sha256", "locator")}
                | {"kind": "pdf_page", "parse_result_id": None, "quote": "", "source_text": None, "text_verified": False}]
    return references


def hidden_material_ids(snapshot_value: dict) -> set[str]:
    references = snapshot_source_references(snapshot_value)
    return {str(reference.get("material_id")) for reference in references
            if isinstance(reference, dict) and reference.get("material_id")}


def public_references(snapshot_value: dict, *, hidden: set[str]) -> list[dict]:
    """Projection that never returns controlled source text for a closed material."""
    references = snapshot_source_references(snapshot_value)
    projected = []
    for reference in references:
        if not isinstance(reference, dict):
            continue
        item = dict(reference)
        if str(item.get("material_id")) in hidden:
            item.update(source_text=None, quote="", hidden=True)
            item.pop("quote_fragments", None)
        projected.append(item)
    return projected
