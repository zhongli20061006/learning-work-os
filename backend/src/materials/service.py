import ast
import hashlib
import os
import re
import stat
from pathlib import Path, PurePosixPath

from src.errors import AppError

MAX_FILES = 2_000
MAX_FILE_BYTES = 1_000_000
MAX_TOTAL_BYTES = 20_000_000
SKIP_DIRS = {
    ".git",
    ".svn",
    ".hg",
    ".codex",
    ".aws",
    ".ssh",
    ".idea",
    ".vscode",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "coverage",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}
TEXT_EXTENSIONS = {
    ".py",
    ".pyi",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".vue",
    ".svelte",
    ".html",
    ".css",
    ".scss",
    ".less",
    ".md",
    ".mdx",
    ".rst",
    ".txt",
    ".toml",
    ".json",
    ".yaml",
    ".yml",
    ".xml",
    ".sql",
    ".sh",
    ".ps1",
    ".bat",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".cc",
    ".rs",
    ".go",
    ".java",
    ".kt",
    ".swift",
    ".rb",
    ".php",
    ".ini",
    ".cfg",
}
SPECIAL_TEXT_FILES = {"dockerfile", "makefile", "license", "readme", ".gitignore", ".dockerignore"}
SECRET_FILE = re.compile(
    r"(^\.env($|\.)|(^|[._-])(secret|secrets|credentials|credential|id_rsa|id_ed25519)([._-]|$)|"
    r"\.(pem|key|p12|pfx|keystore)$|^\.npmrc$|^\.pypirc$|^\.netrc$)",
    re.IGNORECASE,
)
SECRET_CONTENT = re.compile(
    r"-----BEGIN (?:[A-Z ]*PRIVATE KEY)-----|\bAKIA[0-9A-Z]{16}\b|"
    r"\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,})\b|"
    r"(?i:(?:api[_-]?key|password|secret|(?:access|auth)[_-]?token|token)['\"]?\s*[:=]\s*['\"]?)(?!"
    r"(?:your|example|placeholder|changeme|dummy|test|\$|\{|<))[A-Za-z0-9/+_=.-]{12,}"
)


def is_reparse(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def safe_root(raw_path: str, *, require_absolute: bool = False) -> Path:
    path = Path(raw_path).expanduser()
    if require_absolute and not path.is_absolute():
        raise AppError("INVALID_PATH", "Use an absolute local directory path")
    path = path.absolute()
    try:
        for part in (*reversed(path.parents), path):
            if is_reparse(part):
                raise AppError("UNSAFE_PATH", "Symbolic links and reparse points are not allowed")
        if not path.is_dir():
            raise AppError("INVALID_PATH", "Material source must be a local directory")
    except OSError as exc:
        raise AppError("INVALID_PATH", "Material source directory is unavailable") from exc
    return path.resolve()


def relative_path(value: str) -> str:
    if not value or "\\" in value or ":" in value or "\x00" in value:
        raise AppError("INVALID_PATH", "Use a relative path with forward slashes")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in value.split("/")):
        raise AppError("INVALID_PATH", "Path must stay inside the material")
    if len(value) > 1_000:
        raise AppError("INVALID_PATH", "File path is too long")
    return path.as_posix()


def safe_child(root: Path, relative: str, *, allow_missing: bool = False) -> Path:
    relative = relative_path(relative)
    # Inspect the root itself as well: resolving a junction before validation loses evidence.
    safe_root(str(root))
    target = root / relative
    current = root
    for part in PurePosixPath(relative).parts:
        current = current / part
        if current.exists() or current.is_symlink():
            if is_reparse(current):
                raise AppError("UNSAFE_PATH", "Symbolic links and reparse points are not allowed")
        elif not allow_missing:
            raise AppError("FILE_NOT_FOUND", "File is not present in this snapshot", 404)
    if not target.resolve().is_relative_to(root.resolve()):
        raise AppError("UNSAFE_PATH", "Path escapes the source directory")
    return target


def eligible_file(relative: str) -> bool:
    path = PurePosixPath(relative)
    return (
        not any(part.lower() in SKIP_DIRS or part.startswith(".") for part in path.parts[:-1])
        and not SECRET_FILE.search(path.name)
        and (path.suffix.lower() in TEXT_EXTENSIONS or path.name.lower() in SPECIAL_TEXT_FILES)
    )


