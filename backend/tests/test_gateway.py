import asyncio
import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from src.database import Database
from src.models import Budget, ExecutionRun, Project, ProviderConfig, UsageRecord


@pytest.mark.parametrize("streaming", [False, True])
async def test_provider_size_limit_stops_reading_chunks_and_preserves_unknown_usage(gateway_db, streaming):
    from src.errors import AppError
    from src.model_gateway import service

    db, run = gateway_db

    class Oversized(httpx.AsyncByteStream):
        consumed = 0
        closed = False

        async def __aiter__(self):
            # No newline: SSE must enforce the bound before its line decoder buffers it.
            for _ in range(12):
                self.consumed += 1
                yield b"x" * 250_000

        async def aclose(self):
            self.closed = True

    response_stream = Oversized()
    gateway = service.Gateway(db, api_key="example", transport=httpx.MockTransport(
        lambda request: httpx.Response(200, stream=response_stream)))
    with pytest.raises(AppError) as failure:
        if streaming:
            async for _chunk in gateway.stream(run.id, "chat", {"input": "hi"}, request_id="response-limit"):
                pass
        else:
            await gateway.respond(run.id, "chat", {"input": "hi"}, request_id="response-limit")
    assert failure.value.code == "provider_output_limit"
    assert response_stream.closed
    assert response_stream.consumed == service.MAX_PROVIDER_RESPONSE_BYTES // 250_000 + 1
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord))
        budget = await session.scalar(select(Budget))
        assert record.status == "unknown_usage"
        assert budget.reserved_tokens == record.reserved_tokens > 0
        assert budget.used_tokens == 0
        assert record.cost is None


@pytest.mark.parametrize("streaming", [False, True])
async def test_provider_exact_byte_limit_preserves_split_utf8_and_sse_lines(gateway_db, monkeypatch, streaming):
    from src.model_gateway import service

    db, run = gateway_db
    result = {"id": "bounded", "output_text": "有界结果", "usage": {"input_tokens": 2, "output_tokens": 3}}
    value = {"type": "response.completed", "response": result} if streaming else result
    encoded = json.dumps(value, ensure_ascii=False).encode("utf-8")
    payload = b"data: " + encoded + b"\r\n\r\n" if streaming else encoded
    monkeypatch.setattr(service, "MAX_PROVIDER_RESPONSE_BYTES", len(payload))

    class Fragmented(httpx.AsyncByteStream):
        closed = False

        async def __aiter__(self):
            # Split multibyte characters and CRLF across transport reads.
            for position in range(len(payload)):
                yield payload[position:position + 1]

        async def aclose(self):
            self.closed = True

    response_stream = Fragmented()
    gateway = service.Gateway(db, api_key="example", transport=httpx.MockTransport(
        lambda request: httpx.Response(200, stream=response_stream)))
    if streaming:
        chunks = [chunk async for chunk in gateway.stream(
            run.id, "chat", {"input": "hi"}, request_id="exact-limit")]
        assert json.loads(chunks[0].removeprefix("data: ").strip())["response"] == result
    else:
        assert await gateway.respond(run.id, "chat", {"input": "hi"}, request_id="exact-limit") == result
    assert response_stream.closed
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord))
        budget = await session.scalar(select(Budget))
        assert record.status == "settled"
        assert budget.reserved_tokens == 0
        assert budget.used_tokens == 5


async def test_provider_total_deadline_bounds_keepalive_and_preserves_unknown_usage(gateway_db, monkeypatch):
    from src.errors import AppError
    from src.model_gateway import service

    db, run = gateway_db
    monkeypatch.setattr(service, "PROVIDER_TOTAL_TIMEOUT_SECONDS", 0.08, raising=False)
    calls = []

    class Keepalive(httpx.AsyncByteStream):
        closed = False

        async def __aiter__(self):
            while True:
                await asyncio.sleep(0.01)
                yield b": keep-alive\n\n"

        async def aclose(self):
            self.closed = True

    stream = Keepalive()

    def response(request):
        calls.append(request)
        return httpx.Response(200, stream=stream)

    gateway = service.Gateway(db, api_key="example", transport=httpx.MockTransport(response))

    async def consume():
        async for _chunk in gateway.stream(run.id, "proposal", {"input": "hi"}, request_id="deadline"):
            pass

    with pytest.raises(AppError) as failure:
        await asyncio.wait_for(consume(), timeout=1)
    assert failure.value.code == "provider_timeout"
    assert "总时限" in failure.value.message
    assert stream.closed
    assert len(calls) == 1
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord))
        budget = await session.scalar(select(Budget))
        assert record.status == "unknown_usage"
        assert record.response_payload["error"]["type"] == "provider_total_timeout"
        assert budget.reserved_tokens == record.reserved_tokens > 0
        assert record.cost is None


