# IMPLEMENT: personal-assistant-platform

feature: personal-assistant-platform
design_doc_path: docs/designs/personal-assistant-platform.md
goldfish_path: docs/egm/personal-assistant-platform/GOLDFISH.md
goldfish_round_used: 2
human_review_gate: passed
start_date: 2026-11-05
status: in-progress

Implementation follows the approved file plan in vertical slices: authenticated accounts first, then agent onboarding with the real model probe, then one browser chat turn through the Python SDK and a real container. Jobs, workspace routes, and the MCP server are explicitly deferred by the user; shared modules include only the schema and runtime behavior required by this slice.

## Files touched

| path | change | status |
|---|---|---|
| `pyproject.toml` | Pin the Python web, password-hash, and Codex SDK dependencies. | done |
| `.gitignore` | Exclude local environments, credentials, database, and agent runtime data. | done |
| `backend/settings.py` | Central settings, paths, and secret validation. | in-progress |
| `backend/db/schema.sql` | SQLite users, sessions, agents, and chat turn tables for the vertical slice. | in-progress |
| `backend/database.py` | SQLite initialization and transaction helpers. | in-progress |
| `backend/auth.py` | Signup, login, logout, signed cookie, and current-session routes. | done |
| `backend/ownership.py` | Authenticated agent ownership lookup. | done |
| `agent/Dockerfile` | Build the isolated Codex runtime image. | done |
| `backend/containers.py` | Agent/probe volumes and containers, safe Docker invocation, and limits. | in-progress |
| `backend/codex.py` | Python SDK app-server launch, onboarding probe, chat thread, and turn streaming. | in-progress |
| `backend/agents.py` | Agent list and creation with model probe. | done |
| `backend/main.py` | FastAPI application, browser routes, static assets, and startup. | in-progress |
| `backend/activity.py` | Persist activity timestamps needed by container lifecycle. | in-progress |
| `backend/turns.py` | Durable chat turns, per-agent queue, Stop, and backend-restart reconciliation. | done |
| `backend/events.py` | Live chat events and SSE reattachment for this process. | done |
| `backend/errors.py` | User-facing model/container/turn errors. | done |
| `backend/chat.py` | Authenticated chat and Stop routes. | done |
| `backend/static/index.html` | No-build browser application shell. | done |
| `backend/static/app.js` | Signup, login, onboarding, agent list, and live chat browser flow. | in-progress |
| `backend/static/styles.css` | Basic styling for the implemented screens. | in-progress |

## Drift

No design drift identified. The user requested a staged implementation that defers jobs, workspace browsing, and the MCP server; those deferred files and features are not part of this slice.

## Verification

- step: Resumed chat smoke on 2026-11-08, using `/private/tmp/chat-smoke.py` against a temporary database and real `gpt-6-luna` container.
- result: fail
- notes: Signup and signed-cookie session lookup passed; live SSE delivered `CHAT_SMOKE_OK` and the turn completed. History reload retained the assistant reply but omitted the user prompt. The installed SDK wraps user content in `UserInput.root`; corrected `backend/codex.py` to unwrap it. This is a bug within the approved history-loading plan, with no design drift. Retest pending. Browser rendering has not been exercised.

- step: Account flow smoke: signup, session lookup, logout; then login, cookie flags, and logout revocation.
- command: Uvicorn on `127.0.0.1:8765` with temporary local secrets and a `/tmp` SQLite database; Python `urllib` requests with a cookie jar.
- result: pass
- notes: Signup/session/logout passed. Login issued `HttpOnly; SameSite=Lax` without `Secure` under local HTTP; logout revoked the server-side row, returned 401 on the next session lookup, and cleared the cookie.
- step: Python syntax/import and patch whitespace.
- command: `python3 -m py_compile backend/settings.py backend/database.py backend/auth.py backend/main.py`; `./.venv/bin/python -c 'from backend.main import app'`; `git diff --check`.
- result: pass
- notes: FastAPI app imports and exposes the signup, login, logout, session, and static routes.
- step: Real model onboarding probe and durable agent creation.
- command: `docker build --tag personal-assistant-agent:dev --file agent/Dockerfile .`; start Uvicorn with temporary test secrets and a `/tmp` database; use a Python `urllib` cookie-jar client to sign up and `POST /api/agents` with `gpt-6-luna`.
- result: pass
- notes: The model returned the exact probe response, agent creation returned HTTP 201 with `container_state: stopped`, and the server logs contained no raw SDK error. A Docker inspection confirmed the probe container and both temporary volumes were removed while the two durable agent volumes remain. The real-model login was mounted read-only from the host Codex auth file; no credential value was copied into the repository.

