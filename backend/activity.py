from __future__ import annotations

import time
import asyncio
from contextlib import contextmanager

from backend.database import transaction
from backend.settings import Settings


_runtime_locks: dict[str, asyncio.Lock] = {}
_active_operations: dict[str, int] = {}


def agent_runtime_lock(agent_id):
    return _runtime_locks.setdefault(agent_id, asyncio.Lock())


def agent_in_use(agent_id):
    return _active_operations.get(agent_id, 0) > 0


@contextmanager
def agent_operation(agent_id, settings):
    # Keep completed DB rows protected until their SDK and snapshots finish closing.
    _active_operations[agent_id] = _active_operations.get(agent_id, 0) + 1
    try:
        record_activity(agent_id, settings)
        yield
    finally:
        _active_operations[agent_id] -= 1
        if not _active_operations[agent_id]:
            del _active_operations[agent_id]
        record_activity(agent_id, settings)


def record_activity(agent_id: str, settings: Settings) -> None:
    with transaction(settings.database_path) as db:
        db.execute("UPDATE agents SET last_activity_at = ? WHERE id = ?", (time.time(), agent_id))
