## 1. What the document is trying to accomplish

The document designs Club Hub as a private website for one club’s board. Its main goal is to expose missing event information before marketing starts work, replacing a workflow in which marketing notices an event and texts its director for details.

The central design is one shared event record feeding:

- A calendar with information-completeness badges.
- Event details showing exactly what is missing.
- An assigned marketing member’s My Tasks page.
- Four calculated checklist deadlines and independently tracked completion.
- Saved AI-generated caption, flyer notes, and optional agenda drafts.

It explicitly separates information readiness from marketing completion. “Complete” means the flyer is finished and the Instagram post has been posted manually. Stories remain separate.

The required showcase scope is accounts, roles, events, calendar, readiness, tasks, dates, and AI draft actions. Attendance is optional if time allows; photos are cut first. The showcase runs locally on one laptop. Remote access, hosting, password reset, login rate limiting, notifications, credit tracking, and automatic posting are outside this milestone.

The document says it is drafted, not ready for implementation, and has not yet incorporated Goldfish findings.

## 2. How the relevant system currently works

The current application is a personal-assistant platform, not Club Hub.

`backend/main.py` creates a FastAPI application serving a static browser interface and APIs for accounts, agents, chat, workspaces, scheduled jobs, and agent MCP access. Its startup sequence initializes SQLite, verifies Docker and Codex credentials, reconciles interrupted work and containers, starts queued turns, and starts scheduler and idle-shutdown services.

`backend/settings.py` currently includes extensive agent configuration: container limits, Docker image, Codex credential path, MCP secret, queue limits, scheduler settings, and timeouts. Startup requires both a session secret and an MCP token secret. The default database is `runtime/platform.sqlite3`.

`backend/database.py` supplies reusable SQLite connection and transaction helpers. Connections enable foreign keys and a busy timeout; initialization enables WAL. Transactions normally use `BEGIN IMMEDIATE`, commit on success, and roll back on errors. Current initialization executes the schema and checks version 1; it does not yet implement the proposed Club Hub recognition and migration framework.

`backend/db/schema.sql` contains users and cascading server-side sessions alongside agents, chat turns, jobs, and job runs. Users currently have ID, unique email, password hash, and creation time. They have no display name or board role. There is no Club Hub join-code setting, event table, checklist, draft table, attendance schema, or gallery schema.

`backend/auth.py` already provides:

- Email normalization and Argon2 password hashing.
- Signup, login, logout, and session lookup.
- Random server-side session IDs signed using the session secret.
- Expiring sessions and HttpOnly/SameSite cookies.
- Same-origin checks on browser mutations.

The existing cookie is named `personal_assistant_session`. Signup does not require a join code or establish roles. Session responses contain ID and email. Authentication is called by handlers rather than enforced through the proposed central, fail-closed role-policy registry.

The current static interface manages agents, chats, files, and jobs. The source and tests listed for removal exercise this old runtime, including ownership checks, container execution, streaming chat events, cancellation, workspace transfers, and scheduling. These are not club-event capabilities.

`docs/codex.md` supplies a historical Toolkit base URL and example Luna model identifier. It explicitly says model availability depends on the account. This is configuration evidence, not proof that the intended direct HTTP integration works with the available key.

## 3. What changes the feature introduces

### Backend and access

The application will retain FastAPI, SQLite helpers, password hashing, and session mechanics while removing the old agent runtime and its startup dependencies.

A separate Club Hub database will prevent overwriting historical platform data. Initialization will recognize Club Hub schemas, reject legacy schemas before modifying them, seed a hashed join code on first initialization, and apply transactional migrations.

Accounts gain display names and `eboard` or `core` roles. The first signup becomes core within the same immediate transaction as account creation; later signups become e-board. Signup requires the current join code and cannot choose a role.

A shared `authorize_request()` policy registry will cover every API route and deny unregistered routes. Both roles share board data and editing capabilities. Core alone rotates the join code, promotes or removes accounts, and deletes events or photos. Current roles are read from SQLite on each request. Removing the last core account is forbidden.

