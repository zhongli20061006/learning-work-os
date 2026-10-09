"""Reconcile per-project scratch snapshots from earlier development builds."""

import argparse
import asyncio
import json
import re
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]


def workspace() -> tuple[Path, object, object]:
    import sys

    sys.path.insert(0, str(ROOT / "backend"))
    from src.config import settings
    from src.database import Database
    from src.projects.service import remove_project_files

    return settings.data_dir, Database(settings.database_url), remove_project_files


async def reconcile(apply: bool) -> int:
    data_dir, db, remove_files = workspace()
    from src.models import ExecutionRun, Material, Project, RuntimeState, UsageRecord

    try:
        async with db.session() as session:
            live_materials = set(await session.scalars(select(Material.id)))
            live_runs = set(await session.scalars(select(ExecutionRun.id)))
            live_projects = set(await session.scalars(select(Project.id)))
            orphan_usage = [
                record
                for record in await session.scalars(
                    select(UsageRecord).where(~UsageRecord.project_id.in_(live_projects))
                )
                if record.request_payload or record.response_payload
            ]
            data = {
                "orphan_snapshots": sorted(
                    _directory_ids(data_dir / "materials") - live_materials
                ),
                "orphan_run_directories": sorted(
                    (
                        _directory_ids(data_dir / "scratch")
                        | _directory_ids(data_dir / "applications")
                        | _directory_ids(data_dir / "control" / "runs")
                    )
                    - live_runs
                ),
                "old_probe_directories": sorted(
                    name
                    for name in _directory_ids(data_dir / "scratch", probes=True)
                    if name.startswith("probe-")
                ),
                "orphan_usage_payloads": len(orphan_usage),
            }
            if apply:
                for record in orphan_usage:
                    record.request_payload = {}
                    record.response_payload = {}
                credentials = list(
                    await session.scalars(select(RuntimeState).where(RuntimeState.key.like("gateway:%")))
                )
                for credential in credentials:
                    if credential.value.get("run_id") not in live_runs:
                        await session.delete(credential)
                await session.commit()
        print(json.dumps({"applied": apply, "counts": {key: len(value) if isinstance(value, list) else value for key, value in data.items()}}, indent=2))
        if apply:
            material_ids = data["orphan_snapshots"]
            run_ids = data["orphan_run_directories"]
            # The application-owned roots are scoped by the same safe remover as project deletion.
            await asyncio.to_thread(remove_files, data_dir, material_ids, run_ids)
            for identifier in data["old_probe_directories"]:
                candidate = data_dir / "scratch" / identifier
                if re.fullmatch(r"probe-[0-9a-fA-F-]{36}", identifier) and candidate.is_dir() and not candidate.is_symlink():
                    import shutil

                    await asyncio.to_thread(shutil.rmtree, candidate)
        return 0
    finally:
        await db.close()


def _directory_ids(root: Path, *, probes: bool = False) -> set[str]:
    if not root.is_dir() or root.is_symlink():
        return set()
    pattern = r"probe-[0-9a-fA-F-]{36}" if probes else r"[0-9a-fA-F-]{36}"
    return {
        item.name
        for item in root.iterdir()
        if item.is_dir() and not item.is_symlink() and re.fullmatch(pattern, item.name)
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Safely prune UUID folders without a live database owner")
    parser.add_argument("--apply", action="store_true", help="Delete orphan app-owned folders and scrub retained request/response bodies")
    raise SystemExit(asyncio.run(reconcile(parser.parse_args().apply)))
