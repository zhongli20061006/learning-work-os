"""Real SQLite behavior, never using the running user database."""

import json
import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event

BACKEND = Path(__file__).resolve().parents[1]
LEGACY_REVISION = "20261009_0003"
DOMAIN_REVISION = "20261009_0006_domain_constraints"
LEARNING_REVISION = "20261010_0007_learning_identity"
LEARNING_ASSOCIATION_REVISION = "20261010_0009_learning_associations"
TASK_ASSOCIATION_REVISION = "20261010_0010_task_associations"
MASTERY_SCOPE_REVISION = "20261011_0011_mastery_scope"
PRE_RESOURCE_REVISION = "20261012_0014_content_lifecycle"
HEAD_REVISION = "20261016_0015_node_resources"
CURRENT_HEAD_REVISION = "20261127_0025_learning_handoff"
STAMP = "2026-10-09T00:00:00+00:00"
RETIRED = {"conversation", "roadmap_version", "learning_state", "exercise", "exercise_attempt"}


def test_content_association_migration_is_additive_and_retention_survives_unlink(tmp_path):
    path = legacy_fixture(tmp_path / "shared-content.db")
    command.upgrade(migration_config(path), MASTERY_SCOPE_REVISION)
    with connect(path) as c:
        preserved = tables(c) - {"project", "space", "alembic_version"}
        before = {name: table_rows(c, name) for name in preserved}
    command.upgrade(migration_config(path), HEAD_REVISION)
    with connect(path) as c:
        assert {name: table_rows(c, name) for name in preserved} == before
        assert {"material_association", "session_association", "assessment_association", "artifact_association", "content_retention"} <= tables(c)
        assert all(tuple(row) == ("active", 1) for row in c.execute(
            "SELECT lifecycle_state, lifecycle_revision FROM project ORDER BY id"))
        assert all(tuple(row) == ("active", 1) for row in c.execute(
            "SELECT lifecycle_state, lifecycle_revision FROM space ORDER BY id"))
        for owner, identifier in (("material", "mat1"), ("session", "c1"), ("artifact", "art1")):
            table = f"{owner}_association"
            values = {f"{owner}_id": identifier, "project_id": "p2"}
            insert(c, table, id=f"{owner}-link", **values)
            for invalid in ({"project_id": None}, {"space_id": c.execute("SELECT id FROM space LIMIT 1").fetchone()[0]}, {}):
                with pytest.raises(sqlite3.IntegrityError):
                    insert(c, table, id="invalid", **{**values, **invalid})
        assessment = c.execute("SELECT id FROM assessment LIMIT 1").fetchone()[0]
        insert(c, "assessment_association", id="evidence-link", assessment_id=assessment, project_id="p2")
        insert(c, "content_retention", id="keep-material", kind="material", content_id="mat1", source_project_id="p1")
        c.execute("DELETE FROM material_association")
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("DELETE FROM project WHERE id='p1'")
        assert c.execute("SELECT snapshot_path FROM material WHERE id='mat1'").fetchone()[0] == "snapshot"
        assert_valid(c)
        baseline = list(c.iterdump())
    with pytest.raises(RuntimeError, match="backup|restore|downgrade"):
        command.downgrade(migration_config(path), MASTERY_SCOPE_REVISION)
    with connect(path) as c:
        assert list(c.iterdump()) == baseline


def test_node_resource_migration_preserves_old_rows_and_enforces_node_scoped_links(tmp_path):
    path = legacy_fixture(tmp_path / "node-resources.db")
    command.upgrade(migration_config(path), PRE_RESOURCE_REVISION)
    with connect(path) as c:
        old_tables = tables(c) - {"alembic_version"}
        before = {name: [tuple(row) for row in c.execute(f'SELECT * FROM "{name}" ORDER BY id')]
                  for name in old_tables if "id" in {column[1] for column in c.execute(f'PRAGMA table_info("{name}")')}}
        node_id = c.execute("SELECT id FROM learning_node ORDER BY id LIMIT 1").fetchone()[0]
        assert node_id
    command.upgrade(migration_config(path), HEAD_REVISION)
    with connect(path) as c:
        after = {name: [tuple(row) for row in c.execute(f'SELECT * FROM "{name}" ORDER BY id')]
                 for name in before}
        assert after == before
        assert c.execute("SELECT count(*) FROM learning_node_resource").fetchone()[0] == 0
        insert(c, "learning_node_resource", id="resource-one", node_id=node_id, title="Reference",
               url="https://example.test/guide", revision=1)
        with pytest.raises(sqlite3.IntegrityError):
            insert(c, "learning_node_resource", id="resource-duplicate", node_id=node_id,
                   title="Duplicate", url="https://example.test/guide", revision=1)
        with pytest.raises(sqlite3.IntegrityError):
            insert(c, "learning_node_resource", id="resource-invalid", node_id="missing-node",
                   title="Invalid", url="https://example.test/other", revision=1)
        assert c.execute("SELECT node_id, title, url, revision FROM learning_node_resource WHERE id='resource-one'").fetchone()[:] == (
            node_id, "Reference", "https://example.test/guide", 1,
        )
        assert_valid(c)


def migration_config(path):
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{path.as_posix()}")
    return config


def connect(path):
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


