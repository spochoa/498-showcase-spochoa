from fastapi.testclient import TestClient
import pytest

from backend.database import transaction
from scripts import seed_demo
from test_auth import ORIGIN, make_app, signup

DEMO_PASSWORD = "synthetic-seed-password"


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.setenv("CLUB_DEMO_PASSWORD", DEMO_PASSWORD)
    return make_app(tmp_path)


def seed(app):
    return seed_demo.main(app.state.settings)


def login(client, name, password=DEMO_PASSWORD):
    return client.post("/api/auth/login", headers=ORIGIN,
                       json={"email": f"{name}@example.test", "password": password})


def test_seed_empty_database(demo, capsys):
    assert seed(demo) == 0
    output = capsys.readouterr().out
    assert DEMO_PASSWORD not in output
    assert "morgan@example.test" in output
    with TestClient(demo) as client:
        assert login(client, "morgan").json()["user"]["role"] == "core"
        assert login(client, "riley").json()["user"]["role"] == "eboard"


def test_seed_has_each_state_and_sample_drafts(demo):
    assert seed(demo) == 0
    with TestClient(demo) as client:
        login(client, "riley")
        tasks = client.get("/api/my-tasks").json()["tasks"]
        assert [task["task_status"] for task in tasks] == ["Ready to make", "Waiting on info", "Complete"]
        assert tasks[-1]["all_set"]
        assert client.get("/api/my-tasks").json()["cancelled"][0]["name"] == "Guest speaker meetup"
        event = client.get(f"/api/events/{seed_demo.fixture_id('empty')}").json()
        assert event["information_status"] == "Empty"
        drafts = client.get(f"/api/events/{tasks[0]['id']}/drafts").json()["drafts"]
        assert drafts["caption"]["state"] == "accepted"


def test_seed_rerun_is_idempotent(demo):
    assert seed(demo) == seed(demo) == 0
    with transaction(demo.state.settings.database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM club_events").fetchone()[0] == 6
        assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 2


def test_real_or_unmarked_accounts_refused_without_changes(demo):
    with TestClient(demo) as client:
        signup(client)
        path = demo.state.settings.database_path
        original = path.read_bytes()
        assert seed(demo) == 1
        assert path.read_bytes() == original


def test_demo_database_rejects_signup(demo):
    assert seed(demo) == 0
    with TestClient(demo) as client:
        assert signup(client).status_code == 403


def test_missing_password_refused_without_writes(demo, monkeypatch):
    monkeypatch.delenv("CLUB_DEMO_PASSWORD")
    assert seed(demo) == 1
    assert not demo.state.settings.database_path.exists()


def test_rerun_preserves_edits_and_passwords(demo, monkeypatch):
    assert seed(demo) == 0
    event_id = seed_demo.fixture_id("ready")
    with TestClient(demo) as client:
        login(client, "morgan")
        changed = client.patch(f"/api/events/{event_id}", headers=ORIGIN,
                               json={"name": "Edited workshop", "expected_version": 1})
        assert changed.status_code == 200
        draft = client.put(f"/api/events/{event_id}/drafts/caption", headers=ORIGIN,
                           json={"text": "Edited caption", "expected_version": 1})
        assert draft.status_code == 200
        monkeypatch.setenv("CLUB_DEMO_PASSWORD", "a-different-password")
        assert seed(demo) == 0
        assert login(client, "morgan", "a-different-password").status_code == 401
        assert login(client, "morgan").status_code == 200
        assert client.get(f"/api/events/{event_id}").json() == changed.json()
        assert client.get(f"/api/events/{event_id}/drafts").json() == draft.json()
