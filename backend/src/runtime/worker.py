"""Independent durable SQLite worker: python -m src.runtime.worker."""

import asyncio
import logging
import os
import signal
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import OperationalError

from src.config import settings
from src.database import DEFAULT_BUSY_TIMEOUT_MS, Database, write_transaction
from src.errors import AppError
from src.materials import parse_state
from src.models import (
    Approval,
    ExecutionRun,
    PracticeAttempt,
    RuntimeState,
    Task,
    utcnow,
)
from src.runtime.lifecycle import signalled
from src.runtime.processes import ServiceLock
from src.runtime.python_launch import runtime_identity
from src.runtime.queue import ACTIVE_WORKER_STATUSES, add_event, finish_run_related
from src.security import redact_text
from src.work.service import recover_application_journals

logger = logging.getLogger(__name__)

HEARTBEAT_INTERVAL_SECONDS = 3.0
HEARTBEAT_BUSY_TIMEOUT_MS = 2_000
HEARTBEAT_LOG_INTERVAL_SECONDS = 30.0


def _is_transient_sqlite_lock(exc: BaseException) -> bool:
    if not isinstance(exc, (OperationalError, sqlite3.OperationalError)):
        return False
    orig = getattr(exc, "orig", exc)
    code = getattr(orig, "sqlite_errorcode", None)
    if isinstance(code, int) and (code & 0xFF) in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
        return True
    message = str(orig).lower()
    return (
        "database is locked" in message
        or "database table is locked" in message
        or "sqlite_busy" in message
    )


class WorkerLock(ServiceLock):
    """OS-held worker singleton, sharing the launcher locking primitive."""

    def __init__(self, data_dir: Path):
        super().__init__(data_dir / "control" / "worker.lock")