def insert(connection, table, **values):
    for column in connection.execute(f'PRAGMA table_info("{table}")'):
        name, kind, nonnull, default = column[1:5]
        if name not in values and nonnull and default is None:
            values[name] = STAMP if name in {"created_at", "updated_at"} else (
                0 if kind in {"INTEGER", "BOOLEAN", "FLOAT"} else "{}" if kind == "JSON" else ""
            )
        if name == "scope_key" and name not in values:
            # Mastery scope is a required value, never an empty string.
            values[name] = f"project:{values.get('project_id') or ''}"
    names = ", ".join(f'"{name}"' for name in values)
    placeholders = ", ".join("?" for _ in values)
    connection.execute(f'INSERT INTO "{table}" ({names}) VALUES ({placeholders})', list(values.values()))


def legacy_fixture(path):
    command.upgrade(migration_config(path), LEGACY_REVISION)
    with connect(path) as c:
        insert(c, "project", id="p1", title="One", goal="Python", stage="learning", active_roadmap_id="v2")
        insert(c, "project", id="p2", title="Two", goal="Other", stage="completed")
        common = {"id": "stable", "title": "Stable", "description": "same definition"}
        for version, title in [(1, "Before"), (2, "After")]:
            insert(c, "roadmap_version", id=f"v{version}", project_id="p1", title="Map", version=version,
                   status="confirmed", source="user", nodes=json.dumps([common,
                   {"id": "collision", "title": title, "description": title},
                   {"id": "complete", "title": "Completed", "description": "no mastery implied"}]))
        insert(c, "roadmap_version", id="v3", project_id="p2", title="Other", version=1,
               status="confirmed", source="user", nodes=json.dumps([common]))
        for cid, mode, ctx in [("c1", "learning", {"kind": "learning_node", "roadmap_id": "v1", "node_id": "collision"}),
                               ("c2", "work", {}),
                               ("c3", "learning", {"kind": "learning_node", "roadmap_id": "missing", "node_id": "collision"})]:
            insert(c, "conversation", id=cid, project_id="p1", title=cid, mode=mode, context=json.dumps(ctx))
        insert(c, "execution_run", id="r1", project_id="p1", kind="chat", status="succeeded", input_data=json.dumps({"conversation_id": "c1"}))
        for mid, role in [("m-z", "user"), ("m-a", "assistant")]:
            insert(c, "message", id=mid, conversation_id="c1", content=f"original {mid}", role=role, run_id="r1")
        for sid, node, status in [("ls1", "stable", "mastered"), ("ls2", "complete", "completed"), ("ls3", "collision", "mastered")]:
            insert(c, "learning_state", id=sid, project_id="p1", node_id=node, status=status, notes=f"note {sid}")
        for eid, node in [("e1", "stable"), ("e2", "collision")]:
            insert(c, "exercise", id=eid, project_id="p1", node_id=node, title=eid, instructions="original instructions",
                   starter_code="pass", solution="private original solution", test_code="original test source")
        insert(c, "exercise_attempt", id="a1", exercise_id="e1", code="original submission", run_id="r1", status="passed", stdout="test output", stderr="", exit_code=0)
        insert(c, "material", id="mat1", project_id="p1", title="Material", source_path="source", snapshot_path="snapshot",
               manifest=json.dumps({"files": [{"sha256": "original-hash"}]}))
        insert(c, "annotation", id="ann1", material_id="mat1", path="src.py", start_line=1, end_line=2, note="original annotation")
        insert(c, "proposal", id="pr1", project_id="p1", title="Proposal", status="confirmed", version=1, material_id="mat1")
        insert(c, "task", id="t1", project_id="p1", proposal_id="pr1", title="Task", status="done", acceptance_criteria="original criteria")
        insert(c, "execution_run", id="r2", project_id="p1", kind="coding", task_id="t1", status="succeeded")
        insert(c, "artifact", id="art1", run_id="r2", kind="diff", path="old/internal/path", content="original artifact")
        for seq in [1, 2]:
            insert(c, "run_event", id=f"ev{seq}", run_id="r1", seq=seq, type="delta", payload=json.dumps({"part": seq}))
        insert(c, "approval", id="ap1", run_id="r2", request_id="approval-request", kind="exec", status="approved", decision="allow")
        insert(c, "budget", id="b1", day="2026-10-09", used_tokens=13, reserved_tokens=7)
        insert(c, "usage_record", id="u1", project_id="p1", run_id="r1", request_id="req1", purpose="chat", model="fixture",
               status="unknown", input_tokens=5, cached_tokens=1, output_tokens=8, reserved_tokens=7, cost=None)
        insert(c, "memory_entry", id="mem1", project_id=None, layer="personal", content="confirmed preference", source="user",
               candidate_id="candidate-old", history=json.dumps(["original history"]), deleted=False)
    return path


def tables(c):
    return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def assert_valid(c):
    assert c.execute("PRAGMA foreign_key_check").fetchall() == []
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def table_rows(c, name):
    return sorted((tuple(row) for row in c.execute(f'SELECT * FROM "{name}"')), key=repr)