- step: Repeat real-model chat smoke after correcting SDK user-input parsing.
- command: `.venv/bin/python /private/tmp/chat-smoke.py` (temporary Uvicorn on `127.0.0.1:8765`, cookie-jar HTTP client, isolated SQLite database, real Docker runtime and `gpt-6-luna`).
- result: pass
- notes: Signup, authenticated session lookup, model onboarding, message submission, live SSE text deltas (`CHAT_SMOKE_OK`), terminal `completed`, and a fresh client loading both saved user and assistant messages all passed. A malformed cookie on `/api/agents` returned 401 with cookie deletion. The current read-only host Codex login worked; no provider 401 occurred. Browser rendering was not tested because browser automation is unavailable. The temporary smoke script and runtime data are outside the repository.
- step: Syntax and whitespace checks after the history fix.
- command: `.venv/bin/python -m compileall -q backend`; `node --check backend/static/app.js`; `git diff --check`.
- result: pass
- notes: Chat slice committed as `d2ac4e2`. Cookie signing now authenticates the decoded 32-byte session ID; invalid authenticated requests clear the cookie. `main.py` registers chat/recovery and uses ASGI no-store middleware compatible with SSE. `backend/codex.py` unwraps SDK user-input variants when restoring history. The slice also adds `chat.py`, `turns.py`, `events.py`, `errors.py`, container restart recovery, queue/SSE settings, and browser chat UI/styles. Shared modules remain in progress for deferred platform features. Stop, queue races, reconnect behavior, and restart recovery still need dedicated verification; `/mean-review` remains the next review handoff, and whole-platform implementation remains in progress.

## Workspace slice — 2026-11-08

Approved Part 2 resumed; jobs remain deferred. Gate check: GO, round 2, human review passed. Implement descriptor-relative container helper first, then protocol transport/routes and browser screen. Existing Elephant context covers the spec, slides, Codex reference docs and platform decisions.

| path | change | status |
|---|---|---|
| `agent/workspace_helper.py` | Single-request framed protocol, no-follow descriptor traversal, atomic capped uploads, metadata and binary reads, stale upload cleanup. | done |
| `agent/Dockerfile` | Install the workspace helper in the runtime image. | done |
| `backend/containers.py` | Async helper transport and startup cleanup. | done |
| `backend/workspace.py` | Ownership-first routes and bounded transfers. | done |
| `backend/settings.py` | Central 10 MiB upload cap. | done |
| `backend/main.py` | Register workspace routes; allow streaming uploads past JSON middleware. | done |
| `backend/static/app.js` | Workspace navigation, browse, preview and transfers. | done |
| `backend/static/styles.css` | Workspace screen styles. | done |

### Workspace clarification and interim verification

- drift: Existing containers keep their original image filesystem after a rebuild; the helper would otherwise be absent. Resolved as a small Part 2 `backend/containers.py` clarification: bootstrap copies the helper only when absent. No persistence or lifecycle decision changed. Design doc edited in place before validating compatibility.
- implementation choice: Stage incoming raw uploads in a temporary spooled stream (1 MiB memory threshold, 10 MiB total cap), then transfer to the container helper. Oversized/disconnected HTTP requests never create a container temporary file or replace an existing destination. Parent resolution and all actual workspace reads/writes remain inside the owning container.
- interim real Docker smoke: upload/list/open/download, ownership on all four routes, traversal, binary nested files, symlinks, FIFO and missing parent passed. The declared-size test client attempted sending the rejected body and raised BrokenPipe; corrected the harness to read the early 413 without transmitting an oversized body. Full repeat pending.

