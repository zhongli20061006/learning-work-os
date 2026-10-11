"""Persistence boundaries for the approved object-driven domain."""

import pytest
from sqlalchemy import create_engine, event, insert, select
from sqlalchemy.exc import IntegrityError

from src.models import Base


def test_domain_tables_support_sessions_versions_and_evidence():
    required = {
        "local_user", "workspace", "space", "session", "context_snapshot",
        "session_draft", "session_evidence", "learning_graph", "learning_graph_version",
        "learning_node", "learning_node_revision", "graph_version_node", "graph_edge",
        "mastery_state", "assessment", "mastery_proposal", "practice",
        "practice_coding_config", "practice_attempt", "agent_definition", "artifact_version",
        "space_material", "space_artifact", "domain_import_map",
    }
    assert not required.difference(Base.metadata.tables), "domain persistence is not implemented"
    assert not {"conversation", "roadmap_version", "learning_state", "exercise", "exercise_attempt"}.intersection(Base.metadata.tables)


def domain_connection(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'domain.db').as_posix()}")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    return engine


def seed_project(connection):
    tables = Base.metadata.tables
    connection.execute(insert(tables["local_user"]).values(id="user", name="local"))
    connection.execute(insert(tables["workspace"]).values(id="workspace", owner_user_id="user", name="local"))
    connection.execute(insert(tables["project"]).values(id="project", workspace_id="workspace", title="Python", goal="learn"))
    connection.execute(insert(tables["space"]).values(id="space", project_id="project", name="Learning", capabilities=["learning"]))
    return tables


@pytest.mark.parametrize("owner", ["material", "session", "assessment", "artifact"])
def test_shared_content_associations_single_target_unique_and_retention_restrict(tmp_path, owner):
    from sqlalchemy import delete

    engine = domain_connection(tmp_path)
    try:
        with engine.begin() as connection:
            tables = seed_project(connection)
            connection.execute(insert(tables["project"]).values(id="target", workspace_id="workspace", title="Target"))
            values = {"id": "content", "project_id": "project"}
            if owner == "material":
                values.update(title="Source", source_path="source", snapshot_path="snapshot")
            elif owner == "session":
                values.update(space_id="space", title="History")
            elif owner == "assessment":
                values.update(kind="self_report", confirmed_by_user=True)
            else:
                values.update(kind="note", title="Accepted", creator_kind="user", status="accepted", visibility="project")
            connection.execute(insert(tables[owner]).values(**values))
            association = tables[f"{owner}_association"]
            key = {f"{owner}_id": "content"}
            connection.execute(insert(association).values(id="valid", project_id="target", **key))
            for values in ({}, {"project_id": "target", "space_id": "space"}, {"project_id": "target"}, {"project_id": "missing"}):
                with pytest.raises(IntegrityError):
                    connection.execute(insert(association).values(id="invalid", **key, **values))
            kind = "evidence" if owner == "assessment" else owner
            connection.execute(insert(tables["content_retention"]).values(id="retained", kind=kind, content_id="content", source_project_id="project"))
            connection.execute(delete(tables["project"]).where(tables["project"].c.id == "target"))
            assert not connection.execute(select(association)).first()
            assert connection.execute(select(tables[owner]).where(tables[owner].c.id == "content")).first()
            with pytest.raises(IntegrityError):
                connection.execute(delete(tables["project"]).where(tables["project"].c.id == "project"))
    finally:
        engine.dispose()


def test_context_scope_cannot_silently_bind_a_project_call_to_a_session(tmp_path):
    assert "context_snapshot" in Base.metadata.tables, "generic context snapshots are missing"
    engine = domain_connection(tmp_path)
    try:
        with engine.begin() as connection:
            tables = seed_project(connection)
            connection.execute(insert(tables["context_snapshot"]).values(id="valid", scope="project", project_id="project", focus={"kind": "project"}))
            with pytest.raises(IntegrityError):
                connection.execute(insert(tables["context_snapshot"]).values(id="invalid", scope="project", project_id="project", space_id="space", focus={"kind": "space"}))
    finally:
        engine.dispose()


def test_node_mastery_is_unique_per_user_and_competency_version(tmp_path):
    assert "mastery_state" in Base.metadata.tables, "confirmed mastery persistence is missing"
    engine = domain_connection(tmp_path)
    try:
        with engine.begin() as connection:
            tables = seed_project(connection)
            connection.execute(insert(tables["learning_graph"]).values(
                id="graph", space_id="space", workspace_id="workspace", title="Python", goal="Python"))
            connection.execute(insert(tables["learning_node"]).values(id="node", graph_id="graph", project_id="project"))
            common = {"user_id": "user", "project_id": "project", "node_id": "node", "competency_version": 1,
                      "scope_key": "project:project-id", "level": "learning"}
            connection.execute(insert(tables["mastery_state"]).values(id="mastery", **common))
            with pytest.raises(IntegrityError):
                connection.execute(insert(tables["mastery_state"]).values(id="project-only", **common))
            with pytest.raises(IntegrityError):
                connection.execute(insert(tables["mastery_state"]).values(id="invalid-level", **{**common, "competency_version": 2, "level": "completed"}))
    finally:
        engine.dispose()


