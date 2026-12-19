"""Office extraction through the bounded reader sandbox (03-C).

The package is validated first (``library.validate_ooxml``): content types, main part,
internal relationship targets, macro and DTD rejection, per-part and ratio bounds. Only a
package that passes is handed to python-docx / python-pptx / openpyxl inside the worker.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from src.errors import AppError
from src.materials import library
from src.materials.readers import identity, limits, sandbox

WORKER = Path(__file__).with_name("office_worker.py")
SUPPORTED = {"docx": ".docx", "pptx": ".pptx", "xlsx": ".xlsx"}


@dataclass
class OfficeExtraction:
    document: dict = field(default_factory=dict)
    status: str = "unsupported"
    diagnostics: dict = field(default_factory=dict)


def _parser(kind: str) -> tuple[str, str]:
    return identity.PARSERS[kind]


def _failed(kind: str, diagnostics: dict, *, reason: str) -> OfficeExtraction:
    name, version = _parser(kind)
    document = {
        "kind": kind,
        "extractor": {"name": name, "version": version},
        "counts": {"blocks": 0, "slides": 0, "shapes": 0, "sheets": 0, "cells": 0, "chars": 0},
        "diagnostics": {**diagnostics, "reason": reason},
    }
    return OfficeExtraction(document=document, status="unsupported", diagnostics=document["diagnostics"])


def _has_text(kind: str, document: dict) -> bool:
    if kind == "docx":
        return any((block.get("chars") or 0) > 0 for block in document.get("blocks") or [])
    if kind == "pptx":
        return any((shape.get("chars") or 0) > 0 for slide in document.get("slides") or []
                   for shape in slide.get("shapes") or [])
    return any(sheet.get("cells") for sheet in document.get("sheets") or [])


async def extract_office(kind: str, path: Path) -> OfficeExtraction:
    """Validate the package, then extract text inside the shared bounded worker."""
    if kind not in SUPPORTED:
        raise AppError("MEDIA_INVALID", "This document kind has no reader.", 422)
    size = path.stat().st_size
    if size > limits.MAX_INPUT_BYTES:
        return _failed(kind, {"size_bytes": size, "limit_bytes": limits.MAX_INPUT_BYTES},
                       reason="input_too_large")
    try:
        library.validate_ooxml(path.read_bytes(), SUPPORTED[kind])
    except AppError as error:
        return _failed(kind, {"package": error.code}, reason=f"package_{error.code.lower()}")
    outcome = await sandbox.run_json_worker(WORKER, {
        "kind": kind,
        "path": str(path),
        "max_blocks": limits.OFFICE_MAX_BLOCKS,
        "max_slides": limits.OFFICE_MAX_SLIDES,
        "max_shapes": limits.OFFICE_MAX_SHAPES,
        "max_sheets": limits.OFFICE_MAX_SHEETS,
        "max_rows": limits.OFFICE_MAX_ROWS,
        "max_cells": limits.OFFICE_MAX_CELLS,
        "max_block_chars": limits.OFFICE_MAX_BLOCK_CHARS,
        "max_total_chars": limits.OFFICE_MAX_TOTAL_CHARS,
        "max_image_bytes": limits.DOCX_MAX_IMAGE_BYTES,
        "max_total_image_bytes": limits.DOCX_MAX_TOTAL_IMAGE_BYTES,
        "max_images": limits.DOCX_MAX_IMAGES,
        "max_image_pixels": limits.DOCX_MAX_IMAGE_PIXELS,
        "max_output_bytes": limits.MAX_OUTPUT_BYTES,
    })
    diagnostics = dict(outcome.diagnostics)
    diagnostics.update({"duration_ms": outcome.duration_ms, "peak_memory_mb": outcome.peak_memory_mb,
                        "exit_code": outcome.exit_code})
    if not outcome.ok or outcome.payload is None or not outcome.limits_verified:
        reason = diagnostics.get("error", "reader_failed")
        if not outcome.limits_verified:
            reason = "resource_control_unavailable"
        return _failed(kind, diagnostics, reason=str(reason))
    payload = outcome.payload
    if isinstance(payload.get("error"), dict):
        diagnostics.update(payload["error"])
        return _failed(kind, diagnostics,
                       reason=str(payload["error"].get("type") or "reader_failed"))
    body = payload.get("document") if isinstance(payload.get("document"), dict) else {}
    name, version = _parser(kind)
    observed = str(body.get("version") or "")
    if observed and observed != version:
        diagnostics["parser_version_observed"] = observed
    if body.get("diagnostics"):
        diagnostics.update(body["diagnostics"])
    document = {
        "kind": kind,
        "extractor": {"name": name, "version": version},
        **{key: value for key, value in body.items()
           if key in {"blocks", "slides", "sheets", "counts", "reader_structure_version", "assets"}},
        "counts": body.get("counts") or {},
        "diagnostics": diagnostics,
    }
    if not _has_text(kind, document):
        document["diagnostics"] = {**diagnostics, "reason": "no_text"}
        return OfficeExtraction(document=document, status="partial", diagnostics=document["diagnostics"])
    limited = bool(diagnostics.get("truncated") or diagnostics.get("reader_omissions")) or any(
        sheet.get("truncated") for sheet in document.get("sheets") or []
    )
    return OfficeExtraction(document=document, status="partial" if limited else "ready",
                            diagnostics=document["diagnostics"])