async def test_provider_total_deadline_also_bounds_waiting_for_response_headers(gateway_db, monkeypatch):
    from src.errors import AppError
    from src.model_gateway import service

    db, run = gateway_db
    monkeypatch.setattr(service, "PROVIDER_TOTAL_TIMEOUT_SECONDS", 0.05, raising=False)
    calls = []

    async def response(request):
        calls.append(request)
        await asyncio.sleep(0.3)
        return httpx.Response(200, json={"id": "late", "output": []})

    gateway = service.Gateway(db, api_key="example", transport=httpx.MockTransport(response))
    with pytest.raises(AppError) as failure:
        await gateway.respond(run.id, "chat", {"input": "hi"}, request_id="headers-deadline")
    assert failure.value.code == "provider_timeout"
    assert len(calls) == 1
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord))
        assert record.status == "unknown_usage"
        assert record.reserved_tokens > 0


async def test_provider_terminal_response_does_not_wait_for_connection_eof(gateway_db, monkeypatch):
    from src.model_gateway import service

    db, run = gateway_db
    monkeypatch.setattr(service, "PROVIDER_TOTAL_TIMEOUT_SECONDS", 0.08, raising=False)

    class TerminalWithoutEOF(httpx.AsyncByteStream):
        closed = False

        async def __aiter__(self):
            terminal = {"type": "response.completed", "response": {
                "id": "terminal", "status": "completed", "output": [],
                "usage": {"input_tokens": 20, "output_tokens": 5},
            }}
            yield ("data: " + json.dumps(terminal) + "\n\n").encode()
            await asyncio.sleep(1)

        async def aclose(self):
            self.closed = True

    stream = TerminalWithoutEOF()
    gateway = service.Gateway(db, api_key="example", transport=httpx.MockTransport(
        lambda request: httpx.Response(200, stream=stream)))

    async def consume():
        return [chunk async for chunk in gateway.stream(
            run.id, "proposal", {"input": "hi"}, request_id="terminal-before-eof")]

    chunks = await asyncio.wait_for(consume(), timeout=0.5)
    assert "response.completed" in "".join(chunks)
    assert stream.closed
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord))
        assert record.status == "settled"
        assert record.output_tokens == 5


@pytest.fixture
async def gateway_db(tmp_path):
    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'gateway.db').as_posix()}")
    await db.create_tables()
    from src.identity.service import ensure_identity

    async with db.session() as session:
        _user, workspace = await ensure_identity(session)
        project = Project(workspace_id=workspace.id, title="Budget test")
        session.add(project)
        await session.flush()
        run = ExecutionRun(project_id=project.id, kind="chat", status="running")
        config = ProviderConfig(daily_token_limit=3200, run_token_limit=10000, max_output_tokens=100)
        session.add_all([run, config])
        await session.commit()
    yield db, run
    await db.close()


async def test_gateway_uses_global_output_limit_and_keeps_each_request_limit(gateway_db):
    from pydantic import ValidationError

    from src.model_gateway.router import SettingsUpdate
    from src.model_gateway.service import Gateway, provider_config, request_output_limit

    db, run = gateway_db
    with pytest.raises(ValidationError):
        SettingsUpdate(max_output_tokens=393217)
    async with db.session() as session:
        config = await provider_config(session)
        config.daily_token_limit = config.run_token_limit = 500000
        config.max_output_tokens = SettingsUpdate(max_output_tokens=393216).max_output_tokens
        await session.commit()
    gateway = Gateway(db, api_key="example")
    record = await gateway.reserve(run.id, "first", "chat", {"input": "hello"})
    assert record.request_payload["max_output_tokens"] == 393216
    async with db.session() as session:
        (await provider_config(session)).max_output_tokens = 1000
        await session.commit()
    await gateway.reserve(run.id, "second", "chat", {"input": "hello"})
    assert await request_output_limit(db, "first") == 393216
    assert await request_output_limit(db, "second") == 1000
    assert await request_output_limit(db, "missing") is None


