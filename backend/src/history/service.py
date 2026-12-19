from __future__ import annotations

import base64
import binascii
import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import load_only

from src.errors import AppError
from src.identity.service import get_default_workspace
from src.learning.activities import TRANSFER_ORIGIN
from src.lifecycle.access import (
    MaterialRunBodyClosed,
    require_content_access,
    require_run_access,
    visible_content,
)
from src.models import (
    Artifact,
    ContentLifecycle,
    ContextSnapshot,
    ExecutionRun,
    GraphVersionNode,
    LearningGraph,
    LearningGraphAssociation,
    LearningGraphVersion,
    LearningNode,
    Practice,
    Project,
    Session,
    Space,
    Task,
    TaskAssociation,
)
from src.models.learning import LearningPlanRequest, LearningPlanSession, LearningPlanWorkspace
from src.models.learning_activity import LearningActivity, LearningActivityRequest
from src.serialization import normalize_focus

RUN_LABELS = {
    "chat": "对话运行",
    "node_practice_generate": "节点练习生成",
    "practice_review": "练习 AI 点评",
    "practice_assist": "练习 AI 协作",
    "coding": "代码执行",
    "python": "Python 练习",
    "exercise_generate": "生成练习",
    "exercise_hint": "练习提示",
    "graph_generate": "生成学习地图",
    "learning_handoff": "学习交接",
    "mastery_assess": "学习评估",
    "navigator": "学习建议",
    "proposal": "生成方案",
    "proposal_generate": "生成方案",
    "explain": "材料讲解",
    "material_parse": "材料解析",
}

SESSION_TYPES = {"session", "learning_session", "work_session"}


def _normal_time(value: str | None) -> str:
    if not value:
        return "0001-01-01T00:00:00.000000Z"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return value
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _cursor_key(item: dict, sort: str) -> tuple[str, str, str]:
    timestamp = item["created_at"] if sort.startswith("created_at") else item["updated_at"]
    return _normal_time(timestamp), item["type"], item["id"]


def _encode_cursor(context: dict, key: tuple[str, str, str]) -> str:
    payload = json.dumps({"v": 1, **context, "key": list(key)}, separators=(",", ":"), ensure_ascii=False)
    return base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str, context: dict) -> tuple[str, str, str]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        value = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        if not isinstance(value, dict):
            raise ValueError("invalid cursor payload")
        key = value.get("key")
        if (
            value.get("v") != 1
            or any(value.get(name) != expected for name, expected in context.items())
            or not isinstance(key, list)
            or len(key) != 3
            or not all(isinstance(part, str) for part in key)
        ):
            raise ValueError("invalid cursor shape")
        return key[0], key[1], key[2]
    except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError, binascii.Error) as error:
        raise AppError("INPUT_INVALID", "历史分页游标无效或已过期，请重新加载。", 400) from error


def _org_origin(project: Project, space: Space | None) -> dict:
    label = project.title
    if space:
        label = f"{project.title} / {space.name}"
    return {
        "project_id": project.id,
        "project_title": project.title,
        "space_id": space.id if space else None,
        "space_name": space.name if space else None,
        "label": label,
    }


def _route(view: str, *, project: Project | None = None, space: Space | None = None,
           session_id: str | None = None, item_id: str | None = None, tab: str | None = None) -> dict:
    return {
        "view": view,
        "project_id": project.id if project else None,
        "space_id": space.id if space else None,
        "session_id": session_id,
        "item_id": item_id,
        "tab": tab,
    }


def _session_view(item: Session, space: Space) -> str | None:
    focus = normalize_focus(item.current_focus) if isinstance(item.current_focus, dict) else {}
    focus_kind = focus.get("kind")
    if focus_kind in ("node", "practice", "assessment", "graph"):
        return "learning"
    capabilities = set(space.capabilities or [])
    if "learning" in capabilities and "work" not in capabilities:
        return "learning"
    if "work" in capabilities and "learning" not in capabilities:
        return "work"
    return None


async def _node_session_target(session, entry: Session, project: Project, space: Space) -> dict | None:
    focus = normalize_focus(entry.current_focus) if isinstance(entry.current_focus, dict) else {}
    return await _node_target(session, focus, project, space, entry.id)


