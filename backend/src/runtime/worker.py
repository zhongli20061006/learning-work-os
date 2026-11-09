"""Independent durable SQLite worker: python -m src.runtime.worker."""

import asyncio
import logging
import os
import signal
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
from uuid import uuid4

from sqlalchemy import select, text

from src.config import settings
from src.database import Database
from src.errors import AppError
from src.materials import parse_state
from src.models import (
    Approval,
    ExecutionRun,
    PracticeAttempt,
    RuntimeState,
    Task,
)
from src.runtime.lifecycle import signalled
from src.runtime.processes import ServiceLock
from src.runtime.python_launch import runtime_identity
from src.runtime.queue import add_event, finish_run_related
from src.security import redact_text
from src.work.service import recover_application_journals

logger = logging.getLogger(__name__)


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

    async def heartbeat(self, alive=True) -> None:
        async with self.db.session() as session:
            state = await session.get(RuntimeState, "worker")
            value = {
                "id": self.id,
                "pid": os.getpid(),
                "alive": alive,
                "heartbeat": datetime.now(timezone.utc).isoformat(),
                "active_run_id": self.active,
                "runtime": self.runtime_identity,
            }
            if state:
                state.value = value
            else:
                session.add(RuntimeState(key="worker", value=value))
            await session.commit()

    async def _heartbeat_loop(self):
        while not self.stop.is_set():
            if signalled(self.settings, "stop-worker"):
                self.stop.set()
                break
            await self.heartbeat()
            try:
                await asyncio.wait_for(self.stop.wait(), 3)
            except asyncio.TimeoutError:
                pass

    async def recover(self) -> int:
        if self.lock.file is None:
            raise RuntimeError("Worker recovery requires the singleton worker lock.")
        async with self.db.session() as session:
            await session.execute(text("BEGIN IMMEDIATE"))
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
            await session.commit()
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
            await session.execute(text("BEGIN IMMEDIATE"))
            run = await session.scalar(
                select(ExecutionRun)
                .where(ExecutionRun.status == "queued", ExecutionRun.cancel_requested.is_(False))
                .order_by(ExecutionRun.created_at, ExecutionRun.id)
                .limit(1)
            )
            if run is None:
                await session.commit()
                return None
            run.status = "running"
            run.worker_id = self.id
            if run.task_id:
                task = await session.get(Task, run.task_id)
                if task:
                    task.status = "running"
            await add_event(session, run.id, "running", {"worker_id": self.id})
            await session.commit()
            return run.id

    async def execute(self, run_id: str) -> None:
        from src.runtime.handlers import handle_run

        self.active = run_id
        operation = asyncio.create_task(handle_run(self, run_id))
        cancelled = False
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
                async with self.db.session() as session:
                    run = await session.get(ExecutionRun, run_id)
                    if run:
                        run.status = "cancelled" if cancelled else "interrupted"
                        run.error = None if cancelled else "Worker stopped during execution."
                        await self._finish_related(session, run, run.status)
                        await add_event(session, run.id, run.status)
                        await session.commit()
            except Exception as exc:
                async with self.db.session() as session:
                    run = await session.get(ExecutionRun, run_id)
                    if run:
                        run.status = "failed"
                        run.error = redact_text(f"{type(exc).__name__}: {exc}")[:4000]
                        await self._finish_related(session, run, "failed")
                        await add_event(session, run.id, "failed", {"error": run.error})
                        await session.commit()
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
        try:
            await self.recover_applications()
            await self.recover()
            heartbeat_task = asyncio.create_task(self._heartbeat_loop())
            next_index_refresh = 0.0
            while not self.stop.is_set():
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
        finally:
            self.stop.set()
            if heartbeat_task:
                await heartbeat_task
            await self.heartbeat(alive=False)
            self.lock.release()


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
