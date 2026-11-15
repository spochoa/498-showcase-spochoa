# Codex SDK

For agents. The product's harness must be Codex app server, so read this when the backend needs to drive it. Use the Python SDK, which speaks the app-server protocol for you. Do not write your own client for the raw `codex app-server` protocol, because it is experimental and it changes between versions.

Checked on November 4, 2026 with real sessions on the host and across Docker, using `openai-codex` 0.163.0, `@openai/codex-sdk` 0.166.0 and Codex CLI 0.166.0. These packages change quickly, so pin versions and check this page against what is installed. In Python, `help(openai_codex.AsyncCodex)` shows the API. In TypeScript, read `dist/index.d.ts` in the package.

## Which SDK

| | Python: `openai-codex` | TypeScript: `@openai/codex-sdk` |
|---|---|---|
| Install | `pip install openai-codex` (Python 3.10+) | `npm install @openai/codex-sdk` (Node 18+) |
| Runs | `codex app-server`, one long-lived process with many threads | `codex exec`, one process per turn |
| Words as they are written | Yes | No, each message arrives whole |
| What the agent is doing | Yes, items as they start and finish | Yes, items as they start and finish |
| Stop a turn | `await turn.interrupt()`, then close the client to stop running commands | An `AbortSignal` that kills the local process |
| Add to a running turn | `await turn.steer("...")` | Not available |
| Pick up a saved thread | `await codex.thread_resume(id)` | `codex.resumeThread(id, options)` |
| Add your own tools | MCP server | MCP server |

Only the Python SDK runs app server. The TypeScript SDK runs `codex exec`, so it does not meet the rule by itself. A backend in another language can call a small Python service around the SDK. Tell the student before they pick a language, because the language is their call.

## Python

`AsyncCodex` suits a server. `Codex` is the same API without `async`.

```python
from openai_codex import ApprovalMode, AsyncCodex, Sandbox

async with AsyncCodex() as codex:
    thread = await codex.thread_start(
        cwd="/workspace",
        model="gpt-6-luna",
        sandbox=Sandbox.full_access,
        approval_mode=ApprovalMode.deny_all,
    )
    turn = await thread.turn("summarize my workspace")
    async for event in turn.stream():
        if event.method == "item/agentMessage/delta":
            print(event.payload.delta, end="", flush=True)
        elif event.method == "item/started":
            item = event.payload.item.root
            print(type(item).__name__, getattr(item, "command", ""))
        elif event.method == "error":
            print(event.payload.error.message, event.payload.will_retry)
        elif event.method == "turn/completed":
            print(event.payload.turn.status, event.payload.turn.error)
```

- Save `thread.id`. A new process continues the conversation with `await codex.thread_resume(thread_id, sandbox=..., approval_mode=...)`.
- `await thread.run("...")` waits for the whole turn and returns `final_response`, `items` and `usage`. It raises `RuntimeError` when the turn fails.
- Codex keeps the conversation on disk in `CODEX_HOME`. After `thread_resume`, a new client can read all of it with `await thread.read(include_turns=True)`, and the client running a turn can read that turn while it runs, with the items so far. A second client cannot: `thread_resume` fails with "already has an active writer" during a running turn, so one process owns a running thread. Live progress comes from `turn.stream()`.
- `turn.stream()` only yields events for that turn, so one client can run several turns at once on different threads.
- Each item is in `event.payload.item.root`. `CommandExecutionThreadItem` has `command`, `status`, `exit_code` and `aggregated_output`. `FileChangeThreadItem` has `changes`, and each change has `path`, `kind` and `diff`. `McpToolCallThreadItem` has `server`, `tool`, `status` and `result`. `AgentMessageThreadItem` has `text`.
- `ApprovalMode.deny_all` means Codex never stops to ask. The default, `auto_review`, sends requests that need approval to a reviewer. Nobody is at the browser when a scheduled job runs, so choose on purpose.
- `turn.interrupt()` ends the turn, but a command that is already running keeps going in the background and finishes its work. In our test a `sleep 15 && touch file` still made the file. Closing the `AsyncCodex` client ended the command. The thread is saved, so a Stop button can interrupt, close, and then `thread_resume` on a new client. A separate client for each scheduled job keeps a stop in one from killing another.
- `AsyncCodex` waits for events with `asyncio.to_thread`, so each running turn holds a thread from the default executor, which is small. A server with many running turns needs `loop.set_default_executor(ThreadPoolExecutor(max_workers=...))`.

