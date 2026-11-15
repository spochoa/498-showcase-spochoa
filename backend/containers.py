from __future__ import annotations

import asyncio
import logging
import hashlib
import json
import os
import tempfile
import platform
import subprocess
import threading
from pathlib import Path

from backend.settings import Settings
from backend.activity import agent_runtime_lock, record_activity
from backend.database import transaction


LOGGER = logging.getLogger("personal_assistant.docker")
MANAGED_LABEL = "platform.managed=true"
PROBE_LABEL = "platform.role=onboarding-probe"
AGENT_LABEL = "platform.role=agent"
_capacity_lock = threading.Lock()
_agent_locks_guard = threading.Lock()
_agent_locks: dict[str, threading.Lock] = {}
_codex_init_locks: dict[str, asyncio.Lock] = {}
_initialized_codex_homes: set[str] = set()


class ContainerCapacityError(RuntimeError):
    pass


class DockerOperationError(RuntimeError):
    pass


def _agent_lock(agent_id: str) -> threading.Lock:
    with _agent_locks_guard:
        return _agent_locks.setdefault(agent_id, threading.Lock())


def _docker_environment(args, settings):
    if args and args[0] in ('run', 'create') and '--name' in args:
        from backend.mcp import derive_agent_token
        name = args[args.index('--name') + 1]
        agent_id = name.removeprefix('agent-probe-') if name.startswith('agent-probe-') else name.removeprefix('agent-')
        return {**os.environ, 'AGENT_MCP_TOKEN': derive_agent_token(settings, agent_id)}
    return None


def _docker(args: list[str], settings: Settings, *, check: bool = True) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            ["docker", *args],
            check=False,
            capture_output=True,
            text=True,
            timeout=settings.docker_operation_timeout_seconds,
            env=_docker_environment(args, settings),
        )
    except subprocess.TimeoutExpired as exc:
        LOGGER.error("Docker operation timed out: %s", args[0] if args else "unknown")
        raise DockerOperationError("Docker operation timed out.") from exc
    if check and result.returncode != 0:
        LOGGER.error("Docker operation failed (%s): %s", args[0], result.stderr.strip())
        raise DockerOperationError("Docker operation failed.")
    return result


def verify_docker(settings: Settings) -> None:
    _docker(["info", "--format", "{{.ServerVersion}}"], settings)
    _docker(["image", "inspect", settings.agent_image], settings)
    if not settings.codex_auth_json.is_file() or not _readable(settings.codex_auth_json):
        raise DockerOperationError("The configured Codex auth.json is unavailable.")


def _readable(path: Path) -> bool:
    try:
        with path.open("rb") as auth_file:
            auth_file.read(1)
        return True
    except OSError:
        return False


def build_agent_image(settings: Settings) -> None:
    _docker(
        ["build", "--tag", settings.agent_image, "--file", "agent/Dockerfile", "."],
        settings,
    )


def _inspect_running(container_name: str, settings: Settings) -> bool | None:
    result = _docker(
        ["inspect", "--format", "{{.State.Running}}", container_name],
        settings,
        check=False,
    )
    if result.returncode != 0:
        if "no such object" in result.stderr.lower() or "not found" in result.stderr.lower():
            return None
        LOGGER.error("Docker inspect failed: %s", result.stderr.strip())
        raise DockerOperationError("Docker could not inspect the agent container.")
    return result.stdout.strip().lower() == "true"


def _running_managed_count(settings: Settings) -> int:
    result = _docker(
        ["ps", "--filter", "label=platform.managed=true", "--format", "{{.ID}}"],
        settings,
    )
    return len([line for line in result.stdout.splitlines() if line.strip()])


def _create_volume(name: str, settings: Settings, role_label: str | None = None) -> None:
    args = ["volume", "create", "--label", MANAGED_LABEL]
    if role_label:
        args.extend(["--label", role_label])
    args.append(name)
    _docker(args, settings)


def _remove_volume(name: str, settings: Settings) -> None:
    result = _docker(["volume", "rm", name], settings, check=False)
    if result.returncode != 0 and "no such volume" not in result.stderr.lower():
        LOGGER.error("Docker volume cleanup failed: %s", result.stderr.strip())
        raise DockerOperationError("Docker volume cleanup failed.")


