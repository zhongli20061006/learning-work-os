"""B6-A schema changes exercise only disposable 0022 databases and backups."""

import hashlib
import json
import shutil
import sqlite3

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import CheckConstraint, UniqueConstraint, create_engine, inspect
from test_domain_migrations import (
    CURRENT_HEAD_REVISION,
    assert_valid,
    connect,
    insert,
    legacy_fixture,
    migration_config,
    table_rows,
    tables,
)

from src.database import migrate_database

PREVIOUS = "20261101_0022_conversation_lock"
REVISION = "20261103_0023_memory_store"


def memory_fixture(path):
    legacy_fixture(path)
    command.upgrade(migration_config(path), PREVIOUS)
    with connect(path) as connection:
        workspace = connection.execute("SELECT workspace_id FROM project WHERE id='p1'").fetchone()[0]
        node = connection.execute("SELECT id FROM learning_node WHERE project_id='p1' LIMIT 1").fetchone()[0]
        for layer, status, revision in (("project", "confirmed", 3), ("session", "expired", 4),
                                        ("learning", "confirmed", 5)):
            identifier = f"memory-{layer}"
            insert(connection, "memory_candidate", id=f"candidate-{layer}", project_id="p1",
                   workspace_id=workspace, layer=layer, content=f"candidate {layer}", source="user",
                   session_id="c1" if layer == "session" else None,
                   node_id=node if layer == "learning" else None, status="confirmed",
                   memory_entry_id=identifier)
            insert(connection, "memory_entry", id=identifier, project_id="p1", workspace_id=workspace,
                   layer=layer, content=f"retained {layer}", source="user",
                   session_id="c1" if layer == "session" else None,
                   node_id=node if layer == "learning" else None, status=status,
                   candidate_id=f"candidate-{layer}", history=json.dumps([{"content": "prior version"}]),
                   revision=revision, deleted=False)
        for decision in ("pending", "rejected"):
            insert(connection, "memory_candidate", id=f"candidate-{decision}", project_id="p1",
                   workspace_id=workspace, layer="project", content=f"retained {decision}",
                   source="user", status=decision)
        insert(connection, "memory_entry", id="memory-deleted", project_id="p1", workspace_id=workspace,
               layer="project", content="", source="user", candidate_id="deleted-candidate",
               history="[]", origin="{}", status="expired", deleted=True, revision=7)
    return path


def test_memory_store_upgrade_preserves_scope_history_usage_and_restores_backup(tmp_path):
    path = memory_fixture(tmp_path / "memory-store.db")
    backup = tmp_path / "before-0023.db"
    with connect(path) as connection:
        original_tables = tables(connection) - {"alembic_version"}
        columns = {name: [column[1] for column in connection.execute(f'PRAGMA table_info("{name}")')]
                   for name in original_tables}
        before = {name: table_rows(connection, name) for name in original_tables}
        baseline = list(connection.iterdump())
        with sqlite3.connect(backup) as destination:
            connection.backup(destination)

    command.upgrade(migration_config(path), REVISION)
    with connect(path) as connection:
        # Existing deleted identities become tombstones, without reviving their text
        # or rewriting the B5 revisions that old frozen references carry.
        assert connection.execute("SELECT status FROM memory_entry WHERE id='memory-deleted'").fetchone()[0] == "revoked"
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == REVISION
        for name in original_tables:
            projection = ",".join(f'"{column}"' for column in columns[name])
            actual = sorted((tuple(row) for row in connection.execute(f'SELECT {projection} FROM "{name}"')), key=repr)
            expected = before[name]
            if name == "memory_entry":
                status_index, deleted_index = columns[name].index("status"), columns[name].index("deleted")
                expected = [tuple("revoked" if index == status_index and row[deleted_index] else value
                                  for index, value in enumerate(row)) for row in expected]
                expected.sort(key=repr)
            assert actual == expected, name
        assert all(row[0] == 1 for row in connection.execute("SELECT revision FROM memory_candidate"))
        for table in ("memory_candidate", "memory_entry"):
            assert all(tuple(row) == (None, "[]") for row in connection.execute(
                f"SELECT context_space_id, source_refs FROM {table}"))
        for row in connection.execute("SELECT content, content_sha256, index_dirty, index_generation FROM memory_entry"):
            assert tuple(row[1:]) == (hashlib.sha256(row[0].encode("utf-8")).hexdigest(), 1, 0)
        assert tuple(connection.execute(
            "SELECT content, history, revision, revoked_at, revoked_reason FROM memory_entry WHERE id='memory-deleted'"
        ).fetchone()) == ("", "[]", 7, None, "legacy_deleted")
        assert connection.execute("SELECT count(*) FROM memory_audit_event").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM memory_operation_request").fetchone()[0] == 0
        assert_valid(connection)

    command.downgrade(migration_config(path), PREVIOUS)
    with connect(path) as connection:
        assert tables(connection) - {"alembic_version"} == original_tables
        assert {name: table_rows(connection, name) for name in original_tables} == before
        assert_valid(connection)
    restored = tmp_path / "restored-0022.db"
    shutil.copyfile(backup, restored)
    with connect(restored) as connection:
        assert list(connection.iterdump()) == baseline
        assert_valid(connection)


def test_memory_store_has_one_head_and_old_store_startup_remains_read_only(tmp_path):
    path = memory_fixture(tmp_path / "startup.db")
    with connect(path) as connection:
        baseline = list(connection.iterdump())
    assert ScriptDirectory.from_config(migration_config(path)).get_heads() == [CURRENT_HEAD_REVISION]
    with pytest.raises(RuntimeError, match="DOMAIN_CUTOVER_REQUIRED"):
        migrate_database(f"sqlite+aiosqlite:///{path.as_posix()}")
    with connect(path) as connection:
        assert list(connection.iterdump()) == baseline
    empty = tmp_path / "empty.db"
    migrate_database(f"sqlite+aiosqlite:///{empty.as_posix()}")
    with connect(empty) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == CURRENT_HEAD_REVISION
        assert_valid(connection)


