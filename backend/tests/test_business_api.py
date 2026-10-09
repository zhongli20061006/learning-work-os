import asyncio
import importlib
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from src.database import Database
from src.dependencies import get_session
from src.errors import AppError
from src.models import ExecutionRun, MemoryEntry, Task, UsageRecord


@pytest.fixture
async def business_client(tmp_path):
    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'business.db').as_posix()}")
    await db.create_tables()
    app = FastAPI()
    app.state.db = db
    app.state.settings = SimpleNamespace(data_dir=tmp_path / "data")
    for domain in ("projects", "memory", "learning", "materials", "work"):
        try:
            module = importlib.import_module(f"src.{domain}.router")
        except ModuleNotFoundError as exc:
            if exc.name not in {f"src.{domain}", f"src.{domain}.router"}:
                raise
            continue
        app.include_router(module.router, prefix="/api/v1")

    async def isolated_session():
        async with db.session() as session:
            yield session

    app.dependency_overrides[get_session] = isolated_session

    @app.exception_handler(AppError)
    async def app_error(_request, exc):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1") as client:
        client.business_db = db
        client.business_data_dir = tmp_path / "data"
        yield client
    await db.close()


async def project(client, title="Algorithms"):
    response = await client.post("/projects", json={"title": title, "goal": "Learn and deliver"})
    assert response.status_code == 201, response.text
    return response.json()


async def test_project_crud_and_overview(business_client):
    p = await project(business_client)
    overview = (await business_client.get(f"/projects/{p['id']}/overview")).json()
    assert overview["project"]["title"] == "Algorithms"
    assert set(overview) >= {
        "conversations",
        "roadmaps",
        "materials",
        "exercises",
        "proposals",
        "tasks",
        "memory_candidates",
        "memory_entries",
        "runs",
        "learning_states",
    }
    patch = await business_client.patch(f"/projects/{p['id']}", json={"title": "Changed", "stage": "work"})
    assert patch.status_code == 200
    assert patch.json()["stage"] == "work"
    assert len((await business_client.get("/projects")).json()) == 1
    assert (await business_client.delete(f"/projects/{p['id']}")).status_code == 204
    assert (await business_client.get(f"/projects/{p['id']}")).status_code == 404


async def test_project_deletion_removes_only_owned_snapshots_and_scrubs_private_model_payloads(
    business_client, tmp_path
):
    from uuid import uuid4

    p = await project(business_client)
    source = tmp_path / "original-source"
    source.mkdir()
    (source / "main.py").write_text("print('keep original')\n", encoding="utf-8")
    material = (await business_client.post(f"/projects/{p['id']}/materials/import", json={"path": str(source)})).json()
    run_id = str(uuid4())
    scratch = business_client.business_data_dir / "scratch" / run_id
    application = business_client.business_data_dir / "applications" / run_id
    scratch.mkdir(parents=True)
    application.mkdir(parents=True)
    (scratch / "solution.py").write_text("private submitted work\n", encoding="utf-8")
    (application / "source.py").write_text("private original backup\n", encoding="utf-8")
    async with business_client.business_db.session() as session:
        run = ExecutionRun(id=run_id, project_id=p["id"], kind="chat", status="failed")
        session.add(run)
        await session.flush()
        record = UsageRecord(
            request_id="verification-request",
            project_id=p["id"],
            run_id=run.id,
            purpose="chat",
            model="deepseek-flash",
            status="settled",
            request_payload={"input": "private source"},
            response_payload={"output_text": "private source-derived response"},
        )
        session.add(record)
        await session.commit()
        usage_id = record.id
    assert (
        await business_client.delete(f"/projects/{p['id']}")
    ).status_code == 204
    assert not (tmp_path / "data" / "materials" / material["id"]).exists()
    assert not scratch.exists()
    assert not application.exists()
    assert (source / "main.py").read_text(encoding="utf-8") == "print('keep original')\n"
    async with business_client.business_db.session() as session:
        record = await session.get(UsageRecord, usage_id)
        assert record.request_payload == {}
        assert record.response_payload == {}


