"""Business API contracts for the object-driven local workspace."""

import importlib
import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from src.database import Database
from src.dependencies import get_session
from src.errors import AppError
from src.models import Artifact, ArtifactVersion, ExecutionRun, MemoryEntry, Task, UsageRecord


@pytest.fixture
async def business_client(tmp_path):
    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'business.db').as_posix()}")
    await db.create_tables()
    app = FastAPI()
    app.state.db = db
    app.state.settings = SimpleNamespace(data_dir=tmp_path / "data")
    for domain in (
        "identity", "projects", "spaces", "sessions", "learning", "practices",
        "materials", "memory", "work", "navigator", "runtime", "model_gateway",
    ):
        app.include_router(importlib.import_module(f"src.{domain}.router").router, prefix="/api/v1")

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


async def spaces(client, project_id):
    return (await client.get(f"/projects/{project_id}/spaces")).json()


async def import_material(client, project_id, path):
    result = await client.post(f"/projects/{project_id}/materials/import", json={"path": str(path)})
    assert result.status_code == 201, result.text
    return result.json()


async def confirmed_task(client, project_id, source_space, delivery_space, material_id):
    proposal_response = await client.post(f"/projects/{project_id}/proposals", json={
        "space_id": source_space["id"], "title": "Change source", "goal": "Improve the module",
        "acceptance_criteria": "All checks pass", "material_id": material_id,
    })
    assert proposal_response.status_code == 201, proposal_response.text
    proposal = proposal_response.json()
    response = await client.post(f"/proposals/{proposal['id']}/decision", json={
        "decision": "confirm", "expected_version": proposal["version"],
        "delivery_space_id": delivery_space["id"],
    })
    assert response.status_code == 200, response.text
    task = response.json()["tasks"][0]
    assert task["creation_kind"] == "proposal" and task["origin"] == "proposal"
    assert task["workspace_id"] and task["revision"] == 1
    assert task["project_id"] == project_id and task["space_id"] == delivery_space["id"]
    return response.json()["proposal"], task


async def test_project_overview_and_default_spaces_expose_domain_objects(business_client):
    item = await project(business_client)
    overview = await business_client.get(f"/projects/{item['id']}/overview")
    assert overview.status_code == 200, overview.text
    body = overview.json()
    assert body["project"]["title"] == "Algorithms"
    assert {"spaces", "recent_sessions", "graphs", "practices", "artifacts", "memory_entries"} <= body.keys()
    assert "conversations" not in body and "roadmaps" not in body
    spaces_list = await spaces(business_client, item["id"])
    assert [space["capabilities"] for space in spaces_list] == [["learning", "reading"], ["work", "reading"]]
    detail = await business_client.get(f"/spaces/{spaces_list[0]['id']}/overview")
    assert detail.status_code == 200 and detail.json()["space"]["id"] == spaces_list[0]["id"]
    assert (await business_client.patch(f"/projects/{item['id']}", json={"stage": "prototype"})).json()["stage"] == "prototype"
    assert (await business_client.delete(f"/projects/{item['id']}" )).status_code == 204


