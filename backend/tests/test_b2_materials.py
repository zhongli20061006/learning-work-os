"""B2 material library, parse Run, node links, access and lifecycle contracts."""

import asyncio
import base64
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import select

from src.models import (
    ExecutionRun,
    GraphVersionNode,
    LearningGraph,
    LearningGraphVersion,
    LearningNode,
    LearningNodeRevision,
)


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
            title="璇诲彇璧勬枡", objective="鐞嗚В涓婁紶璧勬枡", knowledge_points=[],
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
    payload = result.json()
    assert payload["result"]["status"] == "unsupported"
    # The bounded reader records the real failure instead of a placeholder reason.
    assert payload["body"]["document"]["kind"] == "pdf"
    assert payload["body"]["document"]["diagnostics"]["reason"]
    assert payload["body"]["entries"][0]["status"] == "unsupported"
    # An unsupported extraction is recorded but never becomes the readable current result.
    document = await b2_client.get(f"/materials/{material_id}/document")
    assert document.json()["document"]["parse_status"] == "unsupported"
    assert document.json()["document"]["current_parse_result_id"] is None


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
        "material_id": first["id"], "request_id": "link-a-new", "expected_revision": 3,
    })
    assert new_link.status_code == 201 and new_link.json()["link"]["revision"] == 4
    old_replay = await b2_client.post(f"/nodes/{node_id}/materials/{link_a['id']}/unlink", json={
        "request_id": "unlink-a", "expected_revision": 1,
    })
    assert old_replay.status_code == 200
    final = await b2_client.get(f"/nodes/{node_id}/materials")
    assert first["id"] in {item["material_id"] for item in final.json()["items"]}
    assert second["id"] in {item["material_id"] for item in final.json()["items"]}
    still_shared = await b2_client.get(f"/nodes/{second_node}/materials")
    assert first["id"] in {item["material_id"] for item in still_shared.json()["items"]}


async def test_node_material_collection_revision_reports_the_real_set(b2_client):
    """A2: the node collection revision is the set version, not a link row revision."""
    project, space, _spaces = await make_project(b2_client, "Collection revision")
    node_id, _version_id, _revision_id = await create_active_node(b2_client, project["id"], space["id"])
    first = (await upload_one(b2_client, space["id"], request_id="revision-upload-1")).json()["material"]
    second = (await upload_one(b2_client, space["id"], name="second.md", content=b"# second\n",
                               request_id="revision-upload-2")).json()["material"]
    empty = await b2_client.get(f"/nodes/{node_id}/materials")
    assert empty.status_code == 200 and empty.json()["collection_revision"] == 0

    linked = await b2_client.post(f"/nodes/{node_id}/materials", json={
        "material_id": first["id"], "request_id": "revision-link-a", "expected_revision": 0,
    })
    assert linked.status_code == 201 and linked.json()["link"]["revision"] == 1
    once = await b2_client.get(f"/nodes/{node_id}/materials")
    assert once.json()["collection_revision"] == 1
    # The row revision and the collection revision are distinct facts.
    assert once.json()["items"][0]["revision"] == 1

    await b2_client.post(f"/nodes/{node_id}/materials", json={
        "material_id": second["id"], "request_id": "revision-link-b", "expected_revision": 1,
    })
    twice = await b2_client.get(f"/nodes/{node_id}/materials")
    assert twice.json()["collection_revision"] == 2
    assert {item["revision"] for item in twice.json()["items"]} == {1, 2}

    unlinked = await b2_client.post(f"/nodes/{node_id}/materials/{linked.json()['link']['id']}/unlink", json={
        "request_id": "revision-unlink-a", "expected_revision": 1,
    })
    assert unlinked.status_code == 200, unlinked.text
    after_unlink = await b2_client.get(f"/nodes/{node_id}/materials")
    assert after_unlink.json()["collection_revision"] == 3
    assert [item["material_id"] for item in after_unlink.json()["items"]] == [second["id"]]

    relinked = await b2_client.post(f"/nodes/{node_id}/materials", json={
        "material_id": first["id"], "request_id": "revision-link-a-again", "expected_revision": 3,
    })
    assert relinked.status_code == 201
    after_relink = await b2_client.get(f"/nodes/{node_id}/materials")
    assert after_relink.json()["collection_revision"] == 4
    assert {item["material_id"] for item in after_relink.json()["items"]} == {first["id"], second["id"]}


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


