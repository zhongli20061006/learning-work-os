"""Back up and rehearse domain migrations on explicitly isolated SQLite targets."""

import argparse
import json
import os
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from alembic.util import CommandError
from domain_preflight import (
    ROOT,
    MaintenanceError,
    emit_error,
    inspect_database,
    preflight,
    readonly,
    safe_path,
)
from sqlalchemy.exc import SQLAlchemyError


def validate_destination(source, value):
    destination = safe_path(value, destination=True)
    forbidden = {ROOT / "data" / "learning.db", source}
    configured = os.environ.get("LEARNING_OS_DATA_DIR")
    if configured:
        forbidden.add(Path(configured).absolute() / "learning.db")
    if destination in {item.resolve() for item in forbidden}:
        raise MaintenanceError("UNSAFE_DESTINATION")
    if destination.exists():
        for protected in forbidden:
            if protected.exists() and os.path.samefile(protected, destination):
                raise MaintenanceError("UNSAFE_DESTINATION")
    if destination.parent == (ROOT / "data").resolve():
        raise MaintenanceError("UNSAFE_DESTINATION")
    return destination


def assert_ready(report):
    if report["active_runs"]:
        raise MaintenanceError("ACTIVE_RUNS", {"active_runs": report["active_runs"]})
    if report["foreign_key_check"] or report["integrity_check"] != ["ok"]:
        raise MaintenanceError("SOURCE_INTEGRITY_FAILED")
    if any(item["table"] == "project" for item in report["orphans"]):
        raise MaintenanceError(
            "INVALID_ACTIVE_GRAPH",
            {
                "project_ids": [
                    item["id"]
                    for item in report["orphans"]
                    if item["table"] == "project"
                ]
            },
        )
    if report["node_bindings"]["duplicate"] or any(
        item["table"] == "roadmap_version"
        for item in report["node_bindings"]["invalid"]
    ):
        raise MaintenanceError(
            "INVALID_NODE_BINDINGS", {"node_bindings": report["node_bindings"]}
        )


def backup(db, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    safe_path(destination, destination=True)
    with destination.open("xb"):
        pass
    with sqlite3.connect(destination) as target:
        db.backup(target)


def upgrade(destination):
    sys.path.insert(0, str(ROOT / "backend"))
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine
    from verify_domain_upgrade import LEGACY_DOMAIN_TARGET

    config = Config(str(ROOT / "backend" / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{destination.as_posix()}")
    engine = create_engine(f"sqlite:///{destination.as_posix()}")
    try:
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, LEGACY_DOMAIN_TARGET)
    finally:
        engine.dispose()


def restore(source, destination, manifest):
    manifest = safe_path(manifest)
    report = json.loads(manifest.read_text(encoding="utf-8"))
    if report.get("schema") != "domain-rehearsal/v1" or report.get(
        "destination"
    ) != str(destination):
        raise MaintenanceError("RESTORE_TARGET_UNVERIFIED")
    with readonly(source) as db:
        source_snapshot = inspect_database(db)
        assert_ready(source_snapshot)
        if (
            report.get("source") != str(source)
            or report.get("source_fingerprints") != source_snapshot["fingerprints"]
        ):
            raise MaintenanceError("RESTORE_BACKUP_CHANGED")
        with closing(
            sqlite3.connect(destination.as_uri() + "?mode=rw", uri=True, timeout=10)
        ) as target:
            target.row_factory = sqlite3.Row
            if (
                target.execute("PRAGMA locking_mode=EXCLUSIVE").fetchone()[0]
                != "exclusive"
            ):
                raise MaintenanceError("RESTORE_TARGET_BUSY")
            try:
                target.execute("BEGIN EXCLUSIVE")
            except sqlite3.OperationalError as error:
                raise MaintenanceError("RESTORE_TARGET_BUSY") from error
            current = inspect_database(target)
            assert_ready(current)
            expected = report.get("destination_fingerprints", {})
            changed = sorted(
                table
                for table in set(expected) | set(current["fingerprints"])
                if expected.get(table) != current["fingerprints"].get(table)
            )
            if changed:
                raise MaintenanceError(
                    "RESTORE_DELTAS",
                    {
                        "changed_tables": changed,
                        "ledger_delta": bool({"usage_record", "budget"} & set(changed)),
                        "preservation": "Retain this isolated database and reconcile its delta before any restore.",
                    },
                )
            target.commit()
            db.backup(target)
            restored = inspect_database(target)
            assert_ready(restored)
            if restored["fingerprints"] != source_snapshot["fingerprints"]:
                raise MaintenanceError("RESTORE_VERIFICATION_FAILED")
    return {
        "status": "restored",
        "destination": str(destination),
        "fingerprints": restored["fingerprints"],
    }


def rehearse(source, destination, *, copy_only=False):
    report_path = destination.with_name(destination.name + ".domain-report.json")
    if (
        destination.exists()
        or report_path.exists()
        or any(
            Path(str(destination) + suffix).exists()
            for suffix in ("-wal", "-shm", "-journal")
        )
    ):
        raise MaintenanceError("DESTINATION_EXISTS")
    with readonly(source) as db:
        before = inspect_database(db)
        assert_ready(before)
        if not copy_only and before["revision"] != ["20261009_0003"]:
            raise MaintenanceError(
                "SOURCE_REVISION_UNSUPPORTED", {"revision": before["revision"]}
            )
        backup(db, destination)
    if not copy_only:
        upgrade(destination)
        from verify_domain_upgrade import verify_upgrade

        verification = verify_upgrade(source, destination)
        if verification["status"] != "verified":
            raise MaintenanceError(
                "UPGRADE_VERIFICATION_FAILED",
                {"verification": verification, "destination": str(destination)},
            )
    else:
        verification = {"status": "copy_verified"}
    after = preflight(destination)
    assert_ready(after)
    if copy_only and before["fingerprints"] != after["fingerprints"]:
        raise MaintenanceError("COPY_VERIFICATION_FAILED")
    report = {
        "schema": "domain-rehearsal/v1",
        "status": "copied" if copy_only else "verified",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": str(source),
        "destination": str(destination),
        "source_revision": before["revision"],
        "destination_revision": after["revision"],
        "source_fingerprints": before["fingerprints"],
        "destination_fingerprints": after["fingerprints"],
        "verification": verification,
        "report_path": str(report_path),
    }
    safe_path(report_path, destination=True)
    with report_path.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--destination")
    target.add_argument("--data-dir")
    parser.add_argument("--copy-only", action="store_true")
    parser.add_argument("--restore", action="store_true")
    parser.add_argument("--manifest")
    args = parser.parse_args()
    try:
        source = safe_path(args.source)
        destination = validate_destination(
            source, args.destination or str(Path(args.data_dir) / "learning.db")
        )
        if args.restore:
            if not args.manifest or args.copy_only:
                raise MaintenanceError("RESTORE_MANIFEST_REQUIRED")
            result = restore(source, destination, args.manifest)
        else:
            if args.manifest:
                raise MaintenanceError("MANIFEST_ONLY_FOR_RESTORE")
            result = rehearse(source, destination, copy_only=args.copy_only)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (
        MaintenanceError,
        sqlite3.Error,
        SQLAlchemyError,
        CommandError,
        OSError,
        ValueError,
        RuntimeError,
        ImportError,
        KeyError,
    ) as error:
        return emit_error(error)


if __name__ == "__main__":
    raise SystemExit(main())
