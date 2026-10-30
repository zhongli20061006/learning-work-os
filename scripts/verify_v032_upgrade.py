"""Verify the v0.3.2 migration on an explicitly named, synthetic 0015 backup.

Never stops a service, opens the formal data directory, or changes the source.
All created databases are retained as evidence, including a failed attempt.
"""
import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
OLD_HEAD = "20261016_0015_node_resources"
NEW_HEAD = "20261025_0018_material_library"


def connect(path):
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    connection.execute("PRAGMA query_only=ON")
    return connection


def copy_database(source, target):
    if target.exists():
        raise RuntimeError("Evidence destination already exists; use a fresh name, never overwrite")
    with connect(source) as src, sqlite3.connect(target) as dst:
        src.backup(dst)


def metadata(path):
    with connect(path) as db:
        return {name: [column[1] for column in db.execute('PRAGMA table_info("' + name + '")')]
                for (name,) in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")
                if name != "alembic_version"}


def fingerprints(path, columns):
    with connect(path) as db:
        db.execute("BEGIN")
        result = {}
        for name, names in columns.items():
            fields = ",".join('"' + field.replace('"', '""') + '"' for field in names)
            rows = []
            for row in db.execute('SELECT ' + fields + ' FROM "' + name.replace('"', '""') + '"'):
                typed = [[type(value).__name__, value.hex() if isinstance(value, bytes) else value] for value in row]
                rows.append(hashlib.sha256(json.dumps(typed, ensure_ascii=True).encode()).digest())
            result[name] = {"rows": len(rows), "sha256": hashlib.sha256(b"".join(sorted(rows))).hexdigest()}
        return result


def integrity(path, expected):
    with connect(path) as db:
        head = db.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        check = db.execute("PRAGMA quick_check").fetchall()
        foreign_keys = db.execute("PRAGMA foreign_key_check").fetchall()
        if head != expected or check != [("ok",)] or foreign_keys:
            raise RuntimeError("Schema/integrity/foreign-key verification failed")
        return {"head": head, "quick_check": "ok", "foreign_key_violations": 0}


def migration(path):
    config = Config(str(ROOT / "backend/alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "backend/migrations"))
    config.set_main_option("sqlalchemy.url", ("sqlite:///" + path.as_posix()).replace("%", "%%"))
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--synthetic", action="store_true", required=True)
    args = parser.parse_args()
    source, destination = args.source.resolve(), args.destination.resolve()
    control = (ROOT / "data/control").resolve()
    if (not source.is_relative_to(control) or not destination.is_relative_to(control)
            or not source.is_file() or source == destination or source.is_symlink()):
        raise RuntimeError("Only explicitly named synthetic evidence in this worktree control directory is allowed")
    if any(p.is_symlink() for p in [source.parent, destination.parent]):
        raise RuntimeError("Evidence directories must not be links")
    integrity(source, OLD_HEAD)
    with connect(source) as db:
        if any(db.execute('SELECT count(*) FROM "' + table + '"').fetchone()[0]
               for table in ("material", "artifact", "usage_record")):
            raise RuntimeError("This bounded verifier only accepts synthetic stores without assets or billed usage")
    columns = metadata(source)
    original = fingerprints(source, columns)
    destination.parent.mkdir(parents=True, exist_ok=True)
    copy_database(source, destination)
    command.upgrade(migration(destination), NEW_HEAD)
    upgraded = integrity(destination, NEW_HEAD)
    if fingerprints(destination, columns) != original:
        raise RuntimeError("An old row changed during migration")
    restored = destination.with_name(destination.stem + ".restored.db")
    copy_database(destination, restored)
    integrity(restored, NEW_HEAD)
    if fingerprints(restored, metadata(destination)) != fingerprints(destination, metadata(destination)):
        raise RuntimeError("Backup/restore does not preserve the upgraded database")
    # 0018 intentionally refuses downgrade because uploaded originals, immutable
    # parse results, node links and receipts are user data. Verify a second-copy
    # restore instead of pretending an irreversible data migration can roll back.
    if fingerprints(source, columns) != original:
        raise RuntimeError("Source changed during verification")
    result = {"status": "PASS", "source": str(source), "destination": str(destination),
              "synthetic_only": True, "formal_data_accessed": False, "source_unchanged": True,
              "protected_old_tables": len(original), "protected_old_rows": sum(t["rows"] for t in original.values()),
              "old_table_fingerprints": original, "upgraded": upgraded, "backup_restore": "PASS",
              "disposable_downgrade_reupgrade": "NOT_APPLICABLE_IRREVERSIBLE_USER_DATA", "assets_and_paid_usage": "not included"}
    destination.with_suffix(".verification.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "old_table_fingerprints"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
