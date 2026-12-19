"""Exercise the real child interpreter, rather than mocked Popen arguments."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(os.name != "nt", reason="Windows venv redirector regression")
def test_service_children_keep_venv_dependencies_without_redirector_job():
    import importlib.util

    spec = importlib.util.spec_from_file_location("learning_serve", ROOT / "scripts" / "serve.py")
    serve = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(serve)
    # Both service children must use this launch contract.
    executable, environment = (serve.service_python() if hasattr(serve, "service_python")
                               else (sys.executable, dict(os.environ)))
    from src.runtime.codex import shell_environment

    safe_environment = shell_environment(environment)
    if "__PYVENV_LAUNCHER__" in environment:
        safe_environment["__PYVENV_LAUNCHER__"] = environment["__PYVENV_LAUNCHER__"]
    source = """import ctypes,json,sys,fastapi,sqlalchemy
from ctypes import wintypes
k=ctypes.WinDLL('kernel32',use_last_error=True)
a=ctypes.WinDLL('advapi32',use_last_error=True)
k.GetCurrentProcess.restype=wintypes.HANDLE
k.CloseHandle.argtypes=[wintypes.HANDLE]
a.OpenProcessToken.argtypes=[wintypes.HANDLE,wintypes.DWORD,ctypes.POINTER(wintypes.HANDLE)]
a.GetTokenInformation.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)]
t=wintypes.HANDLE(); v=wintypes.DWORD(); n=wintypes.DWORD()
assert a.OpenProcessToken(k.GetCurrentProcess(),8,ctypes.byref(t))
assert a.GetTokenInformation(t,47,ctypes.byref(v),4,ctypes.byref(n))
k.CloseHandle(t)
print(json.dumps({'prefix':sys.prefix,'executable':sys.executable,'sandboxed':v.value}))
"""
    child = subprocess.run([executable, "-I", "-B", "-c", source], env=safe_environment,
                           capture_output=True, text=True, timeout=15)
    assert child.returncode == 0, child.stderr
    result = json.loads(child.stdout)
    assert Path(result["prefix"]).resolve() == ROOT / "backend" / ".venv"
    assert Path(result["executable"]).resolve() == Path(sys.executable).resolve()
    assert result["sandboxed"] == 0


@pytest.mark.skipif(os.name != "nt", reason="Windows startup validation")
def test_changed_venv_context_fails_closed(monkeypatch):
    from src.runtime.python_launch import service_python

    monkeypatch.setattr(sys, "prefix", str(ROOT / "backend"))
    with pytest.raises(RuntimeError, match="venv|context"):
        service_python()
