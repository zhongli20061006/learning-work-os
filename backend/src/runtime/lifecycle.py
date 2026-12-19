"""Private launch-instance protocol, separate from browser and Run credentials."""

import json
import os
import re
from pathlib import Path

from sqlalchemy import select

from src.errors import AppError
from src.models import ExecutionRun
from src.runtime.processes import process_alive
from src.runtime.queue import add_event, cancel_run, finish_run_related

PENDING = ("queued", "running", "awaiting_approval")


def launch_id():
    value = os.environ.get("LEARNING_OS_LAUNCH_ID", "")
    return value if re.fullmatch(r"[a-f0-9]{32}", value) else None


def control_dir(configuration):
    return configuration.data_dir / "control" / "launcher"


def marker(configuration, kind, identifier=None):
    identifier = identifier or launch_id()
    if not identifier or not re.fullmatch(r"[a-f0-9]{32}", identifier):
        return None
    if kind not in {"closing", "stop-worker", "stop-api"}:
        raise ValueError("Invalid lifecycle marker")
    return control_dir(configuration) / f"{identifier}.{kind}"


def signalled(configuration, kind="closing"):
    path = marker(configuration, kind)
    return path is not None and path.is_file()


def signal(configuration, kind, identifier=None):
    path = marker(configuration, kind, identifier)
    if path is None:
        raise RuntimeError("Missing private launch instance")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return
    os.close(fd)


def read_instance(configuration, *, api=False):
    try:
        record = json.loads((control_dir(configuration) / "instance.json").read_text(encoding="utf-8"))
        if (not re.fullmatch(r"[a-f0-9]{32}", record["id"])
                or Path(record["data_dir"]).resolve() != configuration.data_dir.resolve()
                or record["port"] != configuration.port
                or not process_alive(record["supervisor"])):
            return None
        if api and (record["id"] != launch_id() or record["api"]["pid"] != os.getpid()):
            return None
        if not process_alive(record["api"]):
            return None
        return record
    except (OSError, KeyError, ValueError, TypeError):
        return None


async def lifecycle_status(db, configuration):
    record = read_instance(configuration, api=True)
    async with db.session() as session:
        runs = list(await session.scalars(select(ExecutionRun.id).where(ExecutionRun.status.in_(PENDING))))
    result = {"managed": record is not None, "closing": signalled(configuration), "pending_runs": len(runs)}
    if record:
        result["instance_id"] = record["id"]
    return result


async def cancel_pending(db, *, final=False):
    async with db.session() as session:
        runs = list(await session.scalars(select(ExecutionRun).where(ExecutionRun.status.in_(PENDING))))
        for run in runs:
            if not run.cancel_requested:
                await cancel_run(session, run.id)
            if final and run.status in ("running", "awaiting_approval"):
                run.status = "cancelled"
                run.worker_id = None
                await finish_run_related(session, run, "cancelled")
                await add_event(session, run.id, "cancelled", {"reason": "application_exit"})
        await session.commit()


async def request_shutdown(db, configuration):
    if read_instance(configuration, api=True) is None:
        raise AppError("LAUNCHER_REQUIRED", "当前服务没有受控启动器，请使用桌面启动脚本重新启动。", 409)
    signal(configuration, "closing")  # admission closes before durable cancellation
    await cancel_pending(db)
    signal(configuration, "stop-worker")  # only after the transaction is committed
    return {"status": "stopping"}
