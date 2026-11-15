## Critical gaps

1. **Model access is undefined for actual users.** The design lets anyone sign up and choose a model, but the runtime only mentions mounting `auth.json` and `config.toml` for local testing. It does not say how a hosted agent authenticates to Codex, who pays for model use, or whether credentials are per user or shared. As written, onboarding can succeed only in an unspecified environment, and production turns have no defined credential path.

2. **A backend crash can leave a supposedly failed turn running.** Startup marks active chat turns failed, but there is no recovery step that stops the Codex process or its commands in a still-running container. Closing an SDK client is not shown to terminate the app server, shell child processes, or detached work. A user could resend after restart while the old command keeps changing the workspace.

3. **The workspace containment claim is not established.** Checking components with `lstat`, then opening a path with `O_NOFOLLOW`, leaves a time-of-check/time-of-use race: the agent can replace a parent directory with a symlink between checks and the open. Checking that a resolved final path is under `/workspace` does not bind the later file operation to that checked path. Upload behavior for existing symlinks, atomic replacement, and concurrent agent writes is also unspecified.

4. **The container network boundary is missing.** The design treats the container as the command boundary but does not define network restrictions. Agent commands can potentially reach host services, cloud metadata endpoints, or other network services. Authentication on the MCP endpoint does not cover those destinations. The document also does not say whether the backend listener reachable through `host.docker.internal` exposes browser API routes to containers.

5. **There is no stated resource or abuse policy for an open signup service.** CPU, memory, and process limits apply per container, but the design gives no agent, container, storage, or account limits. A user can create unlimited agents, durable volumes, jobs, and runs. There is no disk quota, retention policy, or protection against signup or model-use abuse.

## Security and account handling

- Session cookie behavior is underspecified: cookie flags, CSRF protection, session expiry or renewal, session fixation handling, and behavior when `SESSION_SECRET` changes are absent. A signed opaque ID plus a server-side session row does not by itself settle those choices.
- Signup and login have no stated password policy, rate limiting, or account identifier normalization/uniqueness rules. Error behavior could reveal whether an account exists.
- `MCP_TOKEN_SECRET` rotation and token revocation are not defined. Tokens are deterministic per agent and passed in the container environment, so the design should state how tokens are replaced and how old containers are invalidated. It also does not specify the agent ID format or entropy.
- The design says paths are checked for `..` and absolute paths, but does not define behavior for malformed paths, special files, FIFOs, device files, hard links, or very large downloads. The browser rendering rules for filenames and file contents are also unspecified.
- The backend transfers file data through `docker exec` over stdin/stdout but does not define framing or encoding. Arbitrary binary files and helper errors can corrupt a naïve protocol.
- There are no timeouts or cancellation rules for file operations or helper requests. A stuck helper or blocked pipe could pin backend work and prevent idle shutdown.
- Read-only mounting of a local login file into containers is called acceptable for testing, but the design does not specify whether all agents share that credential or what happens if Codex writes credentials into each persistent Codex home. The container environment and home volumes need a clearer credential isolation and cleanup policy.

## Runtime and persistence ambiguities

- “One container per agent” is not reconciled with concurrent chat and scheduled runs. They have separate SDK clients, threads, and app-server launches in the same container, but the document does not establish whether multiple Codex app-server processes can safely use the same Codex home and workspace at once.
- The design says the backend owns turns after the browser disconnects, but does not say what owns a turn if the backend process is replaced, how multiple backend instances are prevented from claiming the same work, or whether the product supports only one backend process. Several locks and trackers are described as in-process.
- The activity tracker’s last-activity and active-work state are not clearly durable. After restart, an agent could be stopped too early or left running indefinitely if that state is lost.
- Container creation and database writes lack a failure protocol. For example, if onboarding succeeds but durable volume creation or agent-row insertion fails, it is unclear which resources are removed. The same ambiguity applies to a failed container start after a job run is claimed.
- The design calls SQLite durable but does not specify foreign-key enforcement, journal mode, backup/recovery, schema migration, or how concurrent scheduler and request transactions behave. These choices affect the promised persistence and job-claim idempotency.
- Agent deletion, account deletion, volume deletion, and retention of conversations or job history are absent. “Container deletion” means only that files survive in volumes; it does not establish how users can reclaim storage or erase their data.

