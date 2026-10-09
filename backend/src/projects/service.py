import re
import shutil
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from src.errors import AppError
from src.materials.service import is_reparse
from src.models import Project, utcnow

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Text = Annotated[str, StringConstraints(min_length=1, max_length=100_000, pattern=r"\S")]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


async def require_entity(session: AsyncSession, model, entity_id: str):
    entity = await session.get(model, entity_id)
    if entity is None:
        raise AppError("NOT_FOUND", f"{model.__name__} not found", 404)
    return entity


async def lock_project(session: AsyncSession, project_id: str):
    """Acquire SQLite's writer lock before allocating versions or making decisions."""
    result = await session.execute(
        update(Project).where(Project.id == project_id).values(updated_at=utcnow())
    )
    if result.rowcount != 1:
        raise AppError("NOT_FOUND", "Project not found", 404)
    return await require_entity(session, Project, project_id)


def remove_project_files(data_dir: Path, material_ids: list[str], run_ids: list[str]) -> None:
    """Remove only known per-ID application folders without following reparse points."""
    owned = {
        "materials": material_ids,
        "scratch": run_ids,
        "applications": run_ids,
        "control/runs": run_ids,
    }
    data_root = data_dir.resolve()
    for relative_root, identifiers in owned.items():
        root = data_dir / relative_root
        resolved_root = root.resolve()
        if not resolved_root.is_relative_to(data_root):
            continue
        try:
            if is_reparse(root):
                continue
        except OSError:
            continue
        for identifier in identifiers:
            if not re.fullmatch(r"[0-9a-fA-F-]{36}", identifier):
                continue
            target = root / identifier
            try:
                if is_reparse(target):
                    continue
            except OSError:
                continue
            if not target.is_dir():
                continue
            try:
                shutil.rmtree(target)
            except FileNotFoundError:
                pass