async def test_foreign_workspace_domain_reads_and_writes_are_rejected(business_client):
    from src.models import (
        Material,
        MemoryCandidate,
        MemoryEntry,
        Practice,
        PracticeCodingConfig,
        Project,
        Space,
        Workspace,
    )

    owned = await project(business_client, "Owned")
    async with business_client.business_db.session() as db:
        current = await db.get(Project, owned["id"])
        foreign_workspace = Workspace(owner_user_id=(await db.get(Workspace, current.workspace_id)).owner_user_id,
                                      name="Foreign workspace")
        db.add(foreign_workspace)
        await db.flush()
        foreign = Project(workspace_id=foreign_workspace.id, title="Private", goal="secret")
        db.add(foreign)
        await db.flush()
        foreign_space = Space(project_id=foreign.id, name="Private Space", capabilities=["learning"])
        material = Material(project_id=foreign.id, title="Private Material", source_path="", snapshot_path="", manifest={})
        db.add(foreign_space)
        await db.flush()
        practice = Practice(project_id=foreign.id, space_id=foreign_space.id, title="Private Practice",
                            instructions="hidden", type="coding", source="manual")
        db.add_all([material, practice])
        await db.flush()
        db.add(PracticeCodingConfig(practice_id=practice.id, language="python", runner="python-unittest",
                                    starter_code="", solution="private", test_code=""))
        candidate = MemoryCandidate(project_id=foreign.id, workspace_id=foreign_workspace.id,
                                    layer="project", content="private memory", source="user", status="pending")
        db.add(candidate)
        await db.flush()
        entry = MemoryEntry(project_id=foreign.id, workspace_id=foreign_workspace.id,
                            layer="project", content="private entry", source="user", candidate_id=candidate.id)
        db.add(entry)
        await db.commit()
        foreign_ids = {
            "project": foreign.id,
            "space": foreign_space.id,
            "material": material.id,
            "practice": practice.id,
            "candidate": candidate.id,
            "memory": entry.id,
        }

    assert (await business_client.get("/projects")).json() == [owned]
    assert (await business_client.get(f"/projects/{foreign_ids['project']}")).status_code == 404
    assert (await business_client.patch(f"/projects/{foreign_ids['project']}", json={"title": "forged"})).status_code == 404
    assert (await business_client.get(f"/projects/{foreign_ids['project']}/spaces")).status_code == 404
    assert (await business_client.post(f"/projects/{foreign_ids['project']}/spaces", json={"name": "forged"})).status_code == 404
    assert (await business_client.get(f"/spaces/{foreign_ids['space']}")).status_code == 404
    assert (await business_client.patch(f"/spaces/{foreign_ids['space']}", json={"name": "forged", "expected_revision": 1})).status_code == 404
    for suffix in ("files", "annotations"):
        assert (await business_client.get(f"/materials/{foreign_ids['material']}/{suffix}")).status_code == 404
    assert (await business_client.get(f"/practices/{foreign_ids['practice']}")).status_code == 404
    assert (await business_client.get(f"/practices/{foreign_ids['practice']}/solution")).status_code == 404
    assert (await business_client.get(f"/practices/{foreign_ids['practice']}/attempts")).status_code == 404
    assert (await business_client.post(f"/practices/{foreign_ids['practice']}/attempts", json={
        "submission": {"language": "python", "code": ""},
    })).status_code == 404
    assert (await business_client.post(f"/practices/{foreign_ids['practice']}/hint", json={
        "code": "", "level": 1,
    })).status_code == 404
    assert (await business_client.get(f"/projects/{foreign_ids['project']}/memory-candidates")).status_code == 404
    assert (await business_client.get(f"/projects/{foreign_ids['project']}/memory")).status_code == 404
    assert (await business_client.post(f"/memory-candidates/{foreign_ids['candidate']}/decision",
                                       json={"decision": "confirm", "expected_revision": 1, "request_id": "foreign"})).status_code == 404
    assert (await business_client.patch(f"/memory/{foreign_ids['memory']}",
                                        json={"content": "forged", "expected_revision": 1, "request_id": "foreign"})).status_code == 404
    assert (await business_client.delete(f"/memory/{foreign_ids['memory']}",
                                         params={"expected_revision": 1, "request_id": "foreign"})).status_code == 404
    assert (await business_client.post(f"/projects/{foreign_ids['project']}/navigator",
                                       json={"request_id": "foreign"})).status_code == 404
    assert (await business_client.get(f"/projects/{foreign_ids['project']}/navigator")).status_code == 404


async def test_memory_requires_confirmation_and_delete_scrubs_retained_content(business_client):
    first, second = await project(business_client), await project(business_client, "Second")
    pending = await business_client.post(f"/projects/{first['id']}/memory-candidates", json={
        "layer": "project", "content": "Project memory", "request_id": "project-memory",
    })
    personal = await business_client.post(f"/projects/{first['id']}/memory-candidates", json={
        "layer": "personal", "content": "User prefers examples", "request_id": "personal-memory",
    })
    assert pending.status_code == personal.status_code == 201
    assert (await business_client.get(f"/projects/{first['id']}/memory")).json() == []
    for candidate in (pending.json(), personal.json()):
        body = {"decision": "confirm", "expected_revision": candidate["revision"], "request_id": candidate["id"]}
        decision = await business_client.post(f"/memory-candidates/{candidate['id']}/decision", json=body)
        assert decision.status_code == 200 and decision.json()["status"] == "confirmed"
        retry = await business_client.post(f"/memory-candidates/{candidate['id']}/decision", json=body)
        assert retry.status_code == 200
    visible = (await business_client.get(f"/projects/{second['id']}/memory")).json()
    assert [row["content"] for row in visible] == ["User prefers examples"]
    memory_id = visible[0]["id"]
    edited = await business_client.patch(f"/memory/{memory_id}", json={
        "content": "Give concrete examples", "expected_revision": visible[0]["revision"], "request_id": "edit-personal"})
    assert edited.status_code == 200 and len(edited.json()["history"]) == 1
    assert (await business_client.delete(f"/memory/{memory_id}", params={
        "expected_revision": edited.json()["revision"], "request_id": "revoke-personal"})).status_code == 204
    async with business_client.business_db.session() as session:
        row = await session.get(MemoryEntry, memory_id)
        assert row.deleted and row.content == "" and row.history == [] and row.origin == {}