### Workspace final verification

workspace_status: complete
workspace_next_step: /mean-review

- command: `docker build --tag personal-assistant-agent:dev --file agent/Dockerfile .`
- result: pass
- notes: Final image includes the Python helper; image ID `sha256:a44305f453d4b678b5d57105a2af1b449f2689e0c141b58cadc1a43be915a120`.
- command: `.venv/bin/python /private/tmp/workspace-smoke.py`
- result: pass
- notes: Real Uvicorn on port 8766, isolated SQLite database, two signed-in users, real model onboarding (`gpt-6-luna`), and a real owning Docker container. Uploaded UTF-8 text, listed it, opened it as text/plain, and downloaded byte-identical bytes with attachment/nosniff headers. All four routes rejected traversal with 400 and another user's agent with 404; foreign-agent traversal also returned 404 before path validation. Nested binary transfer passed. Symlink files and symlink parent components failed; FIFO opening and missing upload parents failed. Both declared-length and chunked bodies exceeding 10 MiB returned 413 without partial files. Premature helper EOF preserved an existing destination and removed temporary data. Missing helper bootstrap worked in an existing container. Access restarted a stopped container, preserved files, and removed stale upload temporaries. A 1,500-file directory listing exceeded 64 KiB of protocol metadata and passed. Temporary test containers/volumes were removed by the harness. Final test log: `/var/folders/xv/1c5jqcv13mq6vlnfs0nn_6b40000gn/T/workspace-smoke-hshbbiqy/server.log`.
- command: `.venv/bin/python -m compileall -q backend agent`; `node --check backend/static/app.js`; `git diff --check`
- result: pass
- limitations: Browser interaction was not automated; no browser tool is available. The Files screen uses textContent for previews and names, displays non-openable symlinks, and surfaces file-transfer API errors. Browser previews/downloads currently buffer in browser memory; backend downloads stream without whole-file buffering. Jobs remain deferred and whole-platform implementation remains in progress. This slice is ready for the separate `/mean-review` handoff.

## Part 3 — staged jobs implementation, 2026-11-08

Gate: GO, Goldfish round 2, human review passed. Elephant context: spec, slides, AGENTS.md, Codex SDK/container references, and recorded lifecycle/isolation/scheduling decisions. User authorizes three separate commits: (1) persisted user jobs/cancel/UI, (2) independent scheduled execution/history, (3) scoped MCP/config/token and real agent scheduling. README updated at each stage.

Small file-plan clarification resolved before implementation: add the user-requested root `README.md` updates and `tests/test_jobs.py` for durable scheduler/isolation regression coverage to Detailed Implementation. No product decision changes. Existing platform work outside Part 3 remains separate.

| path | Part 3 change | status |
|---|---|---|
| `backend/db/schema.sql` | Jobs and run tables, constraints/indexes; additive startup migration. | done |
| `backend/jobs.py` | Validated UTC schedules, shared scoped services, browser routes and cancel. | done |
| `pyproject.toml` | Pin croniter for five-field UTC schedules. | done |
| `backend/main.py` | Register jobs now; recovery/scheduler and MCP in later stages. | done |
| `backend/static/app.js` | Jobs creation/list/cancel/history UI. | done |
| `backend/static/index.html` | Declarative jobs template used by dynamic screen. | done |
| `backend/static/styles.css` | Job forms, status/history layout. | done |
| `README.md` | Current feature/status updates at each stage. | done |
| `tests/test_jobs.py` | Schedule/isolation and scheduler state regression tests. | done |
| `backend/scheduler.py` | Durable claims, queues, catch-up, recovery and loop. | done |
| `backend/turns.py` | Independent scheduled clients, cancellation, snapshots and finalization. | done |
| `backend/codex.py` | Scheduled client/thread helpers. | done |
| `backend/settings.py` | Central poll/lateness/MCP timeout settings. | done |
| `backend/mcp.py` | HMAC request context and strict JSON-RPC job tools. | done |
| `backend/containers.py` | Generated read-only config, scoped env token, compatibility recreation. | done |

