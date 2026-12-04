"""Explicit read-only sharing in one Workspace; Origin is never reassigned."""

from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import Field, model_validator
from sqlalchemy import inspect, or_, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from src.database import write_transaction
from src.dependencies import SessionDep
from src.errors import AppError
from src.identity.service import ensure_identity, get_default_workspace
from src.lifecycle.access import public_message, public_snapshot, require_content_access, visible_content
from src.models import (
    Artifact,
    ArtifactAssociation,
    ArtifactVersion,
    Assessment,
    AssessmentAssociation,
    Base,
    ContentLifecycle,
    ContentRetention,
    ContextSnapshot,
    ExecutionRun,
    LearningGraph,
    Material,
    MaterialAssociation,
    Message,
    Project,
    Session,
    SessionAssociation,
    SessionEvidence,
    Space,
    utcnow,
)
from src.projects.service import InputModel, lock_project, require_entity
from src.serialization import serialize

router = APIRouter(tags=["content sharing"])
KINDS = {
    "material": (Material, MaterialAssociation, "material_id", "materials"),
    "session": (Session, SessionAssociation, "session_id", "sessions"),
    "evidence": (Assessment, AssessmentAssociation, "assessment_id", "assessments"),
    "artifact": (Artifact, ArtifactAssociation, "artifact_id", "artifacts"),
}


class AssociationInput(InputModel):
    project_id: str | None = Field(default=None, min_length=1, max_length=36)
    space_id: str | None = Field(default=None, min_length=1, max_length=36)

    @model_validator(mode="after")
    def single_target(self):
        if (self.project_id is None) == (self.space_id is None):
            raise ValueError("Choose exactly one Project or Space")
        return self


class ContentLifecycleInput(InputModel):
    state: str
    expected_revision: int = Field(ge=1)
    expected_session_revision: int | None = Field(default=None, ge=1)
    dependency_digest: str = Field(min_length=64, max_length=64)


CONTENT_STATES = {
    "material": {"active", "deleted"},
    "session": {"archived", "redacted"},
    "evidence": {"revoked"},
    "artifact": {"withdrawn"},
}


async def require_owned_project(session, project_id, *, active=False):
    workspace = await get_default_workspace(session)
    project = await require_entity(session, Project, project_id)
    if workspace is None or project.workspace_id != workspace.id:
        raise AppError("NOT_FOUND", "Project was not found.", 404)
    if active and (project.status != "active" or getattr(project, "lifecycle_state", "active") != "active"):
        raise AppError("CONTEXT_UNAVAILABLE", "当前 Project 不可用于创建或关联内容。", 409)
    return project


async def require_owned_space(session, space_id, *, active=False):
    space = await require_entity(session, Space, space_id)
    await require_owned_project(session, space.project_id, active=active)
    if active and (space.status != "active" or getattr(space, "lifecycle_state", "active") != "active"):
        raise AppError("CONTEXT_UNAVAILABLE", "当前 Space 已归档。", 409)
    return space


def eligible(kind, item):
    return ((kind != "evidence" or item.confirmed_by_user)
            and (kind != "artifact" or (item.status == "accepted" and item.visibility == "project")))


async def require_content(session, kind, identifier, *, selectable=True, action="share"):
    item = await require_entity(session, KINDS[kind][0], identifier)
    await require_owned_project(session, item.project_id)
    await require_content_access(session, kind, item, action=action)
    if selectable and not eligible(kind, item):
        raise AppError("CONTENT_NOT_SHAREABLE", "只有已确认的证据或已接受且项目可见的成果可以共享。", 409)
    return item