async def test_material_reader_uses_snapshot_lines_and_detects_tampering(business_client, tmp_path):
    item = await project(business_client)
    source = tmp_path / "source"
    source.mkdir()
    (source / "main.py").write_text("def helper(value):\n    return value * 2\n\nprint(helper(2))\n", encoding="utf-8")
    (source / "secrets.py").write_text('API_KEY="sk-abcdefghijklmnopqrstuvwxyz0123456789"\n', encoding="utf-8")
    material = await import_material(business_client, item["id"], source)
    assert set(material["manifest"]) == {"main.py"}
    files = await business_client.get(f"/materials/{material['id']}/files")
    assert [entry["path"] for entry in files.json()] == ["main.py"]
    read = await business_client.get(f"/materials/{material['id']}/file", params={"path": "main.py"})
    assert read.status_code == 200 and "def helper" in read.json()["content"]
    assert any(call["callee"] == "helper" and call["line"] == 4 for call in read.json()["analysis"]["calls"])
    assert (await business_client.get(f"/materials/{material['id']}/file", params={"path": "../outside"})).status_code in {400, 404}
    annotation = await business_client.post(f"/materials/{material['id']}/annotations", json={
        "path": "main.py", "start_line": 1, "end_line": 2, "note": "Definition",
    })
    assert annotation.status_code == 201
    assert (await business_client.post(f"/materials/{material['id']}/annotations", json={
        "path": "main.py", "start_line": 1, "end_line": 500, "note": "Invalid",
    })).status_code == 400
    from pathlib import Path

    (Path(material["snapshot_path"]) / "main.py").write_text("tampered\n", encoding="utf-8")
    assert (await business_client.get(f"/materials/{material['id']}/file", params={"path": "main.py"})).status_code == 409


async def test_practice_api_hides_reference_answer_and_queues_scoped_attempt(business_client):
    item = await project(business_client)
    learning_space = next(space for space in await spaces(business_client, item["id"]) if "learning" in space["capabilities"])
    created = await business_client.post(f"/spaces/{learning_space['id']}/practices", json={
        "type": "coding", "title": "Add values", "instructions": "Implement add",
        "coding_config": {"language": "python", "starter_code": "def add(a, b):\n    pass",
                           "solution": "SECRET_SOLUTION", "test_code": "SECRET_TEST_SOURCE"},
    })
    assert created.status_code == 201, created.text
    practice = created.json()
    assert "SECRET_SOLUTION" not in json.dumps(practice) and "SECRET_TEST_SOURCE" not in json.dumps(practice)
    attempt = await business_client.post(f"/practices/{practice['id']}/attempts", json={
        "submission": {"language": "python", "code": "def add(a, b): return a+b"}, "network_enabled": False,
    })
    assert attempt.status_code == 201, attempt.text
    assert attempt.json()["run"]["kind"] == "exercise"
    assert attempt.json()["run"]["context_snapshot_id"]
    assert attempt.json()["attempt"]["status"] == "queued"
    assert (await business_client.get(f"/practices/{practice['id']}/solution")).json() == {"solution": "SECRET_SOLUTION"}


