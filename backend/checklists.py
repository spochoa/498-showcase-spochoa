from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo


OFFSETS = {"flyer": 7, "instagram_post": 5, "story_before": 1, "story_day": 0}


def compute_checklist_dates(event_date):
    return {item: event_date - timedelta(days=days) for item, days in OFFSETS.items()}


def club_today(now, timezone_name):
    return (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(timezone_name)).date()


def checklist_status(due_date, completed_at, today):
    return {"due_date": due_date.isoformat(), "completed_at": completed_at,
            "late": completed_at is None and due_date < today}


def marketing_complete(checklist):
    return all(checklist[item]["completed_at"] is not None for item in ("flyer", "instagram_post"))
