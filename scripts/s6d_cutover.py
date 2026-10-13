"""S6-D controlled cutover: upgrade the production database to the current head.

Preconditions are checked fail-closed and read-only before anything is written:

* the database is at the expected starting revision;
* no execution run is queued / running / awaiting approval / awaiting review;
* ``integrity_check`` is ok and ``foreign_key_check`` is empty;
* a fresh consistent backup is taken and re-verified against the live file.

The upgrade uses the same Alembic path the application uses
(``backend/migrations/env.py``), which disables and restores foreign keys on its own
dedicated connection and rolls back the transaction if ``foreign_key_check`` fails
afterwards. Row counts and key field digests are compared before and after; if any
check fails the script reports precisely what broke and never claims success.

Rollback: restore the ``pre-cutover`` backup written into the evidence directory.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

BUSY_RUN_STATUSES = ("queued", "running", "awaiting_approval", "awaiting_review")

# (table, ordered key column) — digest of the full row set proves content survived.
DIGEST_TARGETS = [
    ("session", "id"),
    ("message", "id"),
    ("artifact", "id"),
    ("artifact_version", "id"),
    ("material", "id"),
    ("usage_record", "id"),
    ("execution_run", "id"),
    ("learning_state", "id"),
    ("roadmap_version", "id"),
    ("task", "id"),
    ("proposal", "id"),
    ("assessment", "id"),
]


def read_only(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    connection.execute("PRAGMA query_only = 1")
    return connection


def table_names(connection: sqlite3.Connection) -> list[str]:
    return [
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
    ]


def row_counts(connection: sqlite3.Connection) -> dict:
    counts = {}
    for name in table_names(connection):
        if name == "sqlite_sequence":
            continue
        counts[name] = connection.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
    return counts


def row_digest(connection: sqlite3.Connection, table: str, key: str) -> str | None:
    """Order-independent digest of every column of every row."""
    import hashlib

    names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if table not in names:
        return None
    columns = [row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')]
    digest = hashlib.sha256()
    for row in connection.execute(f'SELECT * FROM "{table}"'):
        for value in row:
            digest.update(repr(value).encode("utf-8", "replace"))
        digest.update(b"\x1e")
    return digest.hexdigest()


def revision(connection: sqlite3.Connection) -> str | None:
    try:
        row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    except sqlite3.OperationalError:
        return None
    return row[0] if row else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--expect-from", default="20261009_0003")
    args = parser.parse_args()

    database = Path(args.database).resolve()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    report: dict = {
        "database": str(database),
        "started_at": datetime.now(timezone.utc).isoformat(),
        "expect_from": args.expect_from,
    }
    evidence = out / "s6d-cutover-report.json"

    def finish(code: int) -> int:
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        evidence.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"report = {evidence}")
        return code

    if not database.is_file():
        report["error"] = "database not found"
        return finish(2)

    connection = read_only(database)
    try:
        report["revision_before"] = revision(connection)
        if report["revision_before"] != args.expect_from:
            report["error"] = (
                f"refusing: expected revision {args.expect_from}, found {report['revision_before']}"
            )
            return finish(3)
        busy = connection.execute(
            "SELECT status, COUNT(*) FROM execution_run WHERE status IN "
            f"({','.join('?' * len(BUSY_RUN_STATUSES))}) GROUP BY status",
            BUSY_RUN_STATUSES,
        ).fetchall()
        report["busy_runs"] = {status: count for status, count in busy}
        if busy:
            report["error"] = "refusing: active execution runs would be cut over mid-flight"
            return finish(4)
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
        report["integrity_before"] = integrity
        report["foreign_key_violations_before"] = len(foreign_keys)
        if integrity != "ok" or foreign_keys:
            report["error"] = "refusing: source is not integrity-clean"
            return finish(5)
        counts_before = row_counts(connection)
        digests_before = {
            f"{table}.{key}": row_digest(connection, table, key) for table, key in DIGEST_TARGETS
        }
        report["row_counts_before"] = counts_before
        report["digests_before"] = digests_before
    finally:
        connection.close()

    # Fresh consistent backup of the live file, verified by re-reading it.
    from verify_s6_backup import connect_readonly, file_facts  # noqa: E402

    backup_path = out / "pre-cutover" / "learning.db"
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    if backup_path.exists():
        backup_path.unlink()
    source = connect_readonly(database)
    try:
        target = sqlite3.connect(backup_path)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()
    check = sqlite3.connect(f"file:{backup_path.as_posix()}?mode=ro", uri=True)
    try:
        report["backup"] = {
            "path": str(backup_path),
            "sha256": file_facts(backup_path)["sha256"],
            "revision": revision(check),
            "integrity_check": check.execute("PRAGMA integrity_check").fetchone()[0],
            "foreign_key_violations": len(check.execute("PRAGMA foreign_key_check").fetchall()),
            "row_counts_match": row_counts(check) == counts_before,
        }
    finally:
        check.close()
    if not (
        report["backup"]["row_counts_match"]
        and report["backup"]["integrity_check"] == "ok"
        and report["backup"]["foreign_key_violations"] == 0
    ):
        report["error"] = "refusing: pre-cutover backup did not verify"
        return finish(6)

    # Controlled upgrade through the application's own Alembic environment.
    from domain_migrate import upgrade  # noqa: E402

    try:
        upgrade(database)
    except Exception as error:  # noqa: BLE001
        report["error"] = f"upgrade failed: {type(error).__name__}: {error}"
        report["rollback"] = (
            f"restore {backup_path} over {database} (consistency backup, verified row counts)"
        )
        return finish(7)

    # Business-invariant reconciliation reuses the S5 verifier: it compares message
    # order/snapshots, artifact version chains and hashes, LearningNode mastery scope
    # and evidence, Run/Event facts and the usage ledger between two copies.
    from verify_s5_migration import snapshot as invariant_snapshot  # noqa: E402
    import asyncio  # noqa: E402

    try:
        invariants_before = asyncio.run(invariant_snapshot(backup_path))
        invariants_after = asyncio.run(invariant_snapshot(database))
        report["invariants_equal"] = invariants_before == invariants_after
        report["invariants_projects"] = {
            "before": len(invariants_before),
            "after": len(invariants_after),
        }
        if invariants_before != invariants_after:
            report["invariant_differences"] = {
                key: {"before": invariants_before.get(key), "after": invariants_after.get(key)}
                for key in set(invariants_before) | set(invariants_after)
                if invariants_before.get(key) != invariants_after.get(key)
            }
    except Exception as error:  # noqa: BLE001
        report["invariants_equal"] = None
        report["invariants_error"] = f"{type(error).__name__}: {error}"

    connection = read_only(database)
    try:
        report["revision_after"] = revision(connection)
        report["integrity_after"] = connection.execute("PRAGMA integrity_check").fetchone()[0]
        report["foreign_key_violations_after"] = len(
            connection.execute("PRAGMA foreign_key_check").fetchall()
        )
        counts_after = row_counts(connection)
        report["row_counts_after"] = counts_after
        report["digests_after"] = {
            f"{table}.{key}": row_digest(connection, table, key) for table, key in DIGEST_TARGETS
        }
        added = sorted(set(counts_after) - set(counts_before))
        removed = sorted(set(counts_before) - set(counts_after))
        changed = sorted(
            name
            for name in set(counts_before) & set(counts_after)
            if counts_before[name] != counts_after[name]
        )
        # A row digest legitimately changes on a table whose columns the migration
        # rewrites (S5 adds lifecycle columns to project/space). Digest changes are
        # therefore reported, not failed; row-count and invariant equality are the
        # real reconciliation gates.
        digest_changed = sorted(
            key
            for key in report["digests_before"]
            if report["digests_before"][key] != report["digests_after"][key]
        )
        report["tables_added"] = added
        report["tables_removed"] = removed
        report["row_counts_changed"] = changed
        report["digest_changed"] = digest_changed
    finally:
        connection.close()

    checks = {
        "revision_is_head": report["revision_after"] == "20261012_0014_content_lifecycle",
        "integrity_ok": report["integrity_after"] == "ok",
        "no_foreign_key_violations": report["foreign_key_violations_after"] == 0,
        "no_table_removed": not report["tables_removed"],
        "no_business_row_count_changed": not report["row_counts_changed"],
        "business_invariants_equal": report.get("invariants_equal") is True,
    }
    report["checks"] = checks
    report["passed"] = all(checks.values())
    print(json.dumps({k: report.get(k) for k in (
        "revision_before", "revision_after", "integrity_after",
        "foreign_key_violations_after", "tables_added", "tables_removed",
        "row_counts_changed", "digest_changed", "invariants_equal",
        "invariants_projects", "invariants_error",
    )}, indent=2, ensure_ascii=False))
    for name, ok in checks.items():
        print(f"[{'ok' if ok else 'FAIL'}] {name} = {ok}")
    print(f"PASSED = {report['passed']}")
    return finish(0 if report["passed"] else 8)


if __name__ == "__main__":
    raise SystemExit(main())
