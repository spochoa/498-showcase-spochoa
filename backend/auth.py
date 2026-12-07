from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
import uuid
from datetime import datetime, timedelta, timezone

from anyio import CapacityLimiter, to_thread
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, HTTPException, Request, Response

from backend.database import transaction, utc_timestamp
from backend.settings import Settings


router = APIRouter(prefix="/api/auth")
COOKIE_NAME = "club_hub_session"
PASSWORD_HASHER = PasswordHasher()
PASSWORD_WORKERS = CapacityLimiter(4)
# A synthetic digest keeps the missing-account check on the same Argon2 path.
DUMMY_PASSWORD_HASH = (
    '$argon2id$v=19$m=65536,t=3,p=4$gXEhhiDKVlcfNqF7wQytWg$yUrUQiQy8B34Mwo2xYpUVbjX7u0lmUB3tI1mGXERUVg'
)
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _base64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _session_cookie(session_id: str, settings: Settings) -> str:
    raw_session_id = base64.urlsafe_b64decode(session_id + "=" * (-len(session_id) % 4))
    signature = hmac.new(
        settings.session_secret.encode("utf-8"), raw_session_id, hashlib.sha256
    ).digest()
    return f"{session_id}.{_base64url(signature)}"


def _parse_session_cookie(value: str | None, settings: Settings) -> str | None:
    if not value or value.count(".") != 1:
        return None
    session_id, supplied_signature = value.split(".", 1)
    try:
        raw_session_id = base64.urlsafe_b64decode(session_id + "=" * (-len(session_id) % 4))
    except (ValueError, binascii.Error):
        return None
    if len(raw_session_id) != 32:
        return None
    expected = _base64url(
        hmac.new(
            settings.session_secret.encode("utf-8"), raw_session_id, hashlib.sha256
        ).digest()
    )
    if not supplied_signature.isascii() or not hmac.compare_digest(supplied_signature, expected):
        return None
    return session_id