async def test_legacy_word_upload_explains_the_supported_format(b2_client):
    _project, space, _spaces = await make_project(b2_client, "Legacy Word")
    response = await upload_one(b2_client, space["id"], name="02.doc", content=b"legacy-word")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "MEDIA_UNSUPPORTED"
    assert ".docx" in response.json()["error"]["message"]
    assert "另存为" in response.json()["error"]["message"]
    assert (await b2_client.get(f"/spaces/{space['id']}/materials/library")).json()["items"] == []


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


# 03-A1 shared foundation repairs: bounded request bodies, one reading gate,
# frozen parse context with stage CAS, Windows path aliases.

UPLOAD_BOUNDARY = b"probe-boundary"


def multipart_body(fields: dict[str, str], *, file_name: str, file_bytes: bytes,
                   padding: int = 0) -> bytes:
    """Build one multipart body whose length is exactly linear in ``padding``."""
    parts: list[bytes] = []
    for name, value in fields.items():
        parts.append(b"--" + UPLOAD_BOUNDARY + b"\r\n")
        parts.append(b'Content-Disposition: form-data; name="' + name.encode() + b'"\r\n\r\n')
        parts.append(value.encode() + b"\r\n")
    parts.append(b"--" + UPLOAD_BOUNDARY + b"\r\n")
    parts.append(b'Content-Disposition: form-data; name="padding"\r\n\r\n')
    parts.append(b"x" * padding + b"\r\n")
    parts.append(b"--" + UPLOAD_BOUNDARY + b"\r\n")
    parts.append(b'Content-Disposition: form-data; name="files"; filename="' + file_name.encode() + b'"\r\n')
    parts.append(b"Content-Type: application/octet-stream\r\n\r\n")
    parts.append(file_bytes + b"\r\n")
    parts.append(b"--" + UPLOAD_BOUNDARY + b"--\r\n")
    return b"".join(parts)


async def post_multipart_stream(app, space_id: str, body: bytes, *, declared_length: int | None = None,
                               chunk: int = 8192):
    """Deliver bytes through the ASGI receive boundary so streaming is observable."""
    headers = [
        (b"host", b"test"),
        (b"content-type", b"multipart/form-data; boundary=" + UPLOAD_BOUNDARY),
    ]
    if declared_length is not None:
        headers.append((b"content-length", str(declared_length).encode()))
    path = f"/api/v1/spaces/{space_id}/materials/uploads"
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("127.0.0.1", 40000),
        "server": ("test", 80),
        "state": {},
    }
    delivered = {"bytes": 0}

    async def receive():
        offset = delivered["bytes"]
        if offset >= len(body):
            return {"type": "http.request", "body": b"", "more_body": False}
        piece = body[offset:offset + chunk]
        delivered["bytes"] = offset + len(piece)
        return {"type": "http.request", "body": piece, "more_body": delivered["bytes"] < len(body)}

    messages: list[dict] = []

    async def send(message):
        messages.append(message)

    await app(scope, receive, send)
    status = next(item["status"] for item in messages if item["type"] == "http.response.start")
    payload = b"".join(item.get("body") or b""
                       for item in messages if item["type"] == "http.response.body")
    return status, payload, delivered["bytes"]


async def library_ids(client, space_id: str) -> list[str]:
    response = await client.get(f"/spaces/{space_id}/materials/library")
    assert response.status_code == 200, response.text
    return [item["id"] for item in response.json()["items"]]


async def parse_state(client, material_id: str) -> dict:
    from src.models import MaterialDocument

    async with client.b2_db.session() as session:
        document = await session.get(MaterialDocument, material_id)
        assert document is not None
        return {"status": document.parse_status, "revision": document.revision,
                "current": document.current_parse_result_id}


async def set_document(client, material_id: str, **fields):
    from src.models import MaterialDocument

    async with client.b2_db.session() as session:
        document = await session.get(MaterialDocument, material_id)
        assert document is not None
        for key, value in fields.items():
            setattr(document, key, value)
        await session.commit()


