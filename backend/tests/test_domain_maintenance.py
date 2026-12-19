import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

ROOT = Path(__file__).resolve().parents[2]
SECRET = "private-prompt-answer-and-source-must-not-be-printed"


def cli(script, *args, env_override=None):
    env = dict(os.environ)
    env.pop("LEARNING_OS_DATA_DIR", None)
    env.update(env_override or {})
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / script), *map(str, args)],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env=env,
    )


@pytest.fixture
def old_database(tmp_path):
    path = tmp_path / "source.db"
    migrations = tmp_path / "old-migrations"
    (migrations / "versions").mkdir(parents=True)
    shutil.copyfile(ROOT / "backend" / "migrations" / "env.py", migrations / "env.py")
    for name in [
        "2026-10-08_initial_schema.py",
        "2026-10-08_personal_memory.py",
        "2026-10-09_conversation_context.py",
    ]:
        shutil.copyfile(ROOT / "backend" / "migrations" / "versions" / name, migrations / "versions" / name)
    config = Config(str(ROOT / "backend" / "alembic.ini"))
    config.set_main_option("script_location", str(migrations))
    config.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{path.as_posix()}")
    command.upgrade(config, "20261009_0003")
    with sqlite3.connect(path) as db:
        db.execute(
            "INSERT INTO project (title,goal,stage,active_roadmap_id,id,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
            ("Project", SECRET, "learning", None, "p1", "t", "t"),
        )
    return path


def seed(path):
    with sqlite3.connect(path) as db:
        db.execute("UPDATE project SET active_roadmap_id='v1' WHERE id='p1'")
        db.execute(
            "INSERT INTO roadmap_version (id,created_at,updated_at,project_id,title,version,status,nodes,source) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                "v1",
                "t",
                "t",
                "p1",
                SECRET,
                1,
                "confirmed",
                json.dumps([{"id": "n1", "title": SECRET, "description": "a"}]),
                "manual",
            ),
        )
        db.execute(
            "INSERT INTO roadmap_version (id,created_at,updated_at,project_id,title,version,status,nodes,source) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                "v2",
                "t",
                "t",
                "p1",
                SECRET,
                2,
                "confirmed",
                json.dumps([{"id": "n1", "title": SECRET, "description": "b"}]),
                "manual",
            ),
        )
        db.execute(
            "INSERT INTO conversation (id,created_at,updated_at,project_id,title,mode,context) VALUES (?,?,?,?,?,?,?)",
            (
                "c1",
                "t",
                "t",
                "p1",
                SECRET,
                "learning",
                json.dumps({"kind": "learning_node", "roadmap_id": "v1", "node_id": "n1"}),
            ),
        )
        db.execute(
            "INSERT INTO message (id,created_at,updated_at,conversation_id,role,content,run_id) VALUES (?,?,?,?,?,?,?)",
            ("m1", "t", "t", "c1", "user", SECRET, None),
        )
        db.execute(
            "INSERT INTO learning_state (id,created_at,updated_at,project_id,node_id,status,notes) VALUES (?,?,?,?,?,?,?)",
            ("s1", "t", "t", "p1", "missing", "completed", SECRET),
        )
        db.execute(
            "INSERT INTO budget (id,created_at,updated_at,day,used_tokens,reserved_tokens) VALUES (?,?,?,?,?,?)",
            ("b1", "t", "t", "2026-10-09", 12, 7),
        )


def test_preflight_is_read_only_and_redacts_content(old_database):
    seed(old_database)
    before = old_database.read_bytes()
    result = cli("domain_preflight.py", "--source", old_database)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["revision"] == ["20261009_0003"]
    assert report["counts"]["message"] == 1
    assert report["integrity_check"] == ["ok"]
    assert report["foreign_key_check"] == []
    assert report["node_bindings"]["ambiguous"] == [
        {"project_id": "p1", "node_id": "n1", "version_ids": ["v1", "v2"]}
    ]
    assert report["orphans"] == [
        {"table": "learning_state", "id": "s1", "project_id": "p1", "node_id": "missing"}
    ]
    assert SECRET not in result.stdout + result.stderr
    assert old_database.read_bytes() == before


