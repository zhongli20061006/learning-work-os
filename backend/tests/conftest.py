"""Shared isolated FastAPI/AsyncClient fixture for the material and reader suites."""

import importlib
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from src.database import Database
from src.dependencies import get_session
from src.errors import AppError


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
        client.b2_app = app
        client.b2_data_dir = tmp_path / "data"
        client.b2_database_path = tmp_path / "b2.db"
        yield client
    await db.close()