async def change_uploaded_material_lifecycle(session, item, payload, data_dir):
    from src.materials.access import require_document, require_reading_space
    from src.materials.library import is_uploaded
    from src.materials.lifecycle import material_lifecycle_payload, require_restore_ready

    if not is_uploaded(item):
        return None
    await require_owned_project(session, item.project_id)
    await lock_project(session, item.project_id)
    await session.refresh(item)
    current = await session.scalar(select(ContentLifecycle).where(
        ContentLifecycle.kind == "material", ContentLifecycle.content_id == item.id,
    ))
    revision = current.revision if current else 1
    if revision != payload.expected_revision:
        raise AppError("VERSION_CONFLICT", "内容生命周期已改变，请重新读取预览。", 409)
    if current and current.state == payload.state:
        return {**serialize(current), "kind": "material", "content_id": item.id}
    if payload.state == "deleted":
        if current and current.state != "active":
            raise AppError("LIFECYCLE_TRANSITION_INVALID", "Material cannot be deleted from its current lifecycle.", 409)
        await require_content_access(session, "material", item, action="read")
        await require_reading_space(session, item)
        document = await require_document(session, item)
        impact = await material_lifecycle_payload(
            session, item, document, operation="delete", data_dir=data_dir,
        )
        if payload.dependency_digest != impact["dependency_digest"]:
            raise AppError("PREVIEW_STALE", "Delete preview is stale; reload the material impact.", 409)
        if impact["blockers"]:
            raise AppError("CONTENT_DELETE_BLOCKED", impact["blockers"][0]["message"], 409)
        if current is None:
            current = ContentLifecycle(
                kind="material", content_id=item.id, state="deleted",
                dependency_digest=payload.dependency_digest, reason="explicit_deleted",
                deleted_at=utcnow(),
            )
            session.add(current)
        else:
            current.state = "deleted"
            current.revision += 1
            current.dependency_digest = payload.dependency_digest
            current.reason = "explicit_deleted"
            current.deleted_at = utcnow()
    elif payload.state == "active":
        if not current or current.state != "deleted":
            raise AppError("LIFECYCLE_TRANSITION_INVALID", "Material is not in a restorable deleted state.", 409)
        await require_reading_space(session, item)
        document = await require_document(session, item)
        await require_restore_ready(
            session, item, document, data_dir=data_dir,
            expected_digest=payload.dependency_digest,
        )
        current.state = "active"
        current.revision += 1
        current.dependency_digest = payload.dependency_digest
        current.reason = "explicit_restored"
        current.deleted_at = None
    else:
        raise AppError("INPUT_INVALID", "Material supports deleted or active lifecycle state.", 422)
    await session.commit()
    return {**serialize(current), "kind": "material", "content_id": item.id}


@router.post("/content-lifecycle/{kind}/{content_id}")
async def change_content_lifecycle(kind: Literal["material", "session", "evidence", "artifact"], content_id: str,
                                   payload: ContentLifecycleInput, request: Request, session: SessionDep):
    from src.memory.service import MemoryLease

    async with MemoryLease(session.bind), write_transaction(session):
        return await _change_content_lifecycle(kind, content_id, payload, request, session)


async def _change_content_lifecycle(kind, content_id, payload, request, session):
    from src.lifecycle.graph import build_impact

    if kind == "session":
        from src.lifecycle.sessions import change_session_state
        item = await require_entity(session, Session, content_id)
        await require_owned_space(session, item.space_id)
        return await change_session_state(session, item, payload, request.app.state.settings.data_dir)
    if kind == "material":
        item = await require_entity(session, Material, content_id)
        material_result = await change_uploaded_material_lifecycle(
            session, item, payload, request.app.state.settings.data_dir,
        )
        if material_result is not None:
            return material_result
    if payload.state not in CONTENT_STATES[kind]:
        raise AppError("INPUT_INVALID", "该对象不支持此生命周期状态。", 422)
    item = await require_entity(session, KINDS[kind][0], content_id)
    await require_owned_project(session, item.project_id)
    await lock_project(session, item.project_id)
    await session.refresh(item)
    current = await session.scalar(select(ContentLifecycle).where(
        ContentLifecycle.kind == kind, ContentLifecycle.content_id == content_id,
    ))
    revision = current.revision if current else 1
    if revision != payload.expected_revision:
        raise AppError("VERSION_CONFLICT", "内容生命周期已改变，请重新读取预览。", 409)
    impact = await build_impact(session, root_kind="project", root_id=item.project_id,
                                operation="request_delete", data_dir=request.app.state.settings.data_dir)
    if impact["dependency_digest"] != payload.dependency_digest:
        raise AppError("PREVIEW_STALE", "删除预览已过期，请重新读取影响范围。", 409)
    if current and current.state == payload.state:
        return {**serialize(current), "kind": kind, "content_id": content_id}
    if current and current.state != "active":
        raise AppError("LIFECYCLE_TRANSITION_INVALID", "内容已进入终态，不能重复执行该操作。", 409)
    from src.lifecycle.graph import require_content_idle

    await require_content_idle(session, kind, item, impact)
    if current is None:
        current = ContentLifecycle(kind=kind, content_id=content_id, state=payload.state,
                                   dependency_digest=payload.dependency_digest,
                                   reason=f"explicit_{payload.state}",
                                   deleted_at=utcnow() if payload.state in {"deleted", "redacted", "revoked", "withdrawn"} else None)
        session.add(current)
    else:
        current.state = payload.state
        current.revision += 1
        current.dependency_digest = payload.dependency_digest
        current.deleted_at = utcnow()
    await session.commit()
    return {**serialize(current), "kind": kind, "content_id": content_id}


