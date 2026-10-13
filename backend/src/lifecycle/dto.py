"""Stable DTO helpers for lifecycle previews.

The digest intentionally excludes diagnostics such as generated timestamps. It
is a fingerprint of observed dependencies, not an authorization token.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any

_LIST_KEYS = (
    ("kind", "id"),
    ("from_kind", "from_id", "relation", "to_kind", "to_id"),
    ("owner_kind", "owner_id", "safe_path"),
    ("run_id",),
    ("request_id",),
    ("code", "kind", "id"),
)


def _canonical(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _canonical(item) for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        values = [_canonical(item) for item in value]
        if not values or not all(isinstance(item, Mapping) for item in values):
            return values
        for keys in _LIST_KEYS:
            if all(all(key in item for key in keys) for item in values):
                return sorted(values, key=lambda item: tuple(str(item[key]) for key in keys))
        return sorted(values, key=lambda item: json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return value


def canonical_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return a recursively sorted, JSON-safe copy of a preview payload."""

    result = _canonical(payload)
    if not isinstance(result, dict):
        raise TypeError("Lifecycle payload must be a mapping")
    return result


def dependency_digest(payload: Mapping[str, Any]) -> str:
    """Hash only stable lifecycle observations in a canonical representation."""

    canonical = canonical_payload(payload)
    encoded = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
