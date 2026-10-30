"""Native newline-delimited JSON-RPC app-server client. No unsandboxed exec path."""

import asyncio
import json
import os
import shutil
import sys
from pathlib import Path
from uuid import uuid4

from src.config import ROOT, settings
from src.errors import AppError
from src.runtime.python_launch import service_python


def executable_path(configured: str | None = None) -> Path:
    configured = configured or settings.codex_executable
    found = shutil.which(configured)
    if found:
        return Path(found).resolve()
    path = Path(configured)
    if path.is_file():
        return path.resolve()
    candidates = sorted(
        (Path(os.environ.get("LOCALAPPDATA", "")) / "OpenAI" / "Codex" / "bin").glob("*/codex.exe"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if candidates:
        return candidates[0].resolve()
    raise AppError("codex_unavailable", "Install Codex CLI or set LEARNING_OS_CODEX_EXECUTABLE.", 503)


def shell_environment(source: dict[str, str] | None = None) -> dict[str, str]:
    source = source or os.environ
    allowed = {
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "WINDIR",
        "COMSPEC",
        "PROCESSOR_ARCHITECTURE",
        "NUMBER_OF_PROCESSORS",
        "LANG",
        "LC_ALL",
        "USERPROFILE",
        "LOCALAPPDATA",
        "APPDATA",
        "SYSTEMDRIVE",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "PROGRAMW6432",
        "PROGRAMDATA",
        "TEMP",
        "TMP",
    }
    return {key: value for key, value in source.items() if key.upper() in allowed}


def permissions_profile(workspace: Path, *, writable: bool = True, network_enabled: bool = False, configuration=None) -> dict:
    configuration = configuration or settings
    workspace = workspace.resolve()
    data_dir = configuration.data_dir.resolve()
    private = {ROOT / "data", ROOT / "backend" / "data", data_dir, ROOT / ".env", ROOT / "backend" / ".env", Path.home() / ".codex"}
    if os.environ.get("CODEX_HOME"):
        private.add(Path(os.environ["CODEX_HOME"]))
    private = {path.resolve() for path in private}
    for path in private:
        if workspace == path or path.is_relative_to(workspace):
            raise AppError("unsafe_workspace", "Task workspace cannot reopen a private root.", 403)
        if workspace.is_relative_to(path):
            scratch = data_dir / "scratch"
            if not workspace.is_relative_to(scratch) or workspace == scratch:
                raise AppError("unsafe_workspace", "Task workspace must be a single scratch task, outside private control.", 403)
    roots = {
        ":root": "read",
        ":minimal": "read",
        str(Path(sys.base_prefix).resolve()): "read",
        str(Path(sys.prefix).resolve()): "read",
        str(Path(sys.executable).resolve().parent): "read",
    }
    if os.name == "nt":
        windir = Path(os.environ.get("SYSTEMROOT", "C:/Windows"))
        roots[str(windir / "System32")] = "read"
        roots[str(windir / "WinSxS")] = "read"
    # PowerShell 7 can live in Codex's runtime bundle outside System32.
    # Its executable and .NET assemblies are prerequisites, not user data.
    shell = shutil.which("pwsh")
    if shell:
        shell_root = Path(shell).resolve().parent
        if shell_root != Path(shell_root.anchor):
            roots[str(shell_root)] = "read"
    roots.update({str(path): "deny" for path in private})
    roots[str(workspace)] = "write" if writable else "read"
    roots[str(workspace / ".env")] = "deny"
    return {
        "filesystem": roots,
        "network": {"enabled": network_enabled, "allow_local_binding": network_enabled},
    }


def toml_value(value) -> str:
    if isinstance(value, dict):
        return "{" + ",".join(json.dumps(key) + "=" + toml_value(child) for key, child in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ",".join(toml_value(item) for item in value) + "]"
    return json.dumps(value)


def powershell_workspace(workspace: Path) -> str:
    # A drive rooted directly at the task avoids PowerShell enumerating hidden
    # ancestor directories while resolving the initial Windows working location.
    root = "'" + str(workspace.resolve()).replace("'", "''") + "'"
    return f"New-PSDrive -Name LOSTask -PSProvider FileSystem -Root {root} | Out-Null; Set-Location LOSTask:\\; "


class CodexClient:
    def __init__(
        self,
        control_dir: Path,
        *,
        credential: str = "",
        workspace: Path | None = None,
        writable: bool = True,
        network_enabled: bool = False,
        configuration=None,
    ):
        self.settings = configuration or settings
        self.control_dir = control_dir.resolve()
        self.credential = credential
        self.workspace = (workspace or self.control_dir / "empty-workspace").resolve()
        self.writable = writable
        self.network_enabled = network_enabled
        self.permission_profile = "learning_os"
        self.process = None
        self.pending: dict[str, asyncio.Future] = {}
        self.events = asyncio.Queue()
        self.reader = None
        self.stderr_reader = None
        self.diagnostics = ""

    async def start(self) -> None:
        if os.name == "nt":
            try:
                service_python()
            except RuntimeError as exc:
                raise AppError("python_launch_unverified", str(exc), 503) from exc
        self.control_dir.mkdir(parents=True, exist_ok=True)
        home = self.control_dir / "codex-home"
        home.mkdir(exist_ok=True)
        env = shell_environment()
        env["CODEX_HOME"] = str(home)
        if self.credential:
            env["LEARNING_OS_GATEWAY_TOKEN"] = self.credential
        overrides = {
            "model_provider": "learning_os",
            "model": self.settings.model,
            "model_providers.learning_os.name": "Learning OS Gateway",
            "model_providers.learning_os.base_url": self.settings.gateway_url,
            "model_providers.learning_os.wire_api": "responses",
            "model_providers.learning_os.env_key": "LEARNING_OS_GATEWAY_TOKEN",
            "model_providers.learning_os.requires_openai_auth": False,
            "shell_environment_policy.inherit": "none",
            "shell_environment_policy.exclude": ["*KEY*", "*TOKEN*", "*SECRET*", "CODEX_HOME"],
            "shell_environment_policy.set": shell_environment(),
            "permissions.learning_os": permissions_profile(
                self.workspace, writable=self.writable, network_enabled=self.network_enabled, configuration=self.settings
            ),
            "default_permissions": self.permission_profile,
            "approval_policy": "on-request",
            "allow_login_shell": False,
            "features.apps": False,
            "features.web_search": False,
            "web_search": "disabled",
            "features.multi_agent": False,
            "project_doc_max_bytes": 0,
        }
        if os.name == "nt":
            # Explicit selection fails closed if unavailable. MXC preserves strict
            # reads without provisioning Windows users or firewall rules.
            overrides["windows.sandbox"] = self.settings.windows_sandbox
        args = [str(executable_path(self.settings.codex_executable)), "app-server", "--listen", "stdio://"]
        for key, value in overrides.items():
            args.extend(["-c", key + "=" + toml_value(value)])
        flags = {"creationflags": 0x08000000} if os.name == "nt" else {}
        self.process = await asyncio.create_subprocess_exec(
            *args,
            cwd=self.control_dir,
            env=env,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            limit=4_000_000,
            **flags,
        )
        self.reader = asyncio.create_task(self._read())
        self.stderr_reader = asyncio.create_task(self._read_stderr())
        await self.call(
            "initialize",
            {
                "clientInfo": {"name": "learning_os", "title": "Learning OS", "version": "0.2.0"},
                "capabilities": {"experimentalApi": True},
            },
        )
        await self.notify("initialized", {})

    async def _read_stderr(self):
        while self.process:
            chunk = await self.process.stderr.read(4096)
            if not chunk:
                return
            self.diagnostics = (self.diagnostics + chunk.decode("utf-8", "replace"))[-8192:]

    async def _read(self):
        try:
            while self.process:
                line = await self.process.stdout.readline()
                if not line:
                    break
                message = json.loads(line)
                key = str(message.get("id"))
                if "method" not in message and key in self.pending:
                    future = self.pending.pop(key)
                    if not future.done():
                        if "error" in message:
                            future.set_exception(
                                AppError(
                                    "codex_rpc",
                                    str(message["error"].get("message", "Codex request failed")),
                                    503,
                                )
                            )
                        else:
                            future.set_result(message.get("result", {}))
                else:
                    await self.events.put(message)
        except (ValueError, asyncio.LimitOverrunError) as exc:
            await self.events.put({"method": "client/error", "params": {"error": str(exc)}})
        finally:
            for future in self.pending.values():
                if not future.done():
                    future.set_exception(
                        AppError("codex_disconnected", "Codex app-server disconnected.", 503)
                    )
            await self.events.put({"method": "client/disconnected", "params": {}})

    async def _send(self, message: dict) -> None:
        if not self.process or self.process.returncode is not None:
            raise AppError("codex_disconnected", "Codex app-server is unavailable.", 503)
        self.process.stdin.write((json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"))
        await self.process.stdin.drain()

    async def call(self, method: str, params: dict, timeout: float = 60) -> dict:
        if method.startswith("process/") or method == "windowsSandbox/setupStart":
            raise AppError(
                "unsafe_method", "Unsandboxed process execution and automatic OS setup are disabled.", 403
            )
        key = str(uuid4())
        future = asyncio.get_running_loop().create_future()
        self.pending[key] = future
        await self._send({"id": key, "method": method, "params": params})
        try:
            return await asyncio.wait_for(future, timeout)
        finally:
            self.pending.pop(key, None)

    async def notify(self, method: str, params: dict) -> None:
        await self._send({"method": method, "params": params})

    async def reply(self, request_id, result: dict) -> None:
        await self._send({"id": request_id, "result": result})

    async def close(self) -> None:
        if self.process and self.process.returncode is None:
            self.process.terminate()
            try:
                await asyncio.wait_for(self.process.wait(), 5)
            except asyncio.TimeoutError:
                self.process.kill()
                await self.process.wait()
        for task in (self.reader, self.stderr_reader):
            if task:
                task.cancel()
        self.process = None
