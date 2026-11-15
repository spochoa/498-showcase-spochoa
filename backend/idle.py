"""Single-process idle sweeper; container starts and stops share a per-agent lock."""
import asyncio
import logging
import time
from contextlib import closing

from backend.activity import agent_in_use, agent_runtime_lock
from backend.containers import stop_agent_container
from backend.database import connect, transaction


LOGGER = logging.getLogger('personal_assistant.idle')
IDLE_POLL_SECONDS = 60


def idle_candidate(settings, agent_id, cutoff):
    with closing(connect(settings.database_path)) as db:
        return db.execute(
            "SELECT id FROM agents WHERE id = ? AND container_state = 'running' AND last_activity_at <= ? "
            "AND NOT EXISTS (SELECT 1 FROM chat_turns WHERE agent_id = agents.id AND status IN ('starting','running')) "
            "AND NOT EXISTS (SELECT 1 FROM job_runs WHERE agent_id = agents.id AND status IN ('starting','running'))",
            (agent_id, cutoff),
        ).fetchone() is not None


async def stop_idle_containers(settings, now=None):
    cutoff = (time.time() if now is None else now) - settings.idle_timeout_seconds
    with closing(connect(settings.database_path)) as db:
        candidates = [row['id'] for row in db.execute(
            "SELECT id FROM agents WHERE container_state = 'running' AND last_activity_at <= ?", (cutoff,))]
    for agent_id in candidates:
        try:
            async with agent_runtime_lock(agent_id):
                if agent_in_use(agent_id) or not idle_candidate(settings, agent_id, cutoff):
                    continue
                # Cancellation must not release the start/stop lock while Docker is still stopping.
                stopping = asyncio.create_task(stop_agent_container(agent_id, settings))
                cancelled = False
                try:
                    await asyncio.shield(stopping)
                except asyncio.CancelledError:
                    cancelled = True
                    try:
                        await stopping
                    except Exception:
                        LOGGER.exception('Idle shutdown failed while backend was stopping')
                        raise asyncio.CancelledError
                with transaction(settings.database_path) as db:
                    db.execute("UPDATE agents SET container_state = 'stopped' WHERE id = ?", (agent_id,))
                if cancelled:
                    raise asyncio.CancelledError
        except Exception:
            LOGGER.exception('Idle container shutdown failed; retrying next sweep')


async def idle_loop(settings):
    while True:
        try:
            await stop_idle_containers(settings)
        except Exception:
            LOGGER.exception('Idle sweep failed; retrying next sweep')
        await asyncio.sleep(IDLE_POLL_SECONDS)


def start_idle_shutdown(app):
    app.state.idle_task = asyncio.create_task(idle_loop(app.state.settings), name='idle-shutdown')


async def stop_idle_shutdown(app):
    app.state.idle_task.cancel()
    await asyncio.gather(app.state.idle_task, return_exceptions=True)
