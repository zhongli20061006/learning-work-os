from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from src.config import ROOT, Settings, settings
from src.database import Database
from src.errors import AppError


def migrate_database(url: str):
    from alembic import command
    from alembic.config import Config

    config = Config(str(ROOT / "backend" / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(config, "head")


class SPAFiles(StaticFiles):
    async def get_response(self, path, scope):
        from starlette.exceptions import HTTPException

        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404 or path.startswith("api/") or "." in path.rsplit("/", 1)[-1]:
                raise
            return await super().get_response("index.html", scope)


def create_app(configuration: Settings | None = None, database: Database | None = None):
    configuration = configuration or settings

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await run_in_threadpool(configuration.data_dir.mkdir, parents=True, exist_ok=True)
        app.state.settings = configuration
        app.state.db = database or Database(configuration.database_url)
        app.state.database = app.state.db
        try:
            await run_in_threadpool(migrate_database, app.state.db.url)
            yield
        finally:
            if database is None:
                await app.state.db.close()

    app = FastAPI(title="Learning OS", version="0.2.0", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "::1", "testserver"])

    @app.middleware("http")
    async def local_browser_boundary(request: Request, call_next):
        origin = request.headers.get("origin")
        cross_site = request.headers.get("sec-fetch-site") == "cross-site"
        if origin:
            parsed = urlparse(origin)
            allowed = parsed.scheme in {"http", "https"} and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
            if not allowed:
                return JSONResponse({"error": {"code": "ORIGIN_REJECTED", "message": "仅接受本机页面请求"}}, status_code=403)
        if cross_site:
            return JSONResponse({"error": {"code": "ORIGIN_REJECTED", "message": "不接受跨站请求"}}, status_code=403)
        return await call_next(request)

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        details = [{"field": ".".join(map(str, error["loc"])), "message": error["msg"]} for error in exc.errors()]
        return JSONResponse({"error": {"code": "VALIDATION_ERROR", "message": "输入不符合要求", "details": details}}, status_code=422)

    @app.get("/api/v1/health", tags=["system"])
    async def health():
        return {"status": "ok", "version": "0.2.0"}

    from src.learning.router import router as learning_router
    from src.materials.router import router as materials_router
    from src.memory.router import router as memory_router
    from src.model_gateway.router import router as gateway_router
    from src.projects.router import router as projects_router
    from src.runtime.router import router as runtime_router
    from src.work.router import router as work_router

    for router in (projects_router, memory_router, learning_router, materials_router, work_router, runtime_router, gateway_router):
        app.include_router(router, prefix="/api/v1")

    web_dist = ROOT / "web" / "dist"
    if web_dist.is_dir():
        app.mount("/", SPAFiles(directory=web_dist, html=True), name="web")
    return app


app = create_app()
