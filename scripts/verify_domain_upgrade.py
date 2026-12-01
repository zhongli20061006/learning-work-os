"""Verify a rehearsal by comparing IDs, ordering and content hashes without emitting content."""

import argparse
import hashlib
import json
import sqlite3

from domain_preflight import (
    MaintenanceError,
    digest,
    emit_error,
    inspect_database,
    parse_json,
    readonly,
    rows,
    tables,
)

ARCHIVED = (
    "conversation",
    "roadmap_version",
    "learning_state",
    "exercise",
    "exercise_attempt",
)
LEGACY_DOMAIN_TARGET = "20261025_0018_material_library"


def row_hashes(records):
    return sorted(digest(row) for row in records)


def artifact_provenance_matches(row, artifacts, versions, maps):
    identifier, run_id = row["id"], row["run_id"]
    artifact = artifacts.get(identifier, {})
    version = versions.get((identifier, 1), {})
    mapping = maps.get(("artifact", identifier, "artifact"), {})
    details = parse_json(mapping.get("details"), dict)
    return (
        artifact.get("source_run_id") == run_id
        and version.get("source_run_id") == run_id
        and artifact.get("current_version_id") == version.get("id")
        and mapping.get("target_id") == identifier
        and details == {"legacy_path": row["path"], "legacy_run_id": run_id}
    )


