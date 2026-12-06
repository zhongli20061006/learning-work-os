import asyncio
import json

import httpx
import pytest
from sqlalchemy import select

from src.agents.context import freeze_context
from src.database import Database
from src.identity.service import ensure_identity
from src.materials.service import snapshot
from src.model_gateway.service import Gateway
from src.models import (
    Artifact,
    ArtifactVersion,
    ExecutionRun,
    Material,
    Message,
    Practice,
    PracticeCodingConfig,
    Project,
    RunEvent,
    Session,
    Space,
    SpaceMaterial,
)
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
        _user, workspace = await ensure_identity(session)
        project = Project(workspace_id=workspace.id, title="Learning", goal="Understand a module")
        session.add(project)
        await session.commit()
    yield database, project, tmp_path
    await database.close()


async def test_worker_provider_timeout_fails_run_and_unblocks_next_queued_run(db, monkeypatch):
    from src.model_gateway import service
    from src.models import UsageRecord

    database, project, tmp_path = db
    monkeypatch.setattr(service, "PROVIDER_TOTAL_TIMEOUT_SECONDS", 0.05)
    async with database.session() as session:
        space = Space(project_id=project.id, name="Work", preset="work", capabilities=["work"])
        session.add(space)
        await session.flush()
        run = await create_run(session, project.id, "proposal", {"space_id": space.id, "goal": "first"})
        queued = await create_run(session, project.id, "proposal", {"space_id": space.id, "goal": "second"})
        await session.commit()

    class Keepalive(httpx.AsyncByteStream):
        async def __aiter__(self):
            while True:
                await asyncio.sleep(0.01)
                yield b": keep-alive\n\n"

    gateway = Gateway(database, api_key="test", transport=httpx.MockTransport(
        lambda request: httpx.Response(200, stream=Keepalive())))
    worker = Worker(database, data_dir=tmp_path, gateway=gateway)
    assert await worker.claim() == run.id
    await asyncio.wait_for(worker.execute(run.id), timeout=2)
    async with database.session() as session:
        persisted = await session.get(ExecutionRun, run.id)
        assert persisted.status == "failed"
        assert "总时限" in persisted.error
        events = list(await session.scalars(select(RunEvent).where(
            RunEvent.run_id == run.id).order_by(RunEvent.seq)))
        assert [item.type for item in events] == ["queued", "running", "context_egress_started", "failed"]
        record = await session.scalar(select(UsageRecord).where(UsageRecord.run_id == run.id))
        assert record.status == "unknown_usage"
        assert events[2].payload["request_id"] == record.request_id
        assert record.reserved_tokens > 0
    assert worker.active is None
    assert await worker.claim() == queued.id


async def test_worker_model_chat_persists_reply_and_full_history(b2_client):
    database = b2_client.b2_db
    project = await b2_client.post("/projects", json={"title": "Chat", "goal": "Freeze history"})
    assert project.status_code == 201, project.text
    spaces = (await b2_client.get(f"/projects/{project.json()['id']}/spaces")).json()
    space = next(item for item in spaces if "learning" in item["capabilities"])
    created = await b2_client.post(f"/spaces/{space['id']}/sessions", json={"title": "Chat"})
    assert created.status_code == 201, created.text
    theme = created.json()["session"]
    messages_url = f"/sessions/{theme['id']}/messages"
    requests = []

    def response(request):
        requests.append(json.loads(request.content))
        answer = "prior answer" if len(requests) == 1 else "follow-up answer"
        return httpx.Response(200, text=provider_stream(answer))

    gateway = Gateway(database, api_key="test", transport=httpx.MockTransport(response))
    worker = Worker(database, data_dir=b2_client.b2_data_dir, gateway=gateway)
    first = await b2_client.post(messages_url, json={
        "content": "first question", "request_id": "first", "expected_session_revision": theme["revision"],
    })
    assert first.status_code == 201, first.text
    first_run = first.json()["run"]["id"]
    assert await worker.claim() == first_run
    await worker.execute(first_run)

    follow = await b2_client.post(messages_url, json={
        "content": "follow up", "request_id": "follow", "expected_session_revision": theme["revision"],
    })
    assert follow.status_code == 201, follow.text
    run_id = follow.json()["run"]["id"]
    async with database.session() as session:
        queued = await session.get(ExecutionRun, run_id)
        session.add(Message(session_id=theme["id"], seq=4, context_snapshot_id=queued.context_snapshot_id,
                            role="user", content="future question"))
        await session.commit()
    assert await worker.claim() == run_id
    await worker.execute(run_id)
    async with database.session() as session:
        persisted = await session.get(ExecutionRun, run_id)
        assert persisted.status == "succeeded"
        reply = await session.scalar(select(Message).where(Message.run_id == run_id, Message.role == "assistant"))
        assert reply.content == "follow-up answer"
    assert [item["content"] for item in requests[1]["input"]][1:] == [
        "first question",
        "prior answer",
        "follow up",
    ]


