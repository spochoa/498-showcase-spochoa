from fastapi.testclient import TestClient
import pytest

from test_auth import ORIGIN, make_app, signup


@pytest.fixture
def board(tmp_path):
    app = make_app(tmp_path)
    with TestClient(app) as client:
        client.headers.update(ORIGIN)
        yield client, signup(client).json()["user"]["id"]


def create(client, **values):
    response = client.post("/api/events", json={"name": "Game night", "event_date": "2026-11-20", **values})
    assert response.status_code == 201, response.text
    return response.json()


def details(account):
    return dict(director_id=account, marketing_id=account, event_time="18:00",
                event_type="Social", location="Room 3", description="Bring a game.",
                attendance_url="https://example.test/form", speaker_na=True, agenda_na=True, food_na=True)


def patch(client, event, **values):
    return client.patch(f"/api/events/{event['id']}", json={"expected_version": event["version"], **values})


def complete(client, event, version=None):
    return client.post(f"/api/events/{event['id']}/complete",
                       json={"expected_version": event["version"] if version is None else version})


def test_incomplete_event_can_be_saved(board):
    client, _ = board
    event = create(client)
    assert event["information_status"] == "Empty"
    assert "Location or Zoom link" in event["missing_fields"]


def test_na_choices_and_required_details(board):
    client, account = board
    event = create(client, **details(account))
    assert event["missing_fields"] == []
    assert patch(client, event, speaker="Guest").status_code == 400


def test_readiness_updates_after_edit(board):
    client, account = board
    event = create(client, **{**details(account), "location": ""})
    assert event["information_status"] == "Partly filled"
    assert patch(client, event, location="Room 3").json()["information_status"] == "Complete"


def test_stale_edit_rejected(board):
    client, _ = board
    event = create(client)
    assert patch(client, event, name="Updated").status_code == 200
    stale = patch(client, event, name="Older edit")
    assert stale.status_code == 409 and stale.json()["code"] == "stale_version"


def test_assignment_removed_without_deleting_event(board):
    client, _ = board
    member = signup(TestClient(client.app), "bob").json()["user"]["id"]
    event = create(client, director_id=member, marketing_id=member)
    assert client.delete(f"/api/accounts/{member}").status_code == 204
    saved = client.get(f"/api/events/{event['id']}").json()
    assert saved["director_id"] is None and saved["marketing_id"] is None
    assert saved["version"] == event["version"] + 1


def test_complete_marks_flyer_and_post_only(board):
    client, _ = board
    result = complete(client, create(client)).json()
    assert result["marketing_complete"]
    assert result["checklist"]["story_day"]["completed_at"] is None


def test_event_date_change_preserves_completed_work(board):
    client, _ = board
    event = complete(client, create(client)).json()
    moved = patch(client, event, event_date="2026-12-15").json()
    assert moved["checklist"]["flyer"] == {
        "due_date": "2026-12-08", "completed_at": event["checklist"]["flyer"]["completed_at"], "late": False,
    }


def test_core_only_event_delete(board):
    client, _ = board
    event = create(client)
    member = TestClient(client.app, headers=ORIGIN)
    signup(member, "bob")
    url = f"/api/events/{event['id']}"
    assert member.request("DELETE", url, json={"expected_version": event["version"]}).status_code == 403
    assert client.request("DELETE", url, json={"expected_version": event["version"]}).status_code == 204
    assert client.get(url).status_code == 404


def test_complete_requires_current_version_and_is_idempotent(board):
    client, _ = board
    event = create(client)
    assert client.post(f"/api/events/{event['id']}/complete", json={}).status_code == 400
    completed = complete(client, event).json()
    assert complete(client, event).status_code == 409
    assert complete(client, completed).json() == completed


def test_delete_requires_current_version(board):
    client, _ = board
    event = create(client)
    patch(client, event, name="New name")
    assert client.request("DELETE", f"/api/events/{event['id']}",
                          json={"expected_version": event["version"]}).status_code == 409


@pytest.mark.parametrize("values", [
    {"name": "x" * 201}, {"flyer_links": ["https://example.test"] * 6},
    {"attendance_url": "https://user:pass@example.test"}, {"event_date": "2026-02-31"},
    {"event_time": "24:00"}, {"speaker_na": 1}, {"description": "x" * 65536},
])
def test_event_input_limits(board, values):
    client, _ = board
    response = client.post("/api/events", json={"name": "Game night", "event_date": "2026-11-20", **values})
    assert response.status_code in (400, 413)


def test_calendar_pagination(board):
    client, _ = board
    first = create(client, event_date="2026-11-19")
    second = create(client)
    url = "/api/events?start=2026-11-01&end=2026-11-30&limit=1"
    page = client.get(url).json()
    assert page["events"][0]["id"] == first["id"]
    assert client.get(f"{url}&offset={page['next_offset']}").json()["events"][0]["id"] == second["id"]
    assert client.get("/api/events?start=2020-01-01&end=2026-11-01").status_code == 400


def test_food_readiness_requires_an_assignment_or_no_food(board):
    client, account = board
    event = create(client, **{**details(account), "food_na": False})
    assert event["missing_fields"] == ["Food"]
    assert patch(client, event, food_id="missing").status_code == 400
    assert patch(client, event, food_id=account, food_na=True).status_code == 400
    assigned = patch(client, event, food_id=account).json()
    assert assigned["missing_fields"] == []
    assert patch(client, assigned, food_id=None, food_na=True).json()["missing_fields"] == []


def test_all_set_requires_details_food_flyer_and_post_but_not_stories(board):
    client, account = board
    event = create(client, **{**details(account), "food_na": False})
    assert event["progress"] == {"done": 6, "total": 9}
    event = patch(client, event, food_na=True).json()
    assert event["board_stage"] == "Ready to make"
    assert not event["all_set"]
    event = client.put(f"/api/events/{event['id']}/checklist/flyer", json={
        "expected_version": event["version"], "completed": True,
    }).json()
    assert event["board_stage"] == "In marketing"
    event = complete(client, event).json()
    assert event["all_set"] and event["board_stage"] == "All set"
    assert event["progress"] == {"done": 9, "total": 9}
    assert event["checklist"]["story_day"]["completed_at"] is None
    assert not patch(client, event, food_na=False).json()["all_set"]


def test_either_role_can_cancel_and_restore_without_losing_event_work(board):
    core, _ = board
    member = TestClient(core.app, headers=ORIGIN)
    signup(member, "riley")
    event = complete(core, create(core)).json()
    url = f"/api/events/{event['id']}"
    response = member.post(url + "/cancel", json={"expected_version": event["version"], "reason": "Travel"})
    assert response.status_code == 200
    cancelled = response.json()
    assert cancelled["cancelled_at"] and cancelled["cancellation_reason"] == "Travel"
    assert cancelled["marketing_complete"]
    assert member.post(url + "/cancel", json={
        "expected_version": cancelled["version"], "reason": "Ignored",
    }).json() == cancelled
    restored = core.post(url + "/restore", json={"expected_version": cancelled["version"]}).json()
    assert restored["cancelled_at"] is None and restored["cancellation_reason"] == ""
    assert restored["checklist"] == event["checklist"]
    assert core.post(url + "/restore", json={"expected_version": restored["version"]}).json() == restored


def test_stale_cancel_preserves_latest_event(board):
    client, _ = board
    event = create(client)
    updated = patch(client, event, name="New name").json()
    url = f"/api/events/{event['id']}"
    assert client.post(url + "/cancel", json={"expected_version": event["version"]}).status_code == 409
    assert client.get(url).json() == updated
