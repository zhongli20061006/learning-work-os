"""Deterministic, read-only lifecycle dependency collection."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.content_sharing import require_owned_project, require_owned_space
from src.errors import AppError
from src.lifecycle.access import content_source_sessions, is_automatic_chat_answer
from src.lifecycle.dto import dependency_digest
from src.lifecycle.files import material_file_observations, path_observation
from src.lifecycle.usage import usage_value
from src.models import (
    Approval,
    Artifact,
    ArtifactAssociation,
    ArtifactVersion,
    Assessment,
    AssessmentAssociation,
    ContentLifecycle,
    ContextSnapshot,
    ExecutionRun,
    LearningGraphAssociation,
    LearningNode,
    LearningNodeMaterial,
    Material,
    MaterialAssociation,
    MaterialDocument,
    MaterialParseResult,
    MaterialRequest,
    Message,
    Practice,
    Project,
    Proposal,
    Session,
    SessionAssociation,
    SessionDraft,
    SessionEvidence,
    Space,
    SpaceArtifact,
    SpaceMaterial,
    Task,
    TaskAssociation,
    UsageRecord,
)

ACTIVE_RUN_STATES = {"queued", "running", "awaiting_approval", "awaiting_review"}


def _node(kind: str, entity: Any, *, origin: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "kind": kind,
        "id": entity.id,
        "origin": origin or {},
        "business_status": getattr(entity, "status", None),
        "revision": getattr(entity, "revision", None),
        "lifecycle_state": getattr(entity, "lifecycle_state", getattr(entity, "state", None)),
        "lifecycle_revision": getattr(entity, "lifecycle_revision", None),
        "readable": True,
        "writable": getattr(entity, "status", "active") == "active",
        "file_refs": [],
    }


def _edge(edges: list[dict[str, Any]], from_kind: str, from_id: str, relation: str, to_kind: str, to_id: str, source: str):
    edges.append({
        "from_kind": from_kind,
        "from_id": from_id,
        "relation": relation,
        "to_kind": to_kind,
        "to_id": to_id,
        "source": source,
    })


async def _rows(session: AsyncSession, model, project_id: str):
    return list(await session.scalars(select(model).where(model.project_id == project_id)))


async def build_impact(
    session: AsyncSession,
    *,
    root_kind: str,
    root_id: str,
    operation: str,
    data_dir: Path,
) -> dict[str, Any]:
    if operation not in {"archive", "request_delete", "finalize_delete"}:
        raise AppError("INPUT_INVALID", "Unsupported lifecycle preview operation.", 422)
    if root_kind == "project":
        project = await require_owned_project(session, root_id)
        root_space_id = None
    elif root_kind == "space":
        space = await require_owned_space(session, root_id)
        project = await require_owned_project(session, space.project_id)
        root_space_id = space.id
    else:
        raise AppError("INPUT_INVALID", "Unsupported lifecycle root.", 422)

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    files: list[dict[str, Any]] = []
    runs: list[dict[str, Any]] = []
    usage: list[dict[str, Any]] = []
    blockers: list[dict[str, Any]] = []
    node_index: dict[tuple[str, str], dict[str, Any]] = {}

    def add_node(kind: str, entity: Any, *, origin: dict[str, Any] | None = None):
        key = (kind, entity.id)
        if key not in node_index:
            node_index[key] = _node(kind, entity, origin=origin)
            nodes.append(node_index[key])
        return node_index[key]

    def add_identity_node(kind: str, identifier: str, *, origin: dict[str, Any], business_status=None, revision=None):
        key = (kind, identifier)
        if key not in node_index:
            node_index[key] = {
                "kind": kind, "id": identifier, "origin": origin,
                "business_status": business_status, "revision": revision,
                "lifecycle_state": None, "lifecycle_revision": None,
                "readable": True, "writable": True, "file_refs": [],
            }
            nodes.append(node_index[key])
        return node_index[key]

    add_node("project", project, origin={"project_id": project.id})
    spaces = list(await session.scalars(select(Space).where(Space.project_id == project.id).order_by(Space.id)))
    for space in spaces:
        add_node("space", space, origin={"project_id": project.id, "space_id": space.id})
        _edge(edges, "project", project.id, "contains", "space", space.id, "space.project_id")

    model_specs = (
        ("material", Material),
        ("session", Session),
        ("assessment", Assessment),
        ("artifact", Artifact),
        ("practice", Practice),
        ("proposal", Proposal),
        ("task", Task),
        ("run", ExecutionRun),
    )
    for kind, model in model_specs:
        for entity in await _rows(session, model, project.id):
            if root_space_id and getattr(entity, "space_id", None) not in {None, root_space_id} and getattr(entity, "origin_space_id", None) != root_space_id:
                continue
            origin = {"project_id": project.id}
            space_id = getattr(entity, "space_id", None) or getattr(entity, "origin_space_id", None)
            if space_id:
                origin["space_id"] = space_id
                _edge(edges, kind, entity.id, "uses", "space", space_id, f"{kind}.space_id")
            add_node(kind, entity, origin=origin)
            _edge(edges, "project", project.id, "contains", kind, entity.id, f"{kind}.project_id")
            lifecycle = await session.scalar(select(ContentLifecycle).where(
                ContentLifecycle.kind == {"material": "material", "session": "session", "assessment": "evidence", "artifact": "artifact"}.get(kind, kind),
                ContentLifecycle.content_id == entity.id,
            ))
            if lifecycle:
                add_node("content_lifecycle", lifecycle, origin={"kind": lifecycle.kind, "content_id": lifecycle.content_id})
                _edge(edges, kind, entity.id, "lifecycle", "content_lifecycle", lifecycle.id, "content_lifecycle.content_id")

            if kind == "material":
                observations = material_file_observations(entity)
                files.extend(observations)
                node_index[(kind, entity.id)]["file_refs"] = [item["safe_path"] for item in observations]
                for item in observations:
                    if not item["exists"] or item["manifest_sha256"] != item["sha256"]:
                        blockers.append({"code": "FILE_MISMATCH", "kind": kind, "id": entity.id,
                                         "reason": f"Material snapshot differs from its manifest: {item['safe_path']}"})
            if kind == "run":
                run_value = {"run_id": entity.id, "kind": entity.kind, "status": entity.status,
                             "worker_id": entity.worker_id, "approval_status": None}
                pending = await session.scalar(select(Approval.status).where(Approval.run_id == entity.id, Approval.status == "pending").limit(1))
                run_value["approval_status"] = pending or "none"
                if pending:
                    blockers.append({"code": "APPROVAL_PENDING", "kind": "run", "id": entity.id,
                                     "reason": "Run has a pending approval."})
                runs.append(run_value)
                if entity.status in ACTIVE_RUN_STATES:
                    blockers.append({"code": "RUN_ACTIVE", "kind": "run", "id": entity.id,
                                     "reason": f"Run is {entity.status}."})
                workspace_file = path_observation("run", entity.id, entity.workspace_path, "run.workspace_path")
                if workspace_file:
                    files.append(workspace_file)
                    node_index[(kind, entity.id)]["file_refs"].append(workspace_file["safe_path"])
            if (kind == "artifact" and (entity.status != "accepted" or entity.visibility != "project")
                    and not await is_automatic_chat_answer(session, entity)):
                blockers.append({"code": "ARTIFACT_UNREVIEWED", "kind": kind, "id": entity.id,
                                 "reason": "Artifact is not accepted and project-visible."})
            if kind == "session" and entity.status == "active":
                blockers.append({"code": "SESSION_ACTIVE", "kind": kind, "id": entity.id,
                                 "reason": "Session is still active."})

    material_ids = [node["id"] for (kind, _), node in node_index.items() if kind == "material"]
    if material_ids:
        for document in await session.scalars(select(MaterialDocument).where(MaterialDocument.material_id.in_(material_ids))):
            add_identity_node("material_document", document.material_id,
                              origin={"material_id": document.material_id},
                              business_status=document.parse_status, revision=document.revision)
            _edge(edges, "material", document.material_id, "provenance", "material_document",
                  document.material_id, "material_document.material_id")
        for result in await session.scalars(select(MaterialParseResult).where(
                MaterialParseResult.material_id.in_(material_ids)).order_by(MaterialParseResult.created_at)):
            add_identity_node("material_parse_result", result.id,
                              origin={"material_id": result.material_id},
                              business_status=result.status)
            _edge(edges, "material", result.material_id, "parse_result", "material_parse_result",
                  result.id, "material_parse_result.material_id")
        for link in await session.scalars(select(LearningNodeMaterial).where(
                LearningNodeMaterial.material_id.in_(material_ids))):
            add_identity_node("learning_node_material", link.id,
                              origin={"material_id": link.material_id, "node_id": link.node_id},
                              revision=link.revision)
            linked_node = await session.get(LearningNode, link.node_id)
            add_identity_node("learning_node", link.node_id,
                              origin={"project_id": linked_node.project_id if linked_node else project.id})
            _edge(edges, "learning_node", link.node_id, "references", "material",
                  link.material_id, "learning_node_material.material_id")
            _edge(edges, "learning_node_material", link.id, "source_space", "space",
                  link.created_in_space_id, "learning_node_material.created_in_space_id")
    space_ids = [space.id for space in spaces]
    if space_ids:
        for receipt in await session.scalars(select(MaterialRequest).where(
                MaterialRequest.space_id.in_(space_ids)).order_by(MaterialRequest.created_at)):
            add_identity_node("material_request", receipt.id,
                              origin={"space_id": receipt.space_id},
                              business_status=receipt.operation)
            _edge(edges, "space", receipt.space_id, "material_receipt", "material_request",
                  receipt.id, "material_request.space_id")

    sessions = [node for (kind, _), node in node_index.items() if kind == "session"]
    for node in sessions:
        session_entity = await session.get(Session, node["id"])
        if not session_entity:
            continue
        for child_model, child_kind, relation, field in (
            (Message, "message", "contains", "session_id"),
            (ContextSnapshot, "context_snapshot", "contains", "session_id"),
            (SessionDraft, "session_draft", "contains", "session_id"),
            (SessionEvidence, "session_evidence", "contains", "session_id"),
        ):
            for child in await session.scalars(select(child_model).where(getattr(child_model, field) == session_entity.id)):
                add_node(child_kind, child, origin={"project_id": project.id, "session_id": session_entity.id})
                _edge(edges, "session", session_entity.id, relation, child_kind, child.id, f"{child_kind}.{field}")

    artifacts = [node for (kind, _), node in node_index.items() if kind == "artifact"]
    for node in artifacts:
        for version in await session.scalars(select(ArtifactVersion).where(ArtifactVersion.artifact_id == node["id"])):
            add_node("artifact_version", version, origin={"project_id": project.id, "artifact_id": node["id"]})
            _edge(edges, "artifact", node["id"], "versions", "artifact_version", version.id, "artifact_version.artifact_id")
            file_value = path_observation("artifact_version", version.id,
                                          str(Path(data_dir) / version.file_relpath) if version.file_relpath else None,
                                          "artifact_version.file_relpath")
            if file_value:
                files.append(file_value)

    for model, kind, owner in (
        (MaterialAssociation, "material_association", "material_id"),
        (SessionAssociation, "session_association", "session_id"),
        (AssessmentAssociation, "assessment_association", "assessment_id"),
        (ArtifactAssociation, "artifact_association", "artifact_id"),
        (SpaceMaterial, "space_material", "material_id"),
        (SpaceArtifact, "space_artifact", "artifact_id"),
        (LearningGraphAssociation, "learning_graph_association", "graph_id"),
        (TaskAssociation, "task_association", "task_id"),
    ):
        rows = list(await session.scalars(select(model).where(or_(model.project_id == project.id, model.space_id.in_([space.id for space in spaces]))))) if hasattr(model, "project_id") else []
        for row in rows:
            target_kind = "space" if row.space_id else "project"
            target_id = row.space_id or row.project_id
            _edge(edges, owner.replace("_association", ""), getattr(row, owner), "associated_with", target_kind, target_id, kind)

    for record in await session.scalars(select(UsageRecord).where(UsageRecord.project_id == project.id).order_by(UsageRecord.request_id)):
        usage.append(usage_value(record))
        _edge(edges, "project", project.id, "accounts", "usage", record.request_id, "usage_record.project_id")

    root = node_index[(root_kind, root_id)]
    payload = {
        "operation": operation,
        "root": root,
        "nodes": nodes,
        "edges": edges,
        "files": files,
        "runs": runs,
        "usage": usage,
        "blockers": blockers,
    }
    payload["dependency_digest"] = dependency_digest(payload)
    payload["generated_at"] = datetime.now(timezone.utc).isoformat()
    return payload


async def build_project_impact(session: AsyncSession, project_id: str, operation: str, data_dir: Path):
    return await build_impact(session, root_kind="project", root_id=project_id, operation=operation, data_dir=data_dir)


async def build_space_impact(session: AsyncSession, space_id: str, operation: str, data_dir: Path):
    return await build_impact(session, root_kind="space", root_id=space_id, operation=operation, data_dir=data_dir)


async def require_content_idle(session: AsyncSession, kind: str, item, impact: dict, *, allow_active_session=False):
    """Close only the selected object's dependencies, not unrelated Project work."""
    if kind == "session" and item.status == "active" and not allow_active_session:
        raise AppError("LIFECYCLE_BUSY", "请先暂停或完成此 Session，再确认其生命周期操作。", 409)
    related_runs = set()
    if getattr(item, "source_run_id", None):
        related_runs.add(item.source_run_id)
    project = await session.get(Project, item.project_id)
    source_evidence = {item.id} if kind == "evidence" else set()
    if kind == "session":
        for evidence in await session.scalars(select(Assessment).join(Project, Assessment.project_id == Project.id)
                                             .where(Project.workspace_id == project.workspace_id)):
            if item.id in await content_source_sessions(session, "evidence", evidence):
                source_evidence.add(evidence.id)
    for run in await session.scalars(select(ExecutionRun).join(Project, ExecutionRun.project_id == Project.id)
                                    .where(Project.workspace_id == project.workspace_id)):
        snapshot = await session.get(ContextSnapshot, run.context_snapshot_id) if run.context_snapshot_id else None
        linked = kind == "session" and (run.session_id == item.id or (snapshot and snapshot.session_id == item.id))
        if kind == "session" and run.task_id:
            task = await session.get(Task, run.task_id)
            if task:
                linked = linked or item.id in await content_source_sessions(session, "task", task)
        if source_evidence and snapshot:
            linked = linked or any(reference.get("assessment_id") in source_evidence for reference in snapshot.evidence_refs)
        if kind == "material":
            focus = snapshot.focus if snapshot else {}
            linked = focus.get("kind") == "material" and focus.get("material_id") == item.id
            if run.kind in {"explain", "exercise_generate", "proposal"}:
                linked = linked or run.input_data.get("material_id") == item.id
            task = await session.get(Task, run.task_id) if run.task_id else None
            proposal = await session.get(Proposal, task.proposal_id) if task and task.proposal_id else None
            linked = linked or (proposal and proposal.material_id == item.id)
        if linked:
            related_runs.add(run.id)
        if run.id in related_runs and run.status in ACTIVE_RUN_STATES:
            raise AppError("LIFECYCLE_BUSY", "此内容仍有活动或待审 Run，请先取消或审阅。", 409)
    if related_runs and await session.scalar(select(Approval.id).where(
        Approval.run_id.in_(related_runs), Approval.status == "pending",
    ).limit(1)):
        raise AppError("LIFECYCLE_BUSY", "此内容仍有待处理审批。", 409)
    if any(blocker.get("id") in related_runs or
           (blocker.get("kind") == kind and blocker.get("id") == item.id
            and not (allow_active_session and blocker.get("code") == "SESSION_ACTIVE"))
           for blocker in impact["blockers"]):
        raise AppError("LIFECYCLE_BUSY", "此内容的文件或执行依赖仍需处理。", 409)
