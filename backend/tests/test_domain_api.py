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


@pytest.fixture
async def domain_client(tmp_path):
    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'domain.db').as_posix()}")
    await db.create_tables()
    app = FastAPI()
    app.state.db = db
    app.state.settings = SimpleNamespace(data_dir=tmp_path / "data")
    for name in ("identity", "projects", "spaces", "sessions", "agents", "learning", "practices", "materials", "memory", "work"):
        try:
            router = importlib.import_module(f"src.{name}.router").router
        except (ImportError, ModuleNotFoundError):
            continue
        app.include_router(router, prefix="/api/v1")
    try:
        app.include_router(importlib.import_module("src.content_sharing").router, prefix="/api/v1")
    except ModuleNotFoundError:
        pass
    async def isolated():
        async with db.session() as session:
            yield session
    app.dependency_overrides[get_session] = isolated
    @app.exception_handler(AppError)
    async def errors(_request, exc):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1") as client:
        client.db = db
        yield client
    await db.close()


async def new_project(client):
    response = await client.post("/projects", json={"title": "Domain", "goal": "Learn"})
    assert response.status_code == 201, response.text
    p = response.json()
    spaces = (await client.get(f"/projects/{p['id']}/spaces")).json()
    return p, next(s for s in spaces if "learning" in s["capabilities"]), next(s for s in spaces if "work" in s["capabilities"])


async def graph_version(client, space, base=None, node_id=None, objective="Use functions"):
    graph = (await client.get(f"/spaces/{space['id']}/graph")).json()["graph"]
    response = await client.post(f"/graphs/{graph['id']}/versions", json={"base_version_id": base, "nodes": [{"client_key": "f", "node_id": node_id, "title": "Functions", "objective": objective, "knowledge_points": ["return"]}], "edges": []})
    assert response.status_code == 201, response.text
    return graph, response.json()


@pytest.mark.parametrize("kind,plural", [("material", "materials"), ("session", "sessions"),
                                         ("evidence", "assessments"), ("artifact", "artifacts")])
async def test_shared_content_identity_and_persistent_origin_protection(domain_client, kind, plural):
    from src.models import Artifact, ArtifactVersion, Assessment, Material, Session

    source, source_space, _ = await new_project(domain_client)
    target, target_space, _ = await new_project(domain_client)
    async with domain_client.db.session() as db:
        items = {
            "material": Material(project_id=source["id"], title="source", source_path="unchanged", snapshot_path="unchanged", manifest={}),
            "session": Session(project_id=source["id"], space_id=source_space["id"], title="history", status="paused"),
            "evidence": Assessment(project_id=source["id"], kind="self_report", confirmed_by_user=True, findings={"summary": "verified"}),
            "artifact": Artifact(project_id=source["id"], title="accepted", creator_kind="user", kind="note", status="accepted", visibility="project"),
        }
        entity = items[kind]
        db.add(entity)
        await db.flush()
        if kind == "artifact":
            version = ArtifactVersion(artifact_id=entity.id, version=1, content="unchanged", content_hash="stable")
            db.add(version)
            await db.flush()
            entity.current_version_id = version.id
        identifier = entity.id
        await db.commit()
    endpoint = f"/{plural}/{identifier}/associations"
    response = await domain_client.post(endpoint, json={"project_id": target["id"]})
    assert response.status_code == 201, response.text
    first = response.json()
    second = await domain_client.post(endpoint, json={"space_id": target_space["id"]})
    assert second.status_code == 201, second.text
    assert (await domain_client.post(endpoint, json={"project_id": target["id"]})).status_code == 409
    assert (await domain_client.post(endpoint, json={})).status_code == 422
    overview = (await domain_client.get(f"/projects/{target['id']}/overview")).json()
    key = f"{kind}_items"
    assert [entry["content"]["id"] for entry in overview[key]] == [identifier]
    space_overview = (await domain_client.get(f"/spaces/{target_space['id']}/overview")).json()
    assert [entry["content"]["id"] for entry in space_overview[key]] == [identifier]
    history = await domain_client.get(f"/shared-content/{kind}/{identifier}")
    assert history.status_code == 200 and history.json()["content"]["project_id"] == source["id"]
    if kind == "session":
        assert history.json()["content"]["status"] == "paused" and history.json()["content"]["revision"] == 1
    blocked = await domain_client.delete(f"/projects/{source['id']}")
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "CONTENT_RETAINED"
    assert (await domain_client.delete(f"{endpoint}/{first['id']}")).status_code == 204
    assert (await domain_client.delete(f"{endpoint}/{second.json()['id']}")).status_code == 204
    assert (await domain_client.delete(f"/projects/{target['id']}")).status_code == 204
    assert (await domain_client.delete(f"/projects/{source['id']}")).status_code == 409
    assert (await domain_client.get(f"/shared-content/{kind}/{identifier}")).status_code == 200


async def test_sharing_rejects_foreign_workspace_unapproved_evidence_and_private_artifacts(domain_client):
    from sqlalchemy import func

    from src.models import Artifact, Assessment, MasteryState, Material, Project, Space, Workspace

    source, source_space, _ = await new_project(domain_client)
    target, _, _ = await new_project(domain_client)
    async with domain_client.db.session() as db:
        owned = await db.get(Project, source["id"])
        workspace = await db.get(Workspace, owned.workspace_id)
        other = Workspace(owner_user_id=workspace.owner_user_id, name="Other")
        db.add(other)
        await db.flush()
        foreign = Project(workspace_id=other.id, title="Private")
        db.add(foreign)
        await db.flush()
        foreign_space = Space(project_id=foreign.id, name="Private", capabilities=["reading"])
        private_material = Material(project_id=foreign.id, title="secret", source_path="", snapshot_path="", manifest={})
        material = Material(project_id=source["id"], title="own", source_path="", snapshot_path="", manifest={})
        evidence = Assessment(project_id=source["id"], kind="self_report", confirmed_by_user=False)
        artifact = Artifact(project_id=source["id"], title="private", creator_kind="user", kind="note", status="draft", visibility="run_only")
        db.add_all([foreign_space, private_material, material, evidence, artifact])
        await db.commit()
        ids = {"foreign": foreign.id, "space": foreign_space.id, "private": private_material.id,
               "material": material.id, "evidence": evidence.id, "artifact": artifact.id}
        assert await db.scalar(select(func.count()).select_from(MasteryState)) == 0
    for payload in ({"project_id": ids["foreign"]}, {"space_id": ids["space"]}):
        assert (await domain_client.post(f"/materials/{ids['material']}/associations", json=payload)).status_code == 404
    assert (await domain_client.post(f"/materials/{ids['private']}/associations", json={"project_id": target["id"]})).status_code == 404
    assert (await domain_client.get(f"/shared-content/material/{ids['private']}")).status_code == 404
    assert (await domain_client.get(f"/shared-content/material/{ids['private']}/file", params={"path": "secret.py"})).status_code == 404
    assert (await domain_client.get(f"/projects/{ids['foreign']}/overview")).status_code == 404
    assert (await domain_client.get(f"/spaces/{ids['space']}/overview")).status_code == 404
    for kind, plural in (("evidence", "assessments"), ("artifact", "artifacts")):
        assert (await domain_client.post(f"/{plural}/{ids[kind]}/associations", json={"project_id": target["id"]})).status_code == 409
        assert (await domain_client.get(f"/shared-content/{kind}/{ids[kind]}")).status_code == 409
        assert (await domain_client.get("/shared-content", params={"kind": kind})).json() == []
    async with domain_client.db.session() as db:
        evidence = await db.get(Assessment, ids["evidence"])
        evidence.confirmed_by_user = True
        artifact = await db.get(Artifact, ids["artifact"])
        artifact.status, artifact.visibility = "accepted", "project"
        await db.commit()
    associations = {}
    for kind, plural in (("evidence", "assessments"), ("artifact", "artifacts")):
        response = await domain_client.post(f"/{plural}/{ids[kind]}/associations", json={"space_id": source_space["id"]})
        assert response.status_code == 201, response.text
        associations[kind] = response.json()["id"]
    async with domain_client.db.session() as db:
        (await db.get(Assessment, ids["evidence"])).confirmed_by_user = False
        (await db.get(Artifact, ids["artifact"])).visibility = "run_only"
        await db.commit()
        assert await db.scalar(select(func.count()).select_from(MasteryState)) == 0
    overview = (await domain_client.get(f"/spaces/{source_space['id']}/overview")).json()
    assert overview["evidence_items"] == overview["artifact_items"] == []
    for kind, plural in (("evidence", "assessments"), ("artifact", "artifacts")):
        assert (await domain_client.post(f"/{plural}/{ids[kind]}/associations", json={"project_id": target["id"]})).status_code == 409
        assert (await domain_client.delete(f"/{plural}/{ids[kind]}/associations/{associations[kind]}")).status_code == 204