def require_same_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    expected = f"{request.url.scheme}://{request.url.netloc}"
    if origin != expected:
        raise HTTPException(status_code=403, detail="Request origin is not allowed.")


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _set_session_cookie(response: Response, session_id: str, settings: Settings, expires_at: float) -> None:
    expiry = datetime.fromtimestamp(expires_at, timezone.utc)
    response.set_cookie(
        COOKIE_NAME,
        _session_cookie(session_id, settings),
        max_age=settings.session_lifetime_seconds,
        expires=expiry,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"


def _clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        COOKIE_NAME,
        path="/",
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"


def session_user(request: Request, db=None) -> dict[str, str] | None:
    settings = _settings(request)
    session_id = _parse_session_cookie(request.cookies.get(COOKIE_NAME), settings)
    if session_id is None:
        return None
    if db is None:
        with transaction(settings.database_path, immediate=False) as connection:
            return session_user(request, connection)
    row = db.execute(
        "SELECT users.id, users.email, users.display_name, users.role, sessions.expires_at "
        "FROM sessions JOIN users ON users.id = sessions.user_id WHERE sessions.id = ?",
        (session_id,),
    ).fetchone()
    return public_user(row) if row and row["expires_at"] > time.time() else None


def public_user(row):
    return {key: row[key] for key in ("id", "email", "display_name", "role")}


POLICIES = {
    ("POST", "/api/auth/signup"): "public",
    ("POST", "/api/auth/login"): "public",
    ("POST", "/api/auth/logout"): "public",
    ("GET", "/api/session"): "board",
    ("GET", "/api/accounts"): "board",
    ("PUT", "/api/club/join-code"): "core",
    ("POST", "/api/accounts/{id}/promote"): "core",
    ("DELETE", "/api/accounts/{id}"): "core",
    ("POST", "/api/events"): "board",
    ("GET", "/api/events"): "board",
    ("GET", "/api/events/{id}"): "board",
    ("PATCH", "/api/events/{id}"): "board",
    ("PUT", "/api/events/{id}/checklist/{item}"): "board",
    ("POST", "/api/events/{id}/complete"): "board",
    ("POST", "/api/events/{id}/cancel"): "board",
    ("POST", "/api/events/{id}/restore"): "board",
    ("DELETE", "/api/events/{id}"): "core",
    ("GET", "/api/my-tasks"): "board",
    ("GET", "/api/events/{id}/drafts"): "board",
    ("POST", "/api/events/{id}/drafts/generate"): "board",
    ("POST", "/api/events/{id}/drafts/{kind}/redo"): "board",
    ("POST", "/api/events/{id}/drafts/{kind}/accept"): "board",
    ("PUT", "/api/events/{id}/drafts/{kind}"): "board",
    ("GET", "/api/meetings"): "board",
    ("POST", "/api/meetings"): "president",
    ("PUT", "/api/meetings/president"): "president",
    ("PATCH", "/api/meetings/{id}"): "president",
    ("PUT", "/api/meetings/{id}/occurrences/{day}"): "president",
}


def authorize_request(request: Request, db=None):
    route = request.scope.get("route")
    path = getattr(route, "path", request.url.path)
    if not path.startswith("/api/"):
        return
    policy = POLICIES.get((request.method, path))
    if policy is None:
        raise HTTPException(403, "Route access is denied.")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        require_same_origin(request)
    if policy == "public":
        return
    user = session_user(request, db)
    if user is None:
        request.state.clear_session_cookie = True
        raise HTTPException(401, "Sign in required.")
    if policy == "core" and user["role"] != "core":
        raise HTTPException(403, "Core board access required.")
    if policy == "president" and not is_president(request, user["id"], db):
        raise HTTPException(403, "Only the president can manage meetings.")
    request.state.user = user


def is_president(request, user_id, db=None):
    if db is None:
        with transaction(_settings(request).database_path, immediate=False) as connection:
            return is_president(request, user_id, connection)
    return db.execute(
        "SELECT 1 FROM club_president WHERE singleton = 1 AND user_id = ?", (user_id,)
    ).fetchone() is not None


def authorize_dependency(request: Request):
    authorize_request(request)


def require_user(request: Request):
    return request.state.user


def normalize_join_code(value):
    if not isinstance(value, str) or not 8 <= len(value) <= 128:
        raise HTTPException(400, "Join codes must contain 8–128 characters.")
    return value


async def run_password_work(function, *args):
    return await to_thread.run_sync(function, *args, limiter=PASSWORD_WORKERS)


def verify_secret(digest, value):
    try:
        return PASSWORD_HASHER.verify(digest, value)
    except (VerificationError, InvalidHashError):
        return False


async def json_object(request: Request) -> dict:
    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid request body.") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid request body.")
    return payload


def _normalize_email(value: object) -> str:
    if not isinstance(value, str):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    email = value.strip().lower()
    try:
        encoded_email = email.encode("ascii")
    except UnicodeEncodeError as exc:
        raise HTTPException(status_code=400, detail="Enter a valid email address.") from exc
    if len(encoded_email) > 254 or not EMAIL_PATTERN.fullmatch(email):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    return email


def _normalize_credentials(payload: dict, settings: Settings) -> tuple[str, str]:
    email = payload.get("email")
    password = payload.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        raise HTTPException(status_code=400, detail="Email and password are required.")
    email = _normalize_email(email)
    try:
        password_bytes = password.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise HTTPException(status_code=400, detail="Invalid email or password.") from exc
    if len(password_bytes) > settings.max_password_bytes:
        raise HTTPException(status_code=413, detail="Request is too large.")
    if len(password_bytes) < 12:
        raise HTTPException(status_code=400, detail="Password must be at least 12 characters.")
    return email, password


def _new_session(db, user_id: str, settings: Settings) -> tuple[str, float]:
    raw_session_id = secrets.token_bytes(32)
    session_id = _base64url(raw_session_id)
    now = time.time()
    expires_at = now + settings.session_lifetime_seconds
    db.execute(
        "INSERT INTO sessions(id, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
        (session_id, user_id, expires_at, now),
    )
    return session_id, expires_at