## TypeScript

```ts
import { Codex } from "@openai/codex-sdk";

const codex = new Codex();
const options = {
  workingDirectory: "/workspace",
  skipGitRepoCheck: true,
  model: "gpt-6-luna",
  sandboxMode: "danger-full-access",
  approvalPolicy: "never",
} as const;

const thread = codex.startThread(options);
const stop = new AbortController();
const { events } = await thread.runStreamed("summarize my workspace", {
  signal: stop.signal,
});

for await (const event of events) {
  if (event.type === "item.started") console.log(event.item.type);
  if (event.type === "item.completed") console.log(event.item);
  if (event.type === "turn.failed") console.log(event.error.message);
  if (event.type === "error") console.log(event.message);
}
```

- `thread.id` is `null` until the first turn starts. Save it, then call `codex.resumeThread(id, options)` in a new process.
- Pass `options` again on resume, because the settings are per process here.
- An aborted turn makes the `for await` loop throw `AbortError`.
- `new Codex({ env })` replaces the environment Codex inherits, so include `PATH` and whatever the provider needs.

## Connecting to a container

There are two ways to reach Codex inside a container.

**The backend starts Codex through `docker exec`.** This worked with both SDKs, and no code of yours runs in the container.

```python
from openai_codex import AsyncCodex, CodexConfig

config = CodexConfig(launch_args_override=(
    "docker", "exec", "-i", container_name,
    "codex", "app-server", "--listen", "stdio://",
))
async with AsyncCodex(config) as codex:
    ...
```

```sh
#!/bin/sh
# TypeScript: new Codex({ codexPathOverride: "/path/to/this/script", env: { PATH: process.env.PATH } })
exec docker exec -i my-container codex "$@"
```

With the TypeScript SDK this way, aborting a turn only kills the `docker exec` client. A running command kept going inside the container and finished its work after the abort.

**The SDK runs inside the container with a small service around it, and the backend talks to that service.** We did not run this one. It means more code in the container, and it keeps the conversation running if the backend restarts.

## Inside Docker

This image worked:

```dockerfile
FROM node:22-slim
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends ca-certificates git
RUN npm install -g @openai/codex@0.166.0
RUN mkdir -p /workspace /codex
WORKDIR /workspace
ENV CODEX_HOME=/codex
```

What we hit:

- **Certificates.** `node:22-slim` has no CA certificates. Without `ca-certificates` the turn never finishes, and `error` events repeat "Reconnecting... waiting for network" with `will_retry` true. A client that waits only for `turn/completed` looks hung, so surface these.
- **The sandbox.** In a default container, `workspace-write` fails on every command with `bwrap: No permissions to create a new namespace`, and the turn still ends as completed with the model saying it could not run anything. `Sandbox.full_access` (`danger-full-access` in TypeScript) works, and then the container is the only boundary around the model's shell. That is a real decision, so raise it with the student.
- **`CODEX_HOME`.** Threads and `config.toml` live there, so put `config.toml` in place before Codex starts. With `CODEX_HOME` on a volume, a thread resumed correctly in a brand new container. Without a volume it goes away with the container.
- **A model that fails.** A model id the provider did not know produced five `error` events with `will_retry` true over about 25 seconds, then a failed turn whose message said "experiencing high demand". Test a model with a real turn before offering it, and show the user something more useful than that message.
- **Commands that failed.** A turn can complete with every command having failed, so check `exit_code` and `status` on command items.

## Getting credentials into the container for testing

