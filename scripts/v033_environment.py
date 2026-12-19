"""Validate the existing v0.3.3 acceptance binding without upgrading its store."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

DEFAULT_MANIFEST = ROOT / "data/control/b2-acceptance-8c8be864c0c44ccbbb50e1cf7dcad8e8/control/acceptance-runtime.json"
API_PORT = 18770
FRONTEND_PORT = 5183


def validate_binding(root: Path, manifest_path: Path, expected_revision: str) -> dict:
    root = root.resolve()
    boundary = root / "data/control"
    manifest_path = manifest_path.resolve()
    if not manifest_path.is_relative_to(boundary) or not manifest_path.is_file():
        raise ValueError("Acceptance record must already exist inside this worktree's data/control.")
    record = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    raw_data = Path(record.get("data_dir", ""))
    if not raw_data.is_absolute():
        raise ValueError("Acceptance data directory must be absolute.")
    data = raw_data.resolve()
    if not data.is_relative_to(boundary) or data == boundary:
        raise ValueError("Acceptance data must stay inside this worktree's data/control.")
    if manifest_path.parent != data / "control":
        raise ValueError("Acceptance record and data directory do not belong to the same instance.")
    destination = urlsplit(record.get("url", ""))
    if (destination.scheme != "http" or destination.hostname != "127.0.0.1"
            or destination.port != API_PORT or destination.path not in ("", "/")
            or destination.username or destination.password or destination.query or destination.fragment):
        raise ValueError("This v0.3.3 acceptance entry requires http://127.0.0.1:18770/.")
    database = data / "learning.db"
    if not database.is_file() or not database.resolve().is_relative_to(data):
        raise ValueError("Acceptance database is missing or outside its instance; it will not be created.")
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=3) as connection:
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        revisions = connection.execute("SELECT version_num FROM alembic_version").fetchall()
        if revisions != [(expected_revision,)]:
            raise ValueError("Acceptance Schema does not match this source; no automatic migration is allowed.")
        if connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("Acceptance database integrity check failed.")
        if connection.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Acceptance database has foreign-key violations.")
        pending = connection.execute(
            "SELECT COUNT(*) FROM execution_run WHERE status IN ('queued','running','awaiting_approval')"
        ).fetchone()[0]
        if pending:
            raise ValueError("Acceptance has pending runs; the entry will not resume or cancel them.")
        connection.rollback()
    origin = f"http://127.0.0.1:{API_PORT}"
    return {
        "source_root": str(root), "manifest": str(manifest_path), "data_dir": str(data),
        "host": "127.0.0.1", "port": API_PORT, "api_origin": origin,
        "gateway_url": origin + "/api/v1/gateway", "schema_revision": expected_revision,
        "frontend_port": FRONTEND_PORT, "pending_runs": pending,
    }


def main() -> int:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--frontend-entry", action="store_true", help="Prepare the existing private browser entry")
    options = parser.parse_args()
    try:
        config = Config(str(ROOT / "backend/alembic.ini"))
        config.set_main_option("script_location", str(ROOT / "backend/migrations"))
        head = ScriptDirectory.from_config(config).get_current_head()
        plan = validate_binding(ROOT, options.manifest, head)
        if not (ROOT / "web/dist/index.html").is_file():
            raise ValueError("This worktree has no production frontend; build it explicitly before starting.")
        if options.frontend_entry:
            from src.control_access import launch_document

            plan["frontend_entry"] = str(launch_document(Path(plan["data_dir"]), FRONTEND_PORT))
        print(json.dumps(plan, ensure_ascii=True))
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"v0.3.3 entry refused: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
