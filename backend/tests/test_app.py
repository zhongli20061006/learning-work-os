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


async def test_static_module_worker_has_javascript_mime_even_with_windows_registry(tmp_path, monkeypatch):
    import mimetypes

    from fastapi import FastAPI

    from src.main import SPAFiles

    worker = b"export const worker = true;"
    (tmp_path / "pdf.worker.mjs").write_bytes(worker)
    original_guess = mimetypes.guess_type
    monkeypatch.setattr(mimetypes, "guess_type", lambda path, *args, **kwargs:
                        ("text/plain", None) if str(path).endswith(".mjs")
                        else original_guess(path, *args, **kwargs))
    app = FastAPI()
    app.mount("/", SPAFiles(directory=tmp_path, html=True))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
        for method, headers, status in (("GET", {}, 200), ("HEAD", {}, 200),
                                        ("GET", {"Range": "bytes=0-5"}, 206)):
            response = await client.request(method, "/pdf.worker.mjs", headers=headers)
            assert response.status_code == status
            assert response.headers["content-type"].startswith("text/javascript")
            assert response.headers["cache-control"] == "no-cache"
        assert (await client.get("/missing.worker.mjs")).status_code == 404
