# Critique of `docs/designs/personal-assistant-platform.md`

The design leaves several implementation-critical behaviors unspecified and contains contradictions between the API contract and the planned state transitions. A fresh implementer would have to make decisions that affect security, data integrity, and user-visible behavior.

I found no referenced implementation files to inspect: every code and configuration path is marked “new” or “extended,” and `git ls-files` lists only the design document among those paths. Consequently, the Codex SDK calls, container behavior, and MCP wiring below cannot be verified against implementation.

## Blocking gaps and contradictions

- **The MCP server is not actually connected to Codex.** The design specifies an MCP endpoint and HMAC token, and says to put agent configuration in place. It does not specify the Codex MCP configuration that registers this endpoint, how that configuration gets into `CODEX_HOME`, or how the server URL and token are passed to each app-server process. Without that link, the agent will not have the advertised job tools.
- **Chat’s capacity contract conflicts with its asynchronous response.** The API says a full container cap returns `503` for new interactive starts. Chat submission instead returns `202` while the turn is `starting`, and the worker may discover the full cap afterward. The document does not say whether submission reserves a slot, starts the container before accepting the turn, or reports an asynchronous failure.
- **Stop has incompatible return behavior.** The API promises `{"status":"cancelled"}` after stopping. The turn logic says a stop that loses a race returns the saved terminal result, such as `completed`. The endpoint’s actual status and response schema are therefore undefined for a documented race.
- **The job cancellation race is underspecified.** A run can be changed from `queued` to `starting`, then begin container startup outside the transaction. Cancellation is said to mark queued and starting work cancelled “so dispatch cannot start them,” but no lock or conditional check is specified between that transition and container startup. The run may start after cancellation, or be marked cancelled while its turn runs.
- **MCP authentication is described inconsistently.** One section says invalid tokens return HTTP 401 with a JSON-RPC authentication error; another calls them JSON-RPC errors without defining the HTTP behavior. The HMAC-derived token’s format, comparison input, rotation timing, and handling of an agent whose token changes while it is running are also not specified.
- **The turn/thread write order is incomplete.** The design does not establish exactly when the first chat thread ID is persisted relative to thread creation and turn start. A crash in that gap can leave a saved turn with no recoverable thread, or a thread that the database cannot find.
- **“One container per agent” and restart recovery are not consistently scoped.** Acceptance says every surviving running container is restarted or stopped before the backend serves. The startup algorithm only restarts containers for agents with interrupted turns or runs. It does not say what happens to surviving containers for idle agents.

## State, persistence, and recovery

- The schema description mixes “chat turns and queued messages” with a later instruction to “keep queued chat rows separately.” It never defines whether a queued message has one row or two, how IDs relate, or which table supplies the chat history and queue count.
- The document names statuses in several places, but does not define all legal transitions or which component owns them. For example, chat has `final_status` as well as turn status, while runs do not; queued job runs can expire, be cancelled, or start while container work is in progress. Conditional updates are mentioned for some races, but not as a complete state-transition model.
- `jobs.status = completed` is ambiguous. A one-time job becomes completed once its run reaches *any terminal state*, which includes failed, cancelled, and missed. That makes “completed” mean “finished processing” rather than “succeeded,” but the UI and API do not distinguish those meanings.
- Startup recovery specifies recovery of active turns/runs and leftover onboarding probes, but not reconciliation of orphaned containers or named volumes left by a crash during agent creation, volume creation, or container startup. Exception cleanup does not handle process death.
- The design says active turns are failed at restart and queued messages are preserved, but does not state how queued work behaves if the agent has no saved chat thread, if its thread cannot be read, or if the Codex home volume is missing or corrupt.
- Graceful shutdown and abrupt backend death have different recovery paths, but no timeout or fallback is specified if SDK-client close, container restart, or Docker confirmation hangs.
- SQLite durability details stop at WAL and transaction helpers. There is no stated backup/restore process, migration failure behavior, database corruption response, disk-full behavior, or policy for concurrent long-running transactions.
- Run history and chat history have no pagination or retention policy. Long-running accounts can grow the SQLite database, Codex home volumes, and response sizes without bound; the document explicitly says there are no disk quotas.

## Scheduling semantics