def test_learning_identity_upgrade_preserves_graph_references_and_other_rows(tmp_path):
    path = legacy_fixture(tmp_path / "learning-identity.db")
    command.upgrade(migration_config(path), DOMAIN_REVISION)
    old_columns = "space_id, goal, active_version_id, id, created_at, updated_at"
    with connect(path) as c:
        c.execute("UPDATE learning_graph SET goal=? WHERE active_version_id='v2'", ("x" * 20_001,))
        graph_before = [tuple(row) for row in c.execute(f"SELECT {old_columns} FROM learning_graph ORDER BY id")]
        preserved = tables(c) - {"learning_graph", "alembic_version"}
        before = {name: table_rows(c, name) for name in preserved}
        c.execute("UPDATE project SET title='Current display name' WHERE id='p1'")
        before["project"] = table_rows(c, "project")
    command.upgrade(migration_config(path), LEARNING_REVISION)
    with connect(path) as c:
        assert [tuple(row) for row in c.execute(f"SELECT {old_columns} FROM learning_graph ORDER BY id")] == graph_before
        assert {name: table_rows(c, name) for name in preserved} == before
        rows = c.execute("SELECT g.title, g.workspace_id, g.revision, g.origin, p.title, p.workspace_id "
                         "FROM learning_graph g JOIN space s ON s.id=g.space_id JOIN project p ON p.id=s.project_id").fetchall()
        assert rows and all(tuple(row[:4]) == (row[4], row[5], 1, "unknown") for row in rows)
        workspace = c.execute("SELECT id FROM workspace").fetchone()[0]
        insert(c, "learning_graph", id="independent-one", title="Python", goal="", workspace_id=workspace,
               space_id=None, origin="learning", revision=1)
        insert(c, "learning_graph", id="independent-two", title="Python", goal="", workspace_id=workspace,
               space_id=None, origin="learning", revision=1)
        for values in [{"title": " "}, {"title": "x" * 201}, {"workspace_id": None},
                       {"workspace_id": "missing"}, {"revision": 0}, {"origin": "forged"}]:
            with pytest.raises(sqlite3.IntegrityError):
                insert(c, "learning_graph", **{
                    "id": "invalid-independent", "title": "Python", "goal": "", "workspace_id": workspace,
                    "space_id": None, "origin": "learning", "revision": 1, **values,
                })
        related = c.execute("SELECT space_id FROM learning_graph WHERE space_id IS NOT NULL LIMIT 1").fetchone()[0]
        with pytest.raises(sqlite3.IntegrityError):
            insert(c, "learning_graph", id="duplicate-space", title="Python", goal="", workspace_id=workspace,
                   space_id=related, origin="unknown", revision=1)
        assert_valid(c)
        baseline = list(c.iterdump())
    with pytest.raises(RuntimeError, match="backup|restore|downgrade"):
        command.downgrade(migration_config(path), DOMAIN_REVISION)
    with connect(path) as c:
        assert list(c.iterdump()) == baseline


def test_work_identity_preserves_task_run_and_independent_learning_rows(tmp_path):
    path = legacy_fixture(tmp_path / "work-identity.db")
    command.upgrade(migration_config(path), LEARNING_REVISION)
    old_columns = "space_id, session_id, proposal_id, title, instructions, acceptance_criteria, status, project_id, id, created_at, updated_at"
    with connect(path) as c:
        workspace = c.execute("SELECT id FROM workspace").fetchone()[0]
        insert(c, "learning_graph", id="user-created-learning", space_id=None, workspace_id=workspace,
               title="Accepted S1-L", goal="Do not change my learning", revision=7, origin="learning")
        source = c.execute("SELECT space_id FROM proposal WHERE id='pr1'").fetchone()[0]
        delivery = c.execute("SELECT space_id FROM task WHERE id='t1'").fetchone()[0]
        for number, status in enumerate(("planned", "running", "waiting_review"), 2):
            insert(c, "proposal", id=f"pr{number}", project_id="p1", space_id=source,
                   delivery_space_id=delivery, status="confirmed", version=2, title=f"Original {number}")
            insert(c, "task", id=f"t{number}", project_id="p1", space_id=delivery,
                   proposal_id=f"pr{number}", title="Original Task", instructions=f"Instructions {number}",
                   acceptance_criteria=f"Criteria {number}", status=status)
        task_before = [tuple(row) for row in c.execute(f"SELECT {old_columns} FROM task ORDER BY id")]
        mastery_before = [tuple(row) for row in c.execute(
            "SELECT user_id, node_id, competency_version, level, revision, source, confirmed_at, "
            "project_id, id, created_at, updated_at FROM mastery_state ORDER BY id")]
        preserved = tables(c) - {"task", "mastery_state", "project", "space", "alembic_version"}
        preserved_columns = {name: [column[1] for column in c.execute(f'PRAGMA table_info("{name}")')]
                             for name in preserved}
        before = {name: table_rows(c, name) for name in preserved}
    command.upgrade(migration_config(path), "head")
    with connect(path) as c:
        assert [tuple(row) for row in c.execute(f"SELECT {old_columns} FROM task ORDER BY id")] == task_before
        after = {name: sorted([tuple(row) for row in c.execute(
            'SELECT ' + ','.join('"'+column+'"' for column in preserved_columns[name]) + f' FROM "{name}"')], key=repr)
                 for name in preserved}
        assert {name: sorted(rows, key=repr) for name, rows in after.items()} == {
            name: sorted(rows, key=repr) for name, rows in before.items()}
        assert not c.execute("SELECT id FROM learning_graph_version WHERE goal IS NOT NULL").fetchall()
        # 0011 rebuilds mastery_state: the new column is additive and every value is kept.
        assert [tuple(row) for row in c.execute(
            "SELECT user_id, node_id, competency_version, level, revision, source, confirmed_at, "
            "project_id, id, created_at, updated_at FROM mastery_state ORDER BY id")] == mastery_before
        assert all(tuple(row) == ("active", 1) for row in c.execute(
            "SELECT lifecycle_state, lifecycle_revision FROM project ORDER BY id"))
        assert all(tuple(row) == ("active", 1) for row in c.execute(
            "SELECT lifecycle_state, lifecycle_revision FROM space ORDER BY id"))
        assert all(tuple(row) == (workspace, 1, "proposal", "unknown") for row in c.execute(
            "SELECT workspace_id, revision, creation_kind, origin FROM task"))
        for number in (1, 2):
            insert(c, "task", id=f"manual{number}", workspace_id=workspace, revision=1, creation_kind="manual",
                   origin="work", title="Manual", instructions="", acceptance_criteria="", status="planned")
        for values in ({"status": "running"}, {"status": "waiting_review"}, {"creation_kind": "proposal"},
                       {"project_id": "p1"}, {"space_id": delivery}, {"proposal_id": "pr1"},
                       {"session_id": "c1"}, {"origin": "proposal"}, {"workspace_id": "missing"},
                       {"revision": 0}, {"title": " "}):
            with pytest.raises(sqlite3.IntegrityError):
                insert(c, "task", **{"id": "invalid-manual", "workspace_id": workspace,
                       "revision": 1, "creation_kind": "manual", "origin": "work", "title": "Task",
                       "instructions": "", "acceptance_criteria": "", "status": "planned", **values})
        assert_valid(c)
        baseline = list(c.iterdump())
    with pytest.raises(RuntimeError, match="backup|restore|downgrade"):
        command.downgrade(migration_config(path), LEARNING_REVISION)
    with connect(path) as c:
        assert list(c.iterdump()) == baseline