async def test_cancelling_provider_wait_keeps_cancellation_and_unknown_usage(gateway_db):
    from src.model_gateway.service import Gateway

    db, run = gateway_db
    started = asyncio.Event()

    class Waiting(httpx.AsyncByteStream):
        async def __aiter__(self):
            started.set()
            await asyncio.sleep(10)
            yield b": keep-alive\n\n"

    gateway = Gateway(db, api_key="example", transport=httpx.MockTransport(
        lambda request: httpx.Response(200, stream=Waiting())))

    async def consume():
        async for _chunk in gateway.stream(run.id, "proposal", {"input": "hi"}, request_id="cancel-wait"):
            pass

    task = asyncio.create_task(consume())
    await asyncio.wait_for(started.wait(), timeout=1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord))
        assert record.status == "unknown_usage"
        assert record.response_payload["error"]["type"] == "stream_interrupted"
        assert record.reserved_tokens > 0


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


async def test_gateway_persists_redacted_payloads_but_sends_original_input(gateway_db):
    from src.model_gateway.service import Gateway

    db, run = gateway_db
    outbound = []

    def response(request):
        outbound.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "redacted-response",
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "password=secret-value-123"}]}],
                "usage": {"input_tokens": 2, "output_tokens": 3},
                "api_key": "sk-abcdefghijklmnopqrstuvwxyz",
            },
        )

    gateway = Gateway(db, api_key="example", transport=httpx.MockTransport(response))
    await gateway.respond(
        run.id,
        "chat",
        {"input": "password=secret-value-123", "api_key": "sk-abcdefghijklmnopqrstuvwxyz"},
        request_id="redaction",
    )
    assert outbound[0]["input"] == "password=secret-value-123"
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord).where(UsageRecord.request_id == "redaction"))
        assert record.request_payload["api_key"] == "[REDACTED]"
        assert record.request_payload["input"] == "[REDACTED]"
        assert record.response_payload["api_key"] == "[REDACTED]"


async def test_gateway_rejects_oversized_provider_payload_before_transport(gateway_db):
    from src.model_gateway.service import Gateway

    db, run = gateway_db
    reached = []

    def response(request):
        reached.append(request)
        return httpx.Response(200, json={"id": "should-not-run"})

    gateway = Gateway(db, api_key="example", transport=httpx.MockTransport(response))
    with pytest.raises(Exception, match="size limit"):
        await gateway.respond(run.id, "chat", {"input": "x" * 2_100_000}, request_id="too-large")
    assert reached == []


async def test_run_events_redact_secret_shaped_payloads(gateway_db):
    from src.runtime.queue import add_event

    db, run = gateway_db
    async with db.session() as session:
        event = await add_event(session, run.id, "diagnostic", {
            "api_key": "sk-abcdefghijklmnopqrstuvwxyz",
            "message": "password=secret-value-123",
        })
        await session.commit()
        assert event.payload == {"api_key": "[REDACTED]", "message": "[REDACTED]"}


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


# Every case variant urllib/httpx would consider when it scans the environment.
PROXY_VARIABLES = (
    "HTTP_PROXY",
    "http_proxy",
    "HTTPS_PROXY",
    "https_proxy",
    "ALL_PROXY",
    "all_proxy",
    "NO_PROXY",
    "no_proxy",
)
ALL_CASE_VARIABLES = tuple(
    name for base in PROXY_VARIABLES for name in {base, base.lower(), base.upper()}
)


def clear_proxy_environment(monkeypatch):
    for name in ALL_CASE_VARIABLES:
        monkeypatch.delenv(name, raising=False)


