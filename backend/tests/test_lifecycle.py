import importlib
import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from src.database import Database
from src.dependencies import get_session
from src.errors import AppError


@pytest.fixture
async def lifecycle_client(tmp_path):
    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'lifecycle.db').as_posix()}")
    await db.create_tables()
    app = FastAPI()
    app.state.db = db
    app.state.settings = SimpleNamespace(data_dir=tmp_path / "data")
    for domain in ("identity", "projects", "spaces", "sessions", "learning", "practices", "materials", "memory", "work", "navigator", "runtime", "content_sharing", "history", "model_gateway"):
        module_name = f"src.{domain}.router" if domain != "content_sharing" else "src.content_sharing"
        module = importlib.import_module(module_name)
        app.include_router(module.router, prefix="/api/v1")
    async def isolated_session():
        async with db.session() as session:
            yield session

    app.dependency_overrides[get_session] = isolated_session

    @app.exception_handler(AppError)
    async def app_error(_request, exc):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1") as client:
        client.lifecycle_db = db
        client.lifecycle_data_dir = tmp_path / "data"
        yield client
    await db.close()

def test_dependency_digest_is_stable_for_sorted_lifecycle_payload():
    from src.lifecycle.dto import dependency_digest

    first = {
        "nodes": [{"kind": "run", "id": "r1"}, {"kind": "project", "id": "p1"}],
        "edges": [{"from_kind": "project", "from_id": "p1", "to_kind": "run", "to_id": "r1"}],
        "files": [{"owner_kind": "material", "owner_id": "m1", "safe_path": "a.py", "sha256": "abc"}],
        "runs": [{"run_id": "r1", "status": "queued"}],
        "usage": [{"request_id": "q1", "project_id": "p1", "run_id": "r1", "cost": None}],
        "blockers": [],
    }
    second = json.loads(json.dumps(first))
    second["nodes"].reverse()
    second["edges"].reverse()

    assert dependency_digest(first) == dependency_digest(second)


@pytest.mark.parametrize("changed", [
    {"files": [{"owner_kind": "material", "owner_id": "m1", "safe_path": "a.py", "sha256": "changed"}]},
    {"runs": [{"run_id": "r1", "status": "running"}]},
    {"usage": [{"request_id": "q1", "project_id": "p1", "run_id": "r1", "cost": 1.0}]},
])
def test_dependency_digest_changes_when_observed_dependency_changes(changed):
    from src.lifecycle.dto import dependency_digest

    base = {
        "nodes": [{"kind": "project", "id": "p1"}],
        "edges": [],
        "files": [],
        "runs": [],
        "usage": [],
        "blockers": [],
    }
    updated = {**base, **changed}
    assert dependency_digest(base) != dependency_digest(updated)


async def test_project_lifecycle_preview_is_read_only_and_deterministic(lifecycle_client):
    response = await lifecycle_client.post("/projects", json={"title": "Lifecycle", "goal": "Audit"})
    assert response.status_code == 201, response.text
    project_id = response.json()["id"]

    first = await lifecycle_client.get(f"/projects/{project_id}/lifecycle-impact", params={"operation": "request_delete"})
    second = await lifecycle_client.get(f"/projects/{project_id}/lifecycle-impact", params={"operation": "request_delete"})
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["dependency_digest"] == second.json()["dependency_digest"]
    assert first.json()["root"]["kind"] == "project"
    assert any(node["kind"] == "space" for node in first.json()["nodes"])
    assert (await lifecycle_client.get(f"/projects/{project_id}")).status_code == 200


async def test_project_lifecycle_requires_preview_digest_and_blocks_archived_writes(lifecycle_client):
    response = await lifecycle_client.post("/projects", json={"title": "Lifecycle state", "goal": "Audit"})
    project_id = response.json()["id"]
    preview = (await lifecycle_client.get(f"/projects/{project_id}/lifecycle-impact", params={"operation": "archive"})).json()

    changed = await lifecycle_client.post(f"/projects/{project_id}/lifecycle", json={
        "state": "archived",
        "expected_lifecycle_revision": 1,
        "dependency_digest": preview["dependency_digest"],
    })
    assert changed.status_code == 200, changed.text
    assert changed.json()["lifecycle_state"] == "archived"

    spaces = await lifecycle_client.post(f"/projects/{project_id}/spaces", json={"name": "blocked"})
    assert spaces.status_code == 409

    stale = await lifecycle_client.post(f"/projects/{project_id}/lifecycle", json={
        "state": "active",
        "expected_lifecycle_revision": 1,
        "dependency_digest": preview["dependency_digest"],
    })
    assert stale.status_code == 409


async def test_project_lifecycle_sequence_requires_archive_before_delete_pending(lifecycle_client):
    response = await lifecycle_client.post("/projects", json={"title": "Lifecycle sequence", "goal": "Audit"})
    project_id = response.json()["id"]
    preview = (await lifecycle_client.get(f"/projects/{project_id}/lifecycle-impact", params={"operation": "request_delete"})).json()
    direct = await lifecycle_client.post(f"/projects/{project_id}/lifecycle", json={
        "state": "deleted_pending", "expected_lifecycle_revision": 1,
        "dependency_digest": preview["dependency_digest"],
    })
    assert direct.status_code == 409


async def test_content_lifecycle_uses_object_specific_soft_delete(lifecycle_client):
    from src.models import Material

    response = await lifecycle_client.post("/projects", json={"title": "Content lifecycle", "goal": "Audit"})
    project_id = response.json()["id"]
    async with lifecycle_client.lifecycle_db.session() as db:
        material = Material(project_id=project_id, title="source", source_path="", snapshot_path="", manifest={})
        db.add(material)
        await db.commit()
        material_id = material.id
    preview = (await lifecycle_client.get(f"/projects/{project_id}/lifecycle-impact", params={"operation": "request_delete"})).json()
    changed = await lifecycle_client.post(f"/content-lifecycle/material/{material_id}", json={
        "state": "deleted",
        "expected_revision": 1,
        "dependency_digest": preview["dependency_digest"],
    })
    assert changed.status_code == 200, changed.text
    assert changed.json()["state"] == "deleted"
    assert (await lifecycle_client.get(f"/shared-content/material/{material_id}")).status_code == 410
    overview = await lifecycle_client.get(f"/projects/{project_id}/overview")
    assert overview.status_code == 200
    assert all(item["content"]["id"] != material_id for item in overview.json()["material_items"])


