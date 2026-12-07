"""Biweekly board schedules and exceptions keyed by their original local date."""

import os
import re
from collections import defaultdict
from datetime import date, time, timedelta
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request

from backend.auth import authorize_request, is_president, json_object, require_user
from backend.club_events import database_path, parse_date, request_today, require_version, validate_url
from backend.database import transaction

router = APIRouter(prefix="/api/meetings")


def initialize_president(path):
    email = os.getenv("CLUB_PRESIDENT_EMAIL", "").strip().lower()
    if not email:
        return
    with transaction(path) as db:
        if db.execute("SELECT 1 FROM club_president").fetchone():
            return
        account = db.execute("SELECT id FROM users WHERE email = ? AND role = 'core'", (email,)).fetchone()
        if not account:
            raise RuntimeError("CLUB_PRESIDENT_EMAIL must identify an existing core board account.")
        db.execute("INSERT INTO club_president VALUES (1, ?)", (account["id"],))


def meeting_time(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{2}:[0-9]{2}", value):
        try:
            return time.fromisoformat(value).isoformat(timespec="minutes")
        except ValueError:
            pass
    raise HTTPException(400, "Use a valid meeting time in HH:MM format.")


def read_schedule(payload):
    if set(payload) != {"title", "first_date", "meeting_time", "location"}:
        raise HTTPException(400, "Provide a meeting name, first date, time, and optional location.")
    title = payload["title"]
    location = payload["location"]
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 200:
        raise HTTPException(400, "Enter a meeting name of 1–200 characters.")
    if not isinstance(location, str) or len(location) > 2048:
        raise HTTPException(400, "Location must be at most 2,048 characters.")
    location = location.strip()
    if "://" in location:
        validate_url(location)
    return parse_date(payload["first_date"]), title.strip(), meeting_time(payload["meeting_time"]), location


def series_version(db, series_id):
    row = db.execute("SELECT version FROM meeting_series WHERE id = ?", (series_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Meeting schedule not found.")
    return row[0]


def insert_schedule(db, series_id, effective, schedule):
    first, title, local_time, location = schedule
    db.execute(
        "INSERT INTO meeting_schedules VALUES (?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(series_id, effective_date) DO UPDATE SET first_date = excluded.first_date, "
        "title = excluded.title, meeting_time = excluded.meeting_time, location = excluded.location",
        (series_id, effective.isoformat(), first.isoformat(), title, local_time, location),
    )


def schedule_at(db, series_id, day):
    return db.execute(
        "SELECT * FROM meeting_schedules WHERE series_id = ? AND effective_date <= ? "
        "ORDER BY effective_date DESC LIMIT 1", (series_id, day.isoformat()),
    ).fetchone()


def is_occurrence(schedule, day):
    if not schedule:
        return False
    delta = (day - date.fromisoformat(schedule["first_date"])).days
    return delta >= 0 and delta % 14 == 0


def occurrence(schedule, original, change, version):
    moved = bool(change and change["moved_date"])
    return {
        "id": schedule["series_id"], "version": version, "title": schedule["title"],
        "location": schedule["location"], "original_date": original,
        "original_time": schedule["meeting_time"], "date": change["moved_date"] if moved else original,
        "time": change["moved_time"] if moved else schedule["meeting_time"],
        "rescheduled": moved, "cancelled": bool(change and change["cancelled"]),
    }


def list_occurrences(db, start, end):
    versions = dict(db.execute("SELECT id, version FROM meeting_series"))
    schedules = defaultdict(list)
    for row in db.execute("SELECT * FROM meeting_schedules ORDER BY effective_date"):
        schedules[row["series_id"]].append(row)
    changes = {
        (row["series_id"], row["original_date"]): row for row in db.execute(
            "SELECT * FROM meeting_changes WHERE original_date BETWEEN ? AND ? OR moved_date BETWEEN ? AND ?",
            (start.isoformat(), end.isoformat(), start.isoformat(), end.isoformat()),
        )
    }
    meetings = []
    for series_id, revisions in schedules.items():
        for index, schedule in enumerate(revisions):
            first = date.fromisoformat(schedule["first_date"])
            lower = max(start, first, date.fromisoformat(schedule["effective_date"]))
            upper = end
            if index + 1 < len(revisions):
                upper = min(upper, date.fromisoformat(revisions[index + 1]["effective_date"]) - timedelta(days=1))
            for offset in range((first - lower).days % 14, (upper - lower).days + 1, 14):
                original = (lower + timedelta(days=offset)).isoformat()
                item = occurrence(schedule, original, changes.pop((series_id, original), None), versions[series_id])
                if start.isoformat() <= item["date"] <= end.isoformat():
                    meetings.append(item)
    for (series_id, original), change in changes.items():
        if change["moved_date"] and start.isoformat() <= change["moved_date"] <= end.isoformat():
            day = date.fromisoformat(original)
            schedule = schedule_at(db, series_id, day)
            if is_occurrence(schedule, day):
                meetings.append(occurrence(schedule, original, change, versions[series_id]))
    return sorted(meetings, key=lambda item: (item["date"], item["time"], item["title"], item["id"]))


@router.get("")
def list_meetings(request: Request, start: str = "", end: str = ""):
    first, last = parse_date(start), parse_date(end)
    if not 0 <= (last - first).days <= 366:
        raise HTTPException(400, "Choose a date range of at most 366 days.")
    with transaction(database_path(request), immediate=False) as db:
        can_manage = is_president(request, require_user(request)["id"], db)
        schedules = []
        if can_manage:
            schedules = [dict(row) for row in db.execute(
                "SELECT m.*, s.version FROM meeting_schedules m JOIN meeting_series s ON s.id = m.series_id "
                "WHERE m.effective_date = (SELECT MAX(r.effective_date) FROM meeting_schedules r "
                "WHERE r.series_id = m.series_id) ORDER BY m.title"
            )]
        return {"meetings": list_occurrences(db, first, last), "can_manage": can_manage,
                "schedules": schedules, "club_today": request_today(request)}


@router.post("", status_code=201)
async def create_series(request: Request):
    schedule = read_schedule(await json_object(request))
    if schedule[0] < request_today(request):
        raise HTTPException(400, "Choose today or a future first meeting date.")
    series_id = str(uuid4())
    with transaction(database_path(request)) as db:
        authorize_request(request, db)
        db.execute("INSERT INTO meeting_series(id) VALUES (?)", (series_id,))
        insert_schedule(db, series_id, schedule[0], schedule)
    return {"id": series_id, "version": 1}


@router.patch("/{id}")
async def change_series(id: str, request: Request):
    payload = await json_object(request)
    expected = payload.pop("expected_version", None)
    effective = parse_date(payload.pop("effective_date", None))
    schedule = read_schedule(payload)
    if effective <= request_today(request) or schedule[0] < effective:
        raise HTTPException(400, "Use a future effective date, with the first meeting on or after it.")
    with transaction(database_path(request)) as db:
        authorize_request(request, db)
        version = series_version(db, id)
        require_version(expected, version)
        db.execute("DELETE FROM meeting_schedules WHERE series_id = ? AND effective_date >= ?", (id, effective.isoformat()))
        insert_schedule(db, id, effective, schedule)
        # Drop overrides for slots the new cadence no longer contains.
        for row in db.execute(
            "SELECT original_date FROM meeting_changes WHERE series_id = ? AND original_date >= ?", (id, effective.isoformat()),
        ).fetchall():
            original = date.fromisoformat(row["original_date"])
            if original < schedule[0] or (original - schedule[0]).days % 14:
                db.execute("DELETE FROM meeting_changes WHERE series_id = ? AND original_date = ?", (id, row[0]))
        db.execute("UPDATE meeting_series SET version = version + 1 WHERE id = ?", (id,))
    return {"id": id, "version": version + 1}


@router.put("/{id}/occurrences/{day}")
async def change_occurrence(id: str, day: str, request: Request):
    original = parse_date(day)
    payload = await json_object(request)
    action = payload.get("action")
    fields = {"action", "expected_version"}
    if action == "move":
        fields |= {"date", "time"}
    if set(payload) != fields or action not in ("move", "cancel", "restore"):
        raise HTTPException(400, "Select move, cancel, or restore.")
    with transaction(database_path(request)) as db:
        authorize_request(request, db)
        version = series_version(db, id)
        require_version(payload["expected_version"], version)
        schedule = schedule_at(db, id, original)
        if not is_occurrence(schedule, original):
            raise HTTPException(404, "Meeting occurrence not found.")
        prior = db.execute("SELECT * FROM meeting_changes WHERE series_id = ? AND original_date = ?", (id, day)).fetchone()
        old = (prior["moved_date"], prior["moved_time"], prior["cancelled"]) if prior else (None, None, 0)
        moved_date, moved_time, cancelled = old
        if action == "move":
            moved_date = parse_date(payload["date"]).isoformat()
            moved_time = meeting_time(payload["time"])
            if (moved_date, moved_time) == (day, schedule["meeting_time"]):
                moved_date = moved_time = None
        else:
            cancelled = int(action == "cancel")
        if (moved_date, moved_time, cancelled) != old:
            db.execute(
                "INSERT INTO meeting_changes VALUES (?, ?, ?, ?, ?) ON CONFLICT(series_id, original_date) "
                "DO UPDATE SET moved_date = excluded.moved_date, moved_time = excluded.moved_time, cancelled = excluded.cancelled",
                (id, day, moved_date, moved_time, cancelled),
            )
            db.execute("UPDATE meeting_series SET version = version + 1 WHERE id = ?", (id,))
            version += 1
        return {"id": id, "version": version}


@router.put("/president", status_code=204)
async def transfer_presidency(request: Request):
    payload = await json_object(request)
    if set(payload) != {"user_id"} or not isinstance(payload["user_id"], str):
        raise HTTPException(400, "Choose a core board account.")
    with transaction(database_path(request)) as db:
        authorize_request(request, db)
        recipient = db.execute("SELECT 1 FROM users WHERE id = ? AND role = 'core'", (payload["user_id"],)).fetchone()
        if not recipient:
            raise HTTPException(400, "Choose an existing core board account.")
        db.execute("UPDATE club_president SET user_id = ? WHERE singleton = 1", (payload["user_id"],))