async def retain_project_content(session, kind, content_id, source_project_id):
    """Persistent safety marker, unrelated to association membership or access."""
    await require_owned_project(session, source_project_id)
    found = await session.scalar(select(ContentRetention.id).where(
        ContentRetention.kind == kind, ContentRetention.content_id == content_id,
        ContentRetention.source_project_id == source_project_id,
    ))
    if not found:
        session.add(ContentRetention(kind=kind, content_id=content_id, source_project_id=source_project_id))
        await session.flush()


async def retain_content(session, kind, item):
    """Retain source organizations including historical dependency/file owners.

    Walk real foreign keys plus frozen context references. This never changes the
    referenced rows, their Origin, messages, or execution state.
    """
    models = {mapper.local_table.name: mapper.class_ for mapper in Base.registry.mappers}
    allowed = {"project", "space", "material", "session", "context_snapshot", "execution_run",
               "learning_node", "learning_node_revision", "learning_graph", "learning_graph_version",
               "assessment", "practice", "practice_attempt", "task", "artifact", "artifact_version"}
    focus_references = {
        "node": {"node_id": "learning_node", "node_revision_id": "learning_node_revision",
                 "graph_version_id": "learning_graph_version"},
        "material": {"material_id": "material"},
        "practice": {"practice_id": "practice"},
        "task": {"task_id": "task"},
    }
    visited = set()

    async def walk(entity):
        if entity is None:
            return
        table = inspect(entity).mapper.local_table.name
        key = (table, entity.id)
        if key in visited:
            return
        visited.add(key)
        if table == "project":
            await retain_project_content(session, kind, item.id, entity.id)
            return
        for column in inspect(entity).mapper.columns:
            value = getattr(entity, column.key)
            for foreign_key in column.foreign_keys:
                target = foreign_key.column.table.name
                if value and target in allowed:
                    await walk(await session.get(models[target], value))
        if table == "context_snapshot":
            # Only freeze_context's validated reference fields are dependencies.
            # Findings, manifests and model/Run payloads are untrusted content.
            for field, target in focus_references.get(entity.focus.get("kind"), {}).items():
                identifier = entity.focus.get(field)
                if isinstance(identifier, str):
                    await walk(await session.get(models[target], identifier))
            for reference in entity.evidence_refs:
                identifier = reference.get("assessment_id") if isinstance(reference, dict) else None
                if isinstance(identifier, str):
                    await walk(await session.get(Assessment, identifier))
        if table == "session":
            for model in (ContextSnapshot, Message, SessionEvidence, Artifact, ExecutionRun):
                for child in await session.scalars(select(model).where(model.session_id == entity.id)):
                    if isinstance(child, SessionEvidence):
                        await walk(await session.get(Assessment, child.assessment_id))
                    elif isinstance(child, Message):
                        await walk(await session.get(ContextSnapshot, child.context_snapshot_id))
                        if child.run_id:
                            await walk(await session.get(ExecutionRun, child.run_id))
                    else:
                        await walk(child)
        elif table == "artifact":
            for child in await session.scalars(select(ArtifactVersion).where(ArtifactVersion.artifact_id == entity.id)):
                await walk(child)
        elif table == "learning_graph":
            if entity.space_id:
                await walk(await session.get(Space, entity.space_id))

    await walk(item)


async def refresh_content_retention(session):
    """Include dependencies added by later Origin conversations before deletion."""
    _user, workspace = await ensure_identity(session)
    roots = await session.execute(select(ContentRetention.kind, ContentRetention.content_id)
                                  .join(Project, ContentRetention.source_project_id == Project.id)
                                  .where(Project.workspace_id == workspace.id).distinct())
    for kind, identifier in roots:
        model = LearningGraph if kind == "graph" else KINDS[kind][0]
        item = await session.get(model, identifier)
        if item:
            await retain_content(session, kind, item)


