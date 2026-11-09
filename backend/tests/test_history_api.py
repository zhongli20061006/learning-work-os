import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from src.config import Settings
from src.main import create_app
from src.models import (
    AgentDefinition,
    Artifact,
    ContentLifecycle,
    ExecutionRun,
    GraphVersionNode,
    LearningGraph,
    LearningGraphVersion,
    LearningNode,
    LearningNodeRevision,
    LocalUser,
    Project,
    Session,
    Space,
    Task,
    Workspace,
)


@pytest.fixture
async def history_app(tmp_path):
    app = create_app(Settings(data_dir=tmp_path, deepseek_api_key="u2-test-secret-not-real"))
    async with app.router.lifespan_context(app):
        headers = {"X-Learning-OS-Control": app.state.control_capability}
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://127.0.0.1:8000/api/v1",
            headers=headers,
        ) as client:
            yield app, client


async def seed_history(app):
    from src.identity.service import ensure_identity

    async with app.state.db.session() as db:
        _user, workspace = await ensure_identity(db)
        project = Project(workspace_id=workspace.id, title="项目 Alpha", goal="主项目")
        db.add(project)
        await db.flush()
        learning_space = Space(project_id=project.id, name="学习空间", capabilities=["learning"])
        work_space = Space(project_id=project.id, name="工作空间", capabilities=["work", "reading"])
        mixed_space = Space(project_id=project.id, name="混合空间", capabilities=["learning", "work"])
        db.add_all([learning_space, work_space, mixed_space])
        await db.flush()

        created_at = "2026-10-16T00:00:00+00:00"
        graphs = [
            LearningGraph(
                workspace_id=workspace.id,
                space_id=None,
                title=f"独立学习 {index:02d}",
                goal="可搜索的学习目标",
                origin="learning",
                created_at=created_at,
                updated_at=created_at,
            )
            for index in range(2)
        ]
        sessions = [
            Session(
                project_id=project.id,
                space_id=work_space.id,
                title=f"Work 会话 {index:02d}",
                status="paused",
                current_focus={"kind": "space", "space_id": work_space.id},
                summary="PRIVATE_SESSION_SUMMARY",
                created_at=created_at,
                updated_at=created_at,
            )
            for index in range(14)
        ]
        learning_session = Session(
            project_id=project.id,
            space_id=learning_space.id,
            title="Python Tutor 历史",
            status="paused",
            current_focus={"kind": "node", "space_id": learning_space.id},
            created_at=created_at,
            updated_at=created_at,
        )
        mixed_session = Session(
            project_id=project.id,
            space_id=mixed_space.id,
            title="混合 Space 会话",
            status="paused",
            current_focus={"kind": "space", "space_id": mixed_space.id},
            created_at=created_at,
            updated_at=created_at,
        )
        hidden_session = Session(
            project_id=project.id,
            space_id=work_space.id,
            title="REDACTED_SESSION_TITLE",
            status="paused",
            current_focus={"kind": "space", "space_id": work_space.id},
            created_at=created_at,
            updated_at=created_at,
        )
        archived_session = Session(
            project_id=project.id,
            space_id=work_space.id,
            title="已归档会话",
            status="paused",
            current_focus={"kind": "space", "space_id": work_space.id},
            created_at=created_at,
            updated_at=created_at,
        )
        task = Task(
            workspace_id=workspace.id,
            project_id=None,
            space_id=None,
            proposal_id=None,
            session_id=None,
            creation_kind="manual",
            origin="work",
            title="独立 Work 任务",
            instructions="SECRET_TASK_BODY",
            acceptance_criteria="",
            status="planned",
            created_at=created_at,
            updated_at=created_at,
        )
        runs = [
            ExecutionRun(
                project_id=project.id,
                kind="coding",
                status="succeeded",
                input_data={"secret": "SECRET_RUN_INPUT"},
                result={"text": "SECRET_RUN_RESULT"},
                created_at=created_at,
                updated_at=created_at,
            )
            for _ in range(102)
        ]
        artifact = Artifact(
            project_id=project.id,
            origin_space_id=work_space.id,
            session_id=None,
            task_id=None,
            source_run_id=None,
            creator_kind="user",
            kind="note",
            title="验收成果",
            status="accepted",
            visibility="project",
            created_at=created_at,
            updated_at=created_at,
        )
        run_only_artifact = Artifact(
            project_id=project.id,
            origin_space_id=work_space.id,
            session_id=None,
            task_id=None,
            source_run_id=None,
            creator_kind="agent",
            kind="note",
            title="不可见运行成果",
            status="draft",
            visibility="run_only",
            created_at=created_at,
            updated_at=created_at,
        )

        foreign_workspace = Workspace(owner_user_id=workspace.owner_user_id, name="其他工作区")
        db.add(foreign_workspace)
        await db.flush()
        foreign_project = Project(workspace_id=foreign_workspace.id, title="不可见项目")
        db.add(foreign_project)
        await db.flush()
        foreign_run = ExecutionRun(
            project_id=foreign_project.id,
            kind="coding",
            status="succeeded",
            input_data={},
            result={},
            created_at=created_at,
            updated_at=created_at,
        )

        db.add_all([*graphs, *sessions, learning_session, mixed_session, hidden_session, archived_session, task, *runs, artifact, run_only_artifact, foreign_run])
        await db.flush()
        db.add_all(
            [
                ContentLifecycle(
                    kind="session",
                    content_id=hidden_session.id,
                    state="redacted",
                    dependency_digest="0" * 64,
                ),
                ContentLifecycle(
                    kind="session",
                    content_id=archived_session.id,
                    state="archived",
                    dependency_digest="1" * 64,
                ),
            ]
        )
        await db.commit()
        return {
            "workspace_id": workspace.id,
            "project_id": project.id,
            "learning_space_id": learning_space.id,
            "work_space_id": work_space.id,
            "mixed_space_id": mixed_space.id,
            "learning_graph_ids": [item.id for item in graphs],
            "session_ids": [item.id for item in sessions],
            "learning_session_id": learning_session.id,
            "mixed_session_id": mixed_session.id,
            "hidden_session_id": hidden_session.id,
            "archived_session_id": archived_session.id,
            "task_id": task.id,
            "artifact_id": artifact.id,
            "run_only_artifact_id": run_only_artifact.id,
            "run_ids": [item.id for item in runs],
            "foreign_run_id": foreign_run.id,
            "foreign_project_id": foreign_project.id,
        }


