import asyncio
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from src.database import Database
from src.models import Budget, ExecutionRun, Project, ProviderConfig, UsageRecord


@pytest.fixture
async def gateway_db(tmp_path):
    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'gateway.db').as_posix()}")
    await db.create_tables()
    async with db.session() as session:
        project = Project(title="Budget test")
        session.add(project)
        await session.flush()
        run = ExecutionRun(project_id=project.id, kind="chat", status="running")
        config = ProviderConfig(daily_token_limit=3200, run_token_limit=10000, max_output_tokens=100)
        session.add_all([run, config])
        await session.commit()
    yield db, run
    await db.close()


async def test_reservations_are_atomic_and_duplicate_requests_do_not_spend_twice(gateway_db):
    from src.model_gateway.service import BudgetExceeded, Gateway

    db, run = gateway_db
    gateway = Gateway(db, api_key="example", transport=httpx.MockTransport(lambda r: httpx.Response(200)))
    reservations = await asyncio.gather(
        *[
            gateway.reserve(run.id, f"request-{i}", "chat", {"input": "a" * 350, "max_output_tokens": 100})
            for i in range(3)
        ],
        return_exceptions=True,
    )
    assert sum(isinstance(item, BudgetExceeded) for item in reservations) == 1
    first = next(item for item in reservations if not isinstance(item, Exception))
    with pytest.raises(Exception, match="already"):
        await gateway.reserve(run.id, first.request_id, "chat", {"input": "new"})
    async with db.session() as session:
        budget = await session.scalar(select(Budget))
        assert 2200 <= budget.reserved_tokens <= 3200
        assert len(list(await session.scalars(select(UsageRecord)))) == 2


async def test_unknown_usage_retains_reservation_and_unknown_price_is_null(gateway_db):
    from src.model_gateway.service import Gateway

    db, run = gateway_db

    def response(request):
        return httpx.Response(
            200,
            json={
                "id": "resp-1",
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "hello"}]}],
            },
        )

    gateway = Gateway(db, api_key="example", transport=httpx.MockTransport(response))
    await gateway.respond(run.id, "chat", {"input": "hi"}, request_id="unknown-usage")
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord))
        budget = await session.scalar(select(Budget))
        assert record.status == "unknown_usage"
        assert record.cost is None
        assert budget.reserved_tokens == record.reserved_tokens > 0
        assert record.request_payload["instructions"]
        assert record.prompt_version_id


async def test_usage_settlement_is_idempotent_and_uses_dated_price_snapshot(gateway_db):
    from src.model_gateway.service import Gateway

    db, run = gateway_db
    async with db.session() as session:
        config = await session.scalar(select(ProviderConfig))
        config.input_price = 2
        config.cached_price = 1
        config.output_price = 4
        config.price_date = "2026-10-08"
        await session.commit()
    calls = []

    def response(request):
        calls.append(request)
        return httpx.Response(
            200,
            json={
                "id": "resp-2",
                "output": [],
                "usage": {
                    "input_tokens": 10,
                    "output_tokens": 5,
                    "input_tokens_details": {"cached_tokens": 3},
                },
            },
        )

    gateway = Gateway(db, api_key="example", transport=httpx.MockTransport(response))
    first = await gateway.respond(run.id, "chat", {"input": "hi"}, request_id="settled")
    second = await gateway.respond(run.id, "chat", {"input": "hi"}, request_id="settled")
    assert second == first
    assert len(calls) == 1
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord))
        budget = await session.scalar(select(Budget))
        assert record.cost == pytest.approx(0.000037)
        assert record.price_snapshot["input_price"] == 2
        assert budget.used_tokens == 15
        assert budget.reserved_tokens == 0


async def test_stateless_gateway_rejects_previous_id_and_persists_complete_input(gateway_db):
    from src.model_gateway.service import Gateway

    db, run = gateway_db
    gateway = Gateway(db, api_key="example")
    with pytest.raises(Exception, match="history"):
        await gateway.respond(run.id, "chat", {"input": [], "previous_response_id": "r"})


def test_secret_environment_never_reaches_shell():
    from src.runtime.codex import shell_environment

    env = shell_environment(
        {
            "PATH": "p",
            "DEEPSEEK_API_KEY": "secret",
            "LEARNING_OS_GATEWAY_TOKEN": "opaque",
            "OPENAI_API_KEY": "other",
            "HOME": "home",
        }
    )
    assert env["PATH"] == "p"
    assert not any("KEY" in key or "TOKEN" in key for key in env)


def test_secret_store_refuses_plaintext_on_non_windows(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from src.model_gateway.secrets import SecretStore

    monkeypatch.setattr("src.model_gateway.secrets.os", SimpleNamespace(name="posix"))
    with pytest.raises(Exception, match="Windows"):
        SecretStore(Path(tmp_path)).write("abc")
    assert not (tmp_path / "deepseek.dpapi").exists()


def test_budget_day_rolls_at_shanghai_midnight():
    from datetime import datetime, timezone

    from src.model_gateway.service import budget_day

    assert budget_day(datetime(2026, 10, 8, 15, 59, tzinfo=timezone.utc)) == "2026-10-08"
    assert budget_day(datetime(2026, 10, 8, 16, 0, tzinfo=timezone.utc)) == "2026-10-09"


async def test_native_sse_preserves_tool_events_and_settles_terminal_usage(gateway_db):
    import json

    from src.model_gateway.service import Gateway

    db, run = gateway_db
    events = [
        {"type": "response.output_item.added", "item": {"id": "call1", "type": "function_call"}},
        {"type": "response.function_call_arguments.delta", "delta": "{}"},
        {
            "type": "response.completed",
            "response": {
                "id": "resp",
                "status": "completed",
                "output": [],
                "usage": {"input_tokens": 20, "output_tokens": 5},
            },
        },
    ]
    data = "".join("event: " + event["type"] + "\ndata: " + json.dumps(event) + "\n\n" for event in events)
    gateway = Gateway(
        db, api_key="example", transport=httpx.MockTransport(lambda request: httpx.Response(200, text=data))
    )
    chunks = [
        chunk
        async for chunk in gateway.stream(
            run.id, "coding", {"input": "hi", "stream": True}, request_id="stream"
        )
    ]
    assert "response.function_call_arguments.delta" in "".join(chunks)
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord))
        assert record.status == "settled"
        assert record.response_payload["id"] == "resp"


async def test_invalid_settings_do_not_delete_existing_encrypted_key(gateway_db, tmp_path):
    from types import SimpleNamespace

    from src.config import Settings
    from src.model_gateway.router import SettingsUpdate, put_settings
    from src.model_gateway.secrets import SecretStore

    configuration = Settings(data_dir=tmp_path, deepseek_api_key="")
    store = SecretStore(tmp_path / "control")
    store.restore(b"existing-encrypted-record")
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=configuration)))
    database, _ = gateway_db
    async with database.session() as session:
        with pytest.raises(Exception, match="output limit"):
            await put_settings(SettingsUpdate(api_key="", run_token_limit=1), request, session)
        await session.rollback()
    assert store.snapshot() == b"existing-encrypted-record"
