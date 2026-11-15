from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from backend.auth import json_object, require_same_origin, require_user
from backend.codex import messages_from_thread, read_chat_thread
from backend.containers import (
    ContainerCapacityError,
    DockerOperationError,
    ensure_agent_container,
)
from backend.database import connect, transaction
from backend.events import TurnEvent, encode_sse
from backend.ownership import require_owned_agent
from backend.settings import Settings
from backend.turns import (
    enqueue_chat_message,
    get_turn_for_agent,
    read_active_chat_thread,
    start_chat_queue,
    stop_chat_turn,
)


LOGGER = logging.getLogger("personal_assistant.chat")
router = APIRouter(prefix="/api/agents/{agent_id}/chat")


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _turn_rows(settings: Settings, agent_id: str) -> list[dict]:
    connection = connect(settings.database_path)
    try:
        rows = connection.execute(
            "SELECT id, status, summary_message FROM chat_turns "
            "WHERE agent_id = ? ORDER BY queue_position",
            (agent_id,),
        ).fetchall()
    finally:
        connection.close()
    return [dict(row) for row in rows]


async def get_chat_snapshot(app, user_id: str, agent_id: str) -> dict:
    settings = app.state.settings
    agent = require_owned_agent(settings, user_id, agent_id)
    history = None
    if agent["chat_thread_id"]:
        try:
            history = await read_active_chat_thread(settings, agent_id)
        except Exception as exc:
            LOGGER.error("Active chat thread read failed (%s)", type(exc).__name__)
            raise HTTPException(
                status_code=503, detail="The saved conversation could not be loaded."
            ) from exc
        if history is None:
            connection = connect(settings.database_path)
            try:
                starting = connection.execute(
                    "SELECT 1 FROM chat_turns WHERE agent_id = ? AND status = 'starting' LIMIT 1",
                    (agent_id,),
                ).fetchone()
            finally:
                connection.close()
            if not starting:
                try:
                    await ensure_agent_container(
                        agent_id,
                        agent["workspace_volume"],
                        agent["codex_home_volume"],
                        settings,
                    )
                    with transaction(settings.database_path) as db:
                        db.execute(
                            "UPDATE agents SET container_state = 'running' WHERE id = ?",
                            (agent_id,),
                        )
                    history = await read_chat_thread(
                        f"agent-{agent_id}", agent["model"], agent["chat_thread_id"]
                    )
                except ContainerCapacityError as exc:
                    raise HTTPException(
                        status_code=503,
                        detail="The platform is at its running-container limit. Try again later.",
                    ) from exc
                except DockerOperationError as exc:
                    raise HTTPException(
                        status_code=503, detail="The container could not start."
                    ) from exc
                except Exception as exc:
                    LOGGER.error("Saved chat thread read failed (%s)", type(exc).__name__)
                    raise HTTPException(
                        status_code=503,
                        detail="The saved conversation could not be loaded.",
                    ) from exc
    messages = messages_from_thread(history) if history is not None else []
    turns = _turn_rows(settings, agent_id)
    active_turn = next(
        (turn["id"] for turn in turns if turn["status"] in {"starting", "running"}),
        None,
    )
    queued_turns = [turn["id"] for turn in turns if turn["status"] == "queued"]
    return {
        "thread_id": agent["chat_thread_id"],
        "container_state": agent["container_state"],
        "messages": messages,
        "turns": turns,
        "active_turn_id": active_turn,
        "queued_turn_ids": queued_turns,
    }


@router.get("")
async def get_chat_route(request: Request, agent_id: str):
    user = require_user(request)
    return await get_chat_snapshot(request.app, user["id"], agent_id)


@router.post("/turns", status_code=202)
async def post_message(request: Request, agent_id: str):
    require_same_origin(request)
    user = require_user(request)
    settings = _settings(request)
    require_owned_agent(settings, user["id"], agent_id)
    payload = await json_object(request)
    message = payload.get("message")
    if not isinstance(message, str):
        raise HTTPException(status_code=400, detail="Enter a message.")
    turn_id, status = enqueue_chat_message(settings, agent_id, message)
    await request.app.state.events.publish(
        agent_id, turn_id, "status", {"turn_id": turn_id, "status": status}
    )
    await start_chat_queue(request.app, agent_id)
    return {"turn_id": turn_id, "status": status}


@router.get("/turns/{turn_id}/events")
async def get_turn_events(request: Request, agent_id: str, turn_id: str, after: str | None = None):
    user = require_user(request)
    settings = _settings(request)
    require_owned_agent(settings, user["id"], agent_id)
    if get_turn_for_agent(settings, agent_id, turn_id) is None:
        raise HTTPException(status_code=404, detail="Not found.")
    cursor = request.headers.get("last-event-id", after)
    subscription = await request.app.state.events.attach(
        agent_id,
        turn_id,
        cursor,
        lambda: get_chat_snapshot(request.app, user["id"], agent_id),
    )

    async def stream_events():
        finished = False
        try:
            for event in subscription.replay:
                yield encode_sse(event)
                if event.kind == 'final':
                    finished = True
                    return
            # A completed turn may have been evicted, or finished before attach.
            # Restore its durable snapshot and terminal status instead of waiting forever.
            turn = get_turn_for_agent(settings, agent_id, turn_id)
            if turn['status'] in {'completed', 'failed', 'cancelled'}:
                finished = True
                cursor = subscription.state.next_event_id - 1
                yield encode_sse(TurnEvent(cursor, 'final', {
                    'turn_id': turn_id, 'status': turn['status'],
                    'summary_message': turn['summary_message'],
                }))
                return
            while not await request.is_disconnected():
                try:
                    event = await asyncio.wait_for(subscription.queue.get(), timeout=15)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                if event is None:
                    return
                yield encode_sse(event)
                if event.kind == 'final':
                    finished = True
                    return
        finally:
            await request.app.state.events.detach(agent_id, turn_id, subscription, finished=finished)

    return StreamingResponse(
        stream_events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/turns/{turn_id}/stop")
async def stop_turn(request: Request, agent_id: str, turn_id: str):
    require_same_origin(request)
    user = require_user(request)
    settings = _settings(request)
    require_owned_agent(settings, user["id"], agent_id)
    if get_turn_for_agent(settings, agent_id, turn_id) is None:
        raise HTTPException(status_code=404, detail="Not found.")
    return await stop_chat_turn(request.app, agent_id, turn_id)
