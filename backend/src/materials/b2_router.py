"""B2 upload, library, immutable parse, original Range and C05 node-link APIs."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, Response
from pydantic import Field
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from src.content_sharing import require_owned_project, require_owned_space, retain_content
from src.database import write_transaction
from src.dependencies import SessionDep
from src.errors import AppError
from src.lifecycle.access import require_content_access, visible_content
from src.materials import access, library, readers
from src.materials.lifecycle import material_lifecycle_payload
from src.models import (
    ContentLifecycle,
    ExecutionRun,
    LearningNode,
    LearningNodeMaterial,
    Material,
    MaterialAssociation,
    MaterialDocument,
    MaterialParseResult,
    MaterialRequest,
    Space,
    SpaceMaterial,
    new_id,
)
from src.projects.service import InputModel, lock_project, require_entity
from src.serialization import serialize

router = APIRouter(tags=["materials"])
REQUEST_ID = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")


class ParseInput(InputModel):
    space_id: str | None = Field(default=None, min_length=1, max_length=36)
    request_id: str = REQUEST_ID


class NodeMaterialInput(InputModel):
    material_id: str = Field(min_length=1, max_length=36)
    request_id: str = REQUEST_ID
    expected_revision: int = Field(default=0, ge=0)


class NodeUnlinkInput(InputModel):
    request_id: str = REQUEST_ID
    expected_revision: int = Field(ge=1)


def _hash(payload: dict) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def bounded_request_body(request: Request, limit: int) -> None:
    """Count actual request bytes at the single ASGI read boundary.

    Starlette parses multipart data from ``Request.stream()``, which pulls every chunk
    from the receive callable, so counting here rejects an oversized body while it is
    being read and before the multipart parse completes. ``Content-Length`` is only an
    early rejection hint: a missing, chunked or understated length is still bounded by
    the bytes actually received.
    """
    dispatch = request._receive
    received = 0

    async def receive():
        nonlocal received
        message = await dispatch()
        if message.get("type") == "http.request":
            received += len(message.get("body") or b"")
            if received > limit:
                raise AppError("MATERIAL_TOO_LARGE", "HTTP upload exceeds 30 MiB.", 413)
        return message

    request._receive = receive


def receipt_value(row: MaterialRequest) -> dict:
    return {
        "id": row.id,
        "space_id": row.space_id,
        "operation": row.operation,
        "request_id": row.request_id,
        "result_refs": row.result_refs,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


async def find_receipt(session, space_id: str, operation: str, request_id: str) -> MaterialRequest | None:
    return await session.scalar(select(MaterialRequest).where(
        MaterialRequest.space_id == space_id,
        MaterialRequest.operation == operation,
        MaterialRequest.request_id == request_id,
    ))


async def find_material_parse_receipt(session, material, request_id: str) -> MaterialRequest | None:
    """Find the parse receipt of this material when the Space was not stated.

    Only a receipt whose own result belongs to this material and request_id counts, so
    an implied Space cannot reach another material's receipt.
    """
    rows = list(await session.scalars(
        select(MaterialRequest).join(Space, Space.id == MaterialRequest.space_id).where(
            Space.project_id == material.project_id,
            MaterialRequest.operation == "parse",
            MaterialRequest.request_id == request_id,
        )
    ))
    matches: list[MaterialRequest] = []
    for row in rows:
        refs = row.result_refs if isinstance(row.result_refs, dict) else {}
        result = await session.get(MaterialParseResult, refs.get("result_id"))
        if result is not None and result.material_id == material.id:
            matches.append(row)
    return matches[0] if len(matches) == 1 else None


async def node_material_collection_revision(session, node_id: str, space_id: str) -> int:
    revisions = [int(value or 0) for value in await session.scalars(
        select(LearningNodeMaterial.revision).where(LearningNodeMaterial.node_id == node_id)
    )]
    receipts = list(await session.scalars(select(MaterialRequest).where(
        MaterialRequest.space_id == space_id,
        MaterialRequest.operation.in_(["link", "unlink"]),
    )))
    for receipt in receipts:
        refs = receipt.result_refs if isinstance(receipt.result_refs, dict) else {}
        if refs.get("node_id") == node_id and isinstance(refs.get("collection_revision"), int):
            revisions.append(refs["collection_revision"])
    return max(revisions or [0])


async def uploaded_response(session, material, document, *, replayed: bool) -> dict:
    return {
        "material": access.material_value(material, document),
        "document": access.document_value(document),
        "replayed": replayed,
    }


@router.post("/spaces/{space_id}/materials/uploads", status_code=201,
             summary="Upload one file or directory into a reading Space")
async def upload_material(space_id: str, request: Request, session: SessionDep) -> dict:
    space = await require_owned_space(session, space_id, active=True)
    if "reading" not in (space.capabilities or []):
        raise AppError("READING_REQUIRED", "Uploads require a Space with reading capability.", 409)
    # End the pre-upload read transaction before streaming the multipart body so
    # the commit phase can open a fresh BEGIN IMMEDIATE write transaction.
    await session.rollback()
    content_length = request.headers.get("content-length")
    declared = content_length.strip() if content_length else ""
    if declared.isdigit() and int(declared) > library.MAX_HTTP_BYTES:
        raise AppError("MATERIAL_TOO_LARGE", "HTTP upload exceeds 30 MiB.", 413)
    bounded_request_body(request, library.MAX_HTTP_BYTES)
    data_dir = Path(request.app.state.settings.data_dir)
    upload_root = data_dir / "control" / "uploads"
    await run_in_threadpool(upload_root.mkdir, parents=True, exist_ok=True)
    staging_root = Path(tempfile.mkdtemp(prefix="b2-upload-", dir=str(upload_root)))
    try:
        try:
            async with request.form(max_files=library.MAX_DIRECTORY_FILES + 1, max_fields=8,
                                    max_part_size=library.MAX_OFFICE_BYTES) as form:
                uploads = form.getlist("files")
                kind = str(form.get("kind") or "")
                request_id = str(form.get("request_id") or "")
                name = str(form.get("name") or "").strip() or None
                raw_paths = str(form.get("paths") or "[]")
                try:
                    paths = json.loads(raw_paths)
                except ValueError as exc:
                    raise AppError("INPUT_INVALID", "Upload paths must be valid JSON.", 422) from exc
                if not isinstance(paths, list) or not all(isinstance(item, str) for item in paths):
                    raise AppError("INPUT_INVALID", "Upload paths must be a JSON string array.", 422)
                if kind not in {"file", "directory"} or not request_id or not uploads:
                    raise AppError("INPUT_INVALID", "kind, request_id and files are required.", 422)
                if len(uploads) > library.MAX_DIRECTORY_FILES:
                    raise AppError("MATERIAL_TOO_LARGE", "Directory exceeds the 2,000 file limit.", 413)
                if len(paths) not in {0, len(uploads)}:
                    raise AppError("INPUT_INVALID", "Each uploaded file needs exactly one relative path.", 422)
                staged: list[tuple[str, Path, str]] = []
                observed = 0
                for index, upload in enumerate(uploads):
                    original_name = Path((upload.filename or "upload").replace("\\", "/")).name
                    raw_path = paths[index] if paths else original_name
                    target = staging_root / f"{index:05d}.bin"
                    size = 0
                    with target.open("wb") as handle:
                        while chunk := await upload.read(1024 * 1024):
                            size += len(chunk)
                            observed += len(chunk)
                            if observed > library.MAX_HTTP_BYTES or size > library.MAX_OFFICE_BYTES:
                                raise AppError("MATERIAL_TOO_LARGE", "Upload exceeds the configured streaming limit.", 413)
                            handle.write(chunk)
                    if size == 0:
                        raise AppError("INPUT_INVALID", "Empty files are not accepted.", 422)
                    staged.append((raw_path, target, original_name))
        except AppError:
            raise
        except Exception as exc:
            raise AppError("UPLOAD_MALFORMED", "Multipart upload could not be parsed safely.", 422) from exc
        plan = await run_in_threadpool(library.prepare_upload, staged=staged, kind=kind, title=name)
        material_root: Path | None = None
        try:
            async with write_transaction(session):
                space = await require_owned_space(session, space_id, active=True)
                if "reading" not in (space.capabilities or []):
                    raise AppError("READING_REQUIRED", "Uploads require a Space with reading capability.", 409)
                existing = await find_receipt(session, space.id, "upload", request_id)
                if existing:
                    if existing.request_hash != plan.payload_hash:
                        raise AppError("IDEMPOTENCY_CONFLICT", "This request_id was used for different upload bytes.", 409)
                    material_id = existing.result_refs.get("material_id")
                    material = await session.get(Material, material_id) if material_id else None
                    document = await session.get(MaterialDocument, material_id) if material_id else None
                    if not material or not document:
                        raise AppError("MATERIAL_DOCUMENT_MISSING", "Uploaded receipt has no material document.", 404)
                    return await uploaded_response(session, material, document, replayed=True)
                material_id = new_id()
                material_root, original_relpath = await run_in_threadpool(library.commit_upload, data_dir, material_id, plan)
                material = Material(
                    id=material_id, project_id=space.project_id, title=plan.title,
                    source_path=f"upload:{material_id}", snapshot_path=str(material_root / "original"),
                    manifest=plan.manifest(), analysis=plan.analysis(),
                )
                document = MaterialDocument(
                    material_id=material_id, source_kind=plan.source_kind, media_kind=plan.media_kind,
                    original_relpath=original_relpath, source_sha256=plan.source_sha256,
                    size_bytes=plan.size_bytes, mime_type=plan.mime_type,
                    parse_status="not_requested", current_parse_result_id=None, revision=1,
                )
                session.add(material)
                session.add(document)
                await session.flush()
                session.add(SpaceMaterial(space_id=space.id, material_id=material.id))
                session.add(MaterialAssociation(space_id=space.id, material_id=material.id))
                await retain_content(session, "material", material)
                session.add(MaterialRequest(
                    space_id=space.id, operation="upload", request_id=request_id,
                    request_hash=plan.payload_hash,
                    result_refs={"material_id": material.id, "document": access.document_value(document)},
                ))
        except BaseException:
            if material_root is not None:
                await run_in_threadpool(shutil.rmtree, material_root, True)
            raise
        return await uploaded_response(session, material, document, replayed=False)
    finally:
        await run_in_threadpool(shutil.rmtree, staging_root, True)


@router.get("/spaces/{space_id}/materials/library")
async def material_library(space_id: str, session: SessionDep, include_deleted: bool = False) -> dict:
    space = await require_owned_space(session, space_id, active=True)
    if "reading" not in (space.capabilities or []):
        raise AppError("READING_REQUIRED", "Material library requires reading capability.", 409)
    rows = list(await session.scalars(
        select(Material).join(SpaceMaterial, SpaceMaterial.material_id == Material.id)
        .where(SpaceMaterial.space_id == space.id, Material.source_path.like("upload:%"))
        .order_by(Material.updated_at.desc(), Material.id)
    ))
    visible = rows if include_deleted else await visible_content(session, "material", rows)
    items = []
    for material in visible:
        document = await session.get(MaterialDocument, material.id)
        if not document:
            continue
        lifecycle = await session.scalar(select(ContentLifecycle).where(
            ContentLifecycle.kind == "material", ContentLifecycle.content_id == material.id,
        ))
        state = lifecycle.state if lifecycle else "active"
        if state not in {"active", "deleted"}:
            continue
        link_count = await session.scalar(select(func.count(LearningNodeMaterial.id)).where(
            LearningNodeMaterial.material_id == material.id,
        ))
        value = access.material_value(material, document, link_count=int(link_count or 0))
        value["lifecycle_state"] = state
        value["lifecycle_revision"] = lifecycle.revision if lifecycle else 1
        items.append(value)
    return {"space_id": space.id, "items": items, "total": len(items)}


@router.get("/materials/{material_id}/document")
async def get_material_document(material_id: str, session: SessionDep, space_id: str | None = None) -> dict:
    material = await require_entity(session, Material, material_id)
    document, _space = await access.require_uploaded_read(session, material, space_id=space_id)
    return {"document": access.document_value(document), "files": access.material_file_values(material)}


async def _file_response(material, target: Path, *, media_type: str, filename: str) -> FileResponse:
    if not target.is_file():
        raise AppError("FILE_NOT_FOUND", "Material file is unavailable.", 404)
    manifest = material.manifest if isinstance(material.manifest, dict) else {}
    relative = None
    root = target.parent
    while root.name != "original" and root.parent != root:
        root = root.parent
    if root.name == "original":
        relative = target.relative_to(root).as_posix()
    expected = manifest.get(relative, {}).get("sha256") if relative in manifest else None
    if expected and hashlib.sha256(await run_in_threadpool(target.read_bytes)).hexdigest() != expected:
        raise AppError("MATERIAL_CHANGED", "Material original failed its integrity check.", 409)
    return FileResponse(
        target, media_type=media_type, filename=filename, content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
                 "Accept-Ranges": "bytes"},
    )


@router.api_route("/materials/{material_id}/original", methods=["GET", "HEAD"])
async def material_original(material_id: str, session: SessionDep, space_id: str | None = None):
    material = await require_entity(session, Material, material_id)
    document, _space = await access.require_uploaded_read(session, material, space_id=space_id)
    if document.media_kind == "directory":
        raise AppError("DIRECTORY_ORIGINAL_MULTIPLE", "Choose a file from this directory original.", 409)
    data_dir = Path(material.snapshot_path).parents[2]
    target = library.safe_original_path(data_dir, document)
    return await _file_response(material, target, media_type=document.mime_type, filename=material.title)


@router.api_route("/materials/{material_id}/original/files/{file_path:path}", methods=["GET", "HEAD"])
async def material_original_file(material_id: str, file_path: str, session: SessionDep,
                                 space_id: str | None = None):
    material = await require_entity(session, Material, material_id)
    document, _space = await access.require_uploaded_read(session, material, space_id=space_id)
    data_dir = Path(material.snapshot_path).parents[2]
    target = library.safe_original_path(data_dir, document, file_path)
    entry = (material.manifest or {}).get(file_path)
    if not isinstance(entry, dict):
        raise AppError("FILE_NOT_FOUND", "File is not part of this material.", 404)
    return await _file_response(
        material, target, media_type=entry.get("mime_type") or "application/octet-stream",
        filename=Path(file_path).name,
    )


@router.get("/materials/{material_id}/parse-results")
async def list_parse_results(material_id: str, session: SessionDep, space_id: str | None = None) -> dict:
    material = await require_entity(session, Material, material_id)
    await access.require_uploaded_read(session, material, space_id=space_id)
    rows = list(await session.scalars(
        select(MaterialParseResult).where(MaterialParseResult.material_id == material.id)
        .order_by(MaterialParseResult.created_at.desc(), MaterialParseResult.id)
    ))
    return {"items": [access.parse_result_value(row) for row in rows]}


@router.get("/materials/{material_id}/parse-results/{result_id}")
async def get_parse_result(material_id: str, result_id: str, session: SessionDep,
                           space_id: str | None = None) -> dict:
    material = await require_entity(session, Material, material_id)
    await access.require_uploaded_read(session, material, space_id=space_id)
    result = await require_entity(session, MaterialParseResult, result_id)
    if result.material_id != material.id:
        raise AppError("NOT_FOUND", "Parse result was not found.", 404)
    data_dir = Path(material.snapshot_path).parents[2]
    body = await run_in_threadpool(library.read_parse_result_file, data_dir, result)
    return {"result": access.parse_result_value(result), "body": body}


@router.get("/materials/{material_id}/parse-results/{result_id}/assets/{asset_id}")
async def get_parse_asset(material_id: str, result_id: str, asset_id: str, session: SessionDep,
                          space_id: str | None = None) -> Response:
    material = await require_entity(session, Material, material_id)
    document, _space = await access.require_uploaded_read(session, material, space_id=space_id)
    result = await require_entity(session, MaterialParseResult, result_id)
    if result.material_id != material.id:
        raise AppError("NOT_FOUND", "Parse result was not found.", 404)
    data_dir = Path(material.snapshot_path).parents[2]
    data, mime = await run_in_threadpool(library.read_parse_asset, data_dir, document, material, result, asset_id)
    return Response(data, media_type=mime, headers={
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    })


@router.post("/materials/{material_id}/parse", status_code=201)
async def parse_material(material_id: str, payload: ParseInput, session: SessionDep) -> dict:
    from src.runtime.queue import create_run

    async with write_transaction(session):
        material = await require_entity(session, Material, material_id)
        # Keep the project timestamp updated inside the same BEGIN IMMEDIATE transaction.
        await lock_project(session, material.project_id)
        document, space = await access.require_uploaded_read(session, material, space_id=payload.space_id)
        request_hash = _hash({"material_id": material.id, "source_sha256": document.source_sha256})
        existing = await find_receipt(session, space.id, "parse", payload.request_id)
        if existing is None and payload.space_id is None:
            # An implied Space must not make an existing receipt unreachable.
            existing = await find_material_parse_receipt(session, material, payload.request_id)
        if existing:
            if existing.request_hash != request_hash:
                raise AppError("IDEMPOTENCY_CONFLICT", "This request_id was used for another parse source.", 409)
            run = await session.get(ExecutionRun, existing.result_refs.get("run_id"))
            result = await session.get(MaterialParseResult, existing.result_refs.get("result_id"))
            if not run or not result:
                raise AppError("NOT_FOUND", "Parse receipt has no Run or result.", 404)
            return {"run": serialize(run), "result": access.parse_result_value(result), "replayed": True}
        active_runs = list(await session.scalars(select(ExecutionRun).where(
            ExecutionRun.kind == "material_parse",
            ExecutionRun.status.in_(["queued", "running", "awaiting_approval", "awaiting_review"]),
        )))
        if any(run.input_data.get("material_id") == material.id for run in active_runs):
            raise AppError("MATERIAL_PARSE_BUSY", "This material already has an active parse Run.", 409)
        lifecycle = await session.scalar(select(ContentLifecycle).where(
            ContentLifecycle.kind == "material", ContentLifecycle.content_id == material.id,
        ))
        queued_revision = document.revision + 1
        parser_name, parser_version = readers.parser_identity(document.media_kind)
        result_id = new_id()
        result = MaterialParseResult(
            id=result_id, material_id=material.id, source_sha256=document.source_sha256,
            parser_name=parser_name, parser_version=parser_version, schema_version=1,
            result_relpath=None, result_sha256=None, status="queued",
            diagnostics={"scope": "Bounded local extraction; unsupported media stay explicit."},
            source_run_id=None,
        )
        session.add(result)
        await session.flush()
        run = await create_run(
            session, material.project_id, "material_parse",
            {
                "material_id": material.id,
                "parse_result_id": result.id,
                "source_sha256": document.source_sha256,
                "space_id": space.id,
                "project_id": material.project_id,
                "document_revision": queued_revision,
                "document_stage": "queued",
                "parser_name": result.parser_name,
                "parser_version": result.parser_version,
                "schema_version": result.schema_version,
                "material_lifecycle_revision": lifecycle.revision if lifecycle else 1,
                "space_lifecycle_revision": space.lifecycle_revision,
            },
        )
        result.source_run_id = run.id
        document.parse_status = "queued"
        document.revision = queued_revision
        session.add(MaterialRequest(
            space_id=space.id, operation="parse", request_id=payload.request_id,
            request_hash=request_hash, result_refs={"run_id": run.id, "result_id": result.id},
        ))
    return {"run": serialize(run), "result": access.parse_result_value(result), "replayed": False}


@router.get("/spaces/{space_id}/material-requests/{operation}/{request_id}")
async def get_material_request(space_id: str, operation: Literal["upload", "parse", "link", "unlink"],
                               request_id: str, session: SessionDep) -> dict:
    space = await require_owned_space(session, space_id)
    if "reading" not in (space.capabilities or []):
        raise AppError("READING_REQUIRED", "Material receipts require reading capability.", 409)
    row = await find_receipt(session, space.id, operation, request_id)
    if not row:
        raise AppError("NOT_FOUND", "Material request receipt was not found.", 404)
    return receipt_value(row)


@router.get("/materials/{material_id}/lifecycle-impact")
async def material_lifecycle_impact(material_id: str, request: Request, session: SessionDep,
                                    operation: Literal["delete", "restore"] = "delete") -> dict:
    material = await require_entity(session, Material, material_id)
    await require_owned_project(session, material.project_id)
    document = await access.require_document(session, material)
    if operation == "delete":
        await access.require_uploaded_read(session, material)
    else:
        await access.require_reading_space(session, material)
    return await material_lifecycle_payload(
        session, material, document, operation=operation,
        data_dir=Path(request.app.state.settings.data_dir),
    )


def link_value(link, material_value: dict) -> dict:
    return {
        "id": link.id,
        "node_id": link.node_id,
        "material_id": link.material_id,
        "revision": link.revision,
        "created_in_space_id": link.created_in_space_id,
        "created_by_user_id": link.created_by_user_id,
        "created_at": link.created_at,
        "updated_at": link.updated_at,
        "material": material_value,
    }


@router.get("/nodes/{node_id}/materials")
async def list_node_materials(node_id: str, session: SessionDep) -> dict:
    node = await require_entity(session, LearningNode, node_id)
    _user, space, version, member = await access.require_node_reading_member(session, node)
    links = list(await session.scalars(
        select(LearningNodeMaterial).where(LearningNodeMaterial.node_id == node.id)
        .order_by(LearningNodeMaterial.created_at, LearningNodeMaterial.id)
    ))
    items = []
    for link in links:
        material = await session.get(Material, link.material_id)
        if not material:
            continue
        try:
            await require_content_access(session, "material", material, action="read")
        except AppError as error:
            if error.code == "CONTENT_LIFECYCLE_CLOSED":
                continue
            raise
        document = await session.get(MaterialDocument, material.id)
        items.append(link_value(link, access.material_value(material, document)))
    collection_revision = await node_material_collection_revision(session, node.id, space.id)
    return {"node_id": node.id, "graph_version_id": version.id,
            "node_revision_id": member.node_revision_id,
            "collection_revision": collection_revision, "items": items}


@router.post("/nodes/{node_id}/materials", status_code=201)
async def link_node_material(node_id: str, payload: NodeMaterialInput, session: SessionDep) -> dict:
    async with write_transaction(session):
        node = await require_entity(session, LearningNode, node_id)
        user, space, version, _member = await access.require_node_reading_member(session, node)
        material = await require_entity(session, Material, payload.material_id)
        await access.require_node_material_reference(session, material, space)
        document = await session.get(MaterialDocument, material.id)
        if document:
            await access.require_uploaded_read(session, material, space_id=space.id)
        request_hash = _hash({
            "node_id": node.id, "material_id": material.id,
            "graph_version_id": version.id, "expected_revision": payload.expected_revision,
        })
        existing = await find_receipt(session, space.id, "link", payload.request_id)
        if existing:
            if existing.request_hash != request_hash:
                raise AppError("IDEMPOTENCY_CONFLICT", "This request_id was used for a different link.", 409)
            link = await session.get(LearningNodeMaterial, existing.result_refs.get("link_id"))
            if not link:
                raise AppError("NOT_FOUND", "Link receipt has no current link.", 404)
            return {"link": link_value(link, access.material_value(material, document)), "replayed": True}
        await lock_project(session, node.project_id)
        current_revision = await node_material_collection_revision(session, node.id, space.id)
        if payload.expected_revision != current_revision:
            raise AppError("VERSION_CONFLICT", "Node material selection changed; reload before linking.", 409)
        duplicate = await session.scalar(select(LearningNodeMaterial.id).where(
            LearningNodeMaterial.node_id == node.id,
            LearningNodeMaterial.material_id == material.id,
        ))
        if duplicate:
            raise AppError("MATERIAL_ALREADY_LINKED", "Material is already linked to this node.", 409)
        link = LearningNodeMaterial(
            node_id=node.id, material_id=material.id, revision=current_revision + 1,
            created_in_space_id=space.id, created_by_user_id=user.id,
        )
        session.add(link)
        await session.flush()
        session.add(MaterialRequest(
            space_id=space.id, operation="link", request_id=payload.request_id,
            request_hash=request_hash,
            result_refs={"link_id": link.id, "material_id": material.id, "node_id": node.id,
                         "collection_revision": link.revision},
        ))
    return {"link": link_value(link, access.material_value(material, document)), "replayed": False}


@router.post("/nodes/{node_id}/materials/{link_id}/unlink")
async def unlink_node_material(node_id: str, link_id: str, payload: NodeUnlinkInput,
                               session: SessionDep) -> dict:
    async with write_transaction(session):
        node = await require_entity(session, LearningNode, node_id)
        user, space, version, _member = await access.require_node_reading_member(session, node)
        existing = await find_receipt(session, space.id, "unlink", payload.request_id)
        if existing:
            material_id = existing.result_refs.get("material_id")
            request_hash = _hash({
                "node_id": node.id, "link_id": link_id, "material_id": material_id,
                "graph_version_id": version.id, "expected_revision": payload.expected_revision,
            })
            if existing.request_hash != request_hash:
                raise AppError("IDEMPOTENCY_CONFLICT", "This request_id was used for another unlink.", 409)
            return {"link_id": link_id, "material_id": material_id, "unlinked": True, "replayed": True}
        link = await require_entity(session, LearningNodeMaterial, link_id)
        if link.node_id != node.id:
            raise AppError("NOT_FOUND", "Node material link was not found.", 404)
        request_hash = _hash({
            "node_id": node.id, "link_id": link.id, "material_id": link.material_id,
            "graph_version_id": version.id, "expected_revision": payload.expected_revision,
        })
        await lock_project(session, node.project_id)
        await session.refresh(link)
        if link.revision != payload.expected_revision:
            raise AppError("VERSION_CONFLICT", "Node material link changed; reload before unlinking.", 409)
        material_id = link.material_id
        # The set version advances on removal too, so a stale expected_revision can never
        # re-link the same node from an older selection view (ABA).
        collection_revision = await node_material_collection_revision(session, node.id, space.id) + 1
        await session.delete(link)
        session.add(MaterialRequest(
            space_id=space.id, operation="unlink", request_id=payload.request_id,
            request_hash=request_hash,
            result_refs={"link_id": link_id, "material_id": material_id, "node_id": node.id,
                         "collection_revision": collection_revision},
        ))
    return {"link_id": link_id, "material_id": material_id, "unlinked": True, "replayed": False}
