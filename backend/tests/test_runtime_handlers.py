import json

import httpx
import pytest
from sqlalchemy import select

from src.database import Database
from src.materials.service import snapshot
from src.model_gateway.service import Gateway
from src.models import Artifact, Conversation, ExecutionRun, Exercise, Material, Message, Project, RunEvent
from src.runtime.queue import create_run
from src.runtime.worker import Worker


def provider_stream(text):
    events = [
        {"type": "response.output_text.delta", "delta": text},
        {
            "type": "response.completed",
            "response": {
                "id": "provider-1",
                "status": "completed",
                "output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}],
                "usage": {"input_tokens": 30, "output_tokens": 20},
            },
        },
    ]
    return "".join("event: " + event["type"] + "\ndata: " + json.dumps(event) + "\n\n" for event in events)


@pytest.fixture
async def db(tmp_path):
    database = Database(f"sqlite+aiosqlite:///{(tmp_path / 'handlers.db').as_posix()}")
    await database.create_tables()
    async with database.session() as session:
        project = Project(title="Learning", goal="Understand a module")
        session.add(project)
        await session.commit()
    yield database, project, tmp_path
    await database.close()


async def test_worker_model_chat_persists_reply_and_full_history(db):
    database, project, tmp_path = db
    async with database.session() as session:
        conversation = Conversation(project_id=project.id)
        session.add(conversation)
        await session.flush()
        session.add_all(
            [
                Message(conversation_id=conversation.id, role="user", content="first question"),
                Message(conversation_id=conversation.id, role="assistant", content="prior answer"),
                Message(conversation_id=conversation.id, role="user", content="follow up"),
            ]
        )
        run = await create_run(session, project.id, "chat", {"conversation_id": conversation.id})
        await session.commit()
    requests = []

    def response(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, text=provider_stream("A real transport answer."))

    gateway = Gateway(database, api_key="test", transport=httpx.MockTransport(response))
    worker = Worker(database, data_dir=tmp_path, gateway=gateway)
    assert await worker.claim() == run.id
    await worker.execute(run.id)
    async with database.session() as session:
        persisted = await session.get(ExecutionRun, run.id)
        assert persisted.status == "succeeded"
        assert await session.scalar(select(Message).where(Message.run_id == run.id))
    assert [item["content"] for item in requests[0]["input"]][1:] == [
        "first question",
        "prior answer",
        "follow up",
    ]


async def test_model_generated_exercise_keeps_solution_out_of_events_artifacts_and_result(db):
    database, project, tmp_path = db
    source = tmp_path / "source"
    source.mkdir()
    (source / "example.py").write_text("def double(value):\n    return value * 2\n")
    manifest, analysis = snapshot(source, tmp_path / "material")
    async with database.session() as session:
        material = Material(
            project_id=project.id,
            title="Code",
            source_path=str(source),
            snapshot_path=str(tmp_path / "material"),
            manifest=manifest,
            analysis=analysis,
        )
        session.add(material)
        await session.flush()
        run = await create_run(
            session, project.id, "exercise_generate", {"material_id": material.id, "path": "example.py"}
        )
        await session.commit()
    output = json.dumps(
        {
            "title": "Double",
            "instructions": "Implement doubling",
            "starter_code": "def double(value):\n    pass\n",
            "solution": "def double(value):\n    return value * 2 # SECRET_REFERENCE\n",
            "test_code": "import unittest\nfrom solution import double\nclass TestDouble(unittest.TestCase):\n    def test_value(self):\n        self.assertEqual(double(2), 4)\n",
        }
    )
    gateway = Gateway(
        database,
        api_key="test",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, text=provider_stream(output))),
    )
    worker = Worker(database, data_dir=tmp_path, gateway=gateway)
    await worker.claim()
    await worker.execute(run.id)
    async with database.session() as session:
        persisted = await session.get(ExecutionRun, run.id)
        exercise = await session.get(Exercise, persisted.result.get("exercise_id"))
        assert exercise and "SECRET_REFERENCE" in exercise.solution
        artifacts = list(await session.scalars(select(Artifact).where(Artifact.run_id == run.id)))
        events = list(await session.scalars(select(RunEvent).where(RunEvent.run_id == run.id)))
        assert "SECRET_REFERENCE" not in json.dumps(persisted.result)
        assert "SECRET_REFERENCE" not in "".join(artifact.content for artifact in artifacts)
        assert "SECRET_REFERENCE" not in json.dumps([event.payload for event in events])


async def test_worker_fails_execution_without_sandbox_instead_of_using_shell(db):
    database, project, tmp_path = db
    async with database.session() as session:
        run = await create_run(session, project.id, "coding", {})
        await session.commit()
    worker = Worker(database, data_dir=tmp_path)
    await worker.claim()
    await worker.execute(run.id)
    async with database.session() as session:
        persisted = await session.get(ExecutionRun, run.id)
        assert persisted.status == "failed"
        assert "sandbox" in persisted.error.lower()
        assert not persisted.workspace_path


def test_exit_zero_without_completed_unittest_report_is_failure():
    from src.runtime.handlers import completed_test_report

    executed = {"exit_code": 0, "stdout": "pretend all tests passed", "stderr": ""}
    report = completed_test_report(executed, "nonce-1")
    assert report["status"] == "failed"
    assert report["completed"] is False


def test_completed_unittest_report_requires_positive_tests_run_and_exit_zero():
    from src.runtime.handlers import completed_test_report

    report_line = 'LEARNING_OS_TEST_REPORT:nonce-1:{"discovered":2,"tests_run":2,"success":true,"failures":0,"errors":0}'
    assert (
        completed_test_report({"exit_code": 0, "stdout": report_line, "stderr": ""}, "nonce-1")["status"]
        == "passed"
    )
    assert (
        completed_test_report({"exit_code": 1, "stdout": report_line, "stderr": ""}, "nonce-1")["status"]
        == "failed"
    )
    assert (
        completed_test_report({"exit_code": 0, "stdout": report_line, "stderr": ""}, "wrong-nonce")["status"]
        == "failed"
    )


def test_candidate_manifest_binds_changed_files_and_deletions_to_final_bytes(tmp_path):
    import hashlib

    from src.runtime.handlers import candidate_manifest

    (tmp_path / "changed.py").write_bytes(b"final tested source\n")
    manifest = candidate_manifest(tmp_path, ["changed.py", "deleted.py"])
    assert manifest["changed.py"] == hashlib.sha256(b"final tested source\n").hexdigest()
    assert manifest["deleted.py"] is None


async def test_queued_chat_does_not_leak_future_user_messages(db):
    from src.runtime.handlers import model_input

    database, project, tmp_path = db
    async with database.session() as session:
        conversation = Conversation(project_id=project.id)
        session.add(conversation)
        await session.flush()
        trigger = Message(conversation_id=conversation.id, role="user", content="current question")
        session.add(trigger)
        await session.flush()
        run = await create_run(
            session, project.id, "chat", {"conversation_id": conversation.id, "message_id": trigger.id}
        )
        session.add(Message(conversation_id=conversation.id, role="user", content="FUTURE_MESSAGE"))
        await session.commit()
    request = await model_input(Worker(database, data_dir=tmp_path), run)
    assert "FUTURE_MESSAGE" not in json.dumps(request)


def test_entirely_skipped_suite_does_not_pass():
    from src.runtime.handlers import completed_test_report

    output = 'LEARNING_OS_TEST_REPORT:n:{"discovered":1,"tests_run":1,"success":true,"failures":0,"errors":0,"skipped":1}'
    assert completed_test_report({"exit_code": 0, "stdout": output, "stderr": ""}, "n")["status"] == "failed"