def test_learning_association_migration_adds_schema_without_changing_learning_identity(tmp_path):
    path = legacy_fixture(tmp_path / "learning-association.db")
    command.upgrade(migration_config(path), "20261010_0008_work_identity")
    with connect(path) as c:
        workspace = c.execute("SELECT id FROM workspace LIMIT 1").fetchone()[0]
        insert(c, "learning_graph", id="standalone-learning", space_id=None, workspace_id=workspace,
               title="Accepted Learning", goal="Preserve this item", revision=4, origin="learning",
               active_version_id=None)
        before_tables = tables(c) - {"alembic_version"}
        before = {name: table_rows(c, name) for name in before_tables}

    command.upgrade(migration_config(path), LEARNING_ASSOCIATION_REVISION)
    with connect(path) as c:
        assert "learning_graph_association" in tables(c)
        assert {name: table_rows(c, name) for name in before_tables} == before
        item = c.execute(
            "SELECT id, workspace_id, title, goal, revision, origin, active_version_id "
            "FROM learning_graph WHERE id='standalone-learning'"
        ).fetchone()
        assert tuple(item) == ("standalone-learning", workspace, "Accepted Learning",
                               "Preserve this item", 4, "learning", None)
        indexes = {row[1] for row in c.execute("PRAGMA index_list('learning_graph_association')")}
        assert {"ix_learning_graph_association_project_id", "ix_learning_graph_association_space_id"} <= indexes
        space_id = c.execute("SELECT id FROM space WHERE project_id='p1' LIMIT 1").fetchone()[0]
        insert(c, "learning_graph_association", id="valid-project-link", graph_id="standalone-learning",
               project_id="p1", space_id=None)
        with pytest.raises(sqlite3.IntegrityError):
            insert(c, "learning_graph_association", id="duplicate-project-link", graph_id="standalone-learning",
                   project_id="p1", space_id=None)
        with pytest.raises(sqlite3.IntegrityError):
            insert(c, "learning_graph_association", id="missing-target-link", graph_id="standalone-learning",
                   project_id=None, space_id=None)
        with pytest.raises(sqlite3.IntegrityError):
            insert(c, "learning_graph_association", id="ambiguous-target-link", graph_id="standalone-learning",
                   project_id="p1", space_id=space_id)
        assert_valid(c)
        baseline = list(c.iterdump())

    with pytest.raises(RuntimeError, match="Learning associations"):
        command.downgrade(migration_config(path), "20261010_0008_work_identity")
    with connect(path) as c:
        assert list(c.iterdump()) == baseline