def hostile_proxy_environment(monkeypatch):
    """Reproduce this host's proxy environment: a junk *_PROXY variable plus an
    IPv6 entry in NO_PROXY that httpx 0.28 turns into the invalid mount
    ``all://*[::1]`` (InvalidURL: Invalid port: ':1]')."""
    clear_proxy_environment(monkeypatch)
    monkeypatch.setenv("NODE_USE_ENV_PROXY", "1")
    monkeypatch.setenv("NO_PROXY", "[::1],localhost,127.0.0.1")
    monkeypatch.setenv("no_proxy", "[::1],localhost,127.0.0.1")


def test_gateway_client_ignores_hostile_proxy_environment(monkeypatch):
    """The client the gateway builds must be constructible and request-capable
    even when unrelated *_PROXY variables and bracketed IPv6 NO_PROXY entries
    are present. httpx would otherwise fail before any request is sent."""
    import httpx as httpx_module

    from src.model_gateway.service import gateway_client

    hostile_proxy_environment(monkeypatch)
    assert "node_use_env" in httpx_module._utils.getproxies()
    assert "all://*[::1]" in {
        str(pattern) for pattern, _ in httpx_module._utils.get_environment_proxies().items()
    }
    # The pre-fix construction shape raises here, before any HTTP request.
    with pytest.raises(httpx_module.InvalidURL):
        httpx_module.AsyncClient(timeout=httpx_module.Timeout(180, connect=15))

    reached = []

    def handler(request):
        reached.append(str(request.url))
        return httpx_module.Response(200, json={"id": "env-proof"})

    kwargs = gateway_client(httpx_module.MockTransport(handler))
    assert kwargs["trust_env"] is False
    assert kwargs["transport"] is not None

    async def use():
        async with httpx_module.AsyncClient(**kwargs) as client:
            return await client.post("https://api.deepseek.example/responses", json={})

    response = asyncio.run(use())
    assert response.status_code == 200
    assert reached == ["https://api.deepseek.example/responses"]


def test_gateway_client_keeps_legitimate_standard_proxies(monkeypatch):
    """Real proxy support survives: only the standard variables are read, and
    each entry becomes a valid mount key that httpx accepts."""
    import httpx as httpx_module

    from src.model_gateway.service import gateway_client

    clear_proxy_environment(monkeypatch)
    assert gateway_client()["mounts"] == {}

    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.internal:8080")
    monkeypatch.setenv("NO_PROXY", "[::1],.internal,localhost")
    kwargs = gateway_client()
    mounts = kwargs["mounts"]
    assert mounts["https://"] is not None
    assert mounts["all://[::1]"] is None
    assert mounts["all://*.internal"] is None
    assert mounts["all://localhost"] is None
    # httpx builds its mount table from these keys without raising.
    asyncio.run(_construct(httpx_module, kwargs))

    # ALL_PROXY alone is honoured too, exactly as before the change.
    monkeypatch.delenv("HTTPS_PROXY")
    monkeypatch.delenv("NO_PROXY")
    monkeypatch.setenv("ALL_PROXY", "http://proxy.internal:8080")
    assert set(gateway_client()["mounts"]) == {"https://", "http://", "all://"}


@pytest.mark.parametrize(
    "junk",
    [
        "NODE_USE_ENV_PROXY",
        "TRAVIS_APT_PROXY",
        "DEPLOY_PROXY",
        "SOME_TOOL_PROXY",
    ],
)
def test_unrelated_proxy_shaped_variables_are_ignored(monkeypatch, junk):
    """A *_PROXY-shaped variable that is not a standard proxy must never be
    turned into a transport, whatever it is named."""
    from src.model_gateway.service import gateway_client

    clear_proxy_environment(monkeypatch)
    monkeypatch.setenv(junk, "1")
    assert gateway_client()["mounts"] == {}


async def _construct(httpx_module, kwargs):
    async with httpx_module.AsyncClient(**kwargs) as client:
        return len(client._mounts)