### Events, readiness, and tasks

New `club_events`, `event_checklist`, and supporting modules will implement events without recreating the old agent-stream `backend/events.py`.

An event can be saved with only a nonblank name and valid date. Readiness additionally requires director, time, type, location, description, attendance-form link, speaker or explicit Not applicable, agenda or explicit Not applicable, and marketing assignment.

Calendar information badges are Empty, Partly filled, and Complete. These are distinct from marketing completion.

Assigning marketing immediately makes the event appear in that person’s My Tasks. Tasks derive their status from the event and checklist rather than storing a separate handoff record. Ready unfinished work sorts before waiting work; completed work sorts last.

Code computes flyer, Instagram post, and two story dates at event date minus seven, minus five, minus one, and zero days. Only unfinished items strictly before today receive the late flag. Event-date changes recalculate dates while retaining completion timestamps.

Event and checklist mutations use event versions. Stale saves return 409, and the browser retains unsaved input for review. Removing an assigned account clears assignments and increments affected event versions.

### AI drafts

A direct asynchronous server-side Toolkit request replaces the agent platform for generation. Generate requests caption and flyer notes, optionally agenda; Redo requests one selected kind. There are no automatic retries or silent model substitutions.

The server will validate bounded model output as exactly the requested fields. Drafts have independent versions and proposed/accepted/edited states. They cannot modify event details, deadlines, permissions, or checklist completion.

Generation snapshots event and draft versions before the network wait, checks them before committing, and revalidates the session. Failures preserve existing content; concurrent edits or event deletion prevent stale output from being saved.

Generated and edited text is displayed as plain text. The key remains in server configuration. Missing Toolkit configuration does not block application startup.

### Optional features and demo support

Attendance will use session-owned temporary CSVs, explicit name/email mapping, normalized email deduplication, additive imports, atomic confirmation, and authenticated attendance views. Corrected-file replacement and manual correction tools are deferred.

Photos will enforce 20 total per event and 10 MB per image, random storage names, GPS removal, thumbnails, and authenticated originals and thumbnails. Detailed cleanup and race behavior must be specified before implementation.

A guarded, rerunnable demo seed script will create synthetic accounts, event states, and sample drafts. It will refuse unrecognized populated databases, and marked demo databases will reject ordinary signup.

## Ambiguities or unexplained points

- The Toolkit wire protocol remains intentionally unverified. The first implementation action requires a real call using the “same request shape,” but the permanent request implementation is introduced later in Part 3. The document does not explain precisely how that first check is to be constructed before feature code exists.
- Several limits are described only as “bounded”: event text, extra links, calendar range, and Redo notes. Concrete limits remain implementation choices.
- `complete_marketing()` does not explicitly state whether it requires an expected event version, although the surrounding design establishes version-based conflict handling for checklist mutations.
- The spec says date changes update suggested deadlines for unfinished work and preserve completed work. The design says dates are always computed and completion timestamps are retained. Thus completed items appear to receive newly computed dates too; whether their original suggested dates should remain visible is not explicit.
- Ready/waiting/complete task precedence is implied by completion sorting and the separate completion definition, but not formally stated for an event that is marketing-complete while required information is missing.
- Part 2 describes HTTPX as a test dependency added only with optional browser checks, while Part 1 already requires HTTP-client tests and Part 3 adds HTTPX as a runtime dependency. Dependency availability for independently validating Part 1 is unclear.
- The showcase’s five presentation notes are required by the referenced spec but have no explicit implementation artifact or ownership in this design.
- Part 4 is expressly an outline. It does not yet provide sufficient detail to implement optional uploads and cleanup without further specification.
- Historical documents and development-instruction files are named for preservation, not as sources of Club Hub requirements. The review contract prohibited reading `docs/egm/`; I did not use its contents to infer readiness or prior approval.