def test_task_association_migration_adds_schema_without_changing_work_identity(tmp_path):
    path = legacy_fixture(tmp_path / "task-association.db")
    command.upgrade(migration_config(path), LEARNING_ASSOCIATION_REVISION)
    with connect(path) as c:
        workspace = c.execute("SELECT id FROM workspace").fetchone()[0]
        insert(c, "task", id="standalone-work", project_id=None, space_id=None, proposal_id=None,
               session_id=None, workspace_id=workspace, revision=3, creation_kind="manual",
               origin="work", title="Accepted Work", instructions="Preserve me",
               acceptance_criteria="Keep criteria", status="in_progress")
        before_tables = tables(c) - {"alembic_version"}
        before = {name: table_rows(c, name) for name in before_tables}

    command.upgrade(migration_config(path), TASK_ASSOCIATION_REVISION)
    with connect(path) as c:
        assert "task_association" in tables(c)
        assert {name: table_rows(c, name) for name in before_tables} == before
        row = c.execute(
            "SELECT id, workspace_id, title, instructions, acceptance_criteria, revision, creation_kind, "
            "origin, status, project_id, space_id, proposal_id, session_id "
            "FROM task WHERE id='standalone-work'"
        ).fetchone()
        assert tuple(row) == ("standalone-work", workspace, "Accepted Work", "Preserve me",
                              "Keep criteria", 3, "manual", "work", "in_progress", None, None, None, None)
        indexes = {name[1] for name in c.execute("PRAGMA index_list('task_association')")}
        assert {"ix_task_association_project_id", "ix_task_association_space_id"} <= indexes
        space_id = c.execute("SELECT id FROM space WHERE project_id='p1' LIMIT 1").fetchone()[0]
        insert(c, "task_association", id="valid-project-link", task_id="standalone-work",
               project_id="p1", space_id=None)
        insert(c, "task_association", id="valid-space-link", task_id="standalone-work",
               project_id=None, space_id=space_id)
        with pytest.raises(sqlite3.IntegrityError):
            insert(c, "task_association", id="duplicate-project-link", task_id="standalone-work",
                   project_id="p1", space_id=None)
        with pytest.raises(sqlite3.IntegrityError):
            insert(c, "task_association", id="missing-target-link", task_id="standalone-work",
                   project_id=None, space_id=None)
        with pytest.raises(sqlite3.IntegrityError):
            insert(c, "task_association", id="ambiguous-target-link", task_id="standalone-work",
                   project_id="p1", space_id=space_id)
        assert_valid(c)
        baseline = list(c.iterdump())

    with pytest.raises(RuntimeError, match="Task associations"):
        command.downgrade(migration_config(path), "20261010_0009_learning_associations")
    with connect(path) as c:
        assert list(c.iterdump()) == baseline


def test_mastery_scope_migration_preserves_every_mastery_row_and_backfills_scope(tmp_path):
    path = legacy_fixture(tmp_path / "mastery-scope.db")
    command.upgrade(migration_config(path), TASK_ASSOCIATION_REVISION)
    with connect(path) as c:
        user_id = c.execute("SELECT id FROM local_user").fetchone()[0]
        workspace_id = c.execute("SELECT id FROM workspace").fetchone()[0]
        insert(c, "learning_graph", id="second-graph", space_id=None, workspace_id=workspace_id,
               title="Second", goal="", revision=2, origin="learning", active_version_id=None)
        insert(c, "learning_node", id="second-node", graph_id="second-graph", project_id="p1")
        insert(c, "mastery_state", id="second-state", user_id=user_id, node_id="second-node",
               competency_version=1, level="learning", revision=4, source="self_report",
               confirmed_at="2026-10-09T01:02:03+00:00", project_id="p1")
        columns = [row[1] for row in c.execute("PRAGMA table_info('mastery_state')")]
        before = [tuple(row) for row in c.execute(
            f'SELECT {", ".join(columns)} FROM mastery_state ORDER BY id')]
        other_tables = tables(c) - {"mastery_state", "alembic_version"}
        before_others = {name: table_rows(c, name) for name in other_tables}

    command.upgrade(migration_config(path), MASTERY_SCOPE_REVISION)
    with connect(path) as c:
        assert c.execute("SELECT version_num FROM alembic_version").fetchone()[0] == MASTERY_SCOPE_REVISION
        columns_after = [row[1] for row in c.execute("PRAGMA table_info('mastery_state')")]
        assert columns_after == columns[:3] + ["scope_key"] + columns[3:]
        # (e) Every pre-existing row keeps its id/level/revision/timestamps and gains its own scope.
        assert [tuple(row[:-1]) for row in c.execute(
            f'SELECT {", ".join(columns)}, scope_key FROM mastery_state ORDER BY id')] == before
        scopes = sorted((row[0], row[1], row[2], row[3]) for row in c.execute(
            "SELECT m.id, m.scope_key, m.project_id, n.project_id FROM mastery_state m "
            "JOIN learning_node n ON n.id=m.node_id"
        ))
        assert len(scopes) == len(before)
        assert all(scope == f"project:{project_id}" and project_id == node_project_id
                   for _id, scope, project_id, node_project_id in scopes)
        # No general row is ever manufactured by the migration.
        assert c.execute(
            "SELECT count(*) FROM mastery_state WHERE scope_key='general'"
        ).fetchone()[0] == 0
        assert c.execute(
            "SELECT count(*) FROM mastery_state WHERE scope_key != 'project:' || project_id"
        ).fetchone()[0] == 0
        assert {name: table_rows(c, name) for name in other_tables} == before_others
        assert ("second-state", "project:p1", "p1", "p1") in scopes
        # The scope dimension replaces the old per-user/node/competency unique key.
        insert(c, "mastery_state", id="general-state", user_id=user_id, node_id="second-node",
               competency_version=1, level="mastered", revision=1, source="self_report",
               confirmed_at=None, project_id="p1", scope_key="general")
        with pytest.raises(sqlite3.IntegrityError):
            insert(c, "mastery_state", id="duplicate-general", user_id=user_id, node_id="second-node",
                   competency_version=1, level="applied", revision=2, source="self_report",
                   confirmed_at=None, project_id="p1", scope_key="general")
        insert(c, "mastery_state", id="second-project-state", user_id=user_id, node_id="second-node",
               competency_version=1, level="applied", revision=1, source="self_report",
               confirmed_at=None, project_id="p1", scope_key="project:p2")
        for scope_key in ("", None, "space:anywhere", " project:p2", "project:", "project:" + "x" * 64):
            with pytest.raises(sqlite3.IntegrityError):
                insert(c, "mastery_state", id="invalid-scope", user_id=user_id, node_id="second-node",
                       competency_version=1, level="applied", revision=1, source="self_report",
                       confirmed_at=None, project_id="p1", scope_key=scope_key)
        indexes = {row[1] for row in c.execute("PRAGMA index_list('mastery_state')")}
        assert {"ix_mastery_state_node_id", "ix_mastery_state_project_id",
                "ix_mastery_state_user_id"} <= indexes
        assert_valid(c)
        baseline = list(c.iterdump())

    with pytest.raises(RuntimeError, match="backup|restore|downgrade|scope"):
        command.downgrade(migration_config(path), TASK_ASSOCIATION_REVISION)
    with connect(path) as c:
        assert list(c.iterdump()) == baseline


