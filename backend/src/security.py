"""Small, conservative redaction helpers for persisted diagnostics."""

import re
from typing import Any

REDACTED = "[REDACTED]"
SECRET_KEY = re.compile(
    r"^(?:api[_-]?key|password|secret|access[_-]?token|auth[_-]?token|authorization|cookie|bearer)$",
    re.IGNORECASE,
)
SECRET_ASSIGNMENT = re.compile(
    r"(?i)((?:api[_-]?key|password|secret|(?:access|auth)[_-]?token|authorization|bearer)"
    r"['\"]?\s*[:=]\s*)"
    r"(?:\[REDACTED\]|\"(?:\\.|[^\"\\\r\n])*\"|'(?:\\.|[^'\\\r\n])*'|"
    r"(?:bearer|basic)\s+[^\s,;}\]\r\n]+|[^\s,;}\]\r\n]+)"
)
SECRET_VALUE = re.compile(
    r"(?i)((?:authorization['\"]?\s*[:=]\s*['\"]?(?:bearer|basic)\s+)[A-Za-z0-9/+_=.-]+|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bAKIA[0-9A-Z]{16}\b|"
    r"\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,})\b|"
    r"(?:api[_-]?key|password|secret|(?:access|auth)[_-]?token|authorization|bearer)"
    r"['\"]?\s*[:=]\s*['\"]?[A-Za-z0-9/+_=.-]{12,})"
)
DATA_URL_BASE64 = re.compile(
    r"data:[a-zA-Z0-9.+-]+/[a-zA-Z0-9.+-]+(?:;[a-zA-Z0-9.=+-]+)*;base64,[A-Za-z0-9+/=\s]{32,}",
    re.IGNORECASE,
)


def redact_text(value: str) -> str:
    value = DATA_URL_BASE64.sub("[REDACTED_DATA_URL]", value)
    value = SECRET_ASSIGNMENT.sub(REDACTED, value)
    return SECRET_VALUE.sub(REDACTED, value)


def redact_secrets(value: Any, *, _depth: int = 0) -> Any:
    """Return JSON-compatible data with obvious credentials removed."""
    if _depth > 12:
        return REDACTED
    if isinstance(value, dict):
        return {
            str(key): REDACTED if SECRET_KEY.fullmatch(str(key)) else redact_secrets(child, _depth=_depth + 1)
            for key, child in value.items()
        }
    if isinstance(value, list):
        return [redact_secrets(child, _depth=_depth + 1) for child in value]
    if isinstance(value, tuple):
        return [redact_secrets(child, _depth=_depth + 1) for child in value]
    if isinstance(value, str):
        return redact_text(value)
    return value
