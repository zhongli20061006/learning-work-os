"""Bounded upload staging, media validation and immutable local parsing for B2."""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import os
import re
import shutil
import struct
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from src.errors import AppError
from src.materials.service import SECRET_CONTENT, analyze_python, is_reparse, language_for

UPLOAD_PREFIX = "upload:"
MAX_TEXT_BYTES = 1_000_000
MAX_DIRECTORY_FILES = 2_000
MAX_DIRECTORY_BYTES = 20_000_000
MAX_OFFICE_BYTES = 25 * 1024 * 1024
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MAX_HTTP_BYTES = 30 * 1024 * 1024
MAX_OOXML_UNCOMPRESSED = 100 * 1024 * 1024
MAX_OOXML_ENTRIES = 10_000

TEXT_EXTENSIONS = {
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte",
    ".css", ".scss", ".less", ".md", ".mdx", ".rst", ".txt", ".toml", ".json", ".yaml",
    ".yml", ".xml", ".sql", ".sh", ".ps1", ".bat", ".c", ".h", ".cpp", ".hpp", ".cc",
    ".rs", ".go", ".java", ".kt", ".swift", ".rb", ".php", ".ini", ".cfg",
}
SPECIAL_TEXT_FILES = {"dockerfile", "makefile", "license", "readme", ".gitignore", ".dockerignore"}
SECRET_PATH = re.compile(
    r"(^\.env($|\.)|(^|[._-])(secret|secrets|credentials|credential|id_rsa|id_ed25519)([._-]|$)|"
    r"\.(pem|key|p12|pfx|keystore)$|^\.npmrc$|^\.pypirc$|^\.netrc$)",
    re.IGNORECASE,
)
MIME_TYPES = {
    ".py": "text/x-python", ".pyi": "text/x-python", ".js": "text/javascript",
    ".jsx": "text/javascript", ".ts": "text/typescript", ".tsx": "text/typescript",
    ".mjs": "text/javascript", ".cjs": "text/javascript", ".vue": "text/plain",
    ".svelte": "text/plain", ".css": "text/css", ".scss": "text/plain", ".less": "text/plain",
    ".md": "text/markdown", ".mdx": "text/markdown", ".rst": "text/plain", ".txt": "text/plain",
    ".toml": "application/toml", ".json": "application/json", ".yaml": "application/yaml",
    ".yml": "application/yaml", ".xml": "application/xml", ".sql": "application/sql",
    ".sh": "text/x-shellscript", ".ps1": "text/plain", ".bat": "text/plain",
    ".c": "text/x-c", ".h": "text/x-c", ".cpp": "text/x-c++", ".hpp": "text/x-c++",
    ".cc": "text/x-c++", ".rs": "text/x-rust", ".go": "text/x-go", ".java": "text/x-java",
    ".kt": "text/x-kotlin", ".swift": "text/x-swift", ".rb": "text/x-ruby", ".php": "text/x-php",
    ".ini": "text/plain", ".cfg": "text/plain",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
}
MEDIA_BY_SUFFIX = {".pdf": "pdf", ".docx": "docx", ".pptx": "pptx", ".xlsx": "xlsx",
                   ".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image"}
# Windows resolves these names to the same file, so accepting both would let one
# entry of a single upload silently overwrite another entry's original bytes.
WINDOWS_RESERVED_NAMES = {
    "con", "prn", "aux", "nul",
    *(f"com{index}" for index in range(1, 10)),
    *(f"lpt{index}" for index in range(1, 10)),
}
WINDOWS_FORBIDDEN_CHARS = set('<>:"|?*')
WINDOWS_CONTROL_CHARS = {chr(code) for code in range(32)}


@dataclass
class StagedEntry:
    relative_path: str
    source_path: Path
    sha256: str
    size_bytes: int
    media_kind: str
    mime_type: str
    language: str | None
    line_count: int | None
    analysis: dict[str, Any] = field(default_factory=dict)

    def manifest_value(self) -> dict[str, Any]:
        return {
            "path": self.relative_path,
            "sha256": self.sha256,
            "size": self.size_bytes,
            "language": self.language,
            "media_kind": self.media_kind,
            "mime_type": self.mime_type,
            "line_count": self.line_count,
            "analysis": self.analysis,
            "status": "included",
        }