async def test_model_generated_practice_keeps_solution_out_of_events_artifacts_and_result(db):
    database, project, tmp_path = db
    source = tmp_path / "source"
    source.mkdir()
    (source / "example.py").write_text("def double(value):\n    return value * 2\n")
    manifest, analysis = snapshot(source, tmp_path / "material")
    async with database.session() as session:
        space = Space(project_id=project.id, name="Learning", preset="learning", capabilities=["learning", "reading"])
        session.add(space)
        await session.flush()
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
        session.add(SpaceMaterial(space_id=space.id, material_id=material.id))
        snapshot_context = await freeze_context(session, project.id, space.id)
        run = await create_run(
            session, project.id, "exercise_generate",
            {"material_id": material.id, "space_id": space.id, "path": "example.py"},
            context_snapshot_id=snapshot_context.id,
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
        practice = await session.get(Practice, persisted.result.get("practice_id"))
        config = await session.get(PracticeCodingConfig, practice.id) if practice else None
        assert practice and config and "SECRET_REFERENCE" in config.solution
        artifacts = list(await session.scalars(select(Artifact).where(Artifact.source_run_id == run.id)))
        versions = [await session.get(ArtifactVersion, artifact.current_version_id) for artifact in artifacts]
        events = list(await session.scalars(select(RunEvent).where(RunEvent.run_id == run.id)))
        assert "SECRET_REFERENCE" not in json.dumps(persisted.result)
        assert "SECRET_REFERENCE" not in "".join(version.content or "" for version in versions)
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
    from src.runtime.domain_handlers import model_input

    database, project, tmp_path = db
    async with database.session() as session:
        space = Space(project_id=project.id, name="Learning", preset="learning", capabilities=["learning"])
        session.add(space)
        await session.flush()
        theme = Session(project_id=project.id, space_id=space.id, title="Chat", status="active",
                        revision=1, current_focus={"kind": "space", "space_id": space.id})
        session.add(theme)
        await session.flush()
        snapshot_context = await freeze_context(session, project.id, space.id, theme.id)
        trigger = Message(session_id=theme.id, seq=1, context_snapshot_id=snapshot_context.id,
                          request_id="current", role="user", content="current question")
        session.add(trigger)
        await session.flush()
        run = await create_run(
            session, project.id, "chat", {"message_id": trigger.id},
            session_id=theme.id, context_snapshot_id=snapshot_context.id,
        )
        session.add(Message(session_id=theme.id, seq=2, context_snapshot_id=snapshot_context.id,
                            request_id="future", role="user", content="FUTURE_MESSAGE"))
        await session.commit()
    request = await model_input(Worker(database, data_dir=tmp_path), run)
    assert "FUTURE_MESSAGE" not in json.dumps(request)


async def test_proposal_model_input_includes_bounded_selected_material_snapshot(db):
    from src.runtime.domain_handlers import model_input

    database, project, tmp_path = db
    source = tmp_path / "proposal-source"
    source.mkdir()
    content = "SOURCE_MARKER: selected project source\n" + ("material text " * 4_000)
    (source / "README.md").write_text(content, encoding="utf-8")
    manifest, analysis = snapshot(source, tmp_path / "proposal-material")

    async with database.session() as session:
        space = Space(
            project_id=project.id,
            name="Learning and reading",
            preset="learning",
            capabilities=["learning", "reading"],
        )
        session.add(space)
        await session.flush()
        material = Material(
            project_id=project.id,
            title="Selected source",
            source_path=str(source),
            snapshot_path=str(tmp_path / "proposal-material"),
            manifest=manifest,
            analysis=analysis,
        )
        session.add(material)
        await session.flush()
        session.add(SpaceMaterial(space_id=space.id, material_id=material.id))
        run = await create_run(
            session,
            project.id,
            "proposal",
            {
                "goal": "Propose a reviewable improvement based on the selected source.",
                "material_id": material.id,
                "space_id": space.id,
            },
        )
        await session.commit()

    payload = await model_input(Worker(database, data_dir=tmp_path), run)
    proposal_request = json.loads(payload["input"][-1]["content"])
    selected = proposal_request["source_material"]
    assert selected["title"] == "Selected source"
    assert selected["files"][0]["path"] == "README.md"
    assert "SOURCE_MARKER: selected project source" in selected["files"][0]["content_untrusted"]
    assert len(selected["files"][0]["content_untrusted"]) <= 32_000
    assert selected["files"][0]["truncated"] is True


def test_entirely_skipped_suite_does_not_pass():
    from src.runtime.handlers import completed_test_report

    output = 'LEARNING_OS_TEST_REPORT:n:{"discovered":1,"tests_run":1,"success":true,"failures":0,"errors":0,"skipped":1}'
    assert completed_test_report({"exit_code": 0, "stdout": output, "stderr": ""}, "n")["status"] == "failed"


def test_truncated_structured_output_keeps_the_complete_prefix():
    """A provider response cut off at max_output_tokens still carries usable content.

    The status is `incomplete` with `incomplete_details.reason = max_output_tokens`
    (DeepSeek Responses API contract). Discarding the whole response made ability-map
    generation fail with a generic error and no candidate, while the complete nodes
    were already present in the truncated prefix.
    """
    from src.runtime.domain_handlers import recover_truncated_structured_output

    content = (
        '{"goal":"g","nodes":['
        '{"client_key":"a","title":"A","objective":"oa"},'
        '{"client_key":"b","title":"B","objective":"ob"},'
        '{"client_key":"c","title":"C","objec'
    )
    response = {
        "id": "r-1",
        "status": "incomplete",
        "incomplete_details": {"reason": "max_output_tokens"},
        "output": [{"type": "message", "content": [{"type": "output_text", "text": content}]}],
    }
    recovered = recover_truncated_structured_output(response, limit=4096)
    assert recovered["goal"] == "g"
    assert [node["client_key"] for node in recovered["nodes"]] == ["a", "b"]
    assert recovered["_truncated"] is True


def test_truncated_output_without_usable_content_reports_the_limit():
    """When nothing parseable survives, the error must name the real cause."""
    from src.errors import AppError
    from src.runtime.domain_handlers import recover_truncated_structured_output

    response = {
        "id": "r-2",
        "status": "incomplete",
        "incomplete_details": {"reason": "max_output_tokens"},
        "output": [{"type": "message", "content": [{"type": "output_text", "text": '{"goal":"g","nodes":[{"tit'}]}],
    }
    with pytest.raises(AppError) as error:
        recover_truncated_structured_output(response, limit=4096)
    assert error.value.code == "MODEL_OUTPUT_TRUNCATED"
    assert "4096" in error.value.message


def test_content_filtered_response_is_not_reported_as_truncation():
    """`incomplete` for a content filter is a different cause and must stay distinct."""
    from src.errors import AppError
    from src.runtime.domain_handlers import recover_truncated_structured_output

    response = {
        "id": "r-3",
        "status": "incomplete",
        "incomplete_details": {"reason": "content_filter"},
        "output": [{"type": "message", "content": [{"type": "output_text", "text": '{"goal":"g","nodes":[]}'}]}],
    }
    with pytest.raises(AppError) as error:
        recover_truncated_structured_output(response, limit=4096)
    assert error.value.code == "MODEL_OUTPUT_INCOMPLETE"
    assert error.value.code != "MODEL_OUTPUT_TRUNCATED"


def test_graph_generate_salvages_a_truncated_candidate_and_reports_it():
    """Wiring check: the ability-map branch must use the recovery helper.

    Kept at source level so the behaviour above stays covered by the deterministic
    tests without driving a full provider stream.
    """
    import inspect

    from src.runtime import domain_handlers

    source = inspect.getsource(domain_handlers.handle_model)
    graph_branch = source.split('elif run.kind == "graph_generate":', 1)[1].split("elif run.kind ==", 1)[0]
    assert "recover_truncated_structured_output" in graph_branch


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ('路线如下 {"goal":"带 \\"引号\\" 和 {括号} 的目标","nested":{"ok":true}} 以上。', {
            "goal": '带 "引号" 和 {括号} 的目标', "nested": {"ok": True},
        }),
        ('外层 {无效}。\n\n这里是路线：\n```json\n{"goal":"线代"}\n```\n完成。', {
            "goal": "线代",
        }),
        ('前言\n```\n{"goal":"只用围栏"}\n```\n后记', {
            "goal": "只用围栏",
        }),
        (' ```text\n{"goal":"说明中的例子"}\n```\n正式路线：```json\n{"goal":"最终路线"}\n```', {
            "goal": "最终路线",
        }),
        ('前置 {错误 [} 后续 {"goal":"跳过不配对的括号"}', {"goal": "跳过不配对的括号"}),
        (' {"goal":"路线"} ', {"goal": "路线"}),
    ],
)
def test_structured_output_extracts_json_object(content, expected):
    from src.runtime.domain_handlers import parse_json_output

    assert parse_json_output(content) == expected