async def test_shared_session_readonly_history_and_later_dependency_retention(domain_client):
    from sqlalchemy import func

    from src.models import (
        Assessment,
        ContentRetention,
        ContextSnapshot,
        ExecutionRun,
        Material,
        Message,
        Session,
        SessionEvidence,
    )

    source, source_space, _ = await new_project(domain_client)
    target, _, _ = await new_project(domain_client)
    dependency, _, _ = await new_project(domain_client)
    unrelated, _, _ = await new_project(domain_client)
    async with domain_client.db.session() as db:
        unrelated_material = Material(project_id=unrelated["id"], title="not a context dependency", source_path="", snapshot_path="", manifest={})
        db.add(unrelated_material)
        await db.flush()
        theme = Session(project_id=source["id"], space_id=source_space["id"], title="Paused history", status="paused", revision=7)
        db.add(theme)
        await db.flush()
        snapshot = ContextSnapshot(project_id=source["id"], space_id=source_space["id"], session_id=theme.id,
                                   scope="session", focus={"kind": "space", "material_id": unrelated_material.id}, resolved_context={"original": "preserved"})
        db.add(snapshot)
        await db.flush()
        db.add(Message(session_id=theme.id, seq=1, role="user", content="Original", context_snapshot_id=snapshot.id))
        identifier, snapshot_id = theme.id, snapshot.id
        await db.commit()
    response = await domain_client.post(f"/sessions/{identifier}/associations", json={"project_id": target["id"]})
    assert response.status_code == 201, response.text
    # Future original conversations can add valid dependencies after sharing.
    async with domain_client.db.session() as db:
        evidence = Assessment(project_id=dependency["id"], kind="self_report", confirmed_by_user=True,
                              findings={"project_id": unrelated["id"], "summary": "content is not a dependency"})
        db.add(evidence)
        await db.flush()
        db.add(SessionEvidence(session_id=identifier, assessment_id=evidence.id))
        frozen = await db.get(ContextSnapshot, snapshot_id)
        frozen.evidence_refs = [{"assessment_id": evidence.id, "confirmation_revision": 1}]
        await db.commit()
    before = (await domain_client.get(f"/shared-content/session/{identifier}")).json()
    assert before["read_only"] is True
    assert before["content"]["status"] == "paused" and before["content"]["revision"] == 7
    assert before["messages"][0]["content"] == "Original"
    assert before["messages"][0]["context_snapshot"]["resolved_context"] == {"original": "preserved"}
    blocked = await domain_client.delete(f"/projects/{dependency['id']}")
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "CONTENT_RETAINED"
    assert (await domain_client.delete(f"/projects/{unrelated['id']}")).status_code == 204
    after = (await domain_client.get(f"/shared-content/session/{identifier}")).json()
    assert before == after
    async with domain_client.db.session() as db:
        assert await db.scalar(select(func.count()).select_from(ExecutionRun)) == 0
        assert await db.scalar(select(ContentRetention.id).where(ContentRetention.source_project_id == unrelated["id"])) is None


async def test_shared_artifact_retains_run_file_origin_and_blocked_delete_preserves_usage(domain_client, tmp_path):
    from src.models import Artifact, ArtifactVersion, ExecutionRun, UsageRecord

    source, _, _ = await new_project(domain_client)
    target, _, _ = await new_project(domain_client)
    file_origin, _, _ = await new_project(domain_client)
    async with domain_client.db.session() as db:
        run = ExecutionRun(project_id=file_origin["id"], kind="coding", status="succeeded")
        db.add(run)
        await db.flush()
        artifact = Artifact(project_id=source["id"], title="shared file", creator_kind="user", kind="note",
                            status="accepted", visibility="project", source_run_id=run.id)
        db.add(artifact)
        await db.flush()
        version = ArtifactVersion(artifact_id=artifact.id, version=1, content=None, file_relpath="retained.txt",
                                  content_hash="same-file", source_run_id=run.id)
        db.add(version)
        await db.flush()
        artifact.current_version_id = version.id
        usage = UsageRecord(project_id=file_origin["id"], run_id=run.id, request_id="keep-payload", purpose="coding",
                            model="fixture", request_payload={"original": "request"}, response_payload={"original": "response"})
        db.add(usage)
        await db.commit()
        identifier, run_id, usage_id = artifact.id, run.id, usage.id
    file = tmp_path / "data" / "runs" / run_id / "retained.txt"
    file.parent.mkdir(parents=True)
    file.write_text("retained", encoding="utf-8")
    response = await domain_client.post(f"/artifacts/{identifier}/associations", json={"project_id": target["id"]})
    assert response.status_code == 201, response.text
    assert (await domain_client.delete(f"/projects/{file_origin['id']}")).status_code == 409
    assert file.read_text(encoding="utf-8") == "retained"
    detail = (await domain_client.get(f"/shared-content/artifact/{identifier}")).json()
    assert detail["current_version"]["content_hash"] == "same-file"
    async with domain_client.db.session() as db:
        persisted = await db.get(UsageRecord, usage_id)
        assert persisted.request_payload == {"original": "request"}
        assert persisted.response_payload == {"original": "response"}
        assert await db.get(ExecutionRun, run_id) is not None


async def test_independent_work_item_lifecycle_has_no_execution_side_effects(domain_client, monkeypatch):
    from sqlalchemy import func, select

    from src.models import (
        Artifact,
        ContextSnapshot,
        ExecutionRun,
        Project,
        Proposal,
        Session,
        Space,
        Task,
        UsageRecord,
    )
    from src.work import router as work_router

    created = await domain_client.post("/work-items", json={"title": "  Prepare protein dataset  "})
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["title"] == "Prepare protein dataset" and item["status"] == "planned"
    assert item["creation_kind"] == "manual" and item["origin"] == "work" and item["revision"] == 1
    assert item["instructions"] == item["acceptance_criteria"] == ""
    assert all(item[field] is None for field in ("project_id", "space_id", "proposal_id", "session_id"))
    assert (await domain_client.get(f"/tasks/{item['id']}")).json() == item
    second = await domain_client.post("/work-items", json={"title": "Other task"})
    assert second.status_code == 201 and second.json()["id"] != item["id"]
    for revision, status in enumerate(("in_progress", "completed", "planned"), 1):
        response = await domain_client.patch(f"/work-items/{item['id']}", json={
            "title": "Dataset preparation", "instructions": "Keep the source", "acceptance_criteria": "Rows checked",
            "status": status, "expected_revision": revision,
        })
        assert response.status_code == 200, response.text
        updated = response.json()
        assert updated["id"] == item["id"] and updated["revision"] == revision + 1
        assert updated["status"] == status and updated["origin"] == "work"
        assert (await domain_client.get(f"/work-items/{item['id']}")).json() == updated
    assert {row["id"] for row in (await domain_client.get("/work-items")).json()} == {item["id"], second.json()["id"]}

    async def forbidden(*args, **kwargs):
        raise AssertionError("Manual tasks must not enter execution preparation")

    for name in ("lock_project", "freeze_context", "resolve_agent", "create_run"):
        monkeypatch.setattr(work_router, name, forbidden)
    rejected = await domain_client.post(f"/tasks/{item['id']}/runs", json={})
    assert rejected.status_code == 409 and rejected.json()["error"]["code"] == "MANUAL_TASK_NOT_EXECUTABLE"
    await domain_client.db.close()
    reopened = Database(domain_client.db.url)
    try:
        async with reopened.session() as session:
            persisted = await session.get(Task, item["id"])
            assert persisted.status == "planned" and persisted.instructions == "Keep the source" and persisted.revision == 4
            for model in (Project, Space, Proposal, Session, ContextSnapshot, ExecutionRun, UsageRecord, Artifact):
                assert await session.scalar(select(func.count()).select_from(model)) == 0
    finally:
        await reopened.close()


