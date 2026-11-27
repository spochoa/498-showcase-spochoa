from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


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
    agent_runtime_dir: Path
    agent_image: str
    codex_auth_json: Path
    mcp_port: int
    cpu_limit: float
    memory_limit_bytes: int
    process_limit: int
    max_agents_per_user: int
    max_running_containers: int
    max_agent_name_chars: int
    max_prompt_bytes: int
    max_password_bytes: int
    max_upload_bytes: int
    max_json_body_bytes: int
    scheduler_poll_seconds: float
    max_job_lateness_seconds: int
    mcp_request_timeout_seconds: int
    idle_timeout_seconds: int
    chat_queue_limit: int
    sse_client_queue_size: int
    onboarding_probe_timeout_seconds: int
    docker_operation_timeout_seconds: int
    codex_client_close_timeout_seconds: int
    session_lifetime_seconds: int
    session_cookie_secure: bool
    session_secret: str
    mcp_token_secret: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_path=Path(os.environ.get("DATABASE_PATH", ROOT / "runtime/platform.sqlite3")),
            agent_runtime_dir=Path(os.environ.get("AGENT_RUNTIME_DIR", ROOT / "runtime/agents")),
            agent_image=os.environ.get("AGENT_IMAGE", "personal-assistant-agent:dev"),
            codex_auth_json=Path(os.environ.get("CODEX_AUTH_JSON", Path.home() / ".codex/auth.json")),
            mcp_port=int(os.environ.get("MCP_PORT", "8000")),
            cpu_limit=float(os.environ.get("AGENT_CPU_LIMIT", "1")),
            memory_limit_bytes=int(os.environ.get("AGENT_MEMORY_LIMIT_BYTES", str(2 * 1024**3))),
            process_limit=int(os.environ.get("AGENT_PROCESS_LIMIT", "256")),
            max_agents_per_user=5,
            max_running_containers=10,
            max_agent_name_chars=100,
            max_prompt_bytes=32768,
            max_password_bytes=1024,
            max_json_body_bytes=65536,
            max_upload_bytes=10 * 1024 * 1024,
            scheduler_poll_seconds=float(os.environ.get("SCHEDULER_POLL_SECONDS", "5")),
            max_job_lateness_seconds=6 * 60 * 60,
            mcp_request_timeout_seconds=10,
            idle_timeout_seconds=15 * 60,
            chat_queue_limit=3,
            sse_client_queue_size=100,
            onboarding_probe_timeout_seconds=60,
            docker_operation_timeout_seconds=30,
            codex_client_close_timeout_seconds=10,
            session_lifetime_seconds=7 * 24 * 60 * 60,
            session_cookie_secure=_bool_env("SESSION_COOKIE_SECURE", False),
            session_secret=os.environ.get("SESSION_SECRET", ""),
            mcp_token_secret=os.environ.get("MCP_TOKEN_SECRET", ""),
        )

    def validate(self) -> None:
        for name, value in (
            ("SESSION_SECRET", self.session_secret),
            ("MCP_TOKEN_SECRET", self.mcp_token_secret),
        ):
            if len(value.encode("utf-8")) < 32:
                raise ValueError(f"{name} must contain at least 32 bytes")
        if not 0 < self.scheduler_poll_seconds <= 3600:
            raise ValueError("SCHEDULER_POLL_SECONDS must be positive and at most 3600")
        if self.cpu_limit <= 0 or self.memory_limit_bytes <= 0 or self.process_limit <= 0:
            raise ValueError("Agent resource limits must be positive")
        if not 1 <= self.mcp_port <= 65535:
            raise ValueError("MCP_PORT must be between 1 and 65535")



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
