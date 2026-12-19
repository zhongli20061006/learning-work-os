"""Verify the additive B2 schema upgrade on an explicit control-directory copy."""

from __future__ import annotations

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
HEAD = "20261025_0018_material_library"
OLD_HEADS = {"20261016_0015_node_resources", "20261023_0016_plan_workspace", "20261023_0017_practice_workspace"}
NEW_TABLES = {"material_document", "material_parse_result", "material_request", "learning_node_material"}


def readonly(path: Path):
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    connection.execute("PRAGMA query_only=ON")
    return connection


def copy_database(source: Path, destination: Path) -> None:
    with readonly(source) as old, sqlite3.connect(destination) as new:
        old.backup(new)


def metadata(path: Path) -> dict:
    with readonly(path) as connection:
        head = connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' AND name!='alembic_version' ORDER BY name"
        )]
        integrity = connection.execute("PRAGMA quick_check").fetchall()
        foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
        rows = {}
        for table in tables:
            values = []
            for row in connection.execute('SELECT * FROM "' + table.replace('"', '""') + '"'):
                typed = [[type(value).__name__, value.hex() if isinstance(value, bytes) else value] for value in row]
                values.append(hashlib.sha256(json.dumps(typed, ensure_ascii=True, separators=(",", ":")).encode()).digest())
            rows[table] = {"rows": len(values), "sha256": hashlib.sha256(b"".join(sorted(values))).hexdigest()}
        return {"head": head, "tables": set(tables), "integrity": integrity,
                "foreign_keys": foreign_keys, "rows": rows}


def config(path: Path) -> Config:
    value = Config(str(ROOT / "backend/alembic.ini"))
    value.set_main_option("script_location", str(ROOT / "backend/migrations"))
    value.set_main_option("sqlalchemy.url", ("sqlite:///" + path.as_posix()).replace("%", "%%"))
    return value


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    source, destination = args.source.resolve(), args.destination.resolve()
    control = (ROOT / "data/control").resolve()
    if not source.is_relative_to(control) or not destination.is_relative_to(control):
        raise RuntimeError("Only explicit copies under this worktree's data/control are accepted")
    if not source.is_file() or source.is_symlink() or source == destination or destination.exists():
        raise RuntimeError("Source must be a regular file and destination must be absent")
    destination.parent.mkdir(parents=True, exist_ok=True)
    before = metadata(source)
    if before["head"] not in OLD_HEADS:
        raise RuntimeError(f"Unexpected source head: {before['head']}")
    if before["integrity"] != [("ok",)] or before["foreign_keys"]:
        raise RuntimeError("Source copy is not self-consistent")
    copy_database(source, destination)
    command.upgrade(config(destination), "head")
    after = metadata(destination)
    if after["head"] != HEAD or after["integrity"] != [("ok",)] or after["foreign_keys"]:
        raise RuntimeError("Upgraded destination failed schema or integrity checks")
    if not NEW_TABLES <= after["tables"]:
        raise RuntimeError("One or more B2 tables are missing")
    old_tables = before["tables"]
    changed = [table for table in sorted(old_tables)
               if before["rows"].get(table) != after["rows"].get(table)]
    if changed:
        raise RuntimeError("Existing table rows changed during additive upgrade: " + ", ".join(changed[:5]))
    empty_new = {table: after["rows"][table]["rows"] for table in sorted(NEW_TABLES)}
    if any(empty_new.values()):
        raise RuntimeError("New B2 tables were not empty after schema-only upgrade")
    if before != metadata(source):
        raise RuntimeError("Source copy changed while being verified")
    result = {
        "status": "PASS", "source_head": before["head"], "destination_head": after["head"],
        "source_sha256_sha": hashlib.sha256(json.dumps(before["rows"], sort_keys=True).encode()).hexdigest(),
        "destination_sha256_sha": hashlib.sha256(json.dumps(after["rows"], sort_keys=True).encode()).hexdigest(),
        "old_tables": len(old_tables), "old_rows_unchanged": True, "new_tables": empty_new,
        "integrity": "ok", "foreign_key_violations": 0, "source_unchanged": True,
        "downgrade": "NOT_SUPPORTED_USER_DATA_IS_IRREVERSIBLE",
    }
    destination.with_suffix(".verification.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
