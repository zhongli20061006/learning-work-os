"""Memory-free node questions and text-only AI reviews on the existing Run ledger."""

import asyncio
import json
import logging

from pydantic import Field, ValidationError

from src.content_sharing import require_owned_space
from src.database import write_transaction
from src.errors import AppError
from src.lifecycle.access import require_run_access
from src.model_gateway.service import Gateway, response_text
from src.models import Assessment, ContextSnapshot, ExecutionRun, Practice, PracticeAttempt
from src.practices.interaction_contracts import InteractionConfig
from src.practices.service import require_attempt_access, require_practice
from src.projects.service import InputModel, Text, Title, lock_project
from src.runtime.domain_handlers import parse_json_output
from src.runtime.queue import add_event, require_publishable_run
from src.security import redact_secrets, redact_text

logger = logging.getLogger(__name__)
PRACTICE_GENERATE_MAX_OUTPUT_TOKENS = 8192
PRACTICE_REVIEW_MAX_OUTPUT_TOKENS = 4096


class GeneratedQuestion(InputModel):
    type: str
    title: Title
    instructions: Text
    difficulty: int | None = Field(default=None, ge=1, le=5, strict=True)
    interaction_config: InteractionConfig | None = None


class ReviewFindings(InputModel):
    summary: Text
    strengths: list[str] = Field(max_length=30)
    improvements: list[str] = Field(max_length=30)
    next_steps: list[str] = Field(max_length=30)
    limitations: Text