@dataclass
class UploadPlan:
    kind: str
    title: str
    source_kind: str
    media_kind: str
    source_sha256: str
    size_bytes: int
    mime_type: str
    entries: list[StagedEntry]
    skipped: list[dict[str, str]]
    payload_hash: str

    def manifest(self) -> dict[str, Any]:
        return {entry.relative_path: entry.manifest_value() for entry in self.entries}

    def analysis(self) -> dict[str, Any]:
        languages = sorted({entry.language for entry in self.entries if entry.language})
        return {
            "method": "local_upload_validation",
            "source_kind": self.source_kind,
            "media_kind": self.media_kind,
            "file_count": len(self.entries),
            "total_bytes": self.size_bytes,
            "languages": languages,
            "skipped": self.skipped,
            "reader_scope": "B2 stores and validates originals; PDF, Office and image extraction remains B3/B4.",
        }


def normalize_relative(raw: str) -> str:
    value = unicodedata.normalize("NFC", raw.strip())
    if not value or "\\" in value or ":" in value or "\x00" in value:
        raise AppError("INVALID_PATH", "Use a relative path with forward slashes.", 422)
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in value.split("/")):
        raise AppError("INVALID_PATH", "Upload path must stay inside the selected material.", 422)
    if len(value) > 1_000 or any(len(part) > 255 for part in path.parts):
        raise AppError("INVALID_PATH", "Upload path is too long.", 422)
    return path.as_posix()


def media_kind_for(relative: str) -> tuple[str, str] | None:
    path = PurePosixPath(relative)
    suffix = path.suffix.lower()
    name = path.name.lower()
    if suffix in MEDIA_BY_SUFFIX:
        return MEDIA_BY_SUFFIX[suffix], MIME_TYPES[suffix]
    if suffix in TEXT_EXTENSIONS or name in SPECIAL_TEXT_FILES:
        language = language_for(relative)
        kind = "code" if language not in {"markdown", "text"} else "text"
        return kind, MIME_TYPES.get(suffix, "text/plain")
    return None


def validate_upload_relative(raw: str) -> str:
    """Reject Windows path aliases that would resolve to another entry's file.

    ``dir./a.py``, ``dir/a.py `` and ``dir/a.py.`` are all stored as ``dir\\a.py`` on
    Windows, so accepting more than one form in a single upload would let the later
    entry overwrite the earlier original while the manifest keeps both hashes.
    """
    candidate = unicodedata.normalize("NFC", raw if isinstance(raw, str) else "")
    for part in candidate.split("/"):
        if part != part.rstrip(" ."):
            raise AppError("INVALID_PATH",
                           "Upload path segments must not end with a dot or a space.", 422)
    relative = normalize_relative(raw)
    for part in relative.split("/"):
        stem = part.split(".")[0].strip().casefold()
        if stem in WINDOWS_RESERVED_NAMES:
            raise AppError("INVALID_PATH", "Upload path uses a reserved Windows device name.", 422)
        if any(char in WINDOWS_FORBIDDEN_CHARS or char in WINDOWS_CONTROL_CHARS for char in part):
            raise AppError("INVALID_PATH", "Upload path contains characters Windows cannot store.", 422)
    return relative


def _directory_hash(entries: list[StagedEntry]) -> str:
    payload = {
        "algorithm": "learning-os:material-directory:v1",
        "files": sorted(
            ({"path": entry.relative_path, "sha256": entry.sha256, "size_bytes": entry.size_bytes}
             for entry in entries),
            key=lambda item: item["path"],
        ),
    }
    data = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _png_dimensions(data: bytes) -> tuple[int, int] | None:
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) < 24 or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def _jpeg_dimensions(data: bytes) -> tuple[int, int] | None:
    if not data.startswith(b"\xff\xd8"):
        return None
    index = 2
    while index + 9 < len(data):
        if data[index] != 0xFF:
            index += 1
            continue
        marker = data[index + 1]
        index += 2
        if marker in {0xD8, 0xD9}:
            continue
        if index + 2 > len(data):
            return None
        length = int.from_bytes(data[index:index + 2], "big")
        if length < 2 or index + length > len(data):
            return None
        if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
            if length < 7:
                return None
            height = int.from_bytes(data[index + 3:index + 5], "big")
            width = int.from_bytes(data[index + 5:index + 7], "big")
            return width, height
        index += length
    return None


