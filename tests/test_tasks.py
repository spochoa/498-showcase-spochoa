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
