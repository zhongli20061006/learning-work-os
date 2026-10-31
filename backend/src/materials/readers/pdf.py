"""PDF extraction through the bounded reader sandbox (03-B)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from src.materials.readers import identity, limits, sandbox

WORKER = Path(__file__).with_name("pdf_worker.py")
PARSER_NAME, PARSER_VERSION = identity.PARSERS["pdf"]


@dataclass
class PdfExtraction:
    document: dict = field(default_factory=dict)
    status: str = "unsupported"
    diagnostics: dict = field(default_factory=dict)


def _status(pages: list[dict], diagnostics: dict, *, failed: bool, page_count: int | None = None) -> str:
    if failed or not pages:
        return "unsupported"
    if (any(page.get("status") != "text" or page.get("truncated") for page in pages)
            or (page_count is not None and len(pages) < page_count)
            or any(diagnostics.get(key) for key in (
                "truncated_pages", "page_limit", "text_budget_stopped_at_page", "content_stream_stopped_at_page",
            ))):
        return "partial"
    return "ready"


def _failed(document: dict | None = None, diagnostics: dict | None = None) -> PdfExtraction:
    block = {
        "kind": "pdf",
        "page_count": 0,
        "encrypted": False,
        "extractor": {"name": PARSER_NAME, "version": PARSER_VERSION},
        "pages": [],
        "content_stream_bytes": 0,
        "diagnostics": diagnostics or {},
    }
    if document:
        block.update(document)
    return PdfExtraction(status="unsupported", document=block, diagnostics=diagnostics or {})


async def extract_pdf(path: Path) -> PdfExtraction:
    """Extract per-page text inside the bounded worker; never parse in-process."""
    size = path.stat().st_size
    if size > limits.MAX_INPUT_BYTES:
        return _failed(diagnostics={"reason": "input_too_large", "size_bytes": size,
                                    "limit_bytes": limits.MAX_INPUT_BYTES})
    outcome = await sandbox.run_json_worker(WORKER, {
        "path": str(path),
        "max_pages": limits.PDF_MAX_PAGES,
        "max_page_chars": limits.PDF_MAX_PAGE_CHARS,
        "max_total_chars": limits.PDF_MAX_TOTAL_CHARS,
        "content_stream_bytes": limits.PDF_CONTENT_STREAM_BYTES,
    })
    diagnostics = dict(outcome.diagnostics)
    diagnostics.update({"duration_ms": outcome.duration_ms, "peak_memory_mb": outcome.peak_memory_mb,
                        "exit_code": outcome.exit_code})
    if not outcome.ok or outcome.payload is None or not outcome.limits_verified:
        diagnostics["reason"] = diagnostics.get("error", "reader_failed")
        if not outcome.limits_verified:
            diagnostics["reason"] = "resource_control_unavailable"
        return _failed(diagnostics=diagnostics)
    payload = outcome.payload
    if isinstance(payload.get("error"), dict):
        diagnostics.update(payload["error"])
        diagnostics["reason"] = str(payload["error"].get("type") or "reader_failed")
        return _failed(diagnostics=diagnostics)
    pages = [page for page in payload.get("pages") or [] if isinstance(page, dict)]
    if payload.get("diagnostics"):
        diagnostics.update(payload["diagnostics"])
    observed = str(payload.get("version") or "")
    if observed and observed != PARSER_VERSION:
        diagnostics["parser_version_observed"] = observed
    status = _status(pages, diagnostics, failed=payload.get("encrypted") and not pages,
                     page_count=int(payload.get("page_count") or 0))
    document = {
        "kind": "pdf",
        "page_count": int(payload.get("page_count") or 0),
        "encrypted": bool(payload.get("encrypted")),
        "extractor": {"name": PARSER_NAME, "version": PARSER_VERSION},
        "pages": pages,
        "content_stream_bytes": int(payload.get("content_stream_bytes") or 0),
        "diagnostics": diagnostics,
    }
    return PdfExtraction(document=document, status=status, diagnostics=diagnostics)