async def test_independent_work_protects_mode_fields_workspace_and_cas(domain_client):
    from src.models import Task, Workspace

    created = await domain_client.post("/work-items", json={"title": "Task"})
    assert created.status_code == 201, created.text
    item = created.json()
    for field, value in {"workspace_id": "forged", "project_id": "forged", "space_id": "forged",
                         "proposal_id": "forged", "session_id": "forged", "creation_kind": "proposal",
                         "origin": "unknown", "revision": 8, "updated_at": "forged"}.items():
        assert (await domain_client.post("/work-items", json={"title": "Task", field: value})).status_code == 422
        assert (await domain_client.patch(f"/work-items/{item['id']}", json={
            "expected_revision": 1, field: value,
        })).status_code == 422
    for payload in ({"title": " "}, {"title": "x" * 201}, {"instructions": "x" * 100_001},
                    {"acceptance_criteria": "x" * 100_001}, {"status": "running"}, {"status": "waiting_review"}):
        assert (await domain_client.post("/work-items", json={"title": "Task", **payload})).status_code == 422
    for field in ("title", "instructions", "acceptance_criteria", "status"):
        assert (await domain_client.patch(f"/work-items/{item['id']}", json={
            "expected_revision": 1, field: None,
        })).status_code == 422
    for revision in (0, True, "1"):
        assert (await domain_client.patch(f"/work-items/{item['id']}", json={"expected_revision": revision})).status_code == 422
    async with domain_client.db.session() as session:
        workspace = await session.get(Workspace, item["workspace_id"])
        other = Workspace(owner_user_id=workspace.owner_user_id, name="Other")
        session.add(other)
        await session.flush()
        foreign = Task(workspace_id=other.id, creation_kind="manual", origin="work", title="Private",
                       instructions="", acceptance_criteria="", status="planned")
        session.add(foreign)
        await session.commit()
        foreign_id = foreign.id
    for identifier in (foreign_id, "missing"):
        assert (await domain_client.get(f"/work-items/{identifier}")).status_code == 404
        assert (await domain_client.get(f"/tasks/{identifier}")).status_code == 404
        assert (await domain_client.patch(f"/work-items/{identifier}", json={
            "expected_revision": 1, "status": "completed",
        })).status_code == 404
    p, learn, work = await new_project(domain_client)
    proposal = (await domain_client.post(f"/projects/{p['id']}/proposals", json={
        "space_id": learn["id"], "title": "Existing", "goal": "Keep legacy", "acceptance_criteria": "Review",
    })).json()
    task = (await domain_client.post(f"/proposals/{proposal['id']}/decision", json={
        "decision": "confirm", "expected_version": 1, "delivery_space_id": work["id"],
    })).json()["tasks"][0]
    assert task["creation_kind"] == "proposal" and task["workspace_id"] == item["workspace_id"]
    assert (await domain_client.get(f"/tasks/{task['id']}")).json() == task
    assert (await domain_client.get(f"/work-items/{task['id']}")).status_code == 404
    assert (await domain_client.patch(f"/work-items/{task['id']}", json={
        "expected_revision": 1, "status": "completed",
    })).status_code == 404
    assert [row["id"] for row in (await domain_client.get("/work-items")).json()] == [item["id"]]
    results = await asyncio.gather(*[
        domain_client.patch(f"/work-items/{item['id']}", json={"title": title, "expected_revision": 1})
        for title in ("First editor", "Second editor")
    ])
    assert sorted(response.status_code for response in results) == [200, 409]
    winner = next(response.json() for response in results if response.status_code == 200)
    assert next(response.json() for response in results if response.status_code == 409)["error"]["code"] == "REVISION_CONFLICT"
    assert winner["revision"] == 2 and (await domain_client.get(f"/work-items/{item['id']}")).json() == winner


async def test_independent_learning_item_persists_without_organization_or_execution(domain_client):
    from sqlalchemy import func, select

    from src.models import ExecutionRun, LearningGraph, Project, Session, Space, UsageRecord

    created = await domain_client.post("/learning-items", json={
        "title": "  Python Fundamentals  ", "goal": "Learn functions",
    })
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["title"] == "Python Fundamentals"
    assert item["space_id"] is None and item["active_version_id"] is None
    assert item["workspace_id"] and item["origin"] == "learning" and item["revision"] == 1
    assert (await domain_client.get("/learning-items")).json() == [item]
    assert (await domain_client.get(f"/learning-items/{item['id']}")).json() == item
    saved = await domain_client.patch(f"/learning-items/{item['id']}", json={
        "title": "Python Functions", "goal": "", "expected_revision": 1,
    })
    assert saved.status_code == 200, saved.text
    updated = saved.json()
    assert updated["id"] == item["id"] and updated["revision"] == 2 and updated["goal"] == ""
    assert updated["created_at"] == item["created_at"] and updated["origin"] == "learning"
    assert (await domain_client.get(f"/learning-items/{item['id']}")).json() == updated
    assert (await domain_client.get("/learning-items")).json() == [updated]
    await domain_client.db.close()
    reopened = Database(domain_client.db.url)
    try:
        async with reopened.session() as session:
            persisted = await session.get(LearningGraph, item["id"])
            assert persisted.title == "Python Functions" and persisted.goal == "" and persisted.revision == 2
            for model in (Project, Space, Session, ExecutionRun, UsageRecord):
                assert await session.scalar(select(func.count()).select_from(model)) == 0
    finally:
        await reopened.close()


async def test_learning_associations_share_identity_and_dedupe_project_views(domain_client):
    item_response = await domain_client.post("/learning-items", json={
        "title": "Python Fundamentals", "goal": "Learn once, use across projects",
    })
    assert item_response.status_code == 201, item_response.text
    item = item_response.json()
    project_a, space_a, space_b = await new_project(domain_client)
    project_b, _, _ = await new_project(domain_client)

    project_link = await domain_client.post(
        f"/learning-items/{item['id']}/associations", json={"project_id": project_a["id"]},
    )
    space_a_link = await domain_client.post(
        f"/learning-items/{item['id']}/associations", json={"space_id": space_a["id"]},
    )
    space_b_link = await domain_client.post(
        f"/learning-items/{item['id']}/associations", json={"space_id": space_b["id"]},
    )
    project_b_link = await domain_client.post(
        f"/learning-items/{item['id']}/associations", json={"project_id": project_b["id"]},
    )
    for response in (project_link, space_a_link, space_b_link, project_b_link):
        assert response.status_code == 201, response.text

    duplicate = await domain_client.post(
        f"/learning-items/{item['id']}/associations", json={"space_id": space_a["id"]},
    )
    assert duplicate.status_code == 409

    listed = await domain_client.get(f"/learning-items/{item['id']}/associations")
    assert listed.status_code == 200 and len(listed.json()) == 4
    project_view = await domain_client.get(f"/projects/{project_a['id']}/overview")
    assert [row["id"] for row in project_view.json()["learning_items"]] == [item["id"]]
    for space in (space_a, space_b):
        view = await domain_client.get(f"/spaces/{space['id']}/overview")
        assert [row["id"] for row in view.json()["learning_items"]] == [item["id"]]

    updated = await domain_client.patch(f"/learning-items/{item['id']}", json={
        "title": "Python Foundations", "goal": item["goal"], "expected_revision": item["revision"],
    })
    assert updated.status_code == 200 and updated.json()["revision"] == 2
    same_identity = (await domain_client.get(f"/projects/{project_a['id']}/overview")).json()["learning_items"]
    assert same_identity == [updated.json()]

    removed = await domain_client.delete(
        f"/learning-items/{item['id']}/associations/{space_a_link.json()['id']}"
    )
    assert removed.status_code == 204
    assert (await domain_client.get(f"/spaces/{space_a['id']}/overview")).json()["learning_items"] == []
    assert [row["id"] for row in (await domain_client.get(
        f"/projects/{project_a['id']}/overview"
    )).json()["learning_items"]] == [item["id"]]

    deleted_project = await domain_client.delete(f"/projects/{project_b['id']}")
    assert deleted_project.status_code == 204
    assert (await domain_client.get(f"/learning-items/{item['id']}")).json() == updated.json()
    assert (await domain_client.get("/learning-items")).json() == [updated.json()]

    # Removing a Project also clears its Space associations, never the independent content.
    deleted_project_with_spaces = await domain_client.delete(f"/projects/{project_a['id']}")
    assert deleted_project_with_spaces.status_code == 204
    assert (await domain_client.get(f"/learning-items/{item['id']}")).json() == updated.json()
    assert (await domain_client.get(f"/learning-items/{item['id']}/associations")).json() == []