- Catch-up behavior needs a precise rule for persisted run rows. The scheduler says to mark occurrences more than six hours late as missed, coalesce eligible missed occurrences into one catch-up run, and use a unique `(job_id, due_at)` key. It does not say whether every coalesced occurrence gets a `missed` row, which due time is used for the catch-up row beyond “latest eligible,” or how a partially completed scan resumes after a crash.
- A queued run can age past the six-hour limit while waiting for a container slot. The design says it expires, but does not specify whether the scheduler changes it to `missed` before or after dispatch’s `starting` transition, or how that races with cancellation.
- The exact boundaries for one-time jobs are unclear: whether a timestamp exactly equal to creation time is valid, how past timestamps are accepted, and whether the API creates a job that immediately becomes missed.
- It is not specified how cron expressions that never produce a next occurrence, invalid-but-accepted `croniter` forms, or schedule calculations at minute boundaries are handled.
- The `next_run_at` and job status update rules for cancelled, failed, and missed one-time jobs are not fully tied to the schema or response.
- Per-agent scheduled-run ordering is specified, but fairness across agents is not. With ten slots and a queue that retries, some agents could be delayed indefinitely. Interactive work, probes, and scheduled work also compete for capacity without a priority or fairness policy.
- A scheduled run’s pre/post workspace snapshot can fail or exceed the 30-second helper timeout on a large workspace. The document does not say whether that fails the run, runs it without change history, or blocks execution.

## Runtime and SDK assumptions

- Closing a per-turn SDK client is assumed to stop the active command. The design does not establish that closing the client terminates the app-server process and all command descendants, or how lingering processes are detected and killed. This matters for Stop, cancellation, OOM reporting, and container shutdown.
- Each turn gets a separate app-server process while chat and scheduled work share one `CODEX_HOME`. The design acknowledges this cross-process access needs verification but supplies no locking, serialization, or fallback if concurrent app-server access corrupts or conflicts over Codex state.
- The “20 workers” rationale assumes a fixed maximum of one chat and one scheduled run per running agent. Workspace operations and thread reads also execute work, and the limit’s relationship to SDK subprocesses, Docker exec calls, and asyncio tasks is not defined.
- OOM events are associated with “the active turn for that agent,” but chat and a scheduled run may overlap. The document does not say whether an OOM fails both operations, how an event is attributed, or how a late/duplicate Docker event is reconciled with run status.
- The exact Codex event contract is delegated to implementation (“inspect SDK event method/payload types”) without defining required event fields or behavior when command status, exit code, `FileChangeThreadItem`, or final-response data is missing or changes in the pinned SDK versions.
- The SDK and CLI versions are pinned, but the container base image, Node version, and image build/pull lifecycle are not. There is no specified response if the configured image is missing, cannot build, or its Codex CLI version does not match the backend SDK.
- The selected model IDs are accepted as literals, but the design does not define what happens if either model is unavailable, renamed, or rejected by the SDK after the probe succeeds.

## Container and credential boundaries

- The test login mount is explicitly shared across every agent container. That is a substantial authority boundary, not just a refresh inconvenience: any agent with command access can inspect or use its mounted credential. The design labels this a course limitation but does not state what the user can access through that shared account or how the UI communicates the scope.
- The MCP token is a deterministic HMAC value with no expiry or per-container revocation. Rotation requires restarting all containers, but no startup or operation is specified for a token-secret change while queued turns or jobs exist.
- The token is passed as `AGENT_MCP_TOKEN` into a container where model-chosen commands have full access. The document does not specify whether it is exposed in process listings, logs, crash reports, or SDK event payloads, or ensure those are redacted.
- Containers have unrestricted network access, and the backend listens on `0.0.0.0`. The design acknowledges outbound access but does not specify which host services are reachable through the Docker network or whether containers can reach other backend routes. MCP authentication protects the tool endpoint, but does not address the rest of the host-facing surface.
- Docker startup and cleanup commands have no deadlines, retry rules, or handling for a stuck container. The cap counts running containers, but there is no explicit reservation or release behavior for the interval between creating and confirming a container.
- It is unclear whether the backend needs a Docker image already built, pulls it, or builds it on startup; nor what the user sees when Docker is unavailable.
- The document says “place `config.toml` first” but does not define its contents, whether it is in the persistent Codex home, how it is safely written, or whether an agent’s commands can modify it between turns.

