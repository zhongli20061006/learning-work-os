"""Resolve and freeze trusted local context before any asynchronous work is queued."""

from copy import deepcopy

from sqlalchemy import select

from src.errors import AppError
from src.identity.service import ensure_identity
from src.lifecycle.access import require_content_access
from src.memory.service import confirmed_for_project, memory_ref
from src.models import (
    Assessment,
    ContextSnapshot,
    GraphVersionNode,
    LearningGraph,
    LearningGraphVersion,
    LearningNodeRevision,
    MasteryState,
    Material,
    Practice,
    PracticeCodingConfig,
    Project,
    Session,
    Space,
    SpaceMaterial,
    Task,
)
from src.serialization import normalize_focus


async def validate_evidence_refs(session, project_id: str, assessment_ids: list[str] | None = None) -> list[dict]:
    """Resolve confirmed evidence without creating a context snapshot as a side effect."""
    project = await session.get(Project, project_id)
    if project is None:
        raise AppError("NOT_FOUND", "Project was not found.", 404)
    refs = []
    for assessment_id in dict.fromkeys(assessment_ids or []):
        assessment = await session.get(Assessment, assessment_id)
        source_project = await session.get(Project, assessment.project_id) if assessment else None
        if (not assessment or not source_project or source_project.workspace_id != project.workspace_id
                or not assessment.confirmed_by_user):
            raise AppError("CONTEXT_UNAVAILABLE", "Selected evidence is unavailable or not approved.", 409)
        await require_content_access(session, "evidence", assessment, action="reference")
        refs.append({"assessment_id": assessment.id, "confirmation_revision": assessment.confirmation_revision,
                     "kind": assessment.kind, "findings": assessment.findings})
    return refs


