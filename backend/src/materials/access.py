"""Explicit B2 DTOs and reading/node authorization helpers."""

from __future__ import annotations

from sqlalchemy import select

from src.content_sharing import require_owned_project, require_owned_space
from src.errors import AppError
from src.identity.service import ensure_identity
from src.lifecycle.access import require_content_access
from src.materials.library import UPLOAD_PREFIX, is_uploaded, uploaded_material_id
from src.models import (
    GraphVersionNode,
    LearningGraph,
    LearningGraphVersion,
    LearningNode,
    LocalUser,
    MaterialDocument,
    Project,
    Space,
    SpaceMaterial,
)
from src.serialization import serialize


def document_value(document) -> dict:
    return {
        "material_id": document.material_id,
        "source_kind": document.source_kind,
        "media_kind": document.media_kind,
        "source_sha256": document.source_sha256,
        "size_bytes": document.size_bytes,
        "mime_type": document.mime_type,
        "parse_status": document.parse_status,
        "current_parse_result_id": document.current_parse_result_id,
        "revision": document.revision,
        "created_at": document.created_at,
        "updated_at": document.updated_at,
    }


def parse_result_value(result) -> dict:
    diagnostics = result.diagnostics if isinstance(result.diagnostics, dict) else {}
    return {
        "id": result.id,
        "material_id": result.material_id,
        "source_sha256": result.source_sha256,
        "parser_name": result.parser_name,
        "parser_version": result.parser_version,
        "schema_version": result.schema_version,
        "result_sha256": result.result_sha256,
        "status": result.status,
        "diagnostics": diagnostics,
        "source_run_id": result.source_run_id,
        "created_at": result.created_at,
        "updated_at": result.updated_at,
    }


def material_file_values(material) -> list[dict]:
    manifest = material.manifest if isinstance(material.manifest, dict) else {}
    values = []
    for path in sorted(manifest):
        entry = manifest[path]
        if not isinstance(entry, dict):
            continue
        values.append({
            "path": path,
            "sha256": entry.get("sha256"),
            "size_bytes": entry.get("size"),
            "media_kind": entry.get("media_kind") or "text",
            "mime_type": entry.get("mime_type") or "text/plain",
            "language": entry.get("language"),
            "line_count": entry.get("line_count"),
        })
    return values


def material_value(material, document=None, *, link_count: int | None = None) -> dict:
    """Uploaded material never leaks host paths or mutable snapshot internals."""
    if is_uploaded(material):
        value = {
            "id": material.id,
            "project_id": material.project_id,
            "title": material.title,
            "uploaded": True,
            "document": document_value(document) if document else None,
            "files": material_file_values(material),
            "skipped": (material.analysis or {}).get("skipped", []) if isinstance(material.analysis, dict) else [],
            "created_at": material.created_at,
            "updated_at": material.updated_at,
        }
        if link_count is not None:
            value["node_link_count"] = link_count
        return value
    value = serialize(material)
    value["uploaded"] = False
    if link_count is not None:
        value["node_link_count"] = link_count
    return value


async def material_values(session, materials) -> list[dict]:
    values = []
    for material in materials:
        document = await session.get(MaterialDocument, material.id) if is_uploaded(material) else None
        values.append(material_value(material, document))
    return values


async def require_document(session, material) -> MaterialDocument:
    if not is_uploaded(material):
        raise AppError("MATERIAL_NOT_UPLOADED", "This material uses the legacy snapshot contract.", 409)
    document = await session.get(MaterialDocument, material.id)
    if document is None:
        raise AppError("MATERIAL_DOCUMENT_MISSING", "Uploaded material metadata is incomplete.", 404)
    return document