## Workspace safety and file behavior

- Descriptor-relative opens with `O_NOFOLLOW` are a good direction, but the path contract does not define treatment of NUL bytes, backslashes, repeated separators, Unicode normalization, empty names, or platform-specific path syntax. The helper’s component parsing must be exact to uphold the stated boundary.
- Upload “rejects a symlink target,” but the atomicity rule for checking that target and renaming the temporary file over it is not specified. Concurrent agent writes or file replacements can race the check.
- Temporary upload cleanup is specified for oversize uploads, but not client disconnects, backend/helper termination, disk-full errors, or process crashes. Stale temporary files can accumulate.
- File download size is unbounded, even though uploads are capped. There are no limits on workspace total size, number of files, or time spent streaming a large or changing file.
- The API says file-open responses use a detected content type. It does not constrain active content such as HTML or SVG, set `Content-Disposition`, or specify `X-Content-Type-Options`. Serving agent-controlled files inline from the authenticated application origin can turn a workspace file into browser-executable content.
- MIME detection and encoding behavior for non-text and malformed filenames are unspecified. The UI promises to display file contents, but does not define which types are previewed or downloaded.
- Snapshotting by path, size, and mtime can miss same-size rewrites within timestamp resolution, and an agent can alter timestamps. Codex events may compensate for some operations, but coverage and deduplication are unspecified. The document correctly labels the merged list as observed changes; it should not imply a complete or attributable change record.
- Directory traversal for a listing can encounter permission errors, disappearing entries, or special files. The result policy for partial listings and helper errors is absent.
- The helper protocol says metadata is newline-delimited JSON followed by a declared byte count, but does not define request and response message schemas, error framing, byte-count limits, or recovery after malformed framing.

## Browser API, authentication, and user-visible failures

- Most operational errors have no defined HTTP response: Codex thread read failures, missing/corrupt volumes, Docker exec failures, cancelled uploads, failed snapshots, and unexpected scheduler exceptions. The error section describes chat summaries, but does not define corresponding API and UI behavior.
- Request validation limits are largely absent: agent names, prompts, chat messages, job prompts, cron expression lengths, JSON body size, and login request size have no maximum. An account can also submit unbounded signup/login attempts.
- Password requirements have a minimum but no maximum input length or guidance for Argon2 cost/resource bounds.
- Email normalization is “lowercase and trim,” but accepted syntax, Unicode/IDNA behavior, and normalization failures are undefined.
- `Origin` handling is required for state-changing browser requests, but behavior when the header is absent or malformed is not stated, nor are cache headers for authenticated responses.
- The cookie contract does not specify expiry attributes, token encoding, or behavior for a validly signed cookie whose server-side session is expired or deleted. Server-side expiry is described, but client and server rules should agree.
- The API lists `GET /api/agents/{agent_id}/chat` as able to start a container while reading a saved thread. This makes a read route resource-consuming and potentially subject to the global 503 cap, but its error behavior and UI retry/refresh flow are not specified.
- EventSource reconnect cursors are integers in a process-local buffer. The design does not define cursor reset/epoch behavior after backend restart, malformed or future cursors, or how the browser handles a stored cursor larger than the restarted server’s event head.
- The SSE contract omits heartbeat behavior, disconnect cleanup, subscriber limits, buffering/backpressure, proxy buffering, and the exact event payload shapes. “Snapshot replaces transcript” and the cursor handshake are not enough to implement a reliable client/server protocol.
- Session storage cursor scope is unspecified. A cursor should not accidentally carry across users, agents, or turns in the same browser session.
- The no-build UI names screens and functions, but does not define navigation/history behavior, empty/loading states, or what happens when the user closes the tab and returns to a queued or failed turn.
- The error design gives both turn statuses and summary messages, but does not define precedence when the Codex turn completes successfully while every shell command failed, or when cancellation/OOM occurs at the same time as a terminal event.

These gaps are large enough that two competent implementers could produce incompatible behavior, especially for cancellation, recovery, MCP tool availability, container-cap failures, and serving agent-controlled workspace files.
