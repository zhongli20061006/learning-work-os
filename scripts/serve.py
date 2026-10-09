"""Launch the API and independent worker; stop owned children on exit."""
import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))
from src.config import settings  # noqa: E402


def stop_owned_process(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=8)
    except subprocess.TimeoutExpired:
        process.kill()


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    processes = []
    kwargs = {"cwd": BACKEND}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    try:
        api = subprocess.Popen([sys.executable, "-m", "uvicorn", "src.main:app", "--host", "127.0.0.1", "--port", str(settings.port)], **kwargs)
        processes.append(api)
        ready = False
        for _ in range(80):
            if api.poll() is not None:
                raise RuntimeError("API 启动失败，请检查控制台输出")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{settings.port}/api/v1/health", timeout=1) as response:
                    ready = response.status == 200
                if ready:
                    break
            except (OSError, TimeoutError):
                time.sleep(0.25)
        if not ready:
            raise RuntimeError("API 在启动期限内未就绪")
        worker = subprocess.Popen([sys.executable, "-m", "src.runtime.worker"], **kwargs)
        processes.append(worker)
        print(f"Learning OS 已启动：http://127.0.0.1:{settings.port}（Ctrl+C 停止）", flush=True)
        while all(process.poll() is None for process in processes):
            time.sleep(0.5)
        raise RuntimeError("API 或 Worker 已退出")
    except KeyboardInterrupt:
        return 0
    finally:
        for process in reversed(processes):
            stop_owned_process(process)


if __name__ == "__main__":
    raise SystemExit(main())