@pytest.mark.parametrize("corruption", ["space", "proposal", "confirmation", "session", "workspace"])
def test_work_identity_rejects_unresolved_ownership_without_mutation(tmp_path, corruption):
    path = legacy_fixture(tmp_path / "invalid-work.db")
    command.upgrade(migration_config(path), LEARNING_REVISION)
    with sqlite3.connect(path) as c:
        if corruption == "space":
            c.execute("UPDATE task SET space_id=(SELECT id FROM space WHERE project_id='p2' LIMIT 1) WHERE id='t1'")
        elif corruption == "proposal":
            c.execute("UPDATE proposal SET project_id='p2' WHERE id='pr1'")
        elif corruption == "confirmation":
            c.execute("UPDATE proposal SET status='draft' WHERE id='pr1'")
        elif corruption == "session":
            c.execute("UPDATE task SET session_id='c1' WHERE id='t1'")
        else:
            c.execute("UPDATE project SET workspace_id='missing' WHERE id='p1'")
        baseline = list(c.iterdump())
    with pytest.raises(RuntimeError, match="ownership|Proposal|Work"):
        command.upgrade(migration_config(path), "head")
    with connect(path) as c:
        assert list(c.iterdump()) == baseline


@pytest.mark.parametrize("corruption", ["space", "workspace", "title"])
def test_learning_identity_upgrade_rejects_invalid_ownership_without_mutation(tmp_path, corruption):
    path = legacy_fixture(tmp_path / "invalid-learning.db")
    command.upgrade(migration_config(path), DOMAIN_REVISION)
    with sqlite3.connect(path) as c:
        if corruption == "space":
            c.execute("UPDATE learning_graph SET space_id='missing' WHERE active_version_id='v2'")
        elif corruption == "workspace":
            c.execute("UPDATE project SET workspace_id='missing' WHERE id='p1'")
        else:
            c.execute("UPDATE project SET title=' ' WHERE id='p1'")
        baseline = list(c.iterdump())
    with pytest.raises(RuntimeError, match="Learning|ownership|title"):
        command.upgrade(migration_config(path), "head")
    with connect(path) as c:
        assert list(c.iterdump()) == baseline


def test_fresh_upgrade_has_domain_tables_and_retires_legacy(tmp_path):
    path = tmp_path / "fresh.db"
    command.upgrade(migration_config(path), "head")
    with connect(path) as c:
        assert {"local_user", "workspace", "space", "session", "context_snapshot", "learning_graph",
                "learning_node", "practice", "assessment", "mastery_state", "artifact_version", "agent_definition"} <= tables(c)
        assert RETIRED.isdisjoint(tables(c))
        assert {f"legacy_{name}" for name in RETIRED} <= tables(c)
        assert c.execute("SELECT version_num FROM alembic_version").fetchone()[0] == CURRENT_HEAD_REVISION
        assert c.execute("SELECT count(*) FROM agent_definition").fetchone()[0] == 3
        assert_valid(c)


def test_legacy_nodes_use_exact_definitions_and_completion_is_not_mastery(tmp_path):
    path = legacy_fixture(tmp_path / "legacy.db")
    command.upgrade(migration_config(path), "head")
    with connect(path) as c:
        assert c.execute("SELECT count(*) FROM learning_node").fetchone()[0] == 5
        assert c.execute("SELECT count(*) FROM learning_node_revision").fetchone()[0] == 5
        rows = c.execute("SELECT m.level, r.title FROM mastery_state m JOIN learning_node_revision r ON r.node_id=m.node_id ORDER BY r.title").fetchall()
        assert [tuple(r) for r in rows] == [("unknown", "Completed"), ("mastered", "Stable")]
        assert c.execute("SELECT count(*) FROM assessment WHERE kind='legacy_import' AND confirmed_by_user=0").fetchone()[0] == 3
        assert c.execute("SELECT mapping_status FROM domain_import_map WHERE source_table='learning_state' AND source_key='ls3'").fetchone()[0] == "needs_review"
        assert c.execute("SELECT active_version_id FROM learning_graph g JOIN space s ON s.id=g.space_id WHERE s.project_id='p1'").fetchone()[0] == "v2"
        assert c.execute("SELECT count(*) FROM graph_edge").fetchone()[0] == 0
        assert_valid(c)