def _webp_dimensions(data: bytes) -> tuple[int, int] | None:
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    chunk = data[12:16]
    if chunk == b"VP8X":
        width = 1 + int.from_bytes(data[24:27], "little")
        height = 1 + int.from_bytes(data[27:30], "little")
        return width, height
    if chunk == b"VP8 " and len(data) >= 30 and data[23:26] == b"\x9d\x01\x2a":
        width = int.from_bytes(data[26:28], "little") & 0x3FFF
        height = int.from_bytes(data[28:30], "little") & 0x3FFF
        return width, height
    if chunk == b"VP8L" and len(data) >= 25 and data[20] == 0x2F:
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    return None


def validate_image(data: bytes, suffix: str) -> str:
    expected = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}[suffix]
    dimensions = (
        _png_dimensions(data) if suffix == ".png"
        else _webp_dimensions(data) if suffix == ".webp"
        else _jpeg_dimensions(data)
    )
    if not dimensions or dimensions[0] < 1 or dimensions[1] < 1:
        raise AppError("MEDIA_INVALID", "Image bytes do not match a supported PNG, JPEG or WebP image.", 422)
    if dimensions[0] * dimensions[1] > MAX_IMAGE_PIXELS:
        raise AppError("MEDIA_TOO_LARGE", "Image exceeds the 20,000,000 pixel limit.", 413)
    return expected


IMAGE_HEADER_BYTES = 512 * 1024


def image_dimensions(path: Path, *, header_bytes: int = IMAGE_HEADER_BYTES) -> tuple[int, int] | None:
    """Original pixel dimensions from the stored header only; bounded read, no decode."""
    try:
        with path.open("rb") as handle:
            data = handle.read(header_bytes)
    except OSError:
        return None
    for probe in (_png_dimensions, _webp_dimensions, _jpeg_dimensions):
        dimensions = probe(data)
        if dimensions and dimensions[0] > 0 and dimensions[1] > 0:
            return dimensions
    return None


MAX_OOXML_COMPRESSION_RATIO = 100
MAX_OOXML_ENTRY_BYTES = 25 * 1024 * 1024
OOXML_MAIN_PARTS = {".docx": "word/document.xml", ".pptx": "ppt/presentation.xml",
                    ".xlsx": "xl/workbook.xml"}
OOXML_RELATIONSHIP_SUFFIX = {"word/": "_rels/document.xml.rels", "ppt/": "_rels/presentation.xml.rels",
                             "xl/": "_rels/workbook.xml.rels"}


def _ooxml_rejects_dtd(archive: zipfile.ZipFile, names: set[str]) -> bool:
    """Any XML part declaring a DTD or entity is not a document we will parse."""
    for name in sorted(names):
        if not name.lower().endswith((".xml", ".rels")):
            continue
        with archive.open(name) as handle:
            head = handle.read(4096).lower()
        if b"<!doctype" in head or b"<!entity" in head:
            return True
    return False


def validate_ooxml(data: bytes, suffix: str) -> None:
    """Bounded package validation before any reader touches the document (03-C)."""
    required_prefix = {".docx": "word/", ".pptx": "ppt/", ".xlsx": "xl/"}[suffix]
    main_part = OOXML_MAIN_PARTS[suffix]
    rels_name = required_prefix + OOXML_RELATIONSHIP_SUFFIX[required_prefix]
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_OOXML_ENTRIES:
                raise AppError("MEDIA_INVALID", "Office archive contains too many entries.", 422)
            names = {info.filename.replace("\\", "/") for info in infos}
            if "[Content_Types].xml" not in names or main_part not in names or rels_name not in names:
                raise AppError("MEDIA_INVALID", "Office archive does not have the expected OOXML structure.", 422)
            if any("vbaproject" in name.casefold() for name in names):
                raise AppError("MEDIA_INVALID", "Macro-enabled Office files are not accepted.", 422)
            if _ooxml_rejects_dtd(archive, names):
                raise AppError("MEDIA_INVALID", "Office XML with a DTD or entity declaration is not accepted.", 422)
            total = sum(info.file_size for info in infos)
            if total > MAX_OOXML_UNCOMPRESSED:
                raise AppError("MEDIA_TOO_LARGE", "Office archive expands beyond the safe limit.", 413)
            for info in infos:
                if info.is_dir():
                    continue
                if info.file_size > MAX_OOXML_ENTRY_BYTES:
                    raise AppError("MEDIA_TOO_LARGE", "An Office part expands beyond the 25 MiB part limit.", 413)
                if info.file_size and info.compress_size and info.file_size / info.compress_size > MAX_OOXML_COMPRESSION_RATIO:
                    raise AppError("MEDIA_INVALID", "Office archive has an unsafe compression ratio.", 422)
            with archive.open("[Content_Types].xml") as handle:
                content_types = handle.read(64 * 1024).lower()
            if b"macroenabled" in content_types:
                raise AppError("MEDIA_INVALID", "Macro-enabled Office content types are not accepted.", 422)
            missing_targets = _ooxml_missing_targets(archive, rels_name, names)
            if missing_targets:
                raise AppError("MEDIA_INVALID", "Office relationships point at missing package parts.", 422)
    except zipfile.BadZipFile as exc:
        raise AppError("MEDIA_INVALID", "Office file is not a valid OOXML archive.", 422) from exc