async def test_model_run_survives_hostile_proxy_environment(gateway_db, monkeypatch):
    """The reported end-to-end failure: a real model run must reach the provider
    through the injected transport and settle normally while the host exports
    NODE_USE_ENV_PROXY=1 and a bracketed NO_PROXY entry."""
    from src.model_gateway.service import Gateway

    db, run = gateway_db
    hostile_proxy_environment(monkeypatch)
    calls = []

    def response(request):
        calls.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "resp-env",
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "reached"}]}],
                "usage": {"input_tokens": 7, "output_tokens": 3},
            },
        )

    gateway = Gateway(db, api_key="example", transport=httpx.MockTransport(response))
    result = await gateway.respond(run.id, "chat", {"input": "hi"}, request_id="env-proof")
    assert result["id"] == "resp-env"
    assert calls and calls[0]["input"]
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord))
        budget = await session.scalar(select(Budget))
        assert record.status == "settled"
        assert record.response_payload["id"] == "resp-env"
        assert budget.used_tokens == 10
        assert budget.reserved_tokens == 0


async def test_pre_request_url_failure_releases_reservation(gateway_db):
    """A provably pre-request transport-construction failure must not consume
    the day's budget forever: the provider was never contacted."""
    from src.model_gateway.service import Gateway

    db, run = gateway_db

    def unreachable(request):
        raise httpx.InvalidURL("Invalid port: ':1]'")

    gateway = Gateway(db, api_key="example", transport=httpx.MockTransport(unreachable))
    with pytest.raises(Exception, match="never contacted"):
        await gateway.respond(run.id, "chat", {"input": "hi"}, request_id="pre-request")
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord))
        budget = await session.scalar(select(Budget))
        assert record.status == "released"
        assert record.input_tokens == 0 and record.output_tokens == 0
        assert record.cost is None
        assert budget.reserved_tokens == 0
        assert budget.used_tokens == 0
        assert record.response_payload["error"]["type"] == "InvalidURL"


async def test_stream_pre_request_failure_releases_reservation(gateway_db):
    """The streaming path releases the same provably pre-request failure."""
    from src.model_gateway.service import Gateway

    db, run = gateway_db

    def unreachable(request):
        raise httpx.UnsupportedProtocol("Request URL is missing an 'http://' or 'https://' protocol.")

    gateway = Gateway(db, api_key="example", transport=httpx.MockTransport(unreachable))
    with pytest.raises(Exception, match="never contacted"):
        async for _chunk in gateway.stream(run.id, "chat", {"input": "hi"}, request_id="stream-pre"):
            pass
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord))
        budget = await session.scalar(select(Budget))
        assert record.status == "released"
        assert budget.reserved_tokens == 0
        assert budget.used_tokens == 0
        assert record.response_payload["error"]["type"] == "UnsupportedProtocol"


async def test_ambiguous_failure_still_retains_reservation(gateway_db):
    """The deliberate conservative rule is unchanged: an ambiguous outcome keeps
    its reservation because the provider may have been contacted."""
    from src.model_gateway.service import Gateway

    db, run = gateway_db

    def ambiguous(request):
        raise httpx.ConnectTimeout("timed out after contacting the provider")

    gateway = Gateway(db, api_key="example", transport=httpx.MockTransport(ambiguous))
    with pytest.raises(Exception, match="unknown usage remains reserved"):
        await gateway.respond(run.id, "chat", {"input": "hi"}, request_id="ambiguous")
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord))
        budget = await session.scalar(select(Budget))
        assert record.status == "unknown_usage"
        assert budget.reserved_tokens == record.reserved_tokens > 0
        assert budget.used_tokens == 0


async def test_provider_error_status_still_retains_reservation(gateway_db):
    """A provider 4xx/5xx may have consumed tokens: retain, never release."""
    from src.model_gateway.service import Gateway

    db, run = gateway_db
    gateway = Gateway(
        db, api_key="example", transport=httpx.MockTransport(lambda request: httpx.Response(503))
    )
    with pytest.raises(Exception, match="HTTP 503"):
        await gateway.respond(run.id, "chat", {"input": "hi"}, request_id="provider-503")
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord))
        budget = await session.scalar(select(Budget))
        assert record.status == "unknown_usage"
        assert budget.reserved_tokens == record.reserved_tokens > 0
        assert budget.used_tokens == 0