### Stage 1 verification — pass

- `.venv/bin/python -m unittest discover -s tests -v`: two tests passed (strict schedules, impossible dates, five-field UTC cron, scoped lookup and idempotent cancellation).
- `.venv/bin/python /private/tmp/part3_smoke.py stage1`: passed real HTTP account creation, Docker/model onboarding, user-created job list/cancel, invalid schedule 400s, and foreign-user 404s. Headless installed Chrome created and cancelled a job through the Jobs screen with no page errors; screenshot in `/var/folders/xv/1c5jqcv13mq6vlnfs0nn_6b40000gn/T/part3-smoke-i9wo2npf/stage1-jobs.png`. Temporary test state is outside Git and retained only for stages 2/3.
- `.venv/bin/python -m compileall -q backend tests`, `node --check backend/static/app.js`, `git diff --check`: passed.
- Stage 1 files done: schema, jobs shared CRUD/browser routes, main router, croniter dependency, jobs template/JS/styles, README status and initial regression tests. No scheduler or MCP execution is enabled in this commit.

### Stage 2 concurrency investigation

The first real concurrent-client check failed during fresh `/codex` SQLite initialization (`failed to initialize sqlite state runtime`). Scheduler is not registered/enabled yet. Investigating serialized one-time SDK initialization before concurrent clients; no change to the agreed independent-thread execution policy. Re-test pending; do not enable overlap until it passes.

### Stage 2 implementation and resolved initialization drift

Serialized a first SDK initialization per Codex-home volume during container bootstrap. After warming initialization, the real concurrency check passed simultaneous independent turns and fresh-client resume/read of both threads. This preserves the approved overlap policy; the design's Codex bootstrap paragraph now records the initialization prerequisite. Scheduler enabled only after the passing check.

Implemented scheduler claims and UTC cron catch-up, late/missed outcomes, per-agent queues, capacity deferral without changing queued state, startup reconciliation, independent scheduled clients/threads, active-run cancellation, observed metadata/SDK file changes, run conversations, lifecycle hooks and README. Capacity is acquired while the row remains queued so a full platform never falsely records a run attempt; cancellation and lateness are rechecked before submission. Central six-hour lateness and ten-second MCP timeout were absent in earlier slices and are now defined alongside the five-second scheduler poll.

### Stage 2 verification — pass

- `.venv/bin/python /private/tmp/part3_smoke.py concurrent`: after serialized bootstrap, concurrent independent client/thread turns succeeded and both saved conversations resumed/read through fresh clients.
- `.venv/bin/python /private/tmp/part3_smoke.py stage2`: created a user job 60 seconds ahead; real scheduler ran it with a separate Codex thread and client, saved due/start/finish times, returned `SCHEDULED_SMOKE_OK`, and observed `scheduled-smoke.txt`. Independent chat remained on its own thread. Cancelling the completed one-time job returned its unchanged completed status. The final browser assertion initially failed because a test selector expected only one assistant message; this was a harness error, corrected to select the first assistant message.
- `.venv/bin/python /private/tmp/part3_smoke.py stage2-ui`: real Chrome showed the completed run history and opened its saved conversation without page errors; screenshot `stage2-jobs.png` under the same temporary stage-1 artifact directory.
- `.venv/bin/python /private/tmp/part3_smoke.py cancel-active`: a real scheduled Python command created a start marker then slept; cancelling it recorded cancelled, removed its processes (verified `/proc`), and a concurrently executing chat command completed with `CHAT_SURVIVES_CANCEL_OK`. The scheduled command did not create its completion marker.
- `.venv/bin/python -m unittest discover -s tests -v`: 10 tests passed, including idempotent claims, inclusive six-hour catch-up, old misses, cancellation finality, capacity deferral, and restart recovery without replay. Compileall, JavaScript syntax, and whitespace checks passed.
- Stage 2 files done: scheduler, turns, Codex helpers, container initialization, central settings, run conversation route/cancel integration, lifecycle startup/shutdown, regression tests and README. MCP is still deferred until the next commit.

