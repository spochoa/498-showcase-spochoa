from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass

from fastapi import HTTPException
from openai_codex import ApprovalMode, Sandbox

from backend.activity import agent_operation, record_activity
from backend.codex import new_chat_client, open_chat_thread
from backend.containers import (
    ContainerCapacityError,
    DockerOperationError,
    ensure_agent_container,
)
from backend.database import connect, transaction, utc_timestamp
from backend.errors import failure_for_sdk_error, summarize_turn_result
from backend.settings import Settings


LOGGER = logging.getLogger("personal_assistant.turns")


@dataclass
class ActiveChatTurn:
    client: object
    thread: object
    turn: object


_queue_locks: dict[str, asyncio.Lock] = {}
_turn_locks: dict[tuple[str, str], asyncio.Lock] = {}
_schedule_lock = asyncio.Lock()
_active_turns: dict[tuple[str, str], ActiveChatTurn] = {}


def _queue_lock(agent_id: str) -> asyncio.Lock:
    return _queue_locks.setdefault(agent_id, asyncio.Lock())


def _turn_lock(agent_id: str, turn_id: str) -> asyncio.Lock:
    return _turn_locks.setdefault((agent_id, turn_id), asyncio.Lock())


def get_turn_for_agent(settings: Settings, agent_id: str, turn_id: str):
    connection = connect(settings.database_path)
    try:
        return connection.execute(
            "SELECT * FROM chat_turns WHERE agent_id = ? AND id = ?", (agent_id, turn_id)
        ).fetchone()
    finally:
        connection.close()


