import hashlib
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from src.database import Database
from src.identity.service import ensure_identity
from src.models import Approval, ExecutionRun, Practice, PracticeAttempt, Project, RunEvent, Space


@pytest.fixture
async def runtime_db(tmp_path):
    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'runtime.db').as_posix()}")
    await db.create_tables()
    async with db.session() as session:
        _user, workspace = await ensure_identity(session)
        project = Project(workspace_id=workspace.id, title="Test")
        session.add(project)
        await session.flush()
        space = Space(project_id=project.id, name="Learning", preset="learning", capabilities=["learning"])
        session.add(space)
        await session.commit()
    yield db, project
    await db.close()


async def test_queue_cancellation_is_durable_and_events_are_ordered(runtime_db):
    from src.runtime.queue import cancel_run, create_run

    db, project = runtime_db
    async with db.session() as session:
        run = await create_run(session, project.id, "chat", {"content": "hi"})
        await session.commit()
        await cancel_run(session, run.id)
        await session.commit()
    async with db.session() as session:
        persisted = await session.get(ExecutionRun, run.id)
        events = list(
            await session.scalars(select(RunEvent).where(RunEvent.run_id == run.id).order_by(RunEvent.seq))
        )
        assert persisted.status == "cancelled"
        assert persisted.cancel_requested
        assert [event.seq for event in events] == [1, 2]


async def test_worker_recovery_marks_active_runs_interrupted_without_replay(runtime_db, tmp_path):
    from src.runtime.queue import create_run
    from src.runtime.worker import Worker

    db, project = runtime_db
    async with db.session() as session:
        active = await create_run(session, project.id, "coding", {})
        active.status = "awaiting_approval"
        active.worker_id = "dead-worker"
        queued = await create_run(session, project.id, "chat", {})
        session.add(Approval(run_id=active.id, request_id="rpc-1", kind="command", payload={}))
        await session.commit()
    worker = Worker(db, data_dir=tmp_path)
    worker.lock.acquire()
    try:
        await worker.recover()
    finally:
        worker.lock.release()
    async with db.session() as session:
        assert (await session.get(ExecutionRun, active.id)).status == "interrupted"
        assert (await session.get(ExecutionRun, active.id)).worker_id is None
        assert (await session.get(ExecutionRun, queued.id)).status == "queued"
        assert (await session.scalar(select(Approval))).status == "expired"


async def test_worker_recovery_turns_requested_cancellation_into_cancelled(runtime_db, tmp_path):
    from src.runtime.queue import create_run
    from src.runtime.worker import Worker

    db, project = runtime_db
    async with db.session() as session:
        run = await create_run(session, project.id, "coding", {})
        run.status = "running"
        run.cancel_requested = True
        run.worker_id = "dead-worker"
        await session.commit()
    worker = Worker(db, data_dir=tmp_path)
    worker.lock.acquire()
    try:
        await worker.recover()
    finally:
        worker.lock.release()
    async with db.session() as session:
        persisted = await session.get(ExecutionRun, run.id)
        assert persisted.status == "cancelled"
        assert persisted.error is None


@pytest.mark.parametrize("field,secret", [
    ("api_key=", "sk-" + "SyntheticOnly" * 4),
    ("password=", "synthetic-password-for-test"),
    ("Authorization: Bearer ", "synthetic-bearer-for-test"),
    ('"api_key": "', "synthetic-json-key-for-test"),
    ("api_key=", "q7Test"),
    ("password=", "q7!test"),
    ('password="', "synthetic password @!"),
])
async def test_worker_redacts_error_before_persistence_and_api(runtime_db, tmp_path, monkeypatch, field, secret):
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from src.config import Settings
    from src.runtime import handlers
    from src.runtime.queue import create_run
    from src.runtime.router import router
    from src.runtime.worker import Worker

    db, project = runtime_db
    async with db.session() as session:
        run = await create_run(session, project.id, "chat", {})
        await session.commit()

    async def failed_handler(_worker, _run_id):
        suffix = '"' if field.endswith('"') else ""
        raise RuntimeError("Provider connection failed: " + field + secret + suffix + " after handshake " + "x" * 5000)

    monkeypatch.setattr(handlers, "handle_run", failed_handler)
    await Worker(db, data_dir=tmp_path).execute(run.id)
    async with db.session() as session:
        persisted = await session.get(ExecutionRun, run.id)
        event = await session.scalar(select(RunEvent).where(RunEvent.run_id == run.id, RunEvent.type == "failed"))
        assert secret not in persisted.error
        assert "RuntimeError" in persisted.error and "Provider connection failed" in persisted.error
        assert "[REDACTED]" in persisted.error and len(persisted.error) <= 4000
        assert secret not in str(event.payload)
    app = FastAPI()
    app.state.db = db
    app.state.settings = Settings(data_dir=tmp_path, deepseek_api_key="")
    app.include_router(router)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(f"/runs/{run.id}")
        assert response.status_code == 200
        assert secret not in response.text
        assert "Provider connection failed" in response.json()["error"]
        assert response.json()["error"] == persisted.error


