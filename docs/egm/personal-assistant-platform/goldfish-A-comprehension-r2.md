# Comprehension report

## 1. What the document is trying to accomplish

The document specifies a browser-based platform where users can sign up, create up to five named AI agents, choose GPT-6.1 Sol or GPT-6 Luna, chat with their agents, browse and transfer workspace files, and create or manage scheduled jobs. Agents should keep working when the browser closes, and their conversations, files, job definitions, and run history should survive container restarts.

The proposal puts one Python backend in charge of accounts, ownership checks, SQLite state, chat turns, scheduling, MCP tools, and Docker. Each agent gets a separate, disposable container plus durable workspace and Codex-home volumes. Codex app server runs in each container, driven by the Python SDK. A backend-provided MCP server lets agents create, list, and cancel their own jobs.

The document also defines browser and MCP API contracts, error messages, startup recovery behavior, resource limits, acceptance conditions, and a staged file-by-file implementation plan.

## 2. How the system currently works as it relates to this feature

The design document describes a proposed system, not an existing implementation. Its implementation files are labeled “new” or “extended.” The repository metadata check found only the design document among the named `backend/`, `agent/`, and project-level implementation paths; neither the `backend/` nor `agent/` directory exists. So there is no current application behavior in those referenced paths to describe.

The design does not reference existing application files that would establish another current architecture. Its account, container, chat, workspace, scheduler, and MCP behavior is therefore specified as future behavior, not as changes against a documented existing implementation.

## 3. What changes the feature will introduce

The plan introduces these main components and behaviors:

- **Accounts and agents:** Sign-up and login with password hashing and server-side sessions; ownership checks on all browser routes; a five-agent-per-user cap; onboarding that verifies the chosen model with a real `OK` turn before saving an agent.
- **Container runtime:** One Docker container per agent, with durable workspace and Codex-home volumes. The backend starts containers on demand, enforces a ten-running-container platform cap and per-container CPU, memory, and process limits, and stops idle containers. Containers have no Docker socket. The document specifies a shared read-only owner Codex login mount for course testing and records its concurrent-use risk.
- **Chat:** A single saved Codex thread per agent for chat, with one active chat turn at a time and up to three queued messages. Each turn gets its own SDK client so Stop can interrupt that turn. Backend-owned turns continue after browser disconnection; the browser can reconnect to streamed activity and saved history. Interrupted turns are marked failed after a backend restart rather than replayed.
- **Workspace:** Authenticated browse, open, upload, and download operations routed through the owning container. A Python helper uses descriptor-relative file access and rejects traversal and symlinks; uploads are limited to 10 MiB.
- **Scheduled jobs:** SQLite stores job definitions and run history. Users and agents can create jobs; users can see and cancel their agents’ jobs, while an agent’s MCP tools are scoped to that agent. Runs use separate Codex threads and clients, may overlap with chat, and record observed file changes. Recurring schedules get one catch-up run after downtime; runs more than six hours late are marked missed. Active work at backend restart is failed, not retried.
- **MCP and browser API:** The backend serves JSON-RPC MCP job tools, authenticating an agent by a token derived from its ID and a server secret. Browser routes use signed session cookies, same-origin checks for state-changing requests, and indistinguishable not-found responses for missing and foreign resource IDs.
- **Frontend:** A no-build HTML/CSS/JavaScript app served by the backend covers authentication, onboarding, agents, chat, workspace transfers, and job/run history.
- **Recovery and errors:** Startup reconciles active turns and runs, verifies affected containers are stopped or restarted before serving requests, restores queued work, and then starts background loops. Users see plain failure messages; raw SDK details remain in backend logs.

A few implementation details remain unspecified in the document: whether workspace uploads may create missing parent directories, and what scheme or local setup makes the required `Secure` session cookie usable during local development. The document also notes several deliberate scope limits, including no agent/account deletion or data-retention feature, backups, signup-rate limits, workspace-disk quotas, network filtering, or horizontal backend scaling.
