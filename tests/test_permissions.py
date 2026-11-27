from fastapi.testclient import TestClient

from backend.auth import POLICIES
from test_auth import ORIGIN, make_app, signup


def test_route_policies_default_deny(tmp_path):
    app = make_app(tmp_path)

    @app.get("/api/unregistered")
    def unregistered():
        return {"should": "never appear"}

    with TestClient(app) as client:
        signup(client)
        assert client.get("/api/unregistered").status_code == 403


def test_all_api_routes_have_policy(tmp_path):
    app = make_app(tmp_path)
    routes = {(method, route.path) for route in app.routes if route.path.startswith("/api/")
              for method in route.methods}
    assert routes == set(POLICIES)


def test_role_matrix(tmp_path):
    app = make_app(tmp_path)
    with TestClient(app) as core:
        member = TestClient(app)
        anonymous = TestClient(app)
        signup(core)
        account = signup(member, "bob").json()["user"]
        for (method, template), role in POLICIES.items():
            if role == "public":
                continue
            url = template.replace("{id}", account["id"]).replace("{item}", "flyer").replace("{kind}", "caption")
            assert anonymous.request(method, url, headers=ORIGIN).status_code == 401
            if role == "core":
                assert member.request(method, url, headers=ORIGIN).status_code == 403
        assert member.get("/api/accounts").status_code == 200


def test_mutations_require_same_origin(tmp_path):
    with TestClient(make_app(tmp_path)) as client:
        assert client.post("/api/auth/signup", json={}).status_code == 403
        signup(client)
        assert client.put("/api/club/join-code", headers={"Origin": "https://example.test"}, json={}).status_code == 403


def test_removed_account_sessions_rejected(tmp_path):
    app = make_app(tmp_path)
    with TestClient(app) as core:
        signup(core)
        member = TestClient(app)
        account = signup(member, "bob").json()["user"]
        assert core.delete(f"/api/accounts/{account['id']}", headers=ORIGIN).status_code == 204
        assert member.get("/api/session").status_code == 401


def test_last_core_cannot_be_removed(tmp_path):
    with TestClient(make_app(tmp_path)) as client:
        account = signup(client).json()["user"]
        assert client.delete(f"/api/accounts/{account['id']}", headers=ORIGIN).status_code == 409
