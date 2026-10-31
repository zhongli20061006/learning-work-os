"""Standalone PDF text worker. One argv request in, one bounded JSON result out.

This module never imports application code: it runs in a short-lived child interpreter
inside a Windows Job Object, so only the pinned third-party reader is reachable.
"""

from __future__ import annotations

import json
import sys


def _bounded(value: str, limit: int) -> tuple[str, bool]:
    if len(value) <= limit:
        return value, False
    return value[:limit], True


def _content_stream_bytes(page) -> int:
    total = 0
    try:
        contents = page.get_contents()
    except Exception:
        return 0
    if contents is None:
        return 0
    try:
        total += len(contents.get_data())
    except Exception:
        for item in contents:
            try:
                total += len(item.get_data())
            except Exception:
                continue
    return total


def extract(request: dict) -> dict:
    import pypdf
    from pypdf import PdfReader

    path = request["path"]
    max_pages = int(request["max_pages"])
    max_page_chars = int(request["max_page_chars"])
    max_total_chars = int(request["max_total_chars"])
    content_budget = int(request["content_stream_bytes"])

    reader = PdfReader(path, strict=False)
    payload: dict = {
        "version": str(pypdf.__version__),
        "encrypted": bool(reader.is_encrypted),
        "page_count": 0,
        "pages": [],
        "labels_available": False,
        "content_stream_bytes": 0,
        "diagnostics": {},
    }
    if reader.is_encrypted:
        try:
            opened = reader.decrypt("")
        except Exception:
            opened = 0
        if not opened:
            payload["diagnostics"] = {"reason": "encrypted", "detail": "The PDF requires a password."}
            return payload

    labels: list[str] | None = None
    try:
        labels = [str(item) for item in reader.page_labels]
        payload["labels_available"] = True
    except Exception:
        payload["diagnostics"]["labels"] = "page_labels_unavailable"

    page_count = len(reader.pages)
    payload["page_count"] = page_count
    remaining = max_total_chars
    stream_total = 0
    truncated_pages = 0
    for index in range(min(page_count, max_pages)):
        entry: dict = {"page": index + 1, "status": "text", "chars": 0}
        if labels is not None and index < len(labels) and labels[index]:
            entry["label"] = labels[index]
        try:
            page = reader.pages[index]
            stream_total += _content_stream_bytes(page)
            if stream_total > content_budget:
                entry.update(status="limited", reason="content_stream_budget_exceeded")
                payload["pages"].append(entry)
                payload["diagnostics"]["content_stream_stopped_at_page"] = index + 1
                break
            text = page.extract_text() or ""
        except Exception as exc:  # damaged or unsupported page content
            entry.update(status="failed", reason=type(exc).__name__)
            payload["pages"].append(entry)
            continue
        text, page_cut = _bounded(text, max_page_chars)
        text, total_cut = _bounded(text, max(0, remaining))
        remaining -= len(text)
        if page_cut or total_cut:
            truncated_pages += 1
            entry["truncated"] = True
        entry["chars"] = len(text)
        entry["text"] = text
        if not text.strip():
            entry["status"] = "no_text"
        payload["pages"].append(entry)
        if remaining <= 0:
            payload["diagnostics"]["text_budget_stopped_at_page"] = index + 1
            break
    payload["content_stream_bytes"] = stream_total
    if truncated_pages:
        payload["diagnostics"]["truncated_pages"] = truncated_pages
    if page_count > max_pages:
        payload["diagnostics"]["page_limit"] = max_pages
    return payload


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