async def _node_target(session, focus: dict, project: Project, space: Space, session_id=None) -> dict | None:
    if (focus.get("kind") != "node" or focus.get("context_unavailable")
            or focus.get("space_id", space.id) != space.id):
        return None
    node_id, version_id = focus.get("node_id"), focus.get("graph_version_id")
    revision_id = focus.get("node_revision_id")
    if (not isinstance(node_id, str) or not node_id
            or not isinstance(version_id, str) or not version_id
            or (revision_id is not None and not isinstance(revision_id, str))):
        return None
    member = await session.scalar(select(GraphVersionNode).join(
        LearningGraphVersion, LearningGraphVersion.id == GraphVersionNode.graph_version_id,
    ).join(
        LearningGraph, LearningGraph.id == LearningGraphVersion.graph_id,
    ).join(
        LearningNode, LearningNode.id == GraphVersionNode.node_id,
    ).where(
        GraphVersionNode.node_id == node_id,
        GraphVersionNode.graph_version_id == version_id,
        LearningGraphVersion.status == "confirmed",
        LearningGraph.space_id == space.id,
        LearningGraph.workspace_id == project.workspace_id,
        LearningNode.graph_id == LearningGraph.id,
        LearningNode.project_id == project.id,
    ))
    if not member or (revision_id is not None and revision_id != member.node_revision_id):
        return None
    version = await session.get(LearningGraphVersion, version_id)
    from src.learning.planning import require_planning_version_access

    try:
        await require_planning_version_access(session, version)
    except AppError as exc:
        if exc.code not in {"CONTENT_LIFECYCLE_CLOSED", "CONTENT_LIFECYCLE_READ_ONLY", "CONTEXT_UNAVAILABLE"}:
            raise
        return None
    return {
        **_route("learning", project=project, space=space, session_id=session_id, tab="map"),
        "node_id": node_id,
        "graph_version_id": version_id,
        "node_revision_id": member.node_revision_id,
    }


async def _planning_target(session, entry, project, space, *, version_id=None):
    binding = await session.get(LearningPlanSession, entry.id)
    if not binding:
        return None
    graph = await session.get(LearningGraph, binding.graph_id)
    if not graph or graph.workspace_id != project.workspace_id or graph.space_id != space.id:
        return None
    workspace = await session.get(LearningPlanWorkspace, graph.id)
    if version_id is None:
        if workspace and workspace.session_id == entry.id:
            version_id = workspace.candidate_version_id
        else:
            version_id = await session.scalar(select(LearningGraphVersion.id).join(LearningPlanRequest,
                LearningPlanRequest.result_refs["candidate_version_id"].as_string() == LearningGraphVersion.id,
            ).where(LearningPlanRequest.graph_id == graph.id, LearningPlanRequest.session_id == entry.id,
                    LearningPlanRequest.operation.in_(["candidate", "model-result"]),
                    LearningGraphVersion.graph_id == graph.id).order_by(LearningGraphVersion.version.desc()).limit(1))
            version_id = version_id or binding.started_from_version_id
    target = _route("learning", project=project, space=space, session_id=entry.id, tab="planning")
    if isinstance(version_id, str) and version_id:
        version = await session.get(LearningGraphVersion, version_id)
        if version and version.graph_id == graph.id:
            from src.learning.planning import require_planning_version_access

            try:
                await require_planning_version_access(session, version)
            except AppError as exc:
                if exc.code not in {"CONTENT_LIFECYCLE_CLOSED", "CONTENT_LIFECYCLE_READ_ONLY"}:
                    raise
            else:
                target["graph_version_id"] = version.id
    return target


async def _practice_run_target(session, run, project, spaces, source_session, input_practice_id, result_practice_id):
    if run.kind not in {"node_practice_generate", "practice_assist", "practice_review", "python", "hint", "exercise_hint"}:
        return None
    practice_id = result_practice_id if run.kind == "node_practice_generate" else input_practice_id
    if not isinstance(practice_id, str) or not practice_id:
        return None
    practice = await session.scalar(select(Practice).options(load_only(
        Practice.id, Practice.project_id, Practice.space_id, Practice.node_id, Practice.node_revision_id,
        Practice.title, Practice.source_run_id,
    )).where(Practice.id == practice_id, Practice.project_id == project.id))
    if not practice or practice.space_id not in spaces:
        return None
    if run.kind == "node_practice_generate" and practice.source_run_id != run.id:
        return None
    return await _practice_target(session, practice, project, spaces[practice.space_id],
                                  source_session, [run.context_snapshot_id])