def _mount_volume(source: str, destination: str) -> str:
    return f"type=volume,source={source},destination={destination}"


def agent_config_text(agent_id: str, settings: Settings) -> str:
    # Only the variable name is stored here; the credential value stays in the environment.
    url = f"http://host.docker.internal:{settings.mcp_port}/mcp/agents/{agent_id}"
    return (
        '[mcp_servers.personal_assistant_jobs]\n'
        f'url = {json.dumps(url)}\n'
        'bearer_token_env_var = "AGENT_MCP_TOKEN"\n'
        'startup_timeout_sec = 10\n'
        'tool_timeout_sec = 10\n'
    )


def write_agent_config(agent_id: str, settings: Settings) -> Path:
    directory = settings.agent_runtime_dir.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{agent_id}.toml"
    content = agent_config_text(agent_id, settings)
    if path.exists() and path.read_text() == content:
        path.chmod(0o400)
        return path
    # Atomic replacement avoids half-written config; a changed config recreates the container.
    fd, temporary = tempfile.mkstemp(prefix=f".{agent_id}-", suffix='.toml', dir=directory)
    try:
        with os.fdopen(fd, 'w') as output:
            output.write(content)
        os.chmod(temporary, 0o400)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return path


def _config_fingerprint(agent_id: str, settings: Settings) -> str:
    return hashlib.sha256(agent_config_text(agent_id, settings).encode()).hexdigest()


def _runtime_config_matches(container_name: str, agent_id: str, settings: Settings) -> bool:
    from backend.mcp import derive_agent_token
    # Inspect captures credentials internally; neither arguments nor logs include token values.
    info = json.loads(_docker(['inspect', container_name], settings).stdout)[0]
    config = info['Config']
    label = (config.get('Labels') or {}).get('platform.config-sha256')
    environment = config.get('Env') or []
    token_matches = f'AGENT_MCP_TOKEN={derive_agent_token(settings, agent_id)}' in environment
    mounts = info.get('Mounts', [])
    mount_matches = any(m.get('Destination') == '/codex/config.toml'
                        and not m.get('RW') and m.get('Source') == str(settings.agent_runtime_dir.resolve() / f'{agent_id}.toml')
                        for m in mounts)
    return label == _config_fingerprint(agent_id, settings) and token_matches and mount_matches


async def reconcile_agent_runtime_configs(settings: Settings) -> None:
    from backend.database import connect
    from contextlib import closing
    with closing(connect(settings.database_path)) as db:
        agents = db.execute('SELECT * FROM agents').fetchall()

    def reconcile(agent):
        agent_id = agent['id']
        container_name = f'agent-{agent_id}'
        with _agent_lock(agent_id):
            running = _inspect_running(container_name, settings)
            if running is None:
                return
            write_agent_config(agent_id, settings)
            if _runtime_config_matches(container_name, agent_id, settings):
                return
            # Upgrade/secret rotation replaces only the runtime; durable volumes survive.
            _docker(['rm', '--force', container_name], settings)
            if running:
                _start_named_container(container_name, agent['workspace_volume'], agent['codex_home_volume'], settings, AGENT_LABEL)
                _docker(['exec', container_name, 'python3', '/opt/platform/workspace_helper.py', '--cleanup'], settings)
            else:
                args = _container_args(container_name, agent['workspace_volume'], agent['codex_home_volume'], settings, AGENT_LABEL)
                _docker(['create', *args[2:]], settings)

    for agent in agents:
        await asyncio.to_thread(reconcile, agent)