async def get_all_pages(client, params):
    items = []
    cursor = None
    while True:
        query = {**params, "limit": 100}
        if cursor:
            query["cursor"] = cursor
        response = await client.get("/history", params=query)
        assert response.status_code == 200, response.text
        payload = json_body(response)
        items.extend(payload["items"])
        cursor = payload["next_cursor"]
        if not cursor:
            return items


def json_body(response):
    assert response.headers.get("content-type", "").startswith("application/json"), response.text
    return response.json()


async def test_history_returns_real_records_and_keyset_pages_over_old_caps(history_app):
    _app, client = history_app
    ids = await seed_history(_app)

    first = await client.get("/history", params={"type": "run", "limit": 100})
    assert first.status_code == 200, first.text
    first_payload = json_body(first)
    assert len(first_payload["items"]) == 100
    assert first_payload["next_cursor"]
    second = await client.get(
        "/history",
        params={"type": "run", "limit": 100, "cursor": first_payload["next_cursor"]},
    )
    assert second.status_code == 200, second.text
    runs = first_payload["items"] + json_body(second)["items"]
    assert len(runs) == 102
    assert {item["id"] for item in runs} == set(ids["run_ids"])
    assert all(item["type"] == "run" and "SECRET_RUN_" not in str(item) for item in runs)
    assert all(item["title"] and item["id"] not in item["title"] for item in runs)

    sessions = await get_all_pages(client, {"type": "session"})
    assert len(sessions) == 18  # F3 retains redacted metadata; bodies remain closed.
    assert len({item["id"] for item in sessions}) == len(sessions)
    assert ids["hidden_session_id"] in {item["id"] for item in sessions}
    assert ids["archived_session_id"] in {item["id"] for item in sessions}
    archived = next(item for item in sessions if item["id"] == ids["archived_session_id"])
    assert archived["can_continue"] is False
    assert "PRIVATE_SESSION_SUMMARY" not in str(sessions)

    learning = await get_all_pages(client, {"type": "learning"})
    assert {item["id"] for item in learning} == set(ids["learning_graph_ids"] + [ids["learning_session_id"]])
    work = await get_all_pages(client, {"type": "work"})
    assert ids["task_id"] in {item["id"] for item in work}
    assert ids["mixed_session_id"] not in {item["id"] for item in work}
    assert ids["foreign_run_id"] not in {item["id"] for item in await get_all_pages(client, {"type": "run"})}
    artifacts = await get_all_pages(client, {"type": "artifact"})
    assert {item["id"] for item in artifacts} == {ids["artifact_id"]}
    assert ids["run_only_artifact_id"] not in {item["id"] for item in artifacts}