def test_historical_message_context_order_and_unavailable_binding_are_preserved(tmp_path):
    path = legacy_fixture(tmp_path / "context.db")
    command.upgrade(migration_config(path), "head")
    with connect(path) as c:
        rows = c.execute("SELECT id, seq, session_id, legacy_conversation_id, context_snapshot_id FROM message ORDER BY seq").fetchall()
        assert [(r[0], r[1], r[2], r[3]) for r in rows] == [("m-z", 1, "c1", "c1"), ("m-a", 2, "c1", "c1")]
        assert rows[0][4] == rows[1][4]
        assert c.execute("SELECT count(*) FROM context_snapshot WHERE source='legacy_import'").fetchone()[0] == 3
        focus = json.loads(c.execute("SELECT focus FROM context_snapshot WHERE id=?", (rows[0][4],)).fetchone()[0])
        assert focus["graph_version_id"] == "v1"
        assert c.execute("SELECT title FROM learning_node_revision WHERE id=?", (focus["node_revision_id"],)).fetchone()[0] == "Before"
        assert json.loads(c.execute("SELECT current_focus FROM session WHERE id='c3'").fetchone()[0])["context_unavailable"] is True
        assert "conversation_id" not in {r[1] for r in c.execute("PRAGMA table_info(message)")}
        assert all(r[2] != "legacy_conversation" for r in c.execute("PRAGMA foreign_key_list(message)"))
        assert_valid(c)


def test_practice_answers_attempts_assets_work_and_ledger_are_preserved(tmp_path):
    path = legacy_fixture(tmp_path / "preservation.db")
    preserved = ["run_event", "approval", "usage_record", "budget", "material", "annotation"]
    with connect(path) as c:
        before = {t: [tuple(r) for r in c.execute(f'SELECT * FROM "{t}" ORDER BY id')] for t in preserved}
        archived = {t: [tuple(r) for r in c.execute(f'SELECT * FROM "{t}" ORDER BY id')] for t in RETIRED}
    command.upgrade(migration_config(path), "head")
    with connect(path) as c:
        assert {t: [tuple(r) for r in c.execute(f'SELECT * FROM "{t}" ORDER BY id')] for t in preserved} == before
        assert {t: [tuple(r) for r in c.execute(f'SELECT * FROM "legacy_{t}" ORDER BY id')] for t in RETIRED} == archived
        assert c.execute("SELECT solution, test_code FROM practice_coding_config WHERE practice_id='e1'").fetchone()[:] == ("private original solution", "original test source")
        assert c.execute("SELECT node_id, node_revision_id FROM practice WHERE id='e2'").fetchone()[:] == (None, None)
        assert c.execute("SELECT mapping_status FROM domain_import_map WHERE source_table='exercise' AND source_key='e2'").fetchone()[0] == "needs_review"
        attempt = c.execute("SELECT submission, status, stdout, exit_code, session_id FROM practice_attempt WHERE id='a1'").fetchone()
        assert json.loads(attempt[0]) == {"language": "python", "code": "original submission"}
        assert attempt[1:] == ("passed", "test output", 0, None)
        assert c.execute("SELECT count(*) FROM space_material WHERE material_id='mat1'").fetchone()[0] == 2
        proposal = c.execute("SELECT space_id, delivery_space_id FROM proposal WHERE id='pr1'").fetchone()
        assert proposal[0] == proposal[1] == c.execute("SELECT space_id FROM task WHERE id='t1'").fetchone()[0]
        assert c.execute("SELECT status FROM task WHERE id='t1'").fetchone()[0] == "completed"
        assert c.execute("SELECT content FROM artifact_version WHERE artifact_id='art1' AND version=1").fetchone()[0] == "original artifact"
        assert c.execute("SELECT status, visibility FROM artifact WHERE id='art1'").fetchone()[:] == ("draft", "run_only")
        assert c.execute("SELECT count(*) FROM memory_entry WHERE id='mem1' AND project_id IS NULL AND deleted=0 AND user_id IS NOT NULL").fetchone()[0] == 1
        assert_valid(c)


def test_migration_ids_are_deterministic_across_independent_copies(tmp_path):
    source = legacy_fixture(tmp_path / "source.db")
    paths = [tmp_path / "one.db", tmp_path / "two.db"]
    for path in paths:
        with sqlite3.connect(source) as original, sqlite3.connect(path) as target:
            original.backup(target)
        command.upgrade(migration_config(path), "head")
    with connect(paths[0]) as one, connect(paths[1]) as two:
        for table in ["local_user", "workspace", "space", "learning_node", "context_snapshot", "domain_import_map"]:
            assert [tuple(r) for r in one.execute(f'SELECT * FROM "{table}" ORDER BY id')] == [tuple(r) for r in two.execute(f'SELECT * FROM "{table}" ORDER BY id')]


def test_head_refuses_destructive_downgrade_without_mutating_data(tmp_path):
    path = legacy_fixture(tmp_path / "downgrade.db")
    command.upgrade(migration_config(path), "head")
    with connect(path) as c:
        before = list(c.iterdump())
    with pytest.raises(RuntimeError, match="backup|restore|downgrade"):
        command.downgrade(migration_config(path), "base")
    with connect(path) as c:
        assert list(c.iterdump()) == before


