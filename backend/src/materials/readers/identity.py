"""Pinned reader identities recorded on every parse result (03-B, 03-C)."""

from __future__ import annotations

# media_kind -> (parser_name, pinned parser version)
PARSERS = {
    "pdf": ("pypdf", "6.4.2"),
    "docx": ("python-docx", "1.2.0"),
    "pptx": ("python-pptx", "1.0.2"),
    "xlsx": ("openpyxl", "3.1.5"),
}
FALLBACK = ("local-material-reader", "1")


def parser_identity(media_kind: str | None) -> tuple[str, str]:
    """Name and version frozen into the parse Run before any work starts."""
    return PARSERS.get(media_kind or "", FALLBACK)
