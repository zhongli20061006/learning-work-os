"""Business invariant snapshots for isolated migration comparisons."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.lifecycle.dto import canonical_payload, dependency_digest
from src.models import (
    Artifact,
    ArtifactVersion,
    Assessment,
    ExecutionRun,
    GraphVersionNode,
    LearningNode,
    LearningNodeMaterial,
    MasteryState,
    Material,
    MaterialDocument,
    MaterialParseResult,
    MaterialRequest,
    Message,
    RunEvent,
    Session,
    Space,
    UsageRecord,
)


async def business_invariant_snapshot(session: AsyncSession, project_id: str) -> dict:
    sessions = []
    for item in await session.scalars(select(Session).where(Session.project_id == project_id).order_by(Session.id)):
        messages = [
            {"id": row.id, "seq": row.seq, "context_snapshot_id": row.context_snapshot_id, "role": row.role}
            for row in await session.scalars(select(Message).where(Message.session_id == item.id).order_by(Message.seq))
        ]
        sessions.append({"id": item.id, "project_id": item.project_id, "space_id": item.space_id,
                         "status": item.status, "revision": item.revision, "messages": messages})

    artifacts = []
    for item in await session.scalars(select(Artifact).where(Artifact.project_id == project_id).order_by(Artifact.id)):
        versions = [
            {"id": row.id, "version": row.version, "content_hash": row.content_hash,
             "file_relpath": row.file_relpath, "source_run_id": row.source_run_id}
            for row in await session.scalars(select(ArtifactVersion).where(ArtifactVersion.artifact_id == item.id).order_by(ArtifactVersion.version))
        ]
        artifacts.append({"id": item.id, "origin_space_id": item.origin_space_id, "session_id": item.session_id,
                          "task_id": item.task_id, "source_run_id": item.source_run_id,
                          "current_version_id": item.current_version_id, "status": item.status,
                          "visibility": item.visibility, "versions": versions})

    learning = []
    nodes = list(await session.scalars(select(LearningNode).where(LearningNode.project_id == project_id).order_by(LearningNode.id)))
    for node in nodes:
        members = [
            {"graph_version_id": row.graph_version_id, "node_revision_id": row.node_revision_id, "position": row.position}
            for row in await session.scalars(select(GraphVersionNode).where(GraphVersionNode.node_id == node.id).order_by(GraphVersionNode.graph_version_id))
        ]
        learning.append({"id": node.id, "project_id": node.project_id, "graph_id": node.graph_id, "members": members})

    mastery = [
        {"id": row.id, "node_id": row.node_id, "competency_version": row.competency_version,
         "scope_key": row.scope_key, "level": row.level, "revision": row.revision, "project_id": row.project_id}
        for row in await session.scalars(select(MasteryState).where(MasteryState.project_id == project_id).order_by(MasteryState.id))
    ]
    assessments = [
        {"id": row.id, "project_id": row.project_id, "node_id": row.node_id, "session_id": row.session_id,
         "attempt_id": row.attempt_id, "source_run_id": row.source_run_id,
         "confirmed_by_user": row.confirmed_by_user, "confirmation_revision": row.confirmation_revision}
        for row in await session.scalars(select(Assessment).where(Assessment.project_id == project_id).order_by(Assessment.id))
    ]
    runs = []
    for run in await session.scalars(select(ExecutionRun).where(ExecutionRun.project_id == project_id).order_by(ExecutionRun.id)):
        events = [
            {"seq": row.seq, "type": row.type}
            for row in await session.scalars(select(RunEvent).where(RunEvent.run_id == run.id).order_by(RunEvent.seq))
        ]
        runs.append({"id": run.id, "kind": run.kind, "task_id": run.task_id, "session_id": run.session_id,
                     "context_snapshot_id": run.context_snapshot_id, "status": run.status,
                     "permission_level": run.permission_level, "events": events})
    usage = [
        {"request_id": row.request_id, "project_id": row.project_id, "run_id": row.run_id,
         "status": row.status, "input_tokens": row.input_tokens, "cached_tokens": row.cached_tokens,
         "output_tokens": row.output_tokens, "reserved_tokens": row.reserved_tokens,
         "cost": row.cost, "price_snapshot": row.price_snapshot}
        for row in await session.scalars(select(UsageRecord).where(UsageRecord.project_id == project_id).order_by(UsageRecord.request_id))
    ]
    material_documents = [
        {"material_id": row.material_id, "source_kind": row.source_kind,
         "media_kind": row.media_kind, "original_relpath": row.original_relpath,
         "source_sha256": row.source_sha256, "size_bytes": row.size_bytes,
         "mime_type": row.mime_type, "parse_status": row.parse_status,
         "current_parse_result_id": row.current_parse_result_id, "revision": row.revision}
        for row in await session.scalars(
            select(MaterialDocument).join(Material, Material.id == MaterialDocument.material_id)
            .where(Material.project_id == project_id).order_by(MaterialDocument.material_id)
        )
    ]
    material_results = [
        {"id": row.id, "material_id": row.material_id, "source_sha256": row.source_sha256,
         "parser_name": row.parser_name, "parser_version": row.parser_version,
         "schema_version": row.schema_version, "result_relpath": row.result_relpath,
         "result_sha256": row.result_sha256, "status": row.status,
         "diagnostics": row.diagnostics, "source_run_id": row.source_run_id}
        for row in await session.scalars(
            select(MaterialParseResult).join(Material, Material.id == MaterialParseResult.material_id)
            .where(Material.project_id == project_id).order_by(MaterialParseResult.id)
        )
    ]
    material_requests = [
        {"id": row.id, "space_id": row.space_id, "operation": row.operation,
         "request_id": row.request_id, "request_hash": row.request_hash,
         "result_refs": row.result_refs}
        for row in await session.scalars(
            select(MaterialRequest).join(Space, Space.id == MaterialRequest.space_id)
            .where(Space.project_id == project_id).order_by(MaterialRequest.id)
        )
    ]
    node_material_links = [
        {"id": row.id, "node_id": row.node_id, "material_id": row.material_id,
         "revision": row.revision, "created_in_space_id": row.created_in_space_id,
         "created_by_user_id": row.created_by_user_id}
        for row in await session.scalars(
            select(LearningNodeMaterial).join(Material, Material.id == LearningNodeMaterial.material_id)
            .where(Material.project_id == project_id).order_by(LearningNodeMaterial.id)
        )
    ]
    payload = canonical_payload({
        "project_id": project_id,
        "sessions": sessions,
        "artifacts": artifacts,
        "learning": learning,
        "mastery": mastery,
        "assessments": assessments,
        "runs": runs,
        "usage": usage,
        "material_documents": material_documents,
        "material_parse_results": material_results,
        "material_requests": material_requests,
        "node_material_links": node_material_links,
    })
    payload["invariant_digest"] = dependency_digest(payload)
    return payload