async def test_learning_associations_reject_cross_workspace_and_invalid_targets(domain_client):
    from src.models import Project, Space, Workspace

    item = (await domain_client.post("/learning-items", json={"title": "Private Learning"})).json()
    async with domain_client.db.session() as session:
        workspace = await session.get(Workspace, item["workspace_id"])
        foreign_workspace = Workspace(owner_user_id=workspace.owner_user_id, name="Other workspace")
        session.add(foreign_workspace)
        await session.flush()
        foreign_project = Project(workspace_id=foreign_workspace.id, title="Private Project", goal="")
        session.add(foreign_project)
        await session.flush()
        foreign_space = Space(project_id=foreign_project.id, name="Private Space", capabilities=[])
        session.add(foreign_space)
        await session.commit()
        foreign_project_id, foreign_space_id = foreign_project.id, foreign_space.id

    endpoint = f"/learning-items/{item['id']}/associations"
    for payload in ({"project_id": foreign_project_id}, {"space_id": foreign_space_id}):
        response = await domain_client.post(endpoint, json=payload)
        assert response.status_code == 404
    for payload in ({}, {"project_id": foreign_project_id, "space_id": foreign_space_id}):
        assert (await domain_client.post(endpoint, json=payload)).status_code == 422


async def test_work_associations_share_identity_and_dedupe_project_views(domain_client):
    from sqlalchemy import func, select

    from src.models import ExecutionRun, UsageRecord

    item_response = await domain_client.post("/work-items", json={
        "title": "Prepare protein dataset", "instructions": "Clean and split",
    })
    assert item_response.status_code == 201, item_response.text
    item = item_response.json()
    project_a, _learning_space, space_a = await new_project(domain_client)
    project_b, _, _ = await new_project(domain_client)

    project_link = await domain_client.post(
        f"/work-items/{item['id']}/associations", json={"project_id": project_a["id"]},
    )
    space_a_link = await domain_client.post(
        f"/work-items/{item['id']}/associations", json={"space_id": space_a["id"]},
    )
    project_b_link = await domain_client.post(
        f"/work-items/{item['id']}/associations", json={"project_id": project_b["id"]},
    )
    for response in (project_link, space_a_link, project_b_link):
        assert response.status_code == 201, response.text

    duplicate = await domain_client.post(
        f"/work-items/{item['id']}/associations", json={"space_id": space_a["id"]},
    )
    assert duplicate.status_code == 409

    listed = await domain_client.get(f"/work-items/{item['id']}/associations")
    assert listed.status_code == 200 and len(listed.json()) == 3

    # A direct Project link and a Space link inside that Project show the task only once.
    project_view = await domain_client.get(f"/projects/{project_a['id']}/overview")
    assert [row["id"] for row in project_view.json()["task_items"]] == [item["id"]]
    space_view = await domain_client.get(f"/spaces/{space_a['id']}/overview")
    assert [row["id"] for row in space_view.json()["task_items"]] == [item["id"]]

    updated = await domain_client.patch(f"/work-items/{item['id']}", json={
        "status": "in_progress", "expected_revision": item["revision"],
    })
    assert updated.status_code == 200 and updated.json()["revision"] == 2
    same_identity = (await domain_client.get(f"/projects/{project_a['id']}/overview")).json()["task_items"]
    assert same_identity == [updated.json()]

    removed = await domain_client.delete(
        f"/work-items/{item['id']}/associations/{space_a_link.json()['id']}"
    )
    assert removed.status_code == 204
    assert (await domain_client.get(f"/spaces/{space_a['id']}/overview")).json()["task_items"] == []
    assert [row["id"] for row in (await domain_client.get(
        f"/projects/{project_a['id']}/overview"
    )).json()["task_items"]] == [item["id"]]

    # Deleting an associated Project clears only the relation; the manual Task stays org-free.
    assert (await domain_client.delete(f"/projects/{project_b['id']}")).status_code == 204
    assert (await domain_client.get(f"/work-items/{item['id']}")).json() == updated.json()
    assert (await domain_client.get("/work-items")).json() == [updated.json()]
    assert (await domain_client.delete(f"/projects/{project_a['id']}")).status_code == 204
    assert (await domain_client.get(f"/work-items/{item['id']}")).json() == updated.json()
    assert (await domain_client.get(f"/work-items/{item['id']}/associations")).json() == []

    async with domain_client.db.session() as session:
        assert await session.scalar(select(func.count()).select_from(ExecutionRun)) == 0
        assert await session.scalar(select(func.count()).select_from(UsageRecord)) == 0


async def test_work_associations_reject_cross_workspace_and_invalid_targets(domain_client):
    from src.models import Project, Space, Workspace

    item = (await domain_client.post("/work-items", json={"title": "Private task"})).json()
    project, _, _ = await new_project(domain_client)
    async with domain_client.db.session() as session:
        workspace = await session.get(Workspace, item["workspace_id"])
        foreign_workspace = Workspace(owner_user_id=workspace.owner_user_id, name="Other workspace")
        session.add(foreign_workspace)
        await session.flush()
        foreign_project = Project(workspace_id=foreign_workspace.id, title="Private Project", goal="")
        session.add(foreign_project)
        await session.flush()
        foreign_space = Space(project_id=foreign_project.id, name="Private Space", capabilities=[])
        session.add(foreign_space)
        await session.commit()
        foreign_project_id, foreign_space_id = foreign_project.id, foreign_space.id

    endpoint = f"/work-items/{item['id']}/associations"
    for payload in ({"project_id": foreign_project_id}, {"space_id": foreign_space_id},
                    {"project_id": "does-not-exist"}, {"space_id": "does-not-exist"}):
        assert (await domain_client.post(endpoint, json=payload)).status_code == 404
    for payload in ({}, {"project_id": foreign_project_id, "space_id": foreign_space_id}):
        assert (await domain_client.post(endpoint, json=payload)).status_code == 422
    assert (await domain_client.get("/work-items/does-not-exist/associations")).status_code == 404
    assert (await domain_client.post("/work-items/does-not-exist/associations",
                                     json={"project_id": project["id"]})).status_code == 404
    assert (await domain_client.delete(f"{endpoint}/does-not-exist")).status_code == 404
    assert (await domain_client.get(endpoint)).json() == []


async def test_independent_learning_items_protect_fields_and_workspace(domain_client):
    from sqlalchemy import select

    from src.models import LearningGraph, Workspace

    created = await domain_client.post("/learning-items", json={"title": "Python"})
    assert created.status_code == 201, created.text
    item = created.json()
    for field, value in {"workspace_id": "forged", "space_id": "forged", "origin": "unknown",
                         "revision": 9, "active_version_id": "forged", "updated_at": "forged"}.items():
        assert (await domain_client.post("/learning-items", json={"title": "Forged", field: value})).status_code == 422
        assert (await domain_client.patch(f"/learning-items/{item['id']}", json={
            "title": "Forged", "expected_revision": 1, field: value,
        })).status_code == 422
    for payload in [{"title": " "}, {"title": "x" * 201}, {"title": "Valid", "goal": "x" * 20_001}]:
        assert (await domain_client.post("/learning-items", json=payload)).status_code == 422
    for payload in [{"title": None}, {"goal": None}, {"title": " "}, {"expected_revision": 0}]:
        assert (await domain_client.patch(f"/learning-items/{item['id']}", json={
            "expected_revision": 1, **payload,
        })).status_code == 422
    async with domain_client.db.session() as session:
        workspace = await session.get(Workspace, item["workspace_id"])
        other = Workspace(owner_user_id=workspace.owner_user_id, name="Other")
        session.add(other)
        await session.flush()
        foreign = LearningGraph(title="Private", goal="Other workspace", workspace_id=other.id,
                                origin="learning", revision=1, space_id=None)
        session.add(foreign)
        await session.commit()
        foreign_id = foreign.id
    for identifier in (foreign_id, "missing"):
        assert (await domain_client.get(f"/learning-items/{identifier}")).status_code == 404
        assert (await domain_client.patch(f"/learning-items/{identifier}", json={
            "goal": "Overwrite", "expected_revision": 1,
        })).status_code == 404
    project, space, _work = await new_project(domain_client)
    graph = (await domain_client.get(f"/spaces/{space['id']}/graph")).json()["graph"]
    assert graph["workspace_id"] == item["workspace_id"] and graph["title"] == project["title"]
    assert graph["origin"] == "unknown"
    assert (await domain_client.get(f"/learning-items/{graph['id']}")).status_code == 404
    assert (await domain_client.patch(f"/learning-items/{graph['id']}", json={
        "title": "Overwrite organization", "expected_revision": 1,
    })).status_code == 404
    assert [row["id"] for row in (await domain_client.get("/learning-items")).json()] == [item["id"]]
    async with domain_client.db.session() as session:
        unchanged = await session.scalar(select(LearningGraph).where(LearningGraph.id == foreign_id))
        assert unchanged.goal == "Other workspace" and unchanged.revision == 1