def language_for(path: str) -> str:
    return {
        ".py": "python",
        ".pyi": "python",
        ".js": "javascript",
        ".jsx": "javascript",
        ".mjs": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".md": "markdown",
        ".json": "json",
        ".yaml": "yaml",
        ".yml": "yaml",
        ".toml": "toml",
        ".rs": "rust",
        ".go": "go",
        ".html": "html",
        ".css": "css",
        ".sql": "sql",
    }.get(PurePosixPath(path).suffix.lower(), "text")


def analyze_python(content: str, path: str) -> dict:
    analysis = {
        "symbols": [],
        "calls": [],
        "imports": [],
        "method": "python_ast",
        "limitations": "Static calls are inferred references; runtime dispatch is not resolved.",
    }
    try:
        tree = ast.parse(content, filename=path)
    except SyntaxError as exc:
        analysis["parse_error"] = {"message": exc.msg, "path": path, "line": exc.lineno}
        return analysis

    class Visitor(ast.NodeVisitor):
        def __init__(self):
            self.scope = []

        def definition(self, node, kind):
            name = ".".join([*self.scope, node.name])
            analysis["symbols"].append(
                {
                    "name": node.name,
                    "qualified_name": name,
                    "kind": kind,
                    "path": path,
                    "start_line": node.lineno,
                    "end_line": node.end_lineno,
                    "citation": {"path": path, "start_line": node.lineno, "end_line": node.end_lineno},
                }
            )
            self.scope.append(node.name)
            self.generic_visit(node)
            self.scope.pop()

        def visit_FunctionDef(self, node):
            self.definition(node, "function")

        def visit_AsyncFunctionDef(self, node):
            self.definition(node, "async_function")

        def visit_ClassDef(self, node):
            self.definition(node, "class")

        def visit_Call(self, node):
            analysis["calls"].append(
                {
                    "caller": ".".join(self.scope) or "<module>",
                    "callee": ast.unparse(node.func),
                    "path": path,
                    "line": node.lineno,
                    "inferred": True,
                    "citation": {"path": path, "start_line": node.lineno, "end_line": node.end_lineno},
                }
            )
            self.generic_visit(node)

        def visit_Import(self, node):
            for alias in node.names:
                analysis["imports"].append({"module": alias.name, "path": path, "line": node.lineno})

        def visit_ImportFrom(self, node):
            analysis["imports"].append({"module": node.module or "", "path": path, "line": node.lineno})

    Visitor().visit(tree)
    return analysis