@pytest.mark.parametrize("content", [
    "没有路线",
    '[{"goal":"不要展开列表"}]',
    '"quoted {\\"ok\\": true}"',
    '前言\n```json\n[{"goal":"不要展开列表"}]\n```\n后记',
])
def test_structured_output_rejects_non_objects(content):
    from src.errors import AppError
    from src.runtime.domain_handlers import parse_json_output

    with pytest.raises(AppError) as error:
        parse_json_output(content)
    assert error.value.code == "MODEL_OUTPUT_INVALID"


def test_structured_output_repairs_unescaped_latex_backslashes():
    from src.errors import AppError
    from src.runtime.domain_handlers import parse_json_output

    raw = (
        "```json\n"
        '{"title": "向量与线性组合", '
        '"instructions": "计算 $\\vec{v} = 2\\vec{u}_1 + \\frac{1}{2}\\vec{u}_2$ 与 $\\begin{bmatrix}1 \\\\ 2\\end{bmatrix}$。", '
        '"prompt": "判断 $\\vec{a} \\cdot \\vec{b} \\neq 0$ 且 $\\vec{u} \\times \\vec{v} \\rightarrow \\text{正交}$"}\n'
        "```"
    )
    # Single-backslash LaTeX payload (as commonly emitted by LLMs in JSON strings)
    broken = raw.replace("\\\\", "\\")
    parsed = parse_json_output(broken)
    assert parsed["title"] == "向量与线性组合"
    assert "\\vec{v}" in parsed["instructions"]
    assert "\\frac{1}{2}" in parsed["instructions"]
    assert "\\begin{bmatrix}" in parsed["instructions"]
    assert "\\cdot" in parsed["prompt"]
    assert "\\neq" in parsed["prompt"]
    assert "\\times" in parsed["prompt"]
    assert "\\rightarrow" in parsed["prompt"]
    assert "\\text{正交}" in parsed["prompt"]

    # Valid JSON strings containing literal escapes are kept untouched on pass 1.
    valid = '{"note": "line1\\nline2\\tcol", "formula": "$\\\\vec{v}$"}'
    assert parse_json_output(valid) == {"note": "line1\nline2\tcol", "formula": "$\\vec{v}$"}

    # Unrecoverable broken JSON still fails and preserves underlying JSONDecodeError as __cause__.
    with pytest.raises(AppError) as error:
        parse_json_output('{"title": "unterminated string')
    assert error.value.code == "MODEL_OUTPUT_INVALID"
    assert isinstance(error.value.__cause__, json.JSONDecodeError)
