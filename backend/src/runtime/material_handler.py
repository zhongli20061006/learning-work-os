"""Durable local-only material parse Run handler."""

from __future__ import annotations

import asyncio
from pathlib import Path

from src.errors import AppError
from src.materials.library import parse_manifest, verify_original_files, write_parse_result
from src.models import ExecutionRun, Material, MaterialDocument, MaterialParseResult
from src.runtime.queue import add_event


async def handle_material_parse(worker, run: ExecutionRun) -> None:
    async with worker.db.session() as session:
        result = await session.get(MaterialParseResult, run.input_data.get("parse_result_id"))
        material = await session.get(Material, run.input_data.get("material_id"))
        document = await session.get(MaterialDocument, material.id) if material else None
        if (
            not result or not material or not document
            or result.material_id != material.id
            or document.material_id != material.id
            or result.source_sha256 != document.source_sha256
            or run.input_data.get("source_sha256") != document.source_sha256
            or material.project_id != run.project_id
        ):
            raise AppError("MATERIAL_PARSE_CONTEXT", "Material parse context is unavailable.", 409)
        if run.cancel_requested:
            raise asyncio.CancelledError()
        result.status = "running"
        document.parse_status = "running"
        document.revision += 1
        await add_event(session, run.id, "parsing", {"material_id": material.id, "result_id": result.id})
        await session.commit()
        manifest = dict(material.manifest or {})
        skipped = list((material.analysis or {}).get("skipped") or [])
        source_sha256 = document.source_sha256
    data_dir = Path(worker.data_dir)
    await asyncio.to_thread(verify_original_files, data_dir, document, manifest)
    body, terminal_status = parse_manifest(document, manifest, skipped)
    result_relpath, result_sha256 = await asyncio.to_thread(
        write_parse_result, Path(data_dir), material.id, result.id, body,
    )
    async with worker.db.session() as session:
        current = await session.get(ExecutionRun, run.id)
        stored_result = await session.get(MaterialParseResult, result.id)
        stored_document = await session.get(MaterialDocument, document.material_id)
        if not current or not stored_result or not stored_document:
            raise AppError("MATERIAL_PARSE_CONTEXT", "Material parse state disappeared.", 409)
        if current.cancel_requested:
            raise asyncio.CancelledError()
        if stored_document.source_sha256 != source_sha256:
            raise AppError("MATERIAL_CHANGED", "Material source changed during parsing.", 409)
        stored_result.status = terminal_status
        stored_result.result_relpath = result_relpath
        stored_result.result_sha256 = result_sha256
        stored_result.diagnostics = {**body.get("summary", {}),
                                     "scope": "B2 validated originals; B3/B4 extraction is deferred."}
        stored_document.current_parse_result_id = stored_result.id
        stored_document.parse_status = terminal_status
        stored_document.revision += 1
        summary = dict(body.get("summary", {}))
        current.result = {
            "material_id": stored_document.material_id,
            "parse_result_id": stored_result.id,
            "status": terminal_status,
            "summary": summary,
        }
        current.status = "succeeded"
        await add_event(session, run.id, "succeeded", current.result)
        await session.commit()
