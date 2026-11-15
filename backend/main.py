from __future__ import annotations

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.auth import _clear_session_cookie, get_session, router as auth_router
from backend.agents import router as agents_router
from backend.containers import cleanup_leftover_probe_containers, verify_docker
from backend.chat import router as chat_router
from backend.workspace import router as workspace_router
from backend.jobs import router as jobs_router
from backend.mcp import router as mcp_router
from backend.containers import restart_failed_turn_containers, reconcile_agent_runtime_configs
from backend.database import initialize_database, transaction
from backend.events import EventHub
from backend.settings import Settings
from backend.scheduler import recover_interrupted_runs, start_scheduler, stop_scheduler
from backend.turns import reconcile_chat_state, start_queued_chat_turns
from backend.idle import start_idle_shutdown, stop_idle_shutdown


LOGGER = logging.getLogger("personal_assistant")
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

        # Upload routes enforce their own cap after authenticating ownership.
        if scope.get("method") == "PUT" and scope.get("path", "").endswith("/workspace/file"):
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
    app = FastAPI(title="Personal Assistant Platform", docs_url=None, redoc_url=None)
    app.state.settings = settings or Settings.from_env()
    app.state.events = EventHub(app.state.settings.sse_client_queue_size)
    app.state.queue_tasks = {}
    app.add_middleware(JsonBodyLimitMiddleware, max_bytes=app.state.settings.max_json_body_bytes)
    app.add_middleware(ApiNoStoreMiddleware)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        if isinstance(exc.detail, str):
            body = {"error": exc.detail}
        else:
            body = {"error": "Invalid request."}
        response = JSONResponse(body, status_code=exc.status_code, headers=exc.headers)
        if getattr(request.state, "clear_session_cookie", False):
            _clear_session_cookie(response, app.state.settings)
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError):
        return JSONResponse({"error": "Invalid request data."}, status_code=400)

    @app.exception_handler(Exception)
    async def unexpected_error(_request: Request, exc: Exception):
        LOGGER.exception("Unhandled browser request failure", exc_info=exc)
        return JSONResponse(
            {"error": "The operation could not be completed."}, status_code=500
        )

    @app.on_event("startup")
    async def startup() -> None:
        app.state.settings.validate()
        initialize_database(app.state.settings.database_path)
        cleanup_leftover_probe_containers(app.state.settings)
        verify_docker(app.state.settings)
        affected_agent_ids = reconcile_chat_state(app.state.settings)
        affected_agent_ids.extend(recover_interrupted_runs(app.state.settings))
        # Include durable flags left by a previous startup that failed recovery.
        with transaction(app.state.settings.database_path) as db:
            affected_agent_ids.extend(row[0] for row in db.execute("SELECT id FROM agents WHERE restart_required = 1"))
        affected_agent_ids = sorted(set(affected_agent_ids))
        await restart_failed_turn_containers(affected_agent_ids, app.state.settings)
        if affected_agent_ids:
            placeholders = ",".join("?" for _ in affected_agent_ids)
            with transaction(app.state.settings.database_path) as db:
                db.execute(
                    f"UPDATE agents SET restart_required = 0 WHERE id IN ({placeholders})",
                    affected_agent_ids,
                )
        await reconcile_agent_runtime_configs(app.state.settings)
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=20))
        await start_queued_chat_turns(app)
        start_scheduler(app)
        start_idle_shutdown(app)

    @app.on_event("shutdown")
    async def shutdown() -> None:
        await stop_idle_shutdown(app)
        await stop_scheduler(app)

    @app.get("/api/session")
    async def current_session(request: Request, response: Response):
        return await get_session(request, response)

    app.include_router(auth_router)
    app.include_router(agents_router)
    app.include_router(chat_router)
    app.include_router(workspace_router)
    app.include_router(jobs_router)
    app.include_router(mcp_router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/")
    async def serve_app_shell():
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()