async def test_history_can_authorize_proposal_runs_without_exposing_input(history_app):
    app, client = history_app
    ids = await seed_history(app)
    async with app.state.db.session() as db:
        db.add(ExecutionRun(
            project_id=ids["project_id"],
            kind="proposal",
            status="succeeded",
            input_data={"prompt": "PRIVATE_PROPOSAL_INPUT"},
            result={},
        ))
        await db.commit()

    response = await client.get("/history", params={"type": "run", "limit": 100})
    assert response.status_code == 200, response.text
    assert "PRIVATE_PROPOSAL_INPUT" not in response.text


async def test_history_search_uses_visible_metadata_only_and_details_keep_source_identity(history_app):
    app, client = history_app
    ids = await seed_history(app)

    found = await client.get("/history", params={"q": "Alpha", "limit": 100})
    assert found.status_code == 200, found.text
    assert json_body(found)["items"]
    assert all("SECRET_" not in str(item) for item in json_body(found)["items"])

    hidden_search = await client.get("/history", params={"q": "REDACTED_SESSION_TITLE"})
    assert hidden_search.status_code == 200
    assert json_body(hidden_search)["items"][0]["lifecycle_state"] == "redacted"
    body_search = await client.get("/history", params={"q": "SECRET_TASK_BODY"})
    assert body_search.status_code == 200
    assert json_body(body_search)["items"] == []

    sessions = await get_all_pages(client, {"type": "session"})
    learning_session = next(item for item in sessions if item["id"] == ids["learning_session_id"])
    work_session = next(item for item in sessions if item["id"] == ids["session_ids"][0])
    mixed_session = next(item for item in sessions if item["id"] == ids["mixed_session_id"])
    assert learning_session["detail_target"]["view"] == "learning"
    assert work_session["detail_target"]["view"] == "work"
    assert mixed_session["type"] == "session"
    assert mixed_session["detail_target"]["view"] is None
    assert mixed_session["detail_target"]["space_id"] == ids["mixed_space_id"]


async def test_history_rejects_invalid_filters_and_cursor_reuse(history_app):
    _app, client = history_app
    await seed_history(_app)

    for params in (
        {"type": "messages"},
        {"limit": 101},
        {"q": "x" * 201},
        {"sort": "random"},
    ):
        response = await client.get("/history", params=params)
        assert response.status_code == 422, (params, response.text)

    malformed = await client.get("/history", params={"cursor": "not-a-cursor"})
    assert malformed.status_code == 400
    malformed_shape = await client.get("/history", params={"cursor": "WyJub3QtYW4tb2JqZWN0Il0"})
    assert malformed_shape.status_code == 400

    first = await client.get("/history", params={"type": "run", "limit": 1})
    assert first.status_code == 200, first.text
    next_cursor = json_body(first)["next_cursor"]
    assert next_cursor
    mismatched = await client.get("/history", params={"type": "task", "cursor": next_cursor})
    assert mismatched.status_code == 400


async def test_history_read_does_not_initialize_or_write_default_identity(history_app):
    app, client = history_app
    async with app.state.db.session() as db:
        before = (
            await db.scalar(select(func.count()).select_from(Workspace)),
            await db.scalar(select(func.count()).select_from(LocalUser)),
            await db.scalar(select(func.count()).select_from(AgentDefinition)),
        )
    response = await client.get("/history")
    assert response.status_code == 200, response.text
    assert json_body(response) == {"items": [], "next_cursor": None}
    async with app.state.db.session() as db:
        after = (
            await db.scalar(select(func.count()).select_from(Workspace)),
            await db.scalar(select(func.count()).select_from(LocalUser)),
            await db.scalar(select(func.count()).select_from(AgentDefinition)),
        )
    assert after == before


