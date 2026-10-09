import asyncio

import pytest
from httpx import ASGITransport, AsyncClient


def test_app_health_and_reject_cross_site_writes(tmp_path):
    try:
        from src.config import Settings
        from src.main import create_app
    except ModuleNotFoundError:
        pytest.fail("Local API application is not implemented")

    async def scenario():
        app = create_app(Settings(data_dir=tmp_path))
        async with app.router.lifespan_context(app):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1:8000") as client:
                assert (await client.get("/api/v1/health")).json()["status"] == "ok"
                rejected = await client.post("/api/v1/projects", json={"title": "恶意创建", "goal": ""}, headers={"Origin": "https://outside.example"})
                assert rejected.status_code == 403

    asyncio.run(scenario())
