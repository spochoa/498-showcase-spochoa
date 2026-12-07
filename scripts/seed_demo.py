"""Add synthetic fixtures to a separate database for the Club Hub showcase."""

import os
from calendar import monthrange
from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

from backend.auth import PASSWORD_HASHER
from backend.checklists import OFFSETS, club_today
from backend.database import inspect_schema_identity, migrate_club_schema, transaction, utc_timestamp
from backend.settings import Settings
from backend.meetings import insert_schedule

OWNER = "club-hub-demo-v1"


def fixture_id(label):
    return str(uuid5(NAMESPACE_URL, f"https://club-hub.example/{OWNER}/{label}"))


CORE_ID = fixture_id("core")
MARKETING_ID = fixture_id("marketing")
ACCOUNTS = (
    (CORE_ID, "morgan@example.test", "Morgan Demo", "core"),
    (MARKETING_ID, "riley@example.test", "Riley Demo", "eboard"),
)


def assert_demo_database_safe(db):
    version = inspect_schema_identity(db)
    if not version:
        return
    expected = {item[0]: item[1] for item in ACCOUNTS}
    accounts = {row[0]: row[1] for row in db.execute("SELECT id, email FROM users")}
    marker = db.execute("SELECT owner FROM demo_seed WHERE singleton = 1").fetchone() if version >= 4 else None
    if marker and marker[0] == OWNER:
        if accounts != expected:
            raise ValueError("Demo account IDs or emails do not match the seed fixtures.")
        return
    has_events = version >= 2 and db.execute("SELECT 1 FROM club_events LIMIT 1").fetchone()
    if accounts or has_events or marker:
        raise ValueError("Choose an empty database or one already owned by the demo seed.")


def seed_demo_accounts(db, password, stamp):
    if db.execute("SELECT 1 FROM demo_seed WHERE singleton = 1").fetchone():
        return
    password_hash = PASSWORD_HASHER.hash(password)
    db.executemany("INSERT INTO users(id, email, password_hash, created_at, display_name, role) VALUES (?, ?, ?, ?, ?, ?)",
                   [(account, email, password_hash, stamp, name, role) for account, email, name, role in ACCOUNTS])
    db.execute("INSERT INTO demo_seed VALUES (1, ?)", (OWNER,))


def seed_demo_events_and_drafts(db, today, stamp):
    fixtures = (
        ("empty", "Open study hour", 0, "Study"),
        ("waiting", "Board game night", 1, "Game night"),
        ("ready", "Portfolio workshop", 3, "Workshop"),
        ("marketing", "Spring Mixer", 2, "Mixer"),
        ("complete", "Winter social", 5, "Social"),
        ("cancelled", "Guest speaker meetup", 4, "Speaker"),
    )
    last_day = today.replace(day=monthrange(today.year, today.month)[1])
    for state, name, days, event_type in fixtures:
        event_id = fixture_id(state)
        if db.execute("SELECT 1 FROM club_events WHERE id = ?", (event_id,)).fetchone():
            continue
        event_date = min(today + timedelta(days=days), last_day).isoformat()
        db.execute(
            "INSERT INTO club_events (id, name, event_date, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (event_id, name, event_date, stamp, stamp),
        )
        db.executemany("INSERT INTO event_checklist(event_id, item, completed_at) VALUES (?, ?, ?)", [
            (event_id, item, stamp if (state == "complete" and item in {"flyer", "instagram_post"}) or (state == "marketing" and item == "flyer") else None)
            for item in OFFSETS
        ])
        if state == "empty":
            continue
        db.execute(
            "UPDATE club_events SET director_id = ?, marketing_id = ?, event_time = '18:00', event_type = ?, "
            "description = ?, attendance_url = 'https://example.test/attendance', location = ?, "
            "speaker_na = 1, agenda_na = 1, food_na = 1 WHERE id = ?",
            (CORE_ID, CORE_ID if state == "marketing" else MARKETING_ID, event_type, f"Join the board for {name.lower()}. Bring a friend. Ask Morgan about setup.",
             "" if state == "waiting" else "Room 204", event_id),
        )
        if state == "cancelled":
            db.execute(
                "UPDATE club_events SET cancelled_at = ?, cancellation_reason = ? WHERE id = ?",
                (stamp, "The speaker is travelling.", event_id),
            )
        if state in {"ready", "complete"}:
            db.executemany(
                "INSERT INTO event_drafts(event_id, kind, text, state, updated_at) VALUES (?, ?, ?, ?, ?)",
                [(event_id, "caption", f"See you at {name.lower()} in Room 204!", "accepted", stamp),
                 (event_id, "flyer_notes", f"Use the event title and date for {name.lower()}.", "proposed", stamp)],
            )


def seed_demo_meetings(db, today):
    db.execute("INSERT OR IGNORE INTO club_president VALUES (1, ?)", (CORE_ID,))
    sunday = today + timedelta(days=(6 - today.weekday()) % 7)
    for label, title, first, local_time, location in (
        ("core", "Core board meeting", sunday, "17:00", "Room 204"),
        ("full", "Full board meeting", sunday + timedelta(days=7), "18:00", "Room 106"),
    ):
        series_id = fixture_id("meeting-" + label)
        inserted = db.execute("INSERT OR IGNORE INTO meeting_series(id) VALUES (?)", (series_id,))
        if not inserted.rowcount:
            continue
        insert_schedule(db, series_id, first, (first, title, local_time, location))
        if label == "core":
            db.execute("INSERT INTO meeting_changes VALUES (?, ?, NULL, NULL, 1)",
                       (series_id, first.isoformat()))
        else:
            db.execute("INSERT INTO meeting_changes VALUES (?, ?, ?, ?, 0)",
                       (series_id, first.isoformat(), (first + timedelta(days=1)).isoformat(), "18:30"))


def main(settings=None):
    password = os.getenv("CLUB_DEMO_PASSWORD", "")
    try:
        if not 12 <= len(password.encode("utf-8")) <= 1024:
            raise ValueError("Set CLUB_DEMO_PASSWORD to 12–1,024 UTF-8 bytes.")
        if settings is None and not os.getenv("DATABASE_PATH"):
            raise ValueError("Set DATABASE_PATH to a separate demo database.")
        settings = settings or Settings.from_env()
        settings.validate()
        with transaction(settings.database_path) as db:
            assert_demo_database_safe(db)
            migrate_club_schema(db, settings.join_code)
            stamp = utc_timestamp()
            seed_demo_accounts(db, password, stamp)
            today = club_today(None, settings.timezone)
            seed_demo_events_and_drafts(db, today, stamp)
            seed_demo_meetings(db, today)
    except (ValueError, RuntimeError) as exc:
        print(str(exc))
        return 1

    for _, email, _, _ in ACCOUNTS:
        print(email)
    print("Use the CLUB_DEMO_PASSWORD supplied when this database was first seeded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