async def association_values(session, kind, item):
    _model, association, owner, _plural = KINDS[kind]
    rows = await session.scalars(select(association).where(getattr(association, owner) == item.id).order_by(association.created_at, association.id))
    values = []
    for row in rows:
        space = await session.get(Space, row.space_id) if row.space_id else None
        project = await session.get(Project, row.project_id or (space.project_id if space else None))
        source = await session.get(Project, item.project_id)
        if not project or not source or project.workspace_id != source.workspace_id:
            continue
        values.append({**serialize(row), "project_title": project.title, "space_title": space.name if space else None})
    return values


async def content_value(session, kind, item):
    source = await session.get(Project, item.project_id)
    space_id = getattr(item, "space_id", None) or getattr(item, "origin_space_id", None)
    space = await session.get(Space, space_id) if space_id else None
    title = getattr(item, "title", None)
    if not title:
        title = next((item.findings.get(key) for key in ("title", "summary")
                      if isinstance(item.findings.get(key), str) and item.findings.get(key)), item.kind)
    content = serialize(item)
    if kind == "material":
        from src.materials.access import material_value
        from src.materials.library import is_uploaded
        from src.models import MaterialDocument

        if is_uploaded(item):
            from src.materials.access import require_reading_space

            await require_reading_space(session, item)
        document = await session.get(MaterialDocument, item.id) if is_uploaded(item) else None
        content = material_value(item, document)
    return {"kind": kind, "title": title, "content": content,
            "origin": {"project_id": source.id, "project_title": source.title,
                       "space_id": space.id if space else None, "space_title": space.name if space else None},
            "associations": await association_values(session, kind, item)}


async def content_overview(session, project_id, *, space_id=None):
    project = await require_owned_project(session, project_id)
    result = {}
    for kind, (model, association, owner, _plural) in KINDS.items():
        statement = (select(model).join(Project, model.project_id == Project.id)
                     .join(association, getattr(association, owner) == model.id)
                     .outerjoin(Space, association.space_id == Space.id)
                     .where(Project.workspace_id == project.workspace_id))
        if space_id:
            statement = statement.where(association.space_id == space_id)
        else:
            statement = statement.where(or_(association.project_id == project_id, Space.project_id == project_id))
        if kind == "evidence":
            statement = statement.where(Assessment.confirmed_by_user.is_(True))
        if kind == "artifact":
            statement = statement.where(Artifact.status == "accepted", Artifact.visibility == "project")
        rows = await session.scalars(statement.distinct().order_by(model.updated_at.desc(), model.id))
        visible = await visible_content(session, kind, rows, action="share")
        result[f"{kind}_items"] = [await content_value(session, kind, row) for row in visible]
    return result


@router.get("/shared-content")
async def shared_candidates(kind: Literal["material", "session", "evidence", "artifact"], session: SessionDep):
    _user, workspace = await ensure_identity(session)
    model = KINDS[kind][0]
    rows = await session.scalars(select(model).join(Project, model.project_id == Project.id)
                                 .where(Project.workspace_id == workspace.id).order_by(model.updated_at.desc(), model.id))
    values = []
    for item in await visible_content(session, kind, rows, action="reference"):
        if eligible(kind, item):
            values.append(await content_value(session, kind, item))
    return values


