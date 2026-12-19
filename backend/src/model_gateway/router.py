import json
from datetime import date
from uuid import uuid4

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, text
from starlette.concurrency import run_in_threadpool

from src.dependencies import SessionDep
from src.errors import AppError
from src.model_gateway.secrets import SecretStore, masked_key
from src.model_gateway.service import (
    DEEPSEEK_MAX_OUTPUT_TOKENS,
    Gateway,
    budget_day,
    credential_run,
    model_vision_capability,
    provider_config,
    read_provider_config,
)
from src.models import Budget, PageImageBudget, UsageRecord
from src.serialization import serialize

router = APIRouter()


class SettingsUpdate(BaseModel):
    api_key: str | None = Field(default=None, max_length=512)
    model: str | None = Field(default=None, min_length=1, max_length=100)
    daily_token_limit: int | None = Field(default=None, ge=1, le=1_000_000_000)
    run_token_limit: int | None = Field(default=None, ge=1, le=100_000_000)
    max_output_tokens: int | None = Field(default=None, ge=1, le=DEEPSEEK_MAX_OUTPUT_TOKENS)
    daily_page_image_token_limit: int | None = Field(default=None, ge=1, le=1_000_000_000)
    daily_page_image_call_limit: int | None = Field(default=None, ge=1, le=10_000)
    input_price: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    cached_price: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    output_price: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    price_date: str | None = None

    @field_validator("price_date")
    @classmethod
    def valid_date(cls, value):
        if value is not None:
            date.fromisoformat(value)
        return value


async def settings_view(session, configuration) -> dict:
    config = await read_provider_config(session)
    key = configuration.deepseek_api_key or await run_in_threadpool(
        SecretStore(configuration.data_dir / "control").read
    )
    result = serialize(config)
    result.update(
        max_output_tokens_limit=DEEPSEEK_MAX_OUTPUT_TOKENS,
        api_key=masked_key(key),
        api_key_configured=bool(key),
        api_key_source="environment" if configuration.deepseek_api_key else "encrypted_store",
        price_unit="per_million_tokens",
        currency="configured",
        vision_supported=model_vision_capability(config.model) is not None,
    )
    return result


@router.get("/settings")
async def get_settings(request: Request, session: SessionDep):
    return await settings_view(session, request.app.state.settings)


@router.put("/settings")
async def put_settings(body: SettingsUpdate, request: Request, session: SessionDep):
    await session.execute(text("BEGIN IMMEDIATE"))
    config = await provider_config(session)
    changes = body.model_dump(exclude_unset=True)
    update_key = "api_key" in changes
    new_key = changes.pop("api_key", None)
    for key, value in changes.items():
        if value is None and key in {
            "model",
            "daily_token_limit",
            "run_token_limit",
            "max_output_tokens",
            "daily_page_image_token_limit",
            "daily_page_image_call_limit",
        }:
            raise AppError("invalid_settings", f"{key} cannot be null.")
        setattr(config, key, value)
    if config.max_output_tokens > config.run_token_limit:
        raise AppError("invalid_settings", "The output limit cannot exceed the per-run budget.")
    store = SecretStore(request.app.state.settings.data_dir / "control")
    original = await run_in_threadpool(store.snapshot) if update_key else None
    try:
        if update_key:
            await run_in_threadpool(store.write, new_key or "")
        await session.commit()
    except BaseException:
        if update_key:
            await run_in_threadpool(store.restore, original)
        await session.rollback()
        raise
    return await settings_view(session, request.app.state.settings)


@router.get("/usage")
async def get_usage(session: SessionDep):
    records = list(await session.scalars(select(UsageRecord).order_by(UsageRecord.created_at.desc())))
    day = budget_day()
    budget = await session.scalar(select(Budget).where(Budget.day == day))
    image_budget = await session.scalar(select(PageImageBudget).where(PageImageBudget.day == day))
    config = await read_provider_config(session)
    # History is persisted for replay but is not exposed through billing APIs.
    public_records = [
        {
            key: value
            for key, value in serialize(record).items()
            if key not in {"request_payload", "response_payload"}
        }
        for record in records
    ]
    totals = {
        "input_tokens": sum(r.input_tokens for r in records),
        "output_tokens": sum(r.output_tokens for r in records),
        "cached_tokens": sum(r.cached_tokens for r in records),
        # A released reservation was never sent to the provider, so it holds no
        # reserved budget; settled records have been converted to used tokens.
        "reserved_tokens": sum(
            r.reserved_tokens for r in records if r.status not in {"settled", "released"}
        ),
        "cost": sum(r.cost for r in records if r.cost is not None)
        if records and all(r.cost is not None for r in records)
        else None,
        "known_cost": sum(r.cost for r in records if r.cost is not None),
        "unknown_cost_records": sum(r.cost is None for r in records),
    }
    used_img_tokens = image_budget.used_tokens if image_budget else 0
    reserved_img_tokens = image_budget.reserved_tokens if image_budget else 0
    used_img_calls = image_budget.used_calls if image_budget else 0
    reserved_img_calls = image_budget.reserved_calls if image_budget else 0
    return {
        "totals": totals,
        "records": public_records,
        "budget": serialize(budget)
        if budget
        else {"day": day, "used_tokens": 0, "reserved_tokens": 0},
        "page_image_budget": {
            "day": image_budget.day if image_budget else day,
            "token_limit": config.daily_page_image_token_limit,
            "used_tokens": used_img_tokens,
            "reserved_tokens": reserved_img_tokens,
            "remaining_tokens": max(0, config.daily_page_image_token_limit - used_img_tokens - reserved_img_tokens),
            "call_limit": config.daily_page_image_call_limit,
            "used_calls": used_img_calls,
            "reserved_calls": reserved_img_calls,
            "remaining_calls": max(0, config.daily_page_image_call_limit - used_img_calls - reserved_img_calls),
        },
    }


@router.post("/gateway/responses")
async def proxy_response(request: Request):
    header = request.headers.get("authorization", "")
    token = header.removeprefix("Bearer ") if header.startswith("Bearer ") else ""
    run_id = await credential_run(request.app.state.db, token)
    body = await request.json()
    if not isinstance(body, dict):
        raise AppError("invalid_request", "A response request object is required.")
    if len(json.dumps(body, ensure_ascii=False).encode("utf-8")) > 2_000_000:
        raise AppError("request_too_large", "Model request exceeds the local size limit.", 413)
    gateway = Gateway(request.app.state.db, configuration=request.app.state.settings)
    if body.get("stream"):
        # Advance once before returning headers so auth/budget/provider errors remain ordinary API errors.
        stream = gateway.stream(
            run_id, "coding", body, request_id=request.headers.get("idempotency-key") or str(uuid4())
        )
        first = await anext(stream)

        async def chunks():
            try:
                yield first
                async for chunk in stream:
                    yield chunk
            finally:
                await stream.aclose()

        return StreamingResponse(
            chunks(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
        )
    result = await gateway.respond(
        run_id, "coding", body, request_id=request.headers.get("idempotency-key") or str(uuid4())
    )
    return result
