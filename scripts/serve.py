"""Launch or reopen one owned API/Worker instance; clean its children on exit."""

import argparse
import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))
from src.config import settings  # noqa: E402
from src.control_access import CONTROL_HEADER, control_capability, launch_document  # noqa: E402
from src.database import Database  # noqa: E402
from src.runtime.lifecycle import cancel_pending, control_dir, marker, read_instance, signal  # noqa: E402
from src.runtime.processes import OwnedProcessTree, ProcessHandle, ServiceLock, process_alive  # noqa: E402
from src.runtime.python_launch import service_python  # noqa: E402


def management(path):
    request = urllib.request.Request(f"http://127.0.0.1:{settings.port}/api/v1/{path}",
                                     headers={CONTROL_HEADER: control_capability(settings.data_dir)})
    with urllib.request.urlopen(request, timeout=2) as response:
        return json.load(response)


def reopen(open_browser):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        record = read_instance(settings)
        if record and process_alive(record.get("worker", {})):
            try:
                status = management("runtime/lifecycle")
                if status.get("instance_id") == record["id"] and status.get("managed"):
                    if status.get("closing"):
                        raise RuntimeError("Learning OS 正在退出，请等退出完成后重新启动。")
                    if open_browser:
                        webbrowser.open(launch_document(settings.data_dir, settings.port).as_uri())
                    print("Learning OS 已在运行，已复用现有服务。", flush=True)
                    return 0
            except (OSError, ValueError):
                pass
        time.sleep(0.2)
    raise RuntimeError("已有启动器但服务未就绪；请查看启动日志，不会启动重复实例。")


async def settle_runs(final=False):
    db = Database(settings.database_url)
    try:
        await cancel_pending(db, final=final)
    finally:
        await db.close()


def main(open_browser=False):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    executable, environment = service_python()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    lock = ServiceLock(control_dir(settings) / "launcher.lock")
    try:
        lock.acquire()
    except RuntimeError:
        return reopen(open_browser)
    processes, tree = [], OwnedProcessTree()
    identifier = uuid4().hex
    os.environ["LEARNING_OS_LAUNCH_ID"] = identifier
    environment["LEARNING_OS_LAUNCH_ID"] = identifier
    with ProcessHandle(os.getpid()) as own:
        record = {"id": identifier, "data_dir": str(settings.data_dir.resolve()),
                  "port": settings.port, "supervisor": own.identity()}
    instance_path = control_dir(settings) / "instance.json"

    def save_instance():
        temporary = instance_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(record), encoding="utf-8")
        temporary.replace(instance_path)

    kwargs = {"cwd": BACKEND, "env": environment, "stdout": sys.stdout, "stderr": sys.stderr}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    complete, ready = False, False
    try:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", settings.port))
        entry = launch_document(settings.data_dir, settings.port)
        api = subprocess.Popen([executable, "-B", "-m", "src.runtime.api_service"], **kwargs)
        processes.append(api)
        record["api"] = tree.add(api)
        save_instance()
        startup_deadline = time.monotonic() + 25
        while time.monotonic() < startup_deadline:
            tree.collect()
            if api.poll() is not None:
                raise RuntimeError("API 启动失败，请查看本机启动日志。")
            try:
                ready = management("runtime/lifecycle").get("instance_id") == identifier
                if ready:
                    break
            except (OSError, ValueError):
                time.sleep(0.2)
        if not ready:
            raise RuntimeError("API 在启动期限内未就绪。")
        worker = subprocess.Popen([executable, "-B", "-m", "src.runtime.worker"], **kwargs)
        processes.append(worker)
        record["worker"] = tree.add(worker)
        save_instance()
        while time.monotonic() < startup_deadline:
            tree.collect()
            if worker.poll() is not None:
                raise RuntimeError("Worker 启动失败，请查看本机启动日志。")
            runtime = management("runtime/status")
            if runtime.get("worker", {}).get("pid") == worker.pid and runtime["worker"].get("alive"):
                break
            time.sleep(0.2)
        else:
            raise RuntimeError("Worker 在启动期限内未就绪。")
        record["ready"] = True
        save_instance()
        print(f"Learning OS 已启动：http://127.0.0.1:{settings.port}（页面左下角退出；Ctrl+C 也可停止）", flush=True)
        if open_browser:
            webbrowser.open(entry.as_uri())
        while all(process.poll() is None for process in processes):
            tree.collect()
            if marker(settings, "stop-worker").exists():
                complete = True
                break
            time.sleep(0.1)
        complete = complete or marker(settings, "stop-worker").exists()
        if not complete:
            raise RuntimeError("API 或 Worker 意外退出，正在清理所属进程。")
        return 0
    except KeyboardInterrupt:
        complete = True
        return 0
    finally:
        try:
            if processes:
                signal(settings, "closing")
                signal(settings, "stop-worker")
                if ready:
                    asyncio.run(settle_runs())
                deadline = time.monotonic() + 20
                while len(processes) > 1 and processes[1].poll() is None and time.monotonic() < deadline:
                    tree.collect()
                    time.sleep(0.1)
                # Cancel the API last; the accepted response must reach the page.
                signal(settings, "stop-api")
                deadline = time.monotonic() + 10
                while any(process.poll() is None for process in processes) and time.monotonic() < deadline:
                    tree.collect()
                    time.sleep(0.1)
                tree.terminate_remaining()
                for process in processes:
                    process.wait(timeout=5)
                if ready:
                    asyncio.run(settle_runs(final=True))
                (control_dir(settings) / "last-exit.json").write_text(
                    json.dumps({"id": identifier, "clean": True, "requested": complete,
                                "processes": [handle.identity() for handle in tree.handles.values()]}), encoding="utf-8")
        finally:
            try:
                # A marker/SQLite/graceful-stop error must not skip cleanup.
                tree.terminate_remaining()
            finally:
                tree.close()
                lock.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--control-dir", action="store_true")
    parser.add_argument("--log-file", type=Path)
    try:
        arguments = parser.parse_args()
        if arguments.log_file:
            log_path = arguments.log_file.resolve()
            if not log_path.is_relative_to(control_dir(settings).resolve()):
                raise RuntimeError("Startup log must stay inside the private control directory")
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_stream = log_path.open("a", encoding="utf-8", buffering=1)
            # Real file descriptors, not PowerShell-owned redirection pipes.
            os.dup2(log_stream.fileno(), 1)
            os.dup2(log_stream.fileno(), 2)
            sys.stdout = sys.stderr = log_stream
        if arguments.control_dir:
            print(str(control_dir(settings).resolve()))
            raise SystemExit(0)
        raise SystemExit(main(open_browser=arguments.open))
    except Exception as error:
        # Do not expose environment, credentials, full URLs or traceback locals.
        print(f"Learning OS 启动/退出失败：{type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1) from None