async def test_historical_run_error_is_redacted_in_responses_without_rewriting_database(runtime_db, tmp_path):
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from src.config import Settings
    from src.runtime.queue import create_run
    from src.runtime.router import router

    db, project = runtime_db
    secret = "sk-" + "HistoricalSynthetic" * 3
    raw_error = "HTTP failure api_key=" + secret
    async with db.session() as session:
        run = await create_run(session, project.id, "chat", {})
        run.status = "failed"
        run.error = raw_error
        event = RunEvent(run_id=run.id, seq=2, type="failed", payload={"error": raw_error})
        session.add(event)
        await session.commit()
    app = FastAPI()
    app.state.db = db
    app.state.settings = Settings(data_dir=tmp_path, deepseek_api_key="")
    app.include_router(router)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for path in (f"/runs/{run.id}", f"/runs/{run.id}/events"):
            response = await client.get(path)
            assert response.status_code == 200
            assert secret not in response.text
    async with db.session() as session:
        assert (await session.get(ExecutionRun, run.id)).error == raw_error
        assert (await session.get(RunEvent, event.id)).payload["error"] == raw_error


async def test_chat_run_progress_is_a_bounded_projection_without_event_payload(runtime_db):
    from src.runtime.queue import create_run
    from src.runtime.router import get_run

    db, project = runtime_db
    private_delta = "private streamed answer body"
    async with db.session() as session:
        run = await create_run(session, project.id, "chat", {"content": "private prompt"})
        run.status = "running"
        session.add_all([
            RunEvent(run_id=run.id, seq=2, type="text_delta", payload={"text": private_delta}),
            RunEvent(run_id=run.id, seq=3, type="codex_event", payload={"params": {"token": "private"}}),
        ])
        await session.commit()
        result = await get_run(run.id, session)

    assert result["progress"] == {"generation_started": True}
    assert private_delta not in str(result)
    assert '"params"' not in str(result)


async def test_structured_app_error_does_not_return_credential_body(tmp_path):
    from httpx import ASGITransport, AsyncClient

    from src.config import Settings
    from src.errors import AppError
    from src.main import create_app

    app = create_app(Settings(data_dir=tmp_path, deepseek_api_key=""))
    secret = "synthetic-authorization-token"

    @app.get("/api/v1/test-error")
    async def synthetic_error():
        raise AppError("PROVIDER_FAILURE", "Connection failed Authorization: Bearer " + secret, 502)

    app.router.routes.insert(0, app.router.routes.pop())
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver",
                               headers={"X-Learning-OS-Control": app.state.control_capability}) as client:
            response = await client.get("/api/v1/test-error")
            assert response.status_code == 502
            assert secret not in response.text
            assert response.json()["error"]["code"] == "PROVIDER_FAILURE"
            assert "Connection failed" in response.json()["error"]["message"]


def test_worker_lock_prevents_second_process(tmp_path):
    from src.runtime.worker import WorkerLock

    first, second = WorkerLock(tmp_path), WorkerLock(tmp_path)
    first.acquire()
    try:
        with pytest.raises(RuntimeError, match="already"):
            second.acquire()
    finally:
        first.release()
    second.acquire()
    second.release()


async def test_approval_cannot_grant_external_roots_or_network(runtime_db):
    from src.runtime.queue import create_run, decide_approval

    db, project = runtime_db
    async with db.session() as session:
        run = await create_run(session, project.id, "coding", {}, permission_level=1)
        run.status = "awaiting_approval"
        run.workspace_path = "C:/scratch/run"
        approval = Approval(
            run_id=run.id,
            request_id="rpc-1",
            kind="permissions",
            payload={"permissions": {"network": {"enabled": True}}},
        )
        session.add(approval)
        await session.commit()
        with pytest.raises(Exception, match="network|boundary"):
            await decide_approval(session, approval.id, "accept")