def test_head_enforces_message_session_reference_and_sequence(tmp_path):
    path = legacy_fixture(tmp_path / "constraints.db")
    command.upgrade(migration_config(path), "head")
    with connect(path) as c:
        snapshot = c.execute("SELECT context_snapshot_id FROM message WHERE id='m-z'").fetchone()[0]
        insert(c, "message", id="valid-new", session_id="c1", seq=3, context_snapshot_id=snapshot,
               role="user", content="fixture")
        for values in [{"session_id": "missing", "seq": 1}, {"session_id": "c1", "seq": 1}, {"session_id": None, "seq": 3}]:
            with pytest.raises(sqlite3.IntegrityError):
                insert(c, "message", id="bad", context_snapshot_id=snapshot, role="user", content="fixture", **values)


def test_external_migration_connection_restores_foreign_keys(tmp_path):
    path = tmp_path / "external.db"
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        connection.commit()
        statements = []
        event.listen(connection, "before_cursor_execute", lambda conn, cursor, statement, params, ctx, many: statements.append(statement))
        config = migration_config(path)
        config.attributes["connection"] = connection
        command.upgrade(config, LEGACY_REVISION)
        assert any("CREATE TABLE project" in statement for statement in statements)
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == LEGACY_REVISION
    engine.dispose()


@pytest.mark.parametrize("invalid_active", ["missing", "draft", "rejected"])
def test_invalid_source_rolls_back_all_domain_revisions_and_restores_connection(tmp_path, invalid_active):
    path = legacy_fixture(tmp_path / "invalid.db")
    with connect(path) as c:
        if invalid_active == "missing":
            c.execute("UPDATE project SET active_roadmap_id='not-a-version' WHERE id='p1'")
        else:
            c.execute("UPDATE roadmap_version SET status=? WHERE id='v2'", (invalid_active,))
    with connect(path) as c:
        baseline = list(c.iterdump())
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    with engine.connect() as connection:
        config = migration_config(path)
        config.attributes["connection"] = connection
        with pytest.raises(RuntimeError, match="roadmap"):
            command.upgrade(config, "head")
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
    engine.dispose()
    with connect(path) as c:
        assert list(c.iterdump()) == baseline
        assert_valid(c)


def test_repeating_head_upgrade_preserves_every_row(tmp_path):
    path = legacy_fixture(tmp_path / "repeat.db")
    command.upgrade(migration_config(path), "head")
    with connect(path) as c:
        upgraded = list(c.iterdump())
    command.upgrade(migration_config(path), "head")
    with connect(path) as c:
        assert list(c.iterdump()) == upgraded


@pytest.mark.parametrize("original", [
    {"kind": "learning_node", "roadmap_id": "v4", "node_id": "stable"},
    {"kind": "learning_node", "roadmap_id": "v1", "node_id": "stable", "title": "untrusted"},
    {"kind": "project"},
    ["invalid context"],
])
def test_invalid_or_unconfirmed_historical_context_is_not_bound(tmp_path, original):
    path = legacy_fixture(tmp_path / "unconfirmed.db")
    with connect(path) as c:
        insert(c, "roadmap_version", id="v4", project_id="p1", title="Draft", version=3, status="draft",
               source="user", nodes=json.dumps([{"id": "stable", "title": "Stable", "description": "same definition"}]))
        c.execute("UPDATE conversation SET context=? WHERE id='c1'", (json.dumps(original),))
    command.upgrade(migration_config(path), "head")
    with connect(path) as c:
        focus = json.loads(c.execute("SELECT current_focus FROM session WHERE id='c1'").fetchone()[0])
        assert focus["type"] == "space"
        assert focus["context_unavailable"] is True
        raw = c.execute("SELECT resolved_context FROM context_snapshot WHERE session_id='c1'").fetchone()[0]
        assert json.loads(raw)["legacy_context"] == original
        assert_valid(c)


def test_conversation_memories_change_layer_without_guessing_session_or_confirmation(tmp_path):
    path = legacy_fixture(tmp_path / "memory.db")
    with connect(path) as c:
        insert(c, "memory_candidate", id="mc1", project_id="p1", layer="conversation", content="pending candidate",
               source="unstructured historical source", status="pending", memory_entry_id=None)
        insert(c, "memory_entry", id="me1", project_id="p1", layer="conversation", content="historical entry",
               source="unstructured historical source", candidate_id="old-session-candidate",
               history=json.dumps([{"content": "previous content"}]), deleted=True)
    command.upgrade(migration_config(path), "head")
    with connect(path) as c:
        assert c.execute("SELECT layer, status, session_id, user_id, source FROM memory_candidate WHERE id='mc1'").fetchone()[:] == (
            "session", "pending", None, None, "unstructured historical source"
        )
        entry = c.execute("SELECT layer, status, session_id, user_id, source, history, deleted, revoked_reason "
                          "FROM memory_entry WHERE id='me1'").fetchone()
        assert entry[:5] == ("session", "revoked", None, None, "unstructured historical source")
        assert json.loads(entry[5]) == [{"content": "previous content"}]
        assert entry[6:] == (1, "legacy_deleted")
        assert_valid(c)