async def run_input(client, run_id: str) -> dict:
    async with client.b2_db.session() as session:
        run = await session.get(ExecutionRun, run_id)
        assert run is not None
        return dict(run.input_data or {})


def build_worker(client):
    from src.runtime.worker import Worker

    return Worker(client.b2_db, data_dir=client.b2_data_dir,
                  configuration=SimpleNamespace(data_dir=client.b2_data_dir))


async def test_upload_limit_counts_actual_streamed_bytes(b2_client, monkeypatch):
    from src.materials import library

    _project, space, _spaces = await make_project(b2_client, "Upload stream limit")
    fields = {"kind": "file", "request_id": "stream-1", "name": "probe.py", "paths": '["probe.py"]'}
    small = multipart_body(fields, file_name="probe.py", file_bytes=b"value = 1\n")
    before = await library_ids(b2_client, space["id"])

    # A body without Content-Length must be accepted while it is inside the limit.
    status, payload, _delivered = await post_multipart_stream(b2_client.b2_app, space["id"], small)
    assert status == 201, payload
    assert len(await library_ids(b2_client, space["id"])) == len(before) + 1

    # A declared length above the cap is rejected before the body is read at all.
    status, payload, delivered = await post_multipart_stream(
        b2_client.b2_app, space["id"], small, declared_length=library.MAX_HTTP_BYTES + 1,
    )
    assert status == 413 and json.loads(payload)["error"]["code"] == "MATERIAL_TOO_LARGE"
    assert delivered == 0

    monkeypatch.setattr(library, "MAX_HTTP_BYTES", 64 * 1024)
    counted = len(await library_ids(b2_client, space["id"]))

    # Actual bytes beyond the cap are rejected mid-stream instead of after the multipart parse.
    oversized = multipart_body({**fields, "request_id": "stream-big"}, file_name="big.py",
                               file_bytes=b"x" * (512 * 1024))
    status, payload, delivered = await post_multipart_stream(
        b2_client.b2_app, space["id"], oversized, chunk=16 * 1024,
    )
    assert status == 413 and json.loads(payload)["error"]["code"] == "MATERIAL_TOO_LARGE"
    assert delivered < len(oversized)
    assert delivered <= library.MAX_HTTP_BYTES + 16 * 1024

    # Exactly at the limit is accepted; one byte more is refused.
    padding_fields = {**fields, "request_id": "stream-exact"}
    over_fields = {**fields, "request_id": "stream-over"}

    def padded_to(values: dict[str, str], total: int) -> bytes:
        base = multipart_body(values, file_name="probe.py", file_bytes=b"value = 2\n")
        return multipart_body(values, file_name="probe.py", file_bytes=b"value = 2\n",
                              padding=total - len(base))

    exact = padded_to(padding_fields, library.MAX_HTTP_BYTES)
    assert len(exact) == library.MAX_HTTP_BYTES
    status, payload, _delivered = await post_multipart_stream(b2_client.b2_app, space["id"], exact)
    assert status == 201, payload
    over = padded_to(over_fields, library.MAX_HTTP_BYTES + 1)
    assert len(over) == library.MAX_HTTP_BYTES + 1
    status, payload, _delivered = await post_multipart_stream(b2_client.b2_app, space["id"], over)
    assert status == 413 and json.loads(payload)["error"]["code"] == "MATERIAL_TOO_LARGE"

    assert len(await library_ids(b2_client, space["id"])) == counted + 1
    staging = b2_client.b2_data_dir / "control" / "uploads"
    assert not staging.exists() or list(staging.iterdir()) == []


