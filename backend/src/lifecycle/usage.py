"""Explicit UsageRecord observations; no FK or payload inference."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def usage_value(record) -> dict[str, Any]:
    price = record.price_snapshot if isinstance(record.price_snapshot, dict) else {}
    price_bytes = json.dumps(price, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "request_id": record.request_id,
        "project_id": record.project_id,
        "run_id": record.run_id,
        "status": record.status,
        "input_tokens": record.input_tokens,
        "cached_tokens": record.cached_tokens,
        "output_tokens": record.output_tokens,
        "reserved_tokens": record.reserved_tokens,
        "cost": record.cost,
        "price_snapshot_hash": hashlib.sha256(price_bytes).hexdigest(),
    }
