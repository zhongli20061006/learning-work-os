import ipaddress
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

from fastapi import APIRouter, Query, Request, Response
from pydantic import Field, field_validator, model_validator
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from src.agents.context import freeze_context
from src.agents.registry import resolve_agent
from src.content_sharing import require_owned_project, require_owned_space, retain_project_content
from src.database import write_transaction
from src.dependencies import SessionDep
from src.errors import AppError
from src.identity.service import ensure_identity
from src.lifecycle.access import require_content_access, visible_content
from src.models import (
    Assessment,
    GraphEdge,
    GraphVersionNode,
    LearningGraph,
    LearningGraphAssociation,
    LearningGraphVersion,
    LearningNode,
    LearningNodeResource,
    LearningNodeRevision,
    MasteryProposal,
    MasteryState,
    PracticeAttempt,
    Project,
    Session,
    Space,
    utcnow,
)
from src.projects.service import InputModel, Text, Title, lock_project, require_entity
from src.runtime.queue import create_run
from src.serialization import serialize

router = APIRouter(tags=["learning"])
LEVELS = {"unknown", "learning", "understood", "applied", "mastered"}
GENERAL_SCOPE = "general"
SCOPE_PATTERN = re.compile(r"^project:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def project_scope(project_id: str) -> str:
    return f"project:{project_id}"


def parse_mastery_scope(raw: str | None) -> str | None:
    """Accept only the two known scope shapes; no client-invented dimension is allowed."""
    if raw is None or raw == "":
        return None
    if raw == GENERAL_SCOPE:
        return GENERAL_SCOPE
    if not SCOPE_PATTERN.match(raw):
        raise AppError("INPUT_INVALID", "Mastery scope must be 'general' or 'project:<project_id>'.", 422)
    return raw


async def resolve_mastery_scope(session, workspace, node: LearningNode, raw: str | None) -> str:
    """Resolve the requested scope, defaulting to the node's own Project.

    A Project scope is only usable by the Project that owns the node, so scope can
    never become a way to read or write another Project's state. Every Space of one
    Project resolves to the same key.
    """
    requested = parse_mastery_scope(raw)
    if requested is None:
        return project_scope(node.project_id)
    if requested == GENERAL_SCOPE:
        return requested
    project_id = requested[len("project:"):]
    if project_id == node.project_id:
        return requested
    owner = await session.scalar(select(Project).where(
        Project.id == project_id, Project.workspace_id == workspace.id,
    ))
    if owner is None:
        raise AppError("NOT_FOUND", "Mastery scope Project was not found.", 404)
    raise AppError("NOT_FOUND", "Mastery scope belongs to a different Project than this node.", 404)


async def _require_owned_learning_node(session, node: LearningNode, *, active: bool = False):
    user, workspace = await ensure_identity(session)
    owner_id = await session.scalar(select(Project.id).where(
        Project.id == node.project_id, Project.workspace_id == workspace.id,
    ))
    if owner_id is None:
        raise AppError("NOT_FOUND", "Learning node was not found.", 404)
    graph = await session.get(LearningGraph, node.graph_id)
    if graph is None or graph.workspace_id != workspace.id:
        raise AppError("NOT_FOUND", "Learning node was not found.", 404)
    if graph.space_id is not None:
        space = await require_owned_space(session, graph.space_id)
        if space.project_id != node.project_id:
            raise AppError("NOT_FOUND", "Learning node was not found.", 404)
    if active:
        project = await session.get(Project, node.project_id)
        if getattr(project, "status", "active") != "active" or getattr(project, "lifecycle_state", "active") != "active":
            raise AppError("CONTEXT_UNAVAILABLE", "当前 Project 不可用于学习写入。", 409)
    return user, workspace


def _normalize_resource_url(raw: str, request: Request) -> str:
    """Accept a display URL only; the server never fetches or previews it."""
    if any(ord(character) < 32 or ord(character) == 127 for character in raw) or "\\" in raw:
        raise AppError("INPUT_INVALID", "Resource URL contains unsupported characters.", 422)
    try:
        parsed = urlsplit(raw.strip())
        scheme = parsed.scheme.lower()
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise AppError("INPUT_INVALID", "Resource URL is invalid.", 422) from exc
    if scheme not in {"http", "https"} or not hostname or parsed.username is not None or parsed.password is not None:
        raise AppError("INPUT_INVALID", "Resource URL must be an HTTP(S) URL without credentials.", 422)
    try:
        host = hostname.rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise AppError("INPUT_INVALID", "Resource URL hostname is invalid.", 422) from exc
    if not host or port == 0 or (port is not None and not 1 <= port <= 65535):
        raise AppError("INPUT_INVALID", "Resource URL hostname or port is invalid.", 422)
    if host == "localhost" or host.endswith((".localhost", ".local")):
        raise AppError("INPUT_INVALID", "Local network addresses cannot be saved as learning resources.", 422)
    try:
        address = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        address = None
    if address is not None and (address.is_private or address.is_loopback or address.is_link_local
                                or address.is_unspecified or address.is_reserved or address.is_multicast):
        raise AppError("INPUT_INVALID", "Local network addresses cannot be saved as learning resources.", 422)

    request_host = (request.url.hostname or "").rstrip(".").lower()
    request_port = request.url.port or (443 if request.url.scheme == "https" else 80)
    resource_port = port or (443 if scheme == "https" else 80)
    if host == request_host and resource_port == request_port:
        raise AppError("INPUT_INVALID", "The Learning OS application address cannot be saved as a resource.", 422)

    default_port = (scheme == "http" and port == 80) or (scheme == "https" and port == 443)
    display_host = f"[{host}]" if ":" in host else host
    netloc = display_host if port is None or default_port else f"{display_host}:{port}"
    return urlunsplit((scheme, netloc, parsed.path or "", parsed.query, parsed.fragment))


async def _require_owned_graph(session, graph_id: str, *, require_space: bool = False,
                               active_space: bool = False):
    graph = await require_entity(session, LearningGraph, graph_id)
    _user, workspace = await ensure_identity(session)
    if graph.workspace_id != workspace.id:
        raise AppError("NOT_FOUND", "Learning graph was not found.", 404)
    space = None
    if graph.space_id is not None:
        space = await require_owned_space(session, graph.space_id, active=active_space)
    elif require_space:
        raise AppError("NOT_FOUND", "Learning graph Space was not found.", 404)
    return graph, space


class LearningItemCreate(InputModel):
    title: Title
    goal: str = Field(default="", max_length=20_000)


class LearningItemPatch(InputModel):
    title: Title | None = None
    goal: str | None = Field(default=None, max_length=20_000)
    expected_revision: int = Field(ge=1, strict=True)

    @field_validator("title", "goal")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("Learning item title and goal cannot be null.")
        return value


class LearningAssociationCreate(InputModel):
    project_id: str | None = Field(default=None, min_length=1, max_length=36)
    space_id: str | None = Field(default=None, min_length=1, max_length=36)

    @model_validator(mode="after")
    def exactly_one_target(self):
        if (self.project_id is None) == (self.space_id is None):
            raise ValueError("Provide exactly one Project or Space association target.")
        return self


async def _independent_item(session, item_id: str, workspace_id: str):
    item = await session.scalar(select(LearningGraph).where(
        LearningGraph.id == item_id, LearningGraph.workspace_id == workspace_id,
        LearningGraph.space_id.is_(None),
    ))
    if item is None:
        raise AppError("NOT_FOUND", "Learning item not found.", 404)
    return item


async def _serialize_learning_association(session, association: LearningGraphAssociation):
    result = serialize(association)
    if association.project_id is not None:
        project = await session.get(Project, association.project_id)
        result.update(project_title=project.title if project else "", space_name=None)
    else:
        space = await session.get(Space, association.space_id)
        project = await session.get(Project, space.project_id) if space else None
        result.update(
            project_id=project.id if project else None,
            project_title=project.title if project else "",
            space_name=space.name if space else "",
        )
    return result


@router.get("/learning-items")
async def list_learning_items(session: SessionDep):
    _user, workspace = await ensure_identity(session)
    items = list(await session.scalars(select(LearningGraph).where(
        LearningGraph.workspace_id == workspace.id, LearningGraph.space_id.is_(None),
    ).order_by(LearningGraph.updated_at.desc(), LearningGraph.id)))
    await session.commit()
    return [serialize(item) for item in items]


@router.post("/learning-items", status_code=201)
async def create_learning_item(payload: LearningItemCreate, session: SessionDep):
    _user, workspace = await ensure_identity(session)
    item = LearningGraph(workspace_id=workspace.id, space_id=None, title=payload.title,
                         goal=payload.goal, revision=1, origin="learning", active_version_id=None)
    session.add(item)
    await session.commit()
    return serialize(item)


@router.get("/learning-items/{item_id}")
async def get_learning_item(item_id: str, session: SessionDep):
    _user, workspace = await ensure_identity(session)
    item = await _independent_item(session, item_id, workspace.id)
    await session.commit()
    return serialize(item)


@router.patch("/learning-items/{item_id}")
async def patch_learning_item(item_id: str, payload: LearningItemPatch, session: SessionDep):
    _user, workspace = await ensure_identity(session)
    fields = payload.model_dump(exclude_unset=True, exclude={"expected_revision"})
    result = await session.execute(update(LearningGraph).where(
        LearningGraph.id == item_id, LearningGraph.workspace_id == workspace.id,
        LearningGraph.space_id.is_(None), LearningGraph.revision == payload.expected_revision,
    ).values(**fields, revision=LearningGraph.revision + 1, updated_at=utcnow())
        .execution_options(synchronize_session=False))
    if result.rowcount != 1:
        await _independent_item(session, item_id, workspace.id)
        raise AppError("REVISION_CONFLICT", "Learning item was changed; reload before saving.", 409)
    item = await _independent_item(session, item_id, workspace.id)
    await session.commit()
    return serialize(item)


@router.get("/learning-items/{item_id}/associations")
async def list_learning_associations(item_id: str, session: SessionDep):
    _user, workspace = await ensure_identity(session)
    item = await _independent_item(session, item_id, workspace.id)
    associations = list(await session.scalars(
        select(LearningGraphAssociation)
        .where(LearningGraphAssociation.graph_id == item.id)
        .order_by(LearningGraphAssociation.created_at, LearningGraphAssociation.id)
    ))
    result = [await _serialize_learning_association(session, association) for association in associations]
    await session.commit()
    return result


@router.post("/learning-items/{item_id}/associations", status_code=201)
async def create_learning_association(
    item_id: str, payload: LearningAssociationCreate, session: SessionDep,
):
    _user, workspace = await ensure_identity(session)
    item = await _independent_item(session, item_id, workspace.id)
    project_id = payload.project_id
    space_id = payload.space_id
    if project_id is not None:
        project = await require_entity(session, Project, project_id)
        if project.workspace_id != workspace.id:
            raise AppError("NOT_FOUND", "Project not found.", 404)
    else:
        space = await require_entity(session, Space, space_id)
        project = await require_entity(session, Project, space.project_id)
        if project.workspace_id != workspace.id:
            raise AppError("NOT_FOUND", "Space not found.", 404)

    association = LearningGraphAssociation(
        graph_id=item.id, project_id=project_id, space_id=space_id,
    )
    graph_id = item.id
    session.add(association)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        existing = await session.scalar(select(LearningGraphAssociation.id).where(
            LearningGraphAssociation.graph_id == graph_id,
            LearningGraphAssociation.project_id == project_id,
            LearningGraphAssociation.space_id == space_id,
        ))
        if existing:
            raise AppError(
                "LEARNING_ASSOCIATION_EXISTS",
                "This Learning item is already associated with that target.",
                409,
            ) from exc
        if project_id is not None:
            if await session.get(Project, project_id) is None:
                raise AppError("NOT_FOUND", "Project not found.", 404) from exc
        elif await session.get(Space, space_id) is None:
            raise AppError("NOT_FOUND", "Space not found.", 404) from exc
        raise AppError(
            "LEARNING_ASSOCIATION_CONFLICT",
            "The association target changed; reload and try again.",
            409,
        ) from exc
    return await _serialize_learning_association(session, association)


@router.delete("/learning-items/{item_id}/associations/{association_id}", status_code=204)
async def delete_learning_association(item_id: str, association_id: str, session: SessionDep):
    _user, workspace = await ensure_identity(session)
    item = await _independent_item(session, item_id, workspace.id)
    association = await session.scalar(select(LearningGraphAssociation).where(
        LearningGraphAssociation.id == association_id,
        LearningGraphAssociation.graph_id == item.id,
    ))
    if association is None:
        raise AppError("NOT_FOUND", "Learning association not found.", 404)
    await session.delete(association)
    await session.commit()
    return Response(status_code=204)


class NodeResourceCreate(InputModel):
    url: str = Field(min_length=1, max_length=2048)
    title: Title | None = None


class NodeResourcePatch(InputModel):
    url: str | None = Field(default=None, min_length=1, max_length=2048)
    title: Title | None = None
    expected_revision: int = Field(ge=1, strict=True)

    @field_validator("url", "title")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("Resource title and URL cannot be null.")
        return value


@router.get("/nodes/{node_id}/resources")
async def list_node_resources(node_id: str, session: SessionDep):
    node = await require_entity(session, LearningNode, node_id)
    await _require_owned_learning_node(session, node)
    resources = list(await session.scalars(select(LearningNodeResource).where(
        LearningNodeResource.node_id == node_id,
    ).order_by(LearningNodeResource.created_at, LearningNodeResource.id)))
    result = [serialize(resource) for resource in resources]
    await session.commit()
    return result


@router.post("/nodes/{node_id}/resources", status_code=201)
async def create_node_resource(
    node_id: str, payload: NodeResourceCreate, request: Request, session: SessionDep,
):
    node = await require_entity(session, LearningNode, node_id)
    await _require_owned_learning_node(session, node, active=True)
    url = _normalize_resource_url(payload.url, request)
    title = payload.title or (urlsplit(url).hostname or url)
    resource = LearningNodeResource(node_id=node_id, title=title, url=url, revision=1)
    session.add(resource)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError("NODE_RESOURCE_EXISTS", "This resource URL is already saved for the node.", 409) from exc
    return serialize(resource)


@router.patch("/nodes/{node_id}/resources/{resource_id}")
async def patch_node_resource(
    node_id: str, resource_id: str, payload: NodeResourcePatch, request: Request, session: SessionDep,
):
    node = await require_entity(session, LearningNode, node_id)
    await _require_owned_learning_node(session, node, active=True)
    fields = payload.model_dump(exclude_unset=True, exclude={"expected_revision"})
    if "url" in fields:
        fields["url"] = _normalize_resource_url(fields["url"], request)
    if not fields:
        raise AppError("INPUT_INVALID", "At least one resource field must be provided.", 422)
    try:
        result = await session.execute(update(LearningNodeResource).where(
            LearningNodeResource.id == resource_id,
            LearningNodeResource.node_id == node_id,
            LearningNodeResource.revision == payload.expected_revision,
        ).values(**fields, revision=LearningNodeResource.revision + 1, updated_at=utcnow())
            .execution_options(synchronize_session=False))
        if result.rowcount != 1:
            exists = await session.scalar(select(LearningNodeResource.id).where(
                LearningNodeResource.id == resource_id, LearningNodeResource.node_id == node_id,
            ))
            if exists is None:
                raise AppError("NOT_FOUND", "Learning node resource was not found.", 404)
            raise AppError("REVISION_CONFLICT", "This resource changed; reload before saving.", 409)
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError("NODE_RESOURCE_EXISTS", "This resource URL is already saved for the node.", 409) from exc
    resource = await session.get(LearningNodeResource, resource_id)
    return serialize(resource)


@router.delete("/nodes/{node_id}/resources/{resource_id}", status_code=204)
async def delete_node_resource(
    node_id: str, resource_id: str, session: SessionDep, expected_revision: int = Query(ge=1),
):
    node = await require_entity(session, LearningNode, node_id)
    await _require_owned_learning_node(session, node, active=True)
    result = await session.execute(delete(LearningNodeResource).where(
        LearningNodeResource.id == resource_id,
        LearningNodeResource.node_id == node_id,
        LearningNodeResource.revision == expected_revision,
    ).execution_options(synchronize_session=False))
    if result.rowcount != 1:
        exists = await session.scalar(select(LearningNodeResource.id).where(
            LearningNodeResource.id == resource_id, LearningNodeResource.node_id == node_id,
        ))
        if exists is None:
            raise AppError("NOT_FOUND", "Learning node resource was not found.", 404)
        raise AppError("REVISION_CONFLICT", "This resource changed; reload before deleting.", 409)
    await session.commit()
    return Response(status_code=204)


class CandidateNode(InputModel):
    client_key: str = Field(min_length=1, max_length=100)
    node_id: str | None = Field(default=None, max_length=36)
    title: str = Field(min_length=1, max_length=200)
    objective: Text
    knowledge_points: list[str] = Field(default_factory=list, max_length=100)


class CandidateEdge(InputModel):
    source_key: str = Field(min_length=1, max_length=100)
    target_key: str = Field(min_length=1, max_length=100)
    kind: str


class GraphCandidate(InputModel):
    base_version_id: str | None = None
    nodes: list[CandidateNode] = Field(min_length=1, max_length=200)
    edges: list[CandidateEdge] = Field(default_factory=list, max_length=500)


class GraphDecision(InputModel):
    decision: str
    expected_active_version_id: str | None = None
    goal: Text | None = None


class GraphGenerate(InputModel):
    goal: Text
    base_version_id: str | None = None
    session_id: str | None = None


class SelfReport(InputModel):
    node_revision_id: str
    level: str
    notes: str = Field(default="", max_length=20_000)
    expected_revision: int = Field(ge=0)
    scope: str | None = Field(default=None, max_length=64)


class AssessmentRequest(InputModel):
    node_revision_id: str
    session_id: str
    attempt_ids: list[str] = Field(default_factory=list, max_length=50)


class AssessmentDecision(InputModel):
    decision: str
    expected_revision: int = Field(ge=1)


class MasteryDecision(InputModel):
    decision: str
    expected_revision: int = Field(ge=0)
    scope: str | None = Field(default=None, max_length=64)


def _check_dag(keys: set[str], edges: list[CandidateEdge], kind: str):
    selected = [edge for edge in edges if edge.kind == kind]
    parent = {}
    graph = {key: [] for key in keys}
    for edge in selected:
        if edge.source_key not in keys or edge.target_key not in keys or edge.source_key == edge.target_key:
            raise AppError("GRAPH_INVALID", "Edges must reference distinct nodes in this candidate.", 422)
        graph[edge.source_key].append(edge.target_key)
        if kind == "contains":
            if edge.target_key in parent and parent[edge.target_key] != edge.source_key:
                raise AppError("GRAPH_INVALID", "A node can have only one contains parent.", 422)
            parent[edge.target_key] = edge.source_key
    active, done = set(), set()

    def visit(key):
        if key in active:
            raise AppError("GRAPH_INVALID", f"{kind} edges must be acyclic.", 422)
        if key in done:
            return
        active.add(key)
        for target in graph[key]:
            visit(target)
        active.remove(key)
        done.add(key)

    for key in keys:
        visit(key)


async def _version_detail(session, version: LearningGraphVersion):
    from src.learning.planning import is_planning_managed, require_planning_version_access

    await require_planning_version_access(session, version)
    graph = await session.get(LearningGraph, version.graph_id)
    space = await session.get(Space, graph.space_id) if graph else None
    members = list(await session.scalars(select(GraphVersionNode).where(
        GraphVersionNode.graph_version_id == version.id
    ).order_by(GraphVersionNode.position)))
    edges = list(await session.scalars(select(GraphEdge).where(GraphEdge.graph_version_id == version.id)))
    _user, _workspace = await ensure_identity(session)
    nodes = []
    for member in members:
        revision = await session.get(LearningNodeRevision, member.node_revision_id)
        # The map view always shows the Project scope of the node's own Project.
        node = await session.get(LearningNode, member.node_id)
        project_id = node.project_id if node else (space.project_id if space else "")
        mastery = await session.scalar(select(MasteryState).where(
            MasteryState.user_id == _user.id, MasteryState.node_id == member.node_id,
            MasteryState.project_id == project_id,
            MasteryState.competency_version == revision.competency_version,
            MasteryState.scope_key == project_scope(project_id),
        ))
        nodes.append({"client_key": member.node_id, "node_id": member.node_id,
                      "node_revision_id": revision.id, "title": revision.title,
                      "objective": revision.objective, "knowledge_points": revision.knowledge_points,
                      "competency_version": revision.competency_version, "position": member.position,
                      "mastery": {"level": mastery.level if mastery else "unknown",
                                  "revision": mastery.revision if mastery else 0,
                                  "scope": project_scope(project_id)}})
    return {**serialize(version), "planning_managed": await is_planning_managed(session, version.id), "nodes": nodes,
            "edges": [{"source_node_id": edge.source_node_id, "target_node_id": edge.target_node_id,
                       "kind": edge.kind} for edge in edges]}


async def _get_graph_for_space(session, space_id: str):
    space = await require_owned_space(session, space_id)
    if "learning" not in space.capabilities:
        raise AppError("SPACE_CAPABILITY_DISABLED", "Learning is not enabled in this Space.", 409)
    graph = await session.scalar(select(LearningGraph).where(LearningGraph.space_id == space_id))
    if graph is None:
        project = await require_entity(session, Project, space.project_id)
        graph = LearningGraph(space_id=space_id, workspace_id=project.workspace_id,
                              title=project.title, goal="", origin="unknown", active_version_id=None)
        session.add(graph)
        await session.flush()
    return space, graph


@router.get("/spaces/{space_id}/graph")
async def get_graph(space_id: str, session: SessionDep):
    _space, graph = await _get_graph_for_space(session, space_id)
    versions = list(await session.scalars(select(LearningGraphVersion).where(
        LearningGraphVersion.graph_id == graph.id
    ).order_by(LearningGraphVersion.version.desc())))
    active = await session.get(LearningGraphVersion, graph.active_version_id) if graph.active_version_id else None
    details = await _visible_graph_versions(session, versions)
    active_detail = next((value for value in details if active and value["id"] == active.id), None)
    graph_value = serialize(graph)
    if active and active_detail is None:
        graph_value["goal"] = ""
    return {"graph": graph_value, "active_version": active_detail, "versions": details}


async def _visible_graph_versions(session, versions):
    values = []
    for version in versions:
        try:
            values.append(await _version_detail(session, version))
        except AppError as exc:
            if exc.code not in {"CONTENT_LIFECYCLE_CLOSED", "CONTENT_LIFECYCLE_READ_ONLY"}:
                raise
    return values


@router.get("/graphs/{graph_id}/versions")
async def graph_versions(graph_id: str, session: SessionDep):
    await _require_owned_graph(session, graph_id)
    versions = await session.scalars(select(LearningGraphVersion).where(
        LearningGraphVersion.graph_id == graph_id
    ).order_by(LearningGraphVersion.version.desc()))
    return await _visible_graph_versions(session, versions)


@router.post("/graphs/{graph_id}/versions", status_code=201)
async def submit_graph_candidate(graph_id: str, payload: GraphCandidate, session: SessionDep):
    # Public callers cannot select the trusted background-model branch.
    async with write_transaction(session):
        return await create_graph_candidate(graph_id, payload, session, source="manual")


async def _candidate_revisions(session, version_ids):
    if not version_ids:
        return {}
    rows = await session.execute(select(GraphVersionNode.graph_version_id, LearningNodeRevision).join(
        LearningNodeRevision, LearningNodeRevision.id == GraphVersionNode.node_revision_id
    ).where(GraphVersionNode.graph_version_id.in_(version_ids)))
    return {(version_id, revision.node_id): revision for version_id, revision in rows}


def _same_competency(revision, candidate):
    return (revision is not None and revision.objective == candidate.objective
            and revision.knowledge_points == candidate.knowledge_points)


async def validate_graph_candidate(session, payload, *, graph_id: str, project_id: str) -> None:
    """Check graph structure and stable node identities without creating rows."""
    keys = [node.client_key for node in payload.nodes]
    if len(set(keys)) != len(keys) or any(edge.kind not in {"contains", "prerequisite"} for edge in payload.edges):
        raise AppError("GRAPH_INVALID", "Candidate keys and edge types must be valid and unique.", 422)
    if len({(edge.source_key, edge.target_key, edge.kind) for edge in payload.edges}) != len(payload.edges):
        raise AppError("GRAPH_INVALID", "Duplicate edges are not allowed.", 422)
    key_set = set(keys)
    if any(edge.source_key not in key_set or edge.target_key not in key_set for edge in payload.edges):
        raise AppError("GRAPH_INVALID", "Edges must reference nodes in the candidate.", 422)
    for kind in ("contains", "prerequisite"):
        _check_dag(key_set, payload.edges, kind)
    supplied_ids = {node.node_id for node in payload.nodes if node.node_id}
    if len(supplied_ids) != sum(bool(node.node_id) for node in payload.nodes):
        raise AppError("GRAPH_INVALID", "A stable node identity can appear only once.", 422)
    if supplied_ids:
        owned_ids = set(await session.scalars(select(LearningNode.id).where(
            LearningNode.id.in_(supplied_ids), LearningNode.graph_id == graph_id,
            LearningNode.project_id == project_id,
        )))
        if supplied_ids != owned_ids:
            raise AppError("GRAPH_INVALID", "Node identity must belong to this Graph.", 422)


async def create_graph_candidate(graph_id: str, payload: GraphCandidate, session: SessionDep, *,
                                 source: str = "manual", commit: bool = True, source_version=None):
    graph = await require_entity(session, LearningGraph, graph_id)
    if source == "manual":
        space = await require_owned_space(session, graph.space_id, active=True)
    else:
        # The existing background completion path keeps its original contract.
        space = await require_entity(session, Space, graph.space_id)
        await require_entity(session, Project, space.project_id)
    await lock_project(session, space.project_id)
    await session.refresh(graph)
    await validate_graph_candidate(session, payload, graph_id=graph.id, project_id=space.project_id)
    if source == "manual":
        await session.refresh(space)
        await require_owned_space(session, space.id, active=True)
    if payload.base_version_id:
        base = await session.get(LearningGraphVersion, payload.base_version_id)
        if not base or base.graph_id != graph.id or base.status != "confirmed":
            raise AppError("GRAPH_INVALID", "Base version must be confirmed in this Graph.", 422)
        from src.learning.planning import require_planning_version_access

        await require_planning_version_access(session, base, reference=True)
    source_id = None
    if (source_version and source_version.graph_id == graph.id and source_version.status == "draft"
            and source_version.base_version_id == payload.base_version_id):
        source_id = source_version.id
    baselines = await _candidate_revisions(session, [key for key in (payload.base_version_id, source_id) if key])
    await session.flush()
    version_num = int(await session.scalar(select(func.coalesce(func.max(LearningGraphVersion.version), 0)).where(
        LearningGraphVersion.graph_id == graph.id
    )) or 0) + 1
    version = LearningGraphVersion(graph_id=graph.id, version=version_num, status="draft",
                                   source=source, base_version_id=payload.base_version_id)
    session.add(version)
    await session.flush()
    mapped = {}
    _user, _workspace = await ensure_identity(session)
    for position, raw in enumerate(payload.nodes):
        node = await session.get(LearningNode, raw.node_id) if raw.node_id else None
        if node is None:
            node = LearningNode(graph_id=graph.id, project_id=space.project_id)
            session.add(node)
            await session.flush()
            competency_version, revision_num = 1, 1
            revision = LearningNodeRevision(node_id=node.id, revision=revision_num,
                competency_version=competency_version, title=raw.title, objective=raw.objective,
                knowledge_points=raw.knowledge_points)
            create_revision = True
        else:
            base_revision = baselines.get((payload.base_version_id, node.id))
            source_revision = baselines.get((source_id, node.id))
            matching = next((item for item in (base_revision, source_revision) if _same_competency(item, raw)), None)
            if matching and matching.title == raw.title:
                revision = matching
                create_revision = False
            else:
                latest_revision, latest_competency = (await session.execute(select(
                    func.coalesce(func.max(LearningNodeRevision.revision), 0),
                    func.coalesce(func.max(LearningNodeRevision.competency_version), 0),
                ).where(LearningNodeRevision.node_id == node.id))).one()
                competency_version = matching.competency_version if matching else latest_competency + 1
                revision = LearningNodeRevision(node_id=node.id, revision=latest_revision + 1,
                    competency_version=competency_version, title=raw.title, objective=raw.objective,
                    knowledge_points=raw.knowledge_points)
                create_revision = True
        if create_revision:
            session.add(revision)
            await session.flush()
        mapped[raw.client_key] = node.id
        session.add(GraphVersionNode(graph_version_id=version.id, node_id=node.id,
                                     node_revision_id=revision.id, position=position))
    # Edges have composite FKs to version members, so persist the members first.
    await session.flush()
    for edge in payload.edges:
        session.add(GraphEdge(graph_version_id=version.id, source_node_id=mapped[edge.source_key],
                              target_node_id=mapped[edge.target_key], kind=edge.kind))
    if source == "manual":
        await retain_project_content(session, "graph", graph.id, space.project_id)
    if commit:
        await session.commit()
    else:
        await session.flush()
    return await _version_detail(session, version)


@router.post("/graph-versions/{version_id}/decision")
async def decide_graph(version_id: str, payload: GraphDecision, session: SessionDep):
    from src.learning.planning import is_planning_managed

    async with write_transaction(session):
        version = await require_entity(session, LearningGraphVersion, version_id)
        await _require_owned_graph(session, version.graph_id, require_space=True, active_space=True)
        if await is_planning_managed(session, version.id):
            raise AppError("PLANNING_DECISION_REQUIRED", "此候选由路线共创管理，请打开路线共创并通过规划工作区确认。", 409)
        return await decide_graph_version(version_id, payload, session)


async def decide_graph_version(version_id: str, payload: GraphDecision, session, *, commit: bool = True):
    version = await require_entity(session, LearningGraphVersion, version_id)
    graph = await require_entity(session, LearningGraph, version.graph_id)
    space = await require_owned_space(session, graph.space_id, active=True)
    await lock_project(session, space.project_id)
    await session.refresh(version)
    await session.refresh(graph)
    from src.learning.planning import require_planning_version_access

    await require_planning_version_access(session, version, reference=True)
    if version.goal is not None and payload.goal is not None and payload.goal.strip() != version.goal:
        raise AppError("VERSION_CONFLICT", "规划候选目标已冻结，请先创建新候选再确认。", 409)
    if payload.decision not in {"confirm", "reject"}:
        raise AppError("INPUT_INVALID", "Decision must be confirm or reject.", 422)
    if version.status == "confirmed" and graph.active_version_id == version.id and payload.decision == "confirm":
        if version.goal is None and payload.goal and payload.goal.strip() and graph.goal != payload.goal.strip():
            graph.goal = payload.goal.strip()
            await session.commit()
        return await _version_detail(session, version)
    if version.status == "rejected" and payload.decision == "reject":
        return await _version_detail(session, version)
    if version.status != "draft":
        raise AppError("VERSION_CONFLICT", "This graph version already has a different decision.", 409)
    if graph.active_version_id != payload.expected_active_version_id or version.base_version_id != graph.active_version_id:
        raise AppError("VERSION_CONFLICT", "The active graph changed after this candidate was prepared.", 409)
    if payload.decision == "confirm":
        graph.active_version_id = version.id
        if version.goal is not None:
            graph.goal = version.goal
        elif payload.goal and payload.goal.strip():
            graph.goal = payload.goal.strip()
        version.status = "confirmed"
        await retain_project_content(session, "graph", graph.id, space.project_id)
    else:
        version.status = "rejected"
    if commit:
        await session.commit()
    else:
        await session.flush()
    return await _version_detail(session, version)


@router.post("/graphs/{graph_id}/generate", status_code=201)
async def generate_graph(graph_id: str, payload: GraphGenerate, session: SessionDep):
    async with write_transaction(session):
        return await _generate_graph(graph_id, payload, session)


async def _generate_graph(graph_id: str, payload: GraphGenerate, session: SessionDep):
    graph, space = await _require_owned_graph(
        session, graph_id, require_space=True, active_space=True,
    )
    if payload.base_version_id != graph.active_version_id:
        raise AppError("VERSION_CONFLICT", "Refresh the active graph before generating a candidate.", 409)
    focus = None
    if payload.session_id:
        focus = {"kind": "space", "space_id": space.id}
    snapshot = await freeze_context(session, space.project_id, space.id, payload.session_id, focus, source="graph_generation")
    agent = await resolve_agent(session, "tutor")
    run = await create_run(session, space.project_id, "graph_generate", {
        "graph_id": graph.id, "goal": payload.goal, "base_version_id": payload.base_version_id,
        "session_id": payload.session_id,
    }, session_id=payload.session_id, context_snapshot_id=snapshot.id, agent_definition_id=agent.id)
    await session.commit()
    return serialize(run)


@router.get("/nodes/{node_id}/mastery")
async def get_mastery(node_id: str, node_revision_id: str, session: SessionDep, scope: str | None = None):
    node = await require_entity(session, LearningNode, node_id)
    user, workspace = await _require_owned_learning_node(session, node)
    revision = await session.get(LearningNodeRevision, node_revision_id)
    if not revision or revision.node_id != node_id:
        raise AppError("NOT_FOUND", "Node revision was not found.", 404)
    scope_key = await resolve_mastery_scope(session, workspace, node, scope)
    state = await session.scalar(select(MasteryState).where(MasteryState.user_id == user.id,
        MasteryState.project_id == node.project_id, MasteryState.node_id == node.id,
        MasteryState.competency_version == revision.competency_version,
        MasteryState.scope_key == scope_key))
    assessments = await session.scalars(select(Assessment).where(
        Assessment.project_id == node.project_id, Assessment.node_id == node.id,
        Assessment.node_revision_id == revision.id).order_by(Assessment.created_at.desc()))
    proposals = await session.scalars(select(MasteryProposal).where(
        MasteryProposal.node_id == node.id, MasteryProposal.competency_version == revision.competency_version,
        MasteryProposal.status == "pending"))
    return {"state": {"level": state.level if state else "unknown", "revision": state.revision if state else 0,
                       "competency_version": revision.competency_version},
            "scope": scope_key,
            "node_revision": {"id": revision.id, "title": revision.title, "objective": revision.objective,
                              "knowledge_points": revision.knowledge_points,
                              "competency_version": revision.competency_version},
            "assessments": [serialize(x) for x in await visible_content(session, "evidence", assessments)],
            "proposals": [serialize(x) for x in await visible_content(session, "mastery_proposal", proposals, action="reference")]}


@router.patch("/nodes/{node_id}/mastery")
async def report_mastery(node_id: str, payload: SelfReport, session: SessionDep):
    async with write_transaction(session):
        return await _report_mastery(node_id, payload, session)


async def _report_mastery(node_id: str, payload: SelfReport, session: SessionDep):
    node = await require_entity(session, LearningNode, node_id)
    user, workspace = await _require_owned_learning_node(session, node, active=True)
    revision = await session.get(LearningNodeRevision, payload.node_revision_id)
    if not revision or revision.node_id != node_id or payload.level not in LEVELS:
        raise AppError("INPUT_INVALID", "Mastery level or node revision is invalid.", 422)
    scope_key = await resolve_mastery_scope(session, workspace, node, payload.scope)
    await lock_project(session, node.project_id)
    state = await session.scalar(select(MasteryState).where(MasteryState.user_id == user.id,
        MasteryState.project_id == node.project_id, MasteryState.node_id == node.id,
        MasteryState.competency_version == revision.competency_version,
        MasteryState.scope_key == scope_key))
    actual = state.revision if state else 0
    if actual != payload.expected_revision:
        raise AppError("MASTERY_CONFLICT", "Mastery changed in another view.", 409)
    assessment = Assessment(project_id=node.project_id, node_id=node.id, node_revision_id=revision.id,
        session_id=None, attempt_id=None, context_snapshot_id=None, kind="self_report",
        findings={"level": payload.level, "notes": payload.notes, "source": "user_self_report",
                  "scope": scope_key},
        source_run_id=None, confirmed_by_user=True, confirmation_revision=1,
        confirmed_at=datetime.now(timezone.utc).isoformat())
    session.add(assessment)
    if state:
        state.level, state.revision, state.source = payload.level, state.revision + 1, "self_report"
        state.confirmed_at = assessment.confirmed_at
    else:
        state = MasteryState(user_id=user.id, project_id=node.project_id, node_id=node.id,
            competency_version=revision.competency_version, scope_key=scope_key, level=payload.level,
            revision=1, source="self_report", confirmed_at=assessment.confirmed_at)
        session.add(state)
    await session.commit()
    return await get_mastery(node_id, revision.id, session, scope_key)


@router.post("/nodes/{node_id}/assessments", status_code=201)
async def assess_node(node_id: str, payload: AssessmentRequest, session: SessionDep):
    async with write_transaction(session):
        return await _assess_node(node_id, payload, session)


async def _assess_node(node_id: str, payload: AssessmentRequest, session: SessionDep):
    node = await require_entity(session, LearningNode, node_id)
    await _require_owned_learning_node(session, node, active=True)
    revision = await session.get(LearningNodeRevision, payload.node_revision_id)
    theme = await session.get(Session, payload.session_id)
    graph = await session.get(LearningGraph, node.graph_id)
    if (not revision or revision.node_id != node.id or not theme or theme.project_id != node.project_id
            or not graph or theme.space_id != graph.space_id):
        raise AppError("CONTEXT_UNAVAILABLE", "Assessment context is unavailable.", 404)
    await require_owned_space(session, theme.space_id, active=True)
    await require_content_access(session, "session", theme, action="reference")
    attempts = list(await session.scalars(select(PracticeAttempt).where(
        PracticeAttempt.id.in_(payload.attempt_ids), PracticeAttempt.status.in_(["succeeded", "failed"])
    ))) if payload.attempt_ids else []
    invalid_attempt = False
    for attempt in attempts:
        from src.models import Practice

        practice = await session.get(Practice, attempt.practice_id)
        invalid = (not practice or practice.project_id != node.project_id or practice.space_id != theme.space_id
                   or practice.node_id != node.id or practice.node_revision_id != revision.id)
        invalid_attempt = invalid_attempt or invalid
        if not invalid:
            from src.practices.service import require_attempt_access

            await require_attempt_access(session, attempt, practice, action="reference")
    if len(attempts) != len(set(payload.attempt_ids)) or invalid_attempt:
        raise AppError("INPUT_INVALID", "Attempts must belong to the selected learning node.", 422)
    saved_focus = theme.current_focus or {}
    version_id = (saved_focus.get("graph_version_id") if saved_focus.get("node_id") == node.id
                  and saved_focus.get("node_revision_id") == revision.id else graph.active_version_id)
    focus = {"kind": "node", "graph_version_id": version_id,
             "node_id": node.id, "node_revision_id": revision.id}
    snapshot = await freeze_context(session, node.project_id, theme.space_id, theme.id, focus)
    agent = await resolve_agent(session, "tutor")
    run = await create_run(session, node.project_id, "mastery_assess", {
        "node_id": node.id, "node_revision_id": revision.id, "attempt_ids": payload.attempt_ids,
    }, session_id=theme.id, context_snapshot_id=snapshot.id, agent_definition_id=agent.id)
    await session.commit()
    return serialize(run)


@router.get("/assessments")
async def list_assessments(session: SessionDep, confirmed_only: bool = False):
    _user, workspace = await ensure_identity(session)
    query = select(Assessment).join(Project, Project.id == Assessment.project_id).where(
        Project.workspace_id == workspace.id,
    ).order_by(Assessment.created_at.desc())
    if confirmed_only:
        query = query.where(Assessment.confirmed_by_user.is_(True))
    rows = list(await session.scalars(query))
    return [serialize(row) for row in await visible_content(session, "evidence", rows, action="reference" if confirmed_only else "read")]


@router.post("/assessments/{assessment_id}/decision")
async def decide_assessment(assessment_id: str, payload: AssessmentDecision, session: SessionDep):
    from src.memory.service import MemoryLease

    async with MemoryLease(session.bind), write_transaction(session):
        return await _decide_assessment(assessment_id, payload, session)


async def _decide_assessment(assessment_id, payload, session):
    assessment = await require_entity(session, Assessment, assessment_id)
    await require_owned_project(session, assessment.project_id, active=True)
    await require_content_access(session, "evidence", assessment, action="write")
    if payload.decision not in {"confirm", "revoke"}:
        raise AppError("INPUT_INVALID", "Decision must be confirm or revoke.", 422)
    if assessment.confirmation_revision != payload.expected_revision:
        raise AppError("VERSION_CONFLICT", "Assessment permission changed.", 409)
    desired = payload.decision == "confirm"
    if assessment.confirmed_by_user != desired:
        assessment.confirmed_by_user = desired
        assessment.confirmation_revision += 1
        assessment.confirmed_at = datetime.now(timezone.utc).isoformat() if desired else None
    await session.commit()
    return serialize(assessment)


@router.post("/mastery-proposals/{proposal_id}/decision")
async def decide_mastery(proposal_id: str, payload: MasteryDecision, session: SessionDep):
    from src.memory.service import MemoryLease

    async with MemoryLease(session.bind), write_transaction(session):
        return await _decide_mastery(proposal_id, payload, session)


async def _decide_mastery(proposal_id, payload, session):
    proposal = await require_entity(session, MasteryProposal, proposal_id)
    node = await require_entity(session, LearningNode, proposal.node_id)
    user, workspace = await _require_owned_learning_node(session, node, active=True)
    if payload.decision not in {"confirm", "reject"}:
        raise AppError("INPUT_INVALID", "Decision must be confirm or reject.", 422)
    if payload.decision == "confirm":
        assessment = await require_entity(session, Assessment, proposal.assessment_id)
        await require_content_access(session, "evidence", assessment, action="reference")
    scope_key = await resolve_mastery_scope(session, workspace, node, payload.scope)
    state = await session.scalar(select(MasteryState).where(MasteryState.user_id == user.id,
        MasteryState.project_id == node.project_id, MasteryState.node_id == node.id,
        MasteryState.competency_version == proposal.competency_version,
        MasteryState.scope_key == scope_key))
    actual = state.revision if state else 0
    desired = "confirmed" if payload.decision == "confirm" else "rejected"
    if proposal.status == desired:
        return serialize(proposal)
    if proposal.status != "pending" or actual != payload.expected_revision or actual != proposal.base_mastery_revision:
        raise AppError("MASTERY_CONFLICT", "The evidence or mastery state changed after this proposal.", 409)
    assessment = await require_entity(session, Assessment, proposal.assessment_id)
    await lock_project(session, node.project_id)
    if desired == "confirmed":
        assessment.confirmed_by_user = True
        assessment.confirmation_revision += 1
        assessment.confirmed_at = datetime.now(timezone.utc).isoformat()
        if state:
            state.level, state.source, state.revision = proposal.suggested_level, "tutor_assessment", state.revision + 1
            state.confirmed_at = assessment.confirmed_at
        else:
            state = MasteryState(user_id=user.id, project_id=node.project_id, node_id=node.id,
                competency_version=proposal.competency_version, scope_key=scope_key,
                level=proposal.suggested_level, revision=1, source="tutor_assessment",
                confirmed_at=assessment.confirmed_at)
            session.add(state)
    proposal.status = desired
    await session.commit()
    return serialize(proposal)


# Imported after legacy graph owners: planning delegates their validators and decisions.
from src.learning.planning import router as planning_router  # noqa: E402

router.include_router(planning_router)

from src.learning.activity_router import router as activity_router  # noqa: E402

router.include_router(activity_router)

from src.learning.handoffs import router as handoff_router  # noqa: E402

router.include_router(handoff_router)