async def test_business_invariant_snapshot_is_stable(lifecycle_client):
    from src.lifecycle.invariants import business_invariant_snapshot

    response = await lifecycle_client.post("/projects", json={"title": "Invariant", "goal": "Audit"})
    project_id = response.json()["id"]
    async with lifecycle_client.lifecycle_db.session() as db:
        first = await business_invariant_snapshot(db, project_id)
        second = await business_invariant_snapshot(db, project_id)
    assert first == second
    assert first["project_id"] == project_id
    assert "sessions" in first and "artifacts" in first and "runs" in first and "usage" in first


async def test_lifecycle_reconciliation_reports_orphan_ledger_rows(lifecycle_client):
    from src.lifecycle.recovery import reconcile_lifecycle
    from src.models import ContentLifecycle

    async with lifecycle_client.lifecycle_db.session() as db:
        db.add(ContentLifecycle(kind="material", content_id="missing", state="deleted",
                                dependency_digest="0" * 64, reason="test"))
        await db.commit()
        result = await reconcile_lifecycle(db)
    assert result["ok"] is False
    assert any(issue["code"] == "ORPHAN_CONTENT_LIFECYCLE" for issue in result["issues"])


async def _content_fixture(client, tmp_path):
    project = (await client.post("/projects", json={"title": "Access matrix", "goal": "Lifecycle"})).json()
    overview = (await client.get(f"/projects/{project['id']}/overview")).json()
    space = next(row for row in overview["spaces"] if "learning" in row["capabilities"])
    source = tmp_path / "source"
    source.mkdir()
    (source / "example.py").write_text("answer = 42\n", encoding="utf-8")
    response = await client.post(f"/spaces/{space['id']}/materials/import", json={"path": str(source)})
    assert response.status_code == 201
    return project, space, response.json()


async def _close_content(client, kind, item, state):
    preview = (await client.get(f"/projects/{item['project_id']}/lifecycle-impact")).json()
    response = await client.post(f"/content-lifecycle/{kind}/{item['id']}", json={
        "state": state, "expected_revision": 1, "dependency_digest": preview["dependency_digest"],
    })
    assert response.status_code == 200, response.text


@pytest.mark.parametrize("method,suffix,body", [
    ("GET", "files", None),
    ("GET", "file?path=example.py", None),
    ("GET", "annotations", None),
    ("POST", "annotations", {"path": "example.py", "start_line": 1, "end_line": 1, "note": "blocked"}),
    ("POST", "explain", {"path": "example.py", "start_line": 1, "end_line": 1, "question": "blocked"}),
    ("POST", "exercises/generate", {"path": "example.py"}),
    ("POST", "practices/generate", {"path": "example.py", "goal": "blocked"}),
])
async def test_deleted_material_blocks_original_reads_writes_and_runs(lifecycle_client, tmp_path, method, suffix, body):
    from sqlalchemy import func, select

    from src.models import Annotation, ContextSnapshot, ExecutionRun

    _project, _space, material = await _content_fixture(lifecycle_client, tmp_path)
    await _close_content(lifecycle_client, "material", material, "deleted")
    if suffix == "practices/generate":
        body = {**body, "space_id": _space["id"]}
    response = await lifecycle_client.request(method, f"/materials/{material['id']}/{suffix}", json=body)
    assert response.status_code == 410, response.text
    async with lifecycle_client.lifecycle_db.session() as db:
        for model in (Annotation, ContextSnapshot, ExecutionRun):
            assert await db.scalar(select(func.count()).select_from(model)) == 0


async def test_deleted_material_is_filtered_from_all_current_overviews(lifecycle_client, tmp_path):
    project, space, material = await _content_fixture(lifecycle_client, tmp_path)
    await _close_content(lifecycle_client, "material", material, "deleted")
    for path in (f"/projects/{project['id']}/overview", f"/spaces/{space['id']}/overview"):
        response = await lifecycle_client.get(path)
        assert response.status_code == 200
        assert not response.json()["materials"]
        assert not response.json()["material_items"]


@pytest.mark.parametrize("state,read_status,write_status", [("archived", 200, 409), ("redacted", 410, 410)])
async def test_closed_session_preserves_only_permitted_history(lifecycle_client, state, read_status, write_status):
    from sqlalchemy import select

    from src.models import Artifact, ArtifactVersion, ExecutionRun, Message

    project = (await lifecycle_client.post("/projects", json={"title": "Session access"})).json()
    space = (await lifecycle_client.get(f"/projects/{project['id']}/spaces")).json()[0]
    created = await lifecycle_client.post(f"/spaces/{space['id']}/sessions", json={"title": "Body privacy"})
    theme = created.json()["session"]
    sent = await lifecycle_client.post(f"/sessions/{theme['id']}/messages", json={
        "content": "synthetic private body", "request_id": "original", "expected_session_revision": 1,
    })
    run_id = sent.json()["run"]["id"]
    await lifecycle_client.post(f"/runs/{run_id}/cancel")
    paused = await lifecycle_client.patch(f"/sessions/{theme['id']}", json={
        "status": "paused", "summary": "synthetic private summary", "expected_revision": 1,
    })
    theme = paused.json()
    artifact = (await lifecycle_client.post(f"/projects/{project['id']}/artifacts", json={
        "title": "Session note", "content": "synthetic private body", "session_id": theme["id"],
    })).json()
    await _close_content(lifecycle_client, "session", theme, state)
    for path in (f"/sessions/{theme['id']}", f"/sessions/{theme['id']}/messages",
                 f"/sessions/{theme['id']}/drafts/message_composer/default", f"/shared-content/session/{theme['id']}",
                 f"/runs/{run_id}", f"/runs/{run_id}/events", f"/runs/{run_id}/artifacts",
                 f"/artifacts/{artifact['id']}/versions"):
        response = await lifecycle_client.get(path)
        assert response.status_code == read_status, (path, response.text)
    writes = [
        ("POST", f"/sessions/{theme['id']}/resume", {"expected_revision": 2}),
        ("PATCH", f"/sessions/{theme['id']}", {"summary": "blocked", "expected_revision": 2}),
        ("POST", f"/sessions/{theme['id']}/messages", {"content": "blocked", "request_id": "new", "expected_session_revision": 2}),
        ("PUT", f"/sessions/{theme['id']}/drafts/message_composer/default", {"content": "blocked", "expected_revision": 0}),
        ("PATCH", f"/sessions/{theme['id']}/evidence", {"assessment_ids": [], "expected_revision": 2}),
        ("POST", f"/projects/{project['id']}/artifacts", {"title": "blocked", "content": "blocked", "session_id": theme["id"]}),
    ]
    for method, path, body in writes:
        response = await lifecycle_client.request(method, path, json=body)
        assert response.status_code == write_status, (path, response.text)
    async with lifecycle_client.lifecycle_db.session() as db:
        assert len(list(await db.scalars(select(Message)))) == 1
        assert len(list(await db.scalars(select(ExecutionRun)))) == 1
        assert len(list(await db.scalars(select(Artifact)))) == 1
        assert len(list(await db.scalars(select(ArtifactVersion)))) == 1
    if state == "redacted":
        for path in (f"/projects/{project['id']}/overview", f"/spaces/{space['id']}/overview"):
            response = await lifecycle_client.get(path)
            assert "synthetic private" not in response.text