async def freeze_context(session, project_id: str, space_id: str | None = None,
                         session_id: str | None = None, focus: dict | None = None,
                         assessment_ids: list[str] | None = None,
                         source_references: list | None = None,
                         data_dir=None,
                         source: str = "user_action", *, include_memory: bool = True,
                         include_conversation: bool = False, verified_source_references=None,
                         reference_plan=None, persist: bool = True, memory_question: str | None = None) -> ContextSnapshot:
    project = await session.get(Project, project_id)
    if project is None:
        raise AppError("NOT_FOUND", "Project was not found.", 404)
    active_space = None
    active_session = None
    if session_id:
        active_session = await session.get(Session, session_id)
        if active_session is None or active_session.project_id != project_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Session does not belong to this project.", 404)
        if space_id is not None and space_id != active_session.space_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Session is bound to a different Space.", 409)
        await require_content_access(session, "session", active_session, action="reference")
        space_id = active_session.space_id
        active_space = await session.get(Space, space_id)
        focus = focus if focus is not None else active_session.current_focus
    elif space_id:
        active_space = await session.get(Space, space_id)
        if active_space is None or active_space.project_id != project_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Space does not belong to this project.", 404)
    planning = None
    if active_session:
        from src.learning.planning import resolve_planning_context

        planning = await resolve_planning_context(session, active_session, write=persist)
        if planning is not None:
            # Planning Sessions have a fixed server-resolved scope. A caller cannot
            # turn one into a node Tutor/Work Session by submitting another focus.
            focus = {"kind": "space", "space_id": space_id}
    if not focus:
        focus = {"kind": "space", "space_id": space_id} if space_id else {"kind": "project"}
    if not isinstance(focus, dict):
        raise AppError("CONTEXT_UNAVAILABLE", "Focus must be an object.", 422)
    focus = normalize_focus(focus)
    kind = focus.get("kind")
    # A frozen focus is part of the trusted model context, so only the fields that
    # belong to this focus kind survive; everything else stays out of the snapshot.
    allowed = {"kind", "space_id"}
    allowed.update({
        "node": {"graph_version_id", "node_id", "node_revision_id"},
        "material": {"material_id", "path", "start_line", "end_line"},
        "practice": {"practice_id"},
        "task": {"task_id"},
    }.get(kind or "", ()))
    normalized_focus = {key: value for key, value in focus.items() if key in allowed}
    normalized_focus["kind"] = kind or ("space" if space_id else "project")
    normalized_focus.setdefault("space_id", space_id)
    resolved: dict = {"project": {"id": project.id, "title": project.title, "goal": project.goal}}
    if active_space:
        resolved["space"] = {"id": active_space.id, "name": active_space.name,
                              "capabilities": active_space.capabilities}
    if planning is not None:
        resolved["planning"] = planning
    activity = None
    if active_session and active_session.learning_activity_id:
        from src.models.learning_activity import LearningActivity

        activity = await session.get(LearningActivity, active_session.learning_activity_id)
        if not activity or activity.project_id != project_id or activity.space_id != space_id:
            raise AppError("CONTEXT_UNAVAILABLE", "The bound activity is unavailable.", 409)
        resolved["activity"] = {"id": activity.id, "kind": activity.kind,
                                "target": activity.canonical_target}

    if kind in (None, "project", "space"):
        if space_id and active_space is None:
            raise AppError("CONTEXT_UNAVAILABLE", "Space is unavailable.", 404)
    elif kind == "node":
        version_id, node_id = focus.get("graph_version_id"), focus.get("node_id")
        revision_id = focus.get("node_revision_id")
        member = await session.scalar(
            select(GraphVersionNode).where(GraphVersionNode.graph_version_id == version_id,
                                           GraphVersionNode.node_id == node_id)
        )
        version = await session.get(LearningGraphVersion, version_id) if version_id else None
        graph = await session.get(LearningGraph, version.graph_id) if version else None
        revision_id = revision_id or (member.node_revision_id if member else None)
        revision = await session.get(LearningNodeRevision, revision_id) if revision_id else None
        if (not member or not graph or graph.space_id != space_id or member.node_revision_id != revision_id
                or not revision or version.status != "confirmed"):
            raise AppError("CONTEXT_UNAVAILABLE", "Learning node is not in the selected Space version.", 404)
        from src.learning.planning import require_planning_version_access

        await require_planning_version_access(session, version, reference=True)
        resolved["node"] = {"node_id": node_id, "node_revision_id": revision.id,
                             "title": revision.title, "objective": revision.objective,
                             "knowledge_points": revision.knowledge_points,
                             "competency_version": revision.competency_version}
        if persist:
            user, _workspace = await ensure_identity(session)
            user_id = user.id
        else:
            from src.identity.service import get_default_workspace

            workspace = await get_default_workspace(session)
            user_id = workspace.owner_user_id if workspace else None
        mastery = await session.scalar(select(MasteryState).where(
            MasteryState.user_id == user_id,
            MasteryState.project_id == project_id,
            MasteryState.node_id == node_id,
            MasteryState.competency_version == revision.competency_version,
            MasteryState.scope_key == f"project:{project_id}",
        ))
        resolved["mastery"] = {"level": mastery.level if mastery else "unknown",
                                "revision": mastery.revision if mastery else 0}
        resolved["graph"] = {"id": graph.id, "goal": graph.goal,
                              "active_version_id": graph.active_version_id,
                              "bound_version_id": version.id}
        if active_session:
            normalized_focus.update(graph_version_id=version_id, node_id=node_id, node_revision_id=revision.id)
    elif kind == "material":
        material = await session.get(Material, focus.get("material_id"))
        if not material or material.project_id != project_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Material is unavailable in this project.", 404)
        await require_content_access(session, "material", material, action="reference")
        if active_space and not await session.scalar(select(SpaceMaterial.id).where(
            SpaceMaterial.space_id == active_space.id, SpaceMaterial.material_id == material.id
        )):
            raise AppError("CONTEXT_UNAVAILABLE", "Material is not linked to this Space.", 404)
        path = focus.get("path")
        entry = material.manifest.get(path) if isinstance(path, str) else None
        whole = not path and activity and activity.kind == "material" and activity.canonical_target.get("material_id") == material.id
        if whole:
            from src.materials.library import is_uploaded

            if is_uploaded(material):
                from src.materials.access import require_uploaded_read

                document, _ = await require_uploaded_read(session, material, space_id=space_id)
                resolved["material"] = {"id": material.id, "title": material.title,
                                        "source_sha256": document.source_sha256,
                                        "parse_result_id": document.current_parse_result_id}
            else:
                resolved["material"] = {"id": material.id, "title": material.title, "source_kind": "legacy_snapshot"}
        elif not entry:
            raise AppError("CONTEXT_UNAVAILABLE", "Material file is unavailable.", 404)
        start, end = focus.get("start_line"), focus.get("end_line")
        if whole and (start is not None or end is not None):
            raise AppError("CONTEXT_UNAVAILABLE", "A whole material has no file line locator.", 422)
        if start is not None and (not isinstance(start, int) or start < 1):
            raise AppError("CONTEXT_UNAVAILABLE", "Material line selection is invalid.", 422)
        if end is not None and (not isinstance(end, int) or end < (start or 1) or end > entry.get("line_count", 0)):
            raise AppError("CONTEXT_UNAVAILABLE", "Material line selection is invalid.", 422)
        if not whole:
            resolved["material"] = {"id": material.id, "title": material.title, "path": path,
                                    "sha256": entry["sha256"], "start_line": focus.get("start_line"),
                                    "end_line": focus.get("end_line")}
    elif kind == "practice":
        practice = await session.get(Practice, focus.get("practice_id"))
        if not practice or practice.project_id != project_id or (space_id and practice.space_id != space_id):
            raise AppError("CONTEXT_UNAVAILABLE", "Practice is unavailable in this Space.", 404)
        config = await session.get(PracticeCodingConfig, practice.id)
        # Tutor input must never contain the hidden reference answer or test source.
        resolved["practice"] = {"id": practice.id, "title": practice.title,
                                "instructions": practice.instructions, "starter_code": config.starter_code if config else ""}
        normalized_focus["practice_id"] = practice.id
    elif kind == "task":
        task = await session.get(Task, focus.get("task_id"))
        if not task or task.project_id != project_id or (space_id and task.space_id != space_id):
            raise AppError("CONTEXT_UNAVAILABLE", "Task is unavailable in this Space.", 404)
        await require_content_access(session, "task", task, action="reference")
        resolved["task"] = {"id": task.id, "title": task.title, "instructions": task.instructions,
                            "acceptance_criteria": task.acceptance_criteria, "status": task.status}
        normalized_focus["task_id"] = task.id
    else:
        raise AppError("CONTEXT_UNAVAILABLE", "Unsupported focus type.", 422)

    if (include_memory and activity and memory_question is not None and active_space
            and {"learning", "reading"}.intersection(active_space.capabilities)):
        from src.memory.retrieval import retrieve

        memories, resolved["memory_coverage"] = await retrieve(session, data_dir, memory_question,
            project_id=project_id, space_id=space_id, session_id=session_id, node_id=normalized_focus.get("node_id"))
    else:
        memories = await confirmed_for_project(session, project_id,
            session_id=session_id, node_id=normalized_focus.get("node_id"), data_dir=data_dir) if include_memory else []
    resolved["memory_refs"] = [memory_ref(memory) for memory in memories]
    resolved["confirmed_memory"] = [{"memory_id": memory.id, "revision": memory.revision,
                                      "layer": memory.layer, "content": memory.content,
                                      "origin": memory.origin} for memory in memories]

    refs = await validate_evidence_refs(session, project_id, assessment_ids)
    if verified_source_references is not None:
        resolved["source_references"] = deepcopy(verified_source_references)
        if reference_plan is not None:
            resolved["reference_plan"] = deepcopy(reference_plan)
    elif source_references:
        from src.materials.references import verify_source_references

        resolved["source_references"] = await verify_source_references(
            session, project_id=project_id, space_id=space_id,
            references=source_references, data_dir=data_dir,
        )
    from src.agents.dependencies import freeze_conversation, snapshot_material_ids

    conversation = await freeze_conversation(
        session, session_id=session_id, project_id=project_id, data_dir=data_dir,
    ) if session_id and include_conversation else {"version": 1, "messages": [], "excluded": [], "material_ids": [],
                          "memory_refs": [], "snapshot_ids": []}
    if active_session and include_conversation and kind == "node":
        from src.learning.handoffs import _hash, adopted_context

        try:
            handoff = await adopted_context(session, active_session, active_space, data_dir=data_dir)
        except AppError as error:
            resolved["learning_handoff_unavailable"] = error.code
        else:
            if handoff:
                resolved["learning_handoff"] = {"run_id": handoff["run_id"], "sha256": _hash(handoff)}
    resolved["conversation_context"] = conversation
    resolved["source_dependencies"] = {
        "version": 1,
        "material_ids": sorted(snapshot_material_ids(resolved, focus=normalized_focus)),
        "memory_refs": [*resolved["memory_refs"], *conversation["memory_refs"]],
        "snapshot_ids": conversation["snapshot_ids"],
    }
    snapshot = ContextSnapshot(
        project_id=project_id, space_id=space_id, session_id=session_id,
        scope="session" if session_id else "space" if space_id else "project",
        focus=normalized_focus, resolved_context=resolved, evidence_refs=refs, source=source,
    )
    if persist:
        session.add(snapshot)
        await session.flush()
    return snapshot
