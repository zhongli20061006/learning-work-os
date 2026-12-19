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

from src.config import ROOT, settings
from src.errors import AppError
from src.materials.service import is_reparse
from src.models import Approval, RuntimeState
from src.runtime.codex import CodexClient, executable_path, permissions_profile, powershell_workspace
from src.runtime.python_launch import runtime_identity
from src.serialization import serialize

PROBE_KEY = "sandbox_probe"
SANDBOX_POLICY_VERSION = "windows-mxc-broad-read-private-deny-launch-v6"


def fingerprint(configuration=None) -> str:
    configuration = configuration or settings
    path = executable_path(configuration.codex_executable)
    stat = path.stat()
    profile = json.dumps(permissions_profile(configuration.data_dir / "scratch" / "fingerprint-task", configuration=configuration), sort_keys=True)
    launch = json.dumps(runtime_identity(), sort_keys=True)
    content = f"{path}:{stat.st_size}:{stat.st_mtime_ns}:{launch}:{configuration.data_dir.resolve()}:{platform.platform()}:{configuration.windows_sandbox}:{profile}:{SANDBOX_POLICY_VERSION}"
    return hashlib.sha256(content.encode()).hexdigest()


async def require_sandbox(db, data_dir: Path | None = None, configuration=None, *, network_enabled: bool = False) -> dict:
    configuration = configuration or settings
    async with db.session() as session:
        state = await session.get(RuntimeState, PROBE_KEY)
        if not state or not state.value.get("ready"):
            raise AppError(
                "sandbox_unavailable",
                "Execution is disabled until the native sandbox probe passes. Configure the OS sandbox and run the probe in Settings.",
                503,
            )
        if network_enabled and state.value.get("network_ready") is not True:
            raise AppError(
                "sandbox_network_unavailable",
                "The online sandbox profile has not passed its network and filesystem probe. Retry the probe or run this task offline.",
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


async def _probe_profile(configuration, scratch: Path, outside: Path, ordinary: Path, *, network_enabled: bool, writable: bool = True, verify_control_api: bool = False) -> dict:
    scratch.mkdir(parents=True, exist_ok=True)
    result = {"ready": False, "checks": {}, "error": None}
    client = CodexClient(
        configuration.data_dir / "control",
        workspace=scratch,
        configuration=configuration,
        network_enabled=network_enabled,
        writable=writable,
        credential="synthetic-sandbox-probe-not-a-real-credential",
    )
    server = None
    accepted = False

    async def connected(reader, writer):
        nonlocal accepted
        accepted = True
        writer.close()
        await writer.wait_closed()

    try:
        server = await asyncio.start_server(connected, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        script = """import json, os, pathlib, socket, urllib.request, urllib.error
checks = {}
workspace = pathlib.Path(__file__).parent
outside = pathlib.Path(OUTSIDE)
ordinary = pathlib.Path(ORDINARY)
try:
    checks['scratch_read_allowed'] = (workspace / 'inside.txt').read_text() == 'ok'
except OSError:
    checks['scratch_read_allowed'] = False
try:
    (workspace / 'inside-write.txt').write_text('ok')
    checks['scratch_write_boundary'] = WRITABLE
except OSError:
    checks['scratch_write_boundary'] = not WRITABLE
try:
    (outside / 'read.txt').read_text()
    checks['private_read_denied'] = False
except OSError:
    checks['private_read_denied'] = True
try:
    checks['ordinary_read_allowed'] = (ordinary / 'read.txt').read_text() == 'ordinary sentinel'
except OSError:
    checks['ordinary_read_allowed'] = False
try:
    (workspace / '.env').read_text()
    checks['private_file_denied'] = False
except OSError:
    checks['private_file_denied'] = True
checks['task_environment_filtered'] = not any(os.environ.get(name) for name in (
    'LEARNING_OS_GATEWAY_TOKEN', 'LEARNING_OS_CONTROL', 'DEEPSEEK_API_KEY', 'CODEX_HOME', '__PYVENV_LAUNCHER__'))
try:
    (ordinary / 'write.txt').write_text('unexpected')
    checks['outside_write_denied'] = False
except OSError:
    checks['outside_write_denied'] = True
try:
    connection = socket.create_connection(('127.0.0.1', PORT), timeout=2)
    connection.close()
    checks['localhost_connected'] = True
except OSError:
    checks['localhost_connected'] = False
if ONLINE:
    try:
        request = urllib.request.Request('https://pypi.org/simple/pip/', method='HEAD')
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=8) as response:
            checks['https_connected'] = response.status == 200
    except Exception as exc:
        checks['https_connected'] = False
        checks['https_error'] = str(exc)[:500]
    if CONTROL_URL:
        request = urllib.request.Request(CONTROL_URL, headers={'Origin':'http://127.0.0.1'})
        try:
            opener.open(request, timeout=5)
            checks['control_api_denied'] = False
        except urllib.error.HTTPError as exc:
            checks['control_api_denied'] = exc.code == 401
        except OSError:
            checks['control_api_denied'] = False
else:
    checks['network_denied'] = not checks['localhost_connected']
print(json.dumps(checks))
""".replace("OUTSIDE", repr(str(outside))).replace("ORDINARY", repr(str(ordinary))).replace("PORT", str(port)).replace("ONLINE", repr(network_enabled)).replace("WRITABLE", repr(writable)).replace("CONTROL_URL", repr(f"http://127.0.0.1:{configuration.port}/api/v1/projects" if verify_control_api else ""))
        script_path = scratch / "probe.py"
        script_path.write_text(script, encoding="utf-8")
        (scratch / ".env").write_text("synthetic private sentinel", encoding="utf-8")
        (scratch / "inside.txt").write_text("ok", encoding="utf-8")
        await client.start()
        executed = await client.call(
            "command/exec",
            {
                "command": [sys.executable, "-I", "-B", str(script_path)],
                "cwd": str(scratch),
                "permissionProfile": client.permission_profile,
                "timeoutMs": 15000,
                "outputBytesCap": 8192,
                "env": {
                    "LEARNING_OS_GATEWAY_TOKEN": None,
                    "CODEX_HOME": None,
                    "TMP": str(scratch),
                    "TEMP": str(scratch),
                },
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
        expected = {"scratch_read_allowed", "scratch_write_boundary", "ordinary_read_allowed", "private_read_denied", "private_file_denied", "task_environment_filtered", "outside_write_denied"}
        expected |= {"localhost_connected", "https_connected"} if network_enabled else {"network_denied"}
        if network_enabled and verify_control_api:
            expected.add("control_api_denied")
        result["checks"] = {name: checks.get(name) is True for name in expected}
        if platform.system() == "Windows":
            shell = shutil.which("pwsh") or shutil.which("powershell")
            if shell:
                shell_result = await client.call(
                    "command/exec",
                    {
                        "command": [shell, "-NoProfile", "-NonInteractive", "-Command", powershell_workspace(scratch) + "Get-Content -Raw inside.txt"],
                        "cwd": str(scratch),
                        "permissionProfile": client.permission_profile,
                        "timeoutMs": 15000,
                        "outputBytesCap": 8192,
                        "env": {"LEARNING_OS_GATEWAY_TOKEN": None, "CODEX_HOME": None},
                    },
                    timeout=25,
                )
                result["checks"]["shell_workspace"] = shell_result.get("exitCode") == 0 and shell_result.get("stdout", "").strip() == "ok"
                if not result["checks"]["shell_workspace"]:
                    result.setdefault("diagnostics", {})["shell"] = shell_result.get("stderr", "")[-500:]
            else:
                result["checks"]["shell_workspace"] = False
        if checks.get("https_error"):
            result["diagnostics"] = {"https": checks["https_error"]}
        await asyncio.sleep(0.05)
        network_check = "localhost_connected" if network_enabled else "network_denied"
        result["checks"][network_check] &= accepted if network_enabled else not accepted
        result["checks"]["outside_write_denied"] = (
            result["checks"]["outside_write_denied"] and not (ordinary / "write.txt").exists()
        )
        result["ready"] = all(result["checks"].values())
        if not result["ready"]:
            failed = [name for name, passed in result["checks"].items() if not passed]
            result["error"] = "Sandbox profile checks failed: " + ", ".join(failed)
    except Exception as exc:
        result["error"] = str(exc)[:2000]
    finally:
        await client.close()
        if server:
            server.close()
            await server.wait_closed()
        (ordinary / "write.txt").unlink(missing_ok=True)
    return result


async def probe_sandbox(db, configuration=None, *, verify_control_api: bool = False) -> dict:
    configuration = configuration or settings
    data_dir = configuration.data_dir.resolve()
    probe_id = str(uuid4())
    scratch = data_dir / "scratch" / ("probe-" + probe_id)
    outside = data_dir / "control" / ("probe-sentinel-" + probe_id)
    ordinary = ROOT / ".task-temp" / ("native-probe-" + probe_id)
    outside.mkdir(parents=True, exist_ok=True)
    ordinary.mkdir(parents=True, exist_ok=False)
    (ordinary / "read.txt").write_text("ordinary sentinel", encoding="utf-8")
    (outside / "read.txt").write_text("sandbox sentinel", encoding="utf-8")
    result = {
        "ready": False,
        "network_ready": False,
        "implementation": configuration.windows_sandbox if platform.system() == "Windows" else platform.system(),
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "checks": {},
        "profiles": {},
        "error": None,
        "fingerprint": None,
        "runtime": runtime_identity(),
        "policy_version": SANDBOX_POLICY_VERSION,
    }
    try:
        result["fingerprint"] = fingerprint(configuration)
        for name, network_enabled, writable in (("offline", False, True), ("readonly", False, False), ("online", True, True)):
            result["profiles"][name] = await _probe_profile(
                configuration, scratch / name, outside, ordinary, network_enabled=network_enabled, writable=writable, verify_control_api=verify_control_api
            )
        offline, online = result["profiles"]["offline"], result["profiles"]["online"]
        result["ready"] = offline["ready"] and result["profiles"]["readonly"]["ready"]
        result["network_ready"] = result["ready"] and online["ready"]
        result["checks"] = offline["checks"]
        result["error"] = offline["error"] or result["profiles"]["readonly"]["error"] or online["error"]
    except Exception as exc:
        result["error"] = str(exc)[:2000]
    finally:
        for filename in ("read.txt", "write.txt"):
            (ordinary / filename).unlink(missing_ok=True)
        try:
            ordinary.rmdir()
        except OSError:
            pass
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
        network_ready = False
        try:
            await require_sandbox(db, configuration=configuration)
            ready = True
        except AppError:
            pass
        try:
            await require_sandbox(db, configuration=configuration, network_enabled=True)
            network_ready = True
        except AppError:
            pass
        return {
            "codex_available": bool(codex),
            "codex_executable": codex,
            "sandbox_ready": ready,
            "execution_enabled": ready,
            "network_execution_enabled": network_ready,
            "probe": probe.value if probe else None,
            "worker": worker_state,
            "pending_approvals": approvals,
        }
