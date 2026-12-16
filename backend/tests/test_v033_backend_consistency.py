"""Isolated RED->GREEN regressions for v0.3.3 backend consistency patch.

Covers:
1. SQLite write-transaction ordering (physical 517, SQL trace, barriers, two-process lock order).
2. Worker terminal-state ownership, post-commit close cancellation/error, and heartbeat resilience.
3. Project hard-delete coordination with enqueue/retention/egress, late gateway settle/release,
   safe layered reparse-point file cleanup, and slow-egress MemoryLease boundaries.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError

from src.config import Settings
from src.control_access import CONTROL_HEADER
from src.database import Database
from src.errors import AppError
from src.identity.service import ensure_identity
from src.main import create_app
from src.memory.egress import OutboundBody
from src.memory.service import MemoryLease
from src.model_gateway.service import Gateway
from src.models import (
    Artifact,
    Budget,
    ExecutionRun,
    Material,
    Project,
    Proposal,
    RunEvent,
    RuntimeState,
    Space,
    Task,
    UsageRecord,
)
from src.projects.service import remove_project_files
from src.runtime import handlers as runtime_handlers
from src.runtime.queue import add_event, cancel_run, create_run
from src.runtime.worker import Worker, WorkerLock


async def _real_app_client(tmp_path: Path):
    settings = Settings(data_dir=tmp_path / "app-data", deepseek_api_key="")
    app = create_app(settings)
    return app


def _make_junction_or_symlink(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            return
    os.symlink(target, link, target_is_directory=True)


# ---------------------------------------------------------------------------
# 1. SQLite multi-connection & two-process lock ordering
# ---------------------------------------------------------------------------


def test_sqlite_physical_busy_snapshot_517_repro(tmp_path):
    """Physical WAL reproduction: an existing read transaction upgrading after another
    connection commits raises SQLITE_BUSY_SNAPSHOT (517) immediately despite busy_timeout=30000.
    """
    db_path = tmp_path / "wal517.db"
    setup = sqlite3.connect(db_path, isolation_level=None)
    setup.execute("PRAGMA journal_mode=WAL")
    setup.execute("CREATE TABLE item (id INTEGER PRIMARY KEY, val TEXT)")
    setup.execute("INSERT INTO item (id, val) VALUES (1, 'v1')")
    setup.close()

    conn_a = sqlite3.connect(db_path, isolation_level=None)
    conn_b = sqlite3.connect(db_path, isolation_level=None)
    try:
        for conn in (conn_a, conn_b):
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=30000")
        conn_a.execute("BEGIN")
        assert conn_a.execute("SELECT val FROM item WHERE id = 1").fetchone() == ("v1",)

        conn_b.execute("BEGIN IMMEDIATE")
        conn_b.execute("UPDATE item SET val = 'v2' WHERE id = 1")
        conn_b.execute("COMMIT")

        with pytest.raises(sqlite3.OperationalError) as exc_info:
            conn_a.execute("UPDATE item SET val = 'v3' WHERE id = 1")
        assert getattr(exc_info.value, "sqlite_errorcode", None) == 517
    finally:
        conn_a.close()
        conn_b.close()


async def test_write_paths_emit_physical_begin_immediate_before_first_read(tmp_path):
    """Production driver SQL trace: critical write endpoints must emit physical BEGIN IMMEDIATE
    before their first SELECT so authorization and version checks run in the writer snapshot.
    """
    app = await _real_app_client(tmp_path)
    async with app.router.lifespan_context(app):
        headers = {CONTROL_HEADER: app.state.control_capability}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/projects", json={"title": "Trace project"}, headers=headers)
            assert created.status_code == 201, created.text
            project_id = created.json()["id"]
            overview = await client.get(f"/api/v1/projects/{project_id}/overview", headers=headers)
            reading_space = next(s for s in overview.json()["spaces"] if "reading" in s["capabilities"])

            uploaded = await client.post(
                f"/api/v1/spaces/{reading_space['id']}/materials/uploads",
                data={"kind": "file", "request_id": "trace-upload-1", "paths": json.dumps(["note.txt"])},
                files=[("files", ("note.txt", b"hello trace\n", "text/plain"))],
                headers=headers,
            )
            assert uploaded.status_code == 201, uploaded.text
            material_id = uploaded.json()["material"]["id"]

            traced: list[str] = []

            @event.listens_for(app.state.db.engine.sync_engine, "before_cursor_execute")
            def _trace(_conn, _cursor, statement, _parameters, _context, _executemany):
                sql = " ".join(statement.strip().split())
                if sql:
                    traced.append(sql)

            try:
                # 1) POST /materials/{id}/parse
                traced.clear()
                parsed = await client.post(
                    f"/api/v1/materials/{material_id}/parse",
                    json={"space_id": reading_space["id"], "request_id": "trace-parse-1"},
                    headers=headers,
                )
                assert parsed.status_code == 201, parsed.text
                parse_run_id = parsed.json()["run"]["id"]
                assert traced and traced[0].upper() == "BEGIN IMMEDIATE", f"parse SQL trace started with: {traced[:5]}"

                # 2) POST /runs/{id}/cancel
                traced.clear()
                cancelled = await client.post(f"/api/v1/runs/{parse_run_id}/cancel", headers=headers)
                assert cancelled.status_code == 200, cancelled.text
                assert traced and traced[0].upper() == "BEGIN IMMEDIATE", f"cancel SQL trace started with: {traced[:5]}"

                # 3) POST /content-lifecycle/material/{id}
                impact = await client.get(
                    f"/api/v1/materials/{material_id}/lifecycle-impact?operation=delete",
                    headers=headers,
                )
                assert impact.status_code == 200, impact.text
                digest = impact.json()["dependency_digest"]
                traced.clear()
                closed = await client.post(
                    f"/api/v1/content-lifecycle/material/{material_id}",
                    json={"state": "deleted", "expected_revision": 1, "dependency_digest": digest},
                    headers=headers,
                )
                assert closed.status_code == 200, closed.text
                assert traced and traced[0].upper() == "BEGIN IMMEDIATE", f"lifecycle SQL trace started with: {traced[:5]}"

                # 4) DELETE /projects/{id} (on a fresh empty project without retention)
                proj2 = (await client.post("/api/v1/projects", json={"title": "Delete trace"}, headers=headers)).json()
                traced.clear()
                deleted = await client.delete(f"/api/v1/projects/{proj2['id']}", headers=headers)
                assert deleted.status_code == 204, deleted.text
                assert traced and traced[0].upper() == "BEGIN IMMEDIATE", f"delete SQL trace started with: {traced[:5]}"
            finally:
                event.remove(app.state.db.engine.sync_engine, "before_cursor_execute", _trace)


async def test_parse_and_material_delete_both_orders_decide_on_transaction_facts(tmp_path):
    """Both serialization orders between material lifecycle delete and parse enqueue must decide
    strictly on facts read inside their write transactions.
    """
    app = await _real_app_client(tmp_path)
    async with app.router.lifespan_context(app):
        headers = {CONTROL_HEADER: app.state.control_capability}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            project_id = (await client.post("/api/v1/projects", json={"title": "Order test"}, headers=headers)).json()["id"]
            overview = await client.get(f"/api/v1/projects/{project_id}/overview", headers=headers)
            space_id = next(s for s in overview.json()["spaces"] if "reading" in s["capabilities"])["id"]

            # Order A: delete material commits first -> parse must reject 410 and enqueue nothing.
            mat_a = (await client.post(
                f"/api/v1/spaces/{space_id}/materials/uploads",
                data={"kind": "file", "request_id": "ord-up-a", "paths": json.dumps(["a.txt"])},
                files=[("files", ("a.txt", b"alpha\n", "text/plain"))],
                headers=headers,
            )).json()["material"]["id"]
            digest_a = (await client.get(
                f"/api/v1/materials/{mat_a}/lifecycle-impact?operation=delete", headers=headers
            )).json()["dependency_digest"]
            res_del_a = await client.post(
                f"/api/v1/content-lifecycle/material/{mat_a}",
                json={"state": "deleted", "expected_revision": 1, "dependency_digest": digest_a},
                headers=headers,
            )
            assert res_del_a.status_code == 200
            res_parse_a = await client.post(
                f"/api/v1/materials/{mat_a}/parse",
                json={"space_id": space_id, "request_id": "ord-parse-a"},
                headers=headers,
            )
            assert res_parse_a.status_code == 410

            # Order B: parse commits first -> delete material must reject 409 (stale preview or blocked).
            mat_b = (await client.post(
                f"/api/v1/spaces/{space_id}/materials/uploads",
                data={"kind": "file", "request_id": "ord-up-b", "paths": json.dumps(["b.txt"])},
                files=[("files", ("b.txt", b"beta\n", "text/plain"))],
                headers=headers,
            )).json()["material"]["id"]
            digest_b = (await client.get(
                f"/api/v1/materials/{mat_b}/lifecycle-impact?operation=delete", headers=headers
            )).json()["dependency_digest"]
            res_parse_b = await client.post(
                f"/api/v1/materials/{mat_b}/parse",
                json={"space_id": space_id, "request_id": "ord-parse-b"},
                headers=headers,
            )
            assert res_parse_b.status_code == 201
            res_del_b = await client.post(
                f"/api/v1/content-lifecycle/material/{mat_b}",
                json={"state": "deleted", "expected_revision": 1, "dependency_digest": digest_b},
                headers=headers,
            )
            assert res_del_b.status_code == 409


async def test_two_process_db_writer_commits_without_memory_lease_while_lease_holder_waits(tmp_path):
    """Two-process lock-order proof:
    - Process B (DB-only writer) acquires SQLite BEGIN IMMEDIATE without MemoryLease.
    - Process A acquires MemoryLease, then enters write_transaction (waits on SQLite).
    - Process B commits without ever touching MemoryLease -> no AB-BA deadlock, A sees B's write.
    """
    from src.database import write_transaction

    db_path = tmp_path / "twoproc.db"
    db = Database(f"sqlite+aiosqlite:///{db_path.as_posix()}")
    await db.create_tables()
    ready_flag = tmp_path / "child.ready"
    release_flag = tmp_path / "child.release"

    child_code = f"""