### Stage 3 implementation

Added stateless MCP 2025-03-26 JSON-RPC with strict advertised/validated tool shapes, constant-time HMAC bearer checks, a ContextVar containing only the authenticated agent/app, ten-second request timeout, bounded JSON, and no session-cookie authorization. Shared job wrappers accept no agent argument. Generated per-agent config contains only scoped URL and bearer environment-variable name. Docker receives the derived token through its environment by name (not command arguments); config is mode 0400 and bind-mounted read-only. Startup upgrades/recreates existing incompatible or rotated-token containers while preserving their volumes and stopped/running state. Probe config is removed alongside temporary runtime data. README now binds the backend to 0.0.0.0 for container access and documents the active MCP settings.

### Stage 3 verification — pass

- `.venv/bin/python /private/tmp/part3_smoke.py mcp-contract`: passed real JSON-RPC initialization/tools schemas, session-cookie-only 401, malformed/mismatched bearer 401, rejection of injected agent IDs, and scoped list/cancel across two real agents. Verified generated config mode 0400, read-only mount, absence of token/secret in config, and the derived token in the owning container's environment. A second real onboarding probe succeeded with the MCP-enabled config and cleaned its temporary config.
- `.venv/bin/python /private/tmp/part3_smoke.py stage3`: asked the real agent in chat to call list_jobs and create_job for one minute after current UTC. The agent-created job appeared through the shared jobs API, ran in its own thread, returned `AGENT_SCHEDULE_SMOKE_OK`, and recorded `agent-scheduled-smoke.txt`. Real Chrome loaded the Jobs screen, run history, and saved conversation with no page errors (`stage3-jobs.png` in the temporary artifact directory). Then the agent created a second minute-ahead job, found it with list_jobs, and cancelled it with cancel_job; status became cancelled with no run submitted.
- `.venv/bin/python /private/tmp/part3_smoke.py rotate`: rotated the temporary MCP master secret and restarted the backend. Both existing running and stopped test containers received new container IDs while retaining their prior running/stopped states, workspace files and saved chat. The old token returned 401; the newly derived token worked. Starting the previously stopped container through file access also worked.
- `.venv/bin/python -m unittest discover -s tests -v`: 15 tests passed, covering schedule validation/scoping, durable scheduler transitions, token-agent binding, closed tool shapes/context isolation, config permissions and environment-based token injection/rotation.
- `.venv/bin/python -m compileall -q backend tests`, `node --check backend/static/app.js`, `git diff --check`: passed.

part3_status: complete
part3_end_date: 2026-11-08
part3_next_step: /mean-review

Part 3 implementation is ready for the separate mean-review handoff. Whole-platform status remains in progress because automatic idle shutdown and dedicated OOM-event monitoring are still unfinished and outside this request. README describes the implemented features, actual environment settings, host binding, shared-owner login and concurrent-workspace limitations. No test credentials or generated runtime files are included in Git.

- Cleanup: `.venv/bin/python /private/tmp/part3_smoke.py cleanup` passed; removed only the two temporary test-agent containers and their workspace/Codex volumes. Logs and Chrome screenshots remain outside the repository for inspection.

## Chat attachments iteration — 2026-11-08

User requests a chat-only attachment control and appended full-path message line, reusing the existing upload route and preserving Files/UI upload rules. Implemented paperclip/multiple selection, immediate queued uploads, existing-name collision suffixes (including same-origin tab coordination with Web Locks), attachment status/removal, and a send-time snapshot of uploaded paths. Paths use JSON string quoting so unusual filenames cannot forge extra attachment lines. New selections during a send remain for the next message; failed sends retain the draft and selected files. The existing 32 KiB prompt limit still applies to the appended line.

Supporting prerequisite: container setup creates the reserved `uploads` directory relative to an O_NOFOLLOW workspace directory descriptor. It never follows/replaces an existing entry; symlink rejection remains in the unchanged upload helper/route. Uploads still require existing parents and retain the ownership-first and 10 MiB checks. Files screen and upload route are unchanged.