@router.post("/signup", status_code=201)
async def signup(request: Request, response: Response):
    settings = _settings(request)
    payload = await json_object(request)
    if set(payload) - {"email", "password", "display_name", "join_code"}:
        raise HTTPException(400, "Unexpected sign-up fields.")
    email, password = _normalize_credentials(payload, settings)
    name = payload.get("display_name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 200:
        raise HTTPException(400, "Enter a display name of 1–200 characters.")
    join_code = normalize_join_code(payload.get("join_code"))
    user, session_id, expires_at = await run_password_work(
        create_account, settings, email, name.strip(), password, join_code,
    )
    _set_session_cookie(response, session_id, settings, expires_at)
    return {"user": user}


def current_join_code_hash(db):
    if db.execute("SELECT 1 FROM demo_seed WHERE singleton = 1").fetchone():
        raise HTTPException(403, "Sign-up is disabled in the demo database.")
    return db.execute("SELECT join_code_hash FROM club_settings").fetchone()[0]


def create_account(settings, email, name, password, join_code):
    with transaction(settings.database_path, immediate=False) as db:
        join_code_hash = current_join_code_hash(db)
    if not verify_secret(join_code_hash, join_code):
        raise HTTPException(403, "Join code is incorrect.")
    password_hash = PASSWORD_HASHER.hash(password)
    user_id = str(uuid.uuid4())
    try:
        with transaction(settings.database_path) as db:
            if current_join_code_hash(db) != join_code_hash:
                raise HTTPException(403, "Join code changed. Try the current code.")
            role = "eboard" if db.execute("SELECT 1 FROM users LIMIT 1").fetchone() else "core"
            db.execute(
                "INSERT INTO users VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, email, password_hash, utc_timestamp(), name, role),
            )
            session_id, expires_at = _new_session(db, user_id, settings)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Account already exists.") from exc
    return {"id": user_id, "email": email, "display_name": name, "role": role}, session_id, expires_at


@router.post("/login")
async def login(request: Request, response: Response):
    settings = _settings(request)
    payload = await json_object(request)
    email = payload.get("email")
    password = payload.get("password")
    if not isinstance(email, str):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    try:
        email = _normalize_email(email)
    except HTTPException:
        email = "invalid-address"
    if not isinstance(password, str):
        password = "invalid-login-password"
    try:
        password_size = len(password.encode("utf-8"))
    except UnicodeEncodeError:
        password_size = settings.max_password_bytes + 1
    if not 0 < password_size <= settings.max_password_bytes:
        password = "invalid-login-password"
    user, session_id, expires_at = await run_password_work(authenticate_account, settings, email, password)
    _set_session_cookie(response, session_id, settings, expires_at)
    return {"user": user}


def authenticate_account(settings, email, password):
    query = "SELECT id, email, display_name, role, password_hash FROM users WHERE email = ?"
    with transaction(settings.database_path, immediate=False) as db:
        account = db.execute(query, (email,)).fetchone()
    digest = account["password_hash"] if account else DUMMY_PASSWORD_HASH
    if not verify_secret(digest, password) or account is None:
        raise HTTPException(401, "Invalid email or password.")
    with transaction(settings.database_path) as db:
        current = db.execute(query, (email,)).fetchone()
        if current is None or current["id"] != account["id"] or current["password_hash"] != digest:
            raise HTTPException(401, "Invalid email or password.")
        session_id, expires_at = _new_session(db, current["id"], settings)
        return public_user(current), session_id, expires_at


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response):
    settings = _settings(request)
    session_id = _parse_session_cookie(request.cookies.get(COOKIE_NAME), settings)
    if session_id is not None:
        with transaction(settings.database_path) as db:
            db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    _clear_session_cookie(response, settings)
    return Response(status_code=204, headers=response.headers)


async def get_session(request: Request, response: Response):
    return {"user": require_user(request)}