@pytest.mark.parametrize("run_status", [None, "queued", "running", "awaiting_approval", "awaiting_review"])
async def test_content_lifecycle_does_not_close_active_session_or_run(lifecycle_client, run_status):
    from sqlalchemy import func, select

    from src.models import ContentLifecycle, ExecutionRun

    project = (await lifecycle_client.post("/projects", json={"title": "Busy lifecycle"})).json()
    space = (await lifecycle_client.get(f"/projects/{project['id']}/spaces")).json()[0]
    theme = (await lifecycle_client.post(f"/spaces/{space['id']}/sessions", json={})).json()["session"]
    if run_status:
        await lifecycle_client.patch(f"/sessions/{theme['id']}", json={"status": "paused", "expected_revision": 1})
        async with lifecycle_client.lifecycle_db.session() as db:
            db.add(ExecutionRun(project_id=project["id"], session_id=theme["id"], kind="chat", status=run_status, input_data={}))
            await db.commit()
    preview = (await lifecycle_client.get(f"/projects/{project['id']}/lifecycle-impact")).json()
    response = await lifecycle_client.post(f"/content-lifecycle/session/{theme['id']}", json={
        "state": "redacted", "expected_revision": 1, "dependency_digest": preview["dependency_digest"],
    })
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "LIFECYCLE_BUSY"
    async with lifecycle_client.lifecycle_db.session() as db:
        assert await db.scalar(select(func.count()).select_from(ContentLifecycle)) == 0


async def test_revoked_evidence_cannot_be_selected_or_reconfirmed(lifecycle_client):
    from src.models import Assessment

    project = (await lifecycle_client.post("/projects", json={"title": "Revoked evidence"})).json()
    space = (await lifecycle_client.get(f"/projects/{project['id']}/spaces")).json()[0]
    theme = (await lifecycle_client.post(f"/spaces/{space['id']}/sessions", json={})).json()["session"]
    async with lifecycle_client.lifecycle_db.session() as db:
        assessment = Assessment(project_id=project["id"], kind="self_report", findings={"summary": "historical evidence"}, confirmed_by_user=True)
        db.add(assessment)
        await db.commit()
        item = {"id": assessment.id, "project_id": project["id"]}
    await _close_content(lifecycle_client, "evidence", item, "revoked")
    candidates = await lifecycle_client.get("/assessments?confirmed_only=true")
    assert all(row["id"] != item["id"] for row in candidates.json())
    history = await lifecycle_client.get("/assessments")
    assert any(row["id"] == item["id"] for row in history.json())
    for path, body in (
        (f"/sessions/{theme['id']}/evidence", {"assessment_ids": [item["id"]], "expected_revision": 1}),
        (f"/assessments/{item['id']}/decision", {"decision": "confirm", "expected_revision": 1}),
        (f"/projects/{project['id']}/navigator", {"assessment_ids": [item["id"]], "request_id": "revoked"}),
    ):
        response = await lifecycle_client.request("PATCH" if path.endswith("/evidence") else "POST", path, json=body)
        assert response.status_code == 409, response.text


async def test_withdrawn_artifact_keeps_versions_but_cannot_publish_or_edit(lifecycle_client):
    project = (await lifecycle_client.post("/projects", json={"title": "Withdrawn artifact"})).json()
    artifact = (await lifecycle_client.post(f"/projects/{project['id']}/artifacts", json={
        "title": "Original", "content": "historical version",
    })).json()
    await _close_content(lifecycle_client, "artifact", artifact, "withdrawn")
    assert (await lifecycle_client.get(f"/artifacts/{artifact['id']}/versions")).status_code == 200
    assert (await lifecycle_client.get(f"/projects/{project['id']}/artifacts")).json() == []
    assert (await lifecycle_client.get(f"/shared-content/artifact/{artifact['id']}")).status_code == 410
    edited = await lifecycle_client.post(f"/artifacts/{artifact['id']}/versions", json={"content": "blocked", "expected_version": 1})
    assert edited.status_code == 409, edited.text
    association = await lifecycle_client.post(f"/artifacts/{artifact['id']}/associations", json={"project_id": project["id"]})
    assert association.status_code == 409, association.text


async def _pending_organization(client, kind):
    project = (await client.post("/projects", json={"title": "Final deletion"})).json()
    space = (await client.get(f"/projects/{project['id']}/spaces")).json()[0]
    identifier = project["id"] if kind == "project" else space["id"]
    path = f"/{kind}s/{identifier}"
    for target, operation, revision in (("archived", "archive", 1), ("deleted_pending", "request_delete", 2)):
        preview = (await client.get(path + "/lifecycle-impact", params={"operation": operation})).json()
        response = await client.post(path + "/lifecycle", json={
            "state": target, "expected_lifecycle_revision": revision, "dependency_digest": preview["dependency_digest"],
        })
        assert response.status_code == 200, response.text
    return project, space, path


