"""B2 material library, parse Run, node links, access and lifecycle contracts."""

import asyncio
import base64
import importlib
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from src.database import Database
from src.dependencies import get_session
from src.errors import AppError
from src.models import (
    ExecutionRun,
    GraphVersionNode,
    LearningGraph,
    LearningGraphVersion,
    LearningNode,
    LearningNodeRevision,
)


@pytest.fixture
async def b2_client(tmp_path):
    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'b2.db').as_posix()}")
    await db.create_tables()
    app = FastAPI()
    app.state.db = db
    app.state.settings = SimpleNamespace(data_dir=tmp_path / "data")
    for domain in (
        "identity", "projects", "spaces", "sessions", "learning", "practices",
        "materials", "memory", "work", "navigator", "runtime", "model_gateway",
        "content_sharing",
    ):
        if domain == "materials":
            routers = [
                importlib.import_module("src.materials.router").router,
                importlib.import_module("src.materials.b2_router").router,
            ]
        elif domain == "content_sharing":
            routers = [importlib.import_module("src.content_sharing").router]
        else:
            routers = [importlib.import_module(f"src.{domain}.router").router]
        for router in routers:
            app.include_router(router, prefix="/api/v1")

    async def isolated_session():
        async with db.session() as session:
            yield session

    app.dependency_overrides[get_session] = isolated_session

    @app.exception_handler(AppError)
    async def app_error(_request, exc):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1") as client:
        client.b2_db = db
        client.b2_data_dir = tmp_path / "data"
        client.b2_database_path = tmp_path / "b2.db"
        yield client
    await db.close()


async def make_project(client, title="B2"):
    result = await client.post("/projects", json={"title": title, "goal": "Material lifecycle"})
    assert result.status_code == 201, result.text
    project = result.json()
    spaces = (await client.get(f"/projects/{project['id']}/spaces")).json()
    reading = next(space for space in spaces if "reading" in space["capabilities"])
    return project, reading, spaces


def upload_files(content: bytes, name: str, paths: list[str] | None = None):
    return [("files", (name, content, "application/octet-stream"))], paths


async def upload_one(client, space_id, *, name="example.py", content=b"answer = 42\n",
                     request_id="upload-1", kind="file", paths=None):
    entries = [{"name": name, "content": content}]
    return await upload_many(client, space_id, entries, request_id=request_id, kind=kind, paths=paths)


async def upload_many(client, space_id, entries, *, request_id, kind="directory", paths=None):
    files = [("files", (entry["name"], entry["content"], "application/octet-stream")) for entry in entries]
    data = {
        "kind": kind,
        "request_id": request_id,
        "name": entries[0]["name"] if kind == "file" else "fixture-directory",
        "paths": json.dumps(paths or [entry["name"] for entry in entries]),
    }
    return await client.post(f"/spaces/{space_id}/materials/uploads", data=data, files=files)


async def create_active_node(client, project_id, space_id):
    async with client.b2_db.session() as session:
        graph = await session.scalar(select(LearningGraph).where(LearningGraph.space_id == space_id))
        assert graph is not None
        node = LearningNode(project_id=project_id, graph_id=graph.id)
        session.add(node)
        await session.flush()
        revision = LearningNodeRevision(
            node_id=node.id, revision=1, competency_version=1,
            title="读取资料", objective="理解上传资料", knowledge_points=[],
        )
        version = LearningGraphVersion(
            graph_id=graph.id, version=1, status="confirmed", source="manual",
        )
        session.add_all([revision, version])
        await session.flush()
        session.add(GraphVersionNode(
            graph_version_id=version.id, node_id=node.id,
            node_revision_id=revision.id, position=0,
        ))
        graph.active_version_id = version.id
        await session.commit()
        return node.id, version.id, revision.id


async def add_node_to_active_version(client, project_id, space_id, version_id, position):
    async with client.b2_db.session() as session:
        graph = await session.scalar(select(LearningGraph).where(LearningGraph.space_id == space_id))
        node = LearningNode(project_id=project_id, graph_id=graph.id)
        session.add(node)
        await session.flush()
        revision = LearningNodeRevision(
            node_id=node.id, revision=1, competency_version=1,
            title=f"第二节点 {position}", objective="资料复用", knowledge_points=[],
        )
        session.add(revision)
        await session.flush()
        session.add(GraphVersionNode(
            graph_version_id=version_id, node_id=node.id,
            node_revision_id=revision.id, position=position,
        ))
        await session.commit()
        return node.id


