"""Controlled page-image attachment verification, storage and explicit question API (B8)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response
from pydantic import ValidationError
from sqlalchemy import func, select

from src.agents.context import freeze_context
from src.agents.registry import resolve_agent
from src.content_sharing import require_owned_space
from src.database import begin_immediate
from src.dependencies import SessionDep
from src.errors import AppError
from src.learning.activities import require_current_session
from src.learning.resume import checkpoint_discussion
from src.lifecycle.access import public_message, require_content_access
from src.materials import access, library, parse_state
from src.materials.b2_router import bounded_request_body
from src.materials.references import (
    ImageRegionLocator,
    PdfPageLocator,
    SourceReferenceInput,
    original_pdf_page_locator,
    verify_source_references,
)
from src.materials.service import is_reparse
from src.model_gateway.service import (
    MAX_PROVIDER_PAYLOAD_BYTES,
    PAGE_IMAGE_PURPOSE,
    budget_day,
    model_vision_capability,
    preflight_budget,
    provider_config,
    read_provider_config,
)
from src.models import (
    ContextSnapshot,
    ExecutionRun,
    Material,
    MaterialPageImage,
    MaterialParseResult,
    Message,
    PageImageBudget,
    Session,
    SessionEvidence,
    Space,
    new_id,
)
from src.projects.service import lock_project, require_entity
from src.runtime.queue import create_run
from src.serialization import serialize

router = APIRouter(tags=["page images"])

MAX_PAGE_IMAGE_BYTES = 1024 * 1024  # 1,024 KiB raw image cap (leaves room under 2,000,000-byte JSON limit)
MAX_PAGE_IMAGE_PIXELS = 4_000_000
MAX_PAGE_IMAGE_HTTP_BYTES = 2 * 1024 * 1024
MAX_QUESTION_CHARS = 20_000
EXT_BY_MIME = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
VALID_DETAILS = {"low", "high", "original", "auto"}
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,100}$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
SAFE_RELPATH_PATTERN = re.compile(r"^page_images/[0-9a-f-]{36}\.(?:png|jpg|webp)$")


def inspect_image_bytes(data: bytes) -> tuple[str, int, int]:
    """Validate actual image bytes from headers; never trust client MIME or extension."""
    if not data:
        raise AppError("PAGE_IMAGE_INVALID", "图片内容为空。", 422)
    if len(data) > MAX_PAGE_IMAGE_BYTES:
        raise AppError("PAGE_IMAGE_TOO_LARGE", "页面图片超过 1,024 KiB 上限，请降低缩放或缩小选区后重试。", 413)
    for mime, probe in (
        ("image/png", library._png_dimensions),
        ("image/jpeg", library._jpeg_dimensions),
        ("image/webp", library._webp_dimensions),
    ):
        dimensions = probe(data)
        if dimensions and dimensions[0] >= 1 and dimensions[1] >= 1:
            width, height = dimensions
            if width * height > MAX_PAGE_IMAGE_PIXELS:
                raise AppError(
                    "PAGE_IMAGE_TOO_LARGE",
                    "页面图片超过 4,000,000 像素上限；密集页面请缩小或改用文字引用。",
                    413,
                )
            return mime, width, height
    raise AppError("PAGE_IMAGE_INVALID", "仅支持真实 PNG、JPEG 或 WebP 格式图片。", 422)


def safe_page_image_path(data_dir: Path, material_id: str, relpath: str) -> Path:
    if not SAFE_RELPATH_PATTERN.fullmatch(relpath or ""):
        raise AppError("UNSAFE_PATH", "Controlled page image path is invalid.", 409)
    materials_root = data_dir.resolve() / "materials"
    images_root = materials_root / material_id / "page_images"
    target = images_root.parent / relpath
    if images_root.parent.parent != materials_root or target.parent != images_root:
        raise AppError("UNSAFE_PATH", "Page image path escaped its controlled directory.", 409)
    for path in (materials_root, images_root.parent, images_root, target):
        try:
            if is_reparse(path):
                raise AppError("UNSAFE_PATH", "Page image storage contains a reparse point.", 409)
        except FileNotFoundError:
            continue
    return target


def _write_page_image_file(data_dir: Path, material_id: str, attachment_id: str, mime_type: str, data: bytes) -> tuple[str, Path]:
    ext = EXT_BY_MIME[mime_type]
    relpath = f"page_images/{attachment_id}{ext}"
    target = safe_page_image_path(data_dir, material_id, relpath)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(ext + ".tmp")
    with temporary.open("xb") as output:
        try:
            output.write(data)
        except BaseException:
            output.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return relpath, target


def _page_image_projection(attachment: MaterialPageImage, material_title: str, *, hidden: bool = False) -> dict:
    return {
        "attachment_id": attachment.id,
        "material_id": attachment.material_id,
        "material_title": material_title,
        "source_kind": attachment.source_kind,
        "locator": attachment.locator,
        "source_sha256": attachment.source_sha256,
        "parse_result_id": attachment.parse_result_id,
        "image_sha256": attachment.image_sha256,
        "mime_type": attachment.mime_type,
        "width": attachment.width,
        "height": attachment.height,
        "byte_size": attachment.byte_size,
        "detail": attachment.detail,
        "pixel_provenance": attachment.pixel_provenance,
        "hidden": hidden,
    }


def _request_signature(
    *,
    question: str,
    material_id: str,
    source_sha256: str,
    parse_result_id: str | None,
    source_kind: str,
    locator: dict,
    detail: str,
    image_sha256: str,
) -> str:
    encoded = json.dumps(
        {
            "question": question,
            "material_id": material_id,
            "source_sha256": source_sha256,
            "parse_result_id": parse_result_id,
            "source_kind": source_kind,
            "locator": locator,
            "detail": detail,
            "image_sha256": image_sha256,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


async def _verified_pdf_page(session, data_dir: Path, material, document, page: int, parse_result_id: str | None) -> tuple[dict, str | None, list[dict]]:
    if document.media_kind != "pdf":
        raise AppError("INPUT_INVALID", "只有 PDF 资料支持按页发送。", 422)
    if parse_result_id:
        result = await session.get(MaterialParseResult, parse_result_id)
        if (
            result is None
            or result.material_id != material.id
            or result.status not in parse_state.CURRENT_STATUSES
            or result.source_sha256 != document.source_sha256
        ):
            raise AppError("REFERENCE_UNAVAILABLE", "所选 PDF 解析版本不可用或已变更。", 409)
        body = await asyncio.to_thread(library.read_parse_result_file, data_dir, result)
        block = body.get("document") if isinstance(body.get("document"), dict) else {}
        page_count = int(block.get("page_count") or 0)
        if page < 1 or page > page_count:
            raise AppError("REFERENCE_UNAVAILABLE", "所选 PDF 页码超出冻结解析结果的页数范围。", 409)
        label = next((item.get("label") for item in block.get("pages") or [] if isinstance(item, dict) and item.get("page") == page), None)
        locator = {"kind": "pdf_page", "page": page, "page_count": page_count, "label": label}
        return locator, result.id, []
    original = library.safe_original_path(data_dir, document)
    return await asyncio.to_thread(original_pdf_page_locator, original, page), None, []


async def validate_page_image_attachment(session, snapshot, *, data_dir: Path | None) -> tuple[MaterialPageImage, bytes]:
    """Re-verify source lifecycle, original digest and stored image bytes before model egress."""
    if data_dir is None:
        raise AppError("CONTEXT_UNAVAILABLE", "Page image verification requires the material store.", 409)
    meta = (snapshot.resolved_context or {}).get("page_image_attachment")
    if not isinstance(meta, dict) or not meta.get("attachment_id"):
        raise AppError("REFERENCE_UNAVAILABLE", "Page image attachment metadata is unavailable.", 409)
    attachment = await session.get(MaterialPageImage, meta["attachment_id"])
    if (
        attachment is None
        or attachment.project_id != snapshot.project_id
        or attachment.space_id != snapshot.space_id
        or attachment.session_id != snapshot.session_id
        or attachment.material_id != meta.get("material_id")
        or attachment.source_sha256 != meta.get("source_sha256")
        or attachment.image_sha256 != meta.get("image_sha256")
    ):
        raise AppError("REFERENCE_UNAVAILABLE", "Page image attachment no longer matches its frozen snapshot.", 409)
    material = await session.get(Material, attachment.material_id)
    if material is None or material.project_id != snapshot.project_id:
        raise AppError("REFERENCE_UNAVAILABLE", "Page image source material is unavailable.", 409)
    document, _space = await access.require_uploaded_read(session, material, space_id=snapshot.space_id)
    if document.source_sha256 != attachment.source_sha256:
        raise AppError("REFERENCE_CHANGED", "Page image source original changed.", 409)
    await asyncio.to_thread(library.verify_original_files, Path(data_dir), document, material.manifest or {})
    if attachment.parse_result_id:
        result = await session.get(MaterialParseResult, attachment.parse_result_id)
        if (
            result is None
            or result.material_id != material.id
            or result.source_sha256 != attachment.source_sha256
            or result.status not in parse_state.CURRENT_STATUSES
        ):
            raise AppError("REFERENCE_UNAVAILABLE", "Page image frozen parse result is unavailable.", 409)
    target = safe_page_image_path(Path(data_dir), material.id, attachment.image_relpath)
    if not target.is_file() or target.is_symlink() or is_reparse(target.parent):
        raise AppError("REFERENCE_UNAVAILABLE", "Controlled page image file is missing.", 409)
    data = await asyncio.to_thread(target.read_bytes)
    if len(data) != attachment.byte_size or hashlib.sha256(data).hexdigest() != attachment.image_sha256:
        raise AppError("REFERENCE_CHANGED", "Controlled page image failed its integrity check.", 409)
    mime_type, width, height = inspect_image_bytes(data)
    if (mime_type, width, height) != (attachment.mime_type, attachment.width, attachment.height):
        raise AppError("REFERENCE_CHANGED", "Controlled page image dimensions changed.", 409)
    return attachment, data


async def _budget_summary(session) -> tuple[dict, str, dict | None]:
    config = await read_provider_config(session)
    day = budget_day()
    row = await session.scalar(select(PageImageBudget).where(PageImageBudget.day == day))
    used_tokens = row.used_tokens if row else 0
    reserved_tokens = row.reserved_tokens if row else 0
    used_calls = row.used_calls if row else 0
    reserved_calls = row.reserved_calls if row else 0
    capability = model_vision_capability(config.model)
    summary = {
        "day": day,
        "token_limit": config.daily_page_image_token_limit,
        "used_tokens": used_tokens,
        "reserved_tokens": reserved_tokens,
        "remaining_tokens": max(0, config.daily_page_image_token_limit - used_tokens - reserved_tokens),
        "call_limit": config.daily_page_image_call_limit,
        "used_calls": used_calls,
        "reserved_calls": reserved_calls,
        "remaining_calls": max(0, config.daily_page_image_call_limit - used_calls - reserved_calls),
        "run_token_limit": config.run_token_limit,
    }
    return summary, config.model, capability


@router.get("/spaces/{space_id}/materials/{material_id}/page-image/preflight")
async def page_image_preflight(
    space_id: str,
    material_id: str,
    request: Request,
    session: SessionDep,
    page: int | None = Query(default=None, ge=1),
    parse_result_id: str | None = Query(default=None, max_length=36),
):
    space = await require_owned_space(session, space_id, active=True)
    if "reading" not in (space.capabilities or []):
        raise AppError("READING_REQUIRED", "页面图片提问需要包含阅读能力的学习空间。", 409)
    material = await require_entity(session, Material, material_id)
    if material.project_id != space.project_id:
        raise AppError("NOT_FOUND", "当前项目中找不到这份资料。", 404)
    document, _ = await access.require_uploaded_read(session, material, space_id=space.id)
    if document.media_kind not in {"pdf", "image"}:
        raise AppError("PAGE_IMAGE_UNSUPPORTED", "仅 PDF 与图片资料支持按页发图提问。", 422)
    data_dir = Path(request.app.state.settings.data_dir)
    await asyncio.to_thread(library.verify_original_files, data_dir, document, material.manifest or {})
    page_count = None
    resolved_result_id = parse_result_id or (document.current_parse_result_id if document.media_kind == "pdf" else None)
    if document.media_kind == "pdf" and page is not None:
        locator, resolved_result_id, _ = await _verified_pdf_page(
            session, data_dir, material, document, page, resolved_result_id
        )
        page_count = locator["page_count"]
    summary, model, capability = await _budget_summary(session)
    return {
        "model": model,
        "vision_supported": capability is not None,
        "supported_details": list(capability["details"]) if capability else [],
        "limits": {
            "max_image_bytes": MAX_PAGE_IMAGE_BYTES,
            "max_image_pixels": MAX_PAGE_IMAGE_PIXELS,
            "max_payload_bytes": MAX_PROVIDER_PAYLOAD_BYTES,
            "reserved_image_tokens": capability["reserved_image_tokens"] if capability else None,
            "max_image_tokens": capability["max_image_tokens"] if capability else None,
        },
        "budget": summary,
        "material": {
            "id": material.id,
            "title": material.title,
            "media_kind": document.media_kind,
            "source_sha256": document.source_sha256,
            "parse_result_id": resolved_result_id,
            "page_count": page_count,
        },
    }


@router.get("/spaces/{space_id}/materials/{material_id}/page-images/{attachment_id}")
async def get_page_image_bytes(
    space_id: str,
    material_id: str,
    attachment_id: str,
    request: Request,
    session: SessionDep,
):
    space = await require_owned_space(session, space_id)
    material = await require_entity(session, Material, material_id)
    if material.project_id != space.project_id:
        raise AppError("NOT_FOUND", "当前项目中找不到这份资料。", 404)
    document, _ = await access.require_uploaded_read(session, material, space_id=space.id)
    attachment = await session.get(MaterialPageImage, attachment_id)
    if (
        attachment is None
        or attachment.material_id != material.id
        or attachment.space_id != space.id
        or attachment.project_id != space.project_id
    ):
        raise AppError("NOT_FOUND", "未找到该页面图片附件。", 404)
    data_dir = Path(request.app.state.settings.data_dir)
    if document.source_sha256 != attachment.source_sha256:
        raise AppError("REFERENCE_CHANGED", "资料原件已变更，无法读取旧页面图片。", 409)
    theme = await require_entity(session, Session, attachment.session_id)
    await require_content_access(session, "session", theme)
    await asyncio.to_thread(library.verify_original_files, data_dir, document, material.manifest or {})
    target = safe_page_image_path(data_dir, material.id, attachment.image_relpath)
    if not target.is_file() or target.is_symlink():
        raise AppError("NOT_FOUND", "页面图片文件不可用。", 404)
    data = await asyncio.to_thread(target.read_bytes)
    if hashlib.sha256(data).hexdigest() != attachment.image_sha256:
        raise AppError("REFERENCE_CHANGED", "页面图片完整性校验失败。", 409)
    return Response(
        content=data,
        media_type=attachment.mime_type,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/spaces/{space_id}/materials/{material_id}/page-image/question", status_code=201)
async def ask_page_image_question(
    space_id: str,
    material_id: str,
    request: Request,
    session: SessionDep,
):
    bounded_request_body(request, MAX_PAGE_IMAGE_HTTP_BYTES)
    form = await request.form()
    session_id = str(form.get("session_id") or "").strip()
    request_id = str(form.get("request_id") or "").strip()
    question = str(form.get("question") or "").strip()
    source_sha256 = str(form.get("source_sha256") or "").strip().lower()
    parse_result_id = str(form.get("parse_result_id") or "").strip() or None
    source_kind: Literal["pdf_page", "image_full", "image_region"] | str = str(form.get("source_kind") or "").strip()
    detail = str(form.get("detail") or "high").strip()
    expected_model = str(form.get("expected_model") or "").strip()
    raw_locator = str(form.get("locator") or "{}").strip()
    raw_session_rev = form.get("expected_session_revision")
    raw_activity_rev = form.get("expected_activity_revision")
    upload = form.get("image")

    if not session_id or len(session_id) > 36:
        raise AppError("INPUT_INVALID", "请先选择或开启一个可写的目标讨论。", 422)
    if not REQUEST_ID_PATTERN.fullmatch(request_id):
        raise AppError("INPUT_INVALID", "请求标识格式无效。", 422)
    if not question or len(question) > MAX_QUESTION_CHARS:
        raise AppError("INPUT_INVALID", "请输入问题（1 至 20,000 字）。", 422)
    if not SHA256_PATTERN.fullmatch(source_sha256):
        raise AppError("INPUT_INVALID", "资料摘要格式无效。", 422)
    if source_kind not in {"pdf_page", "image_full", "image_region"}:
        raise AppError("INPUT_INVALID", "不支持的页面图片类型。", 422)
    if detail not in VALID_DETAILS:
        raise AppError("INPUT_INVALID", "清晰度参数仅支持 high、low、original 或 auto。", 422)
    try:
        expected_session_revision = int(str(raw_session_rev))
        if expected_session_revision < 1:
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise AppError("INPUT_INVALID", "讨论版本参数无效。", 422) from exc
    expected_activity_revision = None
    if raw_activity_rev is not None and str(raw_activity_rev).strip() != "":
        try:
            expected_activity_revision = int(str(raw_activity_rev))
            if expected_activity_revision < 0:
                raise ValueError
        except (TypeError, ValueError) as exc:
            raise AppError("INPUT_INVALID", "活动版本参数无效。", 422) from exc
    try:
        locator_input = json.loads(raw_locator)
        if not isinstance(locator_input, dict):
            raise ValueError
    except ValueError as exc:
        raise AppError("INPUT_INVALID", "页面定位信息必须是有效 JSON 对象。", 422) from exc

    uploaded_bytes: bytes | None = None
    if upload is not None and hasattr(upload, "read"):
        uploaded_bytes = await upload.read()

    await begin_immediate(session)
    space = await require_owned_space(session, space_id, active=True)
    if "reading" not in (space.capabilities or []):
        raise AppError("READING_REQUIRED", "页面图片提问需要包含阅读能力的学习空间。", 409)
    material = await require_entity(session, Material, material_id)
    if material.project_id != space.project_id:
        raise AppError("NOT_FOUND", "当前项目中找不到这份资料。", 404)
    theme = await require_entity(session, Session, session_id)
    if theme.project_id != space.project_id or theme.space_id != space.id:
        raise AppError("CONTEXT_UNAVAILABLE", "目标讨论不属于当前学习空间。", 409)

    await lock_project(session, space.project_id)
    await session.refresh(theme)
    await require_content_access(session, "session", theme, action="write")
    document, _ = await access.require_uploaded_read(session, material, space_id=space.id)
    if document.source_sha256 != source_sha256:
        raise AppError("REFERENCE_CHANGED", "资料原件已变更，请重新加载后再发送图片。", 409)
    data_dir = Path(request.app.state.settings.data_dir)
    await asyncio.to_thread(library.verify_original_files, data_dir, document, material.manifest or {})

    # Resolve image bytes and honest pixel provenance.
    if source_kind == "pdf_page":
        if uploaded_bytes is None:
            raise AppError("PAGE_IMAGE_INVALID", "发送 PDF 页面需要提供当前页渲染图片。", 422)
        try:
            pdf_locator = PdfPageLocator.model_validate({"kind": "pdf_page", "page": locator_input.get("page")})
        except ValidationError as exc:
            raise AppError("INPUT_INVALID", "PDF 页码参数无效。", 422) from exc
        verified_locator, resolved_parse_result_id, _ = await _verified_pdf_page(
            session, data_dir, material, document, pdf_locator.page, parse_result_id
        )
        image_bytes = uploaded_bytes
        pixel_provenance = "client_rendered_pdf_page"
    else:
        if document.media_kind != "image":
            raise AppError("INPUT_INVALID", "只有图片资料支持整图或选区发图提问。", 422)
        resolved_parse_result_id = None
        original_path = library.safe_original_path(data_dir, document)
        dimensions = await asyncio.to_thread(library.image_dimensions, original_path)
        if dimensions is None:
            raise AppError("REFERENCE_UNAVAILABLE", "原图无法读取尺寸。", 409)
        orig_w, orig_h = dimensions
        if source_kind == "image_region":
            try:
                region = ImageRegionLocator.model_validate({"kind": "image_region", **locator_input})
            except ValidationError as exc:
                raise AppError("INPUT_INVALID", "图片选区坐标参数无效。", 422) from exc
            swapped = region.orientation in {5, 6, 7, 8}
            disp_w, disp_h = (orig_h, orig_w) if swapped else (orig_w, orig_h)
            if (region.display_width, region.display_height) != (disp_w, disp_h):
                raise AppError("REFERENCE_CHANGED", "选区尺寸与原图不匹配。", 409)
            if region.x + region.width > disp_w or region.y + region.height > disp_h:
                raise AppError("REFERENCE_CHANGED", "选区超出原图范围。", 409)
            verified_locator = {
                "kind": "image_region",
                "x": region.x,
                "y": region.y,
                "width": region.width,
                "height": region.height,
                "display_width": disp_w,
                "display_height": disp_h,
                "original_width": orig_w,
                "original_height": orig_h,
                "orientation": region.orientation,
            }
            if uploaded_bytes is None:
                raise AppError("PAGE_IMAGE_INVALID", "发送框选区域需要提供裁剪后的图片。", 422)
            image_bytes = uploaded_bytes
            pixel_provenance = (
                "original_image_bytes"
                if hashlib.sha256(image_bytes).hexdigest() == document.source_sha256
                else "client_cropped_image"
            )
        else:
            verified_locator = {
                "kind": "image_full",
                "x": 0,
                "y": 0,
                "width": orig_w,
                "height": orig_h,
                "display_width": orig_w,
                "display_height": orig_h,
                "original_width": orig_w,
                "original_height": orig_h,
                "orientation": 1,
            }
            if uploaded_bytes is None:
                image_bytes = await asyncio.to_thread(original_path.read_bytes)
                pixel_provenance = "original_image_bytes"
            else:
                image_bytes = uploaded_bytes
                pixel_provenance = (
                    "original_image_bytes"
                    if hashlib.sha256(image_bytes).hexdigest() == document.source_sha256
                    else "client_cropped_image"
                )

    mime_type, width, height = inspect_image_bytes(image_bytes)
    image_sha256 = hashlib.sha256(image_bytes).hexdigest()
    signature = _request_signature(
        question=question,
        material_id=material.id,
        source_sha256=document.source_sha256,
        parse_result_id=resolved_parse_result_id,
        source_kind=source_kind,
        locator=verified_locator,
        detail=detail,
        image_sha256=image_sha256,
    )

    existing_message = await session.scalar(
        select(Message).where(Message.session_id == theme.id, Message.request_id == request_id)
    )
    if existing_message:
        existing_snapshot = await session.get(ContextSnapshot, existing_message.context_snapshot_id)
        stored_sig = (existing_snapshot.resolved_context or {}).get("message_request_signature") if existing_snapshot else None
        if stored_sig != signature or existing_message.content != question:
            raise AppError("REQUEST_ID_CONFLICT", "同一请求标识已被用于不同的发图提问。", 409)
        existing_run = await session.get(ExecutionRun, existing_message.run_id) if existing_message.run_id else None
        original_model = (existing_run.input_data or {}).get("page_image_model") if existing_run else None
        if expected_model and original_model and expected_model != original_model:
            raise AppError("REQUEST_ID_CONFLICT", "同一请求标识已被用于不同的发图提问。", 409)
        projected_message = await public_message(session, existing_message)
        return {
            "message": projected_message,
            "run": serialize(existing_run) if existing_run else None,
            "page_image": projected_message.get("page_image"),
            "replayed": True,
        }

    if theme.status != "active":
        raise AppError("SESSION_NOT_ACTIVE", "请先恢复此讨论再发送页面图片。", 409)
    if theme.revision != expected_session_revision:
        raise AppError("VERSION_CONFLICT", "讨论状态已变化，请刷新后再发送。", 409)
    activity = await require_current_session(session, theme, expected_activity_revision)
    if activity and activity.kind == "practice":
        raise AppError("PRACTICE_ASSIST_REQUIRED", "练习讨论请使用原练习协作入口。", 409)
    config = await provider_config(session)
    if expected_model and expected_model != config.model:
        raise AppError("PAGE_IMAGE_MODEL_CHANGED", "目标模型已变更，请重新打开图片预览后确认。", 409)

    verified_refs: list[dict] = []
    if source_kind == "pdf_page":
        ref_input = SourceReferenceInput(
            material_id=material.id,
            source_sha256=document.source_sha256,
            parse_result_id=resolved_parse_result_id,
            quote="",
            locator=PdfPageLocator(kind="pdf_page", page=int(verified_locator["page"])),
        )
        verified_refs = await verify_source_references(
            session, project_id=space.project_id, space_id=space.id, references=[ref_input], data_dir=data_dir
        )
    elif source_kind in {"image_full", "image_region"}:
        ref_input = SourceReferenceInput(
            material_id=material.id,
            source_sha256=document.source_sha256,
            parse_result_id=None,
            quote="",
            locator=ImageRegionLocator(
                kind="image_region",
                x=int(verified_locator["x"]),
                y=int(verified_locator["y"]),
                width=int(verified_locator["width"]),
                height=int(verified_locator["height"]),
                display_width=int(verified_locator["display_width"]),
                display_height=int(verified_locator["display_height"]),
                orientation=int(verified_locator["orientation"]),
            ),
        )
        verified_refs = await verify_source_references(
            session, project_id=space.project_id, space_id=space.id, references=[ref_input], data_dir=data_dir
        )

    attachment_id = new_id()
    written_path: Path | None = None
    try:
        relpath, written_path = await asyncio.to_thread(
            _write_page_image_file, data_dir, material.id, attachment_id, mime_type, image_bytes
        )
        attachment = MaterialPageImage(
            id=attachment_id,
            project_id=space.project_id,
            space_id=space.id,
            session_id=theme.id,
            material_id=material.id,
            source_sha256=document.source_sha256,
            parse_result_id=resolved_parse_result_id,
            source_kind=source_kind,
            locator=verified_locator,
            image_relpath=relpath,
            image_sha256=image_sha256,
            mime_type=mime_type,
            width=width,
            height=height,
            byte_size=len(image_bytes),
            detail=detail,
            pixel_provenance=pixel_provenance,
            request_id=request_id,
        )
        session.add(attachment)
        await session.flush()

        evidence_ids = list(
            await session.scalars(select(SessionEvidence.assessment_id).where(SessionEvidence.session_id == theme.id))
        )
        snapshot = await freeze_context(
            session,
            theme.project_id,
            theme.space_id,
            theme.id,
            theme.current_focus,
            assessment_ids=evidence_ids,
            verified_source_references=verified_refs,
            data_dir=data_dir,
            include_conversation=True,
            memory_question=question,
            source="page_image_question",
        )
        page_image_meta = _page_image_projection(attachment, material.title)
        deps = dict(snapshot.resolved_context.get("source_dependencies") or {"version": 1})
        dep_materials = sorted(set(deps.get("material_ids") or []) | {material.id})
        deps["material_ids"] = dep_materials
        snapshot.resolved_context = {
            **snapshot.resolved_context,
            "page_image_attachment": page_image_meta,
            "source_dependencies": deps,
            "message_request_signature": signature,
        }

        capabilities = (await session.get(Space, theme.space_id)).capabilities
        role = "coder" if "work" in capabilities and "learning" not in capabilities else "tutor"
        agent = await resolve_agent(session, role)
        seq = int(await session.scalar(select(func.coalesce(func.max(Message.seq), 0)).where(Message.session_id == theme.id)) or 0) + 1
        message = Message(
            session_id=theme.id,
            seq=seq,
            context_snapshot_id=snapshot.id,
            request_id=request_id,
            role="user",
            content=question,
        )
        session.add(message)
        await session.flush()

        from src.agents.chat_context import chat_payload

        payload = await chat_payload(session, snapshot, trigger_message_id=message.id, data_dir=data_dir)
        budget = await preflight_budget(session, PAGE_IMAGE_PURPOSE, payload)
        if budget["payload_bytes"] > MAX_PROVIDER_PAYLOAD_BYTES:
            raise AppError("request_too_large", "本次完整请求（含页面图片与上下文）超过 2,000,000 字节上限。", 413)
        if not budget["allowed"]:
            if budget.get("calls_remaining", 1) < 1:
                raise AppError("budget_exceeded", "当日页面图片调用次数已达上限。", 429)
            raise AppError("budget_exceeded", "本次页面图片请求超过单次或当日图片 Token 预算上限。", 429)

        run = await create_run(
            session,
            theme.project_id,
            "chat",
            {
                "session_id": theme.id,
                "message_id": message.id,
                "content": question,
                "page_image_id": attachment.id,
                "gateway_purpose": PAGE_IMAGE_PURPOSE,
                "page_image_model": config.model,
            },
            session_id=theme.id,
            context_snapshot_id=snapshot.id,
            agent_definition_id=agent.id,
        )
        message.run_id = run.id
        attachment.message_id = message.id
        attachment.run_id = run.id
        if "memory_coverage" in snapshot.resolved_context:
            from src.memory.audit import record_retrieval

            await record_retrieval(session, run, snapshot)
        await checkpoint_discussion(session, theme)
        projected_message = await public_message(session, message)
        result = {
            "message": projected_message,
            "run": serialize(run),
            "page_image": projected_message["page_image"],
            "replayed": False,
        }
    except BaseException:
        await session.rollback()
        if written_path is not None:
            written_path.unlink(missing_ok=True)
        raise
    # An interrupted commit can have an unknown outcome. Do not remove a file
    # that the database may already reference.
    await session.commit()
    return result
