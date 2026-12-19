"""Frozen parse context and document stage compare-and-swap for local parse Runs.

One uploaded material owns exactly one current document stage. Every transition of
``MaterialDocument.parse_status``/``revision`` is a compare-and-swap against the stage
version that the owning parse Run observed, so a late, cancelled or superseded Run
cannot rewrite the document of a later attempt. The frozen reading context (Space,
Project, original hash, parser identity and lifecycle versions) is stored in the
existing ``ExecutionRun.input_data`` JSON; no column or migration is involved.
"""

from __future__ import annotations

from sqlalchemy import and_, func, or_, select, update

from src.errors import AppError
from src.models import ExecutionRun, MaterialDocument, MaterialParseResult, MaterialRequest, Space

STAGE_QUEUED = "queued"
STAGE_RUNNING = "running"
CURRENT_STATUSES = {"ready", "partial"}


def frozen(run) -> dict:
    value = getattr(run, "input_data", None)
    return dict(value) if isinstance(value, dict) else {}


def frozen_space(run) -> str | None:
    space_id = frozen(run).get("space_id")
    return space_id if isinstance(space_id, str) and space_id else None


async def receipt_space(session, run) -> str | None:
    """Recover the reading Space only from a parse receipt that belongs to this Run."""
    if not getattr(run, "project_id", None):
        return None
    rows = await session.scalars(
        select(MaterialRequest).join(Space, Space.id == MaterialRequest.space_id).where(
            Space.project_id == run.project_id,
            MaterialRequest.operation == "parse",
        )
    )
    spaces = set()
    for row in rows:
        refs = row.result_refs if isinstance(row.result_refs, dict) else {}
        if refs.get("run_id") == run.id:
            spaces.add(row.space_id)
    return spaces.pop() if len(spaces) == 1 else None


async def is_newest_result(session, result) -> bool:
    """True when no other parse result of the material was created after ``result``."""
    if result is None:
        return False
    newer = await session.scalar(
        select(func.count()).select_from(MaterialParseResult).where(
            MaterialParseResult.material_id == result.material_id,
            or_(
                MaterialParseResult.created_at > result.created_at,
                and_(
                    MaterialParseResult.created_at == result.created_at,
                    MaterialParseResult.id != result.id,
                ),
            ),
        )
    )
    return not newer


async def _advance(session, material_id: str, *, expected_revision: int, expected_status: str,
                   parse_status: str, **extra) -> bool:
    outcome = await session.execute(
        update(MaterialDocument).where(
            MaterialDocument.material_id == material_id,
            MaterialDocument.revision == expected_revision,
            MaterialDocument.parse_status == expected_status,
        ).values(parse_status=parse_status, revision=expected_revision + 1, **extra)
    )
    if outcome.rowcount != 1:
        return False
    document = await session.get(MaterialDocument, material_id)
    if document is not None:
        await session.refresh(document)
    return True


async def claim_start(session, *, run, material_id: str, space_id: str) -> int:
    """Move this Run's queued stage to running; returns the running document revision."""
    data = frozen(run)
    expected = data.get("document_revision")
    if not isinstance(expected, int):
        # A queued Run created before the context was frozen: accept it only when its
        # own parse result is provably the newest attempt and the stage is still queued.
        result = await session.get(MaterialParseResult, data.get("parse_result_id"))
        document = await session.get(MaterialDocument, material_id)
        if document is None or document.parse_status != STAGE_QUEUED:
            raise AppError("MATERIAL_PARSE_CONTEXT",
                           "This parse Run was superseded before it started.", 409)
        if not await is_newest_result(session, result):
            raise AppError("MATERIAL_PARSE_CONTEXT",
                           "A later parse attempt already owns this material.", 409)
        expected = document.revision
    if not await _advance(session, material_id, expected_revision=expected,
                          expected_status=STAGE_QUEUED, parse_status=STAGE_RUNNING):
        raise AppError("MATERIAL_PARSE_CONTEXT",
                       "This parse Run no longer owns the material stage.", 409)
    running_revision = expected + 1
    data.update({"space_id": space_id, "document_revision": running_revision,
                 "document_stage": STAGE_RUNNING})
    await _store_context(session, run, data)
    return running_revision


async def _store_context(session, run, data: dict) -> None:
    """Persist the frozen stage version on the Run row inside the caller's transaction."""
    stored = await session.get(ExecutionRun, run.id)
    if stored is None:
        raise AppError("MATERIAL_PARSE_CONTEXT", "The parse Run disappeared.", 409)
    stored.input_data = data
    run.input_data = data


async def publish(session, *, run, material_id: str, expected_revision: int, terminal_status: str,
                  current_result_id: str | None = None) -> bool:
    """Publish a terminal stage; only ready/partial may move the current pointer."""
    extra = {"current_parse_result_id": current_result_id} if current_result_id else {}
    if not await _advance(session, material_id, expected_revision=expected_revision,
                          expected_status=STAGE_RUNNING, parse_status=terminal_status, **extra):
        return False
    data = frozen(run)
    data.update({"document_revision": expected_revision + 1, "document_stage": terminal_status})
    await _store_context(session, run, data)
    return True


async def settle(session, run, status: str, *, reason: str | None = None) -> str:
    """Record one Run's terminal outcome without stealing a later attempt's stage."""
    if getattr(run, "kind", None) != "material_parse":
        return "not_applicable"
    data = frozen(run)
    result = await session.get(MaterialParseResult, data.get("parse_result_id"))
    if result is None:
        return "missing_result"
    stored_status = "failed" if status not in {"failed", "cancelled"} else status
    result.status = stored_status
    if reason:
        diagnostics = result.diagnostics if isinstance(result.diagnostics, dict) else {}
        result.diagnostics = {**diagnostics, "reason": reason}
    document = await session.get(MaterialDocument, result.material_id)
    if document is None:
        return "missing_document"
    staged = data.get("document_revision")
    if isinstance(staged, int):
        stage = data.get("document_stage")
        if stage not in {STAGE_QUEUED, STAGE_RUNNING}:
            # The stage already reached a terminal status under this Run; do not reopen it.
            return "superseded"
        settled = await _advance(session, document.material_id, expected_revision=staged,
                                 expected_status=stage, parse_status=stored_status)
        return "settled" if settled else "superseded"
    # A queued Run without a frozen stage version may only close its own queued stage.
    if document.parse_status != STAGE_QUEUED or not await is_newest_result(session, result):
        return "superseded"
    settled = await _advance(session, document.material_id, expected_revision=document.revision,
                             expected_status=STAGE_QUEUED, parse_status=stored_status)
    return "settled" if settled else "superseded"