async def run_parse(client, run_id):
    from src.runtime.material_handler import handle_material_parse

    worker = SimpleNamespace(db=client.b2_db, data_dir=client.b2_data_dir)
    async with client.b2_db.session() as session:
        run = await session.get(ExecutionRun, run_id)
        assert run is not None
    await handle_material_parse(worker, run)
    async with client.b2_db.session() as session:
        return await session.get(ExecutionRun, run_id)


async def test_upload_file_idempotency_safe_dto_and_same_name_versions(b2_client):
    project, space, _spaces = await make_project(b2_client)
    response = await upload_one(b2_client, space["id"])
    assert response.status_code == 201, response.text
    body = response.json()
    material = body["material"]
    document = body["document"]
    assert material["uploaded"] is True
    assert material["files"][0]["path"] == "example.py"
    assert "source_path" not in material and "snapshot_path" not in material and "manifest" not in material
    assert "original_relpath" not in document and "result_relpath" not in document
    assert document["media_kind"] == "code" and document["parse_status"] == "not_requested"

    same = await upload_one(b2_client, space["id"])
    assert same.status_code == 201 and same.json()["replayed"] is True
    assert same.json()["material"]["id"] == material["id"]
    changed = await upload_one(b2_client, space["id"], content=b"answer = 43\n")
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

    second = await upload_one(b2_client, space["id"], content=b"answer = 43\n", request_id="upload-2")
    assert second.status_code == 201 and second.json()["material"]["id"] != material["id"]
    overview = await b2_client.get(f"/projects/{project['id']}/overview")
    shared = await b2_client.get(f"/shared-content/material/{material['id']}")
    assert overview.status_code == 200 and shared.status_code == 200
    assert "source_path" not in shared.json()["content"]
    library = await b2_client.get(f"/spaces/{space['id']}/materials/library")
    assert library.status_code == 200
    assert {item["id"] for item in library.json()["items"]} == {material["id"], second.json()["material"]["id"]}


async def test_upload_reading_gate_original_range_and_library_visibility(b2_client):
    project, reading, _spaces = await make_project(b2_client, "Reading gate")
    work = (await b2_client.post(f"/projects/{project['id']}/spaces", json={
        "name": "Work only", "capabilities": ["work"],
    })).json()
    denied = await upload_one(b2_client, work["id"], request_id="work-upload")
    assert denied.status_code == 409 and denied.json()["error"]["code"] == "READING_REQUIRED"
    uploaded = (await upload_one(b2_client, reading["id"], content=b"first line\nsecond line\n")).json()
    material_id = uploaded["material"]["id"]
    original = await b2_client.get(f"/materials/{material_id}/original", headers={"Range": "bytes=0-4"})
    assert original.status_code == 206, original.text
    assert original.content == b"first"
    assert original.headers["accept-ranges"] == "bytes"
    head = await b2_client.head(f"/materials/{material_id}/original")
    assert head.status_code == 200 and head.content == b""
    removed = await b2_client.patch(f"/spaces/{reading['id']}", json={
        "capabilities": ["learning"], "expected_revision": reading["revision"],
    })
    assert removed.status_code == 409 and removed.json()["error"]["code"] == "SPACE_CAPABILITY_IN_USE"
    no_reading = await b2_client.get(f"/spaces/{reading['id']}/materials/library")
    assert no_reading.status_code == 200
    assert no_reading.json()["total"] == 1


