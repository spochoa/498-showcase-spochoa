import json
import re
from datetime import date, time, timedelta
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response

from backend.auth import authorize_request, json_object
from backend.checklists import OFFSETS, checklist_status, club_today, compute_checklist_dates, marketing_complete
from backend.database import transaction, utc_timestamp

router = APIRouter(prefix="/api/events")

TEXT_LIMITS = {
    "name": 200, "event_type": 100, "location": 1000, "description": 4000,
    "speaker": 4000, "attendance_url": 2048, "agenda_url": 2048,
}
ACCOUNTS = ("director_id", "marketing_id", "food_id")
FLAGS = ("speaker_na", "agenda_na", "food_na")
FIELDS = (*TEXT_LIMITS, *ACCOUNTS, *FLAGS, "event_date", "event_time", "flyer_links")
READINESS = (
    ("director_id", "Director in charge"), ("event_time", "Time"),
    ("event_type", "Event type"), ("location", "Location or Zoom link"),
    ("description", "Description"), ("attendance_url", "Attendance Google Form link"),
    ("speaker", "Speaker"), ("agenda_url", "Agenda link"), ("marketing_id", "Marketing member"), ("food_id", "Food"),
)
NA_FIELDS = {"speaker": "speaker_na", "agenda_url": "agenda_na", "food_id": "food_na"}


def parse_date(value):
    try:
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(400, "Use a valid date in YYYY-MM-DD format.") from exc


def validate_url(value):
    if not isinstance(value, str) or len(value) > 2048 or any(char.isspace() or ord(char) < 32 for char in value):
        raise HTTPException(400, "Enter a valid HTTP or HTTPS link.")
    try:
        parsed = urlsplit(value)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                or parsed.username is not None or parsed.password is not None
                or "\\" in parsed.netloc):
            raise ValueError
        _ = parsed.port
    except ValueError as exc:
        raise HTTPException(400, "Enter a valid HTTP or HTTPS link.") from exc
    return value


def validate_event_payload(payload, db, existing=None):
    if set(payload) - set(FIELDS):
        raise HTTPException(400, "Unexpected event fields.")
    data = {field: existing[field] for field in FIELDS} if existing else {
        **dict.fromkeys(TEXT_LIMITS, ""), **dict.fromkeys(ACCOUNTS),
        **dict.fromkeys(FLAGS, False), "event_date": "", "event_time": None, "flyer_links": [],
    }
    data.update(payload)
    for field, limit in TEXT_LIMITS.items():
        value = data[field]
        if not isinstance(value, str) or len(value) > limit:
            raise HTTPException(400, f"{field.replace('_', ' ').capitalize()} must be at most {limit} characters.")
        data[field] = value.strip()
    if not data["name"]:
        raise HTTPException(400, "Enter an event name.")
    if parse_date(data["event_date"]) < date.min + timedelta(days=7):
        raise HTTPException(400, "Event date is too early to compute deadlines.")
    event_time = data["event_time"]
    if event_time not in ("", None):
        try:
            if not isinstance(event_time, str) or not re.fullmatch(r"[0-9]{2}:[0-9]{2}", event_time):
                raise ValueError
            time.fromisoformat(event_time)
        except ValueError as exc:
            raise HTTPException(400, "Use a valid time in HH:MM format.") from exc
    data["event_time"] = event_time or None

    for field in ACCOUNTS:
        account = data[field]
        if account is not None and (
            not isinstance(account, str) or not db.execute("SELECT 1 FROM users WHERE id = ?", (account,)).fetchone()
        ):
            raise HTTPException(400, "Choose an existing board account.")
    for field, flag in NA_FIELDS.items():
        if type(data[flag]) is not bool or (data[flag] and data[field]):
            raise HTTPException(400, "Choose either an assignment or No food, and either details or Not applicable for speaker and agenda.")
    for field in ("attendance_url", "agenda_url"):
        if data[field]:
            validate_url(data[field])
    links = data["flyer_links"]
    if not isinstance(links, list) or len(links) > 5:
        raise HTTPException(400, "Enter up to five extra flyer links.")
    data["flyer_links"] = [validate_url(value) for value in links]
    return data


