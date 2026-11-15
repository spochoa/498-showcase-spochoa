NOT-READY

1. §4, Parts 1–3 name route handlers but don’t define HTTP paths, methods, request and response shapes, or most error codes. What API contract should the backend and browser implement? (doc: §4, `backend/main.py`, `backend/auth.py`, `backend/agents.py`, `backend/chat.py`, `backend/workspace.py`, `backend/jobs.py`)

2. §4, Part 1 says the browser cookie contains an opaque session ID and is signed, but doesn’t specify cookie flags, signing format, or session lifetime. What are those requirements, and how should the backend handle missing or invalid secrets? (doc: §4, Part 1, `backend/auth.py`, `backend/settings.py`)

3. §4, Parts 1–3 describe tables and some fields, but leave chat and queue status values, key constraints, foreign-key behavior, and how a stopped queued message remains in history unspecified. What database contract should handlers and the scheduler rely on? (doc: §4, Parts 1–3, `backend/db/schema.sql`)

4. §4, Parts 1 and 2 require Codex app server through the Python SDK, but don’t give the app-server command, SDK calls and event shapes, or the supported relationship between `openai-codex==0.163.0` and CLI `@openai/codex@0.166.0`. What runtime contract should `backend/codex.py` implement? (doc: §4, Part 1, `pyproject.toml`, `agent/Dockerfile`, `backend/codex.py`)

5. §2 and §4 say users choose GPT-6.1 Sol or GPT-6 Luna, but don’t give the model IDs to validate or pass to Codex. What exact IDs should be used? (doc: §2, §4, Part 1, `backend/settings.py`, `backend/agents.py`)

6. §2 says onboarding runs one real turn, but doesn’t specify its prompt, what counts as success, or whether the temporary probe’s Codex home or conversation needs any special setup. What should the probe do and verify? (doc: §2, §4, Part 1, `backend/agents.py`, `backend/codex.py`, `backend/containers.py`)

7. §2 says a request starts a container “including after a stop or deletion,” while §4 describes turn Stop and idle container stopping but no user-facing container stop or agent deletion operation. What does “stop or deletion” mean in the intended product, and which operation should the implementation expose? (doc: §2, §4, Parts 1–2, `backend/containers.py`, `backend/chat.py`)

8. §4, Part 1 puts activity tracking in `backend/activity.py`, but doesn’t say how last-activity state survives a backend restart. How should the idle stopper decide whether an already-running container is idle after restart? (doc: §4, Parts 1–2, `backend/activity.py`, `backend/containers.py`)

9. §4, Part 2 specifies helper functions and says requests go over stdin and file data over stdout, but doesn’t define framing, request/response fields, or binary transfer behavior for downloads and streamed uploads. What protocol should `backend/workspace.py` and `agent/workspace_helper.mjs` use? (doc: §4, Part 2, `backend/workspace.py`, `agent/workspace_helper.mjs`)

10. §4, Part 2 says to inspect path components with `lstat`, use `O_NOFOLLOW`, and keep resolved paths under `/workspace`, but doesn’t define whether in-workspace symlinks may be opened or how to prevent path-component changes between validation and file access. What symlink and race-safety behavior is required? (doc: §4, Part 2, `agent/workspace_helper.mjs`)

11. §4, Part 2 uses `after_event_id`, a bounded in-memory event buffer, and a conversation reload when a cursor predates the buffer, but doesn’t define event ID scope/format or how the browser obtains and persists its cursor. What replay contract should the SSE endpoint and client follow? (doc: §4, Part 2, `backend/events.py`, `backend/chat.py`, `backend/static/app.js`)

12. §4, Part 3 calls for cron expressions in UTC and adds `croniter`, but doesn’t define accepted cron syntax or invalid-schedule behavior. Which cron dialect and validation response should job creation use? (doc: §4, Part 3, `backend/jobs.py`, `backend/scheduler.py`)

13. §4, Part 3 says scheduled runs wait in a durable per-agent queue, but doesn’t specify their dispatch order when multiple runs are queued for one agent. Which run should be considered first, and how should equal-due-time runs be ordered? (doc: §4, Part 3, `backend/scheduler.py`)

14. §4, Part 3 says the run history records changed files, and `backend/turns.py` collects `FileChangeThreadItem` events, but doesn’t establish whether those events capture filesystem changes made by shell commands. What evidence should define the changed-file list? (doc: §4, Part 3, `backend/turns.py`, `backend/codex.py`)

15. §4, Part 2 says `backend/errors.py` maps failures to “approved plain chat/job statuses,” but doesn’t enumerate the complete statuses and user messages for each failure type. What exact status/message mapping should the UI and database use? (doc: §4, Part 2, `backend/errors.py`, `backend/turns.py`)

16. §2 and §4, Part 1 specify failure handling after a backend restart, but don’t specify behavior for a graceful backend shutdown with active turns or containers. Should shutdown interrupt active work, leave it running, or follow another policy? (doc: §2, §4, Parts 1–3, `backend/main.py`, `backend/turns.py`, `backend/scheduler.py`)