def _validation_summary(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors()[:4]:
        loc = ".".join(str(item) for item in err.get("loc", ())) or "root"
        msg = str(err.get("msg") or "invalid")
        parts.append(f"{loc}: {msg}")
    return redact_text("; ".join(parts) or str(exc))[:360]


def _json_error_summary(exc: Exception) -> str:
    cause = exc.__cause__
    if isinstance(cause, json.JSONDecodeError):
        return redact_text(f"JSONDecodeError({cause.msg} at line {cause.lineno} col {cause.colno})")[:300]
    return redact_text(f"{type(exc).__name__}: {exc}")[:300]


def _incomplete_diagnostics(response: dict, *, kind_label: str, requested_limit: int) -> tuple[str, str, dict, bool]:
    status = str(response.get("status") or "unknown")
    details = response.get("incomplete_details") if isinstance(response.get("incomplete_details"), dict) else {}
    reason = str(details.get("reason") or "")
    provider_error = response.get("error")
    usage = response.get("usage") if isinstance(response.get("usage"), dict) else {}
    out_tokens = usage.get("output_tokens")
    in_tokens = usage.get("input_tokens")
    content = response_text(response)
    diag = {
        "response_status": status,
        "incomplete_reason": reason or None,
        "provider_error": redact_secrets(provider_error) if provider_error else None,
        "input_tokens": in_tokens,
        "output_tokens": out_tokens,
        "requested_max_output_tokens": requested_limit,
        "output_chars": len(content),
    }
    if status == "incomplete" and reason == "max_output_tokens":
        token_info = f"output_tokens={out_tokens}" if isinstance(out_tokens, int) else f"max_output_tokens={requested_limit}"
        msg = (
            f"{kind_label}未完成：模型输出达到上限被截断（reason=max_output_tokens，{token_info}）。"
            "请重试或在设置中适当提高最大输出 Token 上限。"
        )
        return "MODEL_OUTPUT_TRUNCATED", msg, diag, True
    if status == "incomplete" and reason == "content_filter":
        msg = f"{kind_label}未完成：模型输出触发内容过滤（reason=content_filter）。"
        return "MODEL_OUTPUT_INCOMPLETE", msg, diag, False
    if provider_error:
        err_text = redact_text(json.dumps(provider_error, ensure_ascii=False) if isinstance(provider_error, dict) else str(provider_error))[:300]
        msg = f"{kind_label}未完成：模型返回错误（status={status}，error={err_text}）。"
        return "MODEL_INCOMPLETE", msg, diag, False
    suffix = f"status={status}" + (f", reason={reason}" if reason else "")
    msg = f"{kind_label}未完成：模型响应异常结束（{suffix}）。"
    return "MODEL_INCOMPLETE", msg, diag, False


def parse_review_findings(content: str) -> ReviewFindings:
    try:
        review = ReviewFindings.model_validate(redact_secrets(parse_json_output(content)))
        if any(
            not item.strip() or len(item) > 5000
            for items in (review.strengths, review.improvements, review.next_steps) for item in items
        ):
            raise ValueError("Review contains an invalid feedback entry")
    except ValidationError as exc:
        detail = _validation_summary(exc)
        raise AppError("MODEL_OUTPUT_INVALID", f"AI 点评返回的格式有误，本次未生成点评（{detail}）。可重新提交 AI 点评。", 502) from exc
    except (AppError, ValueError) as exc:
        detail = _json_error_summary(exc)
        raise AppError("MODEL_OUTPUT_INVALID", f"AI 点评返回的格式有误，本次未生成点评（{detail}）。可重新提交 AI 点评。", 502) from exc
    return review


def parse_generated_question(content: str, *, interactive: bool) -> GeneratedQuestion:
    if not content.strip():
        raise AppError("MODEL_OUTPUT_INVALID", "节点练习生成失败：模型返回了空内容。", 502)
    try:
        output = redact_secrets(parse_json_output(content))
    except AppError as exc:
        detail = _json_error_summary(exc)
        raise AppError("MODEL_OUTPUT_INVALID", f"节点练习生成失败：模型未返回有效 JSON（{detail}）。", 502) from exc
    try:
        parsed = GeneratedQuestion.model_validate(output)
    except ValidationError as exc:
        detail = _validation_summary(exc)
        raise AppError("MODEL_OUTPUT_INVALID", f"节点练习生成失败：题目结构校验未通过（{detail}）。", 502) from exc
    if parsed.type not in {"coding", "quiz", "writing"}:
        raise AppError("MODEL_OUTPUT_INVALID", f"节点练习生成失败：不支持的练习类型「{parsed.type}」。", 502)
    if bool(parsed.interaction_config) != interactive:
        raise AppError("MODEL_OUTPUT_INVALID", "节点练习生成失败：返回格式与交互式练习要求不匹配。", 502)
    return parsed


async def _record_practice_event(worker, run_id: str, event_type: str, payload: dict) -> None:
    try:
        async with worker.db.session() as session:
            async with write_transaction(session):
                await add_event(session, run_id, event_type, redact_secrets(payload))
    except Exception:
        logger.warning("Failed to record practice diagnostic event %s for run %s", event_type, run_id, exc_info=True)


async def _ensure_not_cancelled(worker, run_id: str) -> None:
    async with worker.db.session() as session:
        current = await session.get(ExecutionRun, run_id)
        if current is None or current.cancel_requested or current.status in {"cancelled", "interrupted", "failed"}:
            raise asyncio.CancelledError()


def _build_practice_retry_payload(payload: dict, *, interactive: bool, retry_reason: str, detail: str) -> dict:
    retry_input = list(payload.get("input") or [])
    if retry_reason == "max_output_tokens":
        guidance = (
            "上一次生成因输出达到 Token 上限被截断（reason=max_output_tokens）。"
            "请重新生成一个更精炼、完整的 JSON 对象，务必控制在输出上限内："
            + (
                "仅设计 2 个聚焦步骤（每步 3-4 个简短选项；数学或概念题优先使用 choice_prediction 和 step_lab，无需冗长文件），"
                "题干、说明和选项保持简洁。"
                if interactive
                else "保持题目说明精炼清晰。"
            )
            + "所有字符串内的引号、换行与 LaTeX 反斜杠必须合法双转义（如 \\\\vec{v}、\\\\begin{bmatrix}、\\\\frac{a}{b}）。只输出纯 JSON。"
        )
    else:
        guidance = (
            f"上一次输出未通过 JSON/结构校验（{detail[:260]}）。"
            "请严格只输出一个合法 JSON 对象，不含 Markdown 围栏或多余说明；"
            "确保字符串内所有引号、换行和 LaTeX 反斜杠均已合法转义（例如 \\\\vec{v}、\\\\cdot、\\\\begin{bmatrix}）；"
            "确保每个 step 都有对应的 grading 规则且字段名与类型完全符合要求。"
        )
    retry_input.append({"role": "user", "content": guidance})
    return {**payload, "input": retry_input}


async def practice_model_input(worker, run):
    async with worker.db.session() as session:
        await require_run_access(session, run, action="reference")
        snapshot = await session.get(ContextSnapshot, run.context_snapshot_id)
        if not snapshot or snapshot.project_id != run.project_id or not snapshot.space_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Practice frozen context is unavailable.", 409)
        space = await require_owned_space(session, snapshot.space_id, active=True)
        if space.project_id != run.project_id or "learning" not in space.capabilities:
            raise AppError("CONTEXT_UNAVAILABLE", "Practice Space is unavailable.", 409)
        # This second allowlist is independent of snapshot construction. Even a
        # historical snapshot containing confirmed_memory never injects it here.
        frozen = snapshot.resolved_context or {}
        context = {key: frozen[key] for key in ("project", "space", "node", "graph", "practice") if key in frozen}
        if run.kind == "node_practice_generate":
            if not context.get("node") or snapshot.focus.get("kind") != "node":
                raise AppError("CONTEXT_UNAVAILABLE", "Frozen learning objective is unavailable.", 409)
            request = {"task": "Create a practice for this frozen objective", "frozen_context": context,
                       "interactive": bool(run.input_data.get("request", {}).get("interaction"))}
        else:
            practice = await require_practice(session, run.input_data.get("practice_id"), active=True)
            attempt = await session.get(PracticeAttempt, run.input_data.get("attempt_id"))
            if not attempt or attempt.context_snapshot_id != snapshot.id:
                raise AppError("CONTEXT_UNAVAILABLE", "Review attempt is unavailable.", 404)
            await require_attempt_access(session, attempt, practice, action="reference")
            if not context.get("practice") or context["practice"].get("id") != practice.id:
                raise AppError("CONTEXT_UNAVAILABLE", "Frozen review question is unavailable.", 409)
            request = {"task": "Review saved question and submitted text without execution",
                       "frozen_context": context, "submission_untrusted": attempt.submission}
            attempt.status = "running"
            await session.commit()
        max_tokens = (
            PRACTICE_GENERATE_MAX_OUTPUT_TOKENS
            if run.kind == "node_practice_generate"
            else PRACTICE_REVIEW_MAX_OUTPUT_TOKENS
        )
        return {
            "input": [{"role": "user", "content": json.dumps(request, ensure_ascii=False)}],
            "max_output_tokens": max_tokens,
            "reasoning": {"effort": "low"},
            "text": {"format": {"type": "json_object"}},
        }


async def _call_practice_gateway(worker, gateway, run, payload: dict, *, request_id: str, attempt: int) -> dict:
    try:
        return await gateway.respond(run.id, run.kind, payload, request_id=request_id)
    except AppError as exc:
        logger.warning(
            "Practice model call failed (run=%s kind=%s attempt=%d code=%s): %s",
            run.id, run.kind, attempt, exc.code, redact_text(str(exc))[:300],
        )
        await _record_practice_event(worker, run.id, "model_call_failed", {
            "attempt": attempt, "code": exc.code, "message": redact_text(str(exc))[:500],
        })
        raise


async def handle_practice_model(worker, run):
    payload = await practice_model_input(worker, run)
    gateway = worker.gateway or Gateway(worker.db, configuration=worker.settings)
    interactive = bool((run.input_data or {}).get("request", {}).get("interaction"))
    kind_label = "节点练习生成" if run.kind == "node_practice_generate" else "AI 点评"
    requested_limit = int(payload.get("max_output_tokens") or PRACTICE_REVIEW_MAX_OUTPUT_TOKENS)

    parsed: GeneratedQuestion | ReviewFindings | None = None
    if run.kind == "node_practice_generate":
        attempt_payload = payload
        for attempt in (1, 2):
            request_id = "run:" + run.id if attempt == 1 else f"run:{run.id}:retry1"
            response = await _call_practice_gateway(worker, gateway, run, attempt_payload, request_id=request_id, attempt=attempt)
            if response.get("status", "completed") != "completed":
                code, message, diag, retryable = _incomplete_diagnostics(
                    response, kind_label=kind_label, requested_limit=requested_limit,
                )
                diag["attempt"] = attempt
                logger.warning("Practice generation incomplete (run=%s attempt=%d): %s", run.id, attempt, diag)
                await _record_practice_event(worker, run.id, "model_incomplete", diag)
                if attempt == 1 and retryable:
                    await _ensure_not_cancelled(worker, run.id)
                    await _record_practice_event(worker, run.id, "model_retry", {
                        "attempt": 2, "reason": "max_output_tokens", "detail": message[:300],
                    })
                    attempt_payload = _build_practice_retry_payload(
                        payload, interactive=interactive, retry_reason="max_output_tokens", detail=message,
                    )
                    continue
                raise AppError(code, message, 502)
            content = response_text(response)
            try:
                parsed = parse_generated_question(content, interactive=interactive)
                break
            except AppError as exc:
                detail = redact_text(str(exc))[:360]
                diag = {
                    "attempt": attempt,
                    "code": exc.code,
                    "detail": detail,
                    "output_chars": len(content),
                }
                logger.warning("Practice generation output invalid (run=%s attempt=%d): %s", run.id, attempt, detail)
                await _record_practice_event(worker, run.id, "model_output_invalid", diag)
                if attempt == 1 and exc.code == "MODEL_OUTPUT_INVALID":
                    await _ensure_not_cancelled(worker, run.id)
                    await _record_practice_event(worker, run.id, "model_retry", {
                        "attempt": 2, "reason": "model_output_invalid", "detail": detail[:300],
                    })
                    attempt_payload = _build_practice_retry_payload(
                        payload, interactive=interactive, retry_reason="model_output_invalid", detail=detail,
                    )
                    continue
                raise
    else:
        response = await _call_practice_gateway(worker, gateway, run, payload, request_id="run:" + run.id, attempt=1)
        if response.get("status", "completed") != "completed":
            code, message, diag, _retryable = _incomplete_diagnostics(
                response, kind_label=kind_label, requested_limit=requested_limit,
            )
            diag["attempt"] = 1
            logger.warning("Practice review incomplete (run=%s): %s", run.id, diag)
            await _record_practice_event(worker, run.id, "model_incomplete", diag)
            raise AppError(code, f"{message} 本次未生成点评，可重新提交 AI 点评。", 502)
        content = response_text(response)
        try:
            parsed = parse_review_findings(content)
        except AppError as exc:
            detail = redact_text(str(exc))[:360]
            logger.warning("Practice review output invalid (run=%s): %s", run.id, detail)
            await _record_practice_event(worker, run.id, "model_output_invalid", {
                "attempt": 1, "code": exc.code, "detail": detail, "output_chars": len(content),
            })
            raise

    assert parsed is not None
    async with worker.db.session() as session:
        async with write_transaction(session):
            current = await require_publishable_run(session, run.id, worker)
            await lock_project(session, run.project_id)
            await require_run_access(session, current, action="reference")
            snapshot = await session.get(ContextSnapshot, current.context_snapshot_id)
            await require_owned_space(session, snapshot.space_id, active=True)
            if run.kind == "node_practice_generate":
                target = snapshot.resolved_context["node"]
                practice = Practice(project_id=run.project_id, space_id=snapshot.space_id,
                    node_id=target["node_id"], node_revision_id=target["node_revision_id"],
                    source="model", source_run_id=current.id, **parsed.model_dump(exclude={"interaction_config"}))
                session.add(practice)
                await session.flush()
                if parsed.interaction_config:
                    from src.models import PracticeInteractionConfig
                    session.add(PracticeInteractionConfig(practice_id=practice.id, schema_version=1,
                        definition=parsed.interaction_config.definition.model_dump(),
                        grading={key: rule.model_dump() for key, rule in parsed.interaction_config.grading.items()}))
                result = {"practice_id": practice.id, "title": practice.title, "type": practice.type}
            else:
                practice = await require_practice(session, current.input_data["practice_id"], active=True)
                attempt = await session.get(PracticeAttempt, current.input_data["attempt_id"])
                await require_attempt_access(session, attempt, practice, action="reference")
                target = snapshot.resolved_context.get("node") or {}
                assessment = Assessment(project_id=current.project_id, node_id=target.get("node_id"),
                    node_revision_id=target.get("node_revision_id"), session_id=current.session_id,
                    attempt_id=attempt.id, context_snapshot_id=snapshot.id, kind="tutor_evaluation",
                    findings=parsed.model_dump(), source_run_id=current.id, confirmed_by_user=False)
                session.add(assessment)
                await session.flush()
                attempt.status = "succeeded"
                result = {"attempt_id": attempt.id, "assessment_id": assessment.id, "findings": assessment.findings}
            current.result = result
            current.status = "succeeded"
            await add_event(session, current.id, "succeeded", result)
