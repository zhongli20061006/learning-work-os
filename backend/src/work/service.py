import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from src.errors import AppError
from src.materials import service as material_service
from src.models import new_id


@dataclass
class Change:
    path: str
    original: bytes | None
    replacement: bytes | None


@dataclass
class Application:
    source: Path
    backup_dir: Path
    changes: list[Change]
    applied: list[Change] = field(default_factory=list)
    created_directories: list[Path] = field(default_factory=list)

    def rollback(self):
        for change in reversed(self.applied):
            target = material_service.safe_child(self.source, change.path, allow_missing=True)
            if change.original is None:
                if target.is_file():
                    target.unlink()
            else:
                _replace_bytes(target, change.original)
        for directory in reversed(self.created_directories):
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()
        self.applied.clear()


def _replace_bytes(target: Path, data: bytes):
    temporary = target.with_name(f".{target.name}.learning-os-{new_id()}.tmp")
    try:
        with temporary.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()


def _content(path: Path) -> bytes:
    if not path.is_file() or path.stat().st_size > material_service.MAX_FILE_BYTES:
        raise AppError("UNSAFE_FILE", "Only supported regular text files can be applied")
    data = path.read_bytes()
    if len(data) > material_service.MAX_FILE_BYTES:
        raise AppError("UNSAFE_FILE", "File exceeds the application size limit")
    return data


def prepare_application(run, material, data_dir: Path) -> Application:
    result = run.result
    if not isinstance(result, dict):
        raise AppError("INVALID_RESULT", "Run does not contain reviewable file changes", 409)
    source_raw, workspace_raw = result.get("source_path"), result.get("workspace_path")
    if not isinstance(source_raw, str) or not isinstance(workspace_raw, str):
        raise AppError("INVALID_RESULT", "Run source and workspace are missing", 409)
    source = material_service.safe_root(source_raw)
    workspace = material_service.safe_root(workspace_raw)
    if source != Path(material.source_path).resolve():
        raise AppError("SOURCE_MISMATCH", "Run source differs from its approved material", 409)
    if not run.workspace_path or workspace != Path(run.workspace_path).resolve():
        raise AppError(
            "WORKSPACE_MISMATCH", "Run workspace differs from the recorded execution workspace", 409
        )
    if (
        not workspace.is_relative_to(data_dir.resolve())
        or workspace == source
        or source.is_relative_to(workspace)
    ):
        raise AppError(
            "UNSAFE_WORKSPACE", "Execution workspace must be isolated inside application data", 400
        )
    if workspace == Path(material.snapshot_path).resolve():
        raise AppError("UNSAFE_WORKSPACE", "Execution workspace cannot be the source snapshot", 400)
    baseline = result.get("baseline_manifest")
    expected = {path: entry["sha256"] for path, entry in material.manifest.items()}
    if not isinstance(baseline, dict) or baseline != expected:
        raise AppError("BASELINE_MISMATCH", "Run baseline differs from the imported material snapshot", 409)
    paths = result.get("changed_files")
    if (
        not isinstance(paths, list)
        or len(paths) > material_service.MAX_FILES
        or not all(isinstance(path, str) for path in paths)
    ):
        raise AppError("INVALID_RESULT", "Changed files must be a bounded list of relative paths")
    if len(set(paths)) != len(paths):
        raise AppError("INVALID_RESULT", "Changed file paths must be unique")
    for path in [*baseline, *paths]:
        material_service.relative_path(path)
        if not material_service.eligible_file(path):
            raise AppError("UNSAFE_FILE", "Sensitive files and unsupported file types cannot be applied")
    candidate_manifest = result.get("candidate_manifest")
    if not isinstance(candidate_manifest, dict) or set(candidate_manifest) != set(paths):
        raise AppError("INVALID_RESULT", "Run has no complete manifest for its reviewed changes", 409)
    originals = {}
    # Every source hash is checked before any backup or source write.
    for path, expected_hash in baseline.items():
        target = material_service.safe_child(source, path, allow_missing=True)
        if not target.is_file():
            raise AppError("SOURCE_CONFLICT", f"Original file is missing or changed: {path}", 409)
        data = _content(target)
        if hashlib.sha256(data).hexdigest() != expected_hash:
            raise AppError("SOURCE_CONFLICT", f"Original file changed since import: {path}", 409)
        originals[path] = data
    changes = []
    total = 0
    for path in sorted(paths):
        target = material_service.safe_child(source, path, allow_missing=True)
        if path not in baseline and target.exists():
            raise AppError("SOURCE_CONFLICT", f"New file already exists in the original project: {path}", 409)
        candidate = material_service.safe_child(workspace, path, allow_missing=True)
        replacement = _content(candidate) if candidate.exists() else None
        reviewed_hash = candidate_manifest[path]
        actual_hash = hashlib.sha256(replacement).hexdigest() if replacement is not None else None
        if reviewed_hash != actual_hash:
            raise AppError("RESULT_CONFLICT", f"Reviewed file changed after the run: {path}", 409)
        if replacement is not None:
            try:
                content = replacement.decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise AppError("UNSAFE_FILE", "Binary file changes cannot be applied") from exc
            if b"\x00" in replacement or material_service.SECRET_CONTENT.search(content):
                raise AppError("UNSAFE_FILE", "Binary or secret content cannot be applied")
            total += len(replacement)
        if total > material_service.MAX_TOTAL_BYTES:
            raise AppError("RESULT_TOO_LARGE", "File changes exceed the application size limit")
        original = originals.get(path)
        if original is None and replacement is None:
            raise AppError("INVALID_RESULT", f"Changed file is absent from source and workspace: {path}")
        if original != replacement:
            changes.append(Change(path, original, replacement))
    backup_dir = data_dir / "applications" / run.id / new_id()
    backup_dir.mkdir(parents=True, exist_ok=False)
    material_service.safe_root(str(backup_dir))
    for change in changes:
        if change.original is not None:
            target = backup_dir / "original" / change.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(change.original)
    (backup_dir / "manifest.json").write_text(
        json.dumps(
            {
                "run_id": run.id,
                "source_path": str(source),
                "files": [
                    {
                        "path": change.path,
                        "original_sha256": hashlib.sha256(change.original).hexdigest()
                        if change.original is not None
                        else None,
                        "replacement_sha256": hashlib.sha256(change.replacement).hexdigest()
                        if change.replacement is not None
                        else None,
                    }
                    for change in changes
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return Application(source, backup_dir, changes)


def apply_application(application: Application):
    try:
        for change in application.changes:
            target = material_service.safe_child(application.source, change.path, allow_missing=True)
            # Detect edits between preflight and replacement, and roll back earlier replacements.
            current = _content(target) if target.exists() else None
            if current != change.original:
                raise AppError("SOURCE_CONFLICT", f"File changed during application: {change.path}", 409)
            if change.replacement is None:
                target.unlink()
                application.applied.append(change)
            else:
                missing = []
                parent = target.parent
                while not parent.exists():
                    missing.append(parent)
                    parent = parent.parent
                for directory in reversed(missing):
                    directory.mkdir()
                    application.created_directories.append(directory)
                _replace_bytes(target, change.replacement)
                application.applied.append(change)
    except (OSError, AppError) as exc:
        application.rollback()
        if isinstance(exc, AppError):
            raise
        raise AppError(
            "APPLICATION_FAILED", "File application failed and previous changes were restored", 500
        ) from exc
