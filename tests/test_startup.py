import sys

from fastapi.testclient import TestClient

from backend.main import create_app
from test_auth import make_app


def test_startup_without_toolkit_key(tmp_path, monkeypatch):
    monkeypatch.delenv("UMGPT_TOOLKIT_API_KEY", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "club.db"))
    monkeypatch.setenv("CLUB_JOIN_CODE", "fake-join-code")
    monkeypatch.setenv("SESSION_SECRET", "x" * 32)
    with TestClient(create_app()) as client:
        assert client.get("/").status_code == 200
        assert client.get("/api/session").status_code == 401


def test_club_app_has_no_legacy_routes_or_runtime_imports(tmp_path):
    with TestClient(make_app(tmp_path)) as client:
        assert client.get("/api/agents").status_code == 404
        assert not {"backend.agents", "backend.scheduler", "backend.containers"}.intersection(sys.modules)