@pytest.mark.parametrize("kind", ["project", "space"])
async def test_final_deletion_uses_matching_preview_and_preserves_terminal_state(lifecycle_client, kind):
    _project, _space, path = await _pending_organization(lifecycle_client, kind)
    preview = (await lifecycle_client.get(path + "/lifecycle-impact", params={"operation": "finalize_delete"})).json()
    response = await lifecycle_client.post(path + "/lifecycle", json={
        "state": "deleted", "expected_lifecycle_revision": 3, "dependency_digest": preview["dependency_digest"],
    })
    assert response.status_code == 200, response.text
    assert response.json()["lifecycle_state"] == "deleted" and response.json()["lifecycle_revision"] == 4
    latest = (await lifecycle_client.get(path + "/lifecycle-impact", params={"operation": "archive"})).json()
    invalid = await lifecycle_client.post(path + "/lifecycle", json={
        "state": "active", "expected_lifecycle_revision": 4, "dependency_digest": latest["dependency_digest"],
    })
    assert invalid.status_code == 409
    assert invalid.json()["error"]["code"] == "LIFECYCLE_TRANSITION_INVALID"


@pytest.mark.parametrize("kind", ["project", "space"])
@pytest.mark.parametrize("conflict", ["dependencies", "revision", "operation", "busy"])
async def test_final_deletion_keeps_stale_revision_operation_and_busy_protection(lifecycle_client, kind, conflict):
    from src.models import ExecutionRun, Space

    project, space, path = await _pending_organization(lifecycle_client, kind)
    if conflict == "busy":
        async with lifecycle_client.lifecycle_db.session() as db:
            db.add(ExecutionRun(project_id=project["id"], kind="chat", status="queued", input_data={}))
            await db.commit()
    operation = "request_delete" if conflict == "operation" else "finalize_delete"
    preview = (await lifecycle_client.get(path + "/lifecycle-impact", params={"operation": operation})).json()
    if conflict == "dependencies":
        async with lifecycle_client.lifecycle_db.session() as db:
            related = await db.get(Space, space["id"])
            related.revision += 1
            await db.commit()
    response = await lifecycle_client.post(path + "/lifecycle", json={
        "state": "deleted", "expected_lifecycle_revision": 2 if conflict == "revision" else 3,
        "dependency_digest": preview["dependency_digest"],
    })
    expected = {"dependencies": "PREVIEW_STALE", "revision": "VERSION_CONFLICT", "operation": "PREVIEW_STALE", "busy": "LIFECYCLE_BUSY"}[conflict]
    assert response.status_code == 409
    assert response.json()["error"]["code"] == expected
    current = (await lifecycle_client.get(path)).json()
    assert current["lifecycle_state"] == "deleted_pending" and current["lifecycle_revision"] == 3


async def test_cancel_response_cannot_reveal_hidden_session_body(lifecycle_client):
    project = (await lifecycle_client.post("/projects", json={"title": "Cancel privacy"})).json()
    space = (await lifecycle_client.get(f"/projects/{project['id']}/spaces")).json()[0]
    theme = (await lifecycle_client.post(f"/spaces/{space['id']}/sessions", json={})).json()["session"]
    sent = (await lifecycle_client.post(f"/sessions/{theme['id']}/messages", json={
        "content": "closed-body-sentinel", "request_id": "private", "expected_session_revision": 1,
    })).json()
    await lifecycle_client.post(f"/runs/{sent['run']['id']}/cancel")
    await lifecycle_client.patch(f"/sessions/{theme['id']}", json={"status": "paused", "expected_revision": 1})
    await _close_content(lifecycle_client, "session", theme, "redacted")
    response = await lifecycle_client.post(f"/runs/{sent['run']['id']}/cancel")
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert "closed-body-sentinel" not in response.text


