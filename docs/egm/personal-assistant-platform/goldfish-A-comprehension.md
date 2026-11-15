## 1. What the document is trying to accomplish

The document proposes a browser-based personal AI assistant platform. Users can sign up, create multiple agents, choose GPT-6.1 Sol or GPT-6 Luna, chat with an agent, browse its workspace, and create or manage scheduled jobs. Agents and their work should remain available after the browser closes and after backend or container interruptions.

The design’s central boundary is one Docker container per agent. A Python backend authenticates users, checks ownership, serves the browser API, controls Docker, runs the scheduler, and connects to Codex through the Python SDK and Codex app server. SQLite stores accounts, sessions, agent metadata, chat-turn state, jobs, and run history. Separate per-agent volumes preserve workspace files and Codex conversations when a container stops or is replaced.

The document organizes implementation into three parts: backend and agent runtime; chat and workspace; then scheduled jobs, scheduler, and MCP tools.

## 2. How the system currently works as it relates to this feature

I found no current implementation files among the paths the design references. The document labels the listed files as new or extended; the named `backend/` and `agent/` directories, `pyproject.toml`, and `.gitignore` are absent. So the current system’s behavior cannot be established from this document and its referenced files.

The document does describe the proposed system’s intended behavior, but that is a target design, not evidence of an existing implementation.

## 3. What changes the feature will introduce

- **Accounts and agent onboarding:** Add sign-up, login, logout, server-side sessions, agent creation/listing/renaming, and model selection. Onboarding runs a real model turn in a temporary container. It saves the agent and creates persistent volumes only if the probe succeeds.
- **Container runtime:** Add host-side Docker management. Containers receive only their agent’s workspace and Codex-home volumes, with configured CPU, memory, and process limits. The backend starts containers on demand and stops idle ones after 15 minutes. Agent containers do not receive the Docker socket.
- **Ownership and workspace access:** Require authenticated ownership checks for user-facing agent, chat, job, and file requests. Serve file operations through a helper inside the owning container, with path traversal and symlink protections and a 10 MiB upload limit.
- **Chat and recovery:** Add a durable queue with up to three pending messages, one saved chat thread per agent, live activity streaming, and a Stop control. The backend continues turns when a browser disconnects. If a backend or container dies during a turn, it marks the turn failed and lets the user resend rather than automatically replaying it.
- **Scheduled jobs and agent tools:** Add user- and agent-created jobs backed by the same SQLite records, a scheduler, run history, cancellation, and an agent-scoped MCP endpoint. Each run gets its own Codex thread and client. Per agent, only one scheduled run can start or run at a time, though a scheduled run may overlap with chat in the shared workspace.
- **Missed runs and failures:** Coalesce in-window missed occurrences of recurring jobs into one catch-up run; record older occurrences as missed. Run an overdue one-time job if it is no more than six hours late; otherwise mark it missed. Do not retry a run left active after a backend restart. Show users plain-language failure statuses and keep raw SDK errors in backend logs.
- **Browser UI:** Add a static, no-build JavaScript interface for authentication, onboarding, agents, chat, workspace files, jobs, and run history.

**Unexplained or ambiguous in the document:** It does not specify the API request and response schemas or the exact chat/job screen flows. It describes the backend as running on a host process and the product as cloud-based, but does not explain how the service is hosted or how Docker is provisioned in that environment. The event buffer is held in backend process memory, but behavior when that buffer is lost in a backend restart is not described beyond marking active turns failed. The temporary onboarding workspace’s exact storage and cleanup mechanism is also unspecified.
