from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]


def _bool_env(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be true or false")


@dataclass(frozen=True)
class Settings:
    database_path: Path
    runtime_dir: Path
    timezone: str = "America/Detroit"
    join_code: str = field(default="", repr=False)
    session_secret: str = field(default="", repr=False)
    session_cookie_secure: bool = False
    session_lifetime_seconds: int = 7 * 24 * 60 * 60
    max_password_bytes: int = 1024
    max_json_body_bytes: int = 65536
    toolkit: ToolkitSettings = field(default_factory=lambda: ToolkitSettings("", "", ""))

    @classmethod
    def from_env(cls) -> "Settings":
        runtime = Path(os.getenv("CLUB_RUNTIME_DIR", ROOT / "runtime"))
        return cls(
            database_path=Path(os.getenv("DATABASE_PATH", runtime / "club-hub.sqlite3")),
            runtime_dir=runtime,
            timezone=os.getenv("CLUB_TIMEZONE", "America/Detroit"),
            join_code=os.getenv("CLUB_JOIN_CODE", ""),
            session_secret=os.getenv("SESSION_SECRET", ""),
            session_cookie_secure=_bool_env("SESSION_COOKIE_SECURE", False),
            toolkit=ToolkitSettings.from_env(),
        )

    def validate(self) -> None:
        if len(self.session_secret.encode("utf-8")) < 32:
            raise ValueError("SESSION_SECRET must contain at least 32 bytes")
        ZoneInfo(self.timezone)
        static_path = ROOT / "backend" / "static"
        for path in (self.database_path, self.runtime_dir):
            if path.resolve().is_relative_to(static_path):
                raise ValueError("Club data must be outside the static directory.")
        if self.database_path.is_dir():
            raise ValueError("DATABASE_PATH must identify a file.")


@dataclass(frozen=True)
class ToolkitSettings:
    base_url: str
    model: str
    api_key: str = field(repr=False)

    @classmethod
    def from_env(cls) -> "ToolkitSettings":
        return cls(
            os.getenv("UMGPT_TOOLKIT_BASE_URL", ""),
            os.getenv("UMGPT_TOOLKIT_MODEL", ""),
            os.getenv("UMGPT_TOOLKIT_API_KEY", ""),
        )