@pytest.mark.parametrize("kind", ["explain", "material_parse", "exercise_generate"])
async def test_session_detail_cannot_reveal_run_from_deleted_material(lifecycle_client, tmp_path, kind):
    from src.agents.dependencies import content_hash
    from src.models import Artifact, ArtifactVersion, ExecutionRun, UsageRecord
    from src.runtime.queue import add_event

    client = lifecycle_client
    project, space, material = await _content_fixture(client, tmp_path)
    theme = (await client.post(f"/spaces/{space['id']}/sessions", json={})).json()["session"]
    if kind == "material_parse":
        from src.materials.b2_router import router as uploaded_materials

        client._transport.app.include_router(uploaded_materials, prefix="/api/v1")
        upload = await client.post(f"/spaces/{space['id']}/materials/uploads", data={
            "kind": "file", "request_id": "upload-parse", "name": "example.py",
            "paths": '["example.py"]',
        }, files={"files": ("example.py", b"answer = 42\n", "text/plain")})
        assert upload.status_code == 201, upload.text
        material = upload.json()["material"]
        queued = await client.post(f"/materials/{material['id']}/parse", json={
            "space_id": space["id"], "request_id": "parse-history",
        })
    elif kind == "exercise_generate":
        queued = await client.post(f"/materials/{material['id']}/exercises/generate", json={
            "path": "example.py", "space_id": space["id"], "session_id": theme["id"],
        })
    else:
        queued = await client.post(f"/materials/{material['id']}/explain", json={
            "path": "example.py", "start_line": 1, "end_line": 1, "question": "explain", "session_id": theme["id"],
        })
    assert queued.status_code == 201, queued.text
    run = queued.json()["run"] if kind == "material_parse" else queued.json()
    sentinel = "deleted-material-sentinel"
    async with client.lifecycle_db.session() as db:
        row = await db.get(ExecutionRun, run["id"])
        row.status, row.result = "succeeded", {"text": sentinel}
        await add_event(db, row.id, "succeeded", row.result)
        artifact = Artifact(project_id=project["id"], session_id=row.session_id, kind="answer",
                            title="Material output", source_run_id=row.id)
        db.add(artifact)
        await db.flush()
        version = ArtifactVersion(artifact_id=artifact.id, version=1, content=sentinel,
                                  content_hash=content_hash(sentinel), source_run_id=row.id)
        db.add(version)
        await db.flush()
        artifact.current_version_id = version.id
        if kind != "material_parse":
            db.add(UsageRecord(request_id=f"run:{row.id}", project_id=project["id"], run_id=row.id,
                purpose=kind, model="mock", status="settled", input_tokens=10, output_tokens=3,
                cost=0.001, request_payload={"input": sentinel}, response_payload={"output": sentinel}))
        await db.commit()

    body_paths = [f"/runs/{run['id']}{suffix}" for suffix in ("", "/events", "/artifacts")]
    body_paths.append(f"/artifacts/{artifact.id}/versions")
    for path in body_paths:
        response = await client.get(path)
        assert response.status_code == 200 and sentinel in response.text, (path, response.text)

    if kind == "material_parse":
        preview = await client.get(f"/materials/{material['id']}/lifecycle-impact", params={"operation": "delete"})
        assert preview.status_code == 200, preview.text
        deleted = await client.post(f"/content-lifecycle/material/{material['id']}", json={
            "state": "deleted", "expected_revision": 1, "dependency_digest": preview.json()["dependency_digest"],
        })
        assert deleted.status_code == 200, deleted.text
    else:
        await _close_content(client, "material", material, "deleted")
    for path in body_paths:
        response = await client.get(path)
        assert response.status_code == 410 and sentinel not in response.text, (path, response.text)
    for path in (f"/sessions/{theme['id']}", f"/projects/{project['id']}/overview"):
        response = await client.get(path)
        assert response.status_code == 200 and sentinel not in response.text, (path, response.text)
        assert run["id"] not in {item["id"] for item in response.json()["runs"]}
    cancelled = await client.post(f"/runs/{run['id']}/cancel")
    assert cancelled.status_code == 200 and sentinel not in cancelled.text
    history = await client.get("/history", params={"type": "run", "project_id": project["id"]})
    assert history.status_code == 200 and sentinel not in history.text
    index = next(item for item in history.json()["items"] if item["id"] == run["id"])
    assert index["source_unavailable_reason"] == "CONTENT_LIFECYCLE_CLOSED"
    assert not index["can_continue"] and not index["detail_target"].get("run_id")
    usage = await client.get("/usage")
    assert usage.status_code == 200 and sentinel not in usage.text
    if kind != "material_parse":
        record = next(item for item in usage.json()["records"] if item["run_id"] == run["id"])
        assert record["cost"] == 0.001 and record["input_tokens"] == 10 and record["output_tokens"] == 3


@pytest.mark.parametrize("kind", ["chat", "practice_assist"])
async def test_deleted_material_keeps_completed_tutor_answer_but_blocks_reuse(lifecycle_client, tmp_path, kind):
    from src.models import ContextSnapshot, ExecutionRun, Message, UsageRecord

    client = lifecycle_client
    project, space, material = await _content_fixture(client, tmp_path)
    theme = (await client.post(f"/spaces/{space['id']}/sessions", json={})).json()["session"]
    sentinel = "completed-tutor-answer"
    async with client.lifecycle_db.session() as db:
        frozen = ContextSnapshot(project_id=project["id"], space_id=space["id"], session_id=theme["id"],
            scope="session", resolved_context={"source_dependencies": {
                "version": 1, "material_ids": [material["id"]], "memory_refs": [], "snapshot_ids": [],
            }})
        db.add(frozen)
        await db.flush()
        run = ExecutionRun(project_id=project["id"], session_id=theme["id"], kind=kind,
                           status="succeeded", context_snapshot_id=frozen.id, result={"message": sentinel})
        db.add(run)
        await db.flush()
        db.add_all([
            Message(session_id=theme["id"], context_snapshot_id=frozen.id, run_id=run.id,
                    seq=1, role="assistant", content=sentinel),
            UsageRecord(request_id=f"run:{run.id}", project_id=project["id"], run_id=run.id,
                        purpose=kind, model="mock", status="settled", input_tokens=8, output_tokens=4),
        ])
        await db.commit()
    await _close_content(client, "material", material, "deleted")
    response = await client.get(f"/runs/{run.id}")
    assert response.status_code == 200, response.text
    response = await client.get(f"/sessions/{theme['id']}/messages")
    assert response.status_code == 200 and response.json()[0]["content"] == sentinel
    assert response.json()[0]["future_context"] == {"available": False, "reason": "CONTENT_LIFECYCLE_CLOSED"}
    async with client.lifecycle_db.session() as db:
        from src.agents.dependencies import freeze_conversation

        conversation = await freeze_conversation(db, project_id=project["id"], session_id=theme["id"])
        assert conversation["messages"] == []
        assert [item["reason"] for item in conversation["excluded"]] == ["CONTENT_LIFECYCLE_CLOSED"]
    usage = await client.get("/usage")
    record = next(item for item in usage.json()["records"] if item["run_id"] == run.id)
    assert (record["input_tokens"], record["output_tokens"]) == (8, 4)


async def test_archived_delivery_blocks_new_task_and_run(lifecycle_client, tmp_path):
    client = lifecycle_client
    project, space, material, delivery, _, _, task = await _proposal_fixture(client, tmp_path, confirm=True)
    draft = (await client.post(f"/projects/{project['id']}/proposals", json={
        "space_id": space["id"], "title": "Second", "goal": "study",
        "acceptance_criteria": "review", "material_id": material["id"],
    })).json()
    path = f"/spaces/{delivery['id']}/lifecycle"
    preview = (await client.get(path + "-impact", params={"operation": "archive"})).json()
    assert (await client.post(path, json={"state": "archived", "expected_lifecycle_revision": 1,
                                        "dependency_digest": preview["dependency_digest"]})).status_code == 200
    assert (await client.post(f"/proposals/{draft['id']}/decision", json={
        "decision": "confirm", "expected_version": 1, "delivery_space_id": delivery["id"],
    })).status_code == 409
    assert (await client.post(f"/tasks/{task['id']}/runs", json={})).status_code == 409
    assert (await client.get(f"/tasks/{task['id']}")).status_code == 200


