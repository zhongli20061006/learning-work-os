"""Import legacy facts conservatively, without inference or model calls."""

import hashlib
import json
from uuid import UUID, uuid5

import sqlalchemy as sa
from alembic import op

revision = "20261009_0005_domain_backfill"
down_revision = "20261009_0004_domain_foundation"
branch_labels = None
depends_on = None

# These are migration constants, never imported from the changing application.
NAMESPACE = UUID("4aec2338-b65a-50ab-9234-35d8957a7783")
IMPORT_TIME = "2026-10-09T00:00:00+00:00"


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def stable_id(kind, *parts):
    return str(uuid5(NAMESPACE, canonical([kind, *parts])))


def rows(connection, table, order="id"):
    return list(connection.execute(sa.text(f'SELECT * FROM "{table}" ORDER BY {order}')).mappings())


def decode(value):
    return json.loads(value) if isinstance(value, str) else value


def insert(connection, table, **values):
    names = ", ".join(f'"{key}"' for key in values)
    placeholders = ", ".join(f":{key}" for key in values)
    connection.execute(sa.text(f'INSERT INTO "{table}" ({names}) VALUES ({placeholders})'), {
        key: canonical(value) if isinstance(value, (dict, list)) else value for key, value in values.items()
    })


def update(connection, table, identifier, **values):
    assignments = ", ".join(f'"{key}"=:{key}' for key in values)
    connection.execute(sa.text(f'UPDATE "{table}" SET {assignments} WHERE id=:row_id'), {
        "row_id": identifier,
        **{key: canonical(value) if isinstance(value, (dict, list)) else value for key, value in values.items()},
    })


def times(row=None):
    return {"created_at": row["created_at"] if row else IMPORT_TIME,
            "updated_at": row["updated_at"] if row else IMPORT_TIME}


def audit(connection, source_table, source_key, target_type, target_id, project_id=None,
          mapping_status="mapped", details=None, source=None):
    insert(connection, "domain_import_map", id=stable_id("import_map", source_table, source_key, target_type),
           source_table=source_table, source_key=source_key, target_type=target_type, target_id=target_id,
           project_id=project_id, mapping_status=mapping_status, details=details or {}, **times(source))