def _container_args(
    container_name: str,
    workspace_volume: str,
    codex_home_volume: str,
    settings: Settings,
    role_label: str,
) -> list[str]:
    agent_id = container_name.removeprefix('agent-probe-') if role_label == PROBE_LABEL else container_name.removeprefix('agent-')
    config_path = write_agent_config(agent_id, settings)
    # Passing only the env name keeps the derived token out of Docker command arguments.
    args = [
        "run", "--detach", "--name", container_name,
        "--env", "AGENT_MCP_TOKEN",
        "--label", f"platform.config-sha256={_config_fingerprint(agent_id, settings)}",
        "--mount", f"type=bind,source={config_path},destination=/codex/config.toml,readonly",
        "--label", MANAGED_LABEL,
        "--label", role_label,
        "--cpus", str(settings.cpu_limit),
        "--memory", str(settings.memory_limit_bytes),
        "--pids-limit", str(settings.process_limit),
        "--mount", _mount_volume(workspace_volume, "/workspace"),
        "--mount", _mount_volume(codex_home_volume, "/codex"),
        "--mount", f"type=bind,source={settings.codex_auth_json},destination=/codex/auth.json,readonly",
    ]
    if platform.system() == "Linux":
        args.extend(["--add-host", "host.docker.internal:host-gateway"])
    args.extend([settings.agent_image, "sleep", "infinity"])
    return args


def _start_named_container(
    container_name: str,
    workspace_volume: str,
    codex_home_volume: str,
    settings: Settings,
    role_label: str,
) -> None:
    with _capacity_lock:
        running = _inspect_running(container_name, settings)
        if running:
            return
        if _running_managed_count(settings) >= settings.max_running_containers:
            raise ContainerCapacityError
        if running is False:
            _docker(["start", container_name], settings)
            return
        _docker(
            _container_args(
                container_name, workspace_volume, codex_home_volume, settings, role_label
            ),
            settings,
        )


async def create_probe_runtime(settings: Settings, candidate_id: str) -> tuple[str, str, str]:
    suffix = candidate_id
    container_name = f"agent-probe-{suffix}"
    workspace_volume = f"agent-probe-{suffix}-workspace"
    codex_home_volume = f"agent-probe-{suffix}-codex-home"

    def create() -> None:
        _create_volume(workspace_volume, settings, PROBE_LABEL)
        _create_volume(codex_home_volume, settings, PROBE_LABEL)
        _start_named_container(
            container_name, workspace_volume, codex_home_volume, settings, PROBE_LABEL
        )

    try:
        await asyncio.to_thread(create)
    except Exception:
        await cleanup_probe_runtime(settings, container_name, workspace_volume, codex_home_volume)
        raise
    return container_name, workspace_volume, codex_home_volume


async def cleanup_probe_runtime(
    settings: Settings, container_name: str, workspace_volume: str, codex_home_volume: str
) -> None:
    def cleanup() -> None:
        running = _inspect_running(container_name, settings)
        if running is not None:
            _docker(["rm", "--force", container_name], settings)
        for volume in (workspace_volume, codex_home_volume):
            _remove_volume(volume, settings)
        config = settings.agent_runtime_dir / f"{container_name.removeprefix('agent-probe-')}.toml"
        config.unlink(missing_ok=True)

    try:
        await asyncio.to_thread(cleanup)
    except Exception:
        LOGGER.exception("Could not fully clean the onboarding probe runtime")


async def create_agent_volumes(agent_id: str, settings: Settings) -> tuple[str, str]:
    workspace_volume = f"agent-{agent_id}-workspace"
    codex_home_volume = f"agent-{agent_id}-codex-home"

    def create() -> None:
        _create_volume(workspace_volume, settings)
        try:
            _create_volume(codex_home_volume, settings)
        except Exception:
            _remove_volume(workspace_volume, settings)
            raise

    await asyncio.to_thread(create)
    return workspace_volume, codex_home_volume


async def remove_agent_volumes(workspace_volume: str, codex_home_volume: str, settings: Settings) -> None:
    def remove() -> None:
        _remove_volume(codex_home_volume, settings)
        _remove_volume(workspace_volume, settings)

    await asyncio.to_thread(remove)


async def ensure_agent_container(
    agent_id: str,
    workspace_volume: str,
    codex_home_volume: str,
    settings: Settings,
) -> str:
    # Serialize restart against the final idle check and Docker stop, not against turns.
    async with agent_runtime_lock(agent_id):
        record_activity(agent_id, settings)
        with transaction(settings.database_path) as db:
            db.execute("UPDATE agents SET container_state = 'starting' WHERE id = ? AND container_state != 'running'", (agent_id,))
        try:
            container = await _ensure_agent_container(agent_id, workspace_volume, codex_home_volume, settings)
        except BaseException:
            with transaction(settings.database_path) as db:
                db.execute("UPDATE agents SET container_state = 'stopped' WHERE id = ?", (agent_id,))
            raise
        with transaction(settings.database_path) as db:
            db.execute("UPDATE agents SET container_state = 'running' WHERE id = ?", (agent_id,))
        return container