async def _proposal_fixture(client, tmp_path, *, confirm=False):
    project, space, material = await _content_fixture(client, tmp_path)
    delivery = next(row for row in (await client.get(f"/projects/{project['id']}/spaces")).json() if "work" in row["capabilities"])
    theme = (await client.post(f"/spaces/{space['id']}/sessions", json={})).json()["session"]
    proposal = (await client.post(f"/projects/{project['id']}/proposals", json={
        "space_id": space["id"], "session_id": theme["id"], "title": "Private proposal",
        "goal": "proposal-body-sentinel", "acceptance_criteria": "Review", "material_id": material["id"],
    })).json()
    task = None
    if confirm:
        response = await client.post(f"/proposals/{proposal['id']}/decision", json={
            "decision": "confirm", "expected_version": 1, "delivery_space_id": delivery["id"],
        })
        assert response.status_code == 200
        task = response.json()["tasks"][0]
        assert task["session_id"] is None  # Separate delivery Space must not lose the source dependency.
    return project, space, material, delivery, theme, proposal, task


@pytest.mark.parametrize("operation", ["patch", "confirm", "reject", "task_read", "task_run", "overviews"])
async def test_proposal_and_task_cannot_bypass_redacted_source(lifecycle_client, tmp_path, operation):
    project, space, _material, delivery, theme, proposal, task = await _proposal_fixture(
        lifecycle_client, tmp_path, confirm=operation.startswith("task") or operation == "overviews",
    )
    await lifecycle_client.patch(f"/sessions/{theme['id']}", json={"status": "paused", "expected_revision": 1})
    await _close_content(lifecycle_client, "session", theme, "redacted")
    if operation == "overviews":
        for path in (f"/projects/{project['id']}/overview", f"/spaces/{delivery['id']}/overview"):
            response = await lifecycle_client.get(path)
            assert response.status_code == 200 and "proposal-body-sentinel" not in response.text
        return
    if operation == "patch":
        response = await lifecycle_client.patch(f"/proposals/{proposal['id']}", json={})
    elif operation in {"confirm", "reject"}:
        response = await lifecycle_client.post(f"/proposals/{proposal['id']}/decision", json={
            "decision": operation, "expected_version": 1, "delivery_space_id": delivery["id"],
        })
    elif operation == "task_read":
        response = await lifecycle_client.get(f"/tasks/{task['id']}")
    else:
        response = await lifecycle_client.post(f"/tasks/{task['id']}/runs", json={"permission_level": 0, "network_enabled": False})
    assert response.status_code == 410, response.text


async def test_deleted_material_cannot_launch_new_task_run(lifecycle_client, tmp_path):
    from sqlalchemy import func, select

    from src.models import ExecutionRun

    _project, _space, material, _delivery, _theme, _proposal, task = await _proposal_fixture(lifecycle_client, tmp_path, confirm=True)
    await _close_content(lifecycle_client, "material", material, "deleted")
    response = await lifecycle_client.post(f"/tasks/{task['id']}/runs", json={"permission_level": 0, "network_enabled": False})
    assert response.status_code == 410, response.text
    async with lifecycle_client.lifecycle_db.session() as db:
        assert await db.scalar(select(func.count()).select_from(ExecutionRun)) == 0


async def _cross_project_evidence_fixture(client):
    from src.models import Assessment

    source = (await client.post("/projects", json={"title": "Evidence source"})).json()
    space = (await client.get(f"/projects/{source['id']}/spaces")).json()[0]
    theme = (await client.post(f"/spaces/{space['id']}/sessions", json={})).json()["session"]
    await client.patch(f"/sessions/{theme['id']}", json={"status": "paused", "expected_revision": 1})
    async with client.lifecycle_db.session() as db:
        evidence = Assessment(project_id=source["id"], session_id=theme["id"], kind="self_report",
                              findings={"summary": "source-evidence-sentinel"}, confirmed_by_user=True)
        db.add(evidence)
        await db.commit()
        evidence_id = evidence.id
    target = (await client.post("/projects", json={"title": "Evidence consumer"})).json()
    run = (await client.post(f"/projects/{target['id']}/navigator", json={
        "assessment_ids": [evidence_id], "request_id": "cross-project",
    })).json()
    return source, theme, run


async def test_source_session_cannot_close_while_cross_project_evidence_run_is_active(lifecycle_client):
    from sqlalchemy import func, select

    from src.models import ContentLifecycle

    source, theme, _run = await _cross_project_evidence_fixture(lifecycle_client)
    preview = (await lifecycle_client.get(f"/projects/{source['id']}/lifecycle-impact")).json()
    response = await lifecycle_client.post(f"/content-lifecycle/session/{theme['id']}", json={
        "state": "redacted", "expected_revision": 1, "dependency_digest": preview["dependency_digest"],
    })
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "LIFECYCLE_BUSY"
    async with lifecycle_client.lifecycle_db.session() as db:
        assert await db.scalar(select(func.count()).select_from(ContentLifecycle)) == 0


async def test_legacy_closed_evidence_source_never_enters_model_input(lifecycle_client):
    from src.models import ContentLifecycle, ExecutionRun
    from src.runtime.domain_handlers import model_input

    _source, theme, run = await _cross_project_evidence_fixture(lifecycle_client)
    async with lifecycle_client.lifecycle_db.session() as db:
        db.add(ContentLifecycle(kind="session", content_id=theme["id"], state="redacted", dependency_digest="0" * 64, reason="legacy fixture"))
        await db.commit()
        item = await db.get(ExecutionRun, run["id"])
    with pytest.raises(AppError) as error:
        await model_input(SimpleNamespace(db=lifecycle_client.lifecycle_db), item)
    assert error.value.status == 410


