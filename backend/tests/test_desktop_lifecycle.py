import json
import os
import subprocess
import sys

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from src.config import Settings
from src.main import create_app
from src.models import ExecutionRun, Project, RunEvent


async def test_unmanaged_service_refuses_shutdown_without_mutating_data(tmp_path, monkeypatch):
    monkeypatch.delenv("LEARNING_OS_LAUNCH_ID", raising=False)
    app = create_app(Settings(data_dir=tmp_path))
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1:8000",
                               headers={"X-Learning-OS-Control": app.state.control_capability}) as client:
            response = await client.get("/api/v1/runtime/lifecycle")
            assert response.status_code == 200
            assert response.json() == {"managed": False, "closing": False, "pending_runs": 0}
            response = await client.post("/api/v1/runtime/shutdown", json={})
            assert response.status_code == 409
            assert response.json()["error"]["code"] == "LAUNCHER_REQUIRED"
            assert not list((tmp_path / "control").glob("launcher/*.stop-worker"))


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer synthetic-run"},
                                      {"X-Learning-OS-Control": "wrong"}])
async def test_shutdown_requires_browser_authority(tmp_path, headers):
    app = create_app(Settings(data_dir=tmp_path))
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1:8000") as client:
            assert (await client.post("/api/v1/runtime/shutdown", json={}, headers=headers)).status_code == 401


async def test_managed_shutdown_cancels_pending_preserves_results_and_blocks_new_writes(tmp_path, monkeypatch):
    from src.identity.service import ensure_identity
    from src.runtime.processes import ProcessHandle

    configuration = Settings(data_dir=tmp_path)
    app = create_app(configuration)
    launch_id = "a" * 32
    monkeypatch.setenv("LEARNING_OS_LAUNCH_ID", launch_id)
    with ProcessHandle(os.getpid()) as own:
        process = {"pid": os.getpid(), "created": own.created}
    control = tmp_path / "control" / "launcher"
    control.mkdir(parents=True)
    (control / "instance.json").write_text(json.dumps({
        "id": launch_id, "port": 8000, "data_dir": str(tmp_path.resolve()),
        "supervisor": process, "api": process, "worker": process,
    }), encoding="utf-8")
    async with app.router.lifespan_context(app):
        async with app.state.db.session() as session:
            _user, workspace = await ensure_identity(session)
            project = Project(workspace_id=workspace.id, title="Exit fixture")
            session.add(project)
            await session.flush()
            runs = [ExecutionRun(project_id=project.id, kind="chat", status=status)
                    for status in ("queued", "running", "awaiting_review", "succeeded")]
            session.add_all(runs)
            await session.commit()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1:8000",
                               headers={"X-Learning-OS-Control": app.state.control_capability}) as client:
            assert (await client.get("/api/v1/runtime/lifecycle")).json()["pending_runs"] == 2
            response = await client.post("/api/v1/runtime/shutdown", json={})
            assert response.status_code == 202
            assert response.json() == {"status": "stopping"}
            assert (control / (launch_id + ".stop-worker")).exists()
            assert (await client.post("/api/v1/projects", json={"title": "Must not be created"})).status_code == 503
            assert (await client.get("/api/v1/health")).status_code == 200
            assert (await client.post("/api/v1/runtime/shutdown", json={})).status_code == 202
        async with app.state.db.session() as session:
            values = [await session.get(ExecutionRun, run.id) for run in runs]
            assert values[0].status == "cancelled"
            assert values[1].cancel_requested is True
            assert [(item.status, item.cancel_requested) for item in values[2:]] == [
                ("awaiting_review", False), ("succeeded", False)]
            events = list(await session.scalars(select(RunEvent).where(RunEvent.run_id == runs[0].id)))
            assert len(events) == 1  # repeated exit must not duplicate cancellation events


def test_process_handle_rejects_reused_pid_and_never_terminates_unrelated_process():
    from src.runtime.processes import ProcessHandle

    with ProcessHandle(os.getpid()) as own:
        stamp = own.created
    with pytest.raises(ProcessLookupError):
        ProcessHandle(os.getpid(), expected_created=stamp + 1)


def test_launcher_lock_excludes_duplicate_instances_and_releases(tmp_path):
    from src.runtime.processes import ServiceLock

    first = ServiceLock(tmp_path / "launcher.lock")
    second = ServiceLock(tmp_path / "launcher.lock")
    first.acquire()
    try:
        with pytest.raises(RuntimeError):
            second.acquire()
    finally:
        first.release()
    second.acquire()
    second.release()


@pytest.mark.skipif(os.name != "nt", reason="Windows exact process handle ownership")
def test_short_lived_parent_children_are_collected_after_parent_exits():
    from src.runtime.codex import shell_environment
    from src.runtime.processes import OwnedProcessTree

    code = ('import subprocess,sys,time;time.sleep(.3);'
            'p=subprocess.Popen([sys.executable,"-I","-c","import time;time.sleep(25)"]);'
            'print(p.pid,flush=True)')
    parent = subprocess.Popen([sys._base_executable, "-I", "-c", code], env=shell_environment(),
                              stdout=subprocess.PIPE, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
    tree = OwnedProcessTree()
    try:
        tree.add(parent)
        child_pid = int(parent.stdout.readline().strip())
        parent.wait(timeout=5)
        tree.collect()
        assert child_pid in tree.handles
        tree.terminate_remaining()
        assert not tree.handles[child_pid].alive()
    finally:
        tree.terminate_remaining()
        tree.close()
        parent.stdout.close()


@pytest.mark.skipif(os.name != "nt", reason="Windows snapshot to handle race")
def test_new_pid_after_snapshot_is_not_mistaken_for_old_child(monkeypatch):
    import src.runtime.processes as processes
    from src.runtime.codex import shell_environment

    outsider = subprocess.Popen([sys._base_executable, "-I", "-c", "import time;time.sleep(25)"],
                                env=shell_environment(), creationflags=subprocess.CREATE_NO_WINDOW)
    tree = processes.OwnedProcessTree()
    try:
        # Snapshot refers to an old child PID; after reuse the current PID is an
        # unrelated new process. Simulate only that uncontrollable OS race.
        tree.handles[os.getpid()] = processes.ProcessHandle(os.getpid())
        with processes.ProcessHandle(outsider.pid) as foreign:
            old_snapshot_time = (foreign.created - 116444736000000000 - 1) * 100
        monkeypatch.setattr(processes.time, "time_ns", lambda: old_snapshot_time)
        monkeypatch.setattr(processes, "process_snapshot", lambda: [(outsider.pid, os.getpid())])
        tree.collect()
        assert outsider.pid not in tree.handles
        assert outsider.poll() is None
    finally:
        tree.close()
        outsider.terminate()
        outsider.wait(timeout=5)