async def test_directory_upload_parse_results_skip_reasons_and_current_retention(b2_client):
    _project, space, _spaces = await make_project(b2_client, "Directory parse")
    entries = [
        {"name": "good.py", "content": b"value = 1\n"},
        {"name": "note.md", "content": b"# Note\n"},
        {"name": "settings.exe", "content": b"MZ-not-supported"},
        {"name": ".env", "content": b"TOKEN=secret-value-that-is-not-returned"},
    ]
    response = await upload_many(
        b2_client, space["id"], entries, request_id="directory-1",
        paths=["src/good.py", "docs/note.md", "bin/settings.exe", ".env"],
    )
    assert response.status_code == 201, response.text
    uploaded = response.json()
    material_id = uploaded["material"]["id"]
    assert uploaded["document"]["media_kind"] == "directory"
    assert {item["path"] for item in uploaded["material"]["files"]} == {"src/good.py", "docs/note.md"}
    assert {item["reason"] for item in uploaded["material"]["skipped"]} == {
        "unsupported_type", "hidden_or_sensitive_name",
    }
    directory_original = await b2_client.get(f"/materials/{material_id}/original")
    assert directory_original.status_code == 409
    assert directory_original.json()["error"]["code"] == "DIRECTORY_ORIGINAL_MULTIPLE"
    one_file = await b2_client.get(f"/materials/{material_id}/original/files/src/good.py")
    assert one_file.status_code == 200 and one_file.content == b"value = 1\n"
    shared_file = await b2_client.get(f"/shared-content/material/{material_id}/file", params={"path": "src/good.py"})
    assert shared_file.status_code == 200 and shared_file.json()["content"] == "value = 1\n"
    parsed = await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "parse-1",
    })
    assert parsed.status_code == 201, parsed.text
    parsed_body = parsed.json()
    run = await run_parse(b2_client, parsed_body["run"]["id"])
    assert run.status == "succeeded"
    result = await b2_client.get(f"/materials/{material_id}/parse-results/{parsed_body['result']['id']}")
    assert result.status_code == 200, result.text
    payload = result.json()["body"]
    assert payload["summary"] == {"total": 2, "ready": 2, "unsupported": 0, "skipped": 2}
    assert {item["path"] for item in payload["skipped"]} == {"bin/settings.exe", ".env"}
    document = await b2_client.get(f"/materials/{material_id}/document")
    assert document.json()["document"]["parse_status"] == "ready"
    current = document.json()["document"]["current_parse_result_id"]
    assert current == parsed_body["result"]["id"]

    replay = await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "parse-1",
    })
    assert replay.status_code == 201 and replay.json()["replayed"] is True
    assert replay.json()["result"]["id"] == current
    second = await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "parse-2",
    })
    assert second.status_code == 201
    await run_parse(b2_client, second.json()["run"]["id"])
    document2 = await b2_client.get(f"/materials/{material_id}/document")
    assert document2.json()["document"]["current_parse_result_id"] == second.json()["result"]["id"]
    old = await b2_client.get(f"/materials/{material_id}/parse-results/{parsed_body['result']['id']}")
    assert old.status_code == 200
    project_impact = await b2_client.get(f"/projects/{_project['id']}/lifecycle-impact")
    assert project_impact.status_code == 200, project_impact.text
    assert any(item["source"] == "material_snapshot" for item in project_impact.json()["files"])
    assert any(item["source"] == "material_parse_result" for item in project_impact.json()["files"])


async def test_unsupported_binary_is_retained_with_explicit_result(b2_client):
    _project, space, _spaces = await make_project(b2_client, "PDF")
    pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
    uploaded = await upload_one(b2_client, space["id"], name="paper.pdf", content=pdf, request_id="pdf-1")
    assert uploaded.status_code == 201, uploaded.text
    material_id = uploaded.json()["material"]["id"]
    assert uploaded.json()["document"]["media_kind"] == "pdf"
    parsed = await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "pdf-parse",
    })
    await run_parse(b2_client, parsed.json()["run"]["id"])
    result = await b2_client.get(f"/materials/{material_id}/parse-results/{parsed.json()['result']['id']}")
    assert result.json()["result"]["status"] == "unsupported"
    assert result.json()["body"]["entries"][0]["reason"].startswith("pdf extraction")