| path | change | status |
|---|---|---|
| `backend/static/app.js` | Chat paperclip, multi-file uploads/collision naming/status and full-path message line. | done |
| `backend/static/styles.css` | Chat composer and attachment list styling. | done |
| `backend/containers.py` | Create reserved uploads directory during owning-container setup. | done |

Verification pending: real browser attachment flow and real file-reading replies with both `gpt-6-luna` and `gpt-6.1-sol`.

Interim browser verification: both real model onboarding probes passed. The first test expected an arbitrary file marker in the assistant's prose, but the assistant correctly summarized the two files without that marker. Corrected the harness to accept the substantive file summary and independently require the marker in the saved SDK command output, proving an actual file read. No implementation change was needed. The full `gpt-6-luna` rerun passed; `gpt-6.1-sol` verification remains in progress.

### Chat attachments final verification — pass

- `.venv/bin/python /private/tmp/attachments-smoke.py`: passed real Docker/model onboarding and headless Chrome flows for **both `gpt-6-luna` and `gpt-6.1-sol`**. Clicked the paperclip, selected multiple text files, sent the exact question `what does my file say?`, and confirmed substantive correct replies. Saved SDK command output contained a random marker present only in the uploaded file, confirming both agents actually read it.
- Seeded an existing `note.txt`, selected two more files with that same name, and verified uploads became `note (1).txt` and `note (2).txt`, preserving the original bytes. The submitted and restored chat messages contained both full `/workspace/uploads/` paths and displayed names. Picking `next.txt` during the active turn succeeded and kept it attached to the next draft rather than the sent message.
- Oversized file selection displayed the 10 MiB error, prevented sending failed attachments, and retained typed text. A direct oversized upload still returned server-side 413. Another signed-in user received 404 on upload to the tested agent. Replacing the reserved uploads directory with a symlink caused listing/upload to fail with 400; bootstrap left the symlink untouched. The original directory was restored before cleanup.
- Existing Files-screen code, workspace upload route, and helper rules are unchanged. Collision checks are coordinated among chat tabs on the same origin; the existing replace-on-upload API remains unchanged for other writers.
- `.venv/bin/python -m unittest discover -s tests -v`: all 15 existing regression tests passed. `.venv/bin/python -m compileall -q backend`, `node --check backend/static/app.js`, and `git diff --check` passed.
- Test artifacts (backend logs and per-model browser screenshots) remain outside Git in the temporary `attachments-smoke-*` directory reported by the harness. Temporary agent containers and their volumes were removed. No real credentials or runtime data are committed.

chat_attachments_status: complete

## Review fixes: queued chat tracking

Keep one live stream attached to the executing chat turn and reconcile the next active/queued turn after its final event. Ignore late events from superseded streams and surface history refresh errors. Regression: Node VM controller test exercises two queued turns, second-turn activity, stale first-turn events and the Stop target. Full unittest discovery passed (16 executions).

## Review fixes: bounded chat waits

Apply the configured client deadline to interruption, final client cleanup and prompt submission while holding the Stop lock. Added stalled-interrupt, stalled-close and stalled-prompt regression tests that verify completion within a bounded deadline and lock release. Full suite passed (19 executions). Container fallback is addressed separately below.

## Review fixes: safe stale-upload cleanup

Tag only platform-created partial uploads with a Linux file extended attribute and clear it before publication. Cleanup checks that marker as well as the temporary name; valid user dotfiles survive. Existing containers receive the current helper before bootstrap cleanup. Legacy unmarked partials are intentionally preserved because their origin cannot safely be inferred. Rebuilt personal-assistant-agent:dev; both workspace regressions passed inside the Linux image. Host suite passed (21 executions, these two Linux-only tests skipped on macOS).

## Review fixes: truthful scheduled cancellation

Disable future claims immediately, but leave starting/running executions nonterminal until their client stops. Failed shutdown returns 503, retains the execution handle and exposes a Retry cancellation action. Normal runner cleanup uses the same rule rather than overriding failed shutdown with a terminal result. Bound scheduled prompt submission while the cancellation lock is held. Three regressions cover failed interrupt/close plus successful retry, cancellation during startup, and failed normal-run cleanup. Full suite passed (24 executions, two Linux-only tests previously verified in Docker). README explains pending cancellation.