class Worker:
    def __init__(self, db: Database, *, data_dir: Path | None = None, configuration=None, gateway=None):
        self.db = db
        self.settings = configuration or settings
        self.data_dir = data_dir or self.settings.data_dir
        self.id = str(uuid4())
        self.lock = WorkerLock(self.data_dir)
        self.stop = asyncio.Event()
        self.gateway = gateway
        self.active = None
        self.runtime_identity = runtime_identity()
        self.heartbeat_interval_seconds = HEARTBEAT_INTERVAL_SECONDS
        self.heartbeat_busy_timeout_ms = HEARTBEAT_BUSY_TIMEOUT_MS

    async def heartbeat(self, alive=True) -> None:
        now = datetime.now(timezone.utc).isoformat()
        value = {
            "id": self.id,
            "pid": os.getpid(),
            "alive": alive,
            "heartbeat": now,
            "active_run_id": self.active,
            "runtime": self.runtime_identity,
        }
        statement = (
            sqlite_insert(RuntimeState)
            .values(key="worker", value=value, updated_at=utcnow())
            .on_conflict_do_update(
                index_elements=[RuntimeState.key],
                set_={"value": value, "updated_at": utcnow()},
            )
        )
        timeout_ms = max(1, int(self.heartbeat_busy_timeout_ms))
        async with self.db.engine.connect() as conn:
            await conn.exec_driver_sql(f"PRAGMA busy_timeout = {timeout_ms}")
            try:
                await conn.exec_driver_sql("BEGIN IMMEDIATE")
                await conn.execute(statement)
                await conn.commit()
            except BaseException:
                await conn.rollback()
                raise
            finally:
                try:
                    await conn.exec_driver_sql(f"PRAGMA busy_timeout = {DEFAULT_BUSY_TIMEOUT_MS}")
                    if conn.in_transaction():
                        await conn.rollback()
                except Exception:
                    pass

    async def _heartbeat_loop(self):
        last_lock_log = -HEARTBEAT_LOG_INTERVAL_SECONDS
        suppressed_lock_errors = 0
        while not self.stop.is_set():
            if signalled(self.settings, "stop-worker"):
                self.stop.set()
                break
            try:
                await self.heartbeat()
            except Exception as exc:
                if _is_transient_sqlite_lock(exc):
                    now = monotonic()
                    if now - last_lock_log >= HEARTBEAT_LOG_INTERVAL_SECONDS:
                        logger.warning(
                            "Worker heartbeat deferred due to transient SQLite lock (%s, suppressed=%d)",
                            type(exc).__name__,
                            suppressed_lock_errors,
                        )
                        last_lock_log = now
                        suppressed_lock_errors = 0
                    else:
                        suppressed_lock_errors += 1
                else:
                    logger.error("Worker heartbeat failed with non-retryable error: %s", type(exc).__name__)
                    self.stop.set()
                    raise
            else:
                suppressed_lock_errors = 0
            try:
                await asyncio.wait_for(self.stop.wait(), self.heartbeat_interval_seconds)
            except asyncio.TimeoutError:
                pass

    async def recover(self) -> int:
        if self.lock.file is None:
            raise RuntimeError("Worker recovery requires the singleton worker lock.")
        async with self.db.session() as session:
            async with write_transaction(session):
                active = list(
                    await session.scalars(
                        select(ExecutionRun).where(ExecutionRun.status.in_(["running", "awaiting_approval"]))
                    )
                )
                for run in active:
                    run.status = "cancelled" if run.cancel_requested else "interrupted"
                    run.error = (
                        None
                        if run.cancel_requested
                        else "The previous worker stopped while this run was active. Side effects were not replayed."
                    )
                    await add_event(session, run.id, run.status, {"reason": "worker_restart"})
                    run.worker_id = None
                    if run.task_id:
                        task = await session.get(Task, run.task_id)
                        if task:
                            task.status = "planned"
                    for approval in await session.scalars(
                        select(Approval).where(Approval.run_id == run.id, Approval.status == "pending")
                    ):
                        approval.status = "expired"
                    attempt_id = run.input_data.get("attempt_id")
                    if attempt_id:
                        attempt = await session.get(PracticeAttempt, attempt_id)
                        if attempt:
                            attempt.status = "interrupted"
                    if run.kind == "material_parse":
                        # Only a Run that still owns the document stage may close it.
                        await parse_state.settle(
                            session, run, run.status,
                            reason=None if run.cancel_requested
                            else "Worker restarted during parse; unchanged current result was retained.",
                        )
                return len(active)

    async def recover_applications(self) -> int:
        recovered = await asyncio.to_thread(recover_application_journals, self.data_dir)
        if not recovered:
            return 0
        async with self.db.session() as session:
            changed = 0
            for item in recovered:
                run_id = item.get("run_id")
                if not run_id or item.get("state") not in {"rolled_back", "needs_review"}:
                    continue
                run = await session.get(ExecutionRun, run_id)
                if not run or run.status in {"succeeded", "failed", "cancelled", "interrupted"}:
                    continue
                if item["state"] == "needs_review":
                    run.status = "interrupted"
                    run.error = "Application recovery needs manual review before another source write."
                    await self._finish_related(session, run, "interrupted")
                    await add_event(session, run.id, "interrupted", {"reason": "application_recovery"})
                else:
                    await add_event(session, run.id, "application_rolled_back", {"reason": "worker_restart"})
                changed += 1
            await session.commit()
            return changed

    async def claim(self) -> str | None:
        async with self.db.session() as session:
            async with write_transaction(session):
                run = await session.scalar(
                    select(ExecutionRun)
                    .where(ExecutionRun.status == "queued", ExecutionRun.cancel_requested.is_(False))
                    .order_by(ExecutionRun.created_at, ExecutionRun.id)
                    .limit(1)
                )
                if run is None:
                    return None
                run.status = "running"
                run.worker_id = self.id
                if run.task_id:
                    task = await session.get(Task, run.task_id)
                    if task:
                        task.status = "running"
                await add_event(session, run.id, "running", {"worker_id": self.id})
                return run.id

    async def _settle_stopped_run(self, run_id: str, *, exc: Exception | None = None) -> None:
        """Finalize only a Run still owned by this Worker and still in an active status."""
        async with self.db.session() as session:
            async with write_transaction(session):
                run = await session.get(ExecutionRun, run_id, populate_existing=True)
                if (
                    run is None
                    or run.worker_id != self.id
                    or run.status not in ACTIVE_WORKER_STATUSES
                ):
                    return
                if exc is None:
                    is_cancelled = bool(run.cancel_requested)
                    run.status = "cancelled" if is_cancelled else "interrupted"
                    run.error = None if is_cancelled else "Worker stopped during execution."
                    payload = None
                else:
                    run.status = "failed"
                    run.error = redact_text(f"{type(exc).__name__}: {exc}")[:4000]
                    payload = {"error": run.error}
                run.worker_id = None
                await self._finish_related(session, run, run.status)
                await add_event(session, run.id, run.status, payload)

    async def execute(self, run_id: str) -> None:
        from src.runtime.handlers import handle_run

        async with self.db.session() as session:
            async with write_transaction(session):
                run = await session.get(ExecutionRun, run_id, populate_existing=True)
                if run is None:
                    return
                if run.worker_id is None and run.status in {"queued", "running"}:
                    # Direct test callers may invoke execute() without claim(); bind ownership cleanly.
                    run.status = "running"
                    run.worker_id = self.id
                elif run.worker_id != self.id or run.status not in ACTIVE_WORKER_STATUSES:
                    return

        self.active = run_id
        operation = asyncio.create_task(handle_run(self, run_id))
        try:
            while not operation.done():
                async with self.db.session() as session:
                    run = await session.get(ExecutionRun, run_id)
                    cancelled = run is None or run.cancel_requested
                if cancelled or self.stop.is_set():
                    operation.cancel()
                    break
                await asyncio.sleep(0.2)
            try:
                await operation
            except asyncio.CancelledError:
                await self._settle_stopped_run(run_id, exc=None)
            except Exception as exc:
                await self._settle_stopped_run(run_id, exc=exc)
                logger.warning("Run %s failed: %s", run_id, type(exc).__name__)
        finally:
            if not operation.done():
                operation.cancel()
            self.active = None

    async def _finish_related(self, session, run, status):
        await finish_run_related(session, run, status)

    async def run(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.lock.acquire()
        heartbeat_task = None
        main_error: BaseException | None = None
        try:
            await self.recover_applications()
            await self.recover()
            heartbeat_task = asyncio.create_task(self._heartbeat_loop())
            next_index_refresh = 0.0
            while not self.stop.is_set():
                if heartbeat_task.done():
                    self.stop.set()
                    break
                if signalled(self.settings, "stop-worker"):
                    self.stop.set()
                    break
                run_id = await self.claim()
                if run_id:
                    await self.execute(run_id)
                else:
                    if monotonic() >= next_index_refresh:
                        from src.memory.retrieval import rebuild_index

                        await rebuild_index(self.db, self.data_dir, stop=self.stop)
                        next_index_refresh = monotonic() + 30
                    try:
                        await asyncio.wait_for(self.stop.wait(), 0.5)
                    except asyncio.TimeoutError:
                        pass
        except BaseException as exc:
            main_error = exc
            raise
        finally:
            self.stop.set()
            shutdown_error: BaseException | None = None
            try:
                if heartbeat_task:
                    try:
                        await heartbeat_task
                    except BaseException as exc:
                        shutdown_error = exc
                try:
                    await self.heartbeat(alive=False)
                except Exception as exc:
                    logger.warning("Final worker heartbeat failed: %s", type(exc).__name__)
                    if shutdown_error is None:
                        shutdown_error = exc
            finally:
                self.lock.release()
            if shutdown_error is not None and main_error is None:
                raise shutdown_error


async def main():
    from src.database import migrate_database

    settings.data_dir.mkdir(parents=True, exist_ok=True)
    db = Database(settings.database_url)
    await asyncio.to_thread(migrate_database, settings.database_url)
    worker = Worker(db)
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, worker.stop.set)
        except (NotImplementedError, RuntimeError):
            signal.signal(sig, lambda *_: loop.call_soon_threadsafe(worker.stop.set))
    try:
        await worker.run()
    finally:
        await db.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(main())
    except (AppError, RuntimeError) as exc:
        raise SystemExit(str(exc))
