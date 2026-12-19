"""Pinned Windows service launch contract; never launch task commands here."""

import importlib.util
import os
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
VENV = PROJECT / "backend" / ".venv"
WINDOWS_VERSION = (3, 11, 4)


def runtime_identity() -> dict:
    base = Path(sys._base_executable).resolve()
    binary = base.stat()
    identity = {
        "executable": str(Path(sys.executable).resolve()),
        "base_executable": str(base),
        "base_binary": {"size": binary.st_size, "mtime_ns": binary.st_mtime_ns},
        "prefix": str(Path(sys.prefix).resolve()),
        "version": list(sys.version_info[:3]),
    }
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        advapi.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                              wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        token = wintypes.HANDLE()
        if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 8, ctypes.byref(token)):
            raise RuntimeError("Cannot verify the Windows service token")
        try:
            for name, information in (("sandboxed", 47), ("elevated", 20)):
                value, size = wintypes.DWORD(), wintypes.DWORD()
                if not advapi.GetTokenInformation(token, information, ctypes.byref(value), 4, ctypes.byref(size)):
                    raise RuntimeError("Cannot verify the Windows service token")
                identity[name] = bool(value.value)
        finally:
            kernel.CloseHandle(token)
    return identity


def service_python() -> tuple[str, dict[str, str]]:
    """Retain installed venv packages while bypassing CPython's Job redirector.

    __PYVENV_LAUNCHER__ is an internal CPython convention, validated only for
    the pinned Windows version. Fail before opening business data on mismatch.
    The returned environment belongs only to these trusted service children.
    """
    environment = dict(os.environ)
    if os.name != "nt":
        return sys.executable, environment
    if sys.implementation.name != "cpython" or sys.version_info[:3] != WINDOWS_VERSION:
        raise RuntimeError("Windows service launch requires the verified CPython 3.11.4; update needs separate validation")
    if Path(sys.prefix).resolve() != VENV or Path(sys.executable).resolve() != VENV / "Scripts" / "python.exe":
        raise RuntimeError("Project venv context is missing; launch with scripts/start.ps1")
    configuration = dict(line.split(" = ", 1) for line in (VENV / "pyvenv.cfg").read_text(encoding="utf-8").splitlines() if " = " in line)
    base = Path(configuration.get("home", "")) / "python.exe"
    version = configuration.get("version_info", configuration.get("version", ""))
    if (not base.is_absolute() or not base.is_file() or base.resolve() != Path(sys._base_executable).resolve()
            or version != "3.11.4" or configuration.get("include-system-site-packages") != "false"):
        raise RuntimeError("Project venv/base interpreter configuration changed; refusing system package fallback")
    for module in ("fastapi", "sqlalchemy", "uvicorn", "pydantic_settings"):
        spec = importlib.util.find_spec(module)
        if not spec or not spec.origin or not Path(spec.origin).resolve().is_relative_to(VENV):
            raise RuntimeError("Project venv dependencies are unavailable: " + module)
    if runtime_identity()["sandboxed"]:
        raise RuntimeError("Service inherited the Windows venv redirector Job; launch with scripts/start.ps1")
    for key in ("PYTHONHOME", "PYTHONPATH"):
        environment.pop(key, None)
    environment["__PYVENV_LAUNCHER__"] = str(VENV / "Scripts" / "python.exe")
    return str(base.resolve()), environment
