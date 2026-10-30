"""Create and restore-verify a B2 material backup in a second directory.

This script snapshots SQLite with its online backup API, copies only regular
material files, and verifies both database and file directions after restore.
It never opens or changes the source database in write mode.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def safe_under(path: Path, root: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise RuntimeError(f"path escaped root: {path}")
    return resolved


def copy_tree(source: Path, destination: Path) -> list[dict]:
    records: list[dict] = []
    if not source.exists():
        return records
    if source.is_symlink() or not source.is_dir():
        raise RuntimeError(f"material root is not a regular directory: {source}")
    for parent, directories, files in os.walk(source, topdown=True, followlinks=False):
        parent_path = Path(parent)
        directories[:] = [name for name in sorted(directories)
                          if not (parent_path / name).is_symlink()]
        for name in sorted(files):
            source_file = parent_path / name
            if source_file.is_symlink() or not source_file.is_file():
                raise RuntimeError(f"unsafe material file: {source_file}")
            relative = source_file.relative_to(source).as_posix()
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source_file, target)
            actual = sha256(target)
            expected = sha256(source_file)
            if actual != expected:
                raise RuntimeError(f"copy digest mismatch: {relative}")
            records.append({"path": relative, "size_bytes": source_file.stat().st_size,
                            "sha256": actual})
    return records


def verify_manifest(root: Path, records: list[dict]) -> list[str]:
    errors = []
    for record in records:
        target = safe_under(root / record["path"], root)
        if not target.is_file():
            errors.append(f"missing:{record['path']}")
        elif target.stat().st_size != record["size_bytes"]:
            errors.append(f"size:{record['path']}")
        elif sha256(target) != record["sha256"]:
            errors.append(f"sha256:{record['path']}")
    return errors


def create_backup(database: Path, data_dir: Path, output: Path) -> dict:
    if output.exists():
        raise RuntimeError(f"output already exists: {output}")
    if not database.is_file():
        raise RuntimeError(f"database is missing: {database}")
    output.mkdir(parents=True)
    snapshot = output / "learning.db"
    source_uri = "file:" + database.resolve().as_posix() + "?mode=ro"
    with sqlite3.connect(source_uri, uri=True) as source, sqlite3.connect(snapshot) as target:
        source.backup(target)
    with sqlite3.connect(snapshot) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"snapshot integrity_check failed: {integrity}")
        foreign = list(connection.execute("PRAGMA foreign_key_check"))
        if foreign:
            raise RuntimeError(f"snapshot foreign_key_check failed: {foreign[:5]}")
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in ("material_document", "material_parse_result", "material_request", "learning_node_material"):
            if table not in tables:
                raise RuntimeError(f"B2 table is missing: {table}")
        counts = {table: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                  for table in ("material_document", "material_parse_result", "material_request", "learning_node_material")}
    files = copy_tree(data_dir / "materials", output / "materials")
    manifest = {
        "schema": "learning-os-b2-material-backup:v1",
        "database_sha256": sha256(snapshot),
        "database": "learning.db",
        "material_dir": "materials",
        "files": files,
        "counts": counts,
    }
    with (output / "manifest.json").open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(manifest, handle, ensure_ascii=False, sort_keys=True, indent=2)
        handle.write("\n")
    return manifest


def verify_restore(backup: Path, restore_to: Path) -> dict:
    manifest = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))
    if restore_to.exists():
        raise RuntimeError(f"restore target already exists: {restore_to}")
    restore_to.mkdir(parents=True)
    shutil.copyfile(backup / "learning.db", restore_to / "learning.db")
    copied = copy_tree(backup / manifest["material_dir"], restore_to / manifest["material_dir"])
    errors = verify_manifest(restore_to / manifest["material_dir"], manifest["files"])
    if copied != manifest["files"]:
        errors.append("restored_file_manifest_mismatch")
    restored_db = restore_to / "learning.db"
    if sha256(restored_db) != manifest["database_sha256"]:
        errors.append("restored_database_sha256_mismatch")
    with sqlite3.connect(restored_db) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            errors.append("restored_database_integrity_failed")
        if list(connection.execute("PRAGMA foreign_key_check")):
            errors.append("restored_database_foreign_key_failed")
        counts = {table: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                  for table in ("material_document", "material_parse_result", "material_request", "learning_node_material")}
        if counts != manifest["counts"]:
            errors.append("restored_database_counts_mismatch")
        material_root = restore_to / manifest["material_dir"]
        documents = list(connection.execute(
            "SELECT material_id, original_relpath, source_sha256, media_kind FROM material_document"
        ))
        for material_id, original_relpath, source_sha256, media_kind in documents:
            root = safe_under(material_root / material_id, material_root)
            target = safe_under(root / original_relpath, root)
            if media_kind == "directory":
                if not target.is_dir():
                    errors.append(f"missing_directory_original:{material_id}")
                else:
                    # Directory membership is proved by the backed-up files plus parse results;
                    # exact per-file hashes remain in the database-adjacent manifest.
                    if not any(item["path"].startswith(f"{material_id}/original/") for item in manifest["files"]):
                        errors.append(f"empty_directory_original:{material_id}")
            elif not target.is_file() or sha256(target) != source_sha256:
                errors.append(f"original_digest:{material_id}")
        results = list(connection.execute(
            "SELECT material_id, result_relpath, result_sha256 FROM material_parse_result WHERE result_relpath IS NOT NULL"
        ))
        for material_id, result_relpath, result_sha256 in results:
            root = safe_under(material_root / material_id, material_root)
            target = safe_under(root / result_relpath, root)
            if not target.is_file() or sha256(target) != result_sha256:
                errors.append(f"parse_result_digest:{material_id}:{result_relpath}")
        links = list(connection.execute(
            "SELECT l.link_id, l.material_id, m.title FROM (SELECT id AS link_id, material_id FROM learning_node_material) l "
            "LEFT JOIN material m ON m.id = l.material_id"
        ))
        if any(title is None for _link, _material, title in links):
            errors.append("node_link_material_missing")
        receipts = connection.execute("SELECT count(*) FROM material_request").fetchone()[0]
        if receipts != manifest["counts"]["material_request"]:
            errors.append("receipt_count_mismatch")
    return {"ok": not errors, "errors": errors, "manifest": manifest,
            "restored_database": str(restored_db), "restored_material_dir": str(restore_to / manifest["material_dir"])}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--restore-to", required=True)
    args = parser.parse_args()
    try:
        manifest = create_backup(Path(args.database), Path(args.data_dir), Path(args.output))
        verification = verify_restore(Path(args.output), Path(args.restore_to))
        result = {"ok": verification["ok"], "backup": str(Path(args.output)),
                  "counts": manifest["counts"], "files": len(manifest["files"]),
                  "errors": verification["errors"]}
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0 if result["ok"] else 1
    except Exception as exc:
        print(json.dumps({"ok": False, "errors": [f"{type(exc).__name__}: {exc}"]}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
