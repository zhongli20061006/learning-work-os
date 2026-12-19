import os
import re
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
UUID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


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


class _ReparsePointDetected(Exception):
    pass


def _check_chain_no_reparse(base: Path, parts: tuple[str, ...]) -> tuple[bool, bool]:
    """Walk base and each relative path segment, rejecting any symlink or reparse point.

    Returns (exists, unsafe_reparse). Never follows reparse points.
    """
    current = base
    try:
        if is_reparse(current):
            return True, True
    except FileNotFoundError:
        return False, False
    for part in parts:
        current = current / part
        try:
            if is_reparse(current):
                return True, True
        except FileNotFoundError:
            return False, False
    return True, False


def _remove_directory_no_reparse(directory: Path) -> None:
    """Recursively remove a directory tree without traversing any symlink or reparse point."""
    with os.scandir(directory) as entries:
        children = list(entries)
    for entry in children:
        child = Path(entry.path)
        try:
            if is_reparse(child):
                raise _ReparsePointDetected()
        except FileNotFoundError:
            continue
        if entry.is_dir(follow_symlinks=False):
            _remove_directory_no_reparse(child)
        else:
            try:
                child.unlink()
            except FileNotFoundError:
                pass
    try:
        directory.rmdir()
    except FileNotFoundError:
        pass


def remove_project_files(data_dir: Path, material_ids: list[str], run_ids: list[str]) -> list[dict[str, str]]:
    """Remove only known per-ID application folders without following reparse points.

    Returns sanitized pending-cleanup entries for any skipped or failed target so
    callers can record diagnostics without exposing user content or external paths.
    """
    owned: dict[tuple[str, ...], list[str]] = {
        ("materials",): list(dict.fromkeys(material_ids)),
        ("scratch",): list(dict.fromkeys(run_ids)),
        ("applications",): list(dict.fromkeys(run_ids)),
        ("control", "runs"): list(dict.fromkeys(run_ids)),
    }
    pending: list[dict[str, str]] = []
    try:
        if is_reparse(data_dir):
            for root_parts, identifiers in owned.items():
                root_label = "/".join(root_parts)
                for identifier in identifiers:
                    safe_id = identifier if UUID_PATTERN.fullmatch(identifier or "") else "invalid_id"
                    pending.append({"root": root_label, "id": safe_id, "reason": "reparse_point"})
            return pending
    except FileNotFoundError:
        return pending
    except OSError as exc:
        for root_parts, identifiers in owned.items():
            root_label = "/".join(root_parts)
            for identifier in identifiers:
                safe_id = identifier if UUID_PATTERN.fullmatch(identifier or "") else "invalid_id"
                pending.append({"root": root_label, "id": safe_id, "reason": type(exc).__name__})
        return pending

    data_root = data_dir.resolve()
    for root_parts, identifiers in owned.items():
        if not identifiers:
            continue
        root_label = "/".join(root_parts)
        try:
            exists, unsafe = _check_chain_no_reparse(data_dir, root_parts)
        except OSError as exc:
            for identifier in identifiers:
                safe_id = identifier if UUID_PATTERN.fullmatch(identifier or "") else "invalid_id"
                pending.append({"root": root_label, "id": safe_id, "reason": type(exc).__name__})
            continue
        if unsafe:
            for identifier in identifiers:
                safe_id = identifier if UUID_PATTERN.fullmatch(identifier or "") else "invalid_id"
                pending.append({"root": root_label, "id": safe_id, "reason": "reparse_point"})
            continue
        if not exists:
            continue
        root = data_dir.joinpath(*root_parts)
        if not root.resolve().is_relative_to(data_root):
            for identifier in identifiers:
                safe_id = identifier if UUID_PATTERN.fullmatch(identifier or "") else "invalid_id"
                pending.append({"root": root_label, "id": safe_id, "reason": "outside_data_root"})
            continue
        for identifier in identifiers:
            if not UUID_PATTERN.fullmatch(identifier or ""):
                pending.append({"root": root_label, "id": "invalid_id", "reason": "invalid_id"})
                continue
            target = root / identifier
            try:
                target_exists, target_unsafe = _check_chain_no_reparse(data_dir, (*root_parts, identifier))
            except OSError as exc:
                pending.append({"root": root_label, "id": identifier, "reason": type(exc).__name__})
                continue
            if target_unsafe:
                pending.append({"root": root_label, "id": identifier, "reason": "reparse_point"})
                continue
            if not target_exists:
                continue
            if not target.resolve().is_relative_to(data_root):
                pending.append({"root": root_label, "id": identifier, "reason": "outside_data_root"})
                continue
            if not target.is_dir():
                continue
            try:
                _remove_directory_no_reparse(target)
            except _ReparsePointDetected:
                pending.append({"root": root_label, "id": identifier, "reason": "reparse_point"})
            except FileNotFoundError:
                pass
            except OSError as exc:
                pending.append({"root": root_label, "id": identifier, "reason": type(exc).__name__})
    return pending