async def test_independent_learning_patch_is_atomic_compare_and_swap(domain_client):
    item = (await domain_client.post("/learning-items", json={"title": "Python"})).json()
    results = await asyncio.gather(*[
        domain_client.patch(f"/learning-items/{item['id']}", json={
            "title": title, "expected_revision": 1,
        }) for title in ("First editor", "Second editor")
    ])
    assert sorted(response.status_code for response in results) == [200, 409]
    winner = next(response.json() for response in results if response.status_code == 200)
    loser = next(response.json() for response in results if response.status_code == 409)
    assert loser["error"]["code"] == "REVISION_CONFLICT" and winner["revision"] == 2
    assert (await domain_client.get(f"/learning-items/{item['id']}")).json() == winner


async def test_identity_and_default_spaces_have_independent_capabilities(domain_client):
    profile = await domain_client.get("/profile")
    assert profile.status_code == 200
    assert len((await domain_client.get("/workspaces")).json()) == 1
    p, learn, work = await new_project(domain_client)
    listed_project = next(
        item for item in (await domain_client.get("/projects")).json() if item["id"] == p["id"]
    )
    assert listed_project["stage"] == "learning"
    assert learn["capabilities"] == ["learning", "reading"]
    assert work["capabilities"] == ["work", "reading"]
    changed = await domain_client.patch(f"/spaces/{learn['id']}", json={"name": "Study", "expected_revision": 1})
    assert changed.status_code == 200 and changed.json()["revision"] == 2
    stale = await domain_client.patch(f"/spaces/{learn['id']}", json={"name": "Stale", "expected_revision": 1})
    assert stale.status_code == 409
    assert (await domain_client.get(f"/projects/{p['id']}")).json()["stage"] == "learning"


async def test_graph_confirm_is_cas_and_competency_change_starts_unknown(domain_client):
    _p, space, _w = await new_project(domain_client)
    graph, first = await graph_version(domain_client, space)
    decision = await domain_client.post(f"/graph-versions/{first['id']}/decision", json={"decision": "confirm", "expected_active_version_id": None})
    assert decision.status_code == 200
    node = first["nodes"][0]
    mastery = await domain_client.patch(f"/nodes/{node['node_id']}/mastery", json={"node_revision_id": node["node_revision_id"], "level": "applied", "notes": "Used it", "expected_revision": 0})
    assert mastery.status_code == 200
    _g, second = await graph_version(domain_client, space, first["id"], node["node_id"], "Use async functions")
    assert second["nodes"][0]["competency_version"] == 2
    assert (await domain_client.post(f"/graph-versions/{second['id']}/decision", json={"decision": "confirm", "expected_active_version_id": None})).status_code == 409
    assert (await domain_client.post(f"/graph-versions/{second['id']}/decision", json={"decision": "confirm", "expected_active_version_id": first["id"]})).status_code == 200
    state = (await domain_client.get(f"/nodes/{node['node_id']}/mastery", params={"node_revision_id": second["nodes"][0]["node_revision_id"]})).json()
    assert state["state"]["level"] == "unknown" and state["state"]["revision"] == 0


async def confirmed_node_with_mastery(domain_client, project, space, level="applied"):
    graph, first = await graph_version(domain_client, space)
    response = await domain_client.post(
        f"/graph-versions/{first['id']}/decision",
        json={"decision": "confirm", "expected_active_version_id": None},
    )
    assert response.status_code == 200, response.text
    node = first["nodes"][0]
    reported = await domain_client.patch(f"/nodes/{node['node_id']}/mastery", json={
        "node_revision_id": node["node_revision_id"], "level": level, "notes": "", "expected_revision": 0,
    })
    assert reported.status_code == 200, reported.text
    return node, first["id"]


def assert_mastery_shape(state, scope, level, revision, competency_version=1):
    assert state["scope"] == scope
    assert state["state"] == {"level": level, "revision": revision, "competency_version": competency_version}


async def test_mastery_scope_keeps_general_and_each_project_state_separate(domain_client):
    from src.models import MasteryState

    project_a, space_a1, _work_a = await new_project(domain_client)
    space_a2 = (await domain_client.post(f"/projects/{project_a['id']}/spaces", json={
        "name": "Second Learning Space", "capabilities": ["learning"],
    })).json()
    project_b, space_b, _work_b = await new_project(domain_client)
    node_a, first_version_id = await confirmed_node_with_mastery(domain_client, project_a, space_a1, "applied")
    node_b, _node_b_version = await confirmed_node_with_mastery(domain_client, project_b, space_b, "learning")

    project_scope = f"project:{project_a['id']}"
    default_read = await domain_client.get(f"/nodes/{node_a['node_id']}/mastery", params={
        "node_revision_id": node_a["node_revision_id"],
    })
    assert default_read.status_code == 200, default_read.text
    # No explicit scope keeps today's behaviour and reports the Project scope it used.
    assert_mastery_shape(default_read.json(), project_scope, "applied", 1)

    general_write = await domain_client.patch(f"/nodes/{node_a['node_id']}/mastery", json={
        "node_revision_id": node_a["node_revision_id"], "level": "mastered", "notes": "",
        "expected_revision": 0, "scope": "general",
    })
    assert general_write.status_code == 200, general_write.text
    assert_mastery_shape(general_write.json(), "general", "mastered", 1)

    scoped_read = await domain_client.get(f"/nodes/{node_a['node_id']}/mastery", params={
        "node_revision_id": node_a["node_revision_id"], "scope": "general",
    })
    assert scoped_read.status_code == 200, scoped_read.text
    assert_mastery_shape(scoped_read.json(), "general", "mastered", 1)

    # (a) The general write never touched the Project state.
    unchanged_project = await domain_client.get(f"/nodes/{node_a['node_id']}/mastery", params={
        "node_revision_id": node_a["node_revision_id"], "scope": project_scope,
    })
    assert_mastery_shape(unchanged_project.json(), project_scope, "applied", 1)

    # (b) A Project write never changes general or another Project.
    project_write = await domain_client.patch(f"/nodes/{node_a['node_id']}/mastery", json={
        "node_revision_id": node_a["node_revision_id"], "level": "understood", "notes": "",
        "expected_revision": 1, "scope": project_scope,
    })
    assert project_write.status_code == 200, project_write.text
    assert_mastery_shape(project_write.json(), project_scope, "understood", 2)
    assert_mastery_shape((await domain_client.get(f"/nodes/{node_a['node_id']}/mastery", params={
        "node_revision_id": node_a["node_revision_id"], "scope": "general",
    })).json(), "general", "mastered", 1)
    assert_mastery_shape((await domain_client.get(f"/nodes/{node_b['node_id']}/mastery", params={
        "node_revision_id": node_b["node_revision_id"],
    })).json(), f"project:{project_b['id']}", "learning", 1)
    other_project_row = await domain_client.get(f"/nodes/{node_a['node_id']}/mastery", params={
        "node_revision_id": node_a["node_revision_id"], "scope": f"project:{project_b['id']}",
    })
    assert other_project_row.status_code == 404

    # (c) Every Space of the same Project resolves to the same project:<id> key and
    #     adds no Space dimension of its own.
    await domain_client.get(f"/spaces/{space_a2['id']}/graph")
    node_a2 = await graph_version(domain_client, space_a2, None, None, "Use decorators")
    assert (await domain_client.post(f"/graph-versions/{node_a2[1]['id']}/decision", json={
        "decision": "confirm", "expected_active_version_id": None,
    })).status_code == 200
    second_space_node = node_a2[1]["nodes"][0]
    assert second_space_node["mastery"]["level"] == "unknown"
    reported_in_second_space = await domain_client.patch(
        f"/nodes/{second_space_node['node_id']}/mastery", json={
            "node_revision_id": second_space_node["node_revision_id"], "level": "learning", "notes": "",
            "expected_revision": 0, "scope": project_scope,
        })
    assert reported_in_second_space.status_code == 200, reported_in_second_space.text
    assert_mastery_shape(reported_in_second_space.json(), project_scope, "learning", 1)
    # The first Space keeps its own state: the shared key is the Project, never the Space.
    assert_mastery_shape((await domain_client.get(f"/nodes/{node_a['node_id']}/mastery", params={
        "node_revision_id": node_a["node_revision_id"],
    })).json(), project_scope, "understood", 2)
    continued = await domain_client.patch(f"/nodes/{node_a['node_id']}/mastery", json={
        "node_revision_id": node_a["node_revision_id"], "level": "mastered", "notes": "",
        "expected_revision": 2,
    })
    assert continued.status_code == 200, continued.text
    assert_mastery_shape(continued.json(), project_scope, "mastered", 3)
    # A new node version inside the same Project continues the same Project state.
    _graph, second_version = await graph_version(
        domain_client, space_a1, first_version_id, node_a["node_id"], "Use functions")
    assert second_version["nodes"][0]["competency_version"] == 1
    assert (await domain_client.post(f"/graph-versions/{second_version['id']}/decision", json={
        "decision": "confirm", "expected_active_version_id": first_version_id,
    })).status_code == 200
    assert second_version["nodes"][0]["mastery"] == {
        "level": "mastered", "revision": 3, "scope": project_scope,
    }

    async with domain_client.db.session() as session:
        rows = list(await session.scalars(select(MasteryState).order_by(MasteryState.scope_key, MasteryState.node_id)))
        assert sorted((row.node_id, row.scope_key, row.level, row.revision) for row in rows) == sorted([
            (node_a["node_id"], "general", "mastered", 1),
            (node_a["node_id"], project_scope, "mastered", 3),
            (second_space_node["node_id"], project_scope, "learning", 1),
            (node_b["node_id"], f"project:{project_b['id']}", "learning", 1),
        ])
        assert all(row.project_id == project_a["id"] for row in rows if row.node_id in {
            node_a["node_id"], second_space_node["node_id"]})