@pytest.mark.parametrize("status", ["queued", "running", "awaiting_approval", "awaiting_review"])
def test_active_runs_block_copy(old_database, tmp_path, status):
    with sqlite3.connect(old_database) as db:
        db.execute(
            "INSERT INTO execution_run (id,created_at,updated_at,project_id,kind,status,input_data,result,permission_level,cancel_requested) VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("r1", "t", "t", "p1", "chat", status, "{}", "{}", 0, 0),
        )
    result = cli(
        "domain_migrate.py", "--source", old_database, "--destination", tmp_path / "copy.db", "--copy-only"
    )
    assert result.returncode != 0
    assert "ACTIVE_RUNS" in result.stdout
    assert not (tmp_path / "copy.db").exists()


def test_wal_backup_preserves_committed_rows_and_refuses_overwrite(old_database, tmp_path):
    target = tmp_path / "copy.db"
    connection = sqlite3.connect(old_database)
    try:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute(
            "INSERT INTO budget (id,created_at,updated_at,day,used_tokens,reserved_tokens) VALUES (?,?,?,?,?,?)",
            ("wal-budget", "t", "t", "2026-10-09", 43, 9),
        )
        connection.commit()
        assert Path(str(old_database) + "-wal").stat().st_size > 0
        result = cli("domain_migrate.py", "--source", old_database, "--destination", target, "--copy-only")
        assert result.returncode == 0, result.stdout + result.stderr
        with sqlite3.connect(target) as db:
            assert db.execute("SELECT used_tokens,reserved_tokens FROM budget").fetchone() == (43, 9)
        again = cli("domain_migrate.py", "--source", old_database, "--destination", target, "--copy-only")
        assert again.returncode != 0
        assert "DESTINATION_EXISTS" in again.stdout
    finally:
        connection.close()


def test_destination_path_boundaries(old_database, tmp_path):
    for target in [ROOT / "data" / "learning.db", old_database, tmp_path / ".." / "escape.db"]:
        result = cli("domain_migrate.py", "--source", old_database, "--destination", target, "--copy-only")
        assert result.returncode != 0
        assert "UNSAFE_DESTINATION" in result.stdout


def test_restore_refuses_ledger_and_business_deltas(old_database, tmp_path):
    target = tmp_path / "copy.db"
    copied = cli("domain_migrate.py", "--source", old_database, "--destination", target, "--copy-only")
    assert copied.returncode == 0, copied.stdout + copied.stderr
    report = Path(json.loads(copied.stdout)["report_path"])
    with sqlite3.connect(target) as db:
        db.execute("UPDATE project SET goal=?", (SECRET,))
        db.execute(
            "INSERT INTO budget (id,created_at,updated_at,day,used_tokens,reserved_tokens) VALUES (?,?,?,?,?,?)",
            ("delta", "t", "t", "2026-10-09", 4, 99),
        )
    before = target.read_bytes()
    result = cli(
        "domain_migrate.py",
        "--restore",
        "--source",
        old_database,
        "--destination",
        target,
        "--manifest",
        report,
    )
    assert result.returncode != 0
    assert "RESTORE_DELTAS" in result.stdout
    assert SECRET not in result.stdout + result.stderr
    assert target.read_bytes() == before


