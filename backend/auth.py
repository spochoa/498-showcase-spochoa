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

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import APIRouter, HTTPException, Request, Response

from backend.database import transaction, utc_timestamp
from backend.settings import Settings


router = APIRouter(prefix="/api/auth")
COOKIE_NAME = "personal_assistant_session"
PASSWORD_HASHER = PasswordHasher()
DUMMY_PASSWORD_HASH = PASSWORD_HASHER.hash("invalid-login-timing-value")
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
    if not hmac.compare_digest(supplied_signature, expected):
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


def session_user(request: Request) -> dict[str, str] | None:
    settings = _settings(request)
    session_id = _parse_session_cookie(request.cookies.get(COOKIE_NAME), settings)
    if session_id is None:
        return None
    with transaction(settings.database_path) as db:
        row = db.execute(
            "SELECT users.id, users.email, sessions.expires_at "
            "FROM sessions JOIN users ON users.id = sessions.user_id WHERE sessions.id = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            return None
        if row["expires_at"] <= time.time():
            db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            return None
        return {"id": row["id"], "email": row["email"]}


def require_user(request: Request) -> dict[str, str]:
    user = session_user(request)
    if user is None:
        request.state.clear_session_cookie = True
        raise HTTPException(status_code=401, detail="Sign in required.")
    return user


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
    require_same_origin(request)
    settings = _settings(request)
    email, password = _normalize_credentials(await json_object(request), settings)
    user_id = str(uuid.uuid4())
    password_hash = PASSWORD_HASHER.hash(password)
    try:
        with transaction(settings.database_path) as db:
            db.execute(
                "INSERT INTO users(id, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (user_id, email, password_hash, utc_timestamp()),
            )
            session_id, expires_at = _new_session(db, user_id, settings)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Account already exists.") from exc
    _set_session_cookie(response, session_id, settings, expires_at)
    return {"user": {"id": user_id, "email": email}}


@router.post("/login")
async def login(request: Request, response: Response):
    require_same_origin(request)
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
    with transaction(settings.database_path) as db:
        row = db.execute(
            "SELECT id, email, password_hash FROM users WHERE email = ?", (email,)
        ).fetchone()
        password_hash = row["password_hash"] if row else DUMMY_PASSWORD_HASH
        try:
            valid = PASSWORD_HASHER.verify(password_hash, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            valid = False
        if row is None or not valid:
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        session_id, expires_at = _new_session(db, row["id"], settings)
        user = {"id": row["id"], "email": row["email"]}
    _set_session_cookie(response, session_id, settings, expires_at)
    return {"user": user}


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response):
    require_same_origin(request)
    settings = _settings(request)
    session_id = _parse_session_cookie(request.cookies.get(COOKIE_NAME), settings)
    if session_id is not None:
        with transaction(settings.database_path) as db:
            db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    _clear_session_cookie(response, settings)
    return Response(status_code=204, headers=response.headers)


async def get_session(request: Request, response: Response):
    user = session_user(request)
    if user is None:
        _clear_session_cookie(response, _settings(request))
        response.status_code = 401
        return {"error": "Sign in required."}
    return {"user": user}
