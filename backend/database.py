from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager

from argon2 import PasswordHasher
from pathlib import Path
from typing import Iterator


SCHEMA_PATH = Path(__file__).resolve().parent / "db" / "schema.sql"


def connect(database_path: Path) -> sqlite3.Connection:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path, timeout=10, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    return connection


BASE_SCHEMA = """CREATE TABLE app_identity (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    name TEXT NOT NULL CHECK (name = 'club-hub')
);
CREATE TABLE schema_version (version INTEGER PRIMARY KEY CHECK (version > 0));
CREATE TABLE users (
    id TEXT PRIMARY KEY NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('core', 'eboard'))
);
CREATE TABLE sessions (
    id TEXT PRIMARY KEY NOT NULL,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at REAL NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE club_settings (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    join_code_hash TEXT NOT NULL
);
CREATE INDEX sessions_user_id_idx ON sessions(user_id);
CREATE INDEX sessions_expires_at_idx ON sessions(expires_at);
"""

EXPECTED_COLUMNS = {
    1: {
        "app_identity": {"singleton", "name"},
        "schema_version": {"version"},
        "users": {"id", "email", "password_hash", "created_at", "display_name", "role"},
        "sessions": {"id", "user_id", "expires_at", "created_at"},
        "club_settings": {"singleton", "join_code_hash"},
    },
}


def execute_migration(db, sql):
    # Migration SQL is static and contains no semicolons inside statements.
    for statement in sql.split(";"):
        if statement.strip():
            db.execute(statement)


def migrate_base(db, join_code):
    if not 8 <= len(join_code) <= 128:
        raise ValueError("Set CLUB_JOIN_CODE to 8–128 characters to initialize Club Hub.")
    execute_migration(db, BASE_SCHEMA)
    db.execute("INSERT INTO app_identity VALUES (1, 'club-hub')")
    db.execute("INSERT INTO club_settings VALUES (1, ?)", (PasswordHasher().hash(join_code),))



EVENT_SCHEMA = """CREATE TABLE club_events (
    id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    event_date TEXT NOT NULL,
    event_time TEXT,
    director_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    marketing_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    event_type TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    attendance_url TEXT NOT NULL DEFAULT '',
    speaker TEXT NOT NULL DEFAULT '',
    agenda_url TEXT NOT NULL DEFAULT '',
    flyer_links TEXT NOT NULL DEFAULT '[]',
    speaker_na INTEGER NOT NULL DEFAULT 0 CHECK (speaker_na IN (0, 1)),
    agenda_na INTEGER NOT NULL DEFAULT 0 CHECK (agenda_na IN (0, 1)),
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE event_checklist (
    event_id TEXT NOT NULL REFERENCES club_events(id) ON DELETE CASCADE,
    item TEXT NOT NULL CHECK (item IN ('flyer', 'instagram_post', 'story_before', 'story_day')),
    completed_at TEXT,
    PRIMARY KEY (event_id, item)
);
CREATE INDEX club_events_date_idx ON club_events(event_date, id);
CREATE INDEX club_events_marketing_idx ON club_events(marketing_id, event_date, id);
"""


def migrate_events(db, _join_code):
    execute_migration(db, EVENT_SCHEMA)


EXPECTED_COLUMNS[2] = {
    "club_events": set("""
        id name event_date event_time director_id marketing_id event_type location
        description attendance_url speaker agenda_url flyer_links speaker_na agenda_na
        version created_at updated_at
    """.split()),
    "event_checklist": {"event_id", "item", "completed_at"},
}
DRAFT_SCHEMA = """CREATE TABLE event_drafts (
    event_id TEXT NOT NULL REFERENCES club_events(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('caption', 'flyer_notes', 'agenda')),
    text TEXT NOT NULL CHECK (length(text) BETWEEN 1 AND 8000),
    state TEXT NOT NULL CHECK (state IN ('proposed', 'accepted', 'edited')),
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    updated_at TEXT NOT NULL,
    PRIMARY KEY (event_id, kind)
);
"""


def migrate_drafts(db, _join_code):
    execute_migration(db, DRAFT_SCHEMA)


EXPECTED_COLUMNS[3] = {
    "event_drafts": {"event_id", "kind", "text", "state", "version", "updated_at"},
}
def migrate_demo_seed(db, _join_code):
    db.execute("""
        CREATE TABLE demo_seed (
            singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
            owner TEXT NOT NULL CHECK (owner = 'club-hub-demo-v1')
        )
    """)