async def test_memory_confirmation_is_idempotent_and_edits_have_history(business_client):
    p = await project(business_client)
    candidate = (
        await business_client.post(
            f"/projects/{p['id']}/memory-candidates",
            json={"layer": "learning", "content": "Prefer examples", "source": "user"},
        )
    ).json()
    decision = f"/memory-candidates/{candidate['id']}/decision"
    first = await business_client.post(decision, json={"decision": "confirm"})
    assert first.status_code == 200
    second = await business_client.post(decision, json={"decision": "confirm"})
    assert second.status_code == 200
    overview = (await business_client.get(f"/projects/{p['id']}/overview")).json()
    assert len(overview["memory_entries"]) == 1
    entry = overview["memory_entries"][0]
    edited = (
        await business_client.patch(f"/memory/{entry['id']}", json={"content": "Prefer runnable examples"})
    ).json()
    assert edited["history"][0]["content"] == "Prefer examples"
    assert (await business_client.post(decision, json={"decision": "reject"})).status_code == 409
    assert (await business_client.delete(f"/memory/{entry['id']}")).status_code == 204
    assert (await business_client.post(decision, json={"decision": "confirm"})).status_code == 200
    overview = (await business_client.get(f"/projects/{p['id']}/overview")).json()
    assert overview["memory_entries"] == []
    async with business_client.business_db.session() as session:
        entries = list(await session.scalars(select(MemoryEntry)))
        assert len(entries) == 1 and entries[0].deleted


async def test_roadmap_versions_and_learning_states_require_known_nodes(business_client):
    p = await project(business_client)
    url = f"/projects/{p['id']}/roadmaps"
    first = await business_client.post(
        url,
        json={"title": "Basics", "nodes": [{"id": "n1", "title": "Functions", "description": "Practice"}]},
    )
    assert first.status_code == 201
    second = await business_client.post(
        url, json={"title": "Advanced", "nodes": [{"id": "n2", "title": "Recursion", "description": ""}]}
    )
    assert second.status_code == 201
    a, b = first.json(), second.json()
    assert (a["version"], b["version"]) == (1, 2)
    for item in (a, b, a):
        assert (
            await business_client.post(f"/roadmaps/{item['id']}/decision", json={"decision": "confirm"})
        ).status_code == 200
    current = (await business_client.get(f"/projects/{p['id']}")).json()
    assert current["active_roadmap_id"] == b["id"]
    unknown = await business_client.post(
        f"/projects/{p['id']}/learning-states", json={"node_id": "missing", "status": "mastered", "notes": ""}
    )
    assert unknown.status_code == 404
    for status in ("in_progress", "mastered"):
        state = await business_client.post(
            f"/projects/{p['id']}/learning-states",
            json={"node_id": "n2", "status": status, "notes": "Tested"},
        )
        assert state.status_code == 200
    overview = (await business_client.get(f"/projects/{p['id']}/overview")).json()
    assert len(overview["learning_states"]) == 1
    assert overview["learning_states"][0]["status"] == "mastered"


async def test_exercise_solution_hidden_and_attempt_is_a_real_queued_run(business_client):
    p = await project(business_client)
    created = await business_client.post(
        f"/projects/{p['id']}/exercises",
        json={
            "title": "Add",
            "instructions": "Implement add",
            "starter_code": "def add(a,b): pass",
            "solution": "def add(a,b): return a+b",
            "test_code": "assert add(1,2)==3",
        },
    )
    assert created.status_code == 201
    exercise = created.json()
    assert "solution" not in exercise
    overview = (await business_client.get(f"/projects/{p['id']}/overview")).json()
    assert "solution" not in overview["exercises"][0]
    solution = (await business_client.get(f"/exercises/{exercise['id']}/solution")).json()
    assert solution["solution"] == "def add(a,b): return a+b"
    attempted = await business_client.post(
        f"/exercises/{exercise['id']}/attempts", json={"code": "def add(a,b): return a+b"}
    )
    assert attempted.status_code == 201
    payload = attempted.json()
    assert payload["attempt"]["status"] == "queued"
    assert payload["run"]["kind"] == "exercise"
    assert payload["run"]["input_data"]["attempt_id"] == payload["attempt"]["id"]
    async with business_client.business_db.session() as session:
        assert (await session.get(ExecutionRun, payload["run"]["id"])).status == "queued"


