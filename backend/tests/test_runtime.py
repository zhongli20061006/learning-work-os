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
        assert (await session.get(ExecutionRun, queued.id)).status == "queued"
        assert (await session.scalar(select(Approval))).status == "expired"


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


def test_named_permissions_only_allow_interpreter_and_workspace(tmp_path):
    import sys

    from src.runtime.codex import permissions_profile

    profile = permissions_profile(tmp_path, writable=False)
    assert profile["filesystem"][str(tmp_path.resolve())] == "read"
    assert profile["filesystem"][str(__import__("pathlib").Path(sys.base_prefix).resolve())] == "read"
    assert ":root" not in profile["filesystem"]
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
