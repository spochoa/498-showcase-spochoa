from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from backend.database import transaction
from backend.main import create_app
from backend.settings import Settings

ORIGIN = {"Origin": "http://testserver"}
PASSWORD = "synthetic-test-password"
JOIN_CODE = "synthetic-join-code"


def make_app(path):
    return create_app(Settings(path / "test.sqlite3", path, join_code=JOIN_CODE, session_secret="x" * 32))


def signup(client, name="alice", **fields):
    return client.post("/api/auth/signup", headers=ORIGIN, json={
        "email": f"{name}@example.test", "password": PASSWORD,
        "display_name": name, "join_code": JOIN_CODE, **fields,
    })


def test_join_code_required(tmp_path):
    with TestClient(make_app(tmp_path)) as client:
        assert signup(client, join_code="incorrect-code").status_code == 403
        assert signup(client, join_code=None).status_code == 400


def test_first_signup_is_core_and_next_is_eboard(tmp_path):
    with TestClient(make_app(tmp_path)) as client:
        assert signup(client).json()["user"]["role"] == "core"
        assert signup(client, "bob").json()["user"]["role"] == "eboard"


def test_concurrent_signup_has_one_first_core(tmp_path):
    app = make_app(tmp_path)
    with TestClient(app), ThreadPoolExecutor(max_workers=2) as pool:
        def create(name):
            return signup(TestClient(app), name).json()["user"]["role"]
        assert sorted(pool.map(create, ("alice", "bob"))) == ["core", "eboard"]


def test_signup_cannot_choose_role(tmp_path):
    with TestClient(make_app(tmp_path)) as client:
        assert signup(client, role="core").status_code == 400


def test_login_logout_and_session_expiry(tmp_path):
    app = make_app(tmp_path)
    with TestClient(app) as client:
        assert signup(client).status_code == 201
        assert client.post("/api/auth/logout", headers=ORIGIN).status_code == 204
        assert client.get("/api/session").status_code == 401
        assert client.post("/api/auth/login", headers=ORIGIN, json={
            "email": "ALICE@example.test", "password": PASSWORD,
        }).status_code == 200
        assert client.get("/api/session").status_code == 200
        with transaction(app.state.settings.database_path) as db:
            db.execute("UPDATE sessions SET expires_at = 0")
        assert client.get("/api/session").status_code == 401


def test_current_role_read_from_database(tmp_path):
    app = make_app(tmp_path)
    with TestClient(app) as core:
        signup(core)
        member = TestClient(app)
        account = signup(member, "bob").json()["user"]
        assert core.post(f"/api/accounts/{account['id']}/promote", headers=ORIGIN).status_code == 200
        assert member.get("/api/session").json()["user"]["role"] == "core"


def test_join_code_rotation(tmp_path):
    with TestClient(make_app(tmp_path)) as client:
        signup(client)
        assert client.put("/api/club/join-code", headers=ORIGIN, json={"join_code": "another-fake-code"}).status_code == 204
        assert client.get("/api/session").status_code == 200
        assert signup(client, "bob").status_code == 403
        assert signup(client, "bob", join_code="another-fake-code").status_code == 201


def test_argon2_work_runs_off_event_loop_without_write_lock(tmp_path, monkeypatch):
    import sqlite3
    import threading

    from backend import auth

    app = make_app(tmp_path)
    loop_threads = []
    work = []
    parse_body = auth.json_object
    hasher = auth.PASSWORD_HASHER

    async def record_loop(request):
        loop_threads.append(threading.get_ident())
        return await parse_body(request)

    def check_worker(operation):
        worker_thread = threading.get_ident()
        with sqlite3.connect(app.state.settings.database_path, timeout=0) as db:
            db.execute("BEGIN IMMEDIATE")
        work.append((operation, worker_thread))

    class ObservedHasher:
        def hash(self, plaintext):
            check_worker("hash")
            return hasher.hash(plaintext)

        def verify(self, digest, plaintext):
            check_worker("verify")
            return hasher.verify(digest, plaintext)

    monkeypatch.setattr(auth, "json_object", record_loop)
    monkeypatch.setattr(auth, "PASSWORD_HASHER", ObservedHasher())
    with TestClient(app) as client:
        assert signup(client).status_code == 201
        assert client.post("/api/auth/login", headers=ORIGIN, json={
            "email": "alice@example.test", "password": PASSWORD,
        }).status_code == 200

    assert [operation for operation, _ in work] == ["verify", "hash", "verify"]
    assert len(loop_threads) == 2
    assert all(thread not in loop_threads for _, thread in work)


def test_signup_rechecks_join_code_after_verification(tmp_path, monkeypatch):
    from backend import auth

    app = make_app(tmp_path)
    real_verify = auth.verify_secret

    def verify_then_rotate(digest, plaintext):
        valid = real_verify(digest, plaintext)
        with transaction(app.state.settings.database_path) as db:
            db.execute("UPDATE club_settings SET join_code_hash = ?",
                       (auth.PASSWORD_HASHER.hash("new-synthetic-join-code"),))
        return valid

    monkeypatch.setattr(auth, "verify_secret", verify_then_rotate)
    with TestClient(app) as client:
        assert signup(client).status_code == 403
        assert client.get("/api/session").status_code == 401


def test_login_rechecks_account_after_verification(tmp_path, monkeypatch):
    from backend import auth

    app = make_app(tmp_path)
    real_verify = auth.verify_secret

    def verify_then_remove(digest, plaintext):
        valid = real_verify(digest, plaintext)
        with transaction(app.state.settings.database_path) as db:
            db.execute("DELETE FROM users WHERE email = 'bob@example.test'")
        return valid

    with TestClient(app) as client:
        assert signup(client).status_code == 201
        assert signup(client, "bob").status_code == 201
        login_client = TestClient(app)
        monkeypatch.setattr(auth, "verify_secret", verify_then_remove)
        assert login_client.post("/api/auth/login", headers=ORIGIN, json={
            "email": "bob@example.test", "password": PASSWORD,
        }).status_code == 401
        assert login_client.get("/api/session").status_code == 401
