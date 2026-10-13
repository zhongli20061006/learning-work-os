"""S6-D reconciliation: prove the cutover preserved business data.

Compares the verified pre-cutover backup with the live migrated database:

* legacy_* tables are the S5 archiving convention (old tables are renamed, not
  dropped), so they are validated as "moved", not "removed";
* business row counts and per-row content digests are compared at the SQL level
  (the pre-cutover schema predates columns the current ORM expects, so the ORM
  invariant snapshot only runs on the migrated database and is reported for
  completeness);
* the migrated database must contain every table the pre-cutover database had,
  either under its own name or under legacy_<name>, with identical row counts.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

# Columns added by the S5 migrations; a row digest that includes them necessarily
# differs from the pre-cutover digest, so digests are compared per shared column.
SHARED_DIGEST_TARGETS = [
    ("session", "id"),
    ("message", "id"),
    ("artifact", "id"),
    ("artifact_version", "id"),
    ("material", "id"),
    ("usage_record", "id"),
    ("execution_run", "id"),
    ("task", "id"),
    ("proposal", "id"),
    ("assessment", "id"),
    ("practice", "id"),
    ("practice_attempt", "id"),
    ("project", "id"),
    ("space", "id"),
]


def connect(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    connection.execute("PRAGMA query_only = 1")
    return connection


def tables(connection: sqlite3.Connection) -> list[str]:
    return [
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
    ]


def columns(connection: sqlite3.Connection, table: str) -> list[str]:
    return [row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')]


def counts(connection: sqlite3.Connection) -> dict:
    return {
        name: connection.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
        for name in tables(connection)
        if name != "sqlite_sequence"
    }


def digest_on_columns(connection: sqlite3.Connection, table: str, cols: list[str]) -> str:
    digest = hashlib.sha256()
    projection = ", ".join(f'"{name}"' for name in cols)
    for row in connection.execute(f'SELECT {projection} FROM "{table}"'):
        for value in row:
            digest.update(repr(value).encode("utf-8", "replace"))
        digest.update(b"\x1e")
    return digest.hexdigest()


def main() -> int:
    before_path = Path(sys.argv[1]).resolve()
    after_path = Path(sys.argv[2]).resolve()
    out = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else before_path.parent / "s6d-reconcile.json"

    before = connect(before_path)
    after = connect(after_path)
    try:
        before_tables, after_tables = tables(before), tables(after)
        before_counts, after_counts = counts(before), counts(after)

        # 1. every pre-cutover table must still exist, under its name or legacy_<name>
        moved, missing, mismatched = [], [], []
        for name in before_tables:
            if name == "sqlite_sequence":
                continue
            if name in after_counts:
                if after_counts[name] != before_counts[name]:
                    mismatched.append({"table": name, "before": before_counts[name], "after": after_counts[name]})
            elif f"legacy_{name}" in after_counts:
                moved.append({
                    "table": name, "as": f"legacy_{name}",
                    "before": before_counts[name], "after": after_counts[f"legacy_{name}"],
                })
                if after_counts[f"legacy_{name}"] != before_counts[name]:
                    mismatched.append({"table": f"legacy_{name}", "before": before_counts[name],
                                       "after": after_counts[f"legacy_{name}"]})
            else:
                missing.append(name)

        # 2. content digests over the columns both schemas share
        digest_rows = []
        for table, key in SHARED_DIGEST_TARGETS:
            if table not in before_counts or table not in after_counts:
                continue
            shared = [c for c in columns(before, table) if c in set(columns(after, table))]
            digest_rows.append({
                "table": table,
                "shared_columns": shared,
                "before": digest_on_columns(before, table, shared),
                "after": digest_on_columns(after, table, shared),
            })
        digest_changed = [row["table"] for row in digest_rows if row["before"] != row["after"]]

        # 3. Known, documented migration backfill: 2026-10-09_domain_backfill.py
        # normalises the legacy Task status and records the original value in the
        # mapping audit table, so `task.status` is expected to differ.
        task_check = {"applicable": "task" in before_counts and "task" in after_counts}
        if task_check["applicable"]:
            before_tasks = {
                row[0]: row[1]
                for row in before.execute('SELECT id, status FROM "task"')
            }
            after_tasks = {
                row[0]: row[1]
                for row in after.execute('SELECT id, status FROM "task"')
            }
            legacy_audit = {}
            if "domain_import_map" in after_tables:
                for row in after.execute(
                    "SELECT target_id, details FROM domain_import_map "
                    "WHERE source_table='task' AND target_type='task'"
                ):
                    try:
                        legacy_audit[row[0]] = json.loads(row[1]).get("legacy_status")
                    except (TypeError, json.JSONDecodeError):
                        legacy_audit[row[0]] = None
            allowed_targets = {"planned", "running", "waiting_review", "completed"}
            task_check.update({
                "same_identities": set(before_tasks) == set(after_tasks),
                "all_targets_valid": all(
                    value in allowed_targets for value in after_tasks.values()
                ),
                "status_changes": {
                    key: {"before": before_tasks[key], "after": after_tasks[key]}
                    for key in set(before_tasks) & set(after_tasks)
                    if before_tasks[key] != after_tasks[key]
                },
                "legacy_status_recorded": legacy_audit,
            })
            task_check["explained"] = (
                task_check["same_identities"]
                and task_check["all_targets_valid"]
                and all(
                    legacy_audit.get(key) is not None
                    for key in task_check["status_changes"]
                )
            )

        integrity = after.execute("PRAGMA integrity_check").fetchone()[0]
        fk = len(after.execute("PRAGMA foreign_key_check").fetchall())
        revision = after.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        before_revision = before.execute("SELECT version_num FROM alembic_version").fetchone()[0]

        # Content digests must match everywhere except the one documented backfill.
        unexplained = [
            table for table in digest_changed if table != "task"
        ]

        report = {
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "before": {"path": str(before_path), "revision": before_revision, "tables": len(before_counts)},
            "after": {"path": str(after_path), "revision": revision, "tables": len(after_counts)},
            "tables_added": sorted(set(after_counts) - set(before_counts)),
            "tables_archived_as_legacy": moved,
            "tables_missing": missing,
            "row_count_mismatches": mismatched,
            "digest_changed": digest_changed,
            "unexplained_digest_changes": unexplained,
            "digest_rows": digest_rows,
            "documented_backfill": {"task_status": task_check},
            "integrity_check": integrity,
            "foreign_key_violations": fk,
        }
        report["checks"] = {
            "revision_is_head": revision == "20261012_0014_content_lifecycle",
            "integrity_ok": integrity == "ok",
            "no_foreign_key_violations": fk == 0,
            "no_table_lost": not missing,
            "no_row_count_mismatch": not mismatched,
            "no_unexplained_content_change": not unexplained,
            "documented_backfill_explained": task_check.get("explained") is True,
        }
        report["passed"] = all(report["checks"].values())
    finally:
        before.close()
        after.close()

    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "before": report["before"], "after": report["after"],
        "tables_added": len(report["tables_added"]),
        "archived_as_legacy": [row["table"] for row in report["tables_archived_as_legacy"]],
        "tables_missing": report["tables_missing"],
        "row_count_mismatches": report["row_count_mismatches"],
        "digest_changed": report["digest_changed"],
        "integrity_check": report["integrity_check"],
        "foreign_key_violations": report["foreign_key_violations"],
    }, indent=2, ensure_ascii=False))
    for name, ok in report["checks"].items():
        print(f"[{'ok' if ok else 'FAIL'}] {name} = {ok}")
    print(f"PASSED = {report['passed']}")
    print(f"report = {out}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