async def _practice_target(session, practice, project, space, source_session, snapshot_ids=None):
    if space.project_id != project.id or "learning" not in (space.capabilities or []):
        return None
    try:
        await require_content_access(session, "practice", practice)
    except AppError as exc:
        if exc.code not in {"CONTENT_LIFECYCLE_CLOSED", "CONTENT_LIFECYCLE_READ_ONLY"}:
            raise
        return None
    source_focus = normalize_focus(source_session.current_focus) if source_session and isinstance(source_session.current_focus, dict) else {}
    sid = source_session.id if source_session and source_focus.get("kind") == "node" else None
    practice_sid = (source_session.id if source_session and source_focus.get("kind") == "practice"
                    and source_focus.get("practice_id") == practice.id else None)
    role = {"practice_session_id": practice_sid} if practice_sid else {}
    target = {**_route("learning", project=project, space=space, tab="practice"),
              "practice_id": practice.id, **role}
    snapshot_ids = list(snapshot_ids or [])
    if practice.source_run_id:
        snapshot_ids.append(await session.scalar(select(ExecutionRun.context_snapshot_id).where(
            ExecutionRun.id == practice.source_run_id, ExecutionRun.project_id == project.id)))
    for snapshot_id in dict.fromkeys(snapshot_ids):
        if not snapshot_id:
            continue
        # Select only routing facts. Hidden answers, files and snapshot bodies are never loaded.
        row = (await session.execute(select(
            ContextSnapshot.project_id, ContextSnapshot.space_id, ContextSnapshot.focus,
            ContextSnapshot.resolved_context["graph"]["bound_version_id"].as_string().label("version_id"),
            ContextSnapshot.resolved_context["node"]["node_id"].as_string().label("node_id"),
            ContextSnapshot.resolved_context["node"]["node_revision_id"].as_string().label("revision_id"),
        ).where(ContextSnapshot.id == snapshot_id))).first()
        if not row or row.project_id != project.id or row.space_id != space.id:
            continue
        focus = normalize_focus(row.focus) if isinstance(row.focus, dict) else {}
        if focus.get("kind") == "practice":
            if focus.get("practice_id") != practice.id:
                continue
            focus = {"kind": "node", "node_id": row.node_id, "node_revision_id": row.revision_id,
                     "graph_version_id": row.version_id, "space_id": space.id}
        if (focus.get("node_id") != practice.node_id or focus.get("node_revision_id") != practice.node_revision_id):
            continue
        node_target = await _node_target(session, focus, project, space, sid)
        if node_target:
            return {**node_target, "practice_id": practice.id, **role}
    # An old saved node Session is another explicit version source, never today's active map.
    if source_session and source_session.space_id == space.id:
        focus = normalize_focus(source_session.current_focus) if isinstance(source_session.current_focus, dict) else {}
        if focus.get("node_id") == practice.node_id and focus.get("node_revision_id") == practice.node_revision_id:
            node_target = await _node_target(session, focus, project, space, sid)
            if node_target:
                return {**node_target, "practice_id": practice.id, **role}
    return target