async def require_reading_space(session, material, *, space_id: str | None = None) -> Space:
    if space_id:
        space = await require_owned_space(session, space_id, active=True)
        if space.project_id != material.project_id or "reading" not in (space.capabilities or []):
            raise AppError("CONTEXT_UNAVAILABLE", "Choose an active reading Space in this project.", 409)
        linked = await session.scalar(select(SpaceMaterial.id).where(
            SpaceMaterial.space_id == space.id, SpaceMaterial.material_id == material.id,
        ))
        if not linked:
            raise AppError("CONTEXT_UNAVAILABLE", "Material is not in this reading Space.", 409)
        return space
    spaces = list(await session.scalars(
        select(Space).join(SpaceMaterial, SpaceMaterial.space_id == Space.id).where(
            SpaceMaterial.material_id == material.id,
        ).order_by(Space.created_at, Space.id)
    ))
    for space in spaces:
        if space.project_id != material.project_id or space.status != "active":
            continue
        if (space.lifecycle_state or "active") != "active" or "reading" not in (space.capabilities or []):
            continue
        return space
    raise AppError(
        "CONTEXT_UNAVAILABLE",
        "No active reading Space currently grants access to this material.",
        409,
    )


async def require_uploaded_read(session, material, *, space_id: str | None = None):
    if not is_uploaded(material):
        raise AppError("MATERIAL_NOT_UPLOADED", "This material uses the legacy snapshot contract.", 409)
    # The explicit and implied Space routes share this gate, so an omitted space_id
    # can never reach a wider Project, Space, reading or lifecycle state.
    await require_owned_project(session, material.project_id, active=True)
    await require_content_access(session, "material", material, action="read")
    space = await require_reading_space(session, material, space_id=space_id)
    document = await require_document(session, material)
    return document, space


async def require_node_reading_member(session, node: LearningNode):
    user, workspace = await ensure_identity(session)
    project = await session.scalar(select(Project).where(
        Project.id == node.project_id, Project.workspace_id == workspace.id,
    ))
    if project is None or project.status != "active" or (project.lifecycle_state or "active") != "active":
        raise AppError("NOT_FOUND", "Learning node was not found.", 404)
    graph = await session.get(LearningGraph, node.graph_id)
    if graph is None or graph.workspace_id != workspace.id or not graph.space_id:
        raise AppError("NOT_FOUND", "Learning node was not found.", 404)
    space = await require_owned_space(session, graph.space_id, active=True)
    if space.project_id != node.project_id or "reading" not in (space.capabilities or []):
        raise AppError("CONTEXT_UNAVAILABLE", "Node materials require an active reading Space.", 409)
    if not graph.active_version_id:
        raise AppError("CONTEXT_UNAVAILABLE", "The learning map has no active confirmed version.", 409)
    version = await session.get(LearningGraphVersion, graph.active_version_id)
    if not version or version.graph_id != graph.id or version.status != "confirmed":
        raise AppError("CONTEXT_UNAVAILABLE", "The active learning version is unavailable.", 409)
    member = await session.scalar(select(GraphVersionNode).where(
        GraphVersionNode.graph_version_id == version.id,
        GraphVersionNode.node_id == node.id,
    ))
    if not member:
        raise AppError("CONTEXT_UNAVAILABLE", "Node is not a member of the active learning version.", 409)
    return user, space, version, member


async def require_node_material_reference(session, material, space: Space):
    await require_owned_project(session, material.project_id)
    if material.project_id != space.project_id:
        raise AppError("CONTEXT_UNAVAILABLE", "Material belongs to another project.", 404)
    await require_content_access(session, "material", material, action="reference")
    link = await session.scalar(select(SpaceMaterial.id).where(
        SpaceMaterial.space_id == space.id, SpaceMaterial.material_id == material.id,
    ))
    if not link:
        raise AppError("CONTEXT_UNAVAILABLE", "Material is not available in this reading Space.", 409)


def upload_marker(material_id: str) -> str:
    return UPLOAD_PREFIX + material_id


def uploaded_id(material) -> str | None:
    return uploaded_material_id(material)


async def parse_result_entries(session, material, result) -> list[dict]:
    # Result bodies are intentionally fetched from the immutable local file by the router,
    # not from mutable diagnostics. This helper only proves the row belongs to the material.
    if result.material_id != material.id:
        raise AppError("NOT_FOUND", "Parse result was not found.", 404)
    return []


async def local_user_id(session) -> str | None:
    user = await session.scalar(select(LocalUser).limit(1))
    return user.id if user else None
