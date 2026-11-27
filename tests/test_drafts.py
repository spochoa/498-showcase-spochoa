import asyncio

from fastapi.testclient import TestClient
import pytest

from backend import toolkit
from test_auth import ORIGIN, signup
from test_club_events import board, create, patch


def path(event, suffix=""):
    return f"/api/events/{event['id']}/drafts{suffix}"


def generate(client, event, **payload):
    return client.post(path(event, "/generate"), json={
        "expected_versions": {"caption": 0, "flyer_notes": 0}, **payload,
    })


def edit(client, event, text="Original", expected=0):
    return client.put(path(event, "/caption"), json={"text": text, "expected_version": expected})


@pytest.fixture
def model(monkeypatch):
    calls = []

    async def reply(settings, event, kinds, note=""):
        calls.append((kinds, note))
        return {kind: f"Synthetic {kind}" for kind in kinds}

    monkeypatch.setattr(toolkit, "request_draft_text", reply)
    return calls


def test_generate_requested_fields_only(board, model):
    client, _ = board
    event = create(client)
    assert set(generate(client, event).json()["drafts"]) == {"caption", "flyer_notes"}
    assert len(model) == 1


def test_accept_edit_redo_are_independent(board, model):
    client, _ = board
    event = create(client)
    generate(client, event)
    accepted = client.post(path(event, "/caption/accept"), json={"expected_version": 1}).json()["drafts"]
    assert accepted["caption"]["state"] == "accepted"
    edited = edit(client, event, "Edited", 2).json()["drafts"]
    assert edited["caption"]["state"] == "edited"
    redone = client.post(path(event, "/caption/redo"), json={
        "expected_versions": {"caption": 3}, "confirm_replace": True,
    }).json()["drafts"]
    assert redone["caption"]["state"] == "proposed"
    assert redone["flyer_notes"] == accepted["flyer_notes"]


def test_redo_note_and_selected_kind(board, model):
    client, _ = board
    event = create(client)
    response = client.post(path(event, "/agenda/redo"), json={
        "note": "Keep it short", "expected_versions": {"agenda": 0},
    })
    assert response.status_code == 200 and model == [(("agenda",), "Keep it short")]


def test_failed_generate_preserves_previous_text(board, monkeypatch):
    client, _ = board
    event = create(client)
    edit(client, event)

    async def fail(*args):
        raise toolkit.ToolkitDraftError("Try again.")

    monkeypatch.setattr(toolkit, "request_draft_text", fail)
    response = generate(client, event, expected_versions={"caption": 1, "flyer_notes": 0}, confirm_replace=True)
    assert response.status_code == 503
    assert client.get(path(event)).json()["drafts"]["caption"]["text"] == "Original"


def test_missing_key_leaves_event_routes_working(board):
    client, _ = board
    event = create(client)
    assert generate(client, event).status_code == 503
    assert client.get(f"/api/events/{event['id']}").status_code == 200


@pytest.mark.parametrize("change", ["edit", "delete", "draft"])
def test_concurrent_changes_preserved(board, monkeypatch, change):
    client, _ = board
    event = create(client)

    def update_concurrently():
        if change == "edit":
            assert patch(client, event, name="Newer name").status_code == 200
        elif change == "delete":
            assert client.request("DELETE", f"/api/events/{event['id']}",
                                  json={"expected_version": 1}).status_code == 204
        else:
            assert edit(client, event, "Newer draft").status_code == 200
    async def reply(_settings, _event, kinds, _note):
        await asyncio.to_thread(update_concurrently)
        return {kind: "Older response" for kind in kinds}

    monkeypatch.setattr(toolkit, "request_draft_text", reply)
    assert generate(client, event).status_code == (404 if change == "delete" else 409)
    if change != "delete":
        drafts = client.get(path(event)).json()["drafts"]
        assert "flyer_notes" not in drafts
        if change == "draft":
            assert drafts["caption"]["text"] == "Newer draft"


def test_removed_session_cannot_save_response(board, monkeypatch):
    core, _ = board
    event = create(core)
    member = TestClient(core.app, headers=ORIGIN)
    member_id = signup(member, "bob").json()["user"]["id"]

    async def reply(_settings, _event, kinds, _note):
        assert core.delete(f"/api/accounts/{member_id}").status_code == 204
        return {kind: "Discard" for kind in kinds}

    monkeypatch.setattr(toolkit, "request_draft_text", reply)
    assert generate(member, event).status_code == 401
    assert core.get(path(event)).json()["drafts"] == {}


def test_drafts_never_change_event_dates_or_completion(board, model):
    client, _ = board
    event = create(client)
    generate(client, event)
    assert client.get(f"/api/events/{event['id']}").json() == event


def test_replacement_requires_version_bound_confirmation_before_call(board, model):
    client, _ = board
    event = create(client)
    edit(client, event)
    versions = {"caption": 1, "flyer_notes": 0}
    assert generate(client, event, expected_versions=versions).json()["code"] == "confirmation_required"
    assert client.post(path(event, "/caption/redo"), json={
        "expected_versions": {"caption": 1},
    }).json()["code"] == "confirmation_required"
    edit(client, event, "Newer draft", 1)
    assert generate(client, event, expected_versions=versions, confirm_replace=True).json()["code"] == "stale_version"
    assert model == []
    assert generate(client, event, expected_versions={**versions, "caption": 2}, confirm_replace=True).status_code == 200


def test_manual_creation_and_missing_accept(board):
    client, _ = board
    event = create(client)
    assert client.post(path(event, "/caption/accept"), json={"expected_version": 1}).status_code == 404
    assert edit(client, event).json()["drafts"]["caption"]["state"] == "edited"
    assert edit(client, event).status_code == 409


def test_event_edit_does_not_regenerate_drafts(board, model):
    client, _ = board
    event = create(client)
    drafts = edit(client, event).json()
    patch(client, event, location="Different room")
    assert client.get(path(event)).json() == drafts
    assert model == []
