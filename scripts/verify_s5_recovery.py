"""Run read-only lifecycle and application-journal reconciliation on an isolated data directory."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from src.database import Database  # noqa: E402
from src.lifecycle.recovery import reconcile_lifecycle  # noqa: E402
from src.work.service import recover_application_journals  # noqa: E402


async def verify(data_dir: Path, database: Path | None) -> dict:
    result = {"journals": recover_application_journals(data_dir), "lifecycle": None}
    if database:
        db = Database(f"sqlite+aiosqlite:///{database.resolve().as_posix()}")
        try:
            async with db.session() as session:
                result["lifecycle"] = await reconcile_lifecycle(session)
        finally:
            await db.close()
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--database", type=Path)
    args = parser.parse_args()
    if not args.data_dir.is_dir():
        parser.error(f"Isolated data directory does not exist: {args.data_dir}")
    result = asyncio.run(verify(args.data_dir, args.database))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
    return 0 if (not result["lifecycle"] or result["lifecycle"]["ok"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