async def test_node_material_multi_link_unlink_and_replay_aba(b2_client):
    project, space, _spaces = await make_project(b2_client, "Node links")
    node_id, version_id, revision_id = await create_active_node(b2_client, project["id"], space["id"])
    first = (await upload_one(b2_client, space["id"], request_id="link-upload-1")).json()["material"]
    second = (await upload_one(b2_client, space["id"], name="second.md", content=b"# second\n",
                               request_id="link-upload-2")).json()["material"]
    second_node = await add_node_to_active_version(b2_client, project["id"], space["id"], version_id, 1)
    shared_material_link = await b2_client.post(f"/nodes/{second_node}/materials", json={
        "material_id": first["id"], "request_id": "link-shared-material", "expected_revision": 0,
    })
    assert shared_material_link.status_code == 201
    assert shared_material_link.json()["link"]["material_id"] == first["id"]
    assert len((await b2_client.get(f"/nodes/{second_node}/materials")).json()["items"]) == 1
    empty = await b2_client.get(f"/nodes/{node_id}/materials")
    assert empty.status_code == 200 and empty.json()["items"] == []
    linked_a = await b2_client.post(f"/nodes/{node_id}/materials", json={
        "material_id": first["id"], "request_id": "link-a", "expected_revision": 0,
    })
    assert linked_a.status_code == 201, linked_a.text
    link_a = linked_a.json()["link"]
    assert link_a["revision"] == 1 and link_a["material"]["id"] == first["id"]
    linked_b = await b2_client.post(f"/nodes/{node_id}/materials", json={
        "material_id": second["id"], "request_id": "link-b", "expected_revision": 1,
    })
    assert linked_b.status_code == 201 and linked_b.json()["link"]["revision"] == 2
    duplicate = await b2_client.post(f"/nodes/{node_id}/materials", json={
        "material_id": first["id"], "request_id": "link-a-duplicate", "expected_revision": 2,
    })
    assert duplicate.status_code == 409 and duplicate.json()["error"]["code"] == "MATERIAL_ALREADY_LINKED"
    listed = await b2_client.get(f"/nodes/{node_id}/materials")
    assert {item["material_id"] for item in listed.json()["items"]} == {first["id"], second["id"]}
    unlinked = await b2_client.post(f"/nodes/{node_id}/materials/{link_a['id']}/unlink", json={
        "request_id": "unlink-a", "expected_revision": 1,
    })
    assert unlinked.status_code == 200, unlinked.text
    replay = await b2_client.post(f"/nodes/{node_id}/materials/{link_a['id']}/unlink", json={
        "request_id": "unlink-a", "expected_revision": 1,
    })
    assert replay.status_code == 200 and replay.json()["replayed"] is True
    new_link = await b2_client.post(f"/nodes/{node_id}/materials", json={
        "material_id": first["id"], "request_id": "link-a-new", "expected_revision": 2,
    })
    assert new_link.status_code == 201 and new_link.json()["link"]["revision"] == 3
    old_replay = await b2_client.post(f"/nodes/{node_id}/materials/{link_a['id']}/unlink", json={
        "request_id": "unlink-a", "expected_revision": 1,
    })
    assert old_replay.status_code == 200
    final = await b2_client.get(f"/nodes/{node_id}/materials")
    assert first["id"] in {item["material_id"] for item in final.json()["items"]}
    assert second["id"] in {item["material_id"] for item in final.json()["items"]}
    still_shared = await b2_client.get(f"/nodes/{second_node}/materials")
    assert first["id"] in {item["material_id"] for item in still_shared.json()["items"]}


async def test_work_rejects_uploaded_source_and_material_restore_requires_integrity(b2_client):
    project, space, spaces = await make_project(b2_client, "Work source")
    work = next(space for space in spaces if "work" in space["capabilities"])
    material = (await upload_one(b2_client, space["id"], request_id="work-material-upload")).json()["material"]
    proposal = await b2_client.post(f"/projects/{project['id']}/proposals", json={
        "space_id": space["id"], "title": "Should not work", "goal": "Modify upload",
        "acceptance_criteria": "No changes", "material_id": material["id"],
    })
    assert proposal.status_code == 409
    assert proposal.json()["error"]["code"] == "UPLOADED_SOURCE_NOT_WRITABLE"

    parsed = await b2_client.post(f"/materials/{material['id']}/parse", json={
        "space_id": space["id"], "request_id": "lifecycle-parse",
    })
    await run_parse(b2_client, parsed.json()["run"]["id"])
    preview = await b2_client.get(f"/materials/{material['id']}/lifecycle-impact", params={"operation": "delete"})
    assert preview.status_code == 200, preview.text
    digest = preview.json()["dependency_digest"]
    deleted = await b2_client.post(f"/content-lifecycle/material/{material['id']}", json={
        "state": "deleted", "expected_revision": 1, "dependency_digest": digest,
    })
    assert deleted.status_code == 200, deleted.text
    assert (await b2_client.get(f"/materials/{material['id']}/original", params={"space_id": space["id"]})).status_code == 410
    restore_preview = await b2_client.get(f"/materials/{material['id']}/lifecycle-impact", params={"operation": "restore"})
    assert restore_preview.status_code == 200, restore_preview.text
    assert restore_preview.json()["blockers"] == []
    restored = await b2_client.post(f"/content-lifecycle/material/{material['id']}", json={
        "state": "active", "expected_revision": restore_preview.json()["lifecycle"]["revision"],
        "dependency_digest": restore_preview.json()["dependency_digest"],
    })
    assert restored.status_code == 200, restored.text
    assert restored.json()["state"] == "active"
    assert (await b2_client.get(f"/materials/{material['id']}/original", params={"space_id": space["id"]})).status_code == 200
    assert work["id"] != space["id"]


