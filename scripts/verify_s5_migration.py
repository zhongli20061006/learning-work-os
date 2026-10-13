"""Compare business invariants between two isolated SQLite copies.

This command never opens the formal database implicitly; both paths must be
provided explicitly and are read through SQLAlchemy's query-only SQLite mode.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import sys
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from src.database import Database  # noqa: E402
from src.lifecycle.invariants import business_invariant_snapshot  # noqa: E402
from src.models import Project  # noqa: E402


async def snapshot(path: Path) -> dict:
    db = Database(f"sqlite+aiosqlite:///{path.resolve().as_posix()}")
    try:
        async with db.engine.begin() as connection:
            await connection.run_sync(lambda raw: raw.exec_driver_sql("PRAGMA query_only=ON"))
        async with db.session() as session:
            projects = list(await session.scalars(select(Project).order_by(Project.id)))
            return {project.id: await business_invariant_snapshot(session, project.id) for project in projects}
    finally:
        await db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    args = parser.parse_args()
    for path in (args.before, args.after):
        if not path.is_file():
            parser.error(f"SQLite copy does not exist: {path}")
        with sqlite3.connect(path) as connection:
            connection.execute("PRAGMA query_only=ON")
            connection.execute("SELECT 1")
    before, after = asyncio.run(snapshot(args.before)), asyncio.run(snapshot(args.after))
    equal = before == after
    print(json.dumps({"equal": equal, "before_projects": len(before), "after_projects": len(after),
                      "before": before, "after": after}, ensure_ascii=False, sort_keys=True, indent=2))
    return 0 if equal else 1


if __name__ == "__main__":
    raise SystemExit(main())
