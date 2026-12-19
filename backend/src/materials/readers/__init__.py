"""Reader dispatch, bounded result bodies and parser identity for Phase 03.

One dispatch entry point owns which media kinds have a real reader, so the parse Run
handler never parses a document in-process and the frozen parser identity always
matches the code that will actually run.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from src.materials import library
from src.materials.readers import identity, limits
from src.materials.readers.office import OfficeExtraction, extract_office
from src.materials.readers.pdf import PdfExtraction, extract_pdf

SUPPORTED_MEDIA = frozenset(identity.PARSERS)


@dataclass
class ReaderExtraction:
    kind: str
    document: dict = field(default_factory=dict)
    status: str = "unsupported"
    diagnostics: dict = field(default_factory=dict)


def parser_identity(media_kind: str | None) -> tuple[str, str]:
    return identity.parser_identity(media_kind)


def supports(media_kind: str | None) -> bool:
    return (media_kind or "") in SUPPORTED_MEDIA


async def extract(media_kind: str, path: Path) -> ReaderExtraction:
    if media_kind == "pdf":
        result: PdfExtraction = await extract_pdf(path)
        return ReaderExtraction(kind="pdf", document=result.document, status=result.status,
                                diagnostics=result.diagnostics)
    if media_kind in {"docx", "pptx", "xlsx"}:
        office: OfficeExtraction = await extract_office(media_kind, path)
        return ReaderExtraction(kind=media_kind, document=office.document, status=office.status,
                                diagnostics=office.diagnostics)
    raise ValueError(f"no reader for media kind {media_kind!r}")


def _summary_counts(extraction: ReaderExtraction) -> dict:
    document = extraction.document
    counts = document.get("counts") if isinstance(document.get("counts"), dict) else {}
    return {
        "pages": int(document.get("page_count") or 0),
        "blocks": int(counts.get("blocks") or 0),
        "slides": int(counts.get("slides") or 0),
        "shapes": int(counts.get("shapes") or 0),
        "sheets": int(counts.get("sheets") or 0),
        "cells": int(counts.get("cells") or 0),
    }


def result_body(document, manifest: dict, skipped: list[dict] | None,
                extraction: ReaderExtraction) -> tuple[dict, str]:
    """Compose the immutable result body for a format reader inside schema_version 1."""
    body, _base_status = library.parse_manifest(document, manifest, skipped)
    entries = body.get("entries") or []
    for entry in entries:
        if isinstance(entry, dict) and entry.get("media_kind") == extraction.kind:
            entry.pop("reason", None)
            entry.update(status=extraction.status, method=extraction.kind)
            if extraction.kind == "pdf":
                entry["pages"] = int(extraction.document.get("page_count") or 0)
            else:
                entry.update(_summary_counts(extraction))
    total = len(entries)
    ready = sum(1 for entry in entries if entry.get("status") == "ready")
    partial = sum(1 for entry in entries if entry.get("status") == "partial")
    summary = {
        "total": total,
        "ready": ready,
        "partial": partial,
        "unsupported": total - ready - partial,
        "skipped": len(skipped or []),
    }
    summary.update(_summary_counts(extraction))
    body["summary"] = summary
    body["reader"] = {
        "name": identity.parser_identity(extraction.kind)[0],
        "version": identity.parser_identity(extraction.kind)[1],
        "limits": limits.DOCUMENT_LIMITS,
    }
    body["document"] = extraction.document
    return body, extraction.status