## Chat and event handling

- The browser reattachment design relies on an in-memory bounded event buffer. The fallback snapshot path does not define a durable event cursor, replay behavior after backend restart, or how it avoids both missing and duplicating events while loading the conversation and registering the subscriber.
- It is unclear which conversation data is stored in SQLite versus the Codex home volume, what happens if a saved thread is missing or unreadable, and how the UI recovers when thread reads fail.
- Stop behavior needs explicit state transitions and race handling for a turn that completes while cancellation is closing its client. The document describes queue removal and active cancellation but not transaction boundaries or which outcome wins in all cases.
- The three-message queue limit is defined, but there is no ordering policy beyond implied queue order, no behavior for duplicate submissions after browser retries, and no idempotency key for chat requests. A reconnecting client could submit a message twice.
- The error mapping lists some examples, but not a complete status model or HTTP/SSE behavior. In particular, it is unclear how repeated retry events, SDK failures without a retry flag, and failures after partial work are summarized.
- “If all commands failed” needs a definition for turns with no command items, commands that time out, or a mix of failed and cancelled commands.

## Jobs and scheduling

- Cron syntax is called “recurring UTC cron expression,” but validation, supported fields, seconds, time-zone/DST behavior, and exact boundary behavior are unspecified. The design should say whether users provide UTC wall-clock schedules or local-time schedules.
- Job creation, update, disable, and deletion semantics are incomplete. The plan covers create, list, and cancel, but does not say whether schedules or prompts can be edited or how a one-time job’s state changes after completion.
- The catch-up rule needs precise behavior for runs exactly at the six-hour boundary, multiple occurrences spanning the boundary, and recurring jobs whose latest in-window occurrence is already queued. “Then the normal schedule resumes” does not specify the next due-time calculation.
- The “durable per-agent pending queue” is not described as a database ordering or claim protocol. Cancellation while a run is queued or `starting` needs an explicit transition that prevents dispatch from starting after the cancel request.
- The scheduler is described as a poll loop with per-agent locks, but it does not say whether only one scheduler process is supported. A process-local lock does not prevent duplicate dispatch across backend instances; the unique `(job_id, due_at)` key only prevents duplicate claims, not two workers executing the same claimed row.
- `run_scheduled_turn` records `running` immediately before sending the prompt, but the earlier scheduler description also transitions the run to `running` and records the start time. The two ownership points should be reconciled so cancellation and crash recovery see one consistent transition.
- Job run history claims to show changed files, but `FileChangeThreadItem` events may not capture shell writes or all filesystem effects. No diff, snapshot, or completeness guarantee is defined. Users may interpret the list as exhaustive when it is not.
- Concurrent chat and scheduled writes are explicitly allowed to race. A warning in the design does not provide a recovery or consistency model; a job can silently overwrite user work, and the run history may not reveal the final contents.

## Implementation readiness

- The Python SDK integration is underspecified for implementation: how `AsyncCodex` is configured to launch through `docker exec`, how its process lifecycle is managed, and how threads are resumed/read are left as method names rather than protocol details. The plan also assumes that closing the SDK client stops the command.
- The model IDs and exact configuration expected for the two choices are not specified, even though validation is required.
- MCP behavior is described as JSON-RPC with `initialize`, tool listing, and calls, but transport details, protocol version, tool schemas, error responses, and request timeouts are absent. Agent job schedule arguments are not defined precisely.
- API paths, HTTP methods, request/response schemas, status codes, and SSE event shapes are mostly omitted. That leaves both backend and frontend implementation to invent contracts that should be stable.
- Onboarding performs a real model turn before saving an agent, but the probe’s prompt, timeout, resource limits, and cleanup guarantees are not specified. A hanging model call could leave temporary resources or block onboarding indefinitely.
- The implementation plan gives no acceptance criteria for the listed features. In particular, “no cross-user access,” turn recovery, workspace containment, and scheduler idempotency need observable conditions to determine whether the implementation satisfies the design.

The implementation paths listed in the document are described as new; `git ls-files` showed no tracked implementations among the named `backend/` or `agent/` paths. Therefore, there were no existing implementation files to validate these assumptions against.