async def test_proposal_confirmation_has_one_task_and_coding_run_links_task(business_client):
    p = await project(business_client)
    created = await business_client.post(
        f"/projects/{p['id']}/proposals",
        json={
            "title": "Add examples",
            "goal": "Improve docs",
            "background": "",
            "hypothesis": "Examples help",
            "method": "Write examples",
            "risks": "",
            "acceptance_criteria": "README includes runnable example",
        },
    )
    assert created.status_code == 201
    proposal = created.json()
    for _ in range(2):
        confirmed = await business_client.post(
            f"/proposals/{proposal['id']}/decision", json={"decision": "confirm"}
        )
        assert confirmed.status_code == 200
        tasks = confirmed.json()["tasks"]
        assert len(tasks) == 1
    assert (
        await business_client.patch(f"/proposals/{proposal['id']}", json={"title": "Changed"})
    ).status_code == 409
    launched = await business_client.post(f"/tasks/{tasks[0]['id']}/runs", json={"permission_level": 0})
    assert launched.status_code == 201
    assert launched.json()["task_id"] == tasks[0]["id"]
    assert launched.json()["kind"] == "coding"
    async with business_client.business_db.session() as session:
        assert len(list(await session.scalars(select(Task)))) == 1


async def test_material_import_is_snapshot_filters_secrets_and_has_ast_citations(business_client, tmp_path):
    p = await project(business_client)
    source = tmp_path / "source"
    source.mkdir()
    (source / "main.py").write_text(
        "def helper():\n    return 1\n\ndef main():\n    return helper()\n", encoding="utf-8"
    )
    (source / ".env").write_text("API_KEY=secret", encoding="utf-8")
    (source / "image.png").write_bytes(b"\x00\xffPNG")
    imported = await business_client.post(f"/projects/{p['id']}/materials/import", json={"path": str(source)})
    assert imported.status_code == 201, imported.text
    material = imported.json()
    files = (await business_client.get(f"/materials/{material['id']}/files")).json()
    assert [item["path"] for item in files] == ["main.py"]
    (source / "main.py").write_text("changed", encoding="utf-8")
    result = await business_client.get(f"/materials/{material['id']}/file", params={"path": "main.py"})
    assert result.status_code == 200
    assert "def helper" in result.json()["content"]
    analysis = result.json()["analysis"]
    assert any(item["name"] == "helper" and item["start_line"] == 1 for item in analysis["symbols"])
    assert any(item["callee"] == "helper" and item["line"] == 5 for item in analysis["calls"])
    traversal = await business_client.get(f"/materials/{material['id']}/file", params={"path": "../.env"})
    assert traversal.status_code in {400, 404}
    annotation = await business_client.post(
        f"/materials/{material['id']}/annotations",
        json={"path": "main.py", "start_line": 1, "end_line": 2, "note": "Helper"},
    )
    assert annotation.status_code == 201
    invalid = await business_client.post(
        f"/materials/{material['id']}/annotations",
        json={"path": "main.py", "start_line": 1, "end_line": 500, "note": "invalid"},
    )
    assert invalid.status_code == 400


async def test_conversation_message_creates_chat_run(business_client):
    p = await project(business_client)
    created = await business_client.post(
        f"/projects/{p['id']}/conversations", json={"title": "Question", "mode": "learning"}
    )
    assert created.status_code == 201
    conversation = created.json()
    sent = await business_client.post(
        f"/conversations/{conversation['id']}/messages", json={"content": "Explain recursion"}
    )
    assert sent.status_code == 201
    assert sent.json()["run"]["kind"] == "chat"
    assert sent.json()["run"]["input_data"]["conversation_id"] == conversation["id"]
    messages = (await business_client.get(f"/conversations/{conversation['id']}/messages")).json()
    assert len(messages) == 1 and messages[0]["role"] == "user"


