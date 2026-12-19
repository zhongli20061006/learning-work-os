import asyncio
import os
import sqlite3

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import Settings
from src.control_access import CONTROL_HEADER
from src.database import Database
from src.errors import AppError
from src.identity.service import ensure_identity
from src.main import create_app
from src.materials.service import safe_root, snapshot
from src.models import AgentDefinition, ExecutionRun, LocalUser, Project, RunEvent, Workspace
from src.runtime.queue import add_event


def test_snapshot_rejects_relative_source_and_protects_application_data(tmp_path):
    protected = tmp_path / "app-data"
    protected.mkdir()
    (protected / "private.txt").write_text("synthetic application data", encoding="utf-8")
    (tmp_path / "public.txt").write_text("ordinary project notes", encoding="utf-8")
    with pytest.raises(AppError, match="absolute"):
        safe_root(".", require_absolute=True)
    with pytest.raises(AppError, match="protected"):
        snapshot(protected, tmp_path / "rejected", excluded_roots=(protected,))
    manifest, _ = snapshot(tmp_path, tmp_path / "snapshot", excluded_roots=(protected,))
    assert set(manifest) == {"public.txt"}


async def test_migrated_application_keeps_browser_boundary_and_serializes_event_appends(tmp_path):
    app = create_app(Settings(data_dir=tmp_path / "app-data", deepseek_api_key=""))
    async with app.router.lifespan_context(app):
        with sqlite3.connect(app.state.settings.data_dir / "learning.db") as db:
            assert db.execute("SELECT version_num FROM alembic_version").fetchall() == [
                ("20261128_0026_page_images",)
            ]
        token = app.state.control_capability
        headers = {CONTROL_HEADER: token}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            health = await client.get("/api/v1/health")
            assert health.json() == {"status": "ok", "version": "0.3.0"}
            assert (await client.get("/api/v1/projects", headers={**headers, "Host": "untrusted.invalid"})).status_code == 400
            assert (await client.get("/api/v1/projects", headers={**headers, "Origin": "https://untrusted.invalid"})).status_code == 403
            assert (await client.get("/api/v1/projects", headers={"Authorization": "Bearer " + token})).status_code == 401
            assert (await client.get("/api/v1/projects", headers=headers)).status_code == 200

        async with app.state.db.session() as session:
            _, workspace = await ensure_identity(session)
            project = Project(workspace_id=workspace.id, title="Event ordering", goal="synthetic")
            session.add(project)
            await session.flush()
            run = ExecutionRun(project_id=project.id, kind="chat", status="running")
            session.add(run)
            await session.commit()

        async def append(index):
            async with app.state.db.session() as session:
                await add_event(session, run.id, "test_progress", {"index": index})
                await session.commit()

        await asyncio.gather(*(append(index) for index in range(6)))
        async with app.state.db.session() as session:
            events = list(await session.scalars(select(RunEvent).where(RunEvent.run_id == run.id).order_by(RunEvent.seq)))
            assert [event.seq for event in events] == list(range(1, 7))
            assert {event.payload["index"] for event in events} == set(range(6))


async def test_concurrent_initial_identity_converges_without_duplicate_rows(tmp_path, monkeypatch):
    database = Database(f"sqlite+aiosqlite:///{(tmp_path / 'empty.db').as_posix()}")
    await database.create_tables()
    try:
        original_get = AsyncSession.get
        observed = 0
        both_read = asyncio.Event()

        async def synchronized_get(self, model, *args, **kwargs):
            nonlocal observed
            item = await original_get(self, model, *args, **kwargs)
            if model is LocalUser and item is None:
                observed += 1
                if observed == 2:
                    both_read.set()
                await asyncio.wait_for(both_read.wait(), timeout=5)
            return item

        monkeypatch.setattr(AsyncSession, "get", synchronized_get)

        async def initialize():
            async with database.session() as session:
                user, workspace = await ensure_identity(session)
                await session.commit()
                return user.id, workspace.id

        receipts = await asyncio.gather(initialize(), initialize(), return_exceptions=True)
        assert not any(isinstance(result, BaseException) for result in receipts), receipts
        assert receipts[0] == receipts[1]
        async with database.session() as session:
            for model, count in ((LocalUser, 1), (Workspace, 1), (AgentDefinition, 3)):
                assert await session.scalar(select(func.count()).select_from(model)) == count
    finally:
        await database.close()


@pytest.mark.skipif(os.name != "nt", reason="DPAPI requires Windows")
async def test_settings_keeps_synthetic_provider_key_out_of_responses_logs_and_plaintext_storage(tmp_path, caplog):
    key = "synthetic-settings-credential-20261201"
    app = create_app(Settings(data_dir=tmp_path, deepseek_api_key=""))
    async with app.router.lifespan_context(app):
        headers = {CONTROL_HEADER: app.state.control_capability}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            endpoint = "/api/v1/settings"
            assert (await client.put(endpoint, json={"api_key": key})).status_code == 401
            saved = await client.put(endpoint, json={"api_key": key}, headers=headers)
            assert saved.status_code == 200
            assert saved.json()["api_key"] == "••••1201"
            invalid = await client.put(endpoint, json={"api_key": key, "run_token_limit": 1}, headers=headers)
            assert invalid.status_code == 400
            stored = tmp_path / "control" / "deepseek.dpapi"
            assert stored.is_file()
            assert key.encode() not in stored.read_bytes()
            read_back = await client.get(endpoint, headers=headers)
            assert read_back.json()["api_key_configured"] is True
            assert read_back.json()["api_key"] == "••••1201"
            assert all(key not in text for text in (saved.text, invalid.text, read_back.text, caplog.text))