## Review fixes: isolate SDK shutdown from the shared container

Replaced container-wide Stop fallback with a per-client launcher and private Unix shutdown socket. The launcher owns one app-server process group, escalates TERM to KILL within bounded waits, and acknowledges only after reaping the child. Both chat and scheduled SDK clients use it; the launch program is supplied directly through docker exec, so existing containers use the current code. Failed shutdown leaves chat running and returns retryable 503. Bounded history reads that share cancellation locks as an additional Stop-liveness safeguard.

Regression tests cover forced process-group escalation while another launcher survives, chat shutdown failure with an unaffected registered scheduled run, retry, and stalled history reads. Full host suite passed (27 executions, two Linux workspace tests separately passed in Docker). Two real Codex app-server clients in a temporary Docker container initialized successfully; after shutting down the first, the second accepted a fresh thread/start request. No model credentials were needed. README describes scoped Stop and retry behavior. This implements the approved separate-client cancellation model; it adds no new product policy.

## Review fixes: dispose browser chat streams

A chat-screen lifecycle observer closes its current EventSource on navigation/logout, disconnects itself, and prevents stale events or pending history refreshes from reopening a detached screen. The browser regression covers leaving an active stream and leaving while a final-event refresh is pending. Both Node cases and the full host suite passed (27 unittest executions, two Linux-only skips).

## Review fixes: release finished event buffers

Evict a finished turn's event state once its last subscriber leaves, or immediately when it finishes without subscribers. Active turn replay remains available. SSE reconnects for evicted completed turns restore their durable snapshot, emit the saved terminal status and close; they cannot leave a phantom running Stop button. Regressions cover 2,000 completed turns, multiple subscribers, active replay, stale cursors, and a completed-turn SSE reconnect. Full host suite passed (31 unittest executions, two previously verified Linux-only skips); both browser controller regressions pass.

## Review fix follow-up: duplicate cancellation

A concurrent cancellation can select a running row just before another request stops it. Return the already-saved terminal result if its handle has since been retired, rather than reporting a spurious 503. Extended the failed-shutdown/retry regression with this duplicate request. Final suite passed (31 unittest executions, two Linux-only tests verified separately); git diff --check passed.

## Front-end fixes: chat following and home Jobs navigation

Moved live activity into the conversation scroll area. The viewport follows new content while at the bottom, pauses when the reader scrolls upward, and resumes near the bottom. Completed activity collapses above the final saved reply; if the reader paused, it stays expanded to preserve their reading position. Completion status no longer duplicates the full answer above the conversation. Agent-list controls wrap to fit the panel.

The Jobs click handler was already present. Fresh Chrome navigation worked for both agents; reproducing an older index without #jobs-template produced `Cannot read properties of null (reading 'content')`. Build the Jobs panel directly from constant markup in app.js so navigation no longer depends on that template. A Node regression clicks the actual home buttons for two agents without a template and checks their scoped API URLs.

Verification: four Node browser-controller regressions passed, including follow/pause/resume and Jobs scoping; the Python test wrapper, JavaScript syntax check and git diff --check passed. Real headless Google Chrome used two newly created test agents and the actual backend: both home Jobs buttons opened successfully. A real gpt-6-luna request streamed a 17,726-character answer; viewport bottom gap was zero during following and after completion, upward scrolling stayed fixed while text grew, and returning to the bottom resumed following. The final activity was collapsed and preceded the reply. An index without the Jobs template opened Jobs without page errors after the fix. Browser screenshot and server logs remain outside the repository under the frontend-scroll test run directory. No backend code or behavior changed.

## Front-end jobs: local scheduling presets and local timestamps

Replaced manual UTC/cron form fields with a local datetime picker and hourly, daily-at-time and weekly-on-day-at-time presets. One-time input converts using the selected date's local offset; recurring presets freeze the current offset and correctly roll UTC days/weekdays, including fractional-hour zones. Lists describe supported recurring patterns in local time; arbitrary MCP-created cron remains supported as a custom recurring schedule with a locally formatted next run. Schedule, next-run, due, start and finish timestamps use local dates and zone abbreviations. The form and README explain that fixed-offset recurrences can shift an hour at daylight saving changes. Backend routes, UTC persistence and agent MCP tools are unchanged.