def get_event_record(db, event_id):
    row = db.execute("SELECT * FROM club_events WHERE id = ?", (event_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Event not found.")
    event = dict(row)
    event["flyer_links"] = json.loads(event["flyer_links"])
    for flag in FLAGS:
        event[flag] = bool(event[flag])
    return event


def missing_event_fields(event):
    fields = [label for key, label in (("name", "Event name"), ("event_date", "Event date")) if not event[key]]
    return fields + [label for key, label in READINESS if not event[key] and not event.get(NA_FIELDS.get(key))]


def information_status(event, missing):
    if not missing:
        return "Complete"
    if any(event[key] or event.get(NA_FIELDS.get(key)) for key, _ in READINESS):
        return "Partly filled"
    return "Empty"


PROGRESS_GROUPS = (
    ("Event name", "Event date", "Time", "Event type"),
    ("Director in charge", "Marketing member"),
    ("Location or Zoom link",),
    ("Description",),
    ("Attendance Google Form link",),
    ("Speaker", "Agenda link"),
    ("Food",),
)


def marketing_progress(missing, checklist):
    done = sum(not set(group).intersection(missing) for group in PROGRESS_GROUPS)
    return {
        "done": done + sum(checklist[key]["completed_at"] is not None for key in ("flyer", "instagram_post")),
        "total": len(PROGRESS_GROUPS) + 2,
    }


def serialize_event(db, event, today):
    deadlines = compute_checklist_dates(date.fromisoformat(event["event_date"]))
    checklist = {
        row["item"]: checklist_status(deadlines[row["item"]], row["completed_at"], today)
        for row in db.execute("SELECT item, completed_at FROM event_checklist WHERE event_id = ?", (event["id"],))
    }
    missing = missing_event_fields(event)
    director = db.execute("SELECT display_name FROM users WHERE id = ?", (event["director_id"],)).fetchone()
    marketing_done = marketing_complete(checklist)
    all_set = not missing and marketing_done
    progress = marketing_progress(missing, checklist)
    stage = (
        "Needs info" if missing else "All set" if all_set
        else "In marketing" if progress["done"] == progress["total"] - 1 else "Ready to make"
    )
    return {
        **event, "checklist": checklist, "marketing_complete": marketing_done,
        "all_set": all_set, "board_stage": stage, "progress": progress,
        "days_until": (date.fromisoformat(event["event_date"]) - today).days,
        "missing_fields": missing, "information_status": information_status(event, missing),
        "director_name": director[0] if director else None,
    }


def request_today(request):
    return club_today(None, request.app.state.settings.timezone)


def require_version(value, actual, *, allow_zero=False):
    if type(value) is not int or value < (0 if allow_zero else 1):
        raise HTTPException(400, "An expected version is required.")
    if value != actual:
        raise HTTPException(409, {"code": "stale_version", "current_version": actual,
                                  "error": "This record has changed. Review the latest version."})


def database_path(request):
    return request.app.state.settings.database_path


def read_serialized(db, event_id, request):
    return serialize_event(db, get_event_record(db, event_id), request_today(request))


@router.post("", status_code=201)
async def create_event(request: Request):
    payload = await json_object(request)
    with transaction(database_path(request)) as db:
        authorize_request(request, db)
        data = validate_event_payload(payload, db)
        event_id = str(uuid4())
        stamp = utc_timestamp()
        data.update(id=event_id, created_at=stamp, updated_at=stamp, flyer_links=json.dumps(data["flyer_links"]))
        db.execute(
            f"INSERT INTO club_events ({', '.join(data)}) VALUES ({', '.join(':' + key for key in data)})", data
        )
        db.executemany("INSERT INTO event_checklist(event_id,item) VALUES (?,?)",
                       [(event_id, item) for item in OFFSETS])
        return read_serialized(db, event_id, request)


@router.get("")
def list_events(request: Request, start: str = "", end: str = "", limit: int = Query(100, ge=1, le=500),
                offset: int = Query(0, ge=0, le=2**31 - 1)):
    span = (parse_date(end) - parse_date(start)).days
    if not 0 <= span <= 366:
        raise HTTPException(400, "Choose a calendar range of at most 366 days.")
    with transaction(database_path(request), immediate=False) as db:
        rows = db.execute(
            "SELECT id FROM club_events WHERE event_date BETWEEN ? AND ? ORDER BY event_date, id LIMIT ? OFFSET ?",
            (start, end, limit + 1, offset),
        ).fetchall()
        return {"events": [read_serialized(db, row["id"], request) for row in rows[:limit]],
                "next_offset": offset + limit if len(rows) > limit else None, "club_today": request_today(request)}


@router.get("/{id}")
def get_event(id: str, request: Request):
    with transaction(database_path(request), immediate=False) as db:
        return read_serialized(db, id, request)


@router.patch("/{id}")
async def update_event(id: str, request: Request):
    payload = await json_object(request)
    with transaction(database_path(request)) as db:
        authorize_request(request, db)
        event = get_event_record(db, id)
        require_version(payload.pop("expected_version", None), event["version"])
        data = validate_event_payload(payload, db, event)
        data["flyer_links"] = json.dumps(data["flyer_links"])
        db.execute(
            f"UPDATE club_events SET {', '.join(f'{key} = :{key}' for key in data)}, "
            "version = version + 1, updated_at = :stamp WHERE id = :id",
            {**data, "stamp": utc_timestamp(), "id": id},
        )
        return read_serialized(db, id, request)


def change_checklist(request, event_id, version, items, completed):
    with transaction(database_path(request)) as db:
        authorize_request(request, db)
        event = get_event_record(db, event_id)
        require_version(version, event["version"])
        stamp = utc_timestamp()
        changed = 0
        for item in items:
            predicate = "IS NULL" if completed else "IS NOT NULL"
            changed += db.execute(
                f"UPDATE event_checklist SET completed_at = ? WHERE event_id = ? AND item = ? AND completed_at {predicate}",
                (stamp if completed else None, event_id, item),
            ).rowcount
        if changed:
            db.execute("UPDATE club_events SET version = version + 1, updated_at = ? WHERE id = ?", (stamp, event_id))
        return read_serialized(db, event_id, request)


@router.put("/{id}/checklist/{item}")
async def set_checklist_item(id: str, item: str, request: Request):
    if item not in OFFSETS:
        raise HTTPException(404, "Checklist item not found.")
    payload = await json_object(request)
    if set(payload) != {"expected_version", "completed"} or type(payload["completed"]) is not bool:
        raise HTTPException(400, "Provide a version and completion state.")
    return change_checklist(request, id, payload["expected_version"], (item,), payload["completed"])


@router.post("/{id}/complete")
async def complete_marketing(id: str, request: Request):
    payload = await json_object(request)
    if set(payload) != {"expected_version"}:
        raise HTTPException(400, "Provide an expected event version.")
    return change_checklist(request, id, payload["expected_version"], ("flyer", "instagram_post"), True)


@router.delete("/{id}", status_code=204)
async def delete_event(id: str, request: Request):
    payload = await json_object(request)
    if set(payload) != {"expected_version"}:
        raise HTTPException(400, "Provide an expected event version.")
    with transaction(database_path(request)) as db:
        authorize_request(request, db)
        require_version(payload["expected_version"], get_event_record(db, id)["version"])
        db.execute("DELETE FROM club_events WHERE id = ?", (id,))
    return Response(status_code=204)


def update_cancellation(request, event_id, version, cancelled, reason=""):
    with transaction(database_path(request)) as db:
        authorize_request(request, db)
        event = get_event_record(db, event_id)
        require_version(version, event["version"])
        if bool(event["cancelled_at"]) != cancelled:
            stamp = utc_timestamp()
            db.execute(
                "UPDATE club_events SET cancelled_at = ?, cancellation_reason = ?, "
                "version = version + 1, updated_at = ? WHERE id = ?",
                (stamp if cancelled else None, reason if cancelled else "", stamp, event_id),
            )
        return read_serialized(db, event_id, request)


@router.post("/{id}/cancel")
async def cancel_event(id: str, request: Request):
    payload = await json_object(request)
    reason = payload.get("reason", "")
    if set(payload) - {"expected_version", "reason"} or not isinstance(reason, str) or len(reason) > 1000:
        raise HTTPException(400, "Enter a cancellation reason of at most 1,000 characters.")
    try:
        reason.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise HTTPException(400, "Enter a valid cancellation reason.") from exc
    return update_cancellation(request, id, payload.get("expected_version"), True, reason.strip())


@router.post("/{id}/restore")
async def restore_event(id: str, request: Request):
    payload = await json_object(request)
    if set(payload) != {"expected_version"}:
        raise HTTPException(400, "Provide an expected event version.")
    return update_cancellation(request, id, payload["expected_version"], False)