async def _run_source_scope(session, run, project, spaces, source_session, task, facts):
    """Use only stored origin identities, rejecting conflicting provenance."""
    candidates = set()
    unavailable = False
    if run.session_id:
        if source_session is None or source_session.project_id != project.id:
            unavailable = True
        else:
            candidates.add(source_session.space_id)
    if run.task_id:
        if task is None or task.project_id not in (None, project.id):
            unavailable = True
        elif task.space_id:
            candidates.add(task.space_id)
    snapshot = None
    if run.context_snapshot_id:
        snapshot = (await session.execute(select(
            ContextSnapshot.project_id, ContextSnapshot.space_id, ContextSnapshot.session_id, ContextSnapshot.focus,
        ).where(ContextSnapshot.id == run.context_snapshot_id))).first()
        if snapshot is None or snapshot.project_id != project.id:
            unavailable = True
        else:
            if snapshot.space_id:
                candidates.add(snapshot.space_id)
            if snapshot.session_id:
                snapshot_session = await session.get(Session, snapshot.session_id)
                if not snapshot_session or snapshot_session.project_id != project.id:
                    unavailable = True
                elif snapshot_session.space_id != snapshot.space_id:
                    return None, "RUN_SOURCE_CONFLICT"
            if snapshot.session_id and run.session_id and snapshot.session_id != run.session_id:
                return None, "RUN_SOURCE_CONFLICT"
    practice_id = None
    if facts and run.kind in {"node_practice_generate", "practice_assist", "practice_review", "python", "hint", "exercise_hint"}:
        practice_id = facts.result_practice_id if run.kind == "node_practice_generate" else facts.input_practice_id
    if practice_id:
        focus = normalize_focus(source_session.current_focus) if source_session and isinstance(source_session.current_focus, dict) else {}
        snapshot_focus = normalize_focus(snapshot.focus) if snapshot and isinstance(snapshot.focus, dict) else {}
        if any(value.get("kind") == "practice" and value.get("practice_id") != practice_id
               for value in (focus, snapshot_focus)):
            return None, "RUN_SOURCE_CONFLICT"
        practice = (await session.execute(select(Practice.project_id, Practice.space_id)
                                          .where(Practice.id == practice_id))).first()
        if not practice or practice.project_id != project.id:
            unavailable = True
        else:
            candidates.add(practice.space_id)
    if any(identifier not in spaces or spaces[identifier].project_id != project.id for identifier in candidates):
        unavailable = True
    if len(candidates) > 1:
        return None, "RUN_SOURCE_CONFLICT"
    if unavailable:
        return None, "RUN_SOURCE_UNAVAILABLE"
    return spaces[next(iter(candidates))] if candidates else None, None


def _item(
    *, identifier: str, kind: str, title: str, status: str, created_at: str,
    updated_at: str, origin: dict, relations: list[dict], detail_target: dict,
    can_continue: bool, search_values: tuple[str, ...] = (),
) -> dict:
    return {
        "id": identifier,
        "type": kind,
        "title": title,
        "status": status,
        "created_at": created_at,
        "updated_at": updated_at,
        "origin": origin,
        "relations": relations,
        "detail_target": detail_target,
        "can_continue": can_continue,
        "_search": " ".join((
            title, kind, status, origin.get("label", ""),
            *(relation.get("title", "") for relation in relations), *search_values,
        )).casefold(),
    }


