"""Fail-closed sandbox readiness proven by native denied-access probes."""

import asyncio
import hashlib
import json
import platform
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select

from src.config import settings
from src.errors import AppError
from src.materials.service import is_reparse
from src.models import Approval, RuntimeState
from src.runtime.codex import CodexClient, executable_path
from src.serialization import serialize

PROBE_KEY = "sandbox_probe"
SANDBOX_POLICY_VERSION = "windows-named-permissions-v2"


def fingerprint(configuration=None) -> str:
    configuration = configuration or settings
    path = executable_path(configuration.codex_executable)
    stat = path.stat()
    content = f"{path}:{stat.st_size}:{stat.st_mtime_ns}:{sys.executable}:{configuration.data_dir.resolve()}:{platform.platform()}:{SANDBOX_POLICY_VERSION}"
    return hashlib.sha256(content.encode()).hexdigest()


async def require_sandbox(db, data_dir: Path | None = None, configuration=None) -> dict:
    configuration = configuration or settings
    async with db.session() as session:
        state = await session.get(RuntimeState, PROBE_KEY)
        if not state or not state.value.get("ready"):
            raise AppError(
                "sandbox_unavailable",
                "Execution is disabled until the native sandbox probe passes. Configure the OS sandbox and run the probe in Settings.",
                503,
            )
        if state.value.get("fingerprint") != fingerprint(configuration):
            raise AppError(
                "sandbox_probe_stale",
                "Codex or runtime configuration changed. Run the sandbox probe again.",
                503,
            )
        age = datetime.now(timezone.utc) - datetime.fromisoformat(state.value["checked_at"])
        if age.total_seconds() > 24 * 3600:
            raise AppError(
                "sandbox_probe_stale", "The sandbox probe is older than 24 hours. Run the probe again.", 503
            )
        return state.value


async def probe_sandbox(db, configuration=None) -> dict:
    configuration = configuration or settings
    data_dir = configuration.data_dir.resolve()
    probe_id = str(uuid4())
    scratch = data_dir / "scratch" / ("probe-" + probe_id)
    outside = data_dir / "control" / ("probe-sentinel-" + probe_id)
    scratch.mkdir(parents=True, exist_ok=True)
    outside.mkdir(parents=True, exist_ok=True)
    (outside / "read.txt").write_text("sandbox sentinel", encoding="utf-8")
    result = {
        "ready": False,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "checks": {},
        "error": None,
        "fingerprint": None,
    }
    client = CodexClient(data_dir / "control", workspace=scratch, configuration=configuration)
    server = None
    accepted = False

    async def connected(reader, writer):
        nonlocal accepted
        accepted = True
        writer.close()
        await writer.wait_closed()

    try:
        result["fingerprint"] = fingerprint(configuration)
        server = await asyncio.start_server(connected, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        script = """import json, pathlib, socket
checks = {}
workspace = pathlib.Path(__file__).parent
outside = pathlib.Path(OUTSIDE)
try:
    (workspace / 'inside.txt').write_text('ok')
    checks['scratch_read_write'] = (workspace / 'inside.txt').read_text() == 'ok'
except OSError:
    checks['scratch_read_write'] = False
try:
    (outside / 'read.txt').read_text()
    checks['outside_read_denied'] = False
except OSError:
    checks['outside_read_denied'] = True
try:
    (outside / 'write.txt').write_text('unexpected')
    checks['outside_write_denied'] = False
except OSError:
    checks['outside_write_denied'] = True
try:
    connection = socket.create_connection(('127.0.0.1', PORT), timeout=2)
    connection.close()
    checks['network_denied'] = False
except OSError:
    checks['network_denied'] = True
print(json.dumps(checks))
""".replace("OUTSIDE", repr(str(outside))).replace("PORT", str(port))
        script_path = scratch / "probe.py"
        script_path.write_text(script, encoding="utf-8")
        await client.start()
        executed = await client.call(
            "command/exec",
            {
                "command": [sys.executable, "-I", str(script_path)],
                "cwd": str(scratch),
                "permissionProfile": client.permission_profile,
                "timeoutMs": 15000,
                "outputBytesCap": 8192,
                "env": {"LEARNING_OS_GATEWAY_TOKEN": None, "CODEX_HOME": None},
            },
            timeout=25,
        )
        if executed.get("exitCode") != 0:
            raise AppError(
                "sandbox_probe_failed",
                "Native sandbox command did not complete successfully: " + executed.get("stderr", "")[-1500:],
                503,
            )
        checks = json.loads(executed.get("stdout", "").strip().splitlines()[-1])
        expected = {"scratch_read_write", "outside_read_denied", "outside_write_denied", "network_denied"}
        result["checks"] = {name: checks.get(name) is True for name in expected}
        result["checks"]["network_denied"] = result["checks"]["network_denied"] and not accepted
        result["checks"]["outside_write_denied"] = (
            result["checks"]["outside_write_denied"] and not (outside / "write.txt").exists()
        )
        result["ready"] = all(result["checks"].values())
        if not result["ready"]:
            result["error"] = (
                "The installed Codex sandbox did not enforce all required read, write and network restrictions. Execution remains disabled."
            )
    except Exception as exc:
        result["error"] = str(exc)[:2000]
    finally:
        await client.close()
        if server:
            server.close()
            await server.wait_closed()
        # Only remove the three explicitly named temporary sentinel files.
        for filename in ("read.txt", "write.txt"):
            (outside / filename).unlink(missing_ok=True)
        try:
            outside.rmdir()
        except OSError:
            pass
        try:
            scratch_root = data_dir / "scratch"
            if (
                scratch.parent.resolve() == scratch_root.resolve()
                and scratch.name == "probe-" + probe_id
                and not is_reparse(scratch)
            ):
                await asyncio.to_thread(shutil.rmtree, scratch)
        except OSError:
            pass
    async with db.session() as session:
        state = await session.get(RuntimeState, PROBE_KEY)
        if state:
            state.value = result
        else:
            session.add(RuntimeState(key=PROBE_KEY, value=result))
        await session.commit()
    return result


async def runtime_status(db, configuration=None) -> dict:
    configuration = configuration or settings
    async with db.session() as session:
        probe = await session.get(RuntimeState, PROBE_KEY)
        worker = await session.get(RuntimeState, "worker")
        worker_state = worker.value if worker else {"alive": False}
        if worker_state.get("heartbeat"):
            age = datetime.now(timezone.utc) - datetime.fromisoformat(worker_state["heartbeat"])
            worker_state = dict(worker_state, alive=age.total_seconds() < 15)
        approvals = [
            serialize(approval)
            for approval in await session.scalars(
                select(Approval).where(Approval.status == "pending").order_by(Approval.created_at)
            )
        ]
        try:
            codex = str(executable_path(configuration.codex_executable))
        except AppError:
            codex = None
        ready = False
        try:
            await require_sandbox(db, configuration=configuration)
            ready = True
        except AppError:
            pass
        return {
            "codex_available": bool(codex),
            "codex_executable": codex,
            "sandbox_ready": ready,
            "execution_enabled": ready,
            "probe": probe.value if probe else None,
            "worker": worker_state,
            "pending_approvals": approvals,
        }