async def reviewable_run(client, tmp_path):
    import hashlib

    p = await project(client)
    source = tmp_path / "accept-source"
    source.mkdir()
    (source / "main.py").write_text("original\n", encoding="utf-8")
    (source / "other.py").write_text("unchanged\n", encoding="utf-8")
    material = (await client.post(f"/projects/{p['id']}/materials/import", json={"path": str(source)})).json()
    proposal = (
        await client.post(
            f"/projects/{p['id']}/proposals",
            json={
                "title": "Change",
                "goal": "Change source",
                "acceptance_criteria": "Works",
                "material_id": material["id"],
            },
        )
    ).json()
    task = (await client.post(f"/proposals/{proposal['id']}/decision", json={"decision": "confirm"})).json()[
        "tasks"
    ][0]
    workspace = client.business_data_dir / "workspaces" / "isolated"
    workspace.mkdir(parents=True)
    (workspace / "main.py").write_text("modified\n", encoding="utf-8")
    (workspace / "other.py").write_text("unchanged\n", encoding="utf-8")
    async with client.business_db.session() as session:
        run = ExecutionRun(
            project_id=p["id"],
            task_id=task["id"],
            kind="coding",
            status="awaiting_review",
            permission_level=1,
            workspace_path=str(workspace),
            result={
                "source_path": str(source),
                "workspace_path": str(workspace),
                "baseline_manifest": {path: entry["sha256"] for path, entry in material["manifest"].items()},
                "changed_files": ["main.py"],
                "candidate_manifest": {"main.py": hashlib.sha256((workspace / "main.py").read_bytes()).hexdigest()},
            },
        )
        session.add(run)
        await session.commit()
        run_id = run.id
    return run_id, source, workspace, task["id"]


async def test_acceptance_applies_after_confirmation_and_is_idempotent(business_client, tmp_path):
    run_id, source, _workspace, task_id = await reviewable_run(business_client, tmp_path)
    assert (source / "main.py").read_text() == "original\n"
    for _ in range(2):
        accepted = await business_client.post(f"/runs/{run_id}/accept", json={"apply": True})
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["status"] == "succeeded"
    assert (source / "main.py").read_text() == "modified\n"
    async with business_client.business_db.session() as session:
        task = await session.get(Task, task_id)
        assert task.status == "done"
    backups = list((business_client.business_data_dir / "applications").rglob("main.py"))
    assert any(path.read_text() == "original\n" for path in backups)


async def test_acceptance_preflights_all_original_hashes_before_any_write(business_client, tmp_path):
    run_id, source, _workspace, _task_id = await reviewable_run(business_client, tmp_path)
    (source / "other.py").write_text("user edit\n", encoding="utf-8")
    accepted = await business_client.post(f"/runs/{run_id}/accept", json={"apply": True})
    assert accepted.status_code == 409
    assert (source / "main.py").read_text() == "original\n"
    assert (source / "other.py").read_text() == "user edit\n"


async def test_acceptance_rejects_workspace_changes_after_review(business_client, tmp_path):
    run_id, source, workspace, _task_id = await reviewable_run(business_client, tmp_path)
    (workspace / "main.py").write_text("not present in the reviewed diff\n", encoding="utf-8")
    accepted = await business_client.post(f"/runs/{run_id}/accept", json={"apply": True})
    assert accepted.status_code == 409
    assert accepted.json()["error"]["code"] == "RESULT_CONFLICT"
    assert (source / "main.py").read_text() == "original\n"


async def test_acceptance_rejects_changed_path_traversal(business_client, tmp_path):
    run_id, source, _workspace, _task_id = await reviewable_run(business_client, tmp_path)
    async with business_client.business_db.session() as session:
        run = await session.get(ExecutionRun, run_id)
        run.result = {**run.result, "changed_files": ["../escape.py"]}
        await session.commit()
    accepted = await business_client.post(f"/runs/{run_id}/accept", json={"apply": True})
    assert accepted.status_code == 400
    assert (source / "main.py").read_text() == "original\n"


