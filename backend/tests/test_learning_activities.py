"""Activity identity and current selection over isolated ASGI/SQLite only."""

import asyncio
import json
import shutil

import pytest
from sqlalchemy import event, func, select

from src.models import Session


@pytest.fixture
async def activity_client(b2_client):
    yield b2_client


async def setup_space(client, capabilities=None):
    project = (await client.post("/projects", json={"title": "Activity test"})).json()
    response = await client.post(f"/projects/{project['id']}/spaces", json={
        "name": "活动专用", "capabilities": capabilities or ["learning", "reading"],
    })
    assert response.status_code == 201, response.text
    return project, response.json()


def body(target, revision=0, mode="reuse_or_start", request_id="first", **kwargs):
    return {"target": target, "mode": mode, "expected_activity_revision": revision,
            "request_id": request_id, **kwargs}


async def action(client, path, payload):
    response = await client.post(path + "/sessions", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


async def test_bound_resume_rechecks_closed_activity_source_without_selecting_pointer(activity_client):
    from test_b2_materials import upload_one

    from src.models import ContentLifecycle, LearningActivityCurrent

    client = activity_client
    _, space = await setup_space(client)
    uploaded = await upload_one(client, space["id"])
    material = uploaded.json()["material"]
    started = await action(client, f"/spaces/{space['id']}/learning-activities",
                           body({"kind": "material", "material_id": material["id"]}))
    theme = started["session"]
    paused = await client.patch(f"/sessions/{theme['id']}", json={"status": "paused", "expected_revision": theme["revision"]})
    assert paused.status_code == 200, paused.text
    async with client.b2_db.session() as session:
        session.add(ContentLifecycle(kind="material", content_id=material["id"], state="deleted", dependency_digest="synthetic"))
        await session.commit()
    resumed = await client.post(f"/sessions/{theme['id']}/resume", json={"expected_revision": paused.json()["revision"]})
    assert resumed.status_code == 410, resumed.text
    async with client.b2_db.session() as session:
        assert (await session.get(Session, theme["id"])).status == "paused"
        pointer = await session.get(LearningActivityCurrent, started["activity"]["id"])
        assert pointer.current_session_id == theme["id"] and pointer.revision == started["revision"]


async def test_get_is_pure_and_exploration_start_has_explicit_identity(activity_client):
    client = activity_client
    _, space = await setup_space(client)
    path = f"/spaces/{space['id']}/learning-activities"
    target = {"kind": "exploration", "title": "为什么"}
    async with client.b2_db.session() as db:
        before = await db.scalar(select(func.count()).select_from(Session))
    response = await client.get(path + "/current", params={"target": json.dumps(target)})
    assert response.status_code == 200, response.text
    assert response.json()["activity"] is None
    assert response.json()["revision"] == 0
    async with client.b2_db.session() as db:
        assert await db.scalar(select(func.count()).select_from(Session)) == before
    first = await action(client, path, body(target))
    assert first["activity"]["canonical_target"]["exploration_id"]
    assert first["session"]["learning_activity_id"] == first["activity"]["id"]
    assert first["revision"] == 1
    repeated = await action(client, path, body(target))
    assert repeated["session"]["id"] == first["session"]["id"]
    assert repeated["replayed"] is True


async def test_history_get_and_request_replay_never_steal_current(activity_client):
    client = activity_client
    _, space = await setup_space(client)
    path = f"/spaces/{space['id']}/learning-activities"
    initial = {"kind": "exploration", "title": "主题"}
    first = await action(client, path, body(initial))
    target = first["activity"]["canonical_target"]
    second = await action(client, path, body(target, 1, "new_round", "second"))
    replay = await action(client, path, body(initial))
    assert replay["session"]["id"] == first["session"]["id"]
    assert replay["current_session_id"] == second["session"]["id"]
    assert "send" not in replay["legal_actions"]
    detail = await client.get(f"/sessions/{first['session']['id']}")
    assert detail.status_code == 200
    current = (await client.get(path + "/current", params={"target": json.dumps(target)})).json()
    assert current["current_session_id"] == second["session"]["id"]
    conflict = await client.post(path + "/sessions", json=body(target, 1, "new_round", "third"))
    assert conflict.status_code == 409
    changed = await client.post(path + "/sessions", json=body(initial, mode="new_round"))
    assert changed.status_code == 409


async def test_redacted_current_keeps_activity_readable_without_rebinding(activity_client):
    from src.models import LearningActivityCurrent

    client = activity_client
    _, space = await setup_space(client)
    path = f"/spaces/{space['id']}/learning-activities"
    first = await action(client, path, body({"kind": "exploration", "title": "主题"}))
    target = first["activity"]["canonical_target"]
    second_request = body(target, first["revision"], "new_round", "second")
    second = await action(client, path, second_request)
    current_id = second["session"]["id"]
    renamed = await client.patch(f"/sessions/{current_id}", json={
        "title": "hidden-current-title", "expected_revision": second["session"]["revision"],
    })
    assert renamed.status_code == 200, renamed.text
    for state, operation in (("archived", "archive"), ("redacted", "request_delete")):
        lifecycle = (await client.get(f"/sessions/{current_id}/lifecycle")).json()
        preview = await client.get(f"/sessions/{current_id}/lifecycle-impact", params={"operation": operation})
        assert preview.status_code == 200, preview.text
        assert preview.json()["blockers"] == []
        changed = await client.post(f"/content-lifecycle/session/{current_id}", json={
            "state": state, "expected_revision": lifecycle["revision"],
            "expected_session_revision": lifecycle["session_revision"],
            "dependency_digest": preview.json()["dependency_digest"],
        })
        assert changed.status_code == 200, changed.text
    hidden_revision = changed.json()["session_revision"]
    statements = []

    def capture(_connection, _cursor, statement, _parameters, _context, _many):
        if statement.lstrip().split()[0].upper() in {"INSERT", "UPDATE", "DELETE", "REPLACE"}:
            statements.append(statement)

    event.listen(client.b2_db.engine.sync_engine, "before_cursor_execute", capture)
    try:
        response = await client.get(path + "/current", params={"target": json.dumps(target)})
        assert response.status_code == 200, response.text
        assert statements == []
    finally:
        event.remove(client.b2_db.engine.sync_engine, "before_cursor_execute", capture)
    current = response.json()
    assert current["activity"]["id"] == first["activity"]["id"]
    assert current["session"] is None
    assert current["current_session_id"] == current_id and current["revision"] == second["revision"]
    assert [row["id"] for row in current["history"]] == [first["session"]["id"]]
    assert "hidden-current-title" not in response.text
    assert "new_round" in current["legal_actions"]
    assert not {"reuse_or_start", "continue_existing", "send"} & set(current["legal_actions"])
    # Explicit hidden identities and old receipts must still reject, never fall back.
    denied = await client.get(f"/sessions/{current_id}")
    assert denied.status_code == 410, denied.text
    for request in (
        second_request,
        body(target, current["revision"], request_id="reuse-hidden"),
        body(target, current["revision"], "select_existing", "select-hidden",
             session_id=current_id, expected_session_revision=hidden_revision),
        body(target, current["revision"], "continue_existing", "continue-hidden",
             session_id=current_id, expected_session_revision=hidden_revision),
    ):
        rejected = await client.post(path + "/sessions", json=request)
        assert rejected.status_code == 410, rejected.text
    async with client.b2_db.session() as db:
        pointer = await db.get(LearningActivityCurrent, current["activity"]["id"])
        hidden = await db.get(Session, current_id)
        assert pointer.current_session_id == current_id and pointer.revision == current["revision"]
        assert hidden.status == "paused" and hidden.revision == hidden_revision
    third = await action(client, path, body(target, current["revision"], "new_round", "after-hidden"))
    assert third["current_session_id"] == third["session"]["id"]
    assert third["current_session_id"] not in {current_id, first["session"]["id"]}
    assert third["revision"] == current["revision"] + 1


async def test_continue_paused_is_atomic_completed_cannot_continue(activity_client):
    client = activity_client
    _, space = await setup_space(client)
    path = f"/spaces/{space['id']}/learning-activities"
    first = await action(client, path, body({"kind": "exploration", "title": "主题"}))
    target = first["activity"]["canonical_target"]
    old_id = first["session"]["id"]
    await client.patch(f"/sessions/{old_id}", json={"status": "paused", "expected_revision": 1})
    second = await action(client, path, body(target, 1, "new_round", "second"))
    continued = await action(client, path, body(target, 2, "continue_existing", "continue",
        session_id=old_id, expected_session_revision=2))
    assert continued["session"]["status"] == "active"
    assert continued["session"]["revision"] == 3
    assert continued["current_session_id"] == old_id
    await client.patch(f"/sessions/{old_id}", json={"status": "completed", "expected_revision": 3})
    rejected = await client.post(path + "/sessions", json=body(target, 3, "continue_existing", "completed",
        session_id=old_id, expected_session_revision=4))
    assert rejected.status_code == 409
    selected = await action(client, path, body(target, 3, "select_existing", "read-only",
        session_id=old_id, expected_session_revision=4))
    assert selected["session"]["status"] == "completed"
    assert "send" not in selected["legal_actions"]
    assert second["session"]["id"] != old_id


async def make_target(client, project, space, kind):
    if kind == "exploration":
        return {"kind": kind, "title": "自由探索"}
    if kind == "node":
        from test_b2_materials import create_active_node
        await client.get(f"/spaces/{space['id']}/graph")
        node_id, version_id, revision_id = await create_active_node(client, project["id"], space["id"])
        return {"kind": kind, "graph_version_id": version_id, "node_id": node_id, "node_revision_id": revision_id}
    if kind == "practice":
        response = await client.post(f"/spaces/{space['id']}/practices", json={
            "title": "练习", "instructions": "完成任务", "coding_config": {
                "starter_code": "x = 0", "solution": "private answer", "test_code": "private tests"}})
        assert response.status_code == 201, response.text
        return {"kind": kind, "practice_id": response.json()["id"]}
    from test_b2_materials import upload_one
    response = await upload_one(client, space["id"])
    assert response.status_code == 201, response.text
    return {"kind": kind, "material_id": response.json()["material"]["id"]}


@pytest.mark.parametrize("kind", ["node", "practice", "material", "exploration"])
async def test_four_targets_are_exact_and_cannot_cross_space(activity_client, kind):
    client = activity_client
    project, space = await setup_space(client)
    target = await make_target(client, project, space, kind)
    path = f"/spaces/{space['id']}/learning-activities"
    first = await action(client, path, body(target))
    _, foreign = await setup_space(client)
    foreign_path = f"/spaces/{foreign['id']}/learning-activities"
    canonical = first["activity"]["canonical_target"]
    denied = await client.post(foreign_path + "/sessions", json=body(canonical, request_id="foreign"))
    assert denied.status_code in {404, 409}, denied.text
    assert first["session"]["activity_target"] == canonical
    assert first["session"]["is_current_activity_session"] is True
    if kind == "practice":
        from src.models import ContextSnapshot
        async with client.b2_db.session() as db:
            snapshot = await db.scalar(select(ContextSnapshot).where(ContextSnapshot.session_id == first["session"]["id"]))
            assert "private answer" not in json.dumps(snapshot.resolved_context)
            assert "private tests" not in json.dumps(snapshot.resolved_context)


async def test_reading_only_material_does_not_require_learning(activity_client):
    client = activity_client
    project, space = await setup_space(client, ["reading"])
    target = await make_target(client, project, space, "material")
    first = await action(client, f"/spaces/{space['id']}/learning-activities", body(target))
    assert first["activity"]["kind"] == "material"
    assert first["session"]["current_focus"]["material_id"] == target["material_id"]
    assert "path" not in first["session"]["current_focus"]


async def test_same_title_explorations_are_distinct_and_old_sessions_are_never_claimed(activity_client):
    client = activity_client
    _, space = await setup_space(client)
    legacy = (await client.post(f"/spaces/{space['id']}/sessions", json={"title": "同名"})).json()["session"]
    path = f"/spaces/{space['id']}/learning-activities"
    target = {"kind": "exploration", "title": "同名"}
    first = await action(client, path, body(target))
    second = await action(client, path, body(target, request_id="another-explicit-start"))
    assert first["activity"]["id"] != second["activity"]["id"]
    assert first["activity"]["canonical_target"] != second["activity"]["canonical_target"]
    assert first["session"]["id"] != legacy["id"]
    async with client.b2_db.session() as db:
        assert (await db.get(Session, legacy["id"])).learning_activity_id is None


async def test_source_closure_and_lost_capability_reject_new_activity_actions(activity_client):
    from src.models import ContentLifecycle, Space

    client = activity_client
    project, space = await setup_space(client)
    path = f"/spaces/{space['id']}/learning-activities"
    target = await make_target(client, project, space, "material")
    first = await action(client, path, body(target))
    async with client.b2_db.session() as db:
        db.add(ContentLifecycle(kind="material", content_id=target["material_id"], state="deleted",
                                dependency_digest="synthetic source closure"))
        await db.commit()
    denied = await client.post(path + "/sessions", json=body(target, 1, "new_round", "closed-source"))
    assert denied.status_code == 410, denied.text
    async with client.b2_db.session() as db:
        current_space = await db.get(Space, space["id"])
        current_space.capabilities = ["work"]
        await db.commit()
    denied = await client.post(path + "/sessions", json=body({"kind": "exploration", "title": "非学习"}, request_id="no-capability"))
    assert denied.status_code == 409, denied.text
    assert first["session"]["learning_activity_id"]


async def test_current_foreign_key_rejects_session_from_another_activity(activity_client):
    from sqlalchemy.exc import IntegrityError

    from src.models import LearningActivityCurrent

    client = activity_client
    _, space = await setup_space(client)
    path = f"/spaces/{space['id']}/learning-activities"
    first = await action(client, path, body({"kind": "exploration", "title": "第一"}))
    second = await action(client, path, body({"kind": "exploration", "title": "第二"}, request_id="second"))
    async with client.b2_db.session() as db:
        pointer = await db.get(LearningActivityCurrent, first["activity"]["id"])
        pointer.current_session_id = second["session"]["id"]
        with pytest.raises(IntegrityError):
            await db.flush()
        await db.rollback()


async def test_get_even_with_incomplete_agent_metadata_executes_zero_writes(activity_client):
    from src.models import AgentDefinition

    client = activity_client
    _, space = await setup_space(client)
    path = f"/spaces/{space['id']}/learning-activities"
    first = await action(client, path, body({"kind": "exploration", "title": "主题"}))
    async with client.b2_db.session() as db:
        agent = await db.scalar(select(AgentDefinition).limit(1))
        agent.prompt_purposes = []
        await db.commit()
    statements = []

    def capture(_connection, _cursor, statement, _parameters, _context, _many):
        if statement.lstrip().split()[0].upper() in {"INSERT", "UPDATE", "DELETE", "REPLACE"}:
            statements.append(statement)

    event.listen(client.b2_db.engine.sync_engine, "before_cursor_execute", capture)
    try:
        response = await client.get(path + "/current", params={"target": json.dumps(first["activity"]["canonical_target"])})
        assert response.status_code == 200, response.text
        assert statements == []
    finally:
        event.remove(client.b2_db.engine.sync_engine, "before_cursor_execute", capture)


async def test_two_tabs_same_revision_have_only_one_winner(activity_client):
    client = activity_client
    _, space = await setup_space(client)
    path = f"/spaces/{space['id']}/learning-activities"
    first = await action(client, path, body({"kind": "exploration", "title": "主题"}))
    target = first["activity"]["canonical_target"]
    outcomes = await asyncio.gather(*[
        client.post(path + "/sessions", json=body(target, 1, "new_round", key)) for key in ["tab-a", "tab-b"]])
    assert sorted(response.status_code for response in outcomes) == [200, 409]
    current = (await client.get(path + "/current", params={"target": json.dumps(target)})).json()
    assert current["revision"] == 2
    assert len(current["history"]) == 2


async def test_failure_after_paused_resume_rolls_back_pointer_and_receipt(activity_client, monkeypatch):
    from src.learning import activities
    from src.models import LearningActivityCurrent, LearningActivityRequest

    client = activity_client
    _, space = await setup_space(client)
    path = f"/spaces/{space['id']}/learning-activities"
    first = await action(client, path, body({"kind": "exploration", "title": "主题"}))
    old_id = first["session"]["id"]
    target = first["activity"]["canonical_target"]
    await client.patch(f"/sessions/{old_id}", json={"status": "paused", "expected_revision": 1})
    second = await action(client, path, body(target, 1, "new_round", "second"))

    async def fail_pointer(*_args):
        raise RuntimeError("injected pointer failure after resume flush")

    monkeypatch.setattr(activities, "_advance", fail_pointer)
    with pytest.raises(RuntimeError, match="injected pointer failure"):
        await client.post(path + "/sessions", json=body(target, 2, "continue_existing", "failed-resume",
            session_id=old_id, expected_session_revision=2))
    async with client.b2_db.session() as db:
        old = await db.get(Session, old_id)
        assert (old.status, old.revision) == ("paused", 2)
        pointer = await db.get(LearningActivityCurrent, first["activity"]["id"])
        assert (pointer.current_session_id, pointer.revision) == (second["session"]["id"], 2)
        assert not await db.scalar(select(LearningActivityRequest).where(LearningActivityRequest.request_id == "failed-resume"))


async def test_current_permission_and_focus_validate_exact_binding_legacy_null_unchanged(activity_client):
    from src.errors import AppError
    from src.learning.activities import require_current_session, validate_activity_focus

    client = activity_client
    project, space = await setup_space(client)
    path = f"/spaces/{space['id']}/learning-activities"
    target = await make_target(client, project, space, "practice")
    first = await action(client, path, body(target))
    await action(client, path, body(target, 1, "new_round", "second"))
    async with client.b2_db.session() as db:
        theme = await db.get(Session, first["session"]["id"])
        with pytest.raises(AppError, match="historical"):
            await require_current_session(db, theme, 1)
        await db.rollback()
        theme = await db.get(Session, first["session"]["id"])
        await validate_activity_focus(db, theme, {"kind": "practice", "practice_id": target["practice_id"], "file": "main.py"})
        with pytest.raises(AppError, match="different activity"):
            await validate_activity_focus(db, theme, {"kind": "practice", "practice_id": "foreign"})
        legacy = Session(project_id=project["id"], space_id=space["id"], title="legacy", current_focus={"kind": "space"})
        db.add(legacy)
        await db.flush()
        assert await require_current_session(db, legacy, None) is None
        await validate_activity_focus(db, legacy, {"kind": "task", "task_id": "old-work-focus"})


async def test_bound_messages_require_pointer_revision_and_late_run_stays_in_original_session(activity_client):
    from types import SimpleNamespace

    from src.models import ExecutionRun, LearningActivityCurrent, Message
    from src.runtime.domain_handlers import handle_model

    client = activity_client
    _, space = await setup_space(client)
    path = f"/spaces/{space['id']}/learning-activities"
    first = await action(client, path, body({"kind": "exploration", "title": "主题"}))
    session_id = first["session"]["id"]
    message = {"content": "准确问题", "request_id": "message", "expected_session_revision": 1}
    missing = await client.post(f"/sessions/{session_id}/messages", json=message)
    assert missing.status_code == 409, missing.text
    message["expected_activity_revision"] = 1
    created = await client.post(f"/sessions/{session_id}/messages", json=message)
    assert created.status_code == 201, created.text
    second = await action(client, path, body(first["activity"]["canonical_target"], 1, "new_round", "second"))
    denied = await client.post(f"/sessions/{session_id}/messages", json={**message, "request_id": "historical-send"})
    assert denied.status_code == 409, denied.text
    replay = await client.post(f"/sessions/{session_id}/messages", json=message)
    assert replay.status_code == 201, replay.text
    assert replay.json()["run"]["id"] == created.json()["run"]["id"]

    class LocalGateway:
        async def stream(self, *_args, **_kwargs):
            response = {"type": "response.completed", "response": {"id": "local-only", "status": "completed",
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "迟到回答"}]}]}}
            yield "data: " + json.dumps(response) + "\n\n"

    async with client.b2_db.session() as db:
        run = await db.get(ExecutionRun, created.json()["run"]["id"])
    await handle_model(SimpleNamespace(db=client.b2_db, gateway=LocalGateway(), data_dir=client.b2_data_dir), run)
    async with client.b2_db.session() as db:
        pointer = await db.get(LearningActivityCurrent, first["activity"]["id"])
        assert (pointer.current_session_id, pointer.revision) == (second["session"]["id"], 2)
        answer = await db.scalar(select(Message).where(Message.run_id == run.id, Message.role == "assistant"))
        assert answer.session_id == session_id and answer.content == "迟到回答"
        assert await db.scalar(select(func.count()).select_from(Message).where(Message.session_id == second["session"]["id"])) == 0