async def _ensure_agent_container(
    agent_id: str,
    workspace_volume: str,
    codex_home_volume: str,
    settings: Settings,
) -> str:
    container_name = f"agent-{agent_id}"
    lock = _agent_lock(agent_id)

    def ensure() -> str:
        with lock:
            was_running = _inspect_running(container_name, settings)
            _start_named_container(
                container_name, workspace_volume, codex_home_volume, settings, AGENT_LABEL
            )
            # Reserve the chat attachment directory without following any existing entry.
            # The upload route still requires all parent directories to exist.
            _docker(
                ["exec", container_name, "python3", "-c",
                 "import os; root = os.open('/workspace', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)\n"
                 "try:\n"
                 " try: os.mkdir('uploads', mode=0o755, dir_fd=root)\n"
                 " except FileExistsError: pass\n"
                 "finally: os.close(root)"],
                settings,
            )
            # Refresh the trusted helper for existing containers before any cleanup.
            _docker(["exec", container_name, "mkdir", "-p", "/opt/platform"], settings)
            source = Path(__file__).resolve().parents[1] / "agent/workspace_helper.py"
            _docker(["cp", str(source), f"{container_name}:/opt/platform/workspace_helper.py"], settings)
            if not was_running:
                _docker(
                    ["exec", container_name, "python3", "/opt/platform/workspace_helper.py", "--cleanup"],
                    settings,
                )
        return container_name

    container = await asyncio.to_thread(ensure)
    # First-time Codex SQLite migrations must finish before concurrent SDK clients start.
    async with _codex_init_locks.setdefault(codex_home_volume, asyncio.Lock()):
        if codex_home_volume not in _initialized_codex_homes:
            from backend.codex import new_chat_client
            try:
                async with asyncio.timeout(settings.docker_operation_timeout_seconds):
                    async with new_chat_client(container):
                        pass
            except Exception as exc:
                raise DockerOperationError("Codex runtime initialization failed.") from exc
            _initialized_codex_homes.add(codex_home_volume)
    return container


async def stop_agent_container(agent_id: str, settings: Settings) -> None:
    container_name = f"agent-{agent_id}"

    def stop() -> None:
        running = _inspect_running(container_name, settings)
        if running:
            _docker(["stop", "--time", "5", container_name], settings)

    await asyncio.to_thread(stop)


async def restart_failed_turn_containers(agent_ids: list[str], settings: Settings) -> None:
    def restart(agent_id: str) -> None:
        container_name = f"agent-{agent_id}"
        running = _inspect_running(container_name, settings)
        if running:
            _docker(["restart", "--time", "5", container_name], settings)
            if not _inspect_running(container_name, settings):
                raise DockerOperationError("Docker did not restart an affected agent container.")

    for agent_id in agent_ids:
        await asyncio.to_thread(restart, agent_id)


def cleanup_leftover_probe_containers(settings: Settings) -> None:
    containers = _docker(
        [
            "ps", "--all", "--filter", f"label={PROBE_LABEL}",
            "--format", "{{.Names}}",
        ],
        settings,
    ).stdout.splitlines()
    for container_name in containers:
        if container_name.strip():
            _docker(["rm", "--force", container_name.strip()], settings)
            (settings.agent_runtime_dir / f"{container_name.strip().removeprefix('agent-probe-')}.toml").unlink(missing_ok=True)

    volumes = _docker(
        ["volume", "ls", "--filter", f"label={PROBE_LABEL}", "--format", "{{.Name}}"],
        settings,
    ).stdout.splitlines()
    for volume_name in volumes:
        if volume_name.strip():
            _remove_volume(volume_name.strip(), settings)


async def exec_in_agent(agent_id: str, settings: Settings):
    """Launch one helper; caller owns its pipes and must reap the process."""
    return await asyncio.create_subprocess_exec(
        'docker', 'exec', '-i', f'agent-{agent_id}',
        'python3', '/opt/platform/workspace_helper.py',
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