async def test_acceptance_rolls_back_prior_files_when_later_replace_fails(
    business_client, tmp_path, monkeypatch
):
    import hashlib

    from src.work import service as work_service

    run_id, source, workspace, task_id = await reviewable_run(business_client, tmp_path)
    (workspace / "other.py").write_text("second modification\n", encoding="utf-8")
    async with business_client.business_db.session() as session:
        run = await session.get(ExecutionRun, run_id)
        run.result = {**run.result, "changed_files": ["main.py", "other.py"], "candidate_manifest": {
            path: hashlib.sha256((workspace / path).read_bytes()).hexdigest()
            for path in ["main.py", "other.py"]
        }}
        await session.commit()
    original_replace = work_service.os.replace
    failed = False

    def fail_second_replace(temporary, target):
        nonlocal failed
        if str(target) == str(source / "other.py") and not failed:
            failed = True
            raise OSError("Disk failure during second file replacement")
        return original_replace(temporary, target)

    monkeypatch.setattr(work_service.os, "replace", fail_second_replace)
    accepted = await business_client.post(f"/runs/{run_id}/accept", json={"apply": True})
    assert accepted.status_code == 500
    assert failed
    assert (source / "main.py").read_text() == "original\n"
    assert (source / "other.py").read_text() == "unchanged\n"
    async with business_client.business_db.session() as session:
        assert (await session.get(ExecutionRun, run_id)).status == "awaiting_review"
        assert (await session.get(Task, task_id)).status != "done"


async def test_concurrent_memory_edits_preserve_every_previous_value(business_client):
    p = await project(business_client)
    candidate = (
        await business_client.post(
            f"/projects/{p['id']}/memory-candidates", json={"layer": "personal", "content": "initial"}
        )
    ).json()
    assert (
        await business_client.post(
            f"/memory-candidates/{candidate['id']}/decision", json={"decision": "confirm"}
        )
    ).status_code == 200
    memory_id = (await business_client.get(f"/projects/{p['id']}/overview")).json()["memory_entries"][0]["id"]
    responses = await asyncio.gather(
        *(
            business_client.patch(f"/memory/{memory_id}", json={"content": f"edit-{number}"})
            for number in range(8)
        )
    )
    assert all(response.status_code == 200 for response in responses)
    entry = (await business_client.get(f"/projects/{p['id']}/overview")).json()["memory_entries"][0]
    assert len(entry["history"]) == 8
    assert {entry["content"], *(item["content"] for item in entry["history"])} == {
        "initial",
        *(f"edit-{number}" for number in range(8)),
    }


async def test_concurrent_roadmap_creations_allocate_distinct_versions(business_client):
    p = await project(business_client)
    responses = await asyncio.gather(
        *(
            business_client.post(
                f"/projects/{p['id']}/roadmaps",
                json={"title": f"Version {number}", "nodes": [{"id": f"node-{number}", "title": "Node"}]},
            )
            for number in range(5)
        )
    )
    assert all(response.status_code == 201 for response in responses)
    assert sorted(response.json()["version"] for response in responses) == [1, 2, 3, 4, 5]


async def test_whitespace_only_prose_and_code_inputs_are_rejected(business_client):
    p = await project(business_client)
    response = await business_client.post(
        f"/projects/{p['id']}/proposals",
        json={"title": "Valid", "goal": "   ", "acceptance_criteria": "Works"},
    )
    assert response.status_code == 422
    response = await business_client.post(f"/projects/{p['id']}/roadmaps/generate", json={"goal": "\n\t"})
    assert response.status_code == 422
    response = await business_client.post(
        f"/projects/{p['id']}/exercises",
        json={"title": "Valid", "instructions": "   ", "solution": " \n", "test_code": "\t"},
    )
    assert response.status_code == 422