async def test_mastery_scope_is_validated_and_evidence_confirmation_changes_no_state(domain_client):
    from src.models import Assessment, LearningNode, MasteryProposal, MasteryState

    project, space, _work = await new_project(domain_client)
    foreign_project, foreign_space, _foreign_work = await new_project(domain_client)
    node, _node_version = await confirmed_node_with_mastery(domain_client, project, space)
    endpoint = f"/nodes/{node['node_id']}/mastery"
    project_scope = f"project:{project['id']}"

    for scope in ("space:whatever", f"project:{foreign_project['id']}", "project:", "PROJECT:" + project["id"],
                  f"project:{project['id']}x", "project:does-not-exist"):
        read = await domain_client.get(endpoint, params={
            "node_revision_id": node["node_revision_id"], "scope": scope,
        })
        assert read.status_code in {404, 422}, (scope, read.status_code, read.text)
        wrote = await domain_client.patch(endpoint, json={
            "node_revision_id": node["node_revision_id"], "level": "mastered", "notes": "",
            "expected_revision": 1, "scope": scope,
        })
        assert wrote.status_code in {404, 422}, (scope, wrote.status_code, wrote.text)
    assert (await domain_client.get(endpoint, params={
        "node_revision_id": node["node_revision_id"],
    })).json()["state"]["revision"] == 1
    # An omitted or empty scope keeps today's behaviour instead of inventing a dimension.
    explicit_empty = await domain_client.get(endpoint, params={
        "node_revision_id": node["node_revision_id"], "scope": "",
    })
    assert explicit_empty.status_code == 200
    assert_mastery_shape(explicit_empty.json(), project_scope, "applied", 1)

    async with domain_client.db.session() as session:
        learning_node = await session.get(LearningNode, node["node_id"])
        proposal = MasteryProposal(
            node_id=learning_node.id, competency_version=1, assessment_id="", base_mastery_revision=1,
            suggested_level="mastered", reason="Fixture evidence", status="pending",
        )
        assessment = Assessment(
            project_id=learning_node.project_id, node_id=learning_node.id,
            node_revision_id=node["node_revision_id"], session_id=None, attempt_id=None,
            context_snapshot_id=None, kind="tutor_evaluation", findings={"level": "mastered"},
            source_run_id=None, confirmed_by_user=False, confirmation_revision=1, confirmed_at=None,
        )
        session.add(assessment)
        await session.flush()
        proposal.assessment_id = assessment.id
        session.add(proposal)
        await session.commit()
        proposal_id, assessment_id = proposal.id, assessment.id

    # (d) Confirming a mastery proposal writes state, but confirming evidence alone never does.
    pending = await domain_client.post(f"/assessments/{assessment_id}/decision", json={
        "decision": "confirm", "expected_revision": 1,
    })
    assert pending.status_code == 200, pending.text
    assert (await domain_client.post(f"/mastery-proposals/{proposal_id}/decision", json={
        "decision": "reject", "expected_revision": 1,
    })).status_code == 200
    after_reject = await domain_client.get(endpoint, params={"node_revision_id": node["node_revision_id"]})
    assert_mastery_shape(after_reject.json(), project_scope, "applied", 1)
    revoked = await domain_client.post(f"/assessments/{assessment_id}/decision", json={
        "decision": "revoke", "expected_revision": 2,
    })
    assert revoked.status_code == 200
    assert_mastery_shape((await domain_client.get(endpoint, params={
        "node_revision_id": node["node_revision_id"],
    })).json(), project_scope, "applied", 1)
    confirmed = await domain_client.post(f"/assessments/{assessment_id}/decision", json={
        "decision": "confirm", "expected_revision": 3,
    })
    assert confirmed.status_code == 200
    async with domain_client.db.session() as session:
        rows = list(await session.scalars(select(MasteryState)))
        assert [(row.scope_key, row.level, row.revision) for row in rows] == [(project_scope, "applied", 1)]
        assert (await session.get(Assessment, assessment_id)).confirmed_by_user is True


async def test_graph_cycles_reject_without_partial_version(domain_client):
    _p, space, _w = await new_project(domain_client)
    graph = (await domain_client.get(f"/spaces/{space['id']}/graph")).json()["graph"]
    invalid = await domain_client.post(f"/graphs/{graph['id']}/versions", json={"base_version_id": None, "nodes": [{"client_key": key, "title": key, "objective": key, "knowledge_points": []} for key in ["a", "b"]], "edges": [{"source_key": "a", "target_key": "b", "kind": "contains"}, {"source_key": "b", "target_key": "a", "kind": "contains"}]})
    assert invalid.status_code == 422
    assert (await domain_client.get(f"/graphs/{graph['id']}/versions")).json() == []


async def test_session_drafts_and_focus_use_revision_and_message_request_is_idempotent(domain_client):
    _p, space, _w = await new_project(domain_client)
    created = await domain_client.post(f"/spaces/{space['id']}/sessions", json={"title": "Functions"})
    assert created.status_code == 201
    session = created.json()["session"]
    draft_url = f"/sessions/{session['id']}/drafts/message_composer/default"
    assert (await domain_client.get(draft_url)).json()["revision"] == 0
    assert (await domain_client.put(draft_url, json={"content": "Question", "expected_revision": 0})).status_code == 200
    assert (await domain_client.put(draft_url, json={"content": "Lost", "expected_revision": 0})).status_code == 409
    url = f"/sessions/{session['id']}/messages"
    payload = {"content": "Explain", "request_id": "request-one", "expected_session_revision": 1}
    first = await domain_client.post(url, json=payload)
    assert first.status_code == 201, first.text
    retry = await domain_client.post(url, json=payload)
    assert retry.status_code == 201 and retry.json()["run"]["id"] == first.json()["run"]["id"]
    assert first.json()["run"]["context_snapshot_id"]
    assert (await domain_client.post(url, json={**payload, "request_id": "second"})).status_code == 409
    assert len((await domain_client.get(url)).json()) == 1