EXPECTED_COLUMNS[4] = {"demo_seed": {"singleton", "owner"}}
def migrate_event_food(db, _join_code):
    db.execute("ALTER TABLE club_events ADD COLUMN food_id TEXT REFERENCES users(id) ON DELETE SET NULL")
    db.execute("ALTER TABLE club_events ADD COLUMN food_na INTEGER NOT NULL DEFAULT 0 "
               "CHECK (food_na IN (0, 1) AND (food_na = 0 OR food_id IS NULL))")


EXPECTED_COLUMNS[5] = {"club_events": EXPECTED_COLUMNS[2]["club_events"] | {"food_id", "food_na"}}
def migrate_event_cancellation(db, _join_code):
    db.execute("ALTER TABLE club_events ADD COLUMN cancelled_at TEXT")
    db.execute("ALTER TABLE club_events ADD COLUMN cancellation_reason TEXT NOT NULL DEFAULT ''")


EXPECTED_COLUMNS[6] = {
    "club_events": EXPECTED_COLUMNS[5]["club_events"] | {"cancelled_at", "cancellation_reason"},
}
MEETING_SCHEMA = """CREATE TABLE club_president (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE RESTRICT
);
CREATE TABLE meeting_series (
    id TEXT PRIMARY KEY NOT NULL,
    version INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE meeting_schedules (
    series_id TEXT NOT NULL REFERENCES meeting_series(id),
    effective_date TEXT NOT NULL,
    first_date TEXT NOT NULL,
    title TEXT NOT NULL,
    meeting_time TEXT NOT NULL,
    location TEXT NOT NULL,
    PRIMARY KEY (series_id, effective_date)
);
CREATE TABLE meeting_changes (
    series_id TEXT NOT NULL REFERENCES meeting_series(id),
    original_date TEXT NOT NULL,
    moved_date TEXT,
    moved_time TEXT,
    cancelled INTEGER NOT NULL DEFAULT 0 CHECK (cancelled IN (0, 1)),
    PRIMARY KEY (series_id, original_date)
);
"""


def migrate_meetings(db, _join_code):
    execute_migration(db, MEETING_SCHEMA)


EXPECTED_COLUMNS[7] = {
    "club_president": {"singleton", "user_id"},
    "meeting_series": {"id", "version"},
    "meeting_schedules": {"series_id", "effective_date", "first_date", "title", "meeting_time", "location"},
    "meeting_changes": {"series_id", "original_date", "moved_date", "moved_time", "cancelled"},
}
MIGRATIONS = {
    1: migrate_base, 2: migrate_events, 3: migrate_drafts, 4: migrate_demo_seed, 5: migrate_event_food,
    6: migrate_event_cancellation, 7: migrate_meetings,
}


def inspect_schema_identity(db):
    objects = db.execute(
        "SELECT name, type FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'"
    ).fetchall()
    if not objects:
        return 0
    tables = {row["name"] for row in objects if row["type"] == "table"}
    problem = "Unknown, legacy or incomplete schema. Configure a separate Club Hub database."
    if not {"app_identity", "schema_version", "club_settings"} <= tables:
        raise RuntimeError(problem)
    try:
        identity = [tuple(row) for row in db.execute("SELECT singleton, name FROM app_identity")]
        versions = [row[0] for row in db.execute("SELECT version FROM schema_version ORDER BY version")]
        if identity != [(1, "club-hub")] or not versions or versions != list(range(1, len(versions) + 1)):
            raise RuntimeError(problem)
        if any(version not in MIGRATIONS for version in versions):
            raise RuntimeError(problem)
        expected = {
            table: columns for version in versions
            for table, columns in EXPECTED_COLUMNS[version].items()
        }
        if set(expected) != tables:
            raise RuntimeError(problem)
        for table, columns in expected.items():
            actual = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
            if columns != actual:
                raise RuntimeError(problem)
        rows = db.execute("SELECT singleton, join_code_hash FROM club_settings").fetchall()
        if len(rows) != 1 or rows[0][0] != 1 or not rows[0][1]:
            raise RuntimeError(problem)
    except sqlite3.Error as exc:
        raise RuntimeError(problem) from exc
    return versions[-1]


def migrate_club_schema(db, join_code):
    current = inspect_schema_identity(db)
    for version, migrate in MIGRATIONS.items():
        if version > current:
            migrate(db, join_code)
            db.execute("INSERT INTO schema_version VALUES (?)", (version,))


def initialize_database(database_path: Path, join_code: str = "") -> None:
    with transaction(database_path, immediate=False) as db:
        inspect_schema_identity(db)
    with transaction(database_path) as db:
        migrate_club_schema(db, join_code)
    with closing(connect(database_path)) as db:
        db.execute("PRAGMA journal_mode = WAL")


@contextmanager
def transaction(database_path: Path, *, immediate: bool = True) -> Iterator[sqlite3.Connection]:
    connection = connect(database_path)
    try:
        connection.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def utc_timestamp() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