async def test_settings_key_response_remains_masked(history_app):
    _app, client = history_app
    response = await client.get("/settings")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["api_key_configured"] is True
    assert payload["api_key"] != "u2-test-secret-not-real"
    assert "u2-test-secret-not-real" not in response.text


async def seed_node_history(app, focus_changes=None):
    from src.identity.service import ensure_identity

    async with app.state.db.session() as db:
        _user, workspace = await ensure_identity(db)
        project = Project(workspace_id=workspace.id, title="节点历史项目")
        db.add(project)
        await db.flush()
        space = Space(project_id=project.id, name="学习", capabilities=["learning", "work"])
        other_space = Space(project_id=project.id, name="其他学习", capabilities=["learning"])
        db.add_all([space, other_space])
        await db.flush()
        graph = LearningGraph(workspace_id=workspace.id, space_id=space.id, title="地图")
        other_graph = LearningGraph(workspace_id=workspace.id, space_id=other_space.id, title="其他地图")
        db.add_all([graph, other_graph])
        await db.flush()
        version = LearningGraphVersion(graph_id=graph.id, version=1, status="confirmed")
        newer = LearningGraphVersion(graph_id=graph.id, version=2, status="confirmed")
        foreign_version = LearningGraphVersion(graph_id=other_graph.id, version=1, status="confirmed")
        node = LearningNode(project_id=project.id, graph_id=graph.id)
        other_node = LearningNode(project_id=project.id, graph_id=other_graph.id)
        db.add_all([version, newer, foreign_version, node, other_node])
        await db.flush()
        revision = LearningNodeRevision(node_id=node.id, revision=1, competency_version=1,
                                        title="原节点", objective="学习", knowledge_points=[])
        db.add(revision)
        await db.flush()
        db.add_all([
            GraphVersionNode(graph_version_id=version.id, node_id=node.id,
                             node_revision_id=revision.id, position=0),
            GraphVersionNode(graph_version_id=newer.id, node_id=node.id,
                             node_revision_id=revision.id, position=0),
        ])
        graph.active_version_id = newer.id
        focus = {"kind": "node", "space_id": space.id, "node_id": node.id,
                 "graph_version_id": version.id, "node_revision_id": revision.id}
        if focus_changes:
            focus = focus_changes(focus, other_space, other_node, foreign_version, newer)
        theme = Session(project_id=project.id, space_id=space.id, title="原节点讨论",
                        status="paused", revision=4, current_focus=focus)
        db.add(theme)
        await db.flush()
        run = ExecutionRun(project_id=project.id, session_id=theme.id, kind="chat",
                           status="succeeded", input_data={}, result={})
        db.add(run)
        await db.commit()
        return {"project": project.id, "space": space.id, "node": node.id,
                "version": version.id, "revision": revision.id, "session": theme.id, "run": run.id, "focus": focus}


@pytest.mark.parametrize("legacy", [False, True])
async def test_history_returns_exact_node_session_target_without_writes(history_app, legacy):
    app, client = history_app

    def focus_changes(focus, *_objects):
        if legacy:
            focus["type"] = focus.pop("kind")
            focus.pop("space_id")
            focus.pop("node_revision_id")
        return focus

    ids = await seed_node_history(app, focus_changes)
    records = await get_all_pages(client, {"type": "all"})
    theme = next(item for item in records if item["id"] == ids["session"])
    target = theme["detail_target"]
    assert target == {
        "view": "learning", "project_id": ids["project"], "space_id": ids["space"],
        "session_id": ids["session"], "item_id": None, "tab": "map",
        "node_id": ids["node"], "graph_version_id": ids["version"],
        "node_revision_id": ids["revision"],
    }
    assert theme["can_continue"] is True
    assert theme["type"] == "learning_session"
    run = next(item for item in records if item["id"] == ids["run"])
    assert run["detail_target"]["source"] == target
    async with app.state.db.session() as db:
        stored = await db.get(Session, ids["session"])
        assert (stored.current_focus, stored.status, stored.revision) == (ids["focus"], "paused", 4)