async def test_sending_message_clears_only_the_matching_draft_revision(domain_client):
    from src.models import ExecutionRun

    _project, space, _work = await new_project(domain_client)
    created = await domain_client.post(f"/spaces/{space['id']}/sessions", json={"title": "Draft lifecycle"})
    session = created.json()["session"]
    draft_url = f"/sessions/{session['id']}/drafts/message_composer/default"
    first_draft = await domain_client.put(draft_url, json={
        "content": "First question", "expected_revision": 0,
    })
    assert first_draft.status_code == 200
    newer_draft = await domain_client.put(draft_url, json={
        "content": "Newer draft in another view", "expected_revision": 1,
    })
    assert newer_draft.status_code == 200

    message_url = f"/sessions/{session['id']}/messages"
    first_payload = {
        "content": "First question", "request_id": "draft-send-one",
        "expected_session_revision": session["revision"],
        "expected_draft_revision": first_draft.json()["revision"],
    }
    first = await domain_client.post(message_url, json=first_payload)
    assert first.status_code == 201, first.text
    assert first.json()["draft_cleared"] is False
    assert first.json()["draft_state"] == newer_draft.json()
    assert (await domain_client.get(draft_url)).json() == newer_draft.json()
    async with domain_client.db.session() as db:
        first_run = await db.get(ExecutionRun, first.json()["run"]["id"])
        first_run.status = "succeeded"
        await db.commit()

    second_draft = await domain_client.put(draft_url, json={
        "content": "Second question", "expected_revision": 2,
    })
    assert second_draft.status_code == 200
    second_payload = {
        "content": "Second question", "request_id": "draft-send-two",
        "expected_session_revision": session["revision"],
        "expected_draft_revision": second_draft.json()["revision"],
    }
    second = await domain_client.post(message_url, json=second_payload)
    assert second.status_code == 201 and second.json()["draft_cleared"] is True, second.text
    assert second.json()["draft_state"]["content"] == ""
    assert second.json()["draft_state"]["revision"] == 4

    # A later edit in another view survives a retry of an already-sent request.
    later = await domain_client.put(draft_url, json={
        "content": "A later question", "expected_revision": second.json()["draft_state"]["revision"],
    })
    assert later.status_code == 200
    retry = await domain_client.post(message_url, json=first_payload)
    assert retry.status_code == 201
    assert retry.json()["run"]["id"] == first.json()["run"]["id"]
    assert retry.json()["draft_cleared"] is False
    assert retry.json()["draft_state"] == later.json()


async def test_session_endpoints_reject_cross_workspace_callers(domain_client):
    """Every session-scoped endpoint must refuse a caller scoped to another Workspace."""
    from sqlalchemy import func

    from src.models import (
        Assessment,
        ExecutionRun,
        Message,
        Project,
        Session,
        SessionDraft,
        SessionEvidence,
        Space,
        Workspace,
    )

    owned_project, owned_space, _owned_work = await new_project(domain_client)
    owned = (await domain_client.post(f"/spaces/{owned_space['id']}/sessions", json={"title": "Owned"})).json()["session"]
    async with domain_client.db.session() as db:
        workspace = await db.get(Workspace, (await db.get(Project, owned_project["id"])).workspace_id)
        foreign_workspace = Workspace(owner_user_id=workspace.owner_user_id, name="Other workspace")
        db.add(foreign_workspace)
        await db.flush()
        foreign_project = Project(workspace_id=foreign_workspace.id, title="Private Project", goal="")
        db.add(foreign_project)
        await db.flush()
        foreign_space = Space(project_id=foreign_project.id, name="Private Space", capabilities=[])
        db.add(foreign_space)
        await db.flush()
        foreign_session = Session(project_id=foreign_project.id, space_id=foreign_space.id,
                                  title="Private Session", status="active", revision=3)
        db.add(foreign_session)
        await db.flush()
        foreign_draft = SessionDraft(session_id=foreign_session.id, kind="message_composer",
                                     target_id="default", content="Private draft", revision=2)
        foreign_evidence = Assessment(project_id=foreign_project.id, kind="self_report",
                                      confirmed_by_user=False, confirmation_revision=2)
        db.add_all([foreign_draft, foreign_evidence])
        await db.commit()
        foreign_session_id, foreign_draft_id, foreign_evidence_id = (
            foreign_session.id, foreign_draft.id, foreign_evidence.id)
        foreign_title, foreign_content = foreign_session.title, foreign_draft.content

    # An existing Session in another Workspace is invisible, not merely conflict-rejected.
    assert (await domain_client.get(f"/sessions/{foreign_session_id}/messages")).status_code == 404
    message_url = f"/sessions/{foreign_session_id}/messages"
    sent = await domain_client.post(message_url, json={
        "content": "Read the other project", "request_id": "foreign-one",
        "expected_session_revision": 3,
    })
    assert sent.status_code == 404, sent.text
    draft_url = f"/sessions/{foreign_session_id}/drafts/message_composer/default"
    assert (await domain_client.get(draft_url)).status_code == 404
    assert (await domain_client.put(draft_url, json={
        "content": "Overwrite", "expected_revision": 2,
    })).status_code == 404
    assert (await domain_client.get(
        f"/sessions/{foreign_session_id}/drafts/message_composer/absent")).status_code == 404
    # Evidence replacement previously returned 200 plus the foreign Session payload for a
    # caller that knew the revision; it must refuse before any read or write of that Session.
    assert (await domain_client.patch(f"/sessions/{foreign_session_id}/evidence", json={
        "assessment_ids": [], "expected_revision": 3,
    })).status_code == 404

    # The refused writes must not have created a Message, Run, or draft revision anywhere.
    async with domain_client.db.session() as db:
        assert await db.scalar(select(func.count()).select_from(Message)) == 0
        assert await db.scalar(select(func.count()).select_from(ExecutionRun)) == 0
        assert await db.scalar(select(func.count()).select_from(SessionEvidence)) == 0
        assert (await db.get(Session, foreign_session_id)).title == foreign_title
        drafted = await db.get(SessionDraft, foreign_draft_id)
        assert (drafted.content, drafted.revision) == (foreign_content, 2)
    assert (await domain_client.get(f"/sessions/{foreign_session_id}/messages")).status_code == 404

    # The same-workspace caller keeps its original behaviour.
    owned_message_url = f"/sessions/{owned['id']}/messages"
    assert (await domain_client.post(owned_message_url, json={
        "content": "Explain", "request_id": "owned-one",
        "expected_session_revision": owned["revision"],
    })).status_code == 201
    owned_draft_url = f"/sessions/{owned['id']}/drafts/message_composer/default"
    assert (await domain_client.get(owned_draft_url)).status_code == 200
    assert (await domain_client.put(owned_draft_url, json={
        "content": "Mine", "expected_revision": 0,
    })).status_code == 200

    # Assessment endpoints have the same Workspace dimension.
    listed = await domain_client.get("/assessments")
    assert listed.status_code == 200
    assert foreign_evidence_id not in [row["id"] for row in listed.json()]
    assert (await domain_client.get("/assessments", params={"confirmed_only": True})).json() == []
    decision = await domain_client.post(f"/assessments/{foreign_evidence_id}/decision", json={
        "decision": "confirm", "expected_revision": 2,
    })
    assert decision.status_code == 404, decision.text
    async with domain_client.db.session() as db:
        row = await db.get(Assessment, foreign_evidence_id)
        assert (row.confirmed_by_user, row.confirmation_revision) == (False, 2)


async def test_practice_public_hides_solution_and_tests_and_attempt_freezes_scope(domain_client):
    _p, space, _w = await new_project(domain_client)
    created = await domain_client.post(f"/spaces/{space['id']}/practices", json={"type": "coding", "title": "Add", "instructions": "Add", "coding_config": {"language": "python", "starter_code": "", "solution": "answer", "test_code": "private tests"}})
    assert created.status_code == 201, created.text
    practice = created.json()
    assert "solution" not in str(practice) and "private tests" not in str(practice)
    space_detail = (await domain_client.get(f"/spaces/{space['id']}/overview")).json()
    public_practice = space_detail["practices"][0]
    assert public_practice["coding_config"] == {
        "language": "python",
        "runner": "python-unittest",
        "starter_code": "",
    }
    assert "solution" not in str(public_practice) and "private tests" not in str(public_practice)
    attempt = await domain_client.post(f"/practices/{practice['id']}/attempts", json={"submission": {"language": "python", "code": "print(1)"}})
    assert attempt.status_code == 201, attempt.text
    assert attempt.json()["run"]["context_snapshot_id"]
    assert attempt.json()["run"]["agent_definition_id"] is None


async def test_proposal_confirm_separates_source_and_delivery_space(domain_client):
    p, source, delivery = await new_project(domain_client)
    created = await domain_client.post(f"/projects/{p['id']}/proposals", json={"space_id": source["id"], "title": "Deliver", "goal": "Goal", "acceptance_criteria": "Done"})
    assert created.status_code == 201, created.text
    proposal = created.json()
    confirmed = await domain_client.post(f"/proposals/{proposal['id']}/decision", json={"decision": "confirm", "expected_version": 1, "delivery_space_id": delivery["id"]})
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["tasks"][0]["space_id"] == delivery["id"]
    assert confirmed.json()["tasks"][0]["status"] == "planned"