def _ooxml_missing_targets(archive: zipfile.ZipFile, rels_name: str, names: set[str]) -> list[str]:
    """Internal relationship targets must exist; external ones are never fetched."""
    import xml.etree.ElementTree as ElementTree

    try:
        with archive.open(rels_name) as handle:
            root = ElementTree.fromstring(handle.read(1024 * 1024))
    except ElementTree.ParseError:
        return ["<relationships>"]
    base = rels_name.rsplit("_rels/", 1)[0]
    missing = []
    for relationship in root:
        if relationship.get("TargetMode") == "External":
            continue
        raw = (relationship.get("Target") or "").replace("\\", "/")
        absolute = raw.startswith("/")
        target = raw.lstrip("/")
        resolved = target if absolute else f"{base}{target}"
        parts = []
        for segment in resolved.split("/"):
            if segment == "..":
                if parts:
                    parts.pop()
            elif segment not in {"", "."}:
                parts.append(segment)
        if "/".join(parts) not in names:
            missing.append(target)
    return missing


def _read_entry(relative: str, source: Path, size: int, media: tuple[str, str]) -> StagedEntry:
    media_kind, declared_mime = media
    suffix = PurePosixPath(relative).suffix.lower()
    try:
        data = source.read_bytes()
    except OSError as exc:
        raise AppError("UPLOAD_READ_FAILED", "An uploaded file could not be read.", 500) from exc
    if len(data) != size:
        raise AppError("UPLOAD_CHANGED", "An uploaded file changed while it was being validated.", 409)
    mime_type = declared_mime
    language = None
    line_count = None
    analysis: dict[str, Any] = {}
    if media_kind in {"text", "code"}:
        if size > MAX_TEXT_BYTES or b"\x00" in data:
            raise AppError("MEDIA_INVALID", "Text or code upload is too large or binary.", 422)
        try:
            content = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise AppError("MEDIA_INVALID", "Text or code upload must be valid UTF-8.", 422) from exc
        if SECRET_CONTENT.search(content):
            raise AppError("SENSITIVE_CONTENT", "Upload appears to contain credentials or a private key.", 422)
        language = language_for(relative)
        line_count = len(content.splitlines())
        analysis = (
            analyze_python(content, relative) if language == "python"
            else {"symbols": [], "calls": [], "imports": [], "method": "text",
                  "limitations": "No symbol parser is available for this language."}
        )
    elif media_kind == "pdf":
        if not data.startswith(b"%PDF-"):
            raise AppError("MEDIA_INVALID", "PDF bytes are invalid.", 422)
    elif media_kind == "image":
        mime_type = validate_image(data, suffix)
    else:
        validate_ooxml(data, suffix)
    return StagedEntry(
        relative_path=relative, source_path=source, sha256=hashlib.sha256(data).hexdigest(),
        size_bytes=size, media_kind=media_kind, mime_type=mime_type, language=language,
        line_count=line_count, analysis=analysis,
    )