async def test_material_snapshot_tampering_is_detected(business_client, tmp_path):
    p = await project(business_client)
    source = tmp_path / "tamper-source"
    source.mkdir()
    (source / "main.py").write_text("print(1)\n", encoding="utf-8")
    material = (
        await business_client.post(f"/projects/{p['id']}/materials/import", json={"path": str(source)})
    ).json()
    from pathlib import Path

    (Path(material["snapshot_path"]) / "main.py").write_text("tampered\n", encoding="utf-8")
    read = await business_client.get(f"/materials/{material['id']}/file", params={"path": "main.py"})
    assert read.status_code == 409
    explained = await business_client.post(
        f"/materials/{material['id']}/explain",
        json={"path": "main.py", "start_line": 1, "end_line": 1, "question": "Explain"},
    )
    assert explained.status_code == 409


async def test_material_import_filters_embedded_secrets_and_dependency_trees(business_client, tmp_path):
    p = await project(business_client)
    source = tmp_path / "filter-source"
    source.mkdir()
    (source / "main.py").write_text("print(1)\n", encoding="utf-8")
    (source / "keys.py").write_text('API_KEY="sk-abcdefghijklmnopqrstuvwxyz0123456789"\n', encoding="utf-8")
    (source / "credentials.json").write_text('{"credential":"private"}', encoding="utf-8")
    dependency = source / "node_modules"
    dependency.mkdir()
    (dependency / "dep.js").write_text("hidden\n", encoding="utf-8")
    material = (
        await business_client.post(f"/projects/{p['id']}/materials/import", json={"path": str(source)})
    ).json()
    assert set(material["manifest"]) == {"main.py"}


async def test_generation_endpoints_queue_with_source_context(business_client, tmp_path):
    p = await project(business_client)
    roadmap = await business_client.post(
        f"/projects/{p['id']}/roadmaps/generate", json={"goal": "Learn functions"}
    )
    assert roadmap.status_code == 201
    assert roadmap.json()["kind"] == "roadmap"
    source = tmp_path / "generation-source"
    source.mkdir()
    (source / "main.py").write_text("print(1)\n", encoding="utf-8")
    material = (
        await business_client.post(f"/projects/{p['id']}/materials/import", json={"path": str(source)})
    ).json()
    proposal = await business_client.post(
        f"/projects/{p['id']}/proposals/generate",
        json={"goal": "Improve code", "material_id": material["id"]},
    )
    assert proposal.status_code == 201
    assert proposal.json()["kind"] == "proposal"
    explanation = await business_client.post(
        f"/materials/{material['id']}/explain",
        json={"path": "main.py", "start_line": 1, "end_line": 1, "question": "Why print?"},
    )
    assert explanation.status_code == 201
    assert explanation.json()["input_data"]["material_id"] == material["id"]
    exercise = (
        await business_client.post(
            f"/projects/{p['id']}/exercises",
            json={
                "title": "Print",
                "instructions": "Print 1",
                "solution": "print(1)",
                "test_code": "assert True",
            },
        )
    ).json()
    hint = await business_client.post(
        f"/exercises/{exercise['id']}/hint", json={"code": "print(2)", "level": 2}
    )
    assert hint.status_code == 201
    assert hint.json()["input_data"]["level"] == 2


async def test_material_import_filters_json_and_unquoted_yaml_credentials(business_client, tmp_path):
    p = await project(business_client)
    source = tmp_path / "structured-secret-source"
    source.mkdir()
    (source / "main.py").write_text("print(1)\n", encoding="utf-8")
    (source / "config.json").write_text('{"api_key":"synthetic-long-private-token"}', encoding="utf-8")
    (source / "config.yaml").write_text("api_key: synthetic-long-private-token\n", encoding="utf-8")
    material = (
        await business_client.post(f"/projects/{p['id']}/materials/import", json={"path": str(source)})
    ).json()
    assert set(material["manifest"]) == {"main.py"}


