"""Read-only file observations used by lifecycle previews."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from src.materials.service import safe_child, safe_root


def material_file_observations(material) -> list[dict[str, Any]]:
    raw_root = Path(material.snapshot_path)
    manifest = material.manifest if isinstance(material.manifest, dict) else {}
    observations: list[dict[str, Any]] = []
    if raw_root.is_file() and not raw_root.is_symlink():
        material_root = raw_root.parents[1]
        relative = next(iter(sorted(manifest)), "")
        value = manifest.get(relative) if isinstance(manifest, dict) else None
        digest = hashlib.sha256(raw_root.read_bytes()).hexdigest()
        observations.append({
            "owner_kind": "material",
            "owner_id": material.id,
            "safe_path": relative,
            "sha256": digest,
            "manifest_sha256": value.get("sha256") if isinstance(value, dict) else None,
            "exists": True,
            "source": "material_uploaded_file",
        })
    else:
        root = safe_root(material.snapshot_path)
        material_root = root.parent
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
    results_root = material_root / "results"
    if results_root.is_dir() and not results_root.is_symlink():
        for target in sorted(results_root.glob("*.json")):
            if not target.is_file() or target.is_symlink():
                continue
            observations.append({
                "owner_kind": "material_result",
                "owner_id": material.id,
                "safe_path": f"results/{target.name}",
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                "manifest_sha256": None,
                "exists": True,
                "source": "material_parse_result",
            })
    images_root = material_root / "page_images"
    if images_root.is_dir() and not images_root.is_symlink():
        for target in sorted(images_root.iterdir()):
            if not target.is_file() or target.is_symlink():
                continue
            observations.append({
                "owner_kind": "material_page_image",
                "owner_id": material.id,
                "safe_path": f"page_images/{target.name}",
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                "manifest_sha256": None,
                "exists": True,
                "source": "material_page_image",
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