def test_mastery_scope_is_a_required_dimension_of_the_unique_key(tmp_path):
    assert "mastery_state" in Base.metadata.tables, "confirmed mastery persistence is missing"
    engine = domain_connection(tmp_path)
    try:
        with engine.begin() as connection:
            tables = seed_project(connection)
            connection.execute(insert(tables["learning_graph"]).values(
                id="graph", space_id="space", workspace_id="workspace", title="Python", goal="Python"))
            connection.execute(insert(tables["learning_node"]).values(id="node", graph_id="graph", project_id="project"))
            common = {"user_id": "user", "project_id": "project", "node_id": "node",
                      "competency_version": 1, "level": "learning"}
            for state_id, scope_key in (("project-state", "project:project-id"), ("general-state", "general")):
                connection.execute(insert(tables["mastery_state"]).values(
                    id=state_id, scope_key=scope_key, **common))
            with pytest.raises(IntegrityError):
                connection.execute(insert(tables["mastery_state"]).values(
                    id="duplicate-general", scope_key="general", **common))
            with pytest.raises(IntegrityError):
                connection.execute(insert(tables["mastery_state"]).values(
                    id="duplicate-project", scope_key="project:project-id", **common))
            for scope_key in (None, "", "space:space", " project:project", "project:", "project:" + "x" * 64):
                with pytest.raises(IntegrityError):
                    connection.execute(insert(tables["mastery_state"]).values(
                        id="invalid-scope", scope_key=scope_key, **common))
            # The storage constraint accepts any non-empty Project id, so migrated
            # legacy identifiers stay valid; the API enforces the UUID shape.
            connection.execute(insert(tables["mastery_state"]).values(
                id="legacy-shaped-scope", scope_key="project:p1", **common))
            assert {row[0] for row in connection.execute(
                select(tables["mastery_state"].c.scope_key)
            )} == {"general", "project:project-id", "project:p1"}
    finally:
        engine.dispose()


def test_artifact_versions_are_distinct_and_reference_their_owner(tmp_path):
    assert "artifact_version" in Base.metadata.tables, "versioned artifacts are missing"
    engine = domain_connection(tmp_path)
    try:
        with engine.begin() as connection:
            tables = seed_project(connection)
            connection.execute(insert(tables["artifact"]).values(id="note", project_id="project", kind="document", title="notes", creator_kind="user"))
            connection.execute(insert(tables["artifact_version"]).values(id="version", artifact_id="note", version=1, content="first", content_hash="sha256"))
            with pytest.raises(IntegrityError):
                connection.execute(insert(tables["artifact_version"]).values(id="duplicate", artifact_id="note", version=1, content="overwrite", content_hash="other"))
            with pytest.raises(IntegrityError):
                connection.execute(insert(tables["artifact_version"]).values(id="orphan", artifact_id="missing", version=1, content="orphan", content_hash="other"))
    finally:
        engine.dispose()


def test_task_modes_keep_manual_progress_separate_from_execution_states(tmp_path):
    engine = domain_connection(tmp_path)
    try:
        with engine.begin() as connection:
            tables = seed_project(connection)
            manual = {"workspace_id": "workspace", "title": "Dataset", "instructions": "",
                      "acceptance_criteria": "", "creation_kind": "manual", "origin": "work"}
            for status in ("planned", "in_progress", "completed"):
                connection.execute(insert(tables["task"]).values(id=status, status=status, **manual))
            for values in ({"status": "running"}, {"status": "waiting_review"}, {"revision": 0},
                           {"project_id": "project"}, {"space_id": "space"}, {"origin": "proposal"},
                           {"creation_kind": "proposal"}, {"workspace_id": "missing"}, {"title": " "}):
                with pytest.raises(IntegrityError):
                    connection.execute(insert(tables["task"]).values(**{
                        "id": "invalid", "status": "planned", **manual, **values,
                    }))
            connection.execute(insert(tables["proposal"]).values(
                id="proposal", project_id="project", space_id="space", delivery_space_id="space",
                title="Proposal", goal="Goal", acceptance_criteria="Review", status="confirmed"))
            proposal = {**manual, "project_id": "project", "space_id": "space", "proposal_id": "proposal",
                        "creation_kind": "proposal", "origin": "unknown"}
            connection.execute(insert(tables["task"]).values(id="execution", status="waiting_review", **proposal))
            with pytest.raises(IntegrityError):
                connection.execute(insert(tables["task"]).values(id="duplicate-proposal", status="planned", **proposal))
            with pytest.raises(IntegrityError):
                connection.execute(tables["task"].update().where(tables["task"].c.id == "execution")
                                   .values(status="in_progress"))
    finally:
        engine.dispose()