def prepare_upload(
    *,
    staged: list[tuple[str, Path, str]],
    kind: str,
    title: str | None,
) -> UploadPlan:
    """Validate already-bounded staged files without writing a material directory."""
    if kind not in {"file", "directory"} or not staged:
        raise AppError("INPUT_INVALID", "Choose one file or a non-empty directory.", 422)
    if kind == "file" and len(staged) != 1:
        raise AppError("INPUT_INVALID", "A single-file upload requires exactly one file.", 422)
    if kind == "directory" and len(staged) > MAX_DIRECTORY_FILES:
        raise AppError("MATERIAL_TOO_LARGE", "Directory exceeds the 2,000 file limit.", 413)
    normalized: list[tuple[str, Path, str]] = []
    seen: set[str] = set()
    total_size = sum(path.stat().st_size for _, path, _ in staged)
    if total_size > (MAX_DIRECTORY_BYTES if kind == "directory" else MAX_OFFICE_BYTES):
        raise AppError("MATERIAL_TOO_LARGE", "Upload exceeds the configured byte limit.", 413)
    for raw_relative, source, fallback in staged:
        relative = validate_upload_relative(raw_relative or fallback)
        key = relative.casefold()
        if key in seen:
            raise AppError("INVALID_PATH", "Upload contains duplicate or case-colliding paths.", 422)
        seen.add(key)
        normalized.append((relative, source, fallback))
    entries: list[StagedEntry] = []
    skipped: list[dict[str, str]] = []
    for relative, source, _fallback in normalized:
        pure = PurePosixPath(relative)
        if any(part.startswith(".") for part in pure.parts[:-1]) or SECRET_PATH.search(pure.name):
            if kind == "file":
                raise AppError("SENSITIVE_FILE", "Sensitive or hidden source files are not accepted.", 422)
            skipped.append({"path": relative, "reason": "hidden_or_sensitive_name"})
            continue
        media = media_kind_for(relative)
        if media is None:
            if kind == "file":
                if pure.suffix.lower() == ".doc":
                    raise AppError("MEDIA_UNSUPPORTED",
                                   "暂不支持旧版 Word .doc。请在 Word 或 WPS 中另存为 .docx 后重新上传，不能只修改扩展名。", 422)
                raise AppError("MEDIA_UNSUPPORTED", "暂不支持此文件格式；Office 文件请使用 .docx、.pptx 或 .xlsx。", 422)
            skipped.append({"path": relative, "reason": "unsupported_type"})
            continue
        size = source.stat().st_size
        limit = MAX_TEXT_BYTES if media[0] in {"text", "code"} else (
            MAX_IMAGE_BYTES if media[0] == "image" else MAX_OFFICE_BYTES
        )
        if size > limit:
            if kind == "file":
                raise AppError("MEDIA_TOO_LARGE", "File exceeds its type-specific size limit.", 413)
            skipped.append({"path": relative, "reason": "file_too_large"})
            continue
        try:
            entries.append(_read_entry(relative, source, size, media))
        except AppError as error:
            if kind == "file" or error.status >= 500:
                raise
            skipped.append({"path": relative, "reason": error.code.lower()})
    if not entries:
        raise AppError("NO_SOURCE_FILES", "No supported safe files were found in the upload.", 422)
    source_kind = "uploaded_file" if kind == "file" else "uploaded_directory"
    source_sha = entries[0].sha256 if kind == "file" else _directory_hash(entries)
    media_kind = entries[0].media_kind if kind == "file" else "directory"
    mime_type = entries[0].mime_type if kind == "file" else "application/x-directory"
    size_bytes = sum(entry.size_bytes for entry in entries)
    resolved_title = (title or PurePosixPath(entries[0].relative_path).name)[:200]
    if not resolved_title.strip():
        raise AppError("INPUT_INVALID", "Material title is empty.", 422)
    payload_hash = hashlib.sha256(json.dumps({
        "kind": kind,
        "title": resolved_title,
        "files": sorted((entry.relative_path, entry.sha256, entry.size_bytes) for entry in entries),
        "skipped": sorted((item["path"], item["reason"]) for item in skipped),
    }, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return UploadPlan(
        kind=kind, title=resolved_title, source_kind=source_kind, media_kind=media_kind,
        source_sha256=source_sha, size_bytes=size_bytes, mime_type=mime_type,
        entries=entries, skipped=skipped, payload_hash=payload_hash,
    )


def commit_upload(data_dir: Path, material_id: str, plan: UploadPlan) -> tuple[Path, str]:
    material_root = data_dir / "materials" / material_id
    if material_root.exists():
        raise AppError("MATERIAL_EXISTS", "Material storage already exists.", 409)
    original = material_root / "original"
    original.mkdir(parents=True, exist_ok=False)
    try:
        for entry in plan.entries:
            destination = original / entry.relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            if is_reparse(destination.parent):
                raise AppError("UNSAFE_PATH", "Upload destination contains a reparse point.", 409)
            shutil.copyfile(entry.source_path, destination)
            if hashlib.sha256(destination.read_bytes()).hexdigest() != entry.sha256:
                raise AppError("UPLOAD_CHANGED", "Stored upload bytes do not match the validated digest.", 409)
    except Exception:
        shutil.rmtree(material_root, ignore_errors=True)
        raise
    relative = plan.entries[0].relative_path if plan.kind == "file" else ""
    original_relpath = f"original/{relative}" if relative else "original"
    return material_root, original_relpath


def safe_original_path(data_dir: Path, document, relative: str | None = None) -> Path:
    material_root = (data_dir / "materials" / document.material_id).resolve()
    if not material_root.is_relative_to(data_dir.resolve()):
        raise AppError("UNSAFE_PATH", "Material storage escaped the data directory.", 409)
    target = (material_root / document.original_relpath).resolve()
    if not target.is_relative_to(material_root):
        raise AppError("UNSAFE_PATH", "Material original escaped its storage root.", 409)
    if relative:
        relative = normalize_relative(relative)
        target = (target / relative).resolve()
        if not target.is_relative_to(material_root):
            raise AppError("UNSAFE_PATH", "Material file escaped its storage root.", 409)
    return target


def verify_original_files(data_dir: Path, document, manifest: dict[str, Any]) -> None:
    for relative, entry in manifest.items():
        if not isinstance(entry, dict):
            raise AppError("MATERIAL_CHANGED", "Material manifest is incomplete.", 409)
        target = (safe_original_path(data_dir, document)
                  if document.source_kind == "uploaded_file"
                  else safe_original_path(data_dir, document, relative))
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != entry.get("sha256"):
            raise AppError("MATERIAL_CHANGED", "Material original failed its integrity check.", 409)


def result_path(data_dir: Path, material_id: str, result_id: str) -> Path:
    return data_dir / "materials" / material_id / "results" / f"{result_id}.json"


def read_parse_result_file(data_dir: Path, result, *, include_asset_bytes: bool = False) -> dict[str, Any]:
    material_root = (data_dir / "materials" / result.material_id).resolve()
    target = (material_root / str(result.result_relpath or "")).resolve()
    if not target.is_relative_to(material_root) or not target.is_file():
        raise AppError("PARSE_RESULT_MISSING", "Immutable parse result file is unavailable.", 404)
    data = target.read_bytes()
    if result.result_sha256 and hashlib.sha256(data).hexdigest() != result.result_sha256:
        raise AppError("PARSE_RESULT_CHANGED", "Immutable parse result failed its integrity check.", 409)
    try:
        value = json.loads(data)
    except ValueError as exc:
        raise AppError("PARSE_RESULT_CHANGED", "Immutable parse result is not valid JSON.", 409) from exc
    if not isinstance(value, dict):
        raise AppError("PARSE_RESULT_CHANGED", "Immutable parse result has an invalid shape.", 409)
    # Bytes are private to the authenticated asset route. Ordinary result projections,
    # reference resolution and model context consumers receive metadata only.
    if not include_asset_bytes:
        document = value.get("document")
        if isinstance(document, dict):
            for asset in document.get("assets") or []:
                if isinstance(asset, dict):
                    asset.pop("data_base64", None)
    return value


def read_parse_asset(data_dir: Path, document, material, result, asset_id: str) -> tuple[bytes, str]:
    from src.materials.readers import limits

    if (result.material_id != material.id or result.source_sha256 != document.source_sha256
            or result.status not in {"ready", "partial"} or document.media_kind != "docx"):
        raise AppError("PARSE_ASSET_UNAVAILABLE", "This frozen asset source is unavailable.", 409)
    if not re.fullmatch(r"b[1-9][0-9]*-i[1-9][0-9]*", asset_id):
        raise AppError("NOT_FOUND", "Parse asset was not found.", 404)
    verify_original_files(data_dir, document, material.manifest or {})
    if not result.result_sha256:
        raise AppError("PARSE_ASSET_UNAVAILABLE", "Frozen result integrity is unavailable.", 409)
    body = read_parse_result_file(data_dir, result, include_asset_bytes=True)
    parsed = body.get("document") or {}
    if parsed.get("kind") != "docx" or parsed.get("reader_structure_version") != 1:
        raise AppError("NOT_FOUND", "This frozen result has no reader assets.", 404)
    asset = next((item for item in parsed.get("assets") or []
                  if isinstance(item, dict) and item.get("asset_id") == asset_id), None)
    if asset is None:
        raise AppError("NOT_FOUND", "Parse asset was not found.", 404)
    block = next((item for item in parsed.get("blocks") or []
                  if item.get("block_id") == asset.get("block_id")), None)
    if block is None or not any(item.get("kind") == "image" and item.get("asset_id") == asset_id
                                and item.get("inline_id") == asset.get("inline_id")
                                for item in block.get("inlines") or []):
        raise AppError("PARSE_ASSET_CHANGED", "Asset block identity is invalid.", 409)
    encoded = asset.get("data_base64")
    if not isinstance(encoded, str) or len(encoded) > ((limits.DOCX_MAX_IMAGE_BYTES + 2) // 3) * 4:
        raise AppError("PARSE_ASSET_CHANGED", "Asset bytes are unavailable or exceed the limit.", 409)
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise AppError("PARSE_ASSET_CHANGED", "Asset encoding is invalid.", 409) from exc
    dimensions = _png_dimensions(data) if asset.get("mime") == "image/png" else (
        _jpeg_dimensions(data) if asset.get("mime") == "image/jpeg" else None)
    if (not dimensions or dimensions != (asset.get("width"), asset.get("height"))
            or dimensions[0] <= 0 or dimensions[1] <= 0
            or dimensions[0] * dimensions[1] > limits.DOCX_MAX_IMAGE_PIXELS
            or len(data) > limits.DOCX_MAX_IMAGE_BYTES or len(data) != asset.get("byte_size")
            or hashlib.sha256(data).hexdigest() != asset.get("sha256")):
        raise AppError("PARSE_ASSET_CHANGED", "Asset bytes failed their integrity check.", 409)
    return data, asset["mime"]


def write_parse_result(data_dir: Path, material_id: str, result_id: str, payload: dict[str, Any]) -> tuple[str, str]:
    path = result_path(data_dir, material_id, result_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(encoded)
    os.replace(temporary, path)
    return f"results/{path.name}", hashlib.sha256(encoded).hexdigest()


def parse_manifest(document, manifest: dict[str, Any], skipped: list[dict] | None = None) -> tuple[dict[str, Any], str]:
    entries = []
    ready = 0
    for relative in sorted(manifest):
        value = manifest[relative]
        if not isinstance(value, dict):
            continue
        media_kind = value.get("media_kind")
        item = {
            "path": relative,
            "sha256": value.get("sha256"),
            "size_bytes": value.get("size"),
            "media_kind": media_kind,
            "language": value.get("language"),
        }
        if document.media_kind == "directory" and media_kind not in {"text", "code"}:
            item.update(status="unsupported", reason="Original is retained; extraction requires B3/B4.")
        elif media_kind in {"text", "code"}:
            item.update(status="ready", method="original_utf8")
            ready += 1
        else:
            item.update(status="unsupported", reason=f"{media_kind} extraction requires B3/B4.")
        entries.append(item)
    status = "ready" if ready == len(entries) and entries else "partial" if ready else "unsupported"
    return {
        "schema_version": 1,
        "material_id": document.material_id,
        "source_sha256": document.source_sha256,
        "entries": entries,
        "skipped": skipped or [],
        "summary": {"total": len(entries), "ready": ready, "unsupported": len(entries) - ready,
                    "skipped": len(skipped or [])},
    }, status


def is_uploaded(material) -> bool:
    return isinstance(getattr(material, "source_path", None), str) and material.source_path.startswith(UPLOAD_PREFIX)


def uploaded_material_id(material) -> str | None:
    if not is_uploaded(material):
        return None
    value = material.source_path.removeprefix(UPLOAD_PREFIX)
    return value if re.fullmatch(r"[0-9a-f-]{36}", value) else None
