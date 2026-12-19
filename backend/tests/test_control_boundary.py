import pytest
from httpx import ASGITransport, AsyncClient

from src.config import Settings
from src.main import create_app


@pytest.mark.parametrize("headers", [{}, {"Origin": "http://127.0.0.1:8000"}, {"Authorization": "Bearer run-token"}])
async def test_task_network_cannot_access_control_api(tmp_path, headers):
    app = create_app(Settings(data_dir=tmp_path))
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1:8000", headers=headers) as client:
            for method, path in (
                ("GET", "/api/v1/projects"),
                ("GET", "/api/v1/settings"),
                ("GET", "/api/v1/runs/unknown/events"),
                ("POST", "/api/v1/projects/unknown/materials/import"),
                ("POST", "/api/v1/runs/unknown/accept"),
            ):
                response = await client.request(method, path, json={} if method == "POST" else None)
                assert response.status_code == 401, (path, response.status_code)
            health = await client.get("/api/v1/health")
            assert health.status_code == 200
            gateway = await client.post("/api/v1/gateway/responses", json={})
            assert gateway.status_code == 401


async def test_browser_capability_persists_without_public_bootstrap(tmp_path):
    configuration = Settings(data_dir=tmp_path)
    previous = None
    for _ in range(2):
        app = create_app(configuration)
        async with app.router.lifespan_context(app):
            token = app.state.control_capability
            assert len(token) >= 40
            if previous:
                assert token == previous
            previous = token
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1:8000") as client:
                home = await client.get("/")
                assert token not in home.text and token not in str(home.headers)
                assert (await client.get("/api/v1/projects", headers={"X-Learning-OS-Control": token})).status_code == 200
                assert (await client.get("/api/v1/projects", headers={"X-Learning-OS-Control": "incorrect"})).status_code == 401


async def test_active_run_gateway_credential_is_not_browser_authority(tmp_path, monkeypatch):
    from src.identity.service import ensure_identity
    from src.model_gateway.service import Gateway, issue_run_credential
    from src.models import ExecutionRun, Project

    app = create_app(Settings(data_dir=tmp_path))
    async with app.router.lifespan_context(app):
        async with app.state.db.session() as session:
            _user, workspace = await ensure_identity(session)
            project = Project(workspace_id=workspace.id, title="Scoped gateway", goal="Credential boundary")
            session.add(project)
            await session.flush()
            run = ExecutionRun(project_id=project.id, kind="coding", status="running")
            session.add(run)
            await session.commit()
            run_id = run.id
        token = await issue_run_credential(app.state.db, run_id)

        async def respond(_self, identifier, purpose, payload, **_kwargs):
            assert identifier == run_id and purpose == "coding"
            return {"status": "completed", "output_text": "Scoped result"}

        monkeypatch.setattr(Gateway, "respond", respond)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1:8000", headers={"Authorization": "Bearer " + token}) as client:
            for path in ("/api/v1/projects", "/api/v1/runs/unknown/accept"):
                response = await client.request("POST" if path.endswith("accept") else "GET", path)
                assert response.status_code == 401
            assert (await client.post("/api/v1/gateway/responses", json={"input": "bounded"})).status_code == 200
            response = await client.post("/api/v1/gateway/responses", json={}, headers={"Authorization": "Bearer " + app.state.control_capability})
            assert response.status_code == 401