async def test_usage_totals_do_not_count_released_reservations(gateway_db):
    """The billing view must not show a released reservation as still reserved."""
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from src.dependencies import get_session
    from src.model_gateway.router import router as gateway_router
    from src.model_gateway.service import Gateway

    db, run = gateway_db

    def unreachable(request):
        raise httpx.InvalidURL("Invalid port: ':1]'")

    gateway = Gateway(db, api_key="example", transport=httpx.MockTransport(unreachable))
    with pytest.raises(Exception, match="never contacted"):
        await gateway.respond(run.id, "chat", {"input": "hi"}, request_id="usage-released")

    app = FastAPI()
    app.state.db = db

    async def isolated_session():
        async with db.session() as session:
            yield session

    app.dependency_overrides[get_session] = isolated_session
    app.include_router(gateway_router, prefix="/api/v1")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1") as client:
        usage = (await client.get("/usage")).json()
    async with db.session() as session:
        assert await session.scalar(select(func.count()).select_from(UsageRecord)) == 1
    assert usage["totals"]["reserved_tokens"] == 0
    assert usage["totals"]["input_tokens"] == 0
    assert usage["totals"]["output_tokens"] == 0
    assert usage["budget"]["reserved_tokens"] == 0
    assert usage["records"][0]["status"] == "released"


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


@pytest.mark.parametrize("streaming", [False, True])
async def test_provider_redirect_is_rejected_without_forwarding_credentials(gateway_db, streaming):
    from src.errors import AppError
    from src.model_gateway.service import Gateway

    db, run = gateway_db
    hosts = []

    def redirect(request):
        hosts.append(request.url.host)
        return httpx.Response(307, headers={"Location": "https://different-provider.invalid/responses"},
                              json={"output_text": "synthetic redirect body"})

    gateway = Gateway(db, api_key="synthetic-key", transport=httpx.MockTransport(redirect))
    with pytest.raises(AppError, match="307"):
        if streaming:
            async for _ in gateway.stream(run.id, "coding", {"input": "synthetic request"}, request_id="redirect"):
                pass
        else:
            await gateway.respond(run.id, "coding", {"input": "synthetic request"}, request_id="redirect")
    assert len(hosts) == 1
    assert "different-provider.invalid" not in hosts
    async with db.session() as session:
        record = await session.scalar(select(UsageRecord).where(UsageRecord.request_id == "redirect"))
        assert record.status == "unknown_usage"


async def test_settings_and_usage_concurrent_load_on_empty_db_avoids_write_race(tmp_path):
    from httpx import ASGITransport, AsyncClient

    from src.config import Settings
    from src.control_access import CONTROL_HEADER
    from src.main import create_app

    app = create_app(Settings(data_dir=tmp_path / "app-data", deepseek_api_key=""))
    async with app.router.lifespan_context(app):
        headers = {CONTROL_HEADER: app.state.control_capability}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            settings_a, usage_a, settings_b, usage_b = await asyncio.gather(
                client.get("/api/v1/settings", headers=headers),
                client.get("/api/v1/usage", headers=headers),
                client.get("/api/v1/settings", headers=headers),
                client.get("/api/v1/usage", headers=headers),
            )
            assert [r.status_code for r in (settings_a, usage_a, settings_b, usage_b)] == [200, 200, 200, 200]
            assert settings_a.json()["daily_token_limit"] == 1_000_000
            assert usage_a.json()["page_image_budget"]["token_limit"] == 1_000_000
            assert usage_a.json()["page_image_budget"]["call_limit"] == 300

            async with app.state.db.session() as session:
                count = await session.scalar(select(func.count()).select_from(ProviderConfig))
                assert count == 0

            from src.model_gateway.service import provider_config

            async def _init_row():
                async with app.state.db.session() as session:
                    row = await provider_config(session)
                    await session.commit()
                    return row.id

            ids = await asyncio.gather(_init_row(), _init_row())
            assert len(set(ids)) == 1

            updated, usage_during = await asyncio.gather(
                client.put("/api/v1/settings", json={"daily_token_limit": 350_000}, headers=headers),
                client.get("/api/v1/usage", headers=headers),
            )
            assert updated.status_code == 200
            assert updated.json()["daily_token_limit"] == 350_000
            assert usage_during.status_code == 200

            settings_after = await client.get("/api/v1/settings", headers=headers)
            assert settings_after.status_code == 200
            assert settings_after.json()["daily_token_limit"] == 350_000