def verify_upgrade(source, destination):
    with readonly(source) as old, readonly(destination) as new:
        before = inspect_database(old)
        after = inspect_database(new)
        old_tables, new_tables = set(tables(old)), set(tables(new))
        checks = {
            "revision": before["revision"] == ["20261009_0003"]
            and after["revision"] == [LEGACY_DOMAIN_TARGET],
            "integrity": after["integrity_check"] == ["ok"]
            and not after["foreign_key_check"],
        }
        summaries = {}
        for table in sorted(old_tables - {"alembic_version"}):
            target = "legacy_" + table if table in ARCHIVED else table
            source_rows = rows(old, table)
            if target not in new_tables:
                checks[table] = False
                continue
            target_rows = rows(new, target)
            excluded = {
                "project": {"active_roadmap_id"},
                "message": {"conversation_id"},
                "task": {"status"},
                "artifact": {"run_id", "path", "content"},
            }.get(table, set())
            if source_rows:
                expected_columns = set(source_rows[0]) - excluded
                actual_columns = set(target_rows[0]) if target_rows else set()
                same = expected_columns <= actual_columns
                source_projection = [
                    {key: row[key] for key in sorted(expected_columns)}
                    for row in source_rows
                ]
                if table in ("memory_candidate", "memory_entry"):
                    for row in source_projection:
                        if row.get("layer") == "conversation":
                            row["layer"] = "session"
                target_projection = [
                    {key: row.get(key) for key in sorted(expected_columns)}
                    for row in target_rows
                ]
                same = same and row_hashes(source_projection) == row_hashes(
                    target_projection
                )
            else:
                source_projection, target_projection = [], target_rows
                same = not target_rows
            checks[table] = same
            summaries[table] = {
                "source_count": len(source_rows),
                "destination_count": len(target_rows),
                "source_sha256": digest(row_hashes(source_projection)),
                "destination_sha256": digest(row_hashes(target_projection)),
            }
        required = {
            "session",
            "learning_graph",
            "learning_graph_version",
            "learning_node",
            "learning_node_revision",
            "learning_node_resource",
            "graph_version_node",
            "practice",
            "practice_coding_config",
            "practice_attempt",
            "learning_plan_workspace",
            "learning_plan_session",
            "learning_plan_request",
            "practice_interaction_config",
            "practice_workspace",
            "practice_edit_proposal",
            "practice_step_check",
            "material_document",
            "material_parse_result",
            "material_request",
            "learning_node_material",
            "artifact_version",
            "domain_import_map",
            "learning_graph_association",
            "task_association",
        }
        checks["domain_tables"] = required <= new_tables
        if checks["domain_tables"]:
            sessions = {row["id"]: row for row in rows(new, "session")}
            checks["session_ids"] = set(sessions) == {
                row["id"] for row in rows(old, "conversation")
            }
            graph_versions = {
                row["id"]: row for row in rows(new, "learning_graph_version")
            }
            roadmaps = rows(old, "roadmap_version")
            checks["graph_version_ids"] = set(graph_versions) == {
                row["id"] for row in roadmaps
            }
            graph_fields = ("version", "status", "source", "created_at", "updated_at")
            checks["graph_versions"] = all(
                all(
                    graph_versions.get(row["id"], {}).get(key) == row.get(key)
                    for key in graph_fields
                )
                for row in roadmaps
            )
            messages = {row["id"]: row for row in rows(new, "message")}
            ordered = old.execute(
                "SELECT id,conversation_id FROM message ORDER BY created_at,rowid"
            ).fetchall()
            sequences = {}
            message_order = True
            for row in ordered:
                conversation = row["conversation_id"]
                sequences[conversation] = sequences.get(conversation, 0) + 1
                migrated = messages.get(row["id"], {})
                message_order &= (
                    migrated.get("session_id") == conversation
                    and migrated.get("seq") == sequences[conversation]
                    and migrated.get("legacy_conversation_id") == conversation
                )
            checks["message_order"] = message_order
            tasks = {row["id"]: row for row in rows(new, "task")}
            checks["task_statuses"] = all(
                tasks.get(row["id"], {}).get("status")
                == {"todo": "planned", "done": "completed"}.get(
                    row["status"], row["status"]
                )
                for row in rows(old, "task")
            )
            practices = {row["id"]: row for row in rows(new, "practice")}
            coding = {
                row["practice_id"]: row for row in rows(new, "practice_coding_config")
            }
            checks["practice_ids"] = set(practices) == {
                row["id"] for row in rows(old, "exercise")
            }
            checks["practice_content"] = all(
                all(
                    practices.get(row["id"], {}).get(key) == row[key]
                    for key in ("project_id", "title", "instructions")
                )
                and all(
                    coding.get(row["id"], {}).get(key) == row[key]
                    for key in ("starter_code", "solution", "test_code")
                )
                for row in rows(old, "exercise")
            )
            attempts = {row["id"]: row for row in rows(new, "practice_attempt")}
            checks["attempt_ids"] = set(attempts) == {
                row["id"] for row in rows(old, "exercise_attempt")
            }
            checks["attempt_content"] = all(
                all(
                    attempts.get(row["id"], {}).get(key) == row[key]
                    for key in (
                        "created_at",
                        "updated_at",
                        "status",
                        "stdout",
                        "stderr",
                        "exit_code",
                        "run_id",
                    )
                )
                and attempts.get(row["id"], {}).get("practice_id") == row["exercise_id"]
                and parse_json(attempts.get(row["id"], {}).get("submission"), dict)
                == {"language": "python", "code": row["code"]}
                for row in rows(old, "exercise_attempt")
            )
            versions = {
                (row["artifact_id"], row["version"]): row
                for row in rows(new, "artifact_version")
            }
            checks["artifact_content"] = all(
                versions.get((row["id"], 1), {}).get("content") == row["content"]
                and versions.get((row["id"], 1), {}).get("content_hash")
                == hashlib.sha256(row["content"].encode()).hexdigest()
                for row in rows(old, "artifact")
            )
            imports = rows(new, "domain_import_map")
            maps = {
                (row["source_table"], row["source_key"], row["target_type"]): row
                for row in imports
            }
            artifacts = {row["id"]: row for row in rows(new, "artifact")}
            checks["artifact_provenance"] = all(
                artifact_provenance_matches(row, artifacts, versions, maps)
                for row in rows(old, "artifact")
            )
            revisions = {row["id"]: row for row in rows(new, "learning_node_revision")}
            members = {
                (row["graph_version_id"], row["node_id"]): row
                for row in rows(new, "graph_version_node")
            }
            groups = {}
            node_checks = True
            for roadmap in roadmaps:
                for position, node in enumerate(
                    parse_json(roadmap["nodes"], list) or []
                ):
                    source_key = json.dumps(
                        [roadmap["project_id"], roadmap["id"], node["id"]],
                        ensure_ascii=False,
                        separators=(",", ":"),
                    )
                    mapping = maps.get(
                        ("roadmap_node", source_key, "learning_node"), {}
                    )
                    details = parse_json(mapping.get("details"), dict) or {}
                    revision = revisions.get(details.get("node_revision_id"), {})
                    member = members.get((roadmap["id"], mapping.get("target_id")), {})
                    node_checks &= (
                        bool(mapping)
                        and revision.get("node_id") == mapping.get("target_id")
                        and revision.get("title") == node.get("title", "")
                        and revision.get("objective") == node.get("description", "")
                        and parse_json(revision.get("knowledge_points"), list) == []
                        and member.get("position") == position
                        and details.get("original") == node
                    )
                    groups.setdefault((roadmap["project_id"], node["id"]), []).append(
                        (
                            digest(
                                [node.get("title", ""), node.get("description", "")]
                            ),
                            mapping.get("target_id"),
                        )
                    )
            for entries in groups.values():
                for definition, node_id in entries:
                    node_checks &= all(
                        (other_definition == definition) == (other_id == node_id)
                        for other_definition, other_id in entries
                    )
            checks["node_mapping"] = bool(node_checks)
            checks["import_map_statuses"] = {
                row["mapping_status"] for row in imports
            } <= {"mapped", "needs_review", "context_unavailable", "imported"}
        failed = sorted(name for name, passed in checks.items() if not passed)
        return {
            "status": "failed" if failed else "verified",
            "source_revision": before["revision"],
            "destination_revision": after["revision"],
            "failed_checks": failed,
            "checks": checks,
            "preservation": summaries,
            "foreign_key_check": after["foreign_key_check"],
            "integrity_check": after["integrity_check"],
            "mapping_status_counts": {
                status: sum(
                    row["mapping_status"] == status
                    for row in rows(new, "domain_import_map")
                )
                for status in sorted(
                    {row["mapping_status"] for row in rows(new, "domain_import_map")}
                )
            }
            if "domain_import_map" in new_tables
            else {},
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--destination", required=True)
    args = parser.parse_args()
    try:
        report = verify_upgrade(args.source, args.destination)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return int(report["status"] != "verified")
    except (
        MaintenanceError,
        sqlite3.Error,
        OSError,
        ValueError,
        TypeError,
        KeyError,
    ) as error:
        return emit_error(error)


if __name__ == "__main__":
    raise SystemExit(main())