def enqueue_chat_message(settings: Settings, agent_id: str, message: str) -> tuple[str, str]:
    if not message.strip():
        raise HTTPException(status_code=400, detail="Enter a message.")
    try:
        message_size = len(message.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise HTTPException(status_code=400, detail="Enter a valid message.") from exc
    if message_size > settings.max_prompt_bytes:
        raise HTTPException(status_code=413, detail="Request is too large.")

    turn_id = str(uuid.uuid4())
    now = utc_timestamp()
    with transaction(settings.database_path) as db:
        active = db.execute(
            "SELECT 1 FROM chat_turns WHERE agent_id = ? AND status IN ('starting', 'running') LIMIT 1",
            (agent_id,),
        ).fetchone()
        queued = db.execute(
            "SELECT COUNT(*) FROM chat_turns WHERE agent_id = ? AND status = 'queued'",
            (agent_id,),
        ).fetchone()[0]
        if queued >= settings.chat_queue_limit:
            raise HTTPException(status_code=429, detail="the agent is busy")
        next_position = db.execute(
            "SELECT COALESCE(MAX(queue_position), 0) + 1 FROM chat_turns WHERE agent_id = ?",
            (agent_id,),
        ).fetchone()[0]
        status = "queued" if active or queued else "starting"
        db.execute(
            "INSERT INTO chat_turns "
            "(id, agent_id, message, status, queue_position, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (turn_id, agent_id, message, status, next_position, now),
        )
        db.execute("UPDATE agents SET last_activity_at = ? WHERE id = ?", (time.time(), agent_id))
    return turn_id, status


def _pending_chat_agents(settings: Settings) -> list[str]:
    connection = connect(settings.database_path)
    try:
        return [
            row[0]
            for row in connection.execute(
                "SELECT DISTINCT agent_id FROM chat_turns WHERE status IN ('starting', 'queued')"
            ).fetchall()
        ]
    finally:
        connection.close()


async def _reschedule_pending(app, agent_id: str, finished_task: asyncio.Task) -> None:
    if finished_task.cancelled() or finished_task.exception() is not None:
        LOGGER.error("Chat queue runner stopped unexpectedly for an agent")
    settings = app.state.settings
    connection = connect(settings.database_path)
    try:
        pending = connection.execute(
            "SELECT 1 FROM chat_turns WHERE agent_id = ? AND status IN ('starting', 'queued') LIMIT 1",
            (agent_id,),
        ).fetchone()
    finally:
        connection.close()
    if pending:
        app.state.queue_tasks.pop(agent_id, None)
        await start_chat_queue(app, agent_id)


async def start_chat_queue(app, agent_id: str) -> None:
    async with _schedule_lock:
        current = app.state.queue_tasks.get(agent_id)
        if current is not None and not current.done():
            return
        task = asyncio.create_task(run_chat_queue(app, agent_id), name=f"chat-queue-{agent_id}")
        app.state.queue_tasks[agent_id] = task
        task.add_done_callback(
            lambda finished: asyncio.create_task(_reschedule_pending(app, agent_id, finished))
        )


async def start_queued_chat_turns(app) -> None:
    for agent_id in _pending_chat_agents(app.state.settings):
        await start_chat_queue(app, agent_id)


async def run_chat_queue(app, agent_id: str) -> None:
    async with _queue_lock(agent_id):
        while True:
            settings = app.state.settings
            with transaction(settings.database_path) as db:
                running = db.execute(
                    "SELECT 1 FROM chat_turns WHERE agent_id = ? AND status = 'running' LIMIT 1",
                    (agent_id,),
                ).fetchone()
                if running:
                    return
                row = db.execute(
                    "SELECT id FROM chat_turns WHERE agent_id = ? AND status = 'starting' "
                    "ORDER BY queue_position LIMIT 1",
                    (agent_id,),
                ).fetchone()
                if row is None:
                    row = db.execute(
                        "SELECT id FROM chat_turns WHERE agent_id = ? AND status = 'queued' "
                        "ORDER BY queue_position LIMIT 1",
                        (agent_id,),
                    ).fetchone()
                    if row is not None:
                        db.execute(
                            "UPDATE chat_turns SET status = 'starting' "
                            "WHERE agent_id = ? AND id = ? AND status = 'queued'",
                            (agent_id, row["id"]),
                        )
                turn_id = row["id"] if row is not None else None
            if turn_id is None:
                return
            await run_chat_turn(app, agent_id, turn_id)


async def _publish(app, agent_id: str, turn_id: str, kind: str, data: dict) -> None:
    await app.state.events.publish(agent_id, turn_id, kind, {"turn_id": turn_id, **data})


async def _set_terminal_status(
    app, agent_id: str, turn_id: str, status: str, summary_message: str
) -> str:
    settings = app.state.settings
    lock = _turn_lock(agent_id, turn_id)
    async with lock:
        with transaction(settings.database_path) as db:
            db.execute(
                "UPDATE chat_turns SET status = ?, summary_message = ?, finished_at = ? "
                "WHERE agent_id = ? AND id = ? AND status IN ('starting', 'running')",
                (status, summary_message, utc_timestamp(), agent_id, turn_id),
            )
            row = db.execute(
                "SELECT status, summary_message FROM chat_turns WHERE agent_id = ? AND id = ?",
                (agent_id, turn_id),
            ).fetchone()
    final_status = row["status"]
    final_message = row["summary_message"] or summary_message
    if final_status in {"completed", "failed", "cancelled"}:
        await _publish(
            app,
            agent_id,
            turn_id,
            "final",
            {"status": final_status, "summary_message": final_message},
        )
    return final_status


async def _update_agent_container_state(settings: Settings, agent_id: str, state: str) -> None:
    with transaction(settings.database_path) as db:
        db.execute("UPDATE agents SET container_state = ? WHERE id = ?", (state, agent_id))


def _load_agent(settings: Settings, agent_id: str):
    connection = connect(settings.database_path)
    try:
        return connection.execute("SELECT * FROM agents WHERE id = ?", (agent_id,)).fetchone()
    finally:
        connection.close()


async def read_active_chat_thread(settings: Settings, agent_id: str):
    active_ids = [turn_id for (owner_id, turn_id) in _active_turns if owner_id == agent_id]
    for turn_id in active_ids:
        async with _turn_lock(agent_id, turn_id):
            active = _active_turns.get((agent_id, turn_id))
            if active is not None:
                return await asyncio.wait_for(active.thread.read(include_turns=True), settings.codex_client_close_timeout_seconds)
    connection = connect(settings.database_path)
    try:
        row = connection.execute(
            "SELECT id FROM chat_turns WHERE agent_id = ? AND status = 'running' LIMIT 1",
            (agent_id,),
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        return None
    async with _turn_lock(agent_id, row["id"]):
        active = _active_turns.get((agent_id, row["id"]))
        if active is None:
            return None
        return await asyncio.wait_for(active.thread.read(include_turns=True), settings.codex_client_close_timeout_seconds)


def _item_value(item, name, default=None):
    value = getattr(item, name, default)
    return getattr(value, "value", value)


async def run_chat_turn(app, agent_id: str, turn_id: str) -> None:
    with agent_operation(agent_id, app.state.settings):
        await _run_chat_turn(app, agent_id, turn_id)


async def _run_chat_turn(app, agent_id: str, turn_id: str) -> None:
    settings = app.state.settings
    row = get_turn_for_agent(settings, agent_id, turn_id)
    agent = _load_agent(settings, agent_id)
    if row is None or agent is None:
        return
    client = None
    active_key = (agent_id, turn_id)
    try:
        await _update_agent_container_state(settings, agent_id, "starting")
        container_name = await ensure_agent_container(
            agent_id, agent["workspace_volume"], agent["codex_home_volume"], settings
        )
        await _update_agent_container_state(settings, agent_id, "running")
        record_activity(agent_id, settings)

        client = new_chat_client(container_name)
        await client.__aenter__()
        thread = await open_chat_thread(client, agent["model"], agent["chat_thread_id"])

        lock = _turn_lock(agent_id, turn_id)
        async with lock:
            with transaction(settings.database_path) as db:
                current = db.execute(
                    "SELECT status, message FROM chat_turns WHERE agent_id = ? AND id = ?",
                    (agent_id, turn_id),
                ).fetchone()
                if current is None or current["status"] != "starting":
                    return
                existing_thread_id = agent["chat_thread_id"]
                if existing_thread_id and existing_thread_id != thread.id:
                    raise RuntimeError("Saved chat thread changed unexpectedly")
                if not existing_thread_id:
                    db.execute(
                        "UPDATE agents SET chat_thread_id = ? WHERE id = ? AND chat_thread_id IS NULL",
                        (thread.id, agent_id),
                    )
                updated = db.execute(
                    "UPDATE chat_turns SET status = 'running', started_at = ? "
                    "WHERE agent_id = ? AND id = ? AND status = 'starting'",
                    (utc_timestamp(), agent_id, turn_id),
                ).rowcount
                if updated != 1:
                    return

            # The lock stays held until the running turn handle is registered so Stop
            # cannot mark this turn cancelled between status transition and prompt send.
            # Stop needs this lock, so prompt submission must also have a deadline.
            turn = await asyncio.wait_for(thread.turn(
                current["message"],
                approval_mode=ApprovalMode.deny_all,
                sandbox=Sandbox.full_access,
            ), settings.codex_client_close_timeout_seconds)
            _active_turns[active_key] = ActiveChatTurn(client, thread, turn)
        await _publish(app, agent_id, turn_id, "status", {"status": "running"})

        items: list[object] = []
        assistant_messages: list[object] = []
        final_turn_status = "failed"
        sdk_error = "model request failed"
        async for event in turn.stream():
            payload = event.payload
            if event.method == "item/agentMessage/delta":
                delta = getattr(payload, "delta", "")
                if delta:
                    await _publish(
                        app, agent_id, turn_id, "activity", {"text": delta, "mode": "delta"}
                    )
            elif event.method == "item/started":
                item = getattr(getattr(payload, "item", None), "root", None)
                if item is not None and type(item).__name__ == "CommandExecutionThreadItem":
                    await _publish(
                        app,
                        agent_id,
                        turn_id,
                        "activity",
                        {
                            "text": f"Running command: {getattr(item, 'command', '')}",
                            "mode": "command",
                        },
                    )
                else:
                    await _publish(
                        app, agent_id, turn_id, "activity", {"text": "Working…", "mode": "status"}
                    )
            elif event.method == "item/completed":
                item = getattr(getattr(payload, "item", None), "root", None)
                if item is not None:
                    items.append(item)
                    if type(item).__name__ == "AgentMessageThreadItem":
                        assistant_messages.append(item)
            elif event.method == "error" and getattr(payload, "will_retry", False):
                await _publish(
                    app,
                    agent_id,
                    turn_id,
                    "activity",
                    {"text": "Having trouble reaching the model, retrying…", "mode": "status"},
                )
            elif event.method == "error":
                error_info = getattr(payload, "error", None)
                sdk_error = getattr(error_info, "message", sdk_error)
            elif event.method == "turn/completed":
                completed_turn = getattr(payload, "turn", None)
                if completed_turn is not None:
                    final_turn_status = _item_value(completed_turn, "status", "failed")
                    error_info = getattr(completed_turn, "error", None)
                    sdk_error = getattr(error_info, "message", sdk_error)

        final_response = ""
        for message in assistant_messages:
            phase = _item_value(message, "phase")
            if phase == "final_answer" or phase is None:
                final_response = getattr(message, "text", "") or final_response
        if final_turn_status == "completed":
            summary = summarize_turn_result(items, final_response)
            terminal_status = "completed"
        else:
            _failure_status, summary = failure_for_sdk_error(sdk_error)
            terminal_status = "failed"
        await _set_terminal_status(app, agent_id, turn_id, terminal_status, summary)
        record_activity(agent_id, settings)
    except ContainerCapacityError:
        await _update_agent_container_state(settings, agent_id, "stopped")
        await _set_terminal_status(
            app,
            agent_id,
            turn_id,
            "failed",
            "The platform is at its running-container limit. Try again later.",
        )
    except DockerOperationError:
        LOGGER.exception("Container operation failed for a chat turn")
        await _update_agent_container_state(settings, agent_id, "stopped")
        await _set_terminal_status(
            app, agent_id, turn_id, "failed", "The container could not start."
        )
    except Exception as exc:
        LOGGER.error("Chat turn failed (%s)", type(exc).__name__)
        _failure_status, summary = failure_for_sdk_error(exc)
        await _set_terminal_status(app, agent_id, turn_id, "failed", summary)
    finally:
        async with _turn_lock(agent_id, turn_id):
            _active_turns.pop(active_key, None)
            if client is not None:
                try:
                    await asyncio.wait_for(client.close(), settings.codex_client_close_timeout_seconds)
                except Exception:
                    LOGGER.error("Could not close a chat client (%s)", type(client).__name__)


async def stop_chat_turn(app, agent_id: str, turn_id: str) -> dict:
    settings = app.state.settings
    lock = _turn_lock(agent_id, turn_id)
    active: ActiveChatTurn | None = None
    summary = "Cancelled by user."
    async with lock:
        with transaction(settings.database_path) as db:
            row = db.execute(
                "SELECT status, summary_message FROM chat_turns WHERE agent_id = ? AND id = ?",
                (agent_id, turn_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Not found.")
            status = row["status"]
        if status in {"queued", "starting"}:
            with transaction(settings.database_path) as db:
                db.execute(
                    "UPDATE chat_turns SET status = 'cancelled', summary_message = ?, finished_at = ? "
                    "WHERE agent_id = ? AND id = ? AND status IN ('queued', 'starting')",
                    (summary, utc_timestamp(), agent_id, turn_id),
                )
        elif status == "running":
            active = _active_turns.get((agent_id, turn_id))
            if active is None:
                raise HTTPException(status_code=503, detail="The turn is still starting.")
            try:
                await asyncio.wait_for(active.turn.interrupt(), settings.codex_client_close_timeout_seconds)
            except Exception as exc:
                LOGGER.error("Chat turn interrupt failed (%s)", type(exc).__name__)
            try:
                await asyncio.wait_for(
                    active.client.close(), timeout=settings.codex_client_close_timeout_seconds
                )
            except Exception as exc:
                LOGGER.error("Chat client shutdown failed (%s)", type(exc).__name__)
                raise HTTPException(503, "Shutdown failed; retry Stop.") from exc
            with transaction(settings.database_path) as db:
                db.execute(
                    "UPDATE chat_turns SET status = 'cancelled', summary_message = ?, finished_at = ? "
                    "WHERE agent_id = ? AND id = ? AND status = 'running'",
                    (summary, utc_timestamp(), agent_id, turn_id),
                )
        with transaction(settings.database_path) as db:
            final = db.execute(
                "SELECT status, summary_message FROM chat_turns WHERE agent_id = ? AND id = ?",
                (agent_id, turn_id),
            ).fetchone()
    await _publish(
        app,
        agent_id,
        turn_id,
        "final" if final["status"] in {"completed", "failed", "cancelled"} else "status",
        {"status": final["status"], "summary_message": final["summary_message"]},
    )
    record_activity(agent_id, settings)
    await start_chat_queue(app, agent_id)
    return {
        "turn_id": turn_id,
        "status": final["status"],
        "summary_message": final["summary_message"],
    }


def reconcile_chat_state(settings: Settings) -> list[str]:
    with transaction(settings.database_path) as db:
        agent_ids = [
            row[0]
            for row in db.execute(
                "SELECT DISTINCT agent_id FROM chat_turns WHERE status IN ('starting', 'running')"
            ).fetchall()
        ]
        db.execute(
            "UPDATE chat_turns SET status = 'failed', summary_message = ?, finished_at = ? "
            "WHERE status IN ('starting', 'running')",
            ("Backend restarted mid-run.", utc_timestamp()),
        )
        if agent_ids:
            placeholders = ",".join("?" for _ in agent_ids)
            db.execute(
                f"UPDATE agents SET restart_required = 1 WHERE id IN ({placeholders})",
                agent_ids,
            )
        return agent_ids


# Scheduled clients are kept separate from chat, even when both share one container.
_active_scheduled: dict[tuple[str, str], ActiveChatTurn] = {}


async def capture_run_file_changes(settings, agent_id):
    import json
    from backend.containers import exec_in_agent
    process = await exec_in_agent(agent_id, settings)
    try:
        async with asyncio.timeout(settings.docker_operation_timeout_seconds):
            request_id = uuid.uuid4().hex
            stdout, _ = await process.communicate(json.dumps({'id': request_id, 'op': 'snapshot'}).encode() + b'\n')
            response = json.loads(stdout)
            if not response.get('ok') or response.get('id') != request_id:
                raise RuntimeError('Workspace snapshot failed')
            return {entry['path']: (entry['size'], entry['mtime_ns']) for entry in response['result']['entries']}
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


def collect_changed_files(items):
    paths = set()
    for item in items:
        if type(item).__name__ == 'FileChangeThreadItem':
            for change in item.changes:
                path = change.path
                if path.startswith('/workspace/'):
                    path = path[len('/workspace/'):]
                paths.add(path)
    return paths


async def read_active_scheduled_thread(settings, agent_id, run_id):
    async with _turn_lock(agent_id, run_id):
        active = _active_scheduled.get((agent_id, run_id))
        if active is None:
            return None
        return await asyncio.wait_for(active.thread.read(include_turns=True), settings.codex_client_close_timeout_seconds)


async def cancel_scheduled_turn(app, agent_id, run_id):
    from backend.scheduler import finalize_run
    settings = app.state.settings
    async with _turn_lock(agent_id, run_id):
        active = _active_scheduled.get((agent_id, run_id))
        if active is None:
            with transaction(settings.database_path, immediate=False) as db:
                run = db.execute('SELECT status FROM job_runs WHERE agent_id = ? AND id = ?',
                                 (agent_id, run_id)).fetchone()
            if run is not None and run['status'] not in ('queued', 'starting', 'running'):
                return
            raise HTTPException(503, 'The run is finishing; retry cancellation.')
        try:
            if active.turn is not None:
                await asyncio.wait_for(active.turn.interrupt(), settings.codex_client_close_timeout_seconds)
        except Exception as exc:
            LOGGER.error('Scheduled turn interrupt failed (%s)', type(exc).__name__)
        try:
            await asyncio.wait_for(active.client.close(), settings.codex_client_close_timeout_seconds)
        except Exception as exc:
            LOGGER.error('Scheduled client shutdown failed (%s)', type(exc).__name__)
            with transaction(settings.database_path) as db:
                db.execute("UPDATE job_runs SET summary_message = ? WHERE agent_id = ? AND id = ? AND status = 'running'",
                           ('Cancellation requested; shutdown failed. Retry cancellation.', agent_id, run_id))
            raise HTTPException(503, 'Shutdown failed; retry cancellation.') from exc
        # A failed interrupt is safe only once this client's execution is stopped.
        finalize_run(settings, agent_id, run_id, 'cancelled', 'Cancelled by user.')
        _active_scheduled.pop((agent_id, run_id), None)


async def run_scheduled_turn(app, agent_id, run_id):
    with agent_operation(agent_id, app.state.settings):
        await _run_scheduled_turn(app, agent_id, run_id)


async def _run_scheduled_turn(app, agent_id, run_id):
    import json
    from datetime import datetime
    from backend.codex import new_scheduled_client, start_scheduled_thread
    from backend.jobs import UTC, parse_utc
    from backend.scheduler import finalize_run

    settings = app.state.settings
    agent = _load_agent(settings, agent_id)
    client = None
    thread = turn = None
    before = None
    incomplete = False
    items = []
    status, summary = 'failed', 'The model is not working right now.'
    try:
        record_activity(agent_id, settings)
        try:
            before = await capture_run_file_changes(settings, agent_id)
        except Exception as exc:
            incomplete = True
            LOGGER.error('Before-run snapshot failed (%s)', type(exc).__name__)
        client = new_scheduled_client(agent_id)
        await client.__aenter__()
        thread = await start_scheduled_thread(client, agent['model'])
        async with _turn_lock(agent_id, run_id):
            with transaction(settings.database_path) as db:
                run = db.execute('SELECT r.*, j.prompt FROM job_runs r JOIN jobs j ON j.id = r.job_id WHERE r.agent_id = ? AND r.id = ?',
                                 (agent_id, run_id)).fetchone()
                if run is None or run['status'] != 'starting' or run['cancel_requested']:
                    return
                db.execute('UPDATE job_runs SET thread_id = ? WHERE id = ?', (thread.id, run_id))
                if (datetime.now(UTC) - parse_utc(run['due_at'])).total_seconds() > settings.max_job_lateness_seconds:
                    status, summary = 'missed', 'The scheduled run was missed.'
                    return
                changed = db.execute("UPDATE job_runs SET status = 'running', started_at = ? WHERE id = ? AND status = 'starting' AND cancel_requested = 0",
                                     (utc_timestamp(), run_id)).rowcount
                if not changed:
                    return
            # Persist the thread and actual start first; cancellation shares this lock.
            turn = await asyncio.wait_for(thread.turn(run['prompt'], sandbox=Sandbox.full_access, approval_mode=ApprovalMode.deny_all), settings.codex_client_close_timeout_seconds)
            _active_scheduled[(agent_id, run_id)] = ActiveChatTurn(client, thread, turn)
        final_status, error = 'failed', 'model request failed'
        async for event in turn.stream():
            payload = event.payload
            if event.method == 'item/completed':
                item = getattr(getattr(payload, 'item', None), 'root', None)
                if item is not None:
                    items.append(item)
            elif event.method == 'error':
                if getattr(payload, 'will_retry', False):
                    with transaction(settings.database_path) as db:
                        db.execute("UPDATE job_runs SET summary_message = 'Having trouble reaching the model, retrying…' WHERE id = ? AND status = 'running'", (run_id,))
                error = getattr(getattr(payload, 'error', None), 'message', error)
            elif event.method == 'turn/completed':
                completed = getattr(payload, 'turn', None)
                final_status = _item_value(completed, 'status', 'failed')
                error = getattr(getattr(completed, 'error', None), 'message', error)
        if final_status == 'completed':
            replies = [item.text for item in items if type(item).__name__ == 'AgentMessageThreadItem' and _item_value(item, 'phase') in (None, 'final_answer')]
            summary = summarize_turn_result(items, replies[-1] if replies else None)
            status = 'completed'
        else:
            _, summary = failure_for_sdk_error(error)
    except asyncio.CancelledError:
        # Leave interrupted process-owned runs for startup recovery; never auto-retry them.
        raise
    except Exception as exc:
        LOGGER.error('Scheduled turn failed (%s)', type(exc).__name__)
        _, summary = failure_for_sdk_error(exc)
    finally:
        async with _turn_lock(agent_id, run_id):
            stopped = client is None
            if client is not None:
                try:
                    await asyncio.wait_for(client.close(), settings.codex_client_close_timeout_seconds)
                    stopped = True
                except Exception as exc:
                    LOGGER.error('Scheduled client close failed (%s)', type(exc).__name__)
                    # Retain the handle so a user can retry stopping this execution.
                    _active_scheduled[(agent_id, run_id)] = ActiveChatTurn(client, thread, turn)
        changed_files = collect_changed_files(items)
        try:
            after = await capture_run_file_changes(settings, agent_id)
            if before is not None:
                changed_files.update(path for path in before.keys() | after.keys() if before.get(path) != after.get(path))
        except Exception as exc:
            incomplete = True
            LOGGER.error('After-run snapshot failed (%s)', type(exc).__name__)
        with transaction(settings.database_path) as db:
            db.execute('UPDATE job_runs SET changed_files = ?, changed_files_incomplete = ? WHERE agent_id = ? AND id = ?',
                       (json.dumps(sorted(changed_files)), int(incomplete), agent_id, run_id))
        task = asyncio.current_task()
        if stopped:
            async with _turn_lock(agent_id, run_id):
                if task is None or not task.cancelling():
                    finalize_run(settings, agent_id, run_id, status, summary)
                _active_scheduled.pop((agent_id, run_id), None)
        else:
            with transaction(settings.database_path) as db:
                db.execute("UPDATE job_runs SET summary_message = ? WHERE agent_id = ? AND id = ? AND status IN ('starting', 'running')",
                           ('Shutdown failed; execution may still be running. Retry cancellation.', agent_id, run_id))
        record_activity(agent_id, settings)