@router.get("/shared-content/{kind}/{content_id}")
async def shared_detail(kind: Literal["material", "session", "evidence", "artifact"], content_id: str, session: SessionDep):
    item = await require_content(session, kind, content_id)
    value = {**await content_value(session, kind, item), "read_only": True}
    if kind == "material":
        from src.materials.access import material_file_values, require_reading_space
        from src.materials.library import is_uploaded

        if is_uploaded(item):
            await require_reading_space(session, item)
            value["files"] = material_file_values(item)
        else:
            value["files"] = [{key: field for key, field in entry.items() if key != "analysis"}
                              for entry in item.manifest.values()]
    elif kind == "session":
        _user, workspace = await ensure_identity(session)
        async def snapshot_value(identifier):
            snapshot = await require_entity(session, ContextSnapshot, identifier)
            await require_owned_project(session, snapshot.project_id)
            return await public_snapshot(session, snapshot)

        messages = await session.scalars(select(Message).where(Message.session_id == item.id).order_by(Message.seq))
        value["messages"] = [await public_message(session, message, context=await snapshot_value(message.context_snapshot_id)) for message in messages]
        value["snapshots"] = [await public_snapshot(session, row) for row in await session.scalars(select(ContextSnapshot).where(ContextSnapshot.session_id == item.id).order_by(ContextSnapshot.created_at, ContextSnapshot.id))]
        for snapshot in value["snapshots"]:
            await require_owned_project(session, snapshot["project_id"])
        evidence = list(await session.scalars(
            select(Assessment).join(Project, Assessment.project_id == Project.id)
            .join(SessionEvidence, SessionEvidence.assessment_id == Assessment.id)
            .where(SessionEvidence.session_id == item.id, Project.workspace_id == workspace.id)))
        value["evidence"] = [serialize(row) for row in await visible_content(session, "evidence", evidence)]
        artifacts = await session.scalars(select(Artifact).join(Project, Artifact.project_id == Project.id)
                                         .where(Artifact.session_id == item.id, Artifact.status == "accepted",
                                                Artifact.visibility == "project", Project.workspace_id == workspace.id))
        value["artifacts"] = [{**serialize(row), "current_version": serialize(await session.get(ArtifactVersion, row.current_version_id)) if row.current_version_id else None} for row in await visible_content(session, "artifact", artifacts, action="share")]
    elif kind == "artifact":
        value["versions"] = [serialize(row) for row in await session.scalars(select(ArtifactVersion).where(ArtifactVersion.artifact_id == item.id).order_by(ArtifactVersion.version.desc()))]
        value["current_version"] = serialize(await session.get(ArtifactVersion, item.current_version_id)) if item.current_version_id else None
    return value


@router.get("/shared-content/material/{content_id}/file")
async def shared_material_file(content_id: str, path: str, session: SessionDep):
    from src.materials.service import read_snapshot_file

    item = await require_content(session, "material", content_id)
    from src.materials.library import is_uploaded

    if is_uploaded(item):
        from src.materials.access import require_document, require_reading_space

        await require_document(session, item)
        await require_reading_space(session, item)
        entry = (item.manifest or {}).get(path)
        if not isinstance(entry, dict):
            raise AppError("FILE_NOT_FOUND", "File is not part of this material.", 404)
        if entry.get("media_kind") not in {"text", "code"}:
            raise AppError(
                "BINARY_ORIGINAL_UNSUPPORTED",
                "Use the explicit original endpoint for binary media.",
                409,
            )
    return await run_in_threadpool(read_snapshot_file, item, path)


def register_associations(kind):
    _model, association, owner, plural = KINDS[kind]
    path = f"/{plural}/{{content_id}}/associations"

    async def list_associations(content_id: str, session: SessionDep):
        item = await require_content(session, kind, content_id, selectable=False)
        return await association_values(session, kind, item)

    async def create_association(content_id: str, payload: AssociationInput, session: SessionDep):
        async with write_transaction(session):
            item = await require_content(session, kind, content_id, action="reference")
            if payload.space_id:
                await require_owned_space(session, payload.space_id, active=True)
            else:
                await require_owned_project(session, payload.project_id, active=True)
            duplicate = await session.scalar(select(association.id).where(
                getattr(association, owner) == content_id,
                association.project_id == payload.project_id, association.space_id == payload.space_id,
            ))
            if duplicate:
                raise AppError("ASSOCIATION_EXISTS", "该内容已关联此位置。", 409)
            row = association(**{owner: content_id, **payload.model_dump()})
            session.add(row)
            try:
                await session.flush()
                await retain_content(session, kind, item)
            except IntegrityError as exc:
                await session.rollback()
                raise AppError("ASSOCIATION_CONFLICT", "目标或关联已改变，请刷新重试。", 409) from exc
            return next(value for value in await association_values(session, kind, item) if value["id"] == row.id)

    async def remove_association(content_id: str, association_id: str, session: SessionDep):
        async with write_transaction(session):
            await require_content(session, kind, content_id, selectable=False)
            row = await require_entity(session, association, association_id)
            if getattr(row, owner) != content_id:
                raise AppError("NOT_FOUND", "Association was not found.", 404)
            if row.space_id:
                await require_owned_space(session, row.space_id)
            else:
                await require_owned_project(session, row.project_id)
            await session.delete(row)
        return Response(status_code=204)

    router.add_api_route(path, list_associations, methods=["GET"], name=f"list_{kind}_associations")
    router.add_api_route(path, create_association, methods=["POST"], status_code=201, name=f"create_{kind}_association")
    router.add_api_route(path + "/{association_id}", remove_association, methods=["DELETE"], status_code=204, name=f"remove_{kind}_association")


for _kind in KINDS:
    register_associations(_kind)
