from __future__ import annotations

import asyncio
import logging
import sqlite3
import threading
import uuid

from fastapi import APIRouter, HTTPException, Request

from backend.auth import json_object, require_same_origin, require_user
from backend.codex import ModelProbeError, test_model
from backend.containers import (
    ContainerCapacityError,
    DockerOperationError,
    cleanup_probe_runtime,
    create_agent_volumes,
    create_probe_runtime,
    remove_agent_volumes,
)
from backend.database import connect, transaction, utc_timestamp
from backend.settings import Settings


LOGGER = logging.getLogger("personal_assistant.agents")
router = APIRouter(prefix="/api/agents")
VALID_MODELS = {"gpt-6.1-sol", "gpt-6-luna"}
_user_lock_guard = threading.Lock()
_user_creation_locks: dict[str, asyncio.Lock] = {}


def _user_creation_lock(user_id: str) -> asyncio.Lock:
    with _user_lock_guard:
        return _user_creation_locks.setdefault(user_id, asyncio.Lock())


def _settings(request: Request) -> Settings:
    return request.app.state.settings


@router.get("")
async def list_agents_route(request: Request):
    user = require_user(request)
    settings = _settings(request)
    connection = connect(settings.database_path)
    try:
        rows = connection.execute(
            "SELECT id, name, model, container_state FROM agents "
            "WHERE user_id = ? ORDER BY created_at, id",
            (user["id"],),
        ).fetchall()
    finally:
        connection.close()
    return {"agents": [dict(row) for row in rows]}


@router.post("", status_code=201)
async def create_agent_route(request: Request):
    require_same_origin(request)
    user = require_user(request)
    settings = _settings(request)
    payload = await json_object(request)
    name = payload.get("name")
    model = payload.get("model")
    if not isinstance(name, str) or not name.strip():
        raise HTTPException(status_code=400, detail="Enter an agent name.")
    name = name.strip()
    if len(name) > settings.max_agent_name_chars:
        raise HTTPException(status_code=413, detail="Request is too large.")
    if model not in VALID_MODELS:
        raise HTTPException(status_code=400, detail="Choose a supported model.")

    async with _user_creation_lock(user["id"]):
        connection = connect(settings.database_path)
        try:
            count = connection.execute(
                "SELECT COUNT(*) FROM agents WHERE user_id = ?", (user["id"],)
            ).fetchone()[0]
        finally:
            connection.close()
        if count >= settings.max_agents_per_user:
            raise HTTPException(status_code=409, detail="You can create at most 5 agents.")

        agent_id = str(uuid.uuid4())
        probe = None
        try:
            probe = await create_probe_runtime(settings, agent_id)
        except ContainerCapacityError as exc:
            raise HTTPException(
                status_code=503,
                detail="The platform is at its running-container limit. Try again later.",
            ) from exc
        except DockerOperationError as exc:
            LOGGER.exception("Could not start onboarding container")
            raise HTTPException(status_code=503, detail="The container could not start.") from exc

        try:
            try:
                probe_succeeded = await test_model(
                    probe[0], model, settings.onboarding_probe_timeout_seconds
                )
            except ModelProbeError as exc:
                raise HTTPException(
                    status_code=502, detail="The model is not working right now."
                ) from exc
            if not probe_succeeded:
                raise HTTPException(status_code=502, detail="The model is not working right now.")
        finally:
            await cleanup_probe_runtime(settings, *probe)

        workspace_volume = codex_home_volume = None
        try:
            workspace_volume, codex_home_volume = await create_agent_volumes(agent_id, settings)
            with transaction(settings.database_path) as db:
                db.execute(
                    "INSERT INTO agents "
                    "(id, user_id, name, model, workspace_volume, codex_home_volume, "
                    "container_state, last_activity_at, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, 'stopped', strftime('%s','now'), ?)",
                    (
                        agent_id,
                        user["id"],
                        name,
                        model,
                        workspace_volume,
                        codex_home_volume,
                        utc_timestamp(),
                    ),
                )
        except Exception as exc:
            LOGGER.exception("Could not save the probed agent")
            if workspace_volume and codex_home_volume:
                try:
                    await remove_agent_volumes(workspace_volume, codex_home_volume, settings)
                except Exception:
                    LOGGER.exception("Could not remove partial agent volumes")
            raise HTTPException(
                status_code=500, detail="The agent could not be saved. Please try again."
            ) from exc

    return {
        "agent": {
            "id": agent_id,
            "name": name,
            "model": model,
            "container_state": "stopped",
        }
    }
