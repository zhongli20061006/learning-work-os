"""S6-A: SQLite consistent backup, verification and restore rehearsal.

This script is intentionally read-only with respect to its source database:

* the source is opened with SQLite's ``mode=ro`` URI flag and ``PRAGMA query_only``
  is asserted, so any accidental write attempt fails instead of touching the
  production file;
* the backup is produced with the SQLite online-backup API (``Connection.backup``),
  never by copying the file, so a live WAL cannot produce a torn copy;
* the restore rehearsal works on a second copy, never on the source.

Usage:

    python scripts/verify_s6_backup.py \
        --source data/learning.db \
        --out data/control/s6-a-backup-20261012

Exit code 0 means every check passed; any failure exits non-zero with a report.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

TABLES_WITHOUT_ROW_COUNT = {"sqlite_sequence"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def file_facts(path: Path) -> dict:
    stat = path.stat()
    return {
        "path": str(path),
        "size": stat.st_size,
        "mtime": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
        "sha256": sha256_file(path),
    }


def connect_readonly(path: Path) -> sqlite3.Connection:
    """Open the source strictly read-only and prove it with PRAGMA query_only."""
    uri = f"file:{path.as_posix()}?mode=ro&immutable=0"
    connection = sqlite3.connect(uri, uri=True, isolation_level=None)
    connection.execute("PRAGMA query_only = 1")
    enforced = connection.execute("PRAGMA query_only").fetchone()[0]
    if enforced != 1:
        raise RuntimeError("PRAGMA query_only could not be enabled; refusing to continue")
    # Prove the guard: a write must be rejected by SQLite itself.
    try:
        connection.execute("CREATE TABLE __s6_write_probe (id INTEGER)")
    except sqlite3.OperationalError as error:
        message = str(error).lower()
        if "readonly" not in message and "query_only" not in message and "read-only" not in message:
            raise
    else:
        raise RuntimeError("source accepted a write while read-only; refusing to continue")
    return connection


def schema_of(connection: sqlite3.Connection) -> dict:
    rows = connection.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
    ).fetchall()
    return {
        "objects": [
            {"type": row[0], "name": row[1], "table": row[2], "sql": row[3]} for row in rows
        ]
    }


def row_counts(connection: sqlite3.Connection) -> dict:
    names = [
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
    ]
    counts = {}
    for name in names:
        if name in TABLES_WITHOUT_ROW_COUNT:
            continue
        counts[name] = connection.execute(
            f'SELECT COUNT(*) FROM "{name}"'
        ).fetchone()[0]
    return counts


def alembic_revision(connection: sqlite3.Connection) -> str | None:
    try:
        row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    except sqlite3.OperationalError:
        return None
    return row[0] if row else None


def integrity(connection: sqlite3.Connection) -> dict:
    return {
        "integrity_check": connection.execute("PRAGMA integrity_check").fetchall(),
        "foreign_key_check": connection.execute("PRAGMA foreign_key_check").fetchall(),
        "journal_mode": connection.execute("PRAGMA journal_mode").fetchone()[0],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="database to back up (read-only)")
    parser.add_argument("--out", required=True, help="directory for backup and evidence")
    parser.add_argument(
        "--restore-dir",
        default=None,
        help="directory for the restore rehearsal copy (defaults to <out>/restore)",
    )
    args = parser.parse_args()

    source = Path(args.source).resolve()
    out = Path(args.out).resolve()
    restore_dir = Path(args.restore_dir).resolve() if args.restore_dir else out / "restore"
    if not source.is_file():
        print(f"FAIL source not found: {source}", file=sys.stderr)
        return 2

    # The evidence directory must not be the source directory itself (or an ancestor
    # of it), so no accidental write can ever land beside the production database.
    if out == source.parent or out in source.parents:
        print(
            f"FAIL output directory must not be the source directory or its ancestor: {out}",
            file=sys.stderr,
        )
        return 2

    out.mkdir(parents=True, exist_ok=True)
    restore_dir.mkdir(parents=True, exist_ok=True)

    report: dict = {
        "source": file_facts(source),
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "checks": {},
    }

    source_connection = connect_readonly(source)
    try:
        report["checks"]["source_read_only_enforced"] = True
        report["checks"]["source_revision"] = alembic_revision(source_connection)
        source_integrity = integrity(source_connection)
        report["checks"]["source_integrity"] = source_integrity
        source_schema = schema_of(source_connection)
        source_counts = row_counts(source_connection)

        backup_path = out / f"{source.stem}.s6-a-backup.db"
        if backup_path.exists():
            backup_path.unlink()
        destination = sqlite3.connect(backup_path)
        try:
            source_connection.backup(destination)
        finally:
            destination.close()
        report["checks"]["backup_created"] = True
    finally:
        source_connection.close()

    backup_connection = sqlite3.connect(f"file:{backup_path.as_posix()}?mode=ro", uri=True)
    try:
        backup_integrity = integrity(backup_connection)
        backup_schema = schema_of(backup_connection)
        backup_counts = row_counts(backup_connection)
        backup_revision = alembic_revision(backup_connection)
    finally:
        backup_connection.close()

    report["backup"] = file_facts(backup_path)
    report["checks"]["backup_integrity"] = backup_integrity
    report["checks"]["backup_revision"] = backup_revision
    report["checks"]["schema_identical"] = backup_schema == source_schema
    report["checks"]["row_counts_identical"] = backup_counts == source_counts
    report["checks"]["row_counts"] = backup_counts
    if backup_counts != source_counts:
        differing = {
            name: [source_counts.get(name), backup_counts.get(name)]
            for name in sorted(set(source_counts) | set(backup_counts))
            if source_counts.get(name) != backup_counts.get(name)
        }
        report["checks"]["row_count_differences"] = differing

    # Restore rehearsal: copy the backup, open the copy, and re-verify it.
    restored_path = restore_dir / backup_path.name
    if restored_path.exists():
        restored_path.unlink()
    shutil.copy2(backup_path, restored_path)
    restored_connection = sqlite3.connect(f"file:{restored_path.as_posix()}?mode=ro", uri=True)
    try:
        report["checks"]["restored_integrity"] = integrity(restored_connection)
        report["checks"]["restored_row_counts_identical"] = (
            row_counts(restored_connection) == source_counts
        )
        report["checks"]["restored_revision"] = alembic_revision(restored_connection)
    finally:
        restored_connection.close()
    report["restored"] = file_facts(restored_path)

    # The source must be byte-identical after every read we performed.
    report["source_after"] = file_facts(source)
    report["checks"]["source_unchanged"] = (
        report["source"]["sha256"] == report["source_after"]["sha256"]
        and report["source"]["size"] == report["source_after"]["size"]
        and report["source"]["mtime"] == report["source_after"]["mtime"]
    )

    passed = (
        report["checks"]["schema_identical"]
        and report["checks"]["row_counts_identical"]
        and report["checks"]["restored_row_counts_identical"]
        and report["checks"]["source_unchanged"]
        and report["checks"]["backup_integrity"]["integrity_check"] == [("ok",)]
        and report["checks"]["restored_integrity"]["integrity_check"] == [("ok",)]
        and not report["checks"]["backup_integrity"]["foreign_key_check"]
        and not report["checks"]["restored_integrity"]["foreign_key_check"]
    )
    report["passed"] = bool(passed)

    report_path = out / "s6-a-backup-report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"source_sha256      = {report['source']['sha256']}")
    print(f"backup_sha256      = {report['backup']['sha256']}")
    print(f"restored_sha256    = {report['restored']['sha256']}")
    print(f"revision           = {report['checks']['backup_revision']}")
    print(f"tables             = {len(report['checks']['row_counts'])}")
    print(f"schema_identical   = {report['checks']['schema_identical']}")
    print(f"row_counts_equal   = {report['checks']['row_counts_identical']}")
    print(f"restore_ok         = {report['checks']['restored_row_counts_identical']}")
    print(f"source_unchanged   = {report['checks']['source_unchanged']}")
    print(f"report             = {report_path}")
    print(f"PASSED             = {report['passed']}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