async def test_upload_rejects_windows_path_aliases_without_overwriting(b2_client):
    _project, space, _spaces = await make_project(b2_client, "Windows aliases")

    async def attempt(request_id: str, paths: list[str], kind: str = "directory"):
        entries = [{"name": f"file{index}.py", "content": f"value = {index}\n".encode()}
                   for index in range(len(paths))]
        return await upload_many(b2_client, space["id"], entries, request_id=request_id,
                                 kind=kind, paths=paths)

    # A trailing dot resolves to the same Windows file as the plain name.
    alias = await attempt("alias-dot", ["dir/a.py", "dir./a.py"])
    assert alias.status_code == 422 and alias.json()["error"]["code"] == "INVALID_PATH"
    trailing_space = await attempt("alias-space", ["dir/a.py "])
    assert trailing_space.status_code == 422 and trailing_space.json()["error"]["code"] == "INVALID_PATH"
    trailing_dot_file = await attempt("alias-dot-file", ["a.py."], kind="file")
    assert trailing_dot_file.status_code == 422
    assert trailing_dot_file.json()["error"]["code"] == "INVALID_PATH"
    device = await attempt("alias-device", ["dir/NUL"])
    assert device.status_code == 422 and device.json()["error"]["code"] == "INVALID_PATH"
    device_with_extension = await attempt("alias-device-ext", ["dir/con.txt"])
    assert device_with_extension.status_code == 422
    assert device_with_extension.json()["error"]["code"] == "INVALID_PATH"
    reserved = await attempt("alias-reserved", ['dir/a<b.py'])
    assert reserved.status_code == 422 and reserved.json()["error"]["code"] == "INVALID_PATH"
    control = await attempt("alias-control", ["dir/a\x01.py"])
    assert control.status_code == 422 and control.json()["error"]["code"] == "INVALID_PATH"

    # Nothing was registered and no original was written for a rejected alias.
    assert await library_ids(b2_client, space["id"]) == []

    accepted = await attempt("alias-ok", ["dir/a.py", "dir/b.py"])
    assert accepted.status_code == 201, accepted.text
    material_id = accepted.json()["material"]["id"]
    stored = b2_client.b2_data_dir / "materials" / material_id / "original"
    assert sorted(path.relative_to(stored).as_posix() for path in stored.rglob("*") if path.is_file()) == [
        "dir/a.py", "dir/b.py",
    ]
    first = await b2_client.get(f"/materials/{material_id}/original/files/dir/a.py")
    assert first.status_code == 200 and first.content == b"value = 0\n"


async def test_explicit_and_implicit_space_gates_are_identical(b2_client):
    project, space, _spaces = await make_project(b2_client, "Reading gate parity")
    uploaded = (await upload_one(b2_client, space["id"], request_id="gate-upload")).json()
    material_id = uploaded["material"]["id"]

    async def read(document_space: str | None):
        params = {"space_id": document_space} if document_space else None
        return await b2_client.get(f"/materials/{material_id}/document", params=params)

    async def parse(parse_space: str | None, request_id: str):
        body = {"request_id": request_id}
        if parse_space:
            body["space_id"] = parse_space
        return await b2_client.post(f"/materials/{material_id}/parse", json=body)

    assert (await read(space["id"])).status_code == 200
    assert (await read(None)).status_code == 200

    paused = await b2_client.patch(f"/projects/{project['id']}", json={"status": "paused"})
    assert paused.status_code == 200, paused.text
    explicit = await read(space["id"])
    implicit = await read(None)
    assert explicit.status_code == 409 and implicit.status_code == 409
    assert explicit.json()["error"]["code"] == implicit.json()["error"]["code"]
    assert (await parse(space["id"], "gate-parse-explicit")).status_code == 409
    assert (await parse(None, "gate-parse-implicit")).status_code == 409
    assert (await b2_client.get(f"/materials/{material_id}/parse-results",
                                params={"space_id": space["id"]})).status_code == 409

    restored = await b2_client.patch(f"/projects/{project['id']}", json={"status": "active"})
    assert restored.status_code == 200
    assert (await read(None)).status_code == 200

    # An archived Space cannot be reached through either the explicit or the implied route.
    async with b2_client.b2_db.session() as session:
        from src.models import Space

        row = await session.get(Space, space["id"])
        row.status = "archived"
        await session.commit()
    archived_explicit = await read(space["id"])
    archived_implicit = await read(None)
    assert archived_explicit.status_code == 409 and archived_implicit.status_code == 409
    assert archived_explicit.json()["error"]["code"] == archived_implicit.json()["error"]["code"]