async def _collect_items(session, workspace_id: str) -> list[dict]:
    projects = list(await session.scalars(select(Project).options(load_only(
        Project.id, Project.workspace_id, Project.title, Project.status, Project.lifecycle_state,
    )).where(
        Project.workspace_id == workspace_id,
        Project.lifecycle_state != "deleted",
    )))
    project_by_id = {item.id: item for item in projects}
    project_ids = set(project_by_id)
    spaces = list(await session.scalars(select(Space).options(load_only(
        Space.id, Space.project_id, Space.name, Space.capabilities, Space.status, Space.lifecycle_state,
    )).where(
        Space.project_id.in_(project_ids) if project_ids else Space.id == "",
        Space.lifecycle_state != "deleted",
    )))
    space_by_id = {item.id: item for item in spaces}

    items: list[dict] = []

    graphs = list(await session.scalars(select(LearningGraph).options(load_only(
        LearningGraph.id, LearningGraph.workspace_id, LearningGraph.space_id,
        LearningGraph.title, LearningGraph.goal, LearningGraph.origin,
        LearningGraph.created_at, LearningGraph.updated_at,
    )).where(
        LearningGraph.workspace_id == workspace_id,
        LearningGraph.space_id.is_(None),
    )))
    graph_ids = {item.id for item in graphs}
    graph_relations: dict[str, list[dict]] = {identifier: [] for identifier in graph_ids}
    if graph_ids:
        for association in await session.scalars(select(LearningGraphAssociation).where(
            LearningGraphAssociation.graph_id.in_(graph_ids),
        )):
            if association.project_id and association.project_id in project_by_id:
                project = project_by_id[association.project_id]
                graph_relations[association.graph_id].append({
                    "kind": "project", "id": project.id, "title": project.title,
                })
            elif association.space_id and association.space_id in space_by_id:
                space = space_by_id[association.space_id]
                project = project_by_id.get(space.project_id)
                if project:
                    graph_relations[association.graph_id].append({
                        "kind": "space", "id": space.id, "title": f"{project.title} / {space.name}",
                    })
    for graph in graphs:
        items.append(_item(
            identifier=graph.id,
            kind="learning_item",
            title=graph.title or "未命名学习内容",
            status="active",
            created_at=graph.created_at,
            updated_at=graph.updated_at,
            origin={"kind": graph.origin, "label": "独立 Learning"},
            relations=graph_relations[graph.id],
            detail_target=_route("learning", item_id=graph.id),
            can_continue=True,
            search_values=(graph.goal or "",),
        ))

    sessions = list(await session.scalars(select(Session).options(load_only(
        Session.id, Session.project_id, Session.space_id, Session.title, Session.status,
        Session.current_focus, Session.revision, Session.created_at, Session.updated_at, Session.learning_activity_id,
    )).where(
        Session.project_id.in_(project_ids) if project_ids else Session.id == "",
    )))
    lifecycle_by_id = {row.content_id: row for row in await session.scalars(
        select(ContentLifecycle).where(ContentLifecycle.kind == "session")
    )}
    session_targets: dict[str, dict] = {}
    activity_by_id = {activity.id: activity for activity in await session.scalars(
        select(LearningActivity).where(LearningActivity.project_id.in_(project_ids)))}
    session_activities = {}
    for entry in sessions:
        project = project_by_id.get(entry.project_id)
        space = space_by_id.get(entry.space_id)
        if not project or not space or space.project_id != project.id:
            continue
        activity = activity_by_id.get(entry.learning_activity_id)
        if activity and activity.project_id == project.id and activity.space_id == space.id:
            session_activities[entry.id] = activity
        else:
            activity = None
        lifecycle = lifecycle_by_id.get(entry.id)
        lifecycle_state = lifecycle.state if lifecycle else "active"
        redacted = lifecycle_state == "redacted"
        view = _session_view(entry, space)
        planning_target = await _planning_target(session, entry, project, space) if not redacted else None
        if planning_target or activity:
            view = "learning"
        kind = "learning_session" if view == "learning" else "work_session" if view == "work" else "session"
        can_continue = bool(
            view
            and entry.status != "completed"
            and lifecycle_state == "active"
            and project.status == "active"
            and project.lifecycle_state == "active"
            and space.status == "active"
            and space.lifecycle_state == "active"
        )
        detail_target = (
            _route(view, project=project, space=space, session_id=entry.id, tab="session")
            if view else {
                "view": None,
                "project_id": project.id,
                "space_id": space.id,
                "session_id": entry.id,
                "item_id": None,
                "tab": "session",
            }
        )
        node_target = await _node_session_target(session, entry, project, space)
        if node_target and not redacted:
            detail_target = node_target
        if planning_target:
            detail_target = planning_target
        focus = normalize_focus(entry.current_focus) if isinstance(entry.current_focus, dict) else {}
        if not redacted and focus.get("kind") == "practice":
            practice = await session.scalar(select(Practice).options(load_only(
                Practice.id, Practice.project_id, Practice.space_id, Practice.node_id, Practice.node_revision_id,
                Practice.title, Practice.source_run_id,
            )).where(
                Practice.id == focus.get("practice_id"), Practice.project_id == project.id, Practice.space_id == space.id))
            if practice:
                practice_target = await _practice_target(session, practice, project, space, entry)
                if practice_target:
                    detail_target = practice_target
        if redacted:
            detail_target = {"view": None, "project_id": project.id, "space_id": space.id}
        session_targets[entry.id] = detail_target
        items.append(_item(
            identifier=entry.id,
            kind=kind,
            title=entry.title or "未命名会话",
            status=entry.status,
            created_at=entry.created_at,
            updated_at=entry.updated_at,
            origin={"kind": "space", **_org_origin(project, space)},
            relations=[],
            detail_target=detail_target,
            can_continue=can_continue,
        ))
        items[-1].update(lifecycle_state=lifecycle_state,
                         lifecycle_revision=lifecycle.revision if lifecycle else 1,
                         session_revision=entry.revision, session_status=entry.status)
        if activity:
            items[-1].update(activity_id=activity.id, activity_kind=activity.kind)

    tasks = list(await session.scalars(select(Task).options(load_only(
        Task.id, Task.workspace_id, Task.project_id, Task.space_id, Task.session_id,
        Task.proposal_id, Task.creation_kind,
        Task.origin, Task.title, Task.status, Task.created_at, Task.updated_at,
    )).where(Task.workspace_id == workspace_id)))
    tasks = await visible_content(session, "task", tasks)
    task_ids = {item.id for item in tasks}
    task_relations: dict[str, list[dict]] = {identifier: [] for identifier in task_ids}
    if task_ids:
        for association in await session.scalars(select(TaskAssociation).where(
            TaskAssociation.task_id.in_(task_ids),
        )):
            project = project_by_id.get(association.project_id) if association.project_id else None
            space = space_by_id.get(association.space_id) if association.space_id else None
            if not project and space:
                project = project_by_id.get(space.project_id)
            if project and (not association.space_id or space):
                task_relations[association.task_id].append({
                    "kind": "space" if space else "project",
                    "id": space.id if space else project.id,
                    "title": f"{project.title} / {space.name}" if space else project.title,
                })
    for entry in tasks:
        project = project_by_id.get(entry.project_id) if entry.project_id else None
        space = space_by_id.get(entry.space_id) if entry.space_id else None
        if project and space and space.project_id == project.id:
            origin = {"kind": "proposal" if entry.creation_kind == "proposal" else entry.origin,
                      **_org_origin(project, space)}
            target = _route("work", project=project, space=space, tab="work")
            can_continue = bool(entry.status not in {"completed", "done"} and project.status == "active"
                                and project.lifecycle_state == "active" and space.status == "active"
                                and space.lifecycle_state == "active")
        else:
            relations = task_relations[entry.id]
            origin = {"kind": entry.origin, "label": relations[0]["title"] if relations else "独立 Work"}
            target = _route("work", item_id=entry.id)
            can_continue = entry.status not in {"completed", "done"}
        items.append(_item(
            identifier=entry.id,
            kind="task",
            title=entry.title or "未命名任务",
            status=entry.status,
            created_at=entry.created_at,
            updated_at=entry.updated_at,
            origin=origin,
            relations=task_relations[entry.id],
            detail_target=target,
            can_continue=can_continue,
            search_values=(entry.creation_kind,),
        ))

    run_rows = await session.scalars(select(ExecutionRun).options(load_only(
        ExecutionRun.id, ExecutionRun.project_id, ExecutionRun.kind, ExecutionRun.task_id,
        ExecutionRun.session_id, ExecutionRun.context_snapshot_id, ExecutionRun.status,
        ExecutionRun.input_data, ExecutionRun.created_at, ExecutionRun.updated_at,
    )).where(
        ExecutionRun.project_id.in_(project_ids) if project_ids else ExecutionRun.id == "",
    ))
    runs = []
    closed_material_runs = set()
    for run in run_rows:
        try:
            await require_run_access(session, run)
        except MaterialRunBodyClosed:
            closed_material_runs.add(run.id)
        except AppError as error:
            if error.code != "CONTENT_LIFECYCLE_CLOSED":
                raise
            continue
        runs.append(run)
    run_ids = [run.id for run in runs if run.id not in closed_material_runs]
    routing_facts = {row.id: row for row in (await session.execute(select(
        ExecutionRun.id,
        ExecutionRun.input_data["practice_id"].as_string().label("input_practice_id"),
        ExecutionRun.result["practice_id"].as_string().label("result_practice_id"),
        ExecutionRun.input_data["candidate_version_id"].as_string().label("input_candidate_id"),
        ExecutionRun.result["graph_version_id"].as_string().label("result_version_id"),
    ).where(ExecutionRun.id.in_(run_ids))))} if run_ids else {}
    task_by_id = {item.id: item for item in tasks}
    session_by_id = {item.id: item for item in sessions}
    transferred_from = {}
    for receipt in await session.scalars(select(LearningActivityRequest).where(
        LearningActivityRequest.space_id.in_(space_by_id), LearningActivityRequest.operation == TRANSFER_ORIGIN,
    )):
        theme = session_by_id.get(receipt.session_id)
        origin = activity_by_id.get(receipt.activity_id)
        if (theme and origin and origin.kind == "node" and origin.project_id == theme.project_id
                and origin.space_id == theme.space_id == receipt.space_id):
            transferred_from.setdefault(theme.id, {})[origin.canonical_target.get("graph_version_id")] = origin
    for entry in runs:
        project = project_by_id.get(entry.project_id)
        if not project:
            continue
        task = task_by_id.get(entry.task_id) if entry.task_id else None
        source_session = session_by_id.get(entry.session_id) if entry.session_id else None
        if not entry.session_id and entry.context_snapshot_id:
            snapshot_session_id = await session.scalar(select(ContextSnapshot.session_id).where(
                ContextSnapshot.id == entry.context_snapshot_id, ContextSnapshot.project_id == project.id))
            source_session = session_by_id.get(snapshot_session_id)
        if source_session and source_session.project_id != project.id:
            source_session = None
        if task and task.project_id not in (None, project.id):
            task = None
        facts = routing_facts.get(entry.id)
        source_space, source_reason = await _run_source_scope(
            session, entry, project, space_by_id, source_session, task, facts)
        body_closed = entry.id in closed_material_runs
        if body_closed:
            source_reason = "CONTENT_LIFECYCLE_CLOSED"
        run_label = RUN_LABELS.get(entry.kind, "运行记录")
        source_title = task.title if task else source_session.title if source_session else project.title
        title = f"{source_title or project.title} · {run_label}"
        if not task and not source_session:
            title = f"{project.title} · {run_label} · {_normal_time(entry.created_at)[:10]}"
        relations = []
        if task:
            relations.append({"kind": "task", "id": task.id, "title": task.title})
        if source_session:
            relations.append({"kind": "session", "id": source_session.id, "title": source_session.title})
        target = (
            session_targets[source_session.id]
            if source_session and source_session.id in session_targets
            else _route("work", project=project, space=space_by_id.get(task.space_id), tab="work")
            if task and task.space_id and space_by_id.get(task.space_id)
            else _route("projects", project=project)
        )
        activity = session_activities.get(source_session.id) if source_session else None
        origins = transferred_from.get(source_session.id) if source_session else None
        if not source_reason and source_space and entry.kind == "chat" and origins:
            frozen = await session.scalar(select(ContextSnapshot.focus).where(
                ContextSnapshot.id == entry.context_snapshot_id, ContextSnapshot.project_id == project.id,
                ContextSnapshot.space_id == source_space.id, ContextSnapshot.session_id == source_session.id,
            ))
            focus = normalize_focus(frozen) if isinstance(frozen, dict) else {}
            activity = origins.get(focus.get("graph_version_id"), activity)
            canonical = activity.canonical_target if activity else {}
            node_target = None
            if canonical.get("kind") == "node" and all(focus.get(key) == value for key, value in canonical.items()):
                node_target = await _node_target(session, focus, project, source_space, source_session.id)
            if node_target:
                target = node_target
            else:
                source_reason = "RUN_SOURCE_UNAVAILABLE"
        if not source_reason and source_space and not source_session and not task:
            snapshot_focus = await session.scalar(select(ContextSnapshot.focus).where(
                ContextSnapshot.id == entry.context_snapshot_id))
            normalized_focus = normalize_focus(snapshot_focus) if isinstance(snapshot_focus, dict) else {}
            target = await _node_target(session, normalized_focus, project, source_space)
            view = ("learning" if "learning" in source_space.capabilities
                    else "work" if "work" in source_space.capabilities else None)
            target = target or _route(view,
                                      project=project, space=source_space)
        if (not source_reason and entry.kind == "graph_generate" and source_session and facts
                and source_session.space_id in space_by_id):
            planning_target = await _planning_target(session, source_session, project,
                space_by_id[source_session.space_id], version_id=facts.result_version_id or facts.input_candidate_id or "")
            if planning_target:
                target = planning_target
        if facts and not source_reason:
            practice_target = await _practice_run_target(session, entry, project, space_by_id, source_session,
                facts.input_practice_id, facts.result_practice_id)
            if practice_target:
                target = practice_target
        if source_reason:
            target = {"view": None, "project_id": project.id, "space_id": None}
        items.append(_item(
            identifier=entry.id,
            kind="run",
            title=title,
            status=entry.status,
            created_at=entry.created_at,
            updated_at=entry.updated_at,
            origin={"kind": "space" if source_space else "project", **_org_origin(project, source_space)},
            relations=relations,
            detail_target={"kind": "run", "source": target, **({} if body_closed else {"run_id": entry.id})},
            can_continue=bool(not source_reason and (source_session or task)),
            search_values=(run_label,),
        ))
        if activity and not source_reason:
            items[-1].update(activity_id=activity.id, activity_kind=activity.kind)
        if source_reason:
            items[-1]["source_unavailable_reason"] = source_reason

    artifacts = list(await session.scalars(select(Artifact).options(load_only(
        Artifact.id, Artifact.project_id, Artifact.origin_space_id, Artifact.session_id,
        Artifact.task_id, Artifact.source_run_id, Artifact.title, Artifact.status,
        Artifact.visibility, Artifact.created_at, Artifact.updated_at,
    )).where(
        Artifact.project_id.in_(project_ids) if project_ids else Artifact.id == "",
        Artifact.visibility == "project",
    )))
    artifacts = await visible_content(session, "artifact", artifacts, action="read")
    for entry in artifacts:
        project = project_by_id.get(entry.project_id)
        if not project:
            continue
        space = space_by_id.get(entry.origin_space_id) if entry.origin_space_id else None
        if space and space.project_id != project.id:
            space = None
        items.append(_item(
            identifier=entry.id,
            kind="artifact",
            title=entry.title or "成果",
            status=entry.status,
            created_at=entry.created_at,
            updated_at=entry.updated_at,
            origin={"kind": "project", **_org_origin(project, space)},
            relations=[
                {"kind": "task", "id": entry.task_id, "title": task_by_id[entry.task_id].title}
                for _ in [0] if entry.task_id in task_by_id
            ],
            detail_target=_route("work", project=project, space=space, tab="work")
            if space else _route("projects", project=project),
            can_continue=bool(project.status == "active" and project.lifecycle_state == "active"
                              and (not space or (space.status == "active" and space.lifecycle_state == "active"))),
        ))
    return items


