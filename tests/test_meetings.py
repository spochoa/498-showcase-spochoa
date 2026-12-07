from datetime import date

from fastapi.testclient import TestClient

from backend import meetings
from backend.database import transaction
from test_auth import ORIGIN, make_app, signup


def check_range(client, start="2026-12-01", end="2026-12-31"):
    response = client.get("/api/meetings", params={"start": start, "end": end})
    assert response.status_code == 200
    return response.json()


def test_biweekly_meetings_exceptions_and_president_permissions(tmp_path, monkeypatch):
    monkeypatch.setattr(meetings, "request_today", lambda request: date(2026, 11, 30))
    app = make_app(tmp_path)
    with TestClient(app, headers=ORIGIN) as president:
        alice = signup(president).json()["user"]["id"]
        monkeypatch.setenv("CLUB_PRESIDENT_EMAIL", "alice@example.test")
        meetings.initialize_president(app.state.settings.database_path)
        member = TestClient(app, headers=ORIGIN)
        bob = signup(member, "bob").json()["user"]["id"]
        schedule = {"first_date": "2026-12-06", "title": "Core", "meeting_time": "17:00", "location": "Room 204"}
        assert member.post("/api/meetings", json=schedule).status_code == 403
        core = president.post("/api/meetings", json=schedule).json()
        full = president.post("/api/meetings", json={**schedule, "title": "Full", "first_date": "2026-12-13"})
        assert full.status_code == 201
        result = check_range(member)
        assert not result["can_manage"]
        assert [(item["date"], item["title"]) for item in result["meetings"]] == [
            ("2026-12-06", "Core"), ("2026-12-13", "Full"), ("2026-12-20", "Core"), ("2026-12-27", "Full"),
        ]
        url = f"/api/meetings/{core['id']}/occurrences/2026-12-06"
        move = {"action": "move", "expected_version": 1, "date": "2027-01-04", "time": "18:30"}
        assert member.put(url, json=move).status_code == 403
        assert president.put(url, json=move).status_code == 200
        assert not any(item["original_date"] == "2026-12-06" for item in check_range(member)["meetings"])
        moved = check_range(member, "2027-01-04", "2027-01-04")["meetings"]
        assert len(moved) == 1 and moved[0]["rescheduled"] and moved[0]["original_time"] == "17:00"
        assert president.put(url, json={"action": "cancel", "expected_version": 1}).status_code == 409
        assert president.put(url, json={"action": "cancel", "expected_version": 2}).status_code == 200
        assert check_range(member, "2027-01-04", "2027-01-04")["meetings"][0]["cancelled"]
        assert president.put(url, json={"action": "restore", "expected_version": 3}).status_code == 200
        assert not check_range(member, "2027-01-04", "2027-01-04")["meetings"][0]["cancelled"]
        assert president.put("/api/meetings/president", json={"user_id": bob}).status_code == 400
        assert president.post(f"/api/accounts/{bob}/promote").status_code == 200
        assert member.post("/api/meetings", json=schedule).status_code == 403
        assert president.delete(f"/api/accounts/{alice}").status_code == 409
        assert president.put("/api/meetings/president", json={"user_id": bob}).status_code == 204
        assert not check_range(president)["can_manage"] and check_range(member)["can_manage"]
        assert president.post("/api/meetings", json=schedule).status_code == 403


def test_series_edit_preserves_earlier_dates(tmp_path, monkeypatch):
    monkeypatch.setattr(meetings, "request_today", lambda request: date(2026, 11, 30))
    app = make_app(tmp_path)
    with TestClient(app, headers=ORIGIN) as president:
        alice = signup(president).json()["user"]["id"]
        with transaction(app.state.settings.database_path) as db:
            db.execute("INSERT INTO club_president VALUES (1, ?)", (alice,))
        schedule = {"first_date": "2026-12-06", "title": "Core", "meeting_time": "17:00", "location": ""}
        created = president.post("/api/meetings", json=schedule).json()
        changes = {**schedule, "first_date": "2026-12-21", "effective_date": "2026-12-20", "expected_version": 1}
        assert president.patch(f"/api/meetings/{created['id']}", json=changes).status_code == 200
        assert [item["date"] for item in check_range(president)["meetings"]] == ["2026-12-06", "2026-12-21"]