def upgrade():
    c = op.get_bind()
    user_id = stable_id("local_user", "default")
    workspace_id = stable_id("workspace", "default")
    insert(c, "local_user", id=user_id, name="Local user", **times())
    insert(c, "workspace", id=workspace_id, owner_user_id=user_id, name="Default workspace", **times())
    audit(c, "defaults", "local_user", "local_user", user_id)
    audit(c, "defaults", "workspace", "workspace", workspace_id)

    agent_ids = {}
    for role in ("tutor", "coder", "navigator"):
        agent_ids[role] = stable_id("agent_definition", role, 1)
        insert(c, "agent_definition", id=agent_ids[role], role=role, version=1,
               context_policy={"role": role, "exclude": ["solutions", "test_source", "candidate_memory"]},
               tool_policy={"native_execution": role == "coder", "user_initiated": True},
               prompt_purposes=[], status="active", **times())

    projects = {p["id"]: p for p in rows(c, "project")}
    spaces = {}
    graphs = {}
    for pid, project in projects.items():
        update(c, "project", pid, workspace_id=workspace_id, description="",
               status="completed" if project["stage"] == "completed" else "active")
        audit(c, "project", pid, "project", pid, pid,
              details={"active_roadmap_id": project["active_roadmap_id"], "stage": project["stage"]}, source=project)
        for preset, name, capabilities in [("learning", "Learning", ["learning", "reading"]),
                                           ("work", "Work", ["work", "reading"])]:
            sid = stable_id("space", pid, preset)
            spaces[(pid, preset)] = sid
            insert(c, "space", id=sid, project_id=pid, name=name, preset=preset,
                   capabilities=capabilities, status="active", revision=1, **times(project))
            audit(c, "project", pid, f"space_{preset}", sid, pid, source=project)
        gid = stable_id("learning_graph", pid, "learning")
        graphs[pid] = gid
        insert(c, "learning_graph", id=gid, space_id=spaces[(pid, "learning")], goal=project["goal"],
               active_version_id=None, **times(project))
        audit(c, "project", pid, "learning_graph", gid, pid, source=project)

    # Identity includes the exact old definition, never semantic similarity.
    node_lookup = {}
    candidates = {}
    identities = {}
    version_projects = {}
    version_statuses = {}
    for version in rows(c, "roadmap_version", "project_id, version, id"):
        pid, vid = version["project_id"], version["id"]
        version_projects[vid] = pid
        version_statuses[vid] = version["status"]
        insert(c, "learning_graph_version", id=vid, graph_id=graphs[pid], version=version["version"],
               status=version["status"], source=version["source"], base_version_id=None, **times(version))
        audit(c, "roadmap_version", vid, "learning_graph_version", vid, pid,
              details={"title": version["title"], "nodes": decode(version["nodes"])}, source=version)
        definitions = decode(version["nodes"])
        if not isinstance(definitions, list):
            raise RuntimeError("Legacy roadmap nodes must be an array; no data was discarded")
        seen = set()
        for position, raw in enumerate(definitions):
            if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or raw["id"] in seen:
                raise RuntimeError("Invalid or duplicate legacy node identity; no data was discarded")
            seen.add(raw["id"])
            title, objective = raw.get("title", ""), raw.get("description", "")
            if not isinstance(title, str) or not isinstance(objective, str):
                raise RuntimeError("Invalid legacy node definition; no data was discarded")
            key = (pid, raw["id"], title, objective)
            if key not in identities:
                nid = stable_id("learning_node", *key)
                nrid = stable_id("learning_node_revision", nid, 1)
                identities[key] = (nid, nrid)
                insert(c, "learning_node", id=nid, graph_id=graphs[pid], project_id=pid, **times(version))
                insert(c, "learning_node_revision", id=nrid, node_id=nid, revision=1, competency_version=1,
                       title=title, objective=objective, knowledge_points=[], **times(version))
            nid, nrid = identities[key]
            node_lookup[(pid, vid, raw["id"])] = (nid, nrid)
            candidates.setdefault((pid, raw["id"]), set()).add((nid, nrid))
            insert(c, "graph_version_node", id=stable_id("graph_version_node", vid, nid), graph_version_id=vid,
                   node_id=nid, node_revision_id=nrid, position=position, **times(version))
            audit(c, "roadmap_node", canonical([pid, vid, raw["id"]]), "learning_node", nid, pid,
                  details={"node_revision_id": nrid, "position": position, "original": raw}, source=version)
    for pid, project in projects.items():
        active = project["active_roadmap_id"]
        if active:
            if version_projects.get(active) != pid or version_statuses.get(active) != "confirmed":
                raise RuntimeError("Active legacy roadmap must exist, belong to its project and be confirmed")
            update(c, "learning_graph", graphs[pid], active_version_id=active)

    session_snapshots = {}
    session_spaces = {}
    for conversation in rows(c, "conversation"):
        pid, sid = conversation["project_id"], conversation["id"]
        mode = conversation["mode"]
        if mode not in {"learning", "work"}:
            raise RuntimeError("Unknown legacy conversation mode; cannot determine space")
        space_id = spaces[(pid, mode)]
        session_spaces[sid] = space_id
        original = decode(conversation["context"])
        focus = {"type": "space", "space_id": space_id}
        mapping_status = "mapped"
        if original != {}:
            valid_shape = (isinstance(original, dict) and set(original) == {"kind", "roadmap_id", "node_id"}
                           and original["kind"] == "learning_node" and isinstance(original["roadmap_id"], str)
                           and isinstance(original["node_id"], str))
            node_ref = node_lookup.get((pid, original["roadmap_id"], original["node_id"])) if valid_shape else None
            if valid_shape and mode == "learning" and node_ref and version_statuses[original["roadmap_id"]] == "confirmed":
                focus = {"type": "node", "graph_version_id": original["roadmap_id"],
                         "node_id": node_ref[0], "node_revision_id": node_ref[1]}
            else:
                focus["context_unavailable"] = True
                mapping_status = "context_unavailable"
        insert(c, "session", id=sid, project_id=pid, space_id=space_id, title=conversation["title"],
               status="active", revision=1, current_focus=focus, summary=None, **times(conversation))
        snapshot_id = stable_id("context_snapshot", "conversation", sid)
        session_snapshots[sid] = snapshot_id
        resolved = {"legacy_context": original}
        if focus["type"] == "node":
            revision_row = c.execute(sa.text("SELECT title, objective, knowledge_points FROM learning_node_revision WHERE id=:id"),
                                     {"id": focus["node_revision_id"]}).mappings().one()
            resolved["node"] = {**dict(revision_row), "knowledge_points": decode(revision_row["knowledge_points"])}
        insert(c, "context_snapshot", id=snapshot_id, scope="session", project_id=pid, space_id=space_id,
               session_id=sid, focus=focus, resolved_context=resolved, evidence_refs=[], source="legacy_import", **times(conversation))
        audit(c, "conversation", sid, "session", sid, pid, mapping_status,
              {"context_snapshot_id": snapshot_id, "original_context": original, "mode": mode}, conversation)
        messages = list(c.execute(sa.text("SELECT id FROM message WHERE conversation_id=:sid ORDER BY created_at, rowid"), {"sid": sid}).scalars())
        for sequence, mid in enumerate(messages, 1):
            update(c, "message", mid, session_id=sid, context_snapshot_id=snapshot_id, seq=sequence,
                   request_id=None, legacy_conversation_id=sid)
            audit(c, "message", mid, "message", mid, pid, details={"seq": sequence, "context_snapshot_id": snapshot_id}, source=conversation)

    for state in rows(c, "learning_state"):
        pid = state["project_id"]
        options = candidates.get((pid, state["node_id"]), set())
        node_ref = next(iter(options)) if len(options) == 1 else None
        aid = stable_id("assessment", "legacy_learning_state", state["id"])
        insert(c, "assessment", id=aid, project_id=pid, node_id=node_ref[0] if node_ref else None,
               node_revision_id=node_ref[1] if node_ref else None, session_id=None, attempt_id=None,
               context_snapshot_id=None, kind="legacy_import", findings={"original": dict(state), "not_a_new_evaluation": True},
               source_run_id=None, confirmed_by_user=False, confirmation_revision=1, confirmed_at=None, **times(state))
        mid = None
        if node_ref:
            levels = {"not_started": "unknown", "in_progress": "learning", "mastered": "mastered",
                      "completed": "unknown", "needs_review": "unknown"}
            if state["status"] not in levels:
                raise RuntimeError("Unknown legacy learning status; cannot assign a mastery level")
            mid = stable_id("mastery_state", user_id, node_ref[0], 1)
            insert(c, "mastery_state", id=mid, user_id=user_id, project_id=pid, node_id=node_ref[0],
                   competency_version=1, level=levels[state["status"]], revision=1,
                   source="legacy_self_report" if state["status"] == "mastered" else "legacy_import",
                   confirmed_at=state["updated_at"] if state["status"] == "mastered" else None, **times(state))
        audit(c, "learning_state", state["id"], "assessment", aid, pid,
              "mapped" if node_ref else "needs_review", {"original": dict(state), "mastery_state_id": mid}, state)

    for exercise in rows(c, "exercise"):
        eid, pid = exercise["id"], exercise["project_id"]
        options = candidates.get((pid, exercise["node_id"]), set())
        node_ref = next(iter(options)) if len(options) == 1 else None
        insert(c, "practice", id=eid, project_id=pid, space_id=spaces[(pid, "learning")],
               node_id=node_ref[0] if node_ref else None, node_revision_id=node_ref[1] if node_ref else None,
               title=exercise["title"], instructions=exercise["instructions"], type="coding", difficulty=None,
               source="legacy_import", source_run_id=None, **times(exercise))
        insert(c, "practice_coding_config", practice_id=eid, language="python", runner="python-unittest",
               starter_code=exercise["starter_code"], solution=exercise["solution"], test_code=exercise["test_code"])
        audit(c, "exercise", eid, "practice", eid, pid,
              "needs_review" if exercise["node_id"] and node_ref is None else "mapped",
              {"legacy_node_id": exercise["node_id"]}, exercise)
    for attempt in rows(c, "exercise_attempt"):
        insert(c, "practice_attempt", id=attempt["id"], practice_id=attempt["exercise_id"], session_id=None,
               context_snapshot_id=None, submission={"language": "python", "code": attempt["code"]}, run_id=attempt["run_id"],
               status=attempt["status"], stdout=attempt["stdout"], stderr=attempt["stderr"], exit_code=attempt["exit_code"], **times(attempt))
        pid = c.execute(sa.text("SELECT project_id FROM exercise WHERE id=:id"), {"id": attempt["exercise_id"]}).scalar_one()
        audit(c, "exercise_attempt", attempt["id"], "practice_attempt", attempt["id"], pid, source=attempt)

    for material in rows(c, "material"):
        for preset in ("learning", "work"):
            sid = spaces[(material["project_id"], preset)]
            insert(c, "space_material", id=stable_id("space_material", sid, material["id"]), space_id=sid,
                   material_id=material["id"], **times(material))
    for proposal in rows(c, "proposal"):
        sid = spaces[(proposal["project_id"], "work")]
        update(c, "proposal", proposal["id"], space_id=sid, delivery_space_id=sid, session_id=None)
        audit(c, "proposal", proposal["id"], "proposal", proposal["id"], proposal["project_id"], source=proposal)
    tasks = {t["id"]: t for t in rows(c, "task")}
    runs = rows(c, "execution_run")
    for task in tasks.values():
        state = task["status"]
        if state in {"done", "completed"}:
            status = "completed"
        else:
            related = [r for r in runs if r["task_id"] == task["id"]]
            status = "running" if any(r["status"] in {"running", "awaiting_approval"} for r in related) else (
                "waiting_review" if any(r["status"] == "awaiting_review" for r in related) else "planned"
            )
        update(c, "task", task["id"], space_id=spaces[(task["project_id"], "work")], session_id=None, status=status)
        audit(c, "task", task["id"], "task", task["id"], task["project_id"], details={"legacy_status": state}, source=task)

    # Only explicit conversation references justify a session binding. Task and
    # attempt IDs alone do not manufacture a historical theme/session.
    run_index = {}
    for run in runs:
        data = decode(run["input_data"])
        session_id = data.get("conversation_id") if isinstance(data, dict) else None
        if session_id not in session_snapshots:
            session_id = None
        if session_id:
            owner = c.execute(sa.text("SELECT project_id FROM session WHERE id=:id"), {"id": session_id}).scalar_one()
            if owner != run["project_id"]:
                raise RuntimeError("Run conversation belongs to another project")
        work_chat = session_id and session_spaces[session_id] == spaces[(run["project_id"], "work")]
        role = "coder" if run["kind"] == "coding" or (run["kind"] == "chat" and work_chat) else "tutor"
        snapshot_id = session_snapshots.get(session_id)
        # Unbound history does not falsely claim a known role policy/context.
        update(c, "execution_run", run["id"], session_id=session_id, context_snapshot_id=snapshot_id,
               agent_definition_id=agent_ids[role] if snapshot_id and run["kind"] not in {"practice", "exercise"} else None)
        run_index[run["id"]] = {**dict(run), "session_id": session_id}

    for artifact in rows(c, "artifact"):
        run = run_index[artifact["run_id"]]
        pid = run["project_id"]
        version_id = stable_id("artifact_version", artifact["id"], 1)
        origin = session_spaces.get(run["session_id"])
        if not origin and run["task_id"]:
            origin = spaces[(pid, "work")]
        update(c, "artifact", artifact["id"], project_id=pid, origin_space_id=origin, session_id=run["session_id"],
               task_id=run["task_id"], node_id=None, source_run_id=run["id"], creator_kind="agent", creator_user_id=None,
               title=artifact["kind"], status="draft", visibility="run_only", current_version_id=version_id)
        insert(c, "artifact_version", id=version_id, artifact_id=artifact["id"], version=1, content=artifact["content"],
               file_relpath=None, content_hash=hashlib.sha256(artifact["content"].encode("utf-8")).hexdigest(),
               source_run_id=run["id"], **times(artifact))
        audit(c, "artifact", artifact["id"], "artifact", artifact["id"], pid,
              details={"legacy_path": artifact["path"], "legacy_run_id": artifact["run_id"]}, source=artifact)
        if origin:
            insert(c, "space_artifact", id=stable_id("space_artifact", origin, artifact["id"]),
                   space_id=origin, artifact_id=artifact["id"], **times(artifact))

    for table in ("memory_candidate", "memory_entry"):
        for memory in rows(c, table):
            values = {"user_id": user_id if memory["layer"] == "personal" else None,
                      "workspace_id": workspace_id, "session_id": None, "node_id": None,
                      "origin": {"legacy_source": memory["source"]}, "confidence": None,
                      "layer": "session" if memory["layer"] == "conversation" else memory["layer"]}
            if table == "memory_entry":
                values["status"] = "confirmed"
            update(c, table, memory["id"], **values)
            audit(c, table, memory["id"], table, memory["id"], memory["project_id"],
                  details={"legacy_layer": memory["layer"]}, source=memory)


def downgrade():
    raise RuntimeError("Domain data downgrade is unsafe; restore the consistent backup and baseline code")
