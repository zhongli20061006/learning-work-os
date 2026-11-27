"""Use the existing gateway and queue lifecycle for explicit handoff generation."""

import asyncio

from src.errors import AppError
from src.learning.handoffs import HANDOFF_KIND, checked_sections, provider_payload, validated_preview
from src.model_gateway.service import Gateway, response_text
from src.models import ContextSnapshot, ExecutionRun
from src.projects.service import lock_project
from src.runtime.domain_handlers import parse_json_output
from src.runtime.queue import add_event


async def handle_handoff(worker, run):
    async with worker.db.session() as db:
        snapshot = await db.get(ContextSnapshot, run.context_snapshot_id)
        preview = await validated_preview(db, snapshot, data_dir=worker.data_dir, require_latest=True)
    gateway = worker.gateway or Gateway(worker.db, configuration=worker.settings)
    response = await gateway.respond(run.id, HANDOFF_KIND, provider_payload(preview), request_id="run:" + run.id)
    if response.get("status", "completed") != "completed":
        raise AppError("MODEL_INCOMPLETE", "模型未完成交接小结。", 502)
    sections = checked_sections(parse_json_output(response_text(response)), preview, model_output=True)
    async with worker.db.session() as db:
        await lock_project(db, run.project_id)
        current = await db.get(ExecutionRun, run.id)
        if not current or current.cancel_requested or current.status != "running":
            raise asyncio.CancelledError()
        snapshot = await db.get(ContextSnapshot, current.context_snapshot_id)
        await validated_preview(db, snapshot, data_dir=worker.data_dir, require_latest=True)
        current.result = {"sections": sections}
        current.status = "succeeded"
        await add_event(db, run.id, "succeeded")
        await db.commit()
