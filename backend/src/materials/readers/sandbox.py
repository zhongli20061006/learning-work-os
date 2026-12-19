"""Bounded reader subprocess: Job Object memory cap, wall clock and output cap.

The reader never parses untrusted documents inside the API or Worker process. Every
document is handed to a short-lived child interpreter owned by a Windows Job Object
with a hard process memory limit, a wall-clock deadline and a bounded stdout read.
When the host cannot establish that control, ``limits_verified`` is false and callers
must keep the format ``unsupported`` instead of falling back to unbounded parsing.
"""

from __future__ import annotations

import asyncio
import ctypes
import json
import os
import sys
import time
from ctypes import wintypes
from dataclasses import dataclass, field
from pathlib import Path

from src.materials.readers import limits

CREATE_NO_WINDOW = 0x08000000
PROCESS_TERMINATE = 0x0001
PROCESS_SET_QUOTA = 0x0100
PROCESS_QUERY_INFORMATION = 0x0400
JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
JOB_OBJECT_LIMIT_JOB_MEMORY = 0x00000200
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9


@dataclass
class ReaderOutcome:
    ok: bool
    payload: dict | None = None
    diagnostics: dict = field(default_factory=dict)
    exit_code: int | None = None
    duration_ms: int = 0
    peak_memory_mb: float | None = None
    limits_verified: bool = False


class _IoCounters(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_ulonglong),
        ("WriteOperationCount", ctypes.c_ulonglong),
        ("OtherOperationCount", ctypes.c_ulonglong),
        ("ReadTransferCount", ctypes.c_ulonglong),
        ("WriteTransferCount", ctypes.c_ulonglong),
        ("OtherTransferCount", ctypes.c_ulonglong),
    ]


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimits),
        ("IoInfo", _IoCounters),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


_kernel = None


def _kernel32():
    global _kernel
    if _kernel is None:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
        kernel.SetInformationJobObject.restype = wintypes.BOOL
        kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel.AssignProcessToJobObject.restype = wintypes.BOOL
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.QueryInformationJobObject.argtypes = [
            wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID
        ]
        kernel.QueryInformationJobObject.restype = wintypes.BOOL
        kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        kernel.TerminateJobObject.restype = wintypes.BOOL
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        _kernel = kernel
    return _kernel


class ProcessJob:
    """Windows Job Object with a hard memory cap and kill-on-close semantics."""

    def __init__(self, memory_mb: int):
        self.memory_mb = memory_mb
        self.handle = None
        self.error: str | None = None

    def __enter__(self) -> "ProcessJob":
        if os.name != "nt":
            self.error = "job_objects_require_windows"
            return self
        kernel = _kernel32()
        handle = kernel.CreateJobObjectW(None, None)
        if not handle:
            self.error = f"create_job_failed:{ctypes.get_last_error()}"
            return self
        self.handle = handle
        information = _ExtendedLimits()
        information.BasicLimitInformation.LimitFlags = (
            JOB_OBJECT_LIMIT_PROCESS_MEMORY | JOB_OBJECT_LIMIT_JOB_MEMORY | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        )
        information.ProcessMemoryLimit = self.memory_mb * 1024 * 1024
        information.JobMemoryLimit = self.memory_mb * 1024 * 1024
        if not kernel.SetInformationJobObject(
            handle, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
            ctypes.byref(information), ctypes.sizeof(information),
        ):
            self.error = f"set_job_limits_failed:{ctypes.get_last_error()}"
        return self

    def assign(self, pid: int) -> bool:
        if not self.handle:
            return False
        kernel = _kernel32()
        process = kernel.OpenProcess(PROCESS_TERMINATE | PROCESS_SET_QUOTA | PROCESS_QUERY_INFORMATION, False, pid)
        if not process:
            self.error = self.error or f"open_process_failed:{ctypes.get_last_error()}"
            return False
        try:
            if not kernel.AssignProcessToJobObject(self.handle, process):
                self.error = self.error or f"assign_job_failed:{ctypes.get_last_error()}"
                return False
            return True
        finally:
            kernel.CloseHandle(process)

    def peak_memory_mb(self) -> float | None:
        if not self.handle:
            return None
        kernel = _kernel32()
        information = _ExtendedLimits()
        if not kernel.QueryInformationJobObject(
            self.handle, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
            ctypes.byref(information), ctypes.sizeof(information), None,
        ):
            return None
        return round(information.PeakProcessMemoryUsed / (1024 * 1024), 2)

    def kill(self) -> None:
        if self.handle:
            _kernel32().TerminateJobObject(self.handle, 1)

    def __exit__(self, *_exc) -> None:
        if self.handle:
            _kernel32().CloseHandle(self.handle)
            self.handle = None


def reader_interpreter() -> tuple[str, dict[str, str]]:
    """Spawning interpreter that keeps this venv's packages but not its redirector Job.

    CPython's Windows venv redirector starts the real interpreter inside a Job, which
    would make the reader unbounded and unassignable. The pinned base interpreter plus
    ``__PYVENV_LAUNCHER__`` keeps the same site-packages without that Job.
    """
    environment = dict(os.environ)
    for key in ("PYTHONHOME", "PYTHONPATH"):
        environment.pop(key, None)
    if os.name != "nt":
        return sys.executable, environment
    launcher = Path(sys.prefix) / "Scripts" / "python.exe"
    base = Path(sys._base_executable)
    if launcher.is_file() and base.is_file():
        environment["__PYVENV_LAUNCHER__"] = str(launcher)
        return str(base), environment
    return sys.executable, environment