async def test_material_delete_and_annotation_are_serialized(lifecycle_client, tmp_path, monkeypatch):
    import asyncio
    import threading

    from src.materials import service

    project, _space, material = await _content_fixture(lifecycle_client, tmp_path)
    preview = (await lifecycle_client.get(f"/projects/{project['id']}/lifecycle-impact")).json()
    entered, release = threading.Event(), threading.Event()
    original = service.read_snapshot_file

    def delayed_read(*args):
        entered.set()
        assert release.wait(5)
        return original(*args)

    monkeypatch.setattr(service, "read_snapshot_file", delayed_read)
    write = asyncio.create_task(lifecycle_client.post(f"/materials/{material['id']}/annotations", json={
        "path": "example.py", "start_line": 1, "end_line": 1, "note": "concurrent annotation",
    }))
    assert await asyncio.to_thread(entered.wait, 3)
    close = asyncio.create_task(lifecycle_client.post(f"/content-lifecycle/material/{material['id']}", json={
        "state": "deleted", "expected_revision": 1, "dependency_digest": preview["dependency_digest"],
    }))
    deleted_first = False
    try:
        try:
            deleted = await asyncio.wait_for(asyncio.shield(close), timeout=0.5)
            deleted_first = deleted.status_code == 200
        except asyncio.TimeoutError:
            pass
    finally:
        release.set()
    written, deleted = await asyncio.gather(write, close)
    assert not (deleted_first and written.status_code == 201), "Annotation committed after the Material deletion had already succeeded"
    assert written.status_code in {201, 410}
    assert deleted.status_code in {200, 409}


async def test_mastery_history_hides_closed_source_without_changing_mastery_state(lifecycle_client):
    from src.models import Assessment, MasteryProposal

    project = (await lifecycle_client.post("/projects", json={"title": "Mastery privacy"})).json()
    space = (await lifecycle_client.get(f"/projects/{project['id']}/spaces")).json()[0]
    graph = (await lifecycle_client.get(f"/spaces/{space['id']}/graph")).json()["graph"]
    candidate = (await lifecycle_client.post(f"/graphs/{graph['id']}/versions", json={
        "nodes": [{"client_key": "n", "title": "Functions", "objective": "Understand return values"}], "edges": [],
    })).json()
    version = (await lifecycle_client.post(f"/graph-versions/{candidate['id']}/decision", json={
        "decision": "confirm", "expected_active_version_id": None,
    })).json()
    node = version["nodes"][0]
    changed = await lifecycle_client.patch(f"/nodes/{node['node_id']}/mastery", json={
        "node_revision_id": node["node_revision_id"], "level": "understood", "notes": "User report", "expected_revision": 0,
    })
    assert changed.status_code == 200
    theme = (await lifecycle_client.post(f"/spaces/{space['id']}/sessions", json={})).json()["session"]
    async with lifecycle_client.lifecycle_db.session() as db:
        evidence = Assessment(project_id=project["id"], node_id=node["node_id"], node_revision_id=node["node_revision_id"],
                              session_id=theme["id"], kind="tutor_evaluation", findings={"summary": "mastery-source-sentinel"})
        db.add(evidence)
        await db.flush()
        db.add(MasteryProposal(node_id=node["node_id"], competency_version=1, assessment_id=evidence.id,
                               base_mastery_revision=1, suggested_level="applied", reason="mastery-source-sentinel", status="pending"))
        await db.commit()
    await lifecycle_client.patch(f"/sessions/{theme['id']}", json={"status": "paused", "expected_revision": 1})
    await _close_content(lifecycle_client, "session", theme, "redacted")
    response = await lifecycle_client.get(f"/nodes/{node['node_id']}/mastery", params={"node_revision_id": node["node_revision_id"]})
    assert response.status_code == 200
    assert response.json()["state"]["level"] == "understood"
    assert "mastery-source-sentinel" not in response.text


async def test_archiving_source_session_preserves_independent_evidence_and_task(lifecycle_client, tmp_path):
    from src.models import Assessment

    project, _space, _material, _delivery, theme, _proposal, task = await _proposal_fixture(lifecycle_client, tmp_path, confirm=True)
    await lifecycle_client.patch(f"/sessions/{theme['id']}", json={"status": "paused", "expected_revision": 1})
    async with lifecycle_client.lifecycle_db.session() as db:
        evidence = Assessment(project_id=project["id"], session_id=theme["id"], kind="self_report", confirmed_by_user=True,
                              findings={"summary": "independent approved evidence"})
        db.add(evidence)
        await db.commit()
        evidence_id = evidence.id
    await _close_content(lifecycle_client, "session", theme, "archived")
    target = (await lifecycle_client.post("/projects", json={"title": "Independent consumer"})).json()
    navigator = await lifecycle_client.post(f"/projects/{target['id']}/navigator", json={
        "assessment_ids": [evidence_id], "request_id": "archived-origin",
    })
    assert navigator.status_code == 201, navigator.text
    launched = await lifecycle_client.post(f"/tasks/{task['id']}/runs", json={"permission_level": 0, "network_enabled": False})
    assert launched.status_code == 201, launched.text
    assert launched.json()["session_id"] is None


