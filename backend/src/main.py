from contextlib import asynccontextmanager
from secrets import compare_digest
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from src.config import ROOT, Settings, settings
from src.control_access import CONTROL_HEADER, control_capability
from src.database import Database, migrate_database
from src.errors import AppError
from src.runtime.lifecycle import signalled
from src.security import redact_text


class SPAFiles(StaticFiles):
    async def get_response(self, path, scope):
        from starlette.exceptions import HTTPException

        try:
            response = await super().get_response(path, scope)
            # Windows MIME registry entries may map .mjs to text/plain. Module
            # workers require JavaScript MIME, regardless of host associations.
            if path.lower().endswith(".mjs"):
                if response.status_code == 200:
                    response.headers["content-type"] = "text/javascript; charset=utf-8"
                response.headers["cache-control"] = "no-cache"
            return response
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
        app.state.control_capability = await run_in_threadpool(control_capability, configuration.data_dir)
        app.state.db = database or Database(configuration.database_url)
        app.state.database = app.state.db
        try:
            await run_in_threadpool(migrate_database, app.state.db.url)
            yield
        finally:
            if database is None:
                await app.state.db.close()

    app = FastAPI(title="Learning OS", version="0.3.0", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "::1", "testserver"])

    @app.middleware("http")
    async def local_browser_boundary(request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api/"):
            return await call_next(request)
        origin = request.headers.get("origin")
        cross_site = request.headers.get("sec-fetch-site") == "cross-site"
        if origin:
            parsed = urlparse(origin)
            allowed = parsed.scheme in {"http", "https"} and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
            if not allowed:
                return JSONResponse({"error": {"code": "ORIGIN_REJECTED", "message": "仅接受本机页面请求"}}, status_code=403)
        if cross_site:
            return JSONResponse({"error": {"code": "ORIGIN_REJECTED", "message": "不接受跨站请求"}}, status_code=403)
        if path not in {"/api/v1/health", "/api/v1/gateway/responses"}:
            provided = request.headers.get(CONTROL_HEADER, "")
            expected = request.app.state.control_capability
            if not provided or not compare_digest(provided.encode("utf-8"), expected.encode("ascii")):
                return JSONResponse(
                    {"error": {"code": "CONTROL_AUTH_REQUIRED", "message": "请通过本机启动入口打开 Learning OS。"}},
                    status_code=401,
                )
        if (request.method not in {"GET", "HEAD", "OPTIONS"}
                and path != "/api/v1/runtime/shutdown" and signalled(request.app.state.settings)):
            return JSONResponse({"error": {"code": "APPLICATION_STOPPING", "message": "Learning OS 正在退出，请稍后重新启动。"}}, status_code=503)
        return await call_next(request)

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        return JSONResponse({"error": {"code": exc.code, "message": redact_text(exc.message)}}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        details = [{"field": ".".join(map(str, error["loc"])), "message": redact_text(error["msg"])} for error in exc.errors()]
        return JSONResponse({"error": {"code": "VALIDATION_ERROR", "message": "输入不符合要求", "details": details}}, status_code=422)

    @app.get("/api/v1/health", tags=["system"])
    async def health():
        return {"status": "ok", "version": "0.3.0"}

    from src.content_sharing import router as content_sharing_router
    from src.history.router import router as history_router
    from src.identity.router import router as identity_router
    from src.learning.router import router as learning_router
    from src.materials.b2_router import router as materials_b2_router
    from src.materials.page_images import router as page_images_router
    from src.materials.router import router as materials_router
    from src.memory.router import router as memory_router
    from src.model_gateway.router import router as gateway_router
    from src.navigator.router import router as navigator_router
    from src.practices.router import router as practices_router
    from src.projects.router import router as projects_router
    from src.runtime.router import router as runtime_router
    from src.sessions.router import router as sessions_router
    from src.spaces.router import router as spaces_router
    from src.work.router import router as work_router

    for router in (identity_router, history_router, projects_router, spaces_router, sessions_router, learning_router,
                   practices_router, materials_router, materials_b2_router, page_images_router, memory_router,
                   work_router, navigator_router, runtime_router, gateway_router, content_sharing_router):
        app.include_router(router, prefix="/api/v1")

    web_dist = ROOT / "web" / "dist"
    if web_dist.is_dir():
        app.mount("/", SPAFiles(directory=web_dist, html=True), name="web")
    return app


app = create_app()
