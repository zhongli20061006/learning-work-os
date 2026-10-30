"""Material-specific lifecycle preview and integrity checks for B2."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from sqlalchemy import select

from src.errors import AppError
from src.lifecycle.dto import dependency_digest
from src.materials.library import safe_original_path
from src.models import (
    ContentLifecycle,
    ExecutionRun,
    LearningNode,
    LearningNodeMaterial,
    MaterialParseResult,
    Project,
    Space,
    SpaceMaterial,
)


async def material_lifecycle_payload(session, material, document, *, operation: str, data_dir: Path) -> dict[str, Any]:
    if operation not in {"delete", "restore"}:
        raise AppError("INPUT_INVALID", "Operation must be delete or restore.", 422)
    lifecycle = await session.scalar(select(ContentLifecycle).where(
        ContentLifecycle.kind == "material", ContentLifecycle.content_id == material.id,
    ))
    project = await session.get(Project, material.project_id)
    spaces = list(await session.scalars(
        select(Space).join(SpaceMaterial, SpaceMaterial.space_id == Space.id).where(
            SpaceMaterial.material_id == material.id,
        ).order_by(Space.created_at, Space.id)
    ))
    files = []
    manifest = material.manifest if isinstance(material.manifest, dict) else {}
    for relative in sorted(manifest):
        target = (safe_original_path(data_dir, document)
                  if document.source_kind == "uploaded_file"
                  else safe_original_path(data_dir, document, relative))
        exists = target.is_file()
        digest = hashlib.sha256(target.read_bytes()).hexdigest() if exists else None
        expected = manifest[relative].get("sha256") if isinstance(manifest[relative], dict) else None
        files.append({
            "relative_path": relative,
            "expected_sha256": expected,
            "observed_sha256": digest,
            "exists": exists,
            "matches": bool(exists and digest == expected),
        })
    result_rows = list(await session.scalars(
        select(MaterialParseResult).where(MaterialParseResult.material_id == material.id)
        .order_by(MaterialParseResult.created_at, MaterialParseResult.id)
    ))
    results = []
    material_root = (data_dir / "materials" / material.id).resolve()
    for result in result_rows:
        exists = False
        observed = None
        matches = result.result_sha256 is None
        if result.result_relpath:
            target = (material_root / result.result_relpath).resolve()
            if target.is_relative_to(material_root) and target.is_file():
                exists = True
                observed = hashlib.sha256(target.read_bytes()).hexdigest()
                matches = observed == result.result_sha256
        results.append({
            "result_id": result.id,
            "status": result.status,
            "exists": exists,
            "expected_sha256": result.result_sha256,
            "observed_sha256": observed,
            "matches": matches,
        })
    links = []
    for link in await session.scalars(
        select(LearningNodeMaterial).where(LearningNodeMaterial.material_id == material.id)
        .order_by(LearningNodeMaterial.created_at, LearningNodeMaterial.id)
    ):
        node = await session.get(LearningNode, link.node_id)
        links.append({"link_id": link.id, "node_id": link.node_id,
                      "node_project_id": node.project_id if node else None,
                      "created_in_space_id": link.created_in_space_id, "revision": link.revision})
    active_runs = []
    for result in result_rows:
        if not result.source_run_id:
            continue
        run = await session.get(ExecutionRun, result.source_run_id)
        if run and run.status in {"queued", "running", "awaiting_approval", "awaiting_review"}:
            active_runs.append({"run_id": run.id, "kind": run.kind, "status": run.status})
    blockers = []
    if not files or not all(item["matches"] for item in files):
        blockers.append({"code": "ORIGINAL_INTEGRITY_FAILED", "message": "Original file bytes do not match the uploaded manifest."})
    if any(not item["matches"] for item in results):
        blockers.append({"code": "PARSE_RESULT_INTEGRITY_FAILED", "message": "An immutable parse result differs from its recorded digest."})
    if active_runs:
        blockers.append({"code": "MATERIAL_PARSE_ACTIVE", "message": "Wait for the active parse Run to stop before changing material lifecycle."})
    reading_spaces = [space for space in spaces if "reading" in (space.capabilities or [])
                      and space.status == "active" and (space.lifecycle_state or "active") == "active"]
    if operation == "restore":
        if project is None or project.status != "active" or (project.lifecycle_state or "active") != "active":
            blockers.append({"code": "PARENT_PROJECT_INACTIVE", "message": "Restore the parent Project before this material."})
        if not reading_spaces:
            blockers.append({"code": "READING_CONTEXT_MISSING", "message": "No active reading Space remains for this material."})
    payload = {
        "material_id": material.id,
        "operation": operation,
        "lifecycle": {"state": lifecycle.state if lifecycle else "active",
                      "revision": lifecycle.revision if lifecycle else 1},
        "source_sha256": document.source_sha256,
        "media_kind": document.media_kind,
        "files": files,
        "parse_results": results,
        "node_links": links,
        "active_runs": active_runs,
        "parent": {
            "project": {"id": project.id, "status": project.status,
                        "lifecycle_state": project.lifecycle_state} if project else None,
            "reading_spaces": [{"id": space.id, "status": space.status,
                                "lifecycle_state": space.lifecycle_state} for space in reading_spaces],
        },
        "blockers": blockers,
    }
    payload["dependency_digest"] = dependency_digest(payload)
    return payload


async def require_restore_ready(session, material, document, *, data_dir: Path, expected_digest: str) -> dict:
    payload = await material_lifecycle_payload(session, material, document, operation="restore", data_dir=data_dir)
    if payload["dependency_digest"] != expected_digest:
        raise AppError("PREVIEW_STALE", "Restore preview is stale; reload the material impact.", 409)
    if payload["blockers"]:
        raise AppError("CONTENT_RESTORE_BLOCKED", payload["blockers"][0]["message"], 409)
    return payload
