"""Read-only, content-free SQLite inspection shared by domain maintenance tools."""

import argparse
import hashlib
import json
import sqlite3
import stat
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACTIVE_RUNS = ("queued", "running", "awaiting_approval", "awaiting_review")


class MaintenanceError(Exception):
    def __init__(self, code, details=None):
        super().__init__(code)
        self.code = code
        self.details = details or {}


def safe_path(value, *, destination=False):
    path = Path(value).absolute()
    code = "UNSAFE_DESTINATION" if destination else "UNSAFE_SOURCE"
    if ".." in path.parts or path.drive.startswith("\\\\") or ":" in path.name:
        raise MaintenanceError(code)
    for part in [path, *path.parents]:
        if part.exists() or part.is_symlink():
            info = part.lstat()
            if (
                stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & 0x400
            ):
                raise MaintenanceError(code)
    return path.resolve()


@contextmanager
def readonly(path):
    path = safe_path(path)
    if not path.is_file():
        raise MaintenanceError("SOURCE_MISSING")
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    db.execute("BEGIN")
    try:
        yield db
    finally:
        db.close()


def quote(identifier):
    return '"' + identifier.replace('"', '""') + '"'


def tables(db):
    return sorted(
        row[0]
        for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    )


def rows(db, table):
    return [dict(row) for row in db.execute(f"SELECT * FROM {quote(table)}")]


def digest(value):
    def binary(item):
        if isinstance(item, bytes):
            return {"binary_sha256": hashlib.sha256(item).hexdigest()}
        raise TypeError

    return hashlib.sha256(
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            default=binary,
        ).encode()
    ).hexdigest()


def fingerprint(db):
    result = {}
    for table in tables(db):
        hashes = sorted(digest(row) for row in rows(db, table))
        schema = db.execute(
            "SELECT sql FROM sqlite_master WHERE name=?", (table,)
        ).fetchone()[0]
        result[table] = {
            "count": len(hashes),
            "sha256": digest(hashes),
            "schema_sha256": digest(schema),
        }
    return result


def parse_json(value, expected):
    try:
        parsed = json.loads(value) if isinstance(value, str) else value
        return parsed if isinstance(parsed, expected) else None
    except (ValueError, TypeError):
        return None


def inspect_database(db):
    names = set(tables(db))
    checks = [dict(row) for row in db.execute("PRAGMA foreign_key_check")]
    integrity = [row[0] for row in db.execute("PRAGMA integrity_check")]
    revision = (
        [row[0] for row in db.execute("SELECT version_num FROM alembic_version")]
        if "alembic_version" in names
        else []
    )
    active = (
        [
            {"id": row["id"], "status": row["status"]}
            for row in rows(db, "execution_run")
            if row["status"] in ACTIVE_RUNS
        ]
        if "execution_run" in names
        else []
    )
    definitions = {}
    duplicates = []
    invalid = []
    versions = {}
    if "roadmap_version" in names:
        for roadmap in rows(db, "roadmap_version"):
            nodes = parse_json(roadmap["nodes"], list)
            if nodes is None:
                invalid.append({"table": "roadmap_version", "id": roadmap["id"]})
                continue
            seen = set()
            versions[roadmap["id"]] = (roadmap["project_id"], set(), roadmap["status"])
            for node in nodes:
                if not isinstance(node, dict) or not isinstance(node.get("id"), str):
                    invalid.append({"table": "roadmap_version", "id": roadmap["id"]})
                    continue
                node_id = node["id"]
                versions[roadmap["id"]][1].add(node_id)
                if node_id in seen:
                    duplicates.append(
                        {
                            "project_id": roadmap["project_id"],
                            "version_id": roadmap["id"],
                            "node_id": node_id,
                        }
                    )
                seen.add(node_id)
                key = (roadmap["project_id"], node_id)
                definitions.setdefault(key, []).append(
                    (
                        roadmap["id"],
                        digest([node.get("title", ""), node.get("description", "")]),
                    )
                )
    ambiguous = [
        {
            "project_id": project,
            "node_id": node,
            "version_ids": sorted({item[0] for item in entries}),
        }
        for (project, node), entries in sorted(definitions.items())
        if len({item[1] for item in entries}) > 1
    ]
    orphans = []
    if "project" in names and "roadmap_version" in names:
        for project in rows(db, "project"):
            active_id = project.get("active_roadmap_id")
            active_graph = versions.get(active_id)
            if active_id and (
                not active_graph
                or active_graph[0] != project["id"]
                or active_graph[2] != "confirmed"
            ):
                orphans.append(
                    {"table": "project", "id": project["id"], "version_id": active_id}
                )
    for table in ("learning_state", "exercise"):
        if table in names:
            for row in rows(db, table):
                if (
                    row.get("node_id")
                    and (row["project_id"], row["node_id"]) not in definitions
                ):
                    orphans.append(
                        {
                            "table": table,
                            "id": row["id"],
                            "project_id": row["project_id"],
                            "node_id": row["node_id"],
                        }
                    )
    if "conversation" in names:
        for row in rows(db, "conversation"):
            context = parse_json(row["context"], dict)
            if context is None:
                invalid.append({"table": "conversation", "id": row["id"]})
            elif context.get("kind") == "learning_node":
                version = versions.get(context.get("roadmap_id"))
                if (
                    not version
                    or version[0] != row["project_id"]
                    or version[2] != "confirmed"
                    or context.get("node_id") not in version[1]
                ):
                    orphans.append(
                        {
                            "table": "conversation",
                            "id": row["id"],
                            "project_id": row["project_id"],
                            "node_id": context.get("node_id"),
                        }
                    )
    return {
        "revision": sorted(revision),
        "counts": {
            table: db.execute(f"SELECT COUNT(*) FROM {quote(table)}").fetchone()[0]
            for table in sorted(names)
        },
        "foreign_key_check": checks,
        "integrity_check": integrity if integrity == ["ok"] else ["failed"],
        "active_runs": sorted(active, key=lambda item: item["id"]),
        "node_bindings": {
            "duplicate": duplicates,
            "ambiguous": ambiguous,
            "invalid": invalid,
        },
        "orphans": orphans,
        "fingerprints": fingerprint(db),
    }


def preflight(path):
    with readonly(path) as db:
        return inspect_database(db)


def emit_error(error):
    if isinstance(error, MaintenanceError):
        print(
            json.dumps(
                {"status": "refused", "error": error.code, **error.details},
                ensure_ascii=False,
            )
        )
    else:
        print(
            json.dumps(
                {
                    "status": "refused",
                    "error": "MAINTENANCE_FAILED",
                    "error_type": type(error).__name__,
                }
            )
        )
    return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    args = parser.parse_args()
    try:
        report = preflight(args.source)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return int(
            bool(report["foreign_key_check"] or report["integrity_check"] != ["ok"])
        )
    except (MaintenanceError, sqlite3.Error, OSError, ValueError) as error:
        return emit_error(error)


if __name__ == "__main__":
    raise SystemExit(main())