import sqlite3, time
from pathlib import Path
db_path = Path({str(db_path)!r})
ready = Path({str(ready_flag)!r})
release = Path({str(release_flag)!r})
conn = sqlite3.connect(str(db_path), isolation_level=None)
conn.execute("PRAGMA busy_timeout=30000")
conn.execute("BEGIN IMMEDIATE")
conn.execute(
    "INSERT INTO runtime_state (key, value, updated_at) VALUES (?, ?, ?)",
    ("two_proc_marker", '{{"written": true}}', "2026-12-04T00:00:00Z"),
)
ready.write_text("locked", encoding="utf-8")
deadline = time.monotonic() + 10
while not release.exists():
    if time.monotonic() > deadline:
        raise SystemExit("timeout waiting for release")
    time.sleep(0.02)
conn.execute("COMMIT")
conn.close()
"""
    env = {k: v for k, v in os.environ.items() if k != "__PYVENV_LAUNCHER__"}
    proc = subprocess.Popen([sys._base_executable, "-c", child_code], env=env)
    try:
        deadline = asyncio.get_running_loop().time() + 10
        while not ready_flag.exists():
            assert asyncio.get_running_loop().time() < deadline, "child did not acquire SQLite lock"
            await asyncio.sleep(0.02)

        async def lease_holder():
            async with MemoryLease(db.engine):
                async with db.session() as session:
                    async with write_transaction(session):
                        row = await session.get(RuntimeState, "two_proc_marker")
                        return row.value if row else None

        holder_task = asyncio.create_task(lease_holder())
        # Give holder_task a moment to acquire MemoryLease and block waiting on SQLite lock.
        await asyncio.sleep(0.15)
        assert not holder_task.done()

        # Verify MemoryLease is indeed currently held by holder_task while child holds SQLite.
        probe_lease = MemoryLease(db.engine)
        with pytest.raises(RuntimeError):
            probe_lease.lock.acquire()

        # Release child: child commits WITHOUT needing MemoryLease, unblocking holder_task.
        release_flag.write_text("go", encoding="utf-8")
        seen = await asyncio.wait_for(holder_task, timeout=10)
        assert seen == {"written": True}
        assert proc.wait(timeout=5) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        await db.close()


# ---------------------------------------------------------------------------
# 2. Worker terminal-state ownership & post-commit cancellation / close errors
# ---------------------------------------------------------------------------


async def _seed_work_run(db: Database):
    async with db.session() as session:
        _user, workspace = await ensure_identity(session)
        project = Project(workspace_id=workspace.id, title="Worker state test")
        session.add(project)
        await session.flush()
        space = Space(project_id=project.id, name="Work", preset="work", capabilities=["work", "reading"])
        session.add(space)
        await session.flush()
        proposal = Proposal(
            project_id=project.id,
            space_id=space.id,
            title="Proposal",
            goal="Implement patch",
            acceptance_criteria="tests pass",
            status="confirmed",
        )
        session.add(proposal)
        await session.flush()
        task = Task(
            project_id=project.id,
            space_id=space.id,
            proposal_id=proposal.id,
            workspace_id=workspace.id,
            creation_kind="proposal",
            origin="proposal",
            title="Implement patch",
            instructions="Apply fix",
            acceptance_criteria="tests pass",
            status="planned",
        )
        session.add(task)
        await session.flush()
        run = await create_run(session, project.id, "coding", {}, task_id=task.id, permission_level=1)
        await session.commit()
        return project.id, space.id, task.id, run.id


async def test_worker_shutdown_cancel_after_awaiting_review_preserves_review_state(tmp_path, monkeypatch):
    """If a handler already committed awaiting_review + Task + Artifact and is then cancelled during
    close/teardown by worker shutdown, Worker.execute() must NOT overwrite the committed state.
    """
    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'worker_cancel.db').as_posix()}")
    await db.create_tables()
    try:
        _project_id, _space_id, task_id, run_id = await _seed_work_run(db)
        worker = Worker(db, data_dir=tmp_path)
        assert await worker.claim() == run_id

        committed = asyncio.Event()
        hold_close = asyncio.Event()

        async def fake_handle_run(w, rid):
            async with w.db.session() as session:
                current = await session.get(ExecutionRun, rid)
                task = await session.get(Task, current.task_id)
                current.status = "awaiting_review"
                current.result = {"changed_files": ["a.py"], "test_status": "passed"}
                task.status = "waiting_review"
                artifact = Artifact(
                    project_id=current.project_id,
                    task_id=task.id,
                    source_run_id=current.id,
                    creator_kind="agent",
                    kind="summary",
                    title="执行摘要",
                    status="draft",
                    visibility="run_only",
                )
                session.add(artifact)
                await add_event(session, rid, "awaiting_review", {"changed_files": ["a.py"]})
                await session.commit()
            committed.set()
            # Simulate awaiting client.close() when worker stop triggers cancellation.
            await hold_close.wait()

        monkeypatch.setattr(runtime_handlers, "handle_run", fake_handle_run)
        exec_task = asyncio.create_task(worker.execute(run_id))
        await asyncio.wait_for(committed.wait(), timeout=5)
        worker.stop.set()
        await asyncio.wait_for(exec_task, timeout=5)

        async with db.session() as session:
            persisted = await session.get(ExecutionRun, run_id)
            task = await session.get(Task, task_id)
            events = list(await session.scalars(
                select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)
            ))
            artifacts = list(await session.scalars(select(Artifact).where(Artifact.source_run_id == run_id)))
            assert persisted.status == "awaiting_review"
            assert persisted.error is None
            assert task.status == "waiting_review"
            assert len(artifacts) == 1
            assert [e.type for e in events] == ["queued", "running", "awaiting_review"]
    finally:
        await db.close()


async def test_worker_close_exception_after_succeeded_preserves_succeeded_state(tmp_path, monkeypatch):
    """If a handler commits succeeded and then raises during close/cleanup, Worker.execute()
    must NOT overwrite succeeded with failed or append a failed event.
    """
    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'worker_err.db').as_posix()}")
    await db.create_tables()
    try:
        _project_id, _space_id, task_id, run_id = await _seed_work_run(db)
        worker = Worker(db, data_dir=tmp_path)
        assert await worker.claim() == run_id

        async def fake_handle_run(w, rid):
            async with w.db.session() as session:
                current = await session.get(ExecutionRun, rid)
                task = await session.get(Task, current.task_id)
                current.status = "succeeded"
                current.result = {"text": "done"}
                task.status = "completed"
                await add_event(session, rid, "succeeded", {"text": "done"})
                await session.commit()
            raise RuntimeError("client.close() transport error")

        monkeypatch.setattr(runtime_handlers, "handle_run", fake_handle_run)
        await asyncio.wait_for(worker.execute(run_id), timeout=5)

        async with db.session() as session:
            persisted = await session.get(ExecutionRun, run_id)
            task = await session.get(Task, task_id)
            events = list(await session.scalars(
                select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)
            ))
            assert persisted.status == "succeeded"
            assert persisted.error is None
            assert task.status == "completed"
            assert [e.type for e in events] == ["queued", "running", "succeeded"]
    finally:
        await db.close()


async def test_cancel_committed_first_is_not_overwritten_and_awaiting_review_cancel_works(tmp_path):
    """Reverse direction: if cancellation is committed before domain handler's publish transaction,
    the handler must NOT overwrite cancelled with succeeded; and explicit cancel of awaiting_review
    remains supported per contract.
    """
    from src.agents.context import freeze_context
    from src.runtime.domain_handlers import handle_model

    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'worker_rev.db').as_posix()}")
    await db.create_tables()
    try:
        project_id, space_id, task_id, coding_run_id = await _seed_work_run(db)
        async with db.session() as session:
            snapshot = await freeze_context(session, project_id, space_id)
            chat_run = await create_run(
                session, project_id, "roadmap", {"topic": "locks"},
                context_snapshot_id=snapshot.id,
            )
            await session.commit()
            chat_run_id = chat_run.id

        stream_done = asyncio.Event()
        proceed_publish = asyncio.Event()

        class BarrierGateway:
            async def stream(self, *_args, **_kwargs):
                resp = {
                    "type": "response.completed",
                    "response": {
                        "id": "resp-1",
                        "status": "completed",
                        "output": [{"type": "message", "content": [{"type": "output_text", "text": "late answer"}]}],
                    },
                }
                yield "data: " + json.dumps(resp) + "\n\n"
                stream_done.set()
                await proceed_publish.wait()

        worker = Worker(db, data_dir=tmp_path, gateway=BarrierGateway())
        # Claim chat_run (claim coding_run first or set coding_run awaiting_review).
        async with db.session() as session:
            c_run = await session.get(ExecutionRun, coding_run_id)
            c_task = await session.get(Task, task_id)
            c_run.status = "awaiting_review"
            c_task.status = "waiting_review"
            await session.commit()

        assert await worker.claim() == chat_run_id
        async with db.session() as session:
            claimed = await session.get(ExecutionRun, chat_run_id)

        handler_task = asyncio.create_task(handle_model(worker, claimed))
        await asyncio.wait_for(stream_done.wait(), timeout=5)

        # Cancel commits BEFORE handler_task opens its publish transaction.
        async with db.session() as session:
            await cancel_run(session, chat_run_id)
            await session.commit()

        proceed_publish.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(handler_task, timeout=5)

        async with db.session() as session:
            persisted = await session.get(ExecutionRun, chat_run_id)
            assert persisted.cancel_requested is True
            assert persisted.status != "succeeded"
            artifacts = list(await session.scalars(select(Artifact).where(Artifact.source_run_id == chat_run_id)))
            assert artifacts == []

        # Explicit cancel of awaiting_review must still move run -> cancelled and task -> planned.
        async with db.session() as session:
            cancelled = await cancel_run(session, coding_run_id)
            await session.commit()
            assert cancelled.status == "cancelled"
        async with db.session() as session:
            c_run = await session.get(ExecutionRun, coding_run_id)
            c_task = await session.get(Task, task_id)
            assert c_run.status == "cancelled"
            assert c_task.status == "planned"
    finally:
        await db.close()


# ---------------------------------------------------------------------------
# 3. Worker heartbeat resilience & singleton lock release
# ---------------------------------------------------------------------------


async def test_heartbeat_recovers_from_sqlite_busy_and_keeps_claiming(tmp_path, monkeypatch, caplog):
    """A transient SQLITE_BUSY during heartbeat must not kill _heartbeat_loop; the next cycle
    recovers and the worker continues claiming runs.
    """
    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'hb_busy.db').as_posix()}")
    await db.create_tables()
    try:
        worker = Worker(db, data_dir=tmp_path)
        worker.heartbeat_interval_seconds = 0.05
        calls = 0
        recovered = asyncio.Event()
        original_heartbeat = worker.heartbeat

        async def flaky_heartbeat(alive=True):
            nonlocal calls
            calls += 1
            if calls == 1 and alive:
                orig = sqlite3.OperationalError("database is locked")
                raise OperationalError("BEGIN IMMEDIATE", {}, orig)
            await original_heartbeat(alive=alive)
            if alive and calls >= 2:
                recovered.set()

        monkeypatch.setattr(worker, "heartbeat", flaky_heartbeat)
        caplog.set_level(logging.WARNING)

        task = asyncio.create_task(worker._heartbeat_loop())
        await asyncio.wait_for(recovered.wait(), timeout=3)
        worker.stop.set()
        await asyncio.wait_for(task, timeout=3)

        assert calls >= 2
        async with db.session() as session:
            state = await session.get(RuntimeState, "worker")
            assert state is not None and state.value["id"] == worker.id and state.value["alive"] is True
    finally:
        await db.close()


async def test_heartbeat_uses_short_busy_budget_without_polluting_pool(tmp_path):
    """Heartbeat must fail within a short busy budget (< 15s online window) when a real SQLite
    writer holds the lock, and must leave the pooled connection's busy_timeout at 30000.
    """
    db_path = tmp_path / "hb_budget.db"
    db = Database(f"sqlite+aiosqlite:///{db_path.as_posix()}")
    await db.create_tables()
    blocker = sqlite3.connect(db_path, isolation_level=None)
    try:
        worker = Worker(db, data_dir=tmp_path)
        # Default heartbeat timeout must be strictly shorter than sandbox.py's 15s window.
        assert 0 < worker.heartbeat_busy_timeout_ms < 15_000
        worker.heartbeat_busy_timeout_ms = 250

        blocker.execute("PRAGMA journal_mode=WAL")
        blocker.execute("BEGIN IMMEDIATE")
        blocker.execute(
            "INSERT INTO runtime_state (key, value, updated_at) VALUES (?, ?, ?)",
            ("blocker", "{}", "2026-12-04T00:00:00Z"),
        )

        started = asyncio.get_running_loop().time()
        with pytest.raises(OperationalError):
            await worker.heartbeat(alive=True)
        elapsed = asyncio.get_running_loop().time() - started
        assert elapsed < 3.0, f"heartbeat waited too long ({elapsed:.2f}s), likely using 30s pool timeout"

        blocker.execute("COMMIT")

        # Next heartbeat succeeds, and pooled connections still have PRAGMA busy_timeout = 30000.
        await worker.heartbeat(alive=True)
        async with db.session() as session:
            from sqlalchemy import text

            timeout_val = await session.scalar(text("PRAGMA busy_timeout"))
            assert timeout_val == 30000
    finally:
        try:
            blocker.rollback()
        except Exception:
            pass
        blocker.close()
        await db.close()


async def test_heartbeat_non_retryable_error_stops_worker_and_releases_lock(tmp_path, monkeypatch):
    """Non-retryable heartbeat error must surface to Worker.run(), stop the loop cleanly,
    and still release WorkerLock.
    """
    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'hb_fatal.db').as_posix()}")
    await db.create_tables()
    try:
        worker = Worker(db, data_dir=tmp_path)
        worker.heartbeat_interval_seconds = 0.05

        async def fatal_heartbeat(alive=True):
            if alive:
                raise RuntimeError("unrecoverable heartbeat failure")

        monkeypatch.setattr(worker, "heartbeat", fatal_heartbeat)
        with pytest.raises(RuntimeError, match="unrecoverable heartbeat failure"):
            await asyncio.wait_for(worker.run(), timeout=5)

        # Singleton WorkerLock must be released.
        other_lock = WorkerLock(tmp_path)
        other_lock.acquire()
        other_lock.release()
    finally:
        await db.close()


async def test_worker_final_heartbeat_failure_still_releases_lock(tmp_path, monkeypatch):
    """If final heartbeat(alive=False) fails during shutdown, WorkerLock must still be released."""
    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'hb_exit.db').as_posix()}")
    await db.create_tables()
    try:
        worker = Worker(db, data_dir=tmp_path)
        worker.heartbeat_interval_seconds = 0.05
        original = worker.heartbeat

        async def fail_on_exit(alive=True):
            if not alive:
                raise RuntimeError("exit heartbeat write failed")
            await original(alive=True)
            worker.stop.set()

        monkeypatch.setattr(worker, "heartbeat", fail_on_exit)
        with pytest.raises(RuntimeError, match="exit heartbeat write failed"):
            await asyncio.wait_for(worker.run(), timeout=5)

        other_lock = WorkerLock(tmp_path)
        other_lock.acquire()
        other_lock.release()
    finally:
        await db.close()


# ---------------------------------------------------------------------------
# 4. Project hard delete, file cleanup, gateway settle/release & slow egress
# ---------------------------------------------------------------------------


async def test_delete_project_blocks_pending_outbound_egress_before_first_byte(tmp_path):
    """If project deletion acquires MemoryLease first and commits, a pending OutboundBody must stop
    at final revalidation before sending any HTTP request body bytes.
    """
    app = await _real_app_client(tmp_path)
    async with app.router.lifespan_context(app):
        headers = {CONTROL_HEADER: app.state.control_capability}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            project_id = (await client.post("/api/v1/projects", json={"title": "Egress race"}, headers=headers)).json()["id"]
            async with app.state.db.session() as session:
                run = await create_run(session, project_id, "chat", {"content": "secret"})
                # Simulate a run that was cancelled right before egress so delete_project is allowed.
                run.status = "cancelled"
                run.cancel_requested = True
                await session.commit()
                run_id = run.id

            # Acquire MemoryLease before delete? Here delete runs first (acquiring MemoryLease + DB),
            # then OutboundBody tries to enter and must fail without touching transport.
            sent_bytes = []

            async def transport_handler(request: httpx.Request):
                sent_bytes.append(await request.aread())
                return httpx.Response(200, json={"id": "should-not-run"})

            deleted = await client.delete(f"/api/v1/projects/{project_id}", headers=headers)
            assert deleted.status_code == 204, deleted.text

            body = OutboundBody(
                app.state.db,
                run_id,
                "req-after-delete",
                {"input": [{"role": "user", "content": "sensitive"}]},
                data_dir=app.state.settings.data_dir,
            )
            with pytest.raises(AppError) as exc_info:
                async with body:
                    async with httpx.AsyncClient(transport=httpx.MockTransport(transport_handler)) as http:
                        await http.post("https://example.invalid/responses", content=body)
            assert exc_info.value.code == "run_unavailable"
            assert sent_bytes == []
            assert body.started is False


async def test_late_gateway_settle_and_release_after_project_delete_keep_accounting_without_payload(tmp_path):
    """Late gateway.settle() or gateway.release() arriving after project deletion must still settle
    usage/cost/budget, while keeping request_payload and response_payload empty.
    """
    app = await _real_app_client(tmp_path)
    async with app.router.lifespan_context(app):
        headers = {CONTROL_HEADER: app.state.control_capability}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            project_id = (await client.post("/api/v1/projects", json={"title": "Late settle"}, headers=headers)).json()["id"]
            await client.put(
                "/api/v1/settings",
                json={"input_price": 1.0, "cached_price": 0.5, "output_price": 2.0, "price_date": "2026-12-01"},
                headers=headers,
            )
            async with app.state.db.session() as session:
                run1 = await create_run(session, project_id, "explain", {"q": "one"})
                run1.status = "running"
                run2 = await create_run(session, project_id, "explain", {"q": "two"})
                run2.status = "running"
                await session.commit()
                run1_id, run2_id = run1.id, run2.id

            gateway = Gateway(app.state.db, api_key="synthetic-key", configuration=app.state.settings)
            rec1 = await gateway.reserve(
                run1_id, "req-late-settle", "explain",
                {"input": [{"role": "user", "content": "private question 1"}]},
            )
            rec2 = await gateway.reserve(
                run2_id, "req-late-release", "explain",
                {"input": [{"role": "user", "content": "private question 2"}]},
            )
            assert rec1.status == "reserved" and rec2.status == "reserved"

            # Cancel both runs so project hard-delete passes active-run check.
            async with app.state.db.session() as session:
                for rid in (run1_id, run2_id):
                    r = await session.get(ExecutionRun, rid)
                    r.status = "cancelled"
                    r.cancel_requested = True
                await session.commit()

            deleted = await client.delete(f"/api/v1/projects/{project_id}", headers=headers)
            assert deleted.status_code == 204, deleted.text

            # Late settle arrives with provider answer text and token usage.
            await gateway.settle(
                "req-late-settle",
                {
                    "id": "resp-late",
                    "status": "completed",
                    "output_text": "SENSITIVE LATE MODEL ANSWER",
                    "usage": {"input_tokens": 1000, "output_tokens": 500, "input_tokens_details": {"cached_tokens": 200}},
                },
            )
            # Late release arrives with an exception carrying text.
            await gateway.release("req-late-release", RuntimeError("SENSITIVE LOCAL EXCEPTION CONTEXT"))

            async with app.state.db.session() as session:
                u1 = await session.scalar(select(UsageRecord).where(UsageRecord.request_id == "req-late-settle"))
                u2 = await session.scalar(select(UsageRecord).where(UsageRecord.request_id == "req-late-release"))
                budget = await session.scalar(select(Budget))
                assert u1 is not None and u1.status == "settled"
                assert u1.input_tokens == 1000 and u1.output_tokens == 500 and u1.cached_tokens == 200
                assert u1.cost is not None and u1.cost > 0
                assert u1.request_payload == {}
                assert u1.response_payload == {}

                assert u2 is not None and u2.status == "released"
                assert u2.reserved_tokens == 0
                assert u2.request_payload == {}
                assert u2.response_payload == {}

                assert budget is not None
                assert budget.used_tokens == 1500
                assert budget.reserved_tokens == 0


async def test_delete_project_file_cleanup_b2_b8_reparse_and_failure_diagnostics(tmp_path, monkeypatch, caplog):
    """Project deletion cleans B2/B8 material dirs and run dirs, rejects intermediate and nested
    reparse points without touching external targets, and returns 204 with sanitized diagnostics
    if filesystem cleanup fails.
    """
    app = await _real_app_client(tmp_path)
    async with app.router.lifespan_context(app):
        headers = {CONTROL_HEADER: app.state.control_capability}
        data_dir = app.state.settings.data_dir
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            # 1) Normal B2/B8 + run directories are cleaned.
            project_id = (await client.post("/api/v1/projects", json={"title": "Clean files"}, headers=headers)).json()["id"]
            mat_id = str(uuid4())
            run_id = str(uuid4())
            async with app.state.db.session() as session:
                session.add(Material(
                    id=mat_id, project_id=project_id, title="Doc",
                    source_path=f"upload:{mat_id}", snapshot_path=str(data_dir / "materials" / mat_id / "original"),
                    manifest={}, analysis={},
                ))
                session.add(ExecutionRun(
                    id=run_id, project_id=project_id, kind="chat", status="succeeded", input_data={},
                ))
                await session.commit()

            for rel in (
                f"materials/{mat_id}/original/doc.pdf",
                f"materials/{mat_id}/parse/r1.json",
                f"materials/{mat_id}/page_images/p1.png",
                f"scratch/{run_id}/work.py",
                f"applications/{run_id}/journal.json",
                f"control/runs/{run_id}/meta.json",
            ):
                p = data_dir / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("synthetic", encoding="utf-8")

            res = await client.delete(f"/api/v1/projects/{project_id}", headers=headers)
            assert res.status_code == 204
            assert not (data_dir / "materials" / mat_id).exists()
            assert not (data_dir / "scratch" / run_id).exists()
            assert not (data_dir / "applications" / run_id).exists()
            assert not (data_dir / "control" / "runs" / run_id).exists()

        # 2) Intermediate reparse point on `control/` pointing even to a sibling INSIDE data_dir
        #    must NOT be traversed or deleted (proves layered is_reparse, not only is_relative_to).
        isolated_data = tmp_path / "reparse-data"
        isolated_data.mkdir()
        sibling_vault = isolated_data / "sibling-vault"
        (sibling_vault / "runs" / run_id).mkdir(parents=True)
        sentinel_file = sibling_vault / "runs" / run_id / "keep.txt"
        sentinel_file.write_text("DO_NOT_DELETE", encoding="utf-8")
        _make_junction_or_symlink(isolated_data / "control", sibling_vault)

        # Also a nested reparse point inside materials/<mat_id>/page_images
        outside_img = tmp_path / "outside-img"
        outside_img.mkdir()
        img_sentinel = outside_img / "keep.png"
        img_sentinel.write_text("KEEP_PNG", encoding="utf-8")
        (isolated_data / "materials" / mat_id).mkdir(parents=True)
        _make_junction_or_symlink(isolated_data / "materials" / mat_id / "page_images", outside_img)

        pending = remove_project_files(isolated_data, [mat_id], [run_id])
        assert sentinel_file.exists() and sentinel_file.read_text(encoding="utf-8") == "DO_NOT_DELETE"
        assert img_sentinel.exists() and img_sentinel.read_text(encoding="utf-8") == "KEEP_PNG"
        assert pending, "Expected sanitized pending cleanup records for reparse points"
        assert all(item["reason"] == "reparse_point" for item in pending)
        assert "sibling-vault" not in json.dumps(pending)
        assert "outside-img" not in json.dumps(pending)

        # 3) Cleanup PermissionError still returns 204 and logs sanitized pending ID.
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            proj3 = (await client.post("/api/v1/projects", json={"title": "Cleanup err"}, headers=headers)).json()["id"]
            m3 = str(uuid4())
            r3 = str(uuid4())
            async with app.state.db.session() as session:
                session.add(Material(
                    id=m3, project_id=proj3, title="LockedDoc",
                    source_path=f"upload:{m3}", snapshot_path=str(data_dir / "materials" / m3 / "original"),
                    manifest={}, analysis={},
                ))
                session.add(ExecutionRun(
                    id=r3, project_id=proj3, kind="chat", status="succeeded", input_data={},
                ))
                await session.commit()
            (data_dir / "materials" / m3 / "original").mkdir(parents=True)
            (data_dir / "materials" / m3 / "original" / "locked.txt").write_text("locked", encoding="utf-8")
            (data_dir / "scratch" / r3).mkdir(parents=True)
            (data_dir / "scratch" / r3 / "ok.txt").write_text("ok", encoding="utf-8")

            orig_unlink = Path.unlink

            def failing_unlink(self, *args, **kwargs):
                if self.name == "locked.txt":
                    raise PermissionError("file in use by reader")
                return orig_unlink(self, *args, **kwargs)

            monkeypatch.setattr(Path, "unlink", failing_unlink)
            caplog.set_level(logging.WARNING)
            del3 = await client.delete(f"/api/v1/projects/{proj3}", headers=headers)
            assert del3.status_code == 204
            assert not (data_dir / "scratch" / r3).exists()
            assert m3 in caplog.text
            assert "file in use by reader" not in caplog.text


async def test_slow_egress_lease_contention_cancellation_and_header_wait_release(tmp_path, monkeypatch):
    """Quantify and verify OutboundBody's MemoryLease window:
    1) While request body bytes are being consumed slowly, another MemoryLease caller contends
       and gets 409 after wait budget, while cancelling the slow request releases the lease.
    2) Once the body stream finishes yielding and transport waits for response headers,
       another caller can acquire MemoryLease immediately.
    """
    from src.memory import service as memory_service

    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'egress_slow.db').as_posix()}")
    await db.create_tables()
    try:
        async with db.session() as session:
            _user, workspace = await ensure_identity(session)
            project = Project(workspace_id=workspace.id, title="Slow egress")
            session.add(project)
            await session.flush()
            run = await create_run(session, project.id, "chat", {"content": "hello"})
            run.status = "running"
            await session.commit()
            run_id = run.id

        # Phase 1: body streaming stalls inside transport before completing -> contention & cancel release.
        chunk_received = asyncio.Event()
        hold_body = asyncio.Event()

        class SlowBodyTransport(httpx.AsyncBaseTransport):
            async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
                async for _chunk in request.stream:
                    chunk_received.set()
                    await hold_body.wait()
                return httpx.Response(200, json={"ok": True})

        monkeypatch.setattr(memory_service, "MEMORY_EGRESS_WAIT_SECONDS", 0.15)
        body1 = OutboundBody(db, run_id, "req-slow-1", {"input": [{"role": "user", "content": "hi"}]}, data_dir=tmp_path)

        async def send_slow():
            async with httpx.AsyncClient(transport=SlowBodyTransport()) as client:
                async with body1:
                    await client.post("https://example.invalid/responses", content=body1)

        send_task = asyncio.create_task(send_slow())
        await asyncio.wait_for(chunk_received.wait(), timeout=5)

        # Lease is held during slow body send -> another lease attempt times out with 409.
        with pytest.raises(AppError) as busy_exc:
            async with MemoryLease(db.engine):
                pass
        assert busy_exc.value.status == 409
        assert busy_exc.value.code == "MEMORY_COORDINATION_BUSY"

        # Cancelling the slow egress releases the lease immediately.
        send_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(send_task, timeout=5)

        async with MemoryLease(db.engine):
            pass

        # Phase 2: body fully consumed, transport now waits for response headers -> lease is FREE!
        headers_waiting = asyncio.Event()
        release_headers = asyncio.Event()

        class SlowHeaderTransport(httpx.AsyncBaseTransport):
            async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
                async for _chunk in request.stream:
                    pass
                headers_waiting.set()
                await release_headers.wait()
                return httpx.Response(200, json={"ok": True})

        body2 = OutboundBody(db, run_id, "req-slow-2", {"input": [{"role": "user", "content": "hi2"}]}, data_dir=tmp_path)

        async def send_slow_headers():
            async with httpx.AsyncClient(transport=SlowHeaderTransport()) as client:
                async with body2:
                    return await client.post("https://example.invalid/responses", content=body2)

        header_task = asyncio.create_task(send_slow_headers())
        await asyncio.wait_for(headers_waiting.wait(), timeout=5)

        # Lease MUST be acquirable while waiting for response headers!
        async with MemoryLease(db.engine):
            pass

        release_headers.set()
        resp = await asyncio.wait_for(header_task, timeout=5)
        assert resp.status_code == 200
    finally:
        await db.close()


async def test_delete_project_serializes_with_enqueue_retention_and_memory_lease(tmp_path, monkeypatch):
    """Verify delete_project boundaries against run enqueue, content retention, and MemoryLease."""
    from src.memory import service as memory_service

    app = await _real_app_client(tmp_path)
    async with app.router.lifespan_context(app):
        headers = {CONTROL_HEADER: app.state.control_capability}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            # 1) Active run vs delete -> 409 RUN_ACTIVE; after cancel + delete -> late enqueue 404.
            p_run = (await client.post("/api/v1/projects", json={"title": "Del vs run"}, headers=headers)).json()["id"]
            spaces = (await client.get(f"/api/v1/projects/{p_run}/overview", headers=headers)).json()["spaces"]
            learn_space = next(s for s in spaces if "reading" in s["capabilities"])
            async with app.state.db.session() as session:
                run = await create_run(session, p_run, "explain", {"topic": "race"})
                mat_parse = Material(
                    id=str(uuid4()), project_id=p_run, title="ParseTarget",
                    source_path="upload:temp", snapshot_path="temp", manifest={}, analysis={},
                )
                session.add(mat_parse)
                await session.commit()
                run_id = run.id
                mat_parse_id = mat_parse.id
            blocked_del = await client.delete(f"/api/v1/projects/{p_run}", headers=headers)
            assert blocked_del.status_code == 409
            assert blocked_del.json()["error"]["code"] == "RUN_ACTIVE"

            # Cancel run then delete succeeds, and subsequent parse enqueue on deleted material returns 404.
            assert (await client.post(f"/api/v1/runs/{run_id}/cancel", headers=headers)).status_code == 200
            assert (await client.delete(f"/api/v1/projects/{p_run}", headers=headers)).status_code == 204
            late_parse = await client.post(
                f"/api/v1/materials/{mat_parse_id}/parse",
                json={"space_id": learn_space["id"], "request_id": "del-run-late"},
                headers=headers,
            )
            assert late_parse.status_code == 404

            # 2) Content retention (cross-project association) blocks delete -> 409 CONTENT_RETAINED;
            #    delete first -> late association returns 404.
            p_src = (await client.post("/api/v1/projects", json={"title": "Retention src"}, headers=headers)).json()["id"]
            p_dst = (await client.post("/api/v1/projects", json={"title": "Retention dst"}, headers=headers)).json()["id"]
            async with app.state.db.session() as session:
                mat = Material(
                    id=str(uuid4()), project_id=p_src, title="Shared",
                    source_path="synthetic", snapshot_path="synthetic", manifest={}, analysis={},
                )
                session.add(mat)
                await session.commit()
                mat_id = mat.id
            assoc = await client.post(
                f"/api/v1/materials/{mat_id}/associations",
                json={"project_id": p_dst},
                headers=headers,
            )
            assert assoc.status_code == 201, assoc.text
            blocked_ret = await client.delete(f"/api/v1/projects/{p_src}", headers=headers)
            assert blocked_ret.status_code == 409
            assert blocked_ret.json()["error"]["code"] == "CONTENT_RETAINED"

            p_gone = (await client.post("/api/v1/projects", json={"title": "Gone first"}, headers=headers)).json()["id"]
            async with app.state.db.session() as session:
                mat_gone = Material(
                    id=str(uuid4()), project_id=p_gone, title="GoneMat",
                    source_path="synthetic", snapshot_path="synthetic", manifest={}, analysis={},
                )
                session.add(mat_gone)
                await session.commit()
                mat_gone_id = mat_gone.id
            assert (await client.delete(f"/api/v1/projects/{p_gone}", headers=headers)).status_code == 204
            late_assoc = await client.post(
                f"/api/v1/materials/{mat_gone_id}/associations",
                json={"project_id": p_dst},
                headers=headers,
            )
            assert late_assoc.status_code == 404

            # 3) delete_project coordinates via MemoryLease: fails 409 while lease is held, succeeds once released.
            p_lease = (await client.post("/api/v1/projects", json={"title": "Lease check"}, headers=headers)).json()["id"]
            monkeypatch.setattr(memory_service, "MEMORY_EGRESS_WAIT_SECONDS", 0.15)
            async with MemoryLease(app.state.db.engine):
                contended = await client.delete(f"/api/v1/projects/{p_lease}", headers=headers)
                assert contended.status_code == 409
                assert contended.json()["error"]["code"] == "MEMORY_COORDINATION_BUSY"
            ok_del = await client.delete(f"/api/v1/projects/{p_lease}", headers=headers)
            assert ok_del.status_code == 204


async def test_handle_coding_close_error_preserves_committed_awaiting_review(tmp_path, monkeypatch):
    """Real handle_coding path: if CodexClient.close() raises after awaiting_review is committed,
    Worker.execute() preserves awaiting_review, Task(waiting_review), and all review artifacts.
    """
    from src.materials.service import snapshot

    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'coding_close.db').as_posix()}")
    await db.create_tables()
    try:
        source = tmp_path / "src-proj"
        source.mkdir()
        (source / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
        snap_dir = tmp_path / "snap"
        manifest, analysis = snapshot(source, snap_dir)

        async with db.session() as session:
            _user, workspace = await ensure_identity(session)
            project = Project(workspace_id=workspace.id, title="Coding close")
            session.add(project)
            await session.flush()
            space = Space(project_id=project.id, name="Work", preset="work", capabilities=["work", "reading"])
            session.add(space)
            await session.flush()
            material = Material(
                project_id=project.id,
                title="Repo",
                source_path=str(source),
                snapshot_path=str(snap_dir),
                manifest=manifest,
                analysis=analysis,
            )
            session.add(material)
            await session.flush()
            proposal = Proposal(
                project_id=project.id,
                space_id=space.id,
                material_id=material.id,
                title="Prop",
                goal="Update VALUE",
                background="bg",
                hypothesis="hyp",
                method="method",
                risks="low",
                acceptance_criteria="VALUE == 2",
                status="confirmed",
            )
            session.add(proposal)
            await session.flush()
            task = Task(
                project_id=project.id,
                space_id=space.id,
                proposal_id=proposal.id,
                workspace_id=workspace.id,
                creation_kind="proposal",
                origin="proposal",
                title="Update VALUE",
                instructions="Change VALUE to 2",
                acceptance_criteria="VALUE == 2",
                status="planned",
            )
            session.add(task)
            await session.flush()
            run = await create_run(session, project.id, "coding", {}, task_id=task.id, permission_level=1)
            await session.commit()
            run_id, task_id = run.id, task.id

        async def fake_require_sandbox(*_args, **_kwargs):
            return {"ready": True}

        class FakeCodexClient:
            def __init__(self, _control_dir, *, workspace, **_kwargs):
                self.workspace = workspace
                self.permission_profile = {}
                self.events: asyncio.Queue = asyncio.Queue()

            async def start(self):
                pass

            async def call(self, method, _params=None, **_kwargs):
                if method == "thread/start":
                    return {"thread": {"id": "thread-1"}}
                if method == "turn/start":
                    (self.workspace / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
                    await self.events.put({"method": "item/agentMessage/delta", "params": {"delta": "Updated VALUE to 2."}})
                    await self.events.put({"method": "turn/completed", "params": {"turn": {"id": "turn-1", "status": "completed"}}})
                    return {"turn": {"id": "turn-1"}}
                return {}

            async def close(self):
                raise RuntimeError("synthetic codex close failure")

        monkeypatch.setattr(runtime_handlers, "require_sandbox", fake_require_sandbox)
        monkeypatch.setattr(runtime_handlers, "CodexClient", FakeCodexClient)

        worker = Worker(db, data_dir=tmp_path)
        assert await worker.claim() == run_id
        await asyncio.wait_for(worker.execute(run_id), timeout=10)

        async with db.session() as session:
            persisted = await session.get(ExecutionRun, run_id)
            task = await session.get(Task, task_id)
            artifacts = list(await session.scalars(select(Artifact).where(Artifact.source_run_id == run_id)))
            events = list(await session.scalars(
                select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)
            ))
            assert persisted.status == "awaiting_review"
            assert persisted.error is None
            assert persisted.result["changed_files"] == ["app.py"]
            assert task.status == "waiting_review"
            assert {a.kind for a in artifacts} == {"diff", "candidate_manifest", "test_report", "summary"}
            assert [e.type for e in events if e.type in {"awaiting_review", "failed", "cancelled", "interrupted"}] == [
                "awaiting_review"
            ]
    finally:
        await db.close()


async def test_domain_write_routes_emit_physical_begin_immediate_before_first_read(tmp_path):
    """Domain write endpoints that acquire lock_project or mutate versioned state must emit
    physical BEGIN IMMEDIATE before their first SELECT under WAL.
    """
    app = await _real_app_client(tmp_path)
    async with app.router.lifespan_context(app):
        headers = {CONTROL_HEADER: app.state.control_capability}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/projects", json={"title": "Trace all writes"}, headers=headers)
            assert created.status_code == 201, created.text
            project_id = created.json()["id"]
            overview = (await client.get(f"/api/v1/projects/{project_id}/overview", headers=headers)).json()
            learning_space = next(s for s in overview["spaces"] if "learning" in s["capabilities"])
            work_space = next(s for s in overview["spaces"] if "work" in s["capabilities"])
            graph = (await client.get(f"/api/v1/spaces/{learning_space['id']}/graph", headers=headers)).json()["graph"]

            traced: list[str] = []

            @event.listens_for(app.state.db.engine.sync_engine, "before_cursor_execute")
            def _trace(_conn, _cursor, statement, _parameters, _context, _executemany):
                sql = " ".join(statement.strip().split())
                if sql:
                    traced.append(sql)

            def _assert_immediate(label: str):
                assert traced and traced[0].upper() == "BEGIN IMMEDIATE", f"{label} SQL trace started with: {traced[:5]}"

            try:
                # 4A: manual graph candidate + decision + mastery + planning lifecycle
                traced.clear()
                cand_res = await client.post(
                    f"/api/v1/graphs/{graph['id']}/versions",
                    json={
                        "base_version_id": None,
                        "nodes": [{"client_key": "n1", "node_id": None, "title": "N1", "objective": "Obj1", "knowledge_points": ["k1"]}],
                        "edges": [],
                    },
                    headers=headers,
                )
                assert cand_res.status_code == 201, cand_res.text
                _assert_immediate("submit_graph_candidate")
                version = cand_res.json()
                node = version["nodes"][0]

                traced.clear()
                dec_res = await client.post(
                    f"/api/v1/graph-versions/{version['id']}/decision",
                    json={"decision": "confirm", "expected_active_version_id": None},
                    headers=headers,
                )
                assert dec_res.status_code == 200, dec_res.text
                _assert_immediate("decide_graph")

                traced.clear()
                mastery_res = await client.patch(
                    f"/api/v1/nodes/{node['node_id']}/mastery",
                    json={"node_revision_id": node["node_revision_id"], "level": "learning", "notes": "note", "expected_revision": 0},
                    headers=headers,
                )
                assert mastery_res.status_code == 200, mastery_res.text
                _assert_immediate("report_mastery")

                traced.clear()
                plan_start = await client.post(
                    f"/api/v1/graphs/{graph['id']}/planning",
                    json={"expected_revision": 0, "request_id": "trace-plan-start"},
                    headers=headers,
                )
                assert plan_start.status_code == 200, plan_start.text
                _assert_immediate("start_planning")

                traced.clear()
                plan_cand = await client.post(
                    f"/api/v1/graphs/{graph['id']}/planning/candidates",
                    json={
                        "expected_revision": 1,
                        "request_id": "trace-plan-cand",
                        "goal": "Revised goal",
                        "nodes": [{"client_key": node["node_id"], "node_id": node["node_id"], "title": "N1+", "objective": "Obj1+", "knowledge_points": ["k1"]}],
                        "edges": [],
                    },
                    headers=headers,
                )
                assert plan_cand.status_code == 201, plan_cand.text
                _assert_immediate("save_candidate")
                plan_cand_id = plan_cand.json()["candidate"]["id"]

                traced.clear()
                plan_dec = await client.post(
                    f"/api/v1/graphs/{graph['id']}/planning/decision",
                    json={
                        "decision": "confirm",
                        "expected_revision": 2,
                        "candidate_version_id": plan_cand_id,
                        "expected_active_version_id": version["id"],
                    },
                    headers=headers,
                )
                assert plan_dec.status_code == 200, plan_dec.text
                _assert_immediate("decide_candidate")
                active_ver = plan_dec.json()["active_version"]
                active_node = active_ver["nodes"][0]

                # 4B: learning activity + resume
                traced.clear()
                act_res = await client.post(
                    f"/api/v1/spaces/{learning_space['id']}/learning-activities/sessions",
                    json={
                        "target": {
                            "kind": "node",
                            "graph_version_id": active_ver["id"],
                            "node_id": active_node["node_id"],
                            "node_revision_id": active_node["node_revision_id"],
                        },
                        "mode": "reuse_or_start",
                        "expected_activity_revision": 0,
                        "request_id": "trace-act-1",
                    },
                    headers=headers,
                )
                assert act_res.status_code == 200, act_res.text
                _assert_immediate("choose_activity_session")

                traced.clear()
                resume_res = await client.put(
                    f"/api/v1/spaces/{learning_space['id']}/learning-resume",
                    json={
                        "target": {
                            "kind": "node",
                            "graph_version_id": active_ver["id"],
                            "node_id": active_node["node_id"],
                            "node_revision_id": active_node["node_revision_id"],
                        },
                        "event": "open",
                        "expected_revision": 1,
                        "request_id": "trace-resume-1",
                    },
                    headers=headers,
                )
                assert resume_res.status_code == 200, resume_res.text
                _assert_immediate("put_resume")

                # 4C: proposals + sessions
                traced.clear()
                prop_res = await client.post(
                    f"/api/v1/projects/{project_id}/proposals",
                    json={
                        "space_id": work_space["id"],
                        "title": "Prop",
                        "goal": "Goal",
                        "acceptance_criteria": "Done",
                    },
                    headers=headers,
                )
                assert prop_res.status_code == 201, prop_res.text
                _assert_immediate("create_proposal")
                proposal_id = prop_res.json()["id"]

                traced.clear()
                patch_prop = await client.patch(
                    f"/api/v1/proposals/{proposal_id}",
                    json={"title": "Prop updated", "expected_version": 1},
                    headers=headers,
                )
                assert patch_prop.status_code == 200, patch_prop.text
                _assert_immediate("patch_proposal")

                traced.clear()
                dec_prop = await client.post(
                    f"/api/v1/proposals/{proposal_id}/decision",
                    json={"decision": "confirm", "expected_version": 2, "delivery_space_id": work_space["id"]},
                    headers=headers,
                )
                assert dec_prop.status_code == 200, dec_prop.text
                _assert_immediate("decide_proposal")

                traced.clear()
                sess_res = await client.post(
                    f"/api/v1/spaces/{work_space['id']}/sessions",
                    json={"title": "Work session"},
                    headers=headers,
                )
                assert sess_res.status_code == 201, sess_res.text
                _assert_immediate("create_session")
                sess = sess_res.json()["session"]

                traced.clear()
                patch_sess = await client.patch(
                    f"/api/v1/sessions/{sess['id']}",
                    json={"title": "Work session 2", "expected_revision": sess["revision"]},
                    headers=headers,
                )
                assert patch_sess.status_code == 200, patch_sess.text
                _assert_immediate("patch_session")

                traced.clear()
                draft_res = await client.put(
                    f"/api/v1/sessions/{sess['id']}/drafts/message_composer/default",
                    json={"content": "hello", "expected_revision": 0},
                    headers=headers,
                )
                assert draft_res.status_code == 200, draft_res.text
                _assert_immediate("put_draft")

                # 4D: practices + navigator
                traced.clear()
                nav_res = await client.post(
                    f"/api/v1/projects/{project_id}/navigator",
                    json={"space_id": learning_space["id"], "request_id": "trace-nav-1"},
                    headers=headers,
                )
                assert nav_res.status_code == 201, nav_res.text
                _assert_immediate("request_recommendations")

                traced.clear()
                prac_res = await client.post(
                    f"/api/v1/spaces/{learning_space['id']}/practices",
                    json={
                        "type": "quiz",
                        "title": "Choice check",
                        "instructions": "Explain vectors.",
                        "node_id": active_node["node_id"],
                        "node_revision_id": active_node["node_revision_id"],
                        "interaction_config": {
                            "schema_version": 1,
                            "definition": {
                                "steps": [
                                    {
                                        "id": "s1",
                                        "kind": "choice_prediction",
                                        "prompt": "Why?",
                                        "choices": [{"id": "c1", "label": "Because"}],
                                    }
                                ],
                                "files": [],
                            },
                            "grading": {"s1": {"answer": "c1"}},
                        },
                    },
                    headers=headers,
                )
                assert prac_res.status_code == 201, prac_res.text
                _assert_immediate("create_practice")
                practice_id = prac_res.json()["id"]

                traced.clear()
                ws_res = await client.put(
                    f"/api/v1/practices/{practice_id}/workspace",
                    json={
                        "expected_revision": 0,
                        "state": {"active_step_id": "s1", "responses": {"s1": "c1"}, "files": {}},
                    },
                    headers=headers,
                )
                assert ws_res.status_code == 200, ws_res.text
                _assert_immediate("put_workspace")

                traced.clear()
                chk_res = await client.post(
                    f"/api/v1/practices/{practice_id}/interaction/check",
                    json={
                        "step_id": "s1",
                        "response": "c1",
                        "expected_revision": 1,
                        "request_id": "trace-chk-1",
                    },
                    headers=headers,
                )
                assert chk_res.status_code == 200, chk_res.text
                _assert_immediate("check_step")

                traced.clear()
                att_res = await client.post(
                    f"/api/v1/practices/{practice_id}/attempts",
                    json={"mode": "ai_review", "submission": {"text": "my answer"}, "request_id": "trace-att-1"},
                    headers=headers,
                )
                assert att_res.status_code == 201, att_res.text
                _assert_immediate("create_attempt_ai_review")
            finally:
                event.remove(app.state.db.engine.sync_engine, "before_cursor_execute", _trace)