async def test_proposal_confirmation_creates_one_delivery_task_and_queues_coder(business_client, tmp_path):
    item = await project(business_client)
    listed_spaces = await spaces(business_client, item["id"])
    source_space = next(space for space in listed_spaces if "learning" in space["capabilities"])
    delivery_space = next(space for space in listed_spaces if "work" in space["capabilities"])
    source = tmp_path / "work-source"
    source.mkdir()
    (source / "main.py").write_text("print('original')\n", encoding="utf-8")
    material = await import_material(business_client, item["id"], source)
    proposal, task = await confirmed_task(business_client, item["id"], source_space, delivery_space, material["id"])
    repeated = await business_client.post(f"/proposals/{proposal['id']}/decision", json={
        "decision": "confirm", "expected_version": proposal["version"], "delivery_space_id": delivery_space["id"],
    })
    assert repeated.status_code == 200 and repeated.json()["tasks"][0]["id"] == task["id"]
    assert task["status"] == "planned" and task["space_id"] == delivery_space["id"]
    run = await business_client.post(f"/tasks/{task['id']}/runs", json={
        "permission_level": 0, "network_enabled": False,
    })
    assert run.status_code == 201, run.text
    assert run.json()["kind"] == "coding" and run.json()["task_id"] == task["id"]
    assert run.json()["agent_definition_id"]
    assert (await business_client.post(f"/tasks/{task['id']}/runs", json={"permission_level": 0})).status_code == 409


