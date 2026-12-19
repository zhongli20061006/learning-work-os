import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from src.errors import AppError
from src.materials import service as material_service
from src.models import ExecutionRun, new_id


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
    journal_path: Path
    applied: list[Change] = field(default_factory=list)
    created_directories: list[Path] = field(default_factory=list)

    def rollback(self):
        # Recheck all source and backup hashes before compensating partial writes.
        result = _recover_journal(self.journal_path, applied={change.path for change in self.applied})
        if result["state"] != "rolled_back":
            raise AppError("APPLICATION_NEEDS_REVIEW", "源文件或备份发生变化，请人工核对。", 409)
        for directory in reversed(self.created_directories):
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()
        self.applied.clear()


def mark_committed(path: Path):
    _write_journal(path, _read_journal(path) | {"state": "committed"})


def _write_journal(path: Path, value: dict) -> None:
    """Atomically persist the application phase before/after source writes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}-{new_id()}.tmp")
    try:
        for attempt in range(20):
            try:
                with temporary.open("w", encoding="utf-8", newline="\n") as handle:
                    json.dump(value, handle, ensure_ascii=False, sort_keys=True, indent=2)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary, path)
                break
            except (FileNotFoundError, PermissionError):
                # Keep the previous complete journal if Windows holds the file.
                if attempt == 19:
                    raise
                path.parent.mkdir(parents=True, exist_ok=True)
                time.sleep(0.05)
    finally:
        if temporary.exists():
            temporary.unlink()


def _read_journal(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AppError("APPLICATION_JOURNAL_INVALID", "Application recovery journal is unreadable.", 500) from exc
    if not isinstance(value, dict):
        raise AppError("APPLICATION_JOURNAL_INVALID", "Application recovery journal is invalid.", 500)
    return value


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
    journal_path = backup_dir / "manifest.json"
    manifest = {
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
        "state": "prepared",
        "applied_paths": [],
    }
    _write_journal(journal_path, manifest)
    return Application(source, backup_dir, changes, journal_path)


def apply_application(application: Application):
    manifest = _read_journal(application.journal_path)
    manifest.update({"state": "applying", "applied_paths": []})
    _write_journal(application.journal_path, manifest)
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
            manifest["applied_paths"] = [item.path for item in application.applied]
            _write_journal(application.journal_path, manifest)
        manifest.update({"state": "applied", "applied_paths": [item.path for item in application.applied]})
        _write_journal(application.journal_path, manifest)
    except (OSError, AppError) as exc:
        application.rollback()
        if isinstance(exc, AppError):
            raise
        raise AppError(
            "APPLICATION_FAILED", "File application failed and previous changes were restored", 500
        ) from exc


def _hash_or_none(path: Path) -> str | None:
    if not path.exists():
        return None
    return hashlib.sha256(_content(path)).hexdigest()


def _recover_journal(path: Path, *, applied: set[str] | None = None) -> dict:
    manifest = _read_journal(path)
    state = manifest.get("state")
    if state not in {"applying", "applied"}:
        return {"run_id": manifest.get("run_id"), "state": state, "path": str(path)}
    source = material_service.safe_root(str(manifest.get("source_path", "")))
    changes = manifest.get("files")
    if not isinstance(changes, list) or not source:
        manifest["state"] = "needs_review"
        manifest["recovery_error"] = "invalid_manifest"
        _write_journal(path, manifest)
        return {"run_id": manifest.get("run_id"), "state": "needs_review", "path": str(path)}
    if applied is not None:
        # A conflict on a later file must never undo another writer's edit.
        changes = [item for item in changes if item["path"] in applied]
    states = []
    for item in changes:
        relative = item.get("path")
        if not isinstance(relative, str):
            states.append("ambiguous")
            break
        target = material_service.safe_child(source, relative, allow_missing=True)
        current_hash = _hash_or_none(target) if target.exists() else None
        if current_hash == item.get("original_sha256"):
            states.append("original")
        elif current_hash == item.get("replacement_sha256"):
            states.append("replacement")
        else:
            states.append("ambiguous")
    if not changes or (states and all(state == "original" for state in states)):
        manifest["state"] = "rolled_back"
        manifest["applied_paths"] = []
        _write_journal(path, manifest)
        return {"run_id": manifest.get("run_id"), "state": "rolled_back", "path": str(path)}
    if not states or "ambiguous" in states:
        manifest["state"] = "needs_review"
        manifest["recovery_error"] = "source_differs_from_original_and_replacement"
        _write_journal(path, manifest)
        return {"run_id": manifest.get("run_id"), "state": "needs_review", "path": str(path)}
    replacements = []
    for item, state in zip(reversed(changes), reversed(states)):
        if state != "replacement":
            continue
        relative = item["path"]
        target = material_service.safe_child(source, relative, allow_missing=True)
        original = None
        if item["original_sha256"] is not None:
            backup = material_service.safe_child(path.parent / "original", relative, allow_missing=True)
            if backup.is_file():
                original = _content(backup)
            if original is None or hashlib.sha256(original).hexdigest() != item["original_sha256"]:
                return _needs_review(path, manifest, "invalid_backup")
        replacements.append((target, item["replacement_sha256"], original))
    for target, expected, original in replacements:
        if _hash_or_none(target) != expected:
            return _needs_review(path, manifest, "source_changed_during_recovery")
        if original is None:
            target.unlink()
        else:
            _replace_bytes(target, original)
    manifest["state"] = "rolled_back"
    manifest["applied_paths"] = []
    _write_journal(path, manifest)
    return {"run_id": manifest.get("run_id"), "state": "rolled_back", "path": str(path)}


def _needs_review(path, manifest, reason):
    _write_journal(path, manifest | {"state": "needs_review", "recovery_error": reason})
    return {"state": "needs_review", "path": str(path), "run_id": path.parent.parent.name}


def pending_journals(data_dir: Path) -> list[Path]:
    root = data_dir / "applications"
    return sorted(root.glob("*/*/manifest.json"))


def reconcile_journal(path: Path, run: ExecutionRun | None) -> str | None:
    """Caller holds the SQLite writer lock, including during filesystem reconciliation."""
    try:
        manifest = _read_journal(path)
        state = manifest.get("state")
        if state not in {"applying", "applied"}:
            return state if state == "needs_review" else None
        if (run is None or run.kind != "coding" or manifest.get("run_id") != run.id
                or path.parent.parent.name != run.id):
            return _needs_review(path, manifest, "unverified_run")["state"]
        result = run.result or {}
        if run.status == "succeeded" and result.get("applied") and result.get("backup_path") == str(path.parent):
            mark_committed(path)
            return "committed"
        if run.status != "awaiting_review" or result.get("applied") or result.get("backup_path"):
            return _needs_review(path, manifest, "uncertain_commit")["state"]
        if not result.get("source_path") or Path(result["source_path"]).resolve() != Path(manifest["source_path"]).resolve():
            return _needs_review(path, manifest, "source_mismatch")["state"]
        baseline = result.get("baseline_manifest")
        candidates = result.get("candidate_manifest")
        if not isinstance(baseline, dict) or not isinstance(candidates, dict):
            return _needs_review(path, manifest, "missing_run_manifest")["state"]
        expected = [{"path": name, "original_sha256": baseline.get(name), "replacement_sha256": digest}
                    for name, digest in sorted(candidates.items()) if baseline.get(name) != digest]
        if manifest.get("files") != expected:
            return _needs_review(path, manifest, "manifest_mismatch")["state"]
        return _recover_journal(path)["state"]
    except (OSError, AppError, KeyError, TypeError, ValueError):
        return "needs_review"
