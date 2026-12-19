"""Durable local-only material parse Run handler."""

from __future__ import annotations

import asyncio
from pathlib import Path

from src.database import write_transaction
from src.errors import AppError
from src.materials import access, parse_state, readers
from src.materials.library import (
    parse_manifest,
    safe_original_path,
    verify_original_files,
    write_parse_result,
)
from src.models import ExecutionRun, Material, MaterialDocument, MaterialParseResult
from src.runtime.queue import add_event, require_publishable_run


async def handle_material_parse(worker, run: ExecutionRun) -> None:
    async with worker.db.session() as session:
        async with write_transaction(session):
            current = await require_publishable_run(session, run.id, worker)
            data = parse_state.frozen(current)
            result = await session.get(MaterialParseResult, data.get("parse_result_id"))
            material = await session.get(Material, data.get("material_id"))
            document = await session.get(MaterialDocument, material.id) if material else None
            if (
                not result or not material or not document
                or result.material_id != material.id
                or document.material_id != material.id
                or result.source_sha256 != document.source_sha256
                or data.get("source_sha256") != document.source_sha256
                or result.source_run_id != run.id
                or material.project_id != run.project_id
            ):
                raise AppError("MATERIAL_PARSE_CONTEXT", "Material parse context is unavailable.", 409)
            # Freeze the exact reading context before this Run claims the document stage.
            space_id = parse_state.frozen_space(current) or await parse_state.receipt_space(session, current)
            if not space_id:
                raise AppError(
                    "MATERIAL_PARSE_CONTEXT",
                    "No unique parse receipt proves this Run's reading Space; nothing was guessed.",
                    409,
                )
            await access.require_uploaded_read(session, material, space_id=space_id)
            running_revision = await parse_state.claim_start(
                session, run=current, material_id=material.id, space_id=space_id,
            )
            result.status = "running"
            await add_event(session, run.id, "parsing", {"material_id": material.id, "result_id": result.id})
            manifest = dict(material.manifest or {})
            skipped = list((material.analysis or {}).get("skipped") or [])
            source_sha256 = document.source_sha256
            material_id = material.id
            result_id = result.id
    data_dir = Path(worker.data_dir)
    await asyncio.to_thread(verify_original_files, data_dir, document, manifest)
    if readers.supports(document.media_kind):
        original = safe_original_path(data_dir, document)
        extraction = await readers.extract(document.media_kind, original)
        body, terminal_status = readers.result_body(document, manifest, skipped, extraction)
    else:
        body, terminal_status = parse_manifest(document, manifest, skipped)
    result_relpath, result_sha256 = await asyncio.to_thread(
        write_parse_result, Path(data_dir), material_id, result_id, body,
    )
    async with worker.db.session() as session:
        async with write_transaction(session):
            current = await require_publishable_run(session, run.id, worker)
            stored_result = await session.get(MaterialParseResult, result_id)
            stored_document = await session.get(MaterialDocument, material_id)
            stored_material = await session.get(Material, material_id)
            if not stored_result or not stored_document or not stored_material:
                raise AppError("MATERIAL_PARSE_CONTEXT", "Material parse state disappeared.", 409)
            if stored_document.source_sha256 != source_sha256:
                raise AppError("MATERIAL_CHANGED", "Material source changed during parsing.", 409)
            # Re-validate the frozen reading context and the current lifecycle before publishing.
            frozen_space_id = parse_state.frozen_space(current)
            if not frozen_space_id:
                raise AppError("MATERIAL_PARSE_CONTEXT", "Frozen reading context is unavailable.", 409)
            await access.require_uploaded_read(session, stored_material, space_id=frozen_space_id)
            stored_result.status = terminal_status
            stored_result.result_relpath = result_relpath
            stored_result.result_sha256 = result_sha256
            stored_result.diagnostics = {**body.get("summary", {}),
                                         "scope": "B2 validated originals; B3/B4 extraction is deferred."}
            published = await parse_state.publish(
                session, run=current, material_id=material_id,
                expected_revision=running_revision, terminal_status=terminal_status,
                current_result_id=(stored_result.id
                                   if terminal_status in parse_state.CURRENT_STATUSES else None),
            )
            if not published:
                raise AppError(
                    "MATERIAL_PARSE_CONTEXT",
                    "The material stage changed before publishing; the previous readable result was retained.",
                    409,
                )
            summary = dict(body.get("summary", {}))
            current.result = {
                "material_id": material_id,
                "parse_result_id": stored_result.id,
                "status": terminal_status,
                "summary": summary,
            }
            current.status = "succeeded"
            await add_event(session, run.id, "succeeded", current.result)