@pytest.mark.parametrize("increment", ["topic", "audit", "receipt", "revocation"])
def test_memory_store_downgrade_preserves_new_facts_and_refuses_loss(tmp_path, increment):
    path = memory_fixture(tmp_path / f"guard-{increment}.db")
    command.upgrade(migration_config(path), REVISION)
    with connect(path) as connection:
        workspace, actor = connection.execute("SELECT id, owner_user_id FROM workspace LIMIT 1").fetchone()
        if increment == "topic":
            space = connection.execute("SELECT id FROM space WHERE project_id='p1' LIMIT 1").fetchone()[0]
            connection.execute("UPDATE memory_entry SET context_space_id=? WHERE id='memory-project'", (space,))
        elif increment == "audit":
            insert(connection, "memory_audit_event", id="audit-new", workspace_id=workspace,
                   actor_user_id=actor, memory_id="memory-project", operation="edit", action="edit",
                   request_id="audit-request", from_revision=3, to_revision=4,
                   content_sha256="a" * 64, scope="{}", source_refs="[]")
        elif increment == "receipt":
            insert(connection, "memory_operation_request", id="receipt-new", workspace_id=workspace,
                   operation="edit", request_id="receipt-request", request_hash="b" * 64,
                   result_refs='{"memory_id":"memory-project","revision":4}')
        else:
            connection.execute("UPDATE memory_entry SET status='revoked', deleted=1, content='', history='[]', "
                               "revoked_at='2026-11-03T00:00:00+00:00', revoked_reason='user_deleted', revision=4 "
                               "WHERE id='memory-project'")
        baseline = list(connection.iterdump())
    with pytest.raises(RuntimeError, match="BACKUP_RESTORE_REQUIRED"):
        command.downgrade(migration_config(path), PREVIOUS)
    with connect(path) as connection:
        assert list(connection.iterdump()) == baseline
        assert_valid(connection)


def test_memory_store_constraints_keep_scope_versions_and_receipt_identity(tmp_path):
    path = memory_fixture(tmp_path / "constraints.db")
    command.upgrade(migration_config(path), REVISION)
    with connect(path) as connection:
        workspace = connection.execute("SELECT id FROM workspace LIMIT 1").fetchone()[0]
        space = connection.execute("SELECT id FROM space WHERE project_id='p1' LIMIT 1").fetchone()[0]
        for sql, parameters in (
            ("UPDATE memory_entry SET context_space_id=? WHERE id='mem1'", (space,)),
            ("UPDATE memory_entry SET context_space_id='missing' WHERE id='memory-project'", ()),
            ("UPDATE memory_entry SET revision=0 WHERE id='memory-project'", ()),
            ("UPDATE memory_entry SET index_generation=-1 WHERE id='memory-project'", ()),
            ("UPDATE memory_candidate SET revision=0 WHERE id='candidate-project'", ()),
            ("UPDATE memory_entry SET status='unknown' WHERE id='memory-project'", ()),
        ):
            with pytest.raises(sqlite3.IntegrityError):
                connection.execute(sql, parameters)
        for identifier in ("first-receipt", "second-receipt"):
            values = dict(id=identifier, workspace_id=workspace, operation="edit", request_id="same-request",
                          request_hash="a" * 64, result_refs="{}")
            if identifier == "first-receipt":
                insert(connection, "memory_operation_request", **values)
            else:
                with pytest.raises(sqlite3.IntegrityError):
                    insert(connection, "memory_operation_request", **values)
        assert_valid(connection)


def test_memory_store_migrated_schema_matches_current_orm_contract(tmp_path):
    from src.models import MemoryCandidate, MemoryEntry
    from src.models.memory import MemoryAuditEvent, MemoryOperationRequest

    path = tmp_path / "schema-contract.db"
    command.upgrade(migration_config(path), REVISION)
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    try:
        inspector = inspect(engine)
        for model in (MemoryCandidate, MemoryEntry, MemoryAuditEvent, MemoryOperationRequest):
            table = model.__table__
            actual_columns = {column["name"]: (str(column["type"]), column["nullable"])
                              for column in inspector.get_columns(table.name)}
            assert actual_columns == {column.name: (str(column.type), column.nullable) for column in table.columns}
            assert set(inspector.get_pk_constraint(table.name)["constrained_columns"]) == {
                column.name for column in table.primary_key.columns}
            assert {tuple(item["column_names"]) for item in inspector.get_unique_constraints(table.name)} == {
                tuple(column.name for column in constraint.columns) for constraint in table.constraints
                if isinstance(constraint, UniqueConstraint)}
            assert {"".join(item["sqltext"].split()) for item in inspector.get_check_constraints(table.name)} == {
                "".join(str(constraint.sqltext).split()) for constraint in table.constraints
                if isinstance(constraint, CheckConstraint)}
            assert {(tuple(item["constrained_columns"]), item["referred_table"], tuple(item["referred_columns"]),
                     item["options"].get("ondelete")) for item in inspector.get_foreign_keys(table.name)} == {
                (tuple(element.parent.name for element in constraint.elements), constraint.referred_table.name,
                 tuple(element.column.name for element in constraint.elements), constraint.ondelete)
                for constraint in table.foreign_key_constraints}
    finally:
        engine.dispose()
