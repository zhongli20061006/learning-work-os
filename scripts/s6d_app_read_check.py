"""S6-D write-release check: prove the current application can read the cut-over DB.

Read-only: opens the production database through the application's own ORM and
reports the business facts it sees. Nothing is written and no model is called.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import func, select  # noqa: E402

from src.database import Database  # noqa: E402
from src.models import (  # noqa: E402
    Artifact,
    ExecutionRun,
    Material,
    Message,
    Project,
    Session,
    Space,
    Task,
    UsageRecord,
    Workspace,
)


async def main() -> int:
    database_path = ROOT / "data" / "learning.db"
    db = Database(f"sqlite+aiosqlite:///{database_path.as_posix()}")
    report: dict = {"database": str(database_path)}
    try:
        async with db.session() as session:
            report["projects"] = [
                {"id": project.id, "title": project.title, "stage": project.stage,
                 "status": project.status,
                 "lifecycle_state": getattr(project, "lifecycle_state", None)}
                for project in (await session.scalars(select(Project).order_by(Project.created_at))).all()
            ]
            report["counts"] = {
                "workspace": await session.scalar(select(func.count()).select_from(Workspace)),
                "space": await session.scalar(select(func.count()).select_from(Space)),
                "session": await session.scalar(select(func.count()).select_from(Session)),
                "message": await session.scalar(select(func.count()).select_from(Message)),
                "task": await session.scalar(select(func.count()).select_from(Task)),
                "material": await session.scalar(select(func.count()).select_from(Material)),
                "artifact": await session.scalar(select(func.count()).select_from(Artifact)),
                "execution_run": await session.scalar(select(func.count()).select_from(ExecutionRun)),
                "usage_record": await session.scalar(select(func.count()).select_from(UsageRecord)),
            }
            report["tasks"] = [
                {"id": task.id, "title": task.title[:60], "status": task.status,
                 "creation_kind": task.creation_kind, "origin": task.origin,
                 "project_id": task.project_id, "space_id": task.space_id}
                for task in (await session.scalars(select(Task))).all()
            ]
            report["recent_sessions"] = [
                {"id": row.id, "title": row.title[:60], "status": row.status, "revision": row.revision}
                for row in (await session.scalars(
                    select(Session).order_by(Session.created_at.desc()).limit(5)
                )).all()
            ]
            ledger = (
                await session.execute(
                    select(
                        func.count(UsageRecord.id),
                        func.coalesce(
                            func.sum(UsageRecord.input_tokens + UsageRecord.output_tokens), 0
                        ),
                    )
                )
            ).one()
            report["usage"] = {"rows": ledger[0], "settled_tokens": ledger[1]}
        report["ok"] = True
    except Exception as error:  # noqa: BLE001
        report["ok"] = False
        report["error"] = f"{type(error).__name__}: {error}"
    finally:
        await db.close()

    out = ROOT / "data" / "control" / "s6-d-cutover-20261012" / "app-read-check.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"report = {out}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
