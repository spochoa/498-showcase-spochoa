# Personal Assistant Platform

A local development version of a browser-based personal assistant platform. Each agent has its own Docker container, workspace volume, and saved Codex conversation. The backend uses the Python Codex SDK to run Codex app server inside those containers.

## Quick start

Run these steps from the repository root with Python 3.11+, Node.js, and npm installed.

1. Start Docker and confirm it is running:

   ```sh
   docker info
   ```

2. Install the pinned Codex CLI and log in:

   ```sh
   npm install -g @openai/codex@0.166.0
   codex login
   test -f "$HOME/.codex/auth.json"
   ```

   If the auth file is missing, follow the credential-store instructions in [Prerequisites](#prerequisites).

3. Install the platform:

   ```sh
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -e .
   ```

4. Build the agent image:

   ```sh
   docker build --tag personal-assistant-agent:dev --file agent/Dockerfile .
   ```

5. Set two different private random secrets, each at least 32 characters (letters and numbers are fine). Replace these placeholders and keep the values for future restarts:

   ```sh
   export SESSION_SECRET='REPLACE_WITH_A_RANDOM_SESSION_SECRET_OF_AT_LEAST_32_CHARACTERS'
   export MCP_TOKEN_SECRET='REPLACE_WITH_A_DIFFERENT_RANDOM_MCP_SECRET_OF_AT_LEAST_32_CHARACTERS'
   ```

6. Start the backend in the same shell:

   ```sh
   python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 1
   ```

7. Open **http://127.0.0.1:8000/**, create an account, and create an agent. The model check can take up to a minute.

## Prerequisites

- **Docker installed and running**, with the `docker` command available to the backend. `docker info` should succeed.
- **Python 3.11+**, including `venv` and `pip`. Although the Python SDK supports Python 3.10+, this platform requires 3.11+ in `pyproject.toml` and uses `asyncio.timeout`.
- **Node.js and npm** to install the host Codex CLI.
- **Codex CLI 0.166.0** and a Codex login with access to the selected model:

  ```sh
  npm install -g @openai/codex@0.166.0
  codex --version
  codex login
  test -f "$HOME/.codex/auth.json"
  ```

  The backend requires a readable `~/.codex/auth.json` and mounts it read-only into agent containers. If login uses your system credential store and this file does not exist, set `cli_auth_credentials_store = "file"` in `~/.codex/config.toml`, then run `codex login` again. See [the container authentication reference](docs/codex-sdk.md).

Run the following commands from the repository root after cloning it.

## Install

```sh
python3 --version
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Ensure `python3` is Python 3.11 or newer before creating the environment. The editable install includes FastAPI, Uvicorn, password hashing, and the pinned Python Codex SDK; no frontend build is needed.

## Build the agent image

```sh
docker build --tag personal-assistant-agent:dev --file agent/Dockerfile .
```

The image installs Codex CLI 0.166.0 and the workspace helper. Build it before starting the backend; startup verifies that the image exists. Rebuild after changing the Dockerfile or workspace helper.

## Configure the environment

Set these in the same shell used to start Uvicorn. Replace the two placeholders with different private random values of at least 32 characters (letters and numbers are fine). Secrets are not auto-generated; set both yourself and keep them stable across backend restarts.

```sh
export SESSION_SECRET='REPLACE_WITH_A_RANDOM_SESSION_SECRET_OF_AT_LEAST_32_CHARACTERS'
export MCP_TOKEN_SECRET='REPLACE_WITH_A_DIFFERENT_RANDOM_MCP_SECRET_OF_AT_LEAST_32_CHARACTERS'
```

Both secrets are required at startup. `SESSION_SECRET` signs login cookies. `MCP_TOKEN_SECRET` derives a distinct bearer token for each agent. On startup, a token/config change recreates affected containers while preserving their volumes. These examples contain placeholders only.

All environment settings read by [backend/settings.py](backend/settings.py) are listed below. Only the two secrets are required; the remaining defaults work with the commands in this README.

| Variable | Default | Purpose |
|---|---|---|
| `SESSION_SECRET` | None; required | Cookie signing secret, at least 32 characters. |
| `MCP_TOKEN_SECRET` | None; required | Agent MCP secret, at least 32 characters. |
| `DATABASE_PATH` | `<repo>/runtime/platform.sqlite3` | SQLite accounts, sessions, agents, and chat-turn state. Parent directories and schema are created on startup. |
| `AGENT_RUNTIME_DIR` | `<repo>/runtime/agents` | Generated per-agent `config.toml` files (mode 0400, mounted read-only). Workspace and Codex files live in Docker volumes. |
| `AGENT_IMAGE` | `personal-assistant-agent:dev` | Built agent image tag. |
| `CODEX_AUTH_JSON` | `~/.codex/auth.json` | Host login file. For an override, use an absolute path readable by the backend and Docker. |
| `MCP_PORT` | `8000` | Backend port reached by containers through `host.docker.internal`. Match the Uvicorn `--port`; this variable does not change the listening port itself. |
| `AGENT_CPU_LIMIT` | `1` | Positive CPU limit per container. |
| `AGENT_MEMORY_LIMIT_BYTES` | `2147483648` | Positive memory limit per container: 2 GiB. |
| `AGENT_PROCESS_LIMIT` | `256` | Positive process limit per container. |
| `SCHEDULER_POLL_SECONDS` | `5` | Positive scheduler polling interval in seconds (at most 3600). |
| `SESSION_COOKIE_SECURE` | `false` | Keep `false` for local HTTP; set `true` when serving over HTTPS. Accepts `true`/`false`, `1`/`0`, `yes`/`no`, or `on`/`off`. |

Shell paths can be set explicitly, for example:

```sh
export DATABASE_PATH="$PWD/runtime/platform.sqlite3"
export CODEX_AUTH_JSON="$HOME/.codex/auth.json"
```

The app reads process environment variables directly; it does **not** automatically load `.env`. Do not commit secrets or the login file. `.env` and local runtime data are ignored by Git.

## Run

With the virtual environment active and the environment variables exported:

```sh
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 1
```

Open **http://127.0.0.1:8000/** in your browser. Binding to `0.0.0.0` lets agent containers reach the backend MCP endpoint through `host.docker.internal`; Linux containers receive a host-gateway mapping. Keep one backend worker: turn queues, live events, and container coordination use process-local state.

Create an account, create an agent, and select `gpt-6.1-sol` or `gpt-6-luna`. Creating an agent can take up to a minute because onboarding checks the selected model before saving the agent. Docker and the owner's model access must work. Then choose **Open chat** or **Files**, or **Jobs** from the agent list.

Stop the backend with Ctrl+C. Agent containers may remain running. SQLite data stays under `runtime/` by default; workspace and conversation data stay in the agent's Docker volumes. Preserve both the database and volumes to retain the platform's state.

## What works today

- Account signup, login, logout, and signed server-side sessions.
- Agent onboarding with either `gpt-6.1-sol` or `gpt-6-luna`, including a real model availability check.
- Browser chat with live activity that follows queued turns, Stop, and saved conversation history. Backend-owned turns continue when the browser closes. Stop targets only that chat client, preserving concurrent scheduled runs; shutdown failures report an error so Stop can be retried.
- Chat file attachments: use the paperclip to upload one or more files (up to 10 MiB each) into `/workspace/uploads/`. Name collisions are renamed, and sending the message includes the attached paths so the agent can read them.
- Completed chat replies offer download chips for changed workspace files and existing `/workspace/...` file paths mentioned in the reply. Chips return with saved history; unavailable downloads show an error.
- Workspace directory browsing, text previews, uploads up to 10 MiB, and downloads. File operations check agent ownership first and run through that agent's container; traversal and symlink access are rejected.
- Durable per-agent workspace and Codex volumes, lazy container startup, resource limits, and backend-restart reconciliation for interrupted chat turns. A background sweep runs every 60 seconds and stops containers after 15 minutes without chat, file, or job activity, using the idle timeout setting. Active chat turns and scheduled runs are protected through cleanup. The next chat, file access, or job restarts the container through a starting state; workspace files survive.
- User-created jobs with a local date/time picker, hourly/daily/weekly recurring presets, local schedule and run times with zone abbreviations, Jobs screen, and cancellation. The browser converts schedules to the existing UTC timestamp or five-field UTC cron format. The scheduler runs each job with its own Codex thread and client. Run history includes status, due/start times, summaries, saved conversations, and observed file changes. Schedules and run claims persist in SQLite; restart recovery fails interrupted runs without retrying them.
- Cancelling a job disables future runs immediately. An executing run is marked cancelled only after its client stops; shutdown failures leave it pending and expose **Retry cancellation** in Jobs.
- Agents can create, list, and cancel their own jobs through the authenticated MCP server. The Jobs screen shows both agent-created and user-created jobs; users can cancel either. Generated read-only config points Codex to the scoped endpoint; the derived agent token is passed in the container environment, never stored in config or SQLite.

## Still in progress

- Dedicated Docker OOM-event monitoring remains unfinished.
- Further crash/restart and browser integration coverage remains in progress. Dedicated regressions cover queued-chat tracking, bounded Stop, failed-shutdown retries, scoped process termination, screen cleanup and terminal SSE reconnects. Real Chrome Jobs-screen tests and real-container chat, scheduling, and workspace smoke checks have passed; the workspace checks include traversal, cross-user access, symlinks, size limits, and interrupted uploads.
- Skill libraries, custom skills, user-added MCP servers, OAuth service logins, and file sharing remain reach goals.

## Known limitations

All agents run on the **platform owner's Codex login**, mounted from the configured host auth file. Platform accounts isolate ownership and agent workspaces, but do not supply separate Codex credentials or model usage accounts. If the login stops working, run `codex login` again on the host.

Chat and one scheduled run can edit the same workspace concurrently. There is no file locking, so overlapping edits may overwrite or interleave. Changed-file history reports observed changes and may miss changes or include concurrent chat edits.

Commands that detach, such as those launched with `nohup` or `setsid`, can survive **Stop**. Stop targets the client’s process group rather than every process in the container.

Scheduled job results appear in the **Jobs** screen and its run history, rather than in chat.

Signup has no rate limiting. Containers have no disk quota or platform-enforced network restrictions. CPU, memory, and process limits are enforced, but workspace disk use and container network access are not restricted by the platform.

Recurring times follow the current UTC offset and can shift an hour when daylight saving changes. Recurrences use fixed UTC cron schedules, rather than tracking a named time zone; agents’ MCP tools and stored UTC schedules remain unchanged.

The backend streams downloads without buffering whole files, but the browser currently buffers file previews and downloads in memory. Large files may need a different browser transfer/preview approach.

## Design and implementation notes

The approved whole-platform design is [docs/designs/personal-assistant-platform.md](docs/designs/personal-assistant-platform.md). It includes planned features as well as implemented ones. Current implementation and verification records are in [IMPLEMENT.md](docs/egm/personal-assistant-platform/IMPLEMENT.md).