async def test_execution_is_disabled_without_positive_probe(runtime_db, tmp_path):
    from src.runtime.sandbox import require_sandbox

    db, project = runtime_db
    with pytest.raises(Exception, match="probe|sandbox"):
        await require_sandbox(db, tmp_path)


async def test_cancel_pending_review_releases_project_writer(runtime_db):
    from src.runtime.queue import cancel_run, create_run

    db, project = runtime_db
    async with db.session() as session:
        run = await create_run(session, project.id, "coding", {}, permission_level=1)
        run.status = "awaiting_review"
        await session.commit()
        await cancel_run(session, run.id)
        await session.commit()
        assert run.status == "cancelled"
        next_run = await create_run(session, project.id, "coding", {}, permission_level=1)
        assert next_run.status == "queued"


async def test_cancel_pending_approval_expires_approval_and_releases_run(runtime_db):
    from src.runtime.queue import cancel_run, create_run

    db, project = runtime_db
    async with db.session() as session:
        run = await create_run(session, project.id, "coding", {}, permission_level=1)
        run.status = "awaiting_approval"
        approval = Approval(run_id=run.id, request_id="approval", kind="permissions", payload={})
        session.add(approval)
        await session.commit()
        await cancel_run(session, run.id)
        await session.commit()
    async with db.session() as session:
        persisted = await session.get(ExecutionRun, run.id)
        approval = await session.scalar(select(Approval).where(Approval.run_id == run.id))
        assert persisted.status == "cancelled" and persisted.cancel_requested
        assert approval.status == "expired"


def _application_fixture(tmp_path):
    from src.work.service import prepare_application

    source = tmp_path / "source"
    source.mkdir()
    original = b"original\n"
    (source / "main.py").write_bytes(original)
    data_dir = tmp_path / "data"
    workspace = data_dir / "scratch" / "run-1"
    workspace.mkdir(parents=True)
    (workspace / "main.py").write_bytes(b"replacement\n")
    material = SimpleNamespace(
        source_path=str(source),
        snapshot_path=str(tmp_path / "snapshot"),
        manifest={"main.py": {"sha256": hashlib.sha256(original).hexdigest()}},
    )
    run = SimpleNamespace(
        id="run-1",
        workspace_path=str(workspace),
        result={
            "source_path": str(source),
            "workspace_path": str(workspace),
            "baseline_manifest": {"main.py": material.manifest["main.py"]["sha256"]},
            "changed_files": ["main.py"],
            "candidate_manifest": {"main.py": hashlib.sha256(b"replacement\n").hexdigest()},
        },
    )
    return prepare_application(run, material, data_dir), source, data_dir


def test_application_journal_recovers_applied_files_without_guessing(tmp_path):
    from src.work.service import _recover_journal, apply_application

    application, source, data_dir = _application_fixture(tmp_path)
    apply_application(application)
    assert (source / "main.py").read_bytes() == b"replacement\n"
    result = _recover_journal(application.journal_path)
    assert result["state"] == "rolled_back"
    assert (source / "main.py").read_bytes() == b"original\n"


def test_application_journal_stops_on_ambiguous_source_change(tmp_path):
    from src.work.service import _recover_journal, apply_application

    application, source, data_dir = _application_fixture(tmp_path)
    apply_application(application)
    (source / "main.py").write_bytes(b"user edit\n")
    result = _recover_journal(application.journal_path)
    assert result["state"] == "needs_review"
    assert (source / "main.py").read_bytes() == b"user edit\n"


@pytest.mark.parametrize("conflict", ["backup", "missing_run", "other_commit"])
def test_application_recovery_refuses_unverified_compensation(tmp_path, conflict):
    from src.work.service import apply_application, reconcile_journal

    application, source, _ = _application_fixture(tmp_path)
    apply_application(application)
    run = SimpleNamespace(id="run-1", kind="coding", status="awaiting_review", result={
        "source_path": str(source),
        "baseline_manifest": {"main.py": hashlib.sha256(b"original\n").hexdigest()},
        "candidate_manifest": {"main.py": hashlib.sha256(b"replacement\n").hexdigest()},
    })
    if conflict == "backup":
        (application.backup_dir / "original/main.py").write_bytes(b"corrupt")
    elif conflict == "other_commit":
        run.status = "succeeded"
        run.result.update(applied=True, backup_path="different")
    else:
        run = None
    assert reconcile_journal(application.journal_path, run) == "needs_review"
    assert (source / "main.py").read_bytes() == b"replacement\n"


