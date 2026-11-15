from __future__ import annotations

import sqlite3

from fastapi import HTTPException

from backend.database import connect
from backend.settings import Settings


def require_owned_agent(
    settings: Settings, user_id: str, agent_id: str
) -> sqlite3.Row:
    connection = connect(settings.database_path)
    try:
        row = connection.execute(
            "SELECT * FROM agents WHERE id = ? AND user_id = ?", (agent_id, user_id)
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        raise HTTPException(status_code=404, detail="Not found.")
    return row