async def test_message_snapshot_does_not_expose_redacted_evidence_source(lifecycle_client):
    from src.models import Artifact, Assessment, ContextSnapshot, Message

    source = (await lifecycle_client.post("/projects", json={"title": "Frozen source"})).json()
    space = (await lifecycle_client.get(f"/projects/{source['id']}/spaces")).json()[0]
    theme = (await lifecycle_client.post(f"/spaces/{space['id']}/sessions", json={})).json()["session"]
    async with lifecycle_client.lifecycle_db.session() as db:
        evidence = Assessment(project_id=source["id"], session_id=theme["id"], kind="self_report", confirmed_by_user=True,
                              findings={"summary": "frozen-body-sentinel"})
        db.add(evidence)
        await db.commit()
        evidence_id = evidence.id
    target = (await lifecycle_client.post("/projects", json={"title": "Frozen consumer"})).json()
    target_space = (await lifecycle_client.get(f"/projects/{target['id']}/spaces")).json()[0]
    consumer = (await lifecycle_client.post(f"/spaces/{target_space['id']}/sessions", json={})).json()["session"]
    selected = await lifecycle_client.patch(f"/sessions/{consumer['id']}/evidence", json={
        "assessment_ids": [evidence_id], "expected_revision": 1,
    })
    assert selected.status_code == 200
    sent = (await lifecycle_client.post(f"/sessions/{consumer['id']}/messages", json={
        "content": "My independent question", "request_id": "frozen", "expected_session_revision": 2,
    })).json()
    await lifecycle_client.post(f"/runs/{sent['run']['id']}/cancel")
    artifact = (await lifecycle_client.post(f"/projects/{target['id']}/artifacts", json={
        "title": "Derived answer", "content": "frozen-body-sentinel", "session_id": consumer['id'],
    })).json()
    async with lifecycle_client.lifecycle_db.session() as db:
        item = await db.get(Artifact, artifact['id'])
        item.source_run_id = sent['run']['id']
        snapshot = await db.get(ContextSnapshot, sent['message']['context_snapshot_id'])
        frozen_refs = list(snapshot.evidence_refs)
        db.add(Message(session_id=consumer['id'], seq=2, context_snapshot_id=snapshot.id,
                       role="assistant", content="frozen-body-sentinel", run_id=sent['run']['id']))
        await db.commit()
    await lifecycle_client.patch(f"/sessions/{theme['id']}", json={"status": "paused", "expected_revision": 1})
    await _close_content(lifecycle_client, "session", theme, "redacted")
    for path in (f"/sessions/{consumer['id']}/messages", f"/shared-content/session/{consumer['id']}"):
        response = await lifecycle_client.get(path)
        assert response.status_code == 200
        assert "My independent question" in response.text
        assert "frozen-body-sentinel" not in response.text
    for path in (f"/artifacts/{artifact['id']}/versions", f"/shared-content/artifact/{artifact['id']}"):
        response = await lifecycle_client.get(path)
        assert response.status_code == 410, response.text
        assert "frozen-body-sentinel" not in response.text
    for path in (f"/projects/{target['id']}/artifacts", f"/projects/{target['id']}/overview",
                 f"/spaces/{target_space['id']}/overview"):
        response = await lifecycle_client.get(path)
        assert response.status_code == 200
        assert "frozen-body-sentinel" not in response.text
    async with lifecycle_client.lifecycle_db.session() as db:
        assert (await db.get(ContextSnapshot, sent['message']['context_snapshot_id'])).evidence_refs == frozen_refs


@pytest.mark.parametrize("origin", ["run", "snapshot"])
async def test_legacy_evidence_origin_blocks_source_close_while_consumer_is_active(lifecycle_client, origin):
    from src.models import Assessment, ContextSnapshot, ExecutionRun

    source, theme, consumer = await _cross_project_evidence_fixture(lifecycle_client)
    async with lifecycle_client.lifecycle_db.session() as db:
        consuming_run = await db.get(ExecutionRun, consumer['id'])
        frozen = await db.get(ContextSnapshot, consuming_run.context_snapshot_id)
        evidence = await db.get(Assessment, frozen.evidence_refs[0]['assessment_id'])
        evidence.session_id = None
        if origin == "run":
            source_run = ExecutionRun(project_id=source['id'], session_id=theme['id'], kind="chat", status="succeeded")
            db.add(source_run)
            await db.flush()
            evidence.source_run_id = source_run.id
        else:
            source_snapshot = ContextSnapshot(project_id=source['id'], scope="session", space_id=theme['space_id'],
                                              session_id=theme['id'])
            db.add(source_snapshot)
            await db.flush()
            evidence.context_snapshot_id = source_snapshot.id
        await db.commit()
    preview = (await lifecycle_client.get(f"/projects/{source['id']}/lifecycle-impact")).json()
    response = await lifecycle_client.post(f"/content-lifecycle/session/{theme['id']}", json={
        "state": "redacted", "expected_revision": 1, "dependency_digest": preview['dependency_digest'],
    })
    assert response.status_code == 409, response.text
    assert response.json()['error']['code'] == "LIFECYCLE_BUSY"


@pytest.mark.parametrize("operation", ["overview", "patch", "confirm", "task_read", "task_run"])
async def test_generated_proposal_and_task_hide_redacted_frozen_evidence(lifecycle_client, operation):
    from src.models import ExecutionRun

    source, theme, run = await _cross_project_evidence_fixture(lifecycle_client)
    target_id = run['project_id']
    target_space = (await lifecycle_client.get(f"/projects/{target_id}/spaces")).json()[0]
    delivery = (await lifecycle_client.post(f"/projects/{target_id}/spaces", json={
        "name": "Delivery", "capabilities": ["work"],
    })).json()
    proposal = (await lifecycle_client.post(f"/projects/{target_id}/proposals", json={
        "space_id": target_space['id'], "title": "Evidence draft", "goal": "frozen-body-sentinel",
        "acceptance_criteria": "Reviewed by user",
    })).json()
    async with lifecycle_client.lifecycle_db.session() as db:
        item = await db.get(ExecutionRun, run['id'])
        item.kind = "proposal"
        item.status = "succeeded"
        # This identifier is written by handle_model after creating the ORM
        # Proposal; it is not supplied in untrusted model text.
        item.result = {"proposal_id": proposal['id']}
        await db.commit()
    task = None
    if operation.startswith("task"):
        confirmed = await lifecycle_client.post(f"/proposals/{proposal['id']}/decision", json={
            "decision": "confirm", "expected_version": 1, "delivery_space_id": delivery['id'],
        })
        assert confirmed.status_code == 200, confirmed.text
        task = confirmed.json()['tasks'][0]
    await _close_content(lifecycle_client, "session", theme, "redacted")
    if operation == "overview":
        for path in (f"/projects/{target_id}/overview", f"/spaces/{target_space['id']}/overview"):
            response = await lifecycle_client.get(path)
            assert response.status_code == 200
            assert "frozen-body-sentinel" not in response.text
        return
    if operation == "patch":
        response = await lifecycle_client.patch(f"/proposals/{proposal['id']}", json={"expected_version": 1})
    elif operation == "confirm":
        response = await lifecycle_client.post(f"/proposals/{proposal['id']}/decision", json={
            "decision": "confirm", "expected_version": 1, "delivery_space_id": delivery['id'],
        })
    elif operation == "task_read":
        response = await lifecycle_client.get(f"/tasks/{task['id']}")
    else:
        response = await lifecycle_client.post(f"/tasks/{task['id']}/runs", json={"network_enabled": False})
    assert response.status_code == 410, response.text
    assert "frozen-body-sentinel" not in response.text