async def test_b2_backup_restores_database_originals_results_links_and_receipts(b2_client, tmp_path):
    project, space, _spaces = await make_project(b2_client, "Backup")
    node_id, _version_id, _revision_id = await create_active_node(b2_client, project["id"], space["id"])
    material = (await upload_one(b2_client, space["id"], request_id="backup-upload")).json()["material"]
    parsed = await b2_client.post(f"/materials/{material['id']}/parse", json={
        "space_id": space["id"], "request_id": "backup-parse",
    })
    await run_parse(b2_client, parsed.json()["run"]["id"])
    linked = await b2_client.post(f"/nodes/{node_id}/materials", json={
        "material_id": material["id"], "request_id": "backup-link", "expected_revision": 0,
    })
    assert linked.status_code == 201
    script = Path(__file__).resolve().parents[2] / "scripts" / "verify_b2_material_backup.py"
    backup = tmp_path / "second-copy"
    restored = tmp_path / "restored-copy"
    process = await asyncio.to_thread(
        subprocess.run,
        [sys.executable, str(script), "--data-dir", str(b2_client.b2_data_dir),
         "--database", str(b2_client.b2_database_path), "--output", str(backup),
         "--restore-to", str(restored)],
        capture_output=True, text=True, timeout=120,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    report = json.loads(process.stdout.strip().splitlines()[-1])
    assert report["ok"] is True and report["errors"] == []
    assert report["counts"] == {
        "material_document": 1, "material_parse_result": 1,
        "material_request": 3, "learning_node_material": 1,
    }
    assert report["files"] >= 2
    assert (restored / "learning.db").is_file()
    assert (restored / "materials" / material["id"] / "original" / "example.py").is_file()


async def test_image_validation_unsupported_spoof_and_path_safety(b2_client):
    _project, space, _spaces = await make_project(b2_client, "Media safety")
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8/5+hHgAHggJ/PzWvWQAAAABJRU5ErkJggg=="
    )
    image = await upload_one(b2_client, space["id"], name="pixel.png", content=png, request_id="png-1")
    assert image.status_code == 201, image.text
    assert image.json()["document"]["media_kind"] == "image"
    original = await b2_client.get(f"/materials/{image.json()['material']['id']}/original")
    assert original.status_code == 200
    assert original.headers["content-type"] == "image/png"
    assert original.content == png
    fake = await upload_one(b2_client, space["id"], name="fake.png", content=b"not-a-png", request_id="png-2")
    assert fake.status_code == 422 and fake.json()["error"]["code"] == "MEDIA_INVALID"
    html = await upload_one(b2_client, space["id"], name="page.html", content=b"<html></html>", request_id="html-1")
    assert html.status_code == 422 and html.json()["error"]["code"] == "MEDIA_UNSUPPORTED"
    traversal = await upload_many(
        b2_client, space["id"], [{"name": "evil.py", "content": b"value=1\n"}],
        request_id="traversal", paths=["../evil.py"],
    )
    assert traversal.status_code == 422 and traversal.json()["error"]["code"] == "INVALID_PATH"
    collision = await upload_many(
        b2_client, space["id"],
        [{"name": "a.py", "content": b"a=1\n"}, {"name": "A.py", "content": b"A=1\n"}],
        request_id="collision", paths=["dir/a.py", "dir/A.py"],
    )
    assert collision.status_code == 422 and collision.json()["error"]["code"] == "INVALID_PATH"


async def test_receipt_reading_and_parse_cancel_keeps_current_result(b2_client):
    _project, space, _spaces = await make_project(b2_client, "Receipts")
    uploaded = await upload_one(b2_client, space["id"], request_id="receipt-upload")
    material_id = uploaded.json()["material"]["id"]
    receipt = await b2_client.get(f"/spaces/{space['id']}/material-requests/upload/receipt-upload")
    assert receipt.status_code == 200
    assert receipt.json()["result_refs"]["material_id"] == material_id
    first_parse = await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "receipt-parse-1",
    })
    await run_parse(b2_client, first_parse.json()["run"]["id"])
    first_result = first_parse.json()["result"]["id"]
    second_parse = await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "receipt-parse-2",
    })
    assert second_parse.status_code == 201
    original_path = b2_client.b2_data_dir / "materials" / material_id / "original" / "example.py"
    original_path.write_bytes(b"changed after upload\n")
    from src.runtime.worker import Worker

    worker = Worker(b2_client.b2_db, data_dir=b2_client.b2_data_dir, configuration=SimpleNamespace(
        data_dir=b2_client.b2_data_dir,
    ))
    await worker.execute(second_parse.json()["run"]["id"])
    async with b2_client.b2_db.session() as session:
        from src.models import ExecutionRun, MaterialDocument

        failed = await session.get(ExecutionRun, second_parse.json()["run"]["id"])
        document = await session.get(MaterialDocument, material_id)
        assert failed.status == "failed"
        assert document.current_parse_result_id == first_result
        assert document.parse_status == "failed"
    old = await b2_client.get(f"/materials/{material_id}/parse-results/{first_result}")
    assert old.status_code == 200