async def test_parse_run_freezes_exact_context_for_stage_protection(b2_client):
    project, space, _spaces = await make_project(b2_client, "Parse freeze")
    uploaded = (await upload_one(b2_client, space["id"], request_id="freeze-upload")).json()
    material_id = uploaded["material"]["id"]
    queued = await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "freeze-parse",
    })
    assert queued.status_code == 201, queued.text
    body = queued.json()
    frozen = await run_input(b2_client, body["run"]["id"])
    assert frozen["space_id"] == space["id"]
    assert frozen["project_id"] == project["id"]
    assert frozen["material_id"] == material_id
    assert frozen["parse_result_id"] == body["result"]["id"]
    assert frozen["source_sha256"] == uploaded["document"]["source_sha256"]
    assert frozen["parser_name"] and frozen["parser_version"] and frozen["schema_version"] == 1
    assert isinstance(frozen["material_lifecycle_revision"], int)
    assert isinstance(frozen["document_revision"], int)
    queued_state = await parse_state(b2_client, material_id)
    assert queued_state["status"] == "queued"
    assert frozen["document_revision"] == queued_state["revision"]

    await run_parse(b2_client, body["run"]["id"])
    published = await parse_state(b2_client, material_id)
    assert published["status"] == "ready"
    assert published["current"] == body["result"]["id"]
    # queued, running and published each advance the frozen document stage exactly once.
    assert published["revision"] == frozen["document_revision"] + 2


async def test_late_parse_outcomes_never_clobber_a_later_run(b2_client):
    from src.models import MaterialDocument, MaterialParseResult
    from src.runtime.queue import cancel_run, finish_run_related

    project, space, _spaces = await make_project(b2_client, "Late parse")
    uploaded = (await upload_one(b2_client, space["id"], request_id="late-upload")).json()
    material_id = uploaded["material"]["id"]
    first = (await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "late-parse-1",
    })).json()
    queued_revision = (await run_input(b2_client, first["run"]["id"]))["document_revision"]

    # The stale run started, then a later attempt queued, started and published its own result.
    await set_document(b2_client, material_id, parse_status="running", revision=queued_revision + 1)
    async with b2_client.b2_db.session() as session:
        later = MaterialParseResult(
            material_id=material_id, source_sha256=uploaded["document"]["source_sha256"],
            parser_name="local-material-reader", parser_version="1", schema_version=1,
            status="ready", diagnostics={}, source_run_id=None,
        )
        session.add(later)
        await session.flush()
        document = await session.get(MaterialDocument, material_id)
        document.parse_status = "ready"
        document.current_parse_result_id = later.id
        document.revision = queued_revision + 3
        run = await session.get(ExecutionRun, first["run"]["id"])
        run.status = "running"
        await session.commit()
        later_id = later.id
    takeover = {"status": "ready", "revision": queued_revision + 3, "current": later_id}
    assert await parse_state(b2_client, material_id) == takeover

    async with b2_client.b2_db.session() as session:
        run = await session.get(ExecutionRun, first["run"]["id"])
        await finish_run_related(session, run, "failed")
        await session.commit()
    assert await parse_state(b2_client, material_id) == takeover

    async with b2_client.b2_db.session() as session:
        run = await session.get(ExecutionRun, first["run"]["id"])
        run.status = "queued"
        run.cancel_requested = False
        await session.commit()
        await cancel_run(session, first["run"]["id"])
        await session.commit()
    assert await parse_state(b2_client, material_id) == takeover

    async with b2_client.b2_db.session() as session:
        run = await session.get(ExecutionRun, first["run"]["id"])
        run.status = "running"
        run.cancel_requested = False
        await session.commit()
    worker = build_worker(b2_client)
    worker.lock.acquire()
    try:
        assert await worker.recover() == 1
    finally:
        worker.lock.release()
    assert await parse_state(b2_client, material_id) == takeover
    async with b2_client.b2_db.session() as session:
        interrupted = await session.get(ExecutionRun, first["run"]["id"])
        assert interrupted.status == "interrupted"


