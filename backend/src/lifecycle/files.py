"""Read-only file observations used by lifecycle previews."""

from __future__ import annotations

import hashlib
from typing import Any

from src.materials.service import safe_child, safe_root


def material_file_observations(material) -> list[dict[str, Any]]:
    root = safe_root(material.snapshot_path)
    observations: list[dict[str, Any]] = []
    manifest = material.manifest if isinstance(material.manifest, dict) else {}
    for relative in sorted(manifest):
        target = safe_child(root, relative, allow_missing=True)
        exists = target.is_file()
        digest = None
        if exists:
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
        observations.append({
            "owner_kind": "material",
            "owner_id": material.id,
            "safe_path": relative,
            "sha256": digest,
            "manifest_sha256": manifest[relative].get("sha256") if isinstance(manifest[relative], dict) else None,
            "exists": exists,
            "source": "material_snapshot",
        })
    return observations


def path_observation(owner_kind: str, owner_id: str, raw_path: str | None, source: str) -> dict[str, Any] | None:
    if not raw_path:
        return None
    path = safe_root(raw_path)
    exists = path.exists()
    digest = None
    if path.is_file():
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {
        "owner_kind": owner_kind,
        "owner_id": owner_id,
        "safe_path": str(path),
        "sha256": digest,
        "exists": exists,
        "source": source,
    }
