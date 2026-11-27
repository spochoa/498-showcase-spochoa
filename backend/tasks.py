from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Request

from backend.auth import require_user
from backend.club_events import database_path, read_serialized
from backend.database import transaction

router = APIRouter()


def task_status(event):
    if event["marketing_complete"]:
        return "Complete"
    return "Waiting on info" if event["missing_fields"] else "Ready to make"


def sort_tasks(tasks):
    order = {"Ready to make": 0, "Waiting on info": 1, "Complete": 2}
    return sorted(tasks, key=lambda task: (order[task["task_status"]], task["event_date"], task["id"]))


@router.get("/api/my-tasks")
def list_my_tasks(request: Request):
    account = require_user(request)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat(timespec="seconds").replace("+00:00", "Z")
    with transaction(database_path(request), immediate=False) as db:
        events = [
            read_serialized(db, row["id"], request)
            for row in db.execute(
                "SELECT id FROM club_events WHERE marketing_id = ? AND (cancelled_at IS NULL OR cancelled_at > ?)",
                (account["id"], cutoff),
            )
        ]
        active, cancelled = [], []
        for event in events:
            if event["cancelled_at"]:
                event["task_status"] = "Cancelled"
                cancelled.append(event)
            else:
                event["task_status"] = task_status(event)
                active.append(event)
        cancelled.sort(key=lambda event: (event["cancelled_at"], event["id"]), reverse=True)
        return {"tasks": sort_tasks(active), "cancelled": cancelled}