def test_restore_unchanged_isolated_copy(old_database, tmp_path):
    target = tmp_path / "copy.db"
    copied = cli("domain_migrate.py", "--source", old_database, "--destination", target, "--copy-only")
    assert copied.returncode == 0, copied.stdout + copied.stderr
    report = json.loads(copied.stdout)["report_path"]
    result = cli(
        "domain_migrate.py",
        "--restore",
        "--source",
        old_database,
        "--destination",
        target,
        "--manifest",
        report,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["status"] == "restored"


def test_preflight_reports_duplicate_nodes_and_invalid_context_without_content(old_database):
    seed(old_database)
    with sqlite3.connect(old_database) as db:
        nodes = [{"id": "n1", "title": SECRET}, {"id": "n1", "title": SECRET}]
        db.execute("UPDATE roadmap_version SET nodes=? WHERE id='v1'", (json.dumps(nodes),))
        db.execute(
            "UPDATE conversation SET context=?",
            (json.dumps({"kind": "learning_node", "roadmap_id": "absent", "node_id": "n1"}),),
        )
    result = cli("domain_preflight.py", "--source", old_database)
    assert result.returncode == 0
    report = json.loads(result.stdout)
    assert report["node_bindings"]["duplicate"] == [{"project_id": "p1", "version_id": "v1", "node_id": "n1"}]
    assert any(row["id"] == "c1" for row in report["orphans"])
    assert SECRET not in result.stdout + result.stderr


def test_restore_refuses_business_change_without_ledger_delta(old_database, tmp_path):
    target = tmp_path / "copy.db"
    copied = cli("domain_migrate.py", "--source", old_database, "--destination", target, "--copy-only")
    assert copied.returncode == 0
    report = json.loads(copied.stdout)["report_path"]
    with sqlite3.connect(target) as db:
        db.execute("UPDATE project SET goal=?", (SECRET + "changed",))
    result = cli(
        "domain_migrate.py",
        "--restore",
        "--source",
        old_database,
        "--destination",
        target,
        "--manifest",
        report,
    )
    assert result.returncode != 0
    assert json.loads(result.stdout)["changed_tables"] == ["project"]
    assert not json.loads(result.stdout)["ledger_delta"]


def test_rehearsal_and_verifier_preserve_legacy_content_and_detect_tampering(old_database, tmp_path):
    seed(old_database)
    with sqlite3.connect(old_database) as db:
        db.execute("DELETE FROM learning_state")
        db.executemany(
            "INSERT INTO execution_run(id, project_id, kind, status, input_data, result, "
            "permission_level, cancel_requested, created_at, updated_at) "
            "VALUES (?, 'p1', 'chat', 'succeeded', '{}', '{}', 0, 0, 't', 't')",
            [("run-1",), ("run-2",)],
        )
        db.execute(
            "INSERT INTO artifact(id, run_id, kind, path, content, created_at, updated_at) "
            "VALUES ('art', 'run-1', 'answer', 'legacy/output.txt', ?, 't', 't')", (SECRET,)
        )
    before = old_database.read_bytes()
    target = tmp_path / "isolated" / "learning.db"
    result = cli("domain_migrate.py", "--source", old_database, "--data-dir", target.parent)
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["status"] == "verified"
    assert json.loads(result.stdout)["destination_revision"] == ["20261025_0018_material_library"]
    assert old_database.read_bytes() == before
    assert SECRET not in result.stdout + result.stderr
    checked = cli("verify_domain_upgrade.py", "--source", old_database, "--destination", target)
    assert checked.returncode == 0, checked.stdout + checked.stderr
    with sqlite3.connect(target) as db:
        db.execute("UPDATE message SET content='changed' WHERE id='m1'")
    rejected = cli("verify_domain_upgrade.py", "--source", old_database, "--destination", target)
    assert rejected.returncode != 0
    assert "message" in json.loads(rejected.stdout)["failed_checks"]
    assert SECRET not in rejected.stdout + rejected.stderr
    for index, change in enumerate((
        "UPDATE artifact SET source_run_id='run-2' WHERE id='art'",
        "UPDATE artifact_version SET source_run_id='run-2' WHERE artifact_id='art'",
        "UPDATE domain_import_map SET details='{}' WHERE source_table='artifact' AND source_key='art'",
    )):
        changed = tmp_path / f"artifact-{index}.db"
        shutil.copyfile(target, changed)
        with sqlite3.connect(changed) as db:
            db.execute(change)
        rejected = cli("verify_domain_upgrade.py", "--source", old_database, "--destination", changed)
        assert rejected.returncode != 0
        assert "artifact_provenance" in json.loads(rejected.stdout)["failed_checks"]


def test_verifier_rejects_unmigrated_copy(old_database, tmp_path):
    target = tmp_path / "copy.db"
    copied = cli("domain_migrate.py", "--source", old_database, "--destination", target, "--copy-only")
    assert copied.returncode == 0
    result = cli("verify_domain_upgrade.py", "--source", old_database, "--destination", target)
    assert result.returncode != 0
    assert result.stdout, "Verifier must return a redacted JSON verification failure"
    assert "revision" in json.loads(result.stdout)["failed_checks"]


def test_configured_production_hardlink_is_refused(old_database, tmp_path):
    active = tmp_path / "active-data"
    active.mkdir()
    shutil.copyfile(old_database, active / "learning.db")
    alias = tmp_path / "alias.db"
    os.link(active / "learning.db", alias)
    result = cli(
        "domain_migrate.py",
        "--source",
        old_database,
        "--destination",
        alias,
        "--copy-only",
        env_override={"LEARNING_OS_DATA_DIR": str(active)},
    )
    assert result.returncode != 0
    assert json.loads(result.stdout)["error"] == "UNSAFE_DESTINATION"


def test_destination_junction_or_symlink_is_refused(old_database, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "link"
    if os.name == "nt":
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], capture_output=True)
        assert result.returncode == 0, result.stderr.decode(errors="replace")
    else:
        link.symlink_to(outside, target_is_directory=True)
    result = cli(
        "domain_migrate.py", "--source", old_database, "--destination", link / "learning.db", "--copy-only"
    )
    assert result.returncode != 0
    assert json.loads(result.stdout)["error"] == "UNSAFE_DESTINATION"
    assert not (outside / "learning.db").exists()