async def test_acceptance_applies_new_and_deleted_files(business_client, tmp_path):
    import hashlib

    run_id, source, workspace, _task_id = await reviewable_run(business_client, tmp_path)
    (workspace / "main.py").unlink()
    (workspace / "docs").mkdir()
    (workspace / "docs" / "example.md").write_text("New documented example\n", encoding="utf-8")
    async with business_client.business_db.session() as session:
        run = await session.get(ExecutionRun, run_id)
        run.result = {**run.result, "changed_files": ["main.py", "docs/example.md"], "candidate_manifest": {
            "main.py": None,
            "docs/example.md": hashlib.sha256((workspace / "docs" / "example.md").read_bytes()).hexdigest(),
        }}
        await session.commit()
    accepted = await business_client.post(f"/runs/{run_id}/accept", json={"apply": True})
    assert accepted.status_code == 200, accepted.text
    assert not (source / "main.py").exists()
    assert (source / "docs" / "example.md").read_text() == "New documented example\n"


async def test_personal_memory_is_shared_across_projects_but_project_memory_is_scoped(business_client):
    first = await project(business_client, "First")
    second = await project(business_client, "Second")
    for layer in ("personal", "project"):
        candidate = (
            await business_client.post(
                f"/projects/{first['id']}/memory-candidates",
                json={"layer": layer, "content": f"{layer} knowledge"},
            )
        ).json()
        assert (
            await business_client.post(
                f"/memory-candidates/{candidate['id']}/decision", json={"decision": "confirm"}
            )
        ).status_code == 200
    overview = (await business_client.get(f"/projects/{second['id']}/overview")).json()
    assert [item["layer"] for item in overview["memory_entries"]] == ["personal"]


async def test_material_exercise_generation_queues_snapshot_context_and_validates_path(
    business_client, tmp_path
):
    p = await project(business_client)
    source = tmp_path / "project-exercise-source"
    source.mkdir()
    (source / "main.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    material = (
        await business_client.post(f"/projects/{p['id']}/materials/import", json={"path": str(source)})
    ).json()
    response = await business_client.post(
        f"/materials/{material['id']}/exercises/generate",
        json={"path": "main.py", "goal": "Practice addition"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["kind"] == "exercise_generate"
    assert response.json()["input_data"] == {
        "material_id": material["id"],
        "path": "main.py",
        "goal": "Practice addition",
    }
    invalid = await business_client.post(
        f"/materials/{material['id']}/exercises/generate", json={"path": "../outside.py"}
    )
    assert invalid.status_code == 400


async def test_project_stage_accepts_all_product_stages_without_creating_conversations(business_client):
    p = await project(business_client)
    for stage in ("learning", "exploration", "prototype", "work", "completed"):
        response = await business_client.patch(f"/projects/{p['id']}", json={"stage": stage})
        assert response.status_code == 200, response.text
        assert response.json()["stage"] == stage
    overview = (await business_client.get(f"/projects/{p['id']}/overview")).json()
    assert overview["conversations"] == []


async def test_personal_memory_survives_source_project_deletion_and_remains_editable(business_client):
    first = await project(business_client, "Original")
    second = await project(business_client, "Remaining")
    for layer in ("personal", "project"):
        candidate = (
            await business_client.post(
                f"/projects/{first['id']}/memory-candidates",
                json={"layer": layer, "content": f"{layer} memory"},
            )
        ).json()
        assert (
            await business_client.post(
                f"/memory-candidates/{candidate['id']}/decision", json={"decision": "confirm"}
            )
        ).status_code == 200
    assert (await business_client.delete(f"/projects/{first['id']}")).status_code == 204
    overview = (await business_client.get(f"/projects/{second['id']}/overview")).json()
    assert len(overview["memory_entries"]) == 1
    entry = overview["memory_entries"][0]
    assert entry["layer"] == "personal" and entry["project_id"] is None
    edited = await business_client.patch(f"/memory/{entry['id']}", json={"content": "Independent memory"})
    assert edited.status_code == 200
    assert len(edited.json()["history"]) == 1
    assert (await business_client.delete(f"/memory/{entry['id']}")).status_code == 204
    async with business_client.business_db.session() as session:
        entries = list(await session.scalars(select(MemoryEntry)))
        assert len(entries) == 1 and entries[0].deleted