async def _read_bounded(stream: asyncio.StreamReader, limit: int) -> tuple[bytes, bool]:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await stream.read(65536)
        if not chunk:
            return b"".join(chunks), False
        total += len(chunk)
        if total > limit:
            chunks.append(chunk[: max(0, limit - (total - len(chunk)))])
            return b"".join(chunks), True
        chunks.append(chunk)


async def _drain(stream: asyncio.StreamReader | None) -> None:
    """Discard remaining pipe data so a terminated child's transport can finalize."""
    if stream is None:
        return
    try:
        while await stream.read(65536):
            pass
    except (asyncio.CancelledError, OSError, ValueError):
        return


async def run_json_worker(worker: Path, request: dict, *, memory_mb: int | None = None,
                          wall_seconds: int | None = None, max_output_bytes: int | None = None) -> ReaderOutcome:
    """Run one reader worker and return its bounded JSON result and limit evidence."""
    memory_mb = limits.MEMORY_MB if memory_mb is None else memory_mb
    wall_seconds = limits.WALL_SECONDS if wall_seconds is None else wall_seconds
    max_output_bytes = limits.MAX_OUTPUT_BYTES if max_output_bytes is None else max_output_bytes
    executable, environment = reader_interpreter()
    started = time.monotonic()
    diagnostics: dict = {"worker": worker.name, "limits": {"memory_mb": memory_mb, "wall_seconds": wall_seconds,
                                                          "max_output_bytes": max_output_bytes}}
    with ProcessJob(memory_mb) as job:
        if job.error:
            diagnostics.update(error="resource_control_unavailable", limit_error=job.error,
                               limits_verified=False)
            return ReaderOutcome(ok=False, diagnostics=diagnostics, limits_verified=False)
        try:
            process = await asyncio.create_subprocess_exec(
                # ``-X utf8`` keeps the JSON channel UTF-8 regardless of the host code page;
                # without it a Chinese document would be written as GBK and fail to parse.
                executable, "-B", "-E", "-X", "utf8", str(worker),
                json.dumps(request, ensure_ascii=False),
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=environment,
                **({"creationflags": CREATE_NO_WINDOW} if os.name == "nt" else {}),
            )
        except OSError as exc:
            diagnostics["error"] = f"spawn_failed:{type(exc).__name__}"
            return ReaderOutcome(ok=False, diagnostics=diagnostics, limits_verified=False)
        assigned = job.assign(process.pid) and not job.error
        diagnostics["limits_verified"] = assigned
        if job.error:
            diagnostics["limit_error"] = job.error
        deadline = time.monotonic() + wall_seconds

        def remaining(floor: float = 0.1) -> float:
            return max(floor, deadline - time.monotonic())

        async def terminate(reason: str) -> ReaderOutcome:
            job.kill()
            # A failed assignment leaves the child outside this Job. Always terminate
            # that process explicitly too, rather than waiting on its unbounded pipes.
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            duration = int((time.monotonic() - started) * 1000)
            peak = job.peak_memory_mb()
            # A killed child leaves unread pipe data; drain and poll the exit code
            # instead of awaiting Process.wait(), which can stall on that transport.
            try:
                await asyncio.wait_for(
                    asyncio.gather(_drain(process.stdout), _drain(process.stderr), return_exceptions=True),
                    timeout=2,
                )
            except asyncio.TimeoutError:
                diagnostics["pipe_cleanup_incomplete"] = True
            for _ in range(100):
                if process.returncode is not None:
                    break
                await asyncio.sleep(0.02)
            diagnostics["error"] = reason
            return ReaderOutcome(ok=False, diagnostics=diagnostics, exit_code=process.returncode,
                                 duration_ms=duration, peak_memory_mb=peak, limits_verified=assigned)

        if not assigned:
            return await terminate("resource_control_unavailable")
        try:
            stdout, overflow = await asyncio.wait_for(_read_bounded(process.stdout, max_output_bytes),
                                                      timeout=remaining())
        except asyncio.TimeoutError:
            return await terminate("wall_timeout")
        if overflow:
            return await terminate("output_too_large")
        try:
            stderr, _ = await asyncio.wait_for(_read_bounded(process.stderr, 64 * 1024), timeout=remaining())
            await asyncio.wait_for(process.wait(), timeout=remaining())
        except asyncio.TimeoutError:
            return await terminate("wall_timeout")
        duration_ms = int((time.monotonic() - started) * 1000)
        peak = job.peak_memory_mb()
        exit_code = process.returncode
        if stderr:
            diagnostics["stderr"] = stderr.decode("utf-8", "replace")[-1000:]
        if exit_code != 0:
            diagnostics["error"] = f"worker_exit:{exit_code}"
            return ReaderOutcome(ok=False, diagnostics=diagnostics, exit_code=exit_code,
                                 duration_ms=duration_ms, peak_memory_mb=peak, limits_verified=assigned)
        try:
            payload = json.loads(stdout.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            diagnostics["error"] = "invalid_worker_output"
            return ReaderOutcome(ok=False, diagnostics=diagnostics, exit_code=exit_code,
                                 duration_ms=duration_ms, peak_memory_mb=peak, limits_verified=assigned)
        if not isinstance(payload, dict):
            diagnostics["error"] = "invalid_worker_output"
            return ReaderOutcome(ok=False, diagnostics=diagnostics, exit_code=exit_code,
                                 duration_ms=duration_ms, peak_memory_mb=peak, limits_verified=assigned)
        return ReaderOutcome(ok=True, payload=payload, diagnostics=diagnostics, exit_code=exit_code,
                             duration_ms=duration_ms, peak_memory_mb=peak, limits_verified=assigned)