async def test_learning_graph_and_mastery_routes_enforce_workspace_before_writes(domain_client):
    from sqlalchemy import func, select

    from src.identity.service import ensure_identity
    from src.models import (
        Assessment,
        ContextSnapshot,
        ExecutionRun,
        LearningGraph,
        MasteryProposal,
        MasteryState,
        Project,
        Workspace,
    )

    independent = await domain_client.post("/learning-items", json={"title": "Independent"})
    assert independent.status_code == 201, independent.text
    assert (await domain_client.get(f"/graphs/{independent.json()['id']}/versions")).json() == []

    project, space, _work = await new_project(domain_client)
    node, version_id = await confirmed_node_with_mastery(domain_client, project, space)
    async with domain_client.db.session() as session:
        graph = await session.scalar(select(LearningGraph).where(LearningGraph.space_id == space["id"]))
        graph_id = graph.id
        assessment = Assessment(
            project_id=project["id"], node_id=node["node_id"],
            node_revision_id=node["node_revision_id"], session_id=None, attempt_id=None,
            context_snapshot_id=None, kind="tutor_evaluation", findings={"level": "mastered"},
            source_run_id=None, confirmed_by_user=False, confirmation_revision=1, confirmed_at=None,
        )
        session.add(assessment)
        await session.flush()
        proposal = MasteryProposal(
            node_id=node["node_id"], competency_version=1, assessment_id=assessment.id,
            base_mastery_revision=1, suggested_level="mastered", reason="Fixture proposal",
            status="pending",
        )
        session.add(proposal)
        await session.commit()
        assessment_id, proposal_id = assessment.id, proposal.id
    assert (await domain_client.get(f"/graphs/{graph_id}/versions")).status_code == 200
    assert (await domain_client.get(f"/nodes/{node['node_id']}/mastery", params={
        "node_revision_id": node["node_revision_id"],
    })).status_code == 200

    async with domain_client.db.session() as session:
        user, _workspace = await ensure_identity(session)
        foreign_workspace = Workspace(owner_user_id=user.id, name="Other workspace")
        session.add(foreign_workspace)
        await session.flush()
        project_row = await session.get(Project, project["id"])
        graph = await session.get(LearningGraph, graph_id)
        project_row.workspace_id = foreign_workspace.id
        graph.workspace_id = foreign_workspace.id
        await session.commit()

    async def persisted_state():
        async with domain_client.db.session() as session:
            project_row = await session.get(Project, project["id"])
            state = await session.scalar(select(MasteryState).where(
                MasteryState.node_id == node["node_id"],
                MasteryState.competency_version == 1,
            ))
            return (
                project_row.updated_at,
                await session.scalar(select(func.count()).select_from(Assessment)),
                await session.scalar(select(func.count()).select_from(ContextSnapshot)),
                await session.scalar(select(func.count()).select_from(ExecutionRun)),
                (state.scope_key, state.level, state.revision),
                (await session.get(MasteryProposal, proposal_id)).status,
                (await session.get(Assessment, assessment_id)).confirmed_by_user,
            )

    before = await persisted_state()
    versions = await domain_client.get(f"/graphs/{graph_id}/versions")
    generated = await domain_client.post(f"/graphs/{graph_id}/generate", json={
        "goal": "Generate a candidate", "base_version_id": version_id,
    })
    mastery = await domain_client.get(
        f"/nodes/{node['node_id']}/mastery",
        params={"node_revision_id": node["node_revision_id"]},
    )
    decided = await domain_client.post(
        f"/mastery-proposals/{proposal_id}/decision", json={
            "decision": "confirm", "expected_revision": 1,
        },
    )
    reported = await domain_client.patch(f"/nodes/{node['node_id']}/mastery", json={
        "node_revision_id": node["node_revision_id"], "level": "mastered", "notes": "",
        "expected_revision": 1,
    })

    assert [response.status_code for response in (versions, generated, mastery, decided, reported)] == [404] * 5
    assert await persisted_state() == before


async def test_session_chat_run_includes_generation_metadata_without_event_bodies(domain_client):
    from src.models import ExecutionRun, RunEvent

    project, learning, _work = await new_project(domain_client)
    created = await domain_client.post(f"/spaces/{learning['id']}/sessions", json={"title": "Tutor"})
    assert created.status_code == 201, created.text
    session_id = created.json()["session"]["id"]
    async with domain_client.db.session() as db:
        run = ExecutionRun(project_id=project["id"], session_id=session_id, kind="chat", status="running")
        db.add(run)
        await db.flush()
        db.add(RunEvent(run_id=run.id, seq=1, type="text_delta", payload={"text": "never expose streamed body"}))
        await db.commit()
        run_id = run.id

    response = await domain_client.get(f"/sessions/{session_id}")

    assert response.status_code == 200, response.text
    runs = response.json()["runs"]
    assert runs[0]["id"] == run_id
    assert runs[0]["progress"] == {"generation_started": True}
    assert "never expose streamed body" not in response.text


async def test_node_resources_are_node_owned_revisioned_and_http_only(domain_client):
    project, learning, _work = await new_project(domain_client)
    other_project, _other_learning, _other_work = await new_project(domain_client)
    graph, version = await graph_version(domain_client, learning)
    confirmed = await domain_client.post(f"/graph-versions/{version['id']}/decision", json={
        "decision": "confirm", "expected_active_version_id": None,
    })
    assert confirmed.status_code == 200, confirmed.text
    node_id = version["nodes"][0]["node_id"]
    other_graph, other_version = await graph_version(domain_client, _other_learning)
    other_confirmed = await domain_client.post(f"/graph-versions/{other_version['id']}/decision", json={
        "decision": "confirm", "expected_active_version_id": None,
    })
    assert other_confirmed.status_code == 200, other_confirmed.text

    for invalid_url in (
        "javascript:alert(1)", "file:///private/local.txt", "http://127.0.0.1:8000/api/v1/health",
        "http://localhost:8000/api/v1/health", "https://user:password@example.test/private",
    ):
        response = await domain_client.post(f"/nodes/{node_id}/resources", json={"url": invalid_url})
        assert response.status_code == 422, (invalid_url, response.text)
    assert (await domain_client.post(f"/nodes/{node_id}/resources", json={
        "url": "https://example.test/guide", "project_id": other_project["id"],
    })).status_code == 422

    created = await domain_client.post(f"/nodes/{node_id}/resources", json={
        "url": "HTTPS://Example.Test:443/guide", "title": "Guide",
    })
    assert created.status_code == 201, created.text
    link = created.json()
    assert link["node_id"] == node_id and link["title"] == "Guide"
    assert link["url"] == "https://example.test/guide"
    assert link["revision"] == 1
    assert (await domain_client.get(f"/nodes/{node_id}/resources")).json() == [link]
    assert (await domain_client.get(f"/nodes/{other_version['nodes'][0]['node_id']}/resources")).json() == []
    assert (await domain_client.get("/nodes/missing/resources")).status_code == 404
    assert (await domain_client.get(f"/nodes/{node_id}/resources")).text.find(other_project["id"]) == -1

    duplicate = await domain_client.post(f"/nodes/{node_id}/resources", json={
        "url": "https://example.test/guide", "title": "Same link",
    })
    assert duplicate.status_code == 409
    updated = await domain_client.patch(f"/nodes/{node_id}/resources/{link['id']}", json={
        "title": "Updated guide", "expected_revision": 1,
    })
    assert updated.status_code == 200 and updated.json()["revision"] == 2
    stale = await domain_client.patch(f"/nodes/{node_id}/resources/{link['id']}", json={
        "title": "stale", "expected_revision": 1,
    })
    assert stale.status_code == 409
    assert (await domain_client.delete(f"/nodes/{node_id}/resources/{link['id']}?expected_revision=1")).status_code == 409
    assert (await domain_client.delete(f"/nodes/{node_id}/resources/{link['id']}?expected_revision=2")).status_code == 204
    assert (await domain_client.get(f"/nodes/{node_id}/resources")).json() == []

    forbidden = await domain_client.get(f"/nodes/{other_version['nodes'][0]['node_id']}/resources")
    assert forbidden.status_code == 200