async def test_worker_recovery_reconciles_application_journal(runtime_db, tmp_path):
    from src.runtime.worker import Worker
    from src.work.service import apply_application

    db, project = runtime_db
    application, source, data_dir = _application_fixture(tmp_path)
    apply_application(application)
    async with db.session() as session:
        run = ExecutionRun(id="run-1", project_id=project.id, kind="coding", status="awaiting_review", result={
            "source_path": str(source),
            "baseline_manifest": {"main.py": hashlib.sha256(b"original\n").hexdigest()},
            "candidate_manifest": {"main.py": hashlib.sha256(b"replacement\n").hexdigest()},
        })
        session.add(run)
        await session.commit()
    worker = Worker(db, data_dir=data_dir)
    worker.lock.acquire()
    try:
        assert await worker.recover_applications() == 1
    finally:
        worker.lock.release()
    async with db.session() as session:
        run = await session.get(ExecutionRun, "run-1")
        events = list(await session.scalars(select(RunEvent).where(RunEvent.run_id == "run-1")))
        assert run.status == "awaiting_review"
        assert any(event.type == "application_rolled_back" for event in events)
        assert (source / "main.py").read_bytes() == b"original\n"


def test_named_permissions_allow_ordinary_reads_and_only_workspace_writes(tmp_path):
    import sys

    from src.runtime.codex import permissions_profile

    profile = permissions_profile(tmp_path, writable=False)
    assert profile["filesystem"][str(tmp_path.resolve())] == "read"
    assert profile["filesystem"][str(__import__("pathlib").Path(sys.base_prefix).resolve())] == "read"
    assert profile["filesystem"][":root"] == "read"
    assert profile["network"]["enabled"] is False


def test_mixed_native_entries_cannot_smuggle_external_permissions(tmp_path):
    from src.runtime.queue import approval_within_boundary

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    run = ExecutionRun(permission_level=1, workspace_path=str(workspace))
    approval = Approval(
        kind="permissions",
        payload={
            "permissions": {
                "fileSystem": {
                    "write": [str(workspace)],
                    "entries": [
                        {"access": "write", "path": {"type": "path", "path": str(tmp_path / "outside")}}
                    ],
                }
            }
        },
    )
    assert approval_within_boundary(run, approval) is False


def test_native_entries_with_disabled_network_allow_only_workspace(tmp_path):
    from src.runtime.queue import approval_within_boundary

    run = ExecutionRun(permission_level=1, workspace_path=str(tmp_path))
    approval = Approval(
        kind="permissions",
        payload={
            "permissions": {
                "network": {"enabled": False},
                "fileSystem": {
                    "entries": [{"access": "write", "path": {"type": "path", "path": str(tmp_path)}}]
                },
            }
        },
    )
    assert approval_within_boundary(run, approval) is True
    approval.payload = {
        "permissions": {
            "fileSystem": {
                "entries": [{"access": "write", "path": {"type": "special", "value": {"kind": "root"}}}]
            }
        }
    }
    assert approval_within_boundary(run, approval) is False


async def test_cancelling_queued_exercise_updates_attempt(runtime_db):
    from src.runtime.queue import cancel_run, create_run

    database, project = runtime_db
    async with database.session() as session:
        space = await session.scalar(select(Space).where(Space.project_id == project.id))
        practice = Practice(project_id=project.id, space_id=space.id, title="test", instructions="")
        session.add(practice)
        await session.flush()
        attempt = PracticeAttempt(practice_id=practice.id, submission={"language": "python", "code": ""})
        session.add(attempt)
        await session.flush()
        run = await create_run(
            session, project.id, "exercise", {"practice_id": practice.id, "attempt_id": attempt.id}
        )
        await session.commit()
        await cancel_run(session, run.id)
        await session.commit()
        assert attempt.status == "cancelled"


async def test_run_details_expose_whether_a_permission_request_is_within_boundary(runtime_db):
    from src.runtime.router import get_run

    database, project = runtime_db
    async with database.session() as session:
        run = ExecutionRun(
            project_id=project.id, kind="coding", status="awaiting_approval", permission_level=1
        )
        session.add(run)
        await session.flush()
        approval = Approval(
            run_id=run.id,
            request_id="permission-request",
            kind="permissions",
            payload={
                "permissions": {
                    "fileSystem": {
                        "entries": [
                            {
                                "access": "write",
                                "path": {"type": "special", "value": {"kind": "root"}},
                            }
                        ]
                    }
                }
            },
        )
        session.add(approval)
        await session.commit()
        result = await get_run(run.id, session)
        assert result["approvals"][0]["can_accept"] is False