def test_foreign_key_failure_blocks_copy_without_printing_content(old_database, tmp_path):
    with sqlite3.connect(old_database) as db:
        db.execute(
            "INSERT INTO message (id,created_at,updated_at,conversation_id,role,content) VALUES (?,?,?,?,?,?)",
            ("orphan", "t", "t", "absent", "user", SECRET),
        )
    before = old_database.read_bytes()
    result = cli(
        "domain_migrate.py", "--source", old_database, "--destination", tmp_path / "copy.db", "--copy-only"
    )
    assert result.returncode != 0
    assert json.loads(result.stdout)["error"] == "SOURCE_INTEGRITY_FAILED"
    assert old_database.read_bytes() == before
    assert not (tmp_path / "copy.db").exists()
    assert SECRET not in result.stdout + result.stderr


def test_verifier_accepts_only_intended_memory_layer_conversion(old_database, tmp_path):
    seed(old_database)
    with sqlite3.connect(old_database) as db:
        db.execute("DELETE FROM learning_state")
        db.execute(
            "INSERT INTO memory_candidate (id,created_at,updated_at,project_id,layer,content,source,status,memory_entry_id) VALUES (?,?,?,?,?,?,?,?,?)",
            ("mc1", "t", "t", "p1", "conversation", SECRET, "user", "confirmed", "me1"),
        )
        db.execute(
            "INSERT INTO memory_entry (id,created_at,updated_at,project_id,layer,content,source,candidate_id,history,deleted) VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("me1", "t", "t", "p1", "conversation", SECRET, "user", "mc1", "[]", 0),
        )
    target = tmp_path / "upgraded.db"
    result = cli("domain_migrate.py", "--source", old_database, "--destination", target)
    assert result.returncode == 0, result.stdout + result.stderr
    with sqlite3.connect(target) as db:
        assert db.execute("SELECT layer FROM memory_candidate").fetchone()[0] == "session"
        assert db.execute("SELECT layer FROM memory_entry").fetchone()[0] == "session"
        db.execute("UPDATE memory_entry SET content='changed'")
    checked = cli("verify_domain_upgrade.py", "--source", old_database, "--destination", target)
    assert checked.returncode != 0
    assert "memory_entry" in json.loads(checked.stdout)["failed_checks"]
    assert SECRET not in checked.stdout + checked.stderr


