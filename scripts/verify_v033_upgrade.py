"""Verify v0.3.3 migration and restore on a named synthetic data directory."""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import stat
import sys
from contextlib import contextmanager
from pathlib import Path

from alembic import command
from alembic.util import CommandError
from domain_migrate import assert_ready, backup
from domain_preflight import (
    ROOT,
    MaintenanceError,
    digest,
    emit_error,
    inspect_database,
    parse_json,
    quote,
    readonly,
    safe_path,
    tables,
)
from sqlalchemy.exc import SQLAlchemyError
from verify_v032_upgrade import migration

EVIDENCE_ROOT = ROOT / ".task-temp"
FORMAL_SCHEMA = "20261016_0015_node_resources"
PREVIOUS_SCHEMA = "20261127_0025_learning_handoff"
TARGET_SCHEMA = "20261128_0026_page_images"
BUSINESS_ROOTS = ("materials", "applications", "scratch")


@contextmanager
def read_regular(path):
    safe_path(path)
    expected = path.lstat()
    if not stat.S_ISREG(expected.st_mode) or expected.st_nlink != 1:
        raise MaintenanceError("UNSAFE_ASSOCIATED_FILE")
    with path.open("rb") as contents:
        opened = os.fstat(contents.fileno())
        if not os.path.samestat(expected, opened) or not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1:
            raise MaintenanceError("ASSOCIATED_FILES_CHANGED")
        yield contents
        safe_path(path)
        current = path.lstat()
        if (not os.path.samestat(opened, current) or current.st_nlink != 1 or current.st_size != opened.st_size
                or current.st_mtime_ns != opened.st_mtime_ns):
            raise MaintenanceError("ASSOCIATED_FILES_CHANGED")


def files(root):
    manifest = {}
    pending = [root / name for name in BUSINESS_ROOTS if (root / name).exists() or (root / name).is_symlink()]
    while pending:
        path = pending.pop()
        safe_path(path)
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            pending.extend(path.iterdir())
        elif stat.S_ISREG(info.st_mode):
            with read_regular(path) as contents:
                manifest[path.relative_to(root)] = hashlib.file_digest(contents, "sha256").hexdigest()
        else:
            raise MaintenanceError("UNSAFE_ASSOCIATED_FILE")
    return manifest


def copy_store(source, destination, manifest):
    destination.mkdir()
    with readonly(source / "learning.db") as db:
        backup(db, destination / "learning.db")
    for relative in sorted(manifest):
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        safe_path(target, destination=True)
        with read_regular(source / relative) as contents, target.open("xb") as output:
            shutil.copyfileobj(contents, output)
    if files(destination) != manifest or files(source) != manifest:
        raise MaintenanceError("ASSOCIATED_FILES_CHANGED")


def snapshot(path):
    with readonly(path / "learning.db") as db:
        report = inspect_database(db)
        assert_ready(report)
    return report


def verify_material_files(store, manifest):
    with readonly(store / "learning.db") as db:
        names = set(tables(db))
        if "material_document" in names:
            for material_id, kind, relative, digest_value, members in db.execute(
                "SELECT d.material_id, d.source_kind, d.original_relpath, d.source_sha256, m.manifest "
                "FROM material_document AS d JOIN material AS m ON m.id = d.material_id"
            ):
                original = Path("materials") / material_id / relative
                if kind == "uploaded_file" and manifest.get(original) != digest_value:
                    raise MaintenanceError("MATERIAL_ORIGINAL_MISMATCH")
                if kind == "uploaded_directory":
                    entries = parse_json(members, dict)
                    if not entries or any(not isinstance(info, dict) or not info.get("sha256")
                                          or manifest.get(original / name) != info["sha256"]
                                          for name, info in entries.items()):
                        raise MaintenanceError("MATERIAL_ORIGINAL_MISMATCH")
        for table, path_column, hash_column in (
            ("material_parse_result", "result_relpath", "result_sha256"),
            ("material_page_image", "image_relpath", "image_sha256"),
        ):
            if table not in names:
                continue
            for material_id, relative, digest_value in db.execute(
                f"SELECT material_id, {path_column}, {hash_column} FROM {table} WHERE {path_column} IS NOT NULL"
            ):
                if not digest_value or manifest.get(Path("materials") / material_id / relative) != digest_value:
                    raise MaintenanceError("MATERIAL_DERIVED_FILE_MISMATCH", {"table": table})