def test_activity_migration_preserves_legacy_rows_and_backup(tmp_path):
    from alembic import command
    from test_domain_migrations import (
        assert_valid,
        connect,
        legacy_fixture,
        migration_config,
        table_rows,
        tables,
    )

    previous = "20261101_0019_memory_revision"
    revision = "20261101_0020_learning_activities"
    path = legacy_fixture(tmp_path / "synthetic.db")
    command.upgrade(migration_config(path), previous)
    with connect(path) as connection:
        columns = [column[1] for column in connection.execute("PRAGMA table_info(session)")]
        before = {name: table_rows(connection, name) for name in tables(connection) - {"alembic_version"}}
        baseline = list(connection.iterdump())
    backup = tmp_path / "before-0020.db"
    shutil.copyfile(path, backup)
    command.upgrade(migration_config(path), revision)
    with connect(path) as connection:
        assert all(row[0] is None for row in connection.execute("SELECT learning_activity_id FROM session"))
        old_columns = ",".join(f'"{column}"' for column in columns)
        assert sorted((tuple(row) for row in connection.execute(f"SELECT {old_columns} FROM session")), key=repr) == before["session"]
        assert {name: table_rows(connection, name) for name in before if name != "session"} == {
            name: rows for name, rows in before.items() if name != "session"}
        assert {"learning_activity", "learning_activity_current", "learning_activity_request"} <= tables(connection)
        assert_valid(connection)
    command.downgrade(migration_config(path), previous)
    with connect(path) as connection:
        assert {name: table_rows(connection, name) for name in before} == before
        assert [column[1] for column in connection.execute("PRAGMA table_info(session)")] == columns
        assert_valid(connection)
    restored = tmp_path / "restored.db"
    shutil.copyfile(backup, restored)
    with connect(restored) as connection:
        assert list(connection.iterdump()) == baseline
        assert_valid(connection)