@pytest.mark.parametrize("journal_mode", ["DELETE", "WAL"])
@pytest.mark.parametrize("late_table", ["budget", "project"])
def test_restore_keeps_sqlite_ownership_across_final_check_and_backup(
    old_database, tmp_path, monkeypatch, journal_mode, late_table
):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import domain_migrate

    target = tmp_path / "copy.db"
    copied = cli("domain_migrate.py", "--source", old_database, "--destination", target, "--copy-only")
    assert copied.returncode == 0
    report = Path(json.loads(copied.stdout)["report_path"])
    with sqlite3.connect(target) as db:
        db.execute(f"PRAGMA journal_mode={journal_mode}")
    connect = sqlite3.connect
    outcomes = []

    def late_writer():
        try:
            with connect(target, timeout=0.1) as writer:
                if late_table == "budget":
                    writer.execute(
                        "INSERT INTO budget (id,created_at,updated_at,day,used_tokens,reserved_tokens) VALUES ('late','t','t','2026-10-09',5,99)"
                    )
                else:
                    writer.execute("UPDATE project SET goal='late-business'")
            outcomes.append("committed")
        except sqlite3.OperationalError:
            outcomes.append("blocked")

    class Source(sqlite3.Connection):
        def backup(self, destination, *args, **kwargs):
            thread = threading.Thread(target=late_writer)
            thread.start()
            thread.join(timeout=2)
            assert not thread.is_alive(), "late writer must reach a deterministic commit/refusal"
            return super().backup(destination, *args, **kwargs)

    def source_connection(database, *args, **kwargs):
        if str(database).startswith(old_database.as_uri()):
            kwargs["factory"] = Source
        return connect(database, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", source_connection)
    result = domain_migrate.restore(old_database, target, report)
    assert result["status"] == "restored"
    assert outcomes == ["blocked"], "a committed late delta must never be overwritten by restoration"


def test_rehearsal_preserves_unavailable_legacy_context(old_database, tmp_path):
    seed(old_database)
    with sqlite3.connect(old_database) as db:
        db.execute("DELETE FROM learning_state")
        db.execute("UPDATE conversation SET context=?", (json.dumps([SECRET]),))
    target = tmp_path / "copy.db"
    result = cli("domain_migrate.py", "--source", old_database, "--destination", target)
    assert result.returncode == 0, result.stdout + result.stderr
    with sqlite3.connect(target) as db:
        focus = json.loads(db.execute("SELECT current_focus FROM session WHERE id='c1'").fetchone()[0])
        assert focus["context_unavailable"]
        assert db.execute("SELECT context FROM legacy_conversation WHERE id='c1'").fetchone()[
            0
        ] == json.dumps([SECRET])
    assert SECRET not in result.stdout + result.stderr


def test_preflight_blocks_unconfirmed_active_graph_before_copy(old_database, tmp_path):
    seed(old_database)
    with sqlite3.connect(old_database) as db:
        db.execute("DELETE FROM learning_state")
        db.execute("UPDATE roadmap_version SET status='draft' WHERE id='v1'")
    target = tmp_path / "copy.db"
    result = cli("domain_migrate.py", "--source", old_database, "--destination", target)
    assert result.returncode != 0
    assert json.loads(result.stdout)["error"] == "INVALID_ACTIVE_GRAPH"
    assert not target.exists()