def _matches_filter(item: dict, type_filter: str) -> bool:
    if type_filter == "all":
        return True
    if type_filter == "learning":
        return (item["type"] in {"learning_item", "learning_session"}
                or item["type"] == "run" and item["detail_target"]["source"].get("view") == "learning")
    if type_filter == "work":
        return item["type"] in {"work_session", "task"}
    if type_filter == "session":
        return item["type"] in SESSION_TYPES
    return item["type"] == type_filter


async def _validate_history_scope(session, project_id: str | None, space_id: str | None):
    if space_id and not project_id:
        raise AppError("INPUT_INVALID", "按 Space 筛选历史记录时必须同时提供 Project。", 422)
    workspace = await get_default_workspace(session)
    if workspace is None:
        return None, None
    if not project_id:
        return None, None
    project = await session.scalar(select(Project).where(
        Project.id == project_id, Project.workspace_id == workspace.id,
    ))
    if not project:
        raise AppError("NOT_FOUND", "历史记录所属项目不存在或不可见。", 404)
    space = None
    if space_id:
        space = await session.scalar(select(Space).where(
            Space.id == space_id, Space.project_id == project.id,
        ))
        if not space:
            raise AppError("NOT_FOUND", "历史记录所属 Space 不存在或不属于该项目。", 404)
    return project, space