async def reviewable_run(client, tmp_path):
    import hashlib

    item = await project(client, "Review")
    listed_spaces = await spaces(client, item["id"])
    source_space = next(space for space in listed_spaces if "learning" in space["capabilities"])
    delivery_space = next(space for space in listed_spaces if "work" in space["capabilities"])
    source = tmp_path / "accept-source"
    source.mkdir()
    (source / "main.py").write_text("original\n", encoding="utf-8")
    (source / "other.py").write_text("unchanged\n", encoding="utf-8")
    material = await import_material(client, item["id"], source)
    _proposal, task = await confirmed_task(client, item["id"], source_space, delivery_space, material["id"])
    workspace = client.business_data_dir / "workspaces" / "isolated"
    workspace.mkdir(parents=True)
    (workspace / "main.py").write_text("modified\n", encoding="utf-8")
    (workspace / "other.py").write_text("unchanged\n", encoding="utf-8")
    async with client.business_db.session() as session:
        run = ExecutionRun(
            project_id=item["id"], task_id=task["id"], kind="coding", status="awaiting_review",
            permission_level=1, workspace_path=str(workspace),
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
    return run.id, source, workspace, task["id"]


async def test_work_acceptance_applies_only_reviewed_files_and_records_artifact(business_client, tmp_path):
    run_id, source, _workspace, task_id = await reviewable_run(business_client, tmp_path)
    assert (source / "main.py").read_text(encoding="utf-8") == "original\n"
    for _ in range(2):
        accepted = await business_client.post(f"/runs/{run_id}/accept", json={"apply": True})
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["status"] == "succeeded" and accepted.json()["result"]["applied"] is True
    assert (source / "main.py").read_text(encoding="utf-8") == "modified\n"
    assert (source / "other.py").read_text(encoding="utf-8") == "unchanged\n"
    async with business_client.business_db.session() as session:
        task = await session.get(Task, task_id)
        assert task.status == "completed"
        artifacts = list(await session.scalars(select(Artifact).where(Artifact.source_run_id == run_id)))
        assert len(artifacts) == 1 and artifacts[0].status == "accepted"
        version = await session.get(ArtifactVersion, artifacts[0].current_version_id)
        assert "main.py" in version.content


async def test_work_restart_keeps_committed_delivery_and_exact_evidence(business_client, tmp_path):
    from src.runtime.domain_handlers import _save_artifact
    from src.runtime.worker import Worker

    rid, source, _, _ = await reviewable_run(business_client, tmp_path)
    db = business_client.business_db
    async with db.session() as session:
        run = await session.get(ExecutionRun, rid)
        diff = await _save_artifact(session, run, "diff", "diff", "private-diff")
        tests = await _save_artifact(session, run, "test_report", "report", '{"status":"passed"}')
        await session.commit()
    assert (await business_client.post(f"/runs/{rid}/accept", json={"apply": True})).status_code == 200
    worker = Worker(db, data_dir=business_client.business_data_dir)
    path = next(business_client.business_data_dir.glob("applications/*/*/manifest.json"))
    # Simulate a crash immediately after the DB commit, before final journal publication.
    manifest = json.loads(path.read_text())
    path.write_text(json.dumps({**manifest, "state": "applied"}))
    for _ in range(2):
        await worker.recover_applications()
        assert (source / "main.py").read_text() == "modified\n"
        assert json.loads(path.read_text())["state"] == "committed"
    async with db.session() as session:
        delivery = await session.scalar(select(Artifact).where(Artifact.kind == "work_delivery"))
        version = await session.get(ArtifactVersion, delivery.current_version_id)
        data = json.loads(version.content)
        assert data["diff"]["version_id"] == diff.current_version_id
        assert data["tests"]["version_id"] == tests.current_version_id
        assert "private-diff" not in version.content


async def test_work_delivery_database_failure_restores_source(business_client, tmp_path):
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    rid, source, _, _ = await reviewable_run(business_client, tmp_path)
    async with business_client.business_db.engine.begin() as conn:
        await conn.execute(text("CREATE TRIGGER reject_delivery BEFORE INSERT ON artifact "
                                "BEGIN SELECT RAISE(ABORT, 'test failure'); END"))
    with pytest.raises(IntegrityError):
        await business_client.post(f"/runs/{rid}/accept", json={"apply": True})
    assert (source / "main.py").read_text() == "original\n"
    async with business_client.business_db.session() as session:
        assert (await session.get(ExecutionRun, rid)).status == "awaiting_review"


async def test_work_no_source_rejected_before_queue(business_client):
    pid = (await project(business_client))["id"]
    learn, work = await spaces(business_client, pid)
    _, task = await confirmed_task(business_client, pid, learn, work, None)
    result = await business_client.post(f"/tasks/{task['id']}/runs", json={})
    assert result.status_code == 409 and result.json()["error"]["code"] == "SOURCE_MISSING"


async def test_work_acceptance_stops_on_source_conflict_without_partial_write(business_client, tmp_path):
    run_id, source, _workspace, _task_id = await reviewable_run(business_client, tmp_path)
    (source / "other.py").write_text("user edit\n", encoding="utf-8")
    response = await business_client.post(f"/runs/{run_id}/accept", json={"apply": True})
    assert response.status_code == 409
    assert (source / "main.py").read_text(encoding="utf-8") == "original\n"
    assert (source / "other.py").read_text(encoding="utf-8") == "user edit\n"


async def test_generation_requests_capture_domain_scope_and_source_snapshot(business_client, tmp_path):
    item = await project(business_client)
    listed_spaces = await spaces(business_client, item["id"])
    learn = next(space for space in listed_spaces if "learning" in space["capabilities"])
    graph = (await business_client.get(f"/spaces/{learn['id']}/graph")).json()["graph"]
    generate_graph = await business_client.post(f"/graphs/{graph['id']}/generate", json={
        "goal": "Understand FastAPI", "base_version_id": None,
    })
    assert generate_graph.status_code == 201
    assert generate_graph.json()["input_data"]["goal"] == "Understand FastAPI"
    assert generate_graph.json()["context_snapshot_id"]

    source = tmp_path / "generation-source"
    source.mkdir()
    (source / "main.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    material = await import_material(business_client, item["id"], source)
    generated_proposal = await business_client.post(f"/projects/{item['id']}/proposals/generate", json={
        "goal": "Improve run", "material_id": material["id"], "space_id": learn["id"],
    })
    assert generated_proposal.status_code == 201
    assert generated_proposal.json()["input_data"]["material_id"] == material["id"]
    practice = await business_client.post(f"/materials/{material['id']}/practices/generate", json={
        "path": "main.py", "goal": "Use return values", "space_id": learn["id"],
    })
    assert practice.status_code == 201
    assert practice.json()["input_data"]["space_id"] == learn["id"]
    assert practice.json()["context_snapshot_id"]


async def test_work_execution_and_review_routes_reject_foreign_workspace_without_side_effects(
    business_client,
):
    from src.identity.service import ensure_identity
    from src.models import (
        Approval,
        ContextSnapshot,
        LocalUser,
        Material,
        Proposal,
        RunEvent,
        Space,
        UsageRecord,
        Workspace,
    )
    from src.models import Project as ProjectModel

    async with business_client.business_db.session() as session:
        _user, _workspace = await ensure_identity(session)
        foreign_user = LocalUser(name="Other owner")
        session.add(foreign_user)
        await session.flush()
        foreign_workspace = Workspace(owner_user_id=foreign_user.id, name="Other workspace")
        session.add(foreign_workspace)
        await session.flush()
        foreign_project = ProjectModel(
            workspace_id=foreign_workspace.id,
            title="Foreign Work",
            goal="Must remain private",
        )
        session.add(foreign_project)
        await session.flush()
        foreign_space = Space(
            project_id=foreign_project.id,
            name="Foreign combined",
            capabilities=["learning", "reading", "work"],
        )
        session.add(foreign_space)
        await session.flush()
        material = Material(
            project_id=foreign_project.id,
            title="Private source",
            source_path="foreign-source",
            snapshot_path="foreign-snapshot",
            manifest={},
            analysis={},
        )
        session.add(material)
        proposal = Proposal(
            project_id=foreign_project.id,
            space_id=foreign_space.id,
            title="Private proposal",
            goal="Private goal",
            acceptance_criteria="Private criterion",
            material_id=None,
        )
        session.add(proposal)
        await session.flush()
        task = Task(
            project_id=foreign_project.id,
            space_id=foreign_space.id,
            workspace_id=foreign_workspace.id,
            creation_kind="proposal",
            origin="proposal",
            revision=1,
            proposal_id=proposal.id,
            title="Private delivery",
            instructions="Private instructions",
            acceptance_criteria="Private criterion",
            status="waiting_review",
        )
        manual_task = Task(
            project_id=None,
            space_id=None,
            workspace_id=foreign_workspace.id,
            creation_kind="manual",
            origin="work",
            revision=1,
            proposal_id=None,
            session_id=None,
            title="Private manual task",
            instructions="Private instructions",
            acceptance_criteria="",
            status="planned",
        )
        session.add_all([task, manual_task])
        await session.flush()
        run = ExecutionRun(
            project_id=foreign_project.id,
            task_id=task.id,
            kind="coding",
            status="awaiting_review",
            input_data={},
            result={"diff": "private"},
            permission_level=1,
        )
        session.add(run)
        await session.flush()
        approval = Approval(
            run_id=run.id,
            request_id="foreign-approval",
            kind="command",
            payload={"command": "private"},
            status="pending",
        )
        artifact = Artifact(
            project_id=foreign_project.id,
            origin_space_id=foreign_space.id,
            task_id=task.id,
            source_run_id=run.id,
            creator_kind="agent",
            kind="diff",
            title="Private artifact",
            status="draft",
            visibility="run_only",
        )
        session.add_all([approval, artifact])
        await session.flush()
        version = ArtifactVersion(
            artifact_id=artifact.id,
            version=1,
            content="private artifact version",
            content_hash="private-hash",
            source_run_id=run.id,
        )
        session.add(version)
        artifact.current_version_id = version.id
        session.add(RunEvent(run_id=run.id, seq=1, type="private", payload={"body": "secret"}))
        await session.commit()
        foreign_project_id = foreign_project.id
        foreign_space_id = foreign_space.id
        material_id = material.id
        proposal_id = proposal.id
        task_id = task.id
        manual_task_id = manual_task.id
        run_id = run.id
        approval_id = approval.id
        artifact_id = artifact.id

    actions = [
        ("post", f"/projects/{foreign_project_id}/proposals", {
            "space_id": foreign_space_id,
            "title": "Injected proposal",
            "goal": "Injected goal",
            "acceptance_criteria": "Injected criterion",
        }),
        ("post", f"/projects/{foreign_project_id}/proposals/generate", {
            "space_id": foreign_space_id,
            "material_id": material_id,
            "goal": "Generate against a foreign project",
        }),
        ("patch", f"/proposals/{proposal_id}", {"title": "Changed"}),
        ("post", f"/proposals/{proposal_id}/decision", {
            "decision": "confirm",
            "expected_version": 1,
            "delivery_space_id": foreign_space_id,
        }),
        ("get", f"/tasks/{task_id}", None),
        ("get", f"/tasks/{manual_task_id}", None),
        ("post", f"/tasks/{task_id}/runs", {"permission_level": 1, "network_enabled": False}),
        ("post", f"/tasks/{manual_task_id}/runs", {"permission_level": 1, "network_enabled": False}),
        ("post", f"/runs/{run_id}/accept", {"apply": True}),
        ("get", f"/runs/{run_id}", None),
        ("post", f"/runs/{run_id}/cancel", None),
        ("get", f"/runs/{run_id}/artifacts", None),
        ("get", f"/runs/{run_id}/events", None),
        ("post", f"/approvals/{approval_id}/decision", {"decision": "accept"}),
        ("get", f"/projects/{foreign_project_id}/artifacts", None),
        ("post", f"/projects/{foreign_project_id}/artifacts", {
            "title": "Injected artifact",
            "content": "Must not be written in another workspace.",
            "origin_space_id": foreign_space_id,
        }),
        ("get", f"/artifacts/{artifact_id}/versions", None),
        ("post", f"/artifacts/{artifact_id}/versions", {
            "content": "changed private artifact",
            "expected_version": 1,
        }),
    ]
    for method, path, data in actions:
        response = await getattr(business_client, method)(path, json=data) if data else await getattr(
            business_client, method
        )(path)
        assert response.status_code == 404, (method, path, response.status_code, response.text)

    async with business_client.business_db.session() as session:
        assert await session.get(Proposal, proposal_id)
        assert len(list(await session.scalars(select(Proposal)))) == 1
        saved_task = await session.get(Task, task_id)
        assert saved_task.status == "waiting_review"
        assert await session.get(Task, manual_task_id)
        saved_run = await session.get(ExecutionRun, run_id)
        assert saved_run.status == "awaiting_review" and saved_run.cancel_requested is False
        saved_approval = await session.get(Approval, approval_id)
        assert saved_approval.status == "pending" and saved_approval.decision is None
        assert await session.scalar(select(ContextSnapshot.id)) is None
        assert await session.scalar(select(UsageRecord.id)) is None
        assert len(list(await session.scalars(select(Task)))) == 2
        assert len(list(await session.scalars(select(ExecutionRun)))) == 1
        assert len(list(await session.scalars(select(RunEvent)))) == 1
        assert len(list(await session.scalars(select(Artifact)))) == 1
        assert len(list(await session.scalars(select(ArtifactVersion)))) == 1


async def test_project_delete_scrubs_model_payload_and_removes_only_owned_files(business_client, tmp_path):
    from uuid import uuid4

    first = await project(business_client, "Delete me")
    second = await project(business_client, "Keep me")
    source_one = tmp_path / "delete-source"
    source_one.mkdir()
    (source_one / "one.py").write_text("print(1)\n", encoding="utf-8")
    source_two = tmp_path / "keep-source"
    source_two.mkdir()
    (source_two / "two.py").write_text("print(2)\n", encoding="utf-8")
    one = await import_material(business_client, first["id"], source_one)
    two = await import_material(business_client, second["id"], source_two)
    async with business_client.business_db.session() as session:
        run = ExecutionRun(project_id=first["id"], kind="chat", status="succeeded", input_data={"session_id": "old"})
        session.add(run)
        await session.flush()
        session.add(UsageRecord(run_id=run.id, project_id=first["id"], request_id=str(uuid4()), purpose="chat",
                                model="fixture", status="settled", input_tokens=1, cached_tokens=0, output_tokens=1,
                                reserved_tokens=0, request_payload={"private": "remove"}, response_payload={"private": "remove"}))
        await session.commit()
    response = await business_client.delete(f"/projects/{first['id']}")
    assert response.status_code == 204
    assert not __import__("pathlib").Path(one["snapshot_path"]).exists()
    assert __import__("pathlib").Path(two["snapshot_path"]).exists()
    async with business_client.business_db.session() as session:
        row = await session.scalar(select(UsageRecord).where(UsageRecord.project_id == first["id"]))
        assert row.request_payload == {} and row.response_payload == {}


async def test_space_manual_task_creates_independent_identity_and_only_selected_association(business_client):
    from sqlalchemy import func

    from src.models import TaskAssociation

    item = await project(business_client)
    selected = (await spaces(business_client, item["id"]))[1]
    response = await business_client.post(f"/spaces/{selected['id']}/tasks", json={
        "title": "Prepare protein dataset", "instructions": "Collect input", "status": "planned",
    })
    assert response.status_code == 201, response.text
    task = response.json()
    assert task["creation_kind"] == "manual" and task["origin"] == "work"
    assert all(task[field] is None for field in ("project_id", "space_id", "session_id", "proposal_id"))
    assert task["id"] in {entry["id"] for entry in (await business_client.get("/work-items")).json()}
    async with business_client.business_db.session() as session:
        links = list(await session.scalars(select(TaskAssociation).where(TaskAssociation.task_id == task["id"])))
        assert len(links) == 1 and links[0].space_id == selected["id"] and links[0].project_id is None
        assert await session.scalar(select(func.count()).select_from(ExecutionRun)) == 0
    assert (await business_client.delete(f"/projects/{item['id']}")).status_code == 204
    assert (await business_client.get(f"/work-items/{task['id']}")).status_code == 200


async def test_space_material_import_selects_single_target_and_retains_snapshot(business_client, tmp_path):
    from pathlib import Path

    from src.models import Material, MaterialAssociation, SpaceMaterial

    item = await project(business_client)
    listed = await spaces(business_client, item["id"])
    source = tmp_path / "space-source"
    source.mkdir()
    (source / "main.py").write_text("print(1)\n", encoding="utf-8")
    response = await business_client.post(f"/spaces/{listed[0]['id']}/materials/import", json={"path": str(source)})
    assert response.status_code == 201, response.text
    material = response.json()
    async with business_client.business_db.session() as session:
        links = list(await session.scalars(select(SpaceMaterial).where(SpaceMaterial.material_id == material["id"])))
        assert [link.space_id for link in links] == [listed[0]["id"]]
        associations = list(await session.scalars(select(MaterialAssociation).where(MaterialAssociation.material_id == material["id"])))
        assert len(associations) == 1 and associations[0].space_id == listed[0]["id"]
        assert (await session.get(Material, material["id"])).project_id == item["id"]
    assert (await business_client.delete(f"/projects/{item['id']}")).status_code == 409
    assert Path(material["snapshot_path"]).is_dir()
    assert (source / "main.py").read_text(encoding="utf-8") == "print(1)\n"


async def test_space_material_database_failure_rolls_back_snapshot(business_client, tmp_path, monkeypatch):
    from sqlalchemy import func
    from sqlalchemy.exc import SQLAlchemyError
    from sqlalchemy.ext.asyncio import AsyncSession

    from src.models import Material

    item = await project(business_client)
    selected = (await spaces(business_client, item["id"]))[0]
    source = tmp_path / "rollback-source"
    source.mkdir()
    (source / "main.py").write_text("print(1)\n", encoding="utf-8")
    original_commit = AsyncSession.commit

    async def fail_material_commit(session):
        if any(isinstance(entity, Material) for entity in session.identity_map.values()):
            raise SQLAlchemyError("Injected material commit failure")
        return await original_commit(session)

    monkeypatch.setattr(AsyncSession, "commit", fail_material_commit)
    with pytest.raises(SQLAlchemyError, match="Injected material commit failure"):
        await business_client.post(f"/spaces/{selected['id']}/materials/import", json={"path": str(source)})
    snapshot_root = business_client.business_data_dir / "materials"
    assert not snapshot_root.exists() or list(snapshot_root.iterdir()) == []
    async with business_client.business_db.session() as session:
        assert await session.scalar(select(func.count()).select_from(Material)) == 0


async def test_space_creation_rejects_foreign_workspace_and_archived_space(business_client, tmp_path):
    from src.models import LearningGraph, Project, Space, Workspace

    item = await project(business_client)
    selected = (await spaces(business_client, item["id"]))[0]
    async with business_client.business_db.session() as session:
        original = await session.get(Project, item["id"])
        foreign_workspace = Workspace(owner_user_id=(await session.get(Workspace, original.workspace_id)).owner_user_id,
                                      name="Other")
        session.add(foreign_workspace)
        await session.flush()
        foreign_project = Project(workspace_id=foreign_workspace.id, title="Foreign")
        session.add(foreign_project)
        await session.flush()
        foreign_space = Space(project_id=foreign_project.id, name="Foreign", capabilities=["learning", "reading", "work"])
        session.add(foreign_space)
        await session.flush()
        foreign_id = foreign_space.id
        foreign_graph = LearningGraph(workspace_id=foreign_workspace.id, space_id=foreign_id,
                                      title="Foreign graph", origin="unknown")
        session.add(foreign_graph)
        await session.flush()
        foreign_graph_id = foreign_graph.id
        (await session.get(Space, selected["id"])).status = "archived"
        await session.commit()
    for target_id, expected in ((foreign_id, 404), (selected["id"], 409)):
        for suffix, payload in (("tasks", {"title": "Task"}), ("sessions", {"title": "Session"}),
                                ("materials/import", {"path": str(tmp_path)})):
            response = await business_client.post(f"/spaces/{target_id}/{suffix}", json=payload)
            assert response.status_code == expected, response.text
    assert (await business_client.get(f"/spaces/{foreign_id}/graph")).status_code == 404
    forged_model = await business_client.post(f"/graphs/{foreign_graph_id}/versions?source=model", json={
        "nodes": [{"client_key": "forged", "title": "Injected", "objective": "Forbidden"}], "edges": [],
    })
    assert forged_model.status_code == 404, forged_model.text