def reconcile_upgrade(source, upgraded, expected_from):
    # The frozen 0023 backfill is the one known rewrite of an existing value.
    # Compare every other old column exactly, independently of column order.
    with readonly(source / "learning.db") as before, readonly(upgraded / "learning.db") as after:
        after_tables = set(tables(after))
        for name in sorted(set(tables(before)) - {"alembic_version"}):
            columns = [row[1] for row in before.execute(f"PRAGMA table_info({quote(name)})")]
            new_columns = [row[1] for row in after.execute(f"PRAGMA table_info({quote(name)})")]
            if name not in after_tables or not set(columns) <= set(new_columns):
                raise MaintenanceError("OLD_COLUMNS_MISSING", {"table": name})
            fields = ", ".join(map(quote, columns))
            sql = f"SELECT {fields} FROM {quote(name)}"
            former = [dict(row) for row in before.execute(sql)]
            if expected_from == FORMAL_SCHEMA and name == "memory_entry":
                by_id = {row[0]: tuple(row[1:]) for row in after.execute(
                    "SELECT id, content_sha256, revoked_reason FROM memory_entry"
                )}
                for row in former:
                    if row["deleted"]:
                        row["status"] = "revoked"
                    expected = (hashlib.sha256(row["content"].encode()).hexdigest(),
                                "legacy_deleted" if row["deleted"] else None)
                    if by_id.get(row["id"]) != expected:
                        raise MaintenanceError("INVALID_0023_MEMORY_BACKFILL")
            if sorted(map(digest, former)) != sorted(digest(dict(row)) for row in after.execute(sql)):
                raise MaintenanceError("OLD_ROWS_CHANGED", {"table": name})
        if (after.execute("SELECT 1 FROM provider_config WHERE daily_page_image_token_limit != 1000000 "
                          "OR daily_page_image_call_limit != 300 LIMIT 1").fetchone()
                or any(after.execute(f"SELECT 1 FROM {name} LIMIT 1").fetchone()
                       for name in ("page_image_budget", "material_page_image"))):
            raise MaintenanceError("INVALID_0026_BACKFILL")


def verify_rehearsal(source, destination, expected_from, expected_to):
    evidence_root = safe_path(EVIDENCE_ROOT)
    source = safe_path(source)
    destination = safe_path(destination, destination=True)
    if (source == evidence_root or not source.is_relative_to(evidence_root)
            or destination == evidence_root or not destination.is_relative_to(evidence_root)
            or source.is_relative_to(destination) or destination.is_relative_to(source)
            or not source.is_dir() or not destination.parent.is_dir() or destination.exists()):
        raise MaintenanceError("UNSAFE_REHEARSAL_PATH")
    if expected_from not in {FORMAL_SCHEMA, PREVIOUS_SCHEMA} or expected_to != TARGET_SCHEMA:
        raise MaintenanceError("UNSUPPORTED_REHEARSAL_REVISIONS")
    for name in ("learning.db", "learning.db-wal", "learning.db-shm", "learning.db-journal"):
        path = safe_path(source / name)
        if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
            raise MaintenanceError("UNSAFE_REHEARSAL_SOURCE")
    before = snapshot(source)
    if before["revision"] != [expected_from]:
        raise MaintenanceError("SOURCE_REVISION_MISMATCH")
    manifest = files(source)
    verify_material_files(source, manifest)
    destination.mkdir()
    saved, candidate, restored = [destination / name for name in ("backup", "candidate", "restored")]
    copy_store(source, saved, manifest)
    if snapshot(saved)["fingerprints"] != before["fingerprints"]:
        raise MaintenanceError("BACKUP_VERIFICATION_FAILED")
    copy_store(saved, candidate, manifest)
    command.upgrade(migration(candidate / "learning.db"), expected_to)
    after = snapshot(candidate)
    if after["revision"] != [expected_to]:
        raise MaintenanceError("DESTINATION_REVISION_MISMATCH")
    reconcile_upgrade(saved, candidate, expected_from)
    copy_store(candidate, restored, manifest)
    if snapshot(restored)["fingerprints"] != after["fingerprints"]:
        raise MaintenanceError("RESTORE_VERIFICATION_FAILED")
    verify_material_files(restored, manifest)
    if snapshot(source)["fingerprints"] != before["fingerprints"]:
        raise MaintenanceError("SOURCE_CHANGED")
    report = {
        "status": "verified",
        "source_revision": expected_from,
        "destination_revision": expected_to,
        "protected_table_count": len(before["fingerprints"]) - 1,
        "protected_usage_rows": before["fingerprints"]["usage_record"]["count"],
        "associated_file_count": len(manifest),
        "foreign_keys_verified": True,
        "backup_verified": True,
        "restored_copy_verified": True,
    }
    with (destination / "verification.json").open("x", encoding="utf-8") as out:
        json.dump(report, out, indent=2)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic", action="store_true", required=True)
    parser.add_argument("--source", type=Path, required=True, help="Existing synthetic data directory under .task-temp")
    parser.add_argument("--destination", type=Path, required=True, help="Fresh evidence directory under .task-temp")
    parser.add_argument("--expected-from", required=True)
    parser.add_argument("--expected-to", required=True)
    args = parser.parse_args()
    try:
        report = verify_rehearsal(args.source, args.destination, args.expected_from, args.expected_to)
    except (MaintenanceError, sqlite3.Error, SQLAlchemyError, CommandError, OSError, ValueError, RuntimeError) as error:
        return emit_error(error)
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
