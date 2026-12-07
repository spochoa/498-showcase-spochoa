from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from backend.accounts import router as accounts_router
from backend.auth import _clear_session_cookie, authorize_dependency, get_session, router as auth_router, run_password_work
from backend.club_events import router as events_router
from backend.database import initialize_database
from backend.drafts import router as drafts_router
from backend.tasks import router as tasks_router
from backend.meetings import initialize_president, router as meetings_router
from backend.settings import Settings

LOGGER = logging.getLogger("club_hub")
STATIC_DIR = Path(__file__).resolve().parent / "static"


class JsonBodyLimitMiddleware:
    def __init__(self, app, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope.get("path", "").startswith("/api/"):
            await self.app(scope, receive, send)
            return
        if scope.get("method") in {"GET", "HEAD", "OPTIONS"}:
            await self.app(scope, receive, send)
            return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > self.max_bytes:
                response = JSONResponse(
                    {"error": "Request is too large."}, status_code=413,
                    headers={"Cache-Control": "no-store"},
                )
                await response(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        sent = False

        async def replay_receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return {"type": "http.disconnect"}

        await self.app(scope, replay_receive, send)


class ApiNoStoreMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope.get("path", "").startswith("/api/"):
            await self.app(scope, receive, send)
            return

        async def send_no_store(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                if not any(name.lower() == b"cache-control" for name, _ in headers):
                    headers.append((b"cache-control", b"no-store"))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_no_store)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def startup(app):
        settings.validate()
        await run_password_work(initialize_database, settings.database_path, settings.join_code)
        await run_password_work(initialize_president, settings.database_path)
        yield

    app = FastAPI(
        title="Club Hub", docs_url=None, redoc_url=None, openapi_url=None,
        redirect_slashes=False, lifespan=startup, dependencies=[Depends(authorize_dependency)],
    )
    app.state.settings = settings
    app.add_middleware(JsonBodyLimitMiddleware, max_bytes=settings.max_json_body_bytes)
    app.add_middleware(ApiNoStoreMiddleware)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        if isinstance(exc.detail, str):
            body = {"error": exc.detail}
        elif exc.status_code == 409 and isinstance(exc.detail, dict) and exc.detail.get("code") in {"stale_version", "confirmation_required"}:
            body = {key: value for key, value in exc.detail.items()
                    if key in {"error", "code", "current_version", "current_versions"}}
        else:
            body = {"error": "Invalid request."}
        response = JSONResponse(body, status_code=exc.status_code, headers=exc.headers)
        if getattr(request.state, "clear_session_cookie", False):
            _clear_session_cookie(response, settings)
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, _exc):
        return JSONResponse({"error": "Invalid request data."}, status_code=400)

    @app.exception_handler(Exception)
    async def unexpected_error(_request, exc):
        LOGGER.error("Request failed (%s)", type(exc).__name__)
        return JSONResponse({"error": "The operation could not be completed."}, status_code=500)

    @app.get("/api/session")
    async def current_session(request: Request, response: Response):
        return await get_session(request, response)

    app.include_router(auth_router)
    app.include_router(accounts_router)
    app.include_router(events_router)
    app.include_router(tasks_router)
    app.include_router(drafts_router)
    app.include_router(meetings_router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/")
    async def serve_app_shell():
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()