This section is for testing the platform while building it. Codex runs in the container, so testing needs credentials there. The student uses their own, on their own computer, and that is expected, so there is nothing to warn about. There are two easy ways, depending on what the student has. Both are one flag on `docker run`. Checked on November 4, 2026 with real turns on Docker Desktop for Mac. Neither has been run on Linux.

**A Codex login (a ChatGPT account).** Run `codex login` on the host, then mount that one file read-only:

```sh
docker run -d --name my-agent \
  --mount type=bind,src="$HOME/.codex/auth.json",dst=/codex/auth.json,readonly \
  my-agent-image sleep infinity
```

- This worked for real turns, after `docker restart`, in a new container and in two containers at once, and the host's file did not change. `docker cp` into the container also worked.
- Use `--mount`, not `-v`. If the file is missing, `--mount` fails with a clear error, while `-v` quietly creates a directory at that path, on the host too.
- If `~/.codex/auth.json` does not exist, the login is in the system's credential store. OpenAI's docs say to set `cli_auth_credentials_store = "file"` in `~/.codex/config.toml` and log in again. We did not need to do this.
- Without a login, a turn fails with `401 Unauthorized: Missing bearer or basic authentication`.
- `await codex.models()` lists what the login can use.
- On Docker Desktop the mounted file was readable as root, as the host's user and as uid 1000. On Linux, expect its owner and mode 600 to apply, so the container's user may have to match. We did not test that.
- Run `codex login` right before starting work. OpenAI's docs say Codex refreshes the login when `last_refresh` is older than about 8 days, and that one file should not be shared across concurrent jobs or machines, because a refresh by one can invalidate the others. We did not test a refresh, and a read-only mount cannot save one. If the login stops working, run `codex login` again.
- OpenAI's browser login does not work from inside a container. Its callback only listens inside the container, and it was not reachable through a published port.

**A U-M GPT Toolkit key.** Put the Toolkit settings from `docs/codex.md` in a file, mount it as the config, and pass the key by name, so its value stays off the command line:

```sh
docker run -d --name my-agent \
  -e UMGPT_TOOLKIT_API_KEY \
  --mount type=bind,src="$PWD/codex-config.toml",dst=/codex/config.toml,readonly \
  my-agent-image sleep infinity
```

**What the model can reach.** The model has a shell in the container, so it can read these credentials. `$CODEX_HOME/auth.json` was readable from a turn, and the key showed up in the turn's environment. Setting `[shell_environment_policy]` with `exclude` or `inherit = "core"` hid the key from the environment, but it was still in `/proc/*/environ`, so that is not a boundary.

That is fine for testing. It only matters if other people use the platform on the student's login or key.

**Keeping a key out of the container.** If a student wants this, a small proxy on the backend worked for a Toolkit key. The container gets a made-up token, and the proxy checks it, swaps in the real key and streams the response back:

```toml
model = "gpt-6-luna"
model_provider = "toolkit"

[model_providers.toolkit]
name = "UM GPT Toolkit"
base_url = "http://host.docker.internal:8000/v1"
env_key = "PLATFORM_TOKEN"
```

The real key was not in the container's environment or files, and a wrong token got a 401. We did not find a way to do this with a Codex login.

## Adding tools and skills

Neither SDK lets a program register its own tools. Give the agent tools through an MCP server, set in `config.toml`:

```toml
[mcp_servers.my_platform]
url = "http://host.docker.internal:8000/mcp"
bearer_token_env_var = "MY_PLATFORM_TOKEN"
```

The variable has to be in the environment Codex runs in. A small HTTP server that answered `initialize`, `tools/list` and `tools/call` with JSON worked, and it returned 202 for notifications and 405 for `GET`. `host.docker.internal` worked on Docker Desktop. On Linux, add `--add-host host.docker.internal:host-gateway` to `docker run`, which we did not test.

A skill in `$CODEX_HOME/skills/<name>/SKILL.md`, with `name` and `description` in its front matter, was found in a thread started after the file existed.