def snapshot(source: Path, destination: Path, *, excluded_roots: tuple[Path, ...] = ()) -> tuple[dict, dict]:
    manifest = {}
    contents = {}
    skipped = []
    total = 0
    file_count = 0
    exclude = [path.resolve() for path in excluded_roots]
    source = safe_root(str(source), require_absolute=True)
    if any(source.is_relative_to(root) for root in exclude):
        raise AppError("UNSAFE_PATH", "Material source is inside protected application data.", 409)
    for parent, directories, files in os.walk(source, topdown=True, followlinks=False):
        parent_path = Path(parent)
        permitted = []
        for name in sorted(directories):
            child = parent_path / name
            if name.lower() in SKIP_DIRS or name.startswith("."):
                continue
            try:
                if is_reparse(child) or any(child.resolve().is_relative_to(root) for root in exclude):
                    continue
            except OSError:
                continue
            permitted.append(name)
        directories[:] = permitted
        for name in sorted(files):
            path = parent_path / name
            relative = path.relative_to(source).as_posix()
            file_count += 1
            if file_count > MAX_FILES * 10:
                raise AppError("MATERIAL_TOO_LARGE", "Material source has too many files")
            if not eligible_file(relative):
                skipped.append({"path": relative, "reason": "excluded_type_or_sensitive_name"})
                continue
            try:
                if is_reparse(path):
                    skipped.append({"path": relative, "reason": "link"})
                    continue
                if path.stat().st_size > MAX_FILE_BYTES:
                    skipped.append({"path": relative, "reason": "file_too_large"})
                    continue
                data = path.read_bytes()
                if len(data) > MAX_FILE_BYTES or b"\x00" in data:
                    skipped.append({"path": relative, "reason": "binary_or_large"})
                    continue
                content = data.decode("utf-8-sig")
            except (OSError, UnicodeDecodeError):
                skipped.append({"path": relative, "reason": "unreadable_or_binary"})
                continue
            if SECRET_CONTENT.search(content):
                skipped.append({"path": relative, "reason": "sensitive_content"})
                continue
            # Retain original bytes so acceptance hashes match BOM and newline variants.
            total += len(data)
            if total > MAX_TOTAL_BYTES or len(manifest) >= MAX_FILES:
                raise AppError("MATERIAL_TOO_LARGE", "Snapshot exceeds the material size limit")
            analysis = (
                analyze_python(content, relative)
                if language_for(relative) == "python"
                else {
                    "symbols": [],
                    "calls": [],
                    "imports": [],
                    "method": "text",
                    "limitations": "No symbol parser is available for this language.",
                }
            )
            manifest[relative] = {
                "path": relative,
                "sha256": hashlib.sha256(data).hexdigest(),
                "size": len(data),
                "language": language_for(relative),
                "line_count": len(content.splitlines()),
                "analysis": analysis,
            }
            contents[relative] = data
    if not manifest:
        raise AppError("NO_SOURCE_FILES", "No supported safe text files were found")
    destination.mkdir(parents=True, exist_ok=False)
    try:
        for relative, data in contents.items():
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    except OSError as exc:
        # Remove only files created under this new snapshot directory.
        for relative in contents:
            target = destination / relative
            if target.is_file():
                target.unlink()
        raise AppError("SNAPSHOT_FAILED", "Unable to write the material snapshot", 500) from exc
    languages = sorted({entry["language"] for entry in manifest.values()})
    frameworks = []
    joined = "\n".join(
        data.decode("utf-8-sig")
        for name, data in contents.items()
        if PurePosixPath(name).name in {"package.json", "pyproject.toml", "requirements.txt"}
    )
    for name in ("react", "vue", "svelte", "fastapi", "django", "flask", "sqlalchemy", "next"):
        if re.search(rf"\b{re.escape(name)}\b", joined, re.IGNORECASE):
            frameworks.append(name)
    structure = [
        {"path": path, "language": item["language"], "line_count": item["line_count"]}
        for path, item in manifest.items()
    ]
    analysis = {
        "method": "local_static_analysis",
        "languages": languages,
        "technology_stack": {"languages": languages, "frameworks": frameworks, "inferred": True},
        "structure": structure,
        "modules": structure,
        "symbols": [symbol for item in manifest.values() for symbol in item["analysis"]["symbols"]],
        "calls": [call for item in manifest.values() for call in item["analysis"]["calls"]],
        "skipped": skipped[:2_000],
        "total_bytes": total,
    }
    return manifest, analysis


def read_snapshot_file(material, path: str) -> dict:
    path = relative_path(path)
    entry = material.manifest.get(path)
    if entry is None:
        raise AppError("FILE_NOT_FOUND", "File is not included in this snapshot", 404)
    if entry.get("media_kind") not in {None, "text", "code"}:
        raise AppError("BINARY_ORIGINAL_UNSUPPORTED", "Use the explicit original endpoint for binary media.", 409)
    root = Path(material.snapshot_path)
    if root.is_file():
        if path != next(iter(material.manifest), ""):
            raise AppError("FILE_NOT_FOUND", "File is not included in this snapshot", 404)
        target = root
    else:
        target = safe_child(root, path)
    try:
        data = target.read_bytes()
    except OSError as exc:
        raise AppError("FILE_NOT_FOUND", "Snapshot file is unavailable", 404) from exc
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise AppError("SNAPSHOT_CHANGED", "Snapshot integrity check failed", 409)
    if b"\x00" in data:
        raise AppError("BINARY_ORIGINAL_UNSUPPORTED", "Use the explicit original endpoint for binary media.", 409)
    return {
        "path": path,
        "content": data.decode("utf-8-sig"),
        "language": entry.get("language"),
        "analysis": entry.get("analysis", {}),
    }


def validate_lines(material, path: str, start_line: int, end_line: int):
    path = relative_path(path)
    entry = material.manifest.get(path)
    if entry is None:
        raise AppError("FILE_NOT_FOUND", "File is not included in this snapshot", 404)
    if entry.get("line_count") is None:
        raise AppError("MEDIA_UNSUPPORTED", "Line selection is only available for text or code files.", 409)
    if start_line < 1 or end_line < start_line or end_line > entry["line_count"]:
        raise AppError("INVALID_LINES", "Line range must refer to existing snapshot lines")
    return path