Validation: five Node controller regressions and their Python wrapper passed, including one-time winter/summer conversion, nonexistent spring-forward input, half-hour offsets, hourly minute alignment, weekly UTC day rollover, local time abbreviations and recurring display. JavaScript syntax and git diff --check passed. Real Google Chrome in America/Detroit created a one-time job using the picker two minutes ahead: 2026-11-08 17:57 local became exactly 22:57:00 UTC. The actual job started at 17:57:09 EST and completed at 17:57:12 EST with LOCAL_TIME_JOB_OK; run history rendered due, start and finish locally. A daily 23:40 job stored 40 4 * * * and displayed Every day at 11:40 PM EST; its persisted list response matched and it was cancelled after verification. Chrome reported no page errors. Logs and screenshots are outside the repository under the jobs-local test directory.

## Idle-container shutdown

Confirmed no idle background loop existed. Added a startup-owned loop that sweeps every 60 seconds using Settings.idle_timeout_seconds (15 minutes by default). It rechecks activity and starting/running chat/job rows under the same per-agent lock used by lazy container startup. In-process operation guards protect SDK cleanup and snapshots after terminal rows are saved, and refresh activity at operation completion. Shutdown waits for an in-flight Docker stop before releasing that lock. Failed stops remain eligible for retry. Stops retain named workspace and Codex volumes.

Centralized container starting/running state transitions for chat, files and jobs. Scheduled runs become starting during container startup; capacity failures return the same run to queued without creating another execution attempt. Browser file/chat loading messages explain that an idle agent may be starting. README now lists idle shutdown as working and leaves dedicated OOM-event monitoring in progress.

Validation: full suite passed (41 unittest executions; two Linux-only workspace regressions are skipped on macOS and were verified separately in the agent image). Nine new idle tests cover stopping, active starting/running chat and scheduled work, timer reset, activity recheck after lock contention, terminal cleanup protection, start/stop serialization, cancellation during an in-flight stop, failed Docker stop retry state and loop lifecycle. Another regression checks scheduled-run starting state during container startup. Existing capacity/cancellation and browser regressions pass; JavaScript syntax and git diff --check pass.

Real-container validation used a temporary app with a two-second idle timeout while retaining the actual 60-second startup loop. The background loop stopped an idle agent. File access restarted it through starting/running, and the uploaded file matched byte-for-byte. Chat then restarted the stopped container; an explicit sweep after the short timeout while its shell sleep command was active left it running. A scheduled job also restarted through starting, completed its real Codex request, and retained the same workspace file. Test-only sweep hooks and settings overrides were outside the repository. Logs remain in the idle-smoke temporary directory; test resources are cleaned separately.


## Chat reply downloads

Reconstruct changed workspace file paths from durable Codex file-change items on the final assistant message of each finished turn. The browser renders deduplicated download chips below that reply, including after history reload. It also checks absolute workspace paths mentioned in replies against the existing directory-list route, including quoted names with spaces and Markdown links, and offers only regular files. Downloads use the existing owning-agent workspace route; a deleted file produces a plain error. No workspace route, helper, Files screen, or persistence schema changed.

Validation: real Chrome with both gpt-6-luna and gpt-6.1-sol submitted “create a file called notes.txt containing hello”, clicked the chip, and verified downloaded bytes against the workspace file and hello content. Both models restored chips after history reload, denied another account’s download with 404, and displayed the missing-file error after deleting the test file. No browser page errors occurred. Screenshots and server logs are outside the repository in the chat-download temporary directory. Full suite passed (43 unittest executions, two existing Linux-only skips); seven Node controller tests passed. New regressions cover durable final-reply metadata, changed/deleted/moved/unsafe paths, regular-file filtering, deduplication/history reconstruction, and the owning-agent download URL and missing-file error.