@pytest.mark.parametrize("damage", [
    "space", "node", "version", "draft", "membership", "missing", "revision", "unavailable", "malformed",
])
async def test_history_does_not_bind_invalid_node_focus_to_another_target(history_app, damage):
    app, client = history_app

    def focus_changes(focus, other_space, other_node, foreign_version, newer):
        if damage == "space":
            focus["space_id"] = other_space.id
        elif damage == "node":
            focus["node_id"] = other_node.id
        elif damage == "version":
            focus["graph_version_id"] = foreign_version.id
        elif damage == "draft":
            newer.status = "draft"
            focus["graph_version_id"] = newer.id
        elif damage == "membership":
            other_node.graph_id = newer.graph_id
            focus["node_id"] = other_node.id
        elif damage == "missing":
            focus.pop("graph_version_id")
        elif damage == "revision":
            focus["node_revision_id"] = "missing-revision"
        elif damage == "unavailable":
            focus["context_unavailable"] = True
        elif damage == "malformed":
            focus["node_id"] = ["untrusted"]
        return focus

    ids = await seed_node_history(app, focus_changes)
    records = await get_all_pages(client, {"type": "session"})
    target = next(item for item in records if item["id"] == ids["session"])["detail_target"]
    assert target["session_id"] == ids["session"]
    assert target["space_id"] == ids["space"]
    assert target["tab"] == "session"
    assert not target.get("node_id")
    assert not target.get("graph_version_id")



async def test_f3_history_retains_redacted_metadata_without_body_or_navigation(history_app):
    app, client = history_app
    ids = await seed_history(app)
    response = await client.get("/history", params={"type": "session", "limit": 100})
    assert response.status_code == 200
    hidden = next((item for item in response.json()["items"] if item["id"] == ids["hidden_session_id"]), None)
    assert hidden is not None
    assert hidden["lifecycle_state"] == "redacted"
    assert hidden["lifecycle_revision"] == 1
    assert hidden["session_revision"] == 1
    assert hidden["session_status"] == "paused"
    assert hidden["detail_target"]["view"] is None
    assert hidden["can_continue"] is False
    assert "PRIVATE_SESSION_SUMMARY" not in response.text
    assert (await client.get(f"/sessions/{hidden['id']}")).status_code == 410

async def test_history_filters_project_and_space_before_keyset_pagination(history_app):
    _app, client = history_app
    ids = await seed_history(_app)

    work_space_items = await get_all_pages(client, {
        "type": "session",
        "project_id": ids["project_id"],
        "space_id": ids["work_space_id"],
    })
    assert work_space_items
    assert all(item["origin"]["project_id"] == ids["project_id"] for item in work_space_items)
    assert all(item["origin"]["space_id"] == ids["work_space_id"] for item in work_space_items)
    assert ids["learning_session_id"] not in {item["id"] for item in work_space_items}
    assert ids["mixed_session_id"] not in {item["id"] for item in work_space_items}

    learning_items = await get_all_pages(client, {
        "type": "session",
        "project_id": ids["project_id"],
        "space_id": ids["learning_space_id"],
    })
    assert [item["id"] for item in learning_items] == [ids["learning_session_id"]]

    first = await client.get("/history", params={
        "type": "session",
        "project_id": ids["project_id"],
        "space_id": ids["work_space_id"],
        "limit": 3,
    })
    assert first.status_code == 200, first.text
    first_payload = json_body(first)
    assert first_payload["next_cursor"]
    reused = await client.get("/history", params={
        "type": "session",
        "project_id": ids["project_id"],
        "space_id": ids["learning_space_id"],
        "limit": 3,
        "cursor": first_payload["next_cursor"],
    })
    assert reused.status_code == 400
    assert "INPUT_INVALID" in reused.text

    foreign = await client.get("/history", params={"project_id": ids["foreign_project_id"]})
    assert foreign.status_code == 404
    missing = await client.get("/history", params={"space_id": ids["work_space_id"]})
    assert missing.status_code == 422
