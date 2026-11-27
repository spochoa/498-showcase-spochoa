from test_auth import signup
from test_club_events import board, complete, create, details, patch

from fastapi.testclient import TestClient


def tasks(client):
    return client.get("/api/my-tasks").json()["tasks"]


def test_assigned_incomplete_event_appears_immediately(board):
    client, account = board
    event = create(client, marketing_id=account)
    assert tasks(client)[0]["id"] == event["id"]
    assert tasks(client)[0]["task_status"] == "Waiting on info"


def test_ready_waiting_complete_order(board):
    client, account = board
    complete(client, create(client, marketing_id=account))
    create(client, marketing_id=account)
    create(client, **details(account))
    assert [item["task_status"] for item in tasks(client)] == ["Ready to make", "Waiting on info", "Complete"]


def test_exact_missing_fields_and_director(board):
    client, account = board
    create(client, **{**details(account), "location": ""})
    item = tasks(client)[0]
    assert item["director_name"] == "alice"
    assert item["missing_fields"] == ["Location or Zoom link"]


def test_other_members_tasks_not_returned(board):
    client, account = board
    member = TestClient(client.app)
    signup(member, "bob")
    create(client, marketing_id=account)
    assert tasks(member) == []


def test_readiness_changes_without_handoff(board):
    client, account = board
    event = create(client, **{**details(account), "location": ""})
    assert tasks(client)[0]["task_status"] == "Waiting on info"
    patch(client, event, location="Room 3")
    assert tasks(client)[0]["task_status"] == "Ready to make"


def test_complete_precedes_missing_info(board):
    client, account = board
    complete(client, create(client, marketing_id=account))
    assert tasks(client)[0]["missing_fields"]
    assert tasks(client)[0]["task_status"] == "Complete"


def test_optional_links_do_not_change_empty_readiness(board):
    client, _ = board
    assert create(client, flyer_links=["https://example.test"])["information_status"] == "Empty"


def test_recent_cancellations_have_a_separate_assignee_only_section(board):
    from datetime import datetime, timedelta, timezone
    from backend.database import transaction

    client, account = board
    recent = create(client, marketing_id=account)
    old = create(client, marketing_id=account)
    unassigned = create(client)
    for event in (recent, old, unassigned):
        assert client.post(f"/api/events/{event['id']}/cancel", json={
            "expected_version": event["version"],
        }).status_code == 200
    stamp = (datetime.now(timezone.utc) - timedelta(days=7, seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with transaction(client.app.state.settings.database_path) as db:
        db.execute("UPDATE club_events SET cancelled_at = ? WHERE id = ?", (stamp, old["id"]))
    payload = client.get("/api/my-tasks").json()
    assert payload["tasks"] == []
    assert [(event["id"], event["task_status"]) for event in payload["cancelled"]] == [(recent["id"], "Cancelled")]
    version = payload["cancelled"][0]["version"]
    assert client.post(f"/api/events/{recent['id']}/restore", json={"expected_version": version}).status_code == 200
    payload = client.get("/api/my-tasks").json()
    assert payload["cancelled"] == []
    assert [event["id"] for event in payload["tasks"]] == [recent["id"]]