async def test_parse_start_and_publish_revalidate_the_frozen_context(b2_client, monkeypatch):
    from src.models import Space
    from src.runtime import material_handler

    project, space, _spaces = await make_project(b2_client, "Parse revalidation")
    uploaded = (await upload_one(b2_client, space["id"], request_id="revalidate-upload")).json()
    material_id = uploaded["material"]["id"]
    first = (await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "revalidate-1",
    })).json()
    await run_parse(b2_client, first["run"]["id"])
    readable = await parse_state(b2_client, material_id)
    assert readable["status"] == "ready" and readable["current"] == first["result"]["id"]

    second = (await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "revalidate-2",
    })).json()
    async with b2_client.b2_db.session() as session:
        row = await session.get(Space, space["id"])
        row.status = "archived"
        await session.commit()
    worker = build_worker(b2_client)
    await worker.execute(second["run"]["id"])
    archived = await parse_state(b2_client, material_id)
    assert archived["status"] == "failed"
    assert archived["current"] == first["result"]["id"]

    async with b2_client.b2_db.session() as session:
        row = await session.get(Space, space["id"])
        row.status = "active"
        await session.commit()
    third = (await b2_client.post(f"/materials/{material_id}/parse", json={
        "space_id": space["id"], "request_id": "revalidate-3",
    })).json()

    class Interleaved:
        CancelledError = asyncio.CancelledError
        calls = 0

        @staticmethod
        async def to_thread(func, *args, **kwargs):
            value = await asyncio.to_thread(func, *args, **kwargs)
            Interleaved.calls += 1
            if Interleaved.calls == 1:
                from src.models import MaterialDocument

                async with b2_client.b2_db.session() as session:
                    document = await session.get(MaterialDocument, material_id)
                    document.parse_status = "running"
                    document.revision += 2
                    await session.commit()
            return value

    monkeypatch.setattr(material_handler, "asyncio", Interleaved)
    await worker.execute(third["run"]["id"])
    frozen_third = (await run_input(b2_client, third["run"]["id"]))["document_revision"]
    stolen = await parse_state(b2_client, material_id)
    # The publish never advanced the stage and the readable result was retained.
    assert stolen["revision"] == frozen_third + 2
    assert stolen["current"] == first["result"]["id"]


async def test_queued_parse_run_recovers_reading_context_only_from_its_receipt(b2_client):
    from src.models import MaterialDocument, MaterialParseResult, MaterialRequest
    from src.runtime.queue import create_run

    project, space, _spaces = await make_project(b2_client, "Legacy parse")
    first = (await upload_one(b2_client, space["id"], request_id="legacy-upload-1")).json()
    first_id = first["material"]["id"]
    second = (await upload_one(b2_client, space["id"], name="other.py", content=b"other = 1\n",
                               request_id="legacy-upload-2")).json()
    second_id = second["material"]["id"]

    async def queue_legacy(material: dict, request_id: str, *, with_receipt: bool):
        async with b2_client.b2_db.session() as session:
            result = MaterialParseResult(
                material_id=material["material"]["id"],
                source_sha256=material["document"]["source_sha256"],
                parser_name="local-material-reader", parser_version="1", schema_version=1,
                status="queued", diagnostics={}, source_run_id=None,
            )
            session.add(result)
            await session.flush()
            run = await create_run(session, project["id"], "material_parse", {
                "material_id": material["material"]["id"], "parse_result_id": result.id,
                "source_sha256": material["document"]["source_sha256"],
            })
            result.source_run_id = run.id
            document = await session.get(MaterialDocument, material["material"]["id"])
            document.parse_status = "queued"
            document.revision += 1
            if with_receipt:
                session.add(MaterialRequest(
                    space_id=space["id"], operation="parse", request_id=request_id,
                    request_hash="0" * 64,
                    result_refs={"run_id": run.id, "result_id": result.id},
                ))
            await session.commit()
            return run.id, result.id

    run_id, result_id = await queue_legacy(first, "legacy-parse-1", with_receipt=True)
    await run_parse(b2_client, run_id)
    recovered = await parse_state(b2_client, first_id)
    assert recovered["status"] == "ready"
    assert recovered["current"] == result_id

    missing_id, missing_result = await queue_legacy(second, "legacy-parse-2", with_receipt=False)
    worker = build_worker(b2_client)
    await worker.execute(missing_id)
    unproven = await parse_state(b2_client, second_id)
    assert unproven["status"] == "failed"
    assert unproven["current"] is None
    async with b2_client.b2_db.session() as session:
        run = await session.get(ExecutionRun, missing_id)
        assert run.status == "failed"
        assert "parse" in (run.error or "").lower() or "context" in (run.error or "").lower()
        result = await session.get(MaterialParseResult, missing_result)
        assert result.status == "failed"
        assert "receipt" in json.dumps(result.diagnostics).lower()