async def query_history(session, *, type_filter: str, query: str, sort: str,
                        cursor: str | None, limit: int,
                        project_id: str | None = None,
                        space_id: str | None = None,
                        activity_id: str | None = None, activity_kind: str | None = None) -> dict:
    workspace = await get_default_workspace(session)
    if workspace is None:
        return {"items": [], "next_cursor": None}
    project, space = await _validate_history_scope(session, project_id, space_id)
    context = {"type": type_filter, "q": query, "sort": sort,
               "project_id": project.id if project else None,
               "space_id": space.id if space else None, "activity_id": activity_id, "activity_kind": activity_kind}
    after = _decode_cursor(cursor, context) if cursor else None
    items = await _collect_items(session, workspace.id)
    filtered = [item for item in items if _matches_filter(item, type_filter)
                and (not project or (
                    item["origin"].get("project_id") == project.id
                    and (not space or item["origin"].get("space_id") == space.id)
                ))
                and (not activity_id or item.get("activity_id") == activity_id)
                and (not activity_kind or item.get("activity_kind") == activity_kind)
                and (not query or query.casefold() in item["_search"])]
    descending = sort.endswith("_desc")
    filtered.sort(key=lambda item: _cursor_key(item, sort), reverse=descending)
    if after:
        filtered = [item for item in filtered
                    if (_cursor_key(item, sort) < after if descending else _cursor_key(item, sort) > after)]
    has_more = len(filtered) > limit
    page = filtered[:limit]
    next_cursor = _encode_cursor(context, _cursor_key(page[-1], sort)) if has_more and page else None
    for item in page:
        item.pop("_search", None)
    return {"items": page, "next_cursor": next_cursor}
