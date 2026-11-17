# Club Hub

Design status: drafted for one Goldfish review round; findings have not been applied. Product requirements are in [the Club Hub spec](../club-hub-spec.md). This design covers the whole platform; it is not ready for implementation.

## 1. Problem

An event can appear on the club's calendar with no pre-event checklist filled in, and marketing only discovers the gap by noticing the event and texting the director. Marketing needs to see which events are missing information, exactly what is missing, and who is responsible before making the flyer. Secondary issues are that Instagram dates are worked out by hand and attendance records and photos are kept in separate places. The board needs one private website used from separate devices to make event readiness and marketing progress visible and keep event information together.

## 2. Technical Plan

Reuse the existing FastAPI server, SQLite database structure, password hashing, and server-side sessions. Add join-code sign-up and board roles, with permissions checked on every server route. Remove the old agents, containers, jobs, and their startup requirements from the Club Hub application. A simple browser interface talks to the same server for the calendar, event details, My Tasks, attendance, and photos.

```mermaid
flowchart LR
    B[Board browser] --> S[FastAPI: sessions and role checks]
    S --> D[(SQLite: accounts, events, tasks, attendance, drafts)]
    S --> F[Private files: photos and temporary CSVs]
    S --> M[U-M GPT Toolkit: Luna text drafts]
```

Each event is one shared record used by the calendar and My Tasks. The server derives missing-field badges and readiness from that record, and computes suggested checklist dates with ordinary date arithmetic. Marketing completion is stored separately from information readiness. If two people edit the same event, the server rejects a save based on an older record version, preserves the unsaved form, and asks that person to reload and review the latest version before saving again. CSV imports map names and emails into attendance records, with one entry per email per event; attendance totals come from those records.

Generate makes one server-side U-M GPT Toolkit request to the low-cost Luna model for captions and flyer notes, plus an agenda outline when requested; Redo makes a new request for the selected draft. Read the key from the server environment variable `UMGPT_TOOLKIT_API_KEY`, never browser code or git. Keep the Toolkit endpoint and exact Luna model identifier configurable; do not silently substitute another model. Send only event details and the optional revision note. The model has no tools, shell, or containers. Treat its output as untrusted text: escape it when displayed, validate the response, and allow only the requested draft fields to be filled; it cannot change event details, dates, permissions, or completion. Users Accept, Edit, or Redo drafts. If the key is missing or the call fails, Generate shows a plain error with Retry and preserves previous content; the rest of the app starts and works normally. [U-M Toolkit documentation](https://www.its.umich.edu/computing/ai/gpt-toolkit-in-depth) describes the gateway and how to check available models.


**First implementation step:** verify the Toolkit endpoint and Luna model identifier with one real server-side call using `UMGPT_TOOLKIT_API_KEY` and fake event details. Start with the endpoint and Luna identifier recorded in [docs/codex.md](../codex.md), confirm they work for the available key, and record the result without logging secrets. This check happens when implementation begins, not during design.

SQLite and files live in a configurable private runtime directory outside the publicly served browser assets and outside git. Store photos and thumbnails under random names after checking the limit of 20 photos total per event across uploads and 10 MB per photo and stripping GPS metadata. Authenticated file routes check board access before serving either size; only core board can delete photos. CSV uploads use size-limited temporary files in that directory while the user maps columns and confirms import. Tie each temporary upload to its uploader's session, import attendance in one database transaction, then delete the CSV; also clean abandoned uploads after one hour. Keep attendee names and emails in SQLite, with no public downloads or upload folder. Both roles can view attendance through authenticated routes. Upload failures retain saved data and provide Retry.

**Showcase recommendation:** run the application locally on one laptop for the first-week-of-December demo, using fake attendance and photos. Keep database/file paths and secrets configurable so the same application can later run online for separate-device use. This local milestone does not yet deliver remote board access. Do not choose a hosting provider now. The planning estimate for later deployment is **1–2 working days** for a single server with persistent storage, HTTPS, secrets, backup/restore setup, and separate-device checks; allow more time if campus access or account setup delays it. That time would compete with finishing and testing the showcase workflow, so defer deployment until after the demo.

**Limitations:** no password reset and no login rate limiting. Credit tracking (points, weighted credits, and requirements) is out of scope. The showcase runs on one laptop; online deployment for separate-device access is future work.

**Cut line for the roughly two weeks until the showcase:** must ship = login with join code and roles, event form and calendar, readiness and My Tasks, computed dates, Generate with Accept/Edit/Redo. If time allows = attendance CSV import and tracker. Cut first = photo gallery. The attendance and photo rules above apply when those features are built; they are not promises for the showcase.

## 3. Alternatives

- **Keep the separate calendar and spreadsheet.** Rejected because marketing would still have to notice an event and text the director to find missing information.
- **Google Sheets, Airtable, or Notion with scripts.** Rejected because they cannot show readiness on the calendar, compute posting deadlines, and give marketing a task list in one place without extra glue.
- **Keep the full agent platform for AI.** Rejected because text drafts need one model call; agents, containers, shell access, and jobs add work without helping this workflow.
- **Deploy online before the showcase.** Deferred because the estimated 1–2 working days for deployment compete with completing the required workflow. Separate-device access remains a future goal.
- **Require attendance and photos for the showcase.** Rejected because roughly two weeks remain. Attendance is included if time allows; photos are cut first.
- **Carry forward credit tracking.** Rejected by the student as out of scope; attendance records and counts remain the intended attendance feature.
- **Replace Google Forms or let AI schedule and publish posts.** Rejected because Forms remains the collection tool, code computes dates, and the board reviews drafts and posts manually.

## 4. Detailed Implementation

### Part 1 — Settings, database, accounts, and removal of the old application

This part establishes the shared backend and login boundary. Parts 2 and 3 are drafted together at the student's request; Part 4 awaits a separate review. The first implementation action remains the real Toolkit/Luna verification call described in Section 2, using fake input and recording only the endpoint, model identifier, and success/failure in `docs/egm/club-hub/IMPLEMENT.md`. That verification precedes the feature work below; Part 3 will enumerate the permanent Toolkit functions. No model call or application code is created during design.

#### `backend/settings.py` (changed)

Keep `Settings`, `Settings.from_env()`, `_bool_env()`, and `Settings.validate()`, replacing agent configuration with Club Hub settings. Keep `SESSION_SECRET`, `SESSION_COOKIE_SECURE`, session lifetime, and password/body limits. Add configurable database and private runtime paths, club timezone (default `America/Detroit`), initial join code (`CLUB_JOIN_CODE`), `UMGPT_TOOLKIT_API_KEY`, Toolkit base URL, and Luna model identifier. Use the candidates in `docs/codex.md` only until the first real call verifies them. The key and initial join code must not appear in logs, responses, or committed files.

Default to `runtime/club-hub.sqlite3`, separate from the old platform database. `validate()` requires the session secret and a valid timezone/path configuration, but a missing Toolkit key never prevents startup. The join code is first set by `CLUB_JOIN_CODE`; core board can change it afterward. Require that environment variable only when initializing a new club; subsequent starts use the stored hash. The photo and CSV limits/expiry settings belong to Part 4 if those features are built. No Docker, Codex login, MCP secret, or scheduler configuration remains.

#### `backend/db/schema.sql` (changed)

Replace the historical schema with the Club Hub base schema: `schema_version`, `users`, `sessions`, and singleton `club_settings`. Preserve the existing account ID, normalized unique email, Argon2 password hash, creation time, and session columns. Add a required display name and a constrained `role` (`eboard` or `core`) to users. `club_settings` holds an Argon2 join-code hash; sessions reference users with deletion cascading. Keep user/expiry session indexes. Do not store raw passwords, join codes, or the Toolkit key in SQLite.

Part 2 will extend this same file with events and checklist state, Part 3 with drafts, and Part 4 with attendance/photo metadata if time allows. Those tables are not silently authorized by this Part 1 review; their columns and constraints will be specified in their respective parts. Do not create agent, chat, or job tables.

#### `backend/database.py` (changed)

Keep `connect()`, `transaction()`, and `utc_timestamp()`, including foreign keys, WAL, rollback, and immediate write transactions. Update `initialize_database()` to recognize the Club Hub schema before making changes and seed the singleton join-code hash from settings only on first initialization. It must reject the historical platform schema with an actionable message to select a separate Club Hub database; do not overwrite or migrate legacy runtime data. Reuse the account/session implementation, not old demo accounts. Reopening an initialized Club Hub database preserves accounts, roles, sessions, and join code. Future schema additions must use explicit transactional migrations, enumerated in later parts.

#### `backend/auth.py` (changed)

Retain password normalization/hashing, signed random session IDs, session expiration, HttpOnly/SameSite cookies, and same-origin protection. Rename the cookie to `club_hub_session`. Update `signup()`, `login()`, `session_user()`, and `get_session()` to return ID, email, display name, and current role, never hashes. Extend `_normalize_credentials()` to validate the sign-up display name without requiring it on login. `signup()` verifies the submitted join code against `club_settings`, then checks whether any account exists and inserts the first as core, all later accounts as e-board. The first-account check and insertion occur in the same immediate transaction so concurrent sign-ups cannot both become first core board. Reject a supplied role field rather than trusting it.

Add **`authorize_request()`**, the single route-policy and role-check function. `backend/main.py` installs it as an application dependency for every API route, including future event, draft, CSV, and image routes. Maintain one explicit method/path permission registry: public auth for signup/login/logout; board for session and shared board operations; core for join-code change, account removal/promotion, and event/photo deletion. Unregistered API routes fail closed until their policy is added. Public auth routes still enforce same-origin checks for mutations; authenticated routes resolve the current user/role from SQLite on every request, return 401 for no session and 403 for insufficient role, and enforce same-origin checks on mutations. Removed accounts immediately lose access through the session foreign key and database lookup. `require_user()` reads the already authorized request user rather than implementing another role checker.

The login page and bundled CSS/JavaScript are public so users can sign in; they contain no club records or secrets. They are the explicit static-shell exception, not a way to serve private images. All private data and image routes must pass `authorize_request()`.

#### `backend/accounts.py` (new)

Add `list_accounts()` (`GET /api/accounts`, board), `change_join_code()` (`PUT /api/club/join-code`, core), `promote_account()` (`POST /api/accounts/{id}/promote`, core), and `remove_account()` (`DELETE /api/accounts/{id}`, core). Register these permissions with `authorize_request()`; do not duplicate role checks in handlers. Join-code rotation updates the stored hash and affects future sign-ups, not existing sessions. Promotion only permits e-board to core. Removal revokes sessions, and the event foreign keys defined in Part 2 will clear director/marketing assignments while preserving records. Prevent removal of the last core account so club administration remains possible. No demotion or separate director role is introduced.

#### `backend/main.py` (changed)

Keep `create_app()`, `JsonBodyLimitMiddleware`, `ApiNoStoreMiddleware`, and the error-response shape. Simplify `startup()` to validate settings and initialize the Club Hub database; remove agent recovery, Docker checks, background queues, idle shutdown, and job scheduling. Register only auth/account routes in this part, with `authorize_request()` as their common dependency, and the static shell. Parts 2–4 add their own enumerated routes and policies later. Keep `http_error()`, `validation_error()`, `unexpected_error()`, `current_session()`, and `serve_app_shell()`; remove agent-specific shutdown behavior. Error responses and logs must not expose secrets. Part 4 will specify upload exemptions and bounded streaming before any upload route is enabled.

#### `backend/static/index.html`, `backend/static/app.js`, `backend/static/styles.css` (changed)

Replace the old application interface with the Club Hub login/signup shell. In `app.js`, add `apiRequest()`, `loadSession()`, `renderAuth()`, `submitSignup()`, `submitLogin()`, `submitLogout()`, and `renderAccountSettings()`. The account settings view uses `submitJoinCodeChange()`, `submitPromotion()`, and `submitAccountRemoval()` and exposes administrative controls only for core board; server enforcement remains authoritative. Escape account text through text nodes. Sign-up includes name, email, password, and join code. Failed submissions preserve input except passwords; clear passwords after submission. Define shared `renderApp()` navigation for later parts without exposing unfinished screens. The HTML holds the shell and accessible form labels; CSS supplies form, navigation, and error styles.

#### Removal manifest (deleted)

Delete these obsolete backend modules in full, including their routers, classes, and functions: `backend/agents.py`, `backend/containers.py`, `backend/codex.py`, `backend/chat.py`, `backend/workspace.py`, `backend/jobs.py`, `backend/scheduler.py`, `backend/turns.py`, `backend/idle.py`, `backend/mcp.py`, `backend/activity.py`, `backend/ownership.py`, `backend/events.py`, and `backend/errors.py`. The last two are the old agent event stream and SDK error helpers, not club events or a required generic error layer. Delete `agent/Dockerfile`, `agent/codex_process.py`, and `agent/workspace_helper.py`; no shell or container runtime remains.

Delete the tests and browser harness tied exclusively to the removed application: `tests/test_events.py`, `tests/test_jobs.py`, `tests/test_chat_downloads.py`, `tests/test_workspace.py`, `tests/test_chat_ui.py`, `tests/test_codex_process.py`, `tests/test_idle.py`, `tests/test_turns.py`, and `tests/chat_ui.cjs`. Replace their relevant authentication/startup guarantees with the Club Hub tests below. Preserve historical docs and slides as historical artifacts; `docs/codex.md` supplies configuration naming only and does not impose a Codex harness on Club Hub. Do not delete runtime data or Docker volumes as part of source removal.

Removal verification: all **26** source/test files named above exist in the working tree (checked November 16, 2026). No missing manifest entries were found. Club events will use `backend/club_events.py`; do not recreate the old `backend/events.py`.

Other remaining agent references found: `backend/main.py`, `backend/settings.py`, `backend/db/schema.sql`, `backend/auth.py` (cookie name), all three `backend/static/` assets, `pyproject.toml`, and `README.md`; these are already enumerated for replacement above. `.gitignore` retains `agent-runtime/` as a harmless protection for old private files. Historical references also remain in `docs/spec.md`, `docs/codex.md`, `docs/codex-sdk.md`, `docs/designs/personal-assistant-platform.md`, and the ten files under `docs/egm/personal-assistant-platform/`; preserve them as historical records. `slides.pdf` and `slides.pptx` are historical course artifacts. `.agents/skills/`, `.claude/skills/`, `AGENTS.md`, and `CLAUDE.md` are development instructions, not application runtime; keep them. No additional tracked agent runtime module outside the manifest was found.

#### Supporting files (changed)

- `pyproject.toml`: remove `openai-codex` and `croniter`, retain FastAPI/Uvicorn/Argon2 and Python packaging, and rename the package to `club-hub`. Later parts enumerate any HTTP/image/test dependencies they need.
- `.gitignore`: keep secrets, runtime databases, CSVs, and photo storage excluded; add any missing private runtime patterns. Tests use temporary directories and fake data.
- `README.md`: replace the old startup instructions with local Club Hub configuration, first-account/join-code setup, the no-Toolkit-key fallback, and local run instructions. State the showcase cut line and future deployment limitation. Document the real-call prerequisite without printing a key or treating the historical example identifier as verified.

#### Part 1 validation and acceptance mapping

Add `tests/test_auth.py` with `test_join_code_required()`, `test_first_signup_is_core_and_next_is_eboard()`, `test_concurrent_signup_has_one_first_core()`, `test_signup_cannot_choose_role()`, `test_login_logout_and_session_expiry()`, `test_current_role_read_from_database()`, and `test_join_code_rotation()`. These cover access requirements supporting every spec example.

Add `tests/test_permissions.py` with `test_route_policies_default_deny()`, `test_all_api_routes_have_policy()`, `test_role_matrix()`, `test_mutations_require_same_origin()`, `test_removed_account_sessions_rejected()`, and `test_last_core_cannot_be_removed()`. Exercise actual registered routes; extend the role matrix as Parts 2–4 add routes. This supplies the common authorization foundation for acceptance example **6**, whose event/photo-specific behavior is completed in Parts 2 and 4.

Add `tests/test_database.py` with `test_fresh_database_and_reopen()`, `test_legacy_database_rejected_without_changes()`, and `test_transaction_rolls_back()`. Add `tests/test_startup.py` with `test_startup_without_toolkit_key()` and `test_club_app_has_no_legacy_routes_or_runtime_imports()`. The missing-key startup check supports example **7**; its Generate and upload failure behavior is completed in Parts 3 and 4. Use temporary SQLite databases and HTTP test clients, never real credentials or photos.

| Spec acceptance example | Part 1 contribution | Remaining detailed mapping |
| --- | --- | --- |
| 1 — missing info clears automatically | Accounts, roles, schema foundation: `auth.py`, `accounts.py`, `database.py`, `schema.sql` | Part 2: event/readiness/calendar/My Tasks functions and tests |
| 2 — explicit Not applicable | Authenticated event access foundation: `auth.py`, `main.py` | Part 2: event validation and readiness functions/tests |
| 3 — computed dates and late flags | Timezone setting: `settings.py` | Part 2: date arithmetic and date tests |
| 4 — marketing Complete distinct from readiness | Authenticated board access: `auth.py`, `main.py` | Part 2: checklist completion and UI/tests |
| 5 — additive deduplicated CSV attendance | Transaction and private runtime foundations: `database.py`, `settings.py` | Part 4, if time allows: import and tracker functions/tests |
| 6 — limits, private photos, core-only deletion | `auth.authorize_request()`, `accounts.py`, `tests/test_permissions.py` | Part 2: event deletion; Part 4, if time allows: gallery, limits, private serving, UI/tests |
| 7 — failures preserve data | Startup without key and transactional rollback: `main.py`, `database.py`, `tests/test_startup.py`, `tests/test_database.py` | Part 3: Generate errors/retry; Part 4, if time allows: upload errors/retry |

These are design mappings, not claims that examples pass. Subsequent parts will replace the remaining mappings with exact files and functions. No acceptance example is considered implemented by this document.

### Part 2 — Events, calendar, readiness, checklist dates, and My Tasks

#### `backend/db/schema.sql` and `backend/database.py` (changed)

Add `club_events`: UUID `id`, nonblank `name`, ISO local `event_date`, nullable local `event_time`, nullable `director_id` and `marketing_id` referencing users with `ON DELETE SET NULL`, type, location, description, attendance-form URL, speaker text, agenda URL, extra flyer links, speaker/agenda Not applicable flags, integer `version`, and created/updated UTC timestamps. Only name and valid date are required to save a draft event. Text fields default empty; Not applicable flags default false. Reject simultaneous Not applicable and a supplied speaker/agenda value. Validate extra links as a bounded list of HTTP(S) links. Account removal clears references and increments affected event versions in `accounts.remove_account()` so an old form cannot restore removed assignments.

Add `event_checklist`, keyed by `(event_id, item)`, with cascading event deletion, item restricted to flyer, Instagram post, story before, or story day, and nullable completion timestamp. Four entries are created atomically with each event. Marketing completion is derived from flyer and post timestamps, independent of readiness; no duplicate Complete flag is stored. Checklist writes also increment the event version. Dates/readiness remain computed, not duplicated in tables. Index event date and marketing assignment.

Add `database.migrate_club_schema()` and `database.migrate_events()`; call them from `initialize_database()` inside an immediate transaction, recording each schema version only after successful migration. Fresh databases and existing Part 1 databases arrive at the same schema. Roll back failures. This migration framework also runs the Part 3 draft migration below; legacy platform rejection remains before any write.

#### `backend/club_events.py` (new)

- `validate_event_payload()` allowlists the event fields, bounds text/links, validates ISO date/time and referenced accounts, and permits incomplete records. Unknown or model-supplied control fields are rejected. `get_event_record()` loads the stored event or returns 404. `serialize_event()` adds display names, missing fields, information status, checklist dates/completion, and current version through the functions below.
- `missing_event_fields()` returns stable, human-readable names for missing director, name/date/time, type, location, description, attendance link, speaker/agenda choice, and marketing assignment. Whitespace is missing; explicit Not applicable satisfies speaker/agenda. Caption and generated drafts never affect readiness. `information_status()` returns Empty when only name/date are supplied, Partly filled when any required field is missing, otherwise Complete.
- `create_event()` handles `POST /api/events`, inserting event and checklist atomically. `list_events()` handles `GET /api/events?start=...&end=...`, returning a bounded date range for the calendar. `get_event()` handles `GET /api/events/{id}`. `update_event()` handles `PATCH /api/events/{id}`, requiring the submitted version and updating only when it matches; mismatch returns 409 without changing records.
- `set_checklist_item()` handles `PUT /api/events/{id}/checklist/{item}`, with a completion boolean and expected event version. `complete_marketing()` handles `POST /api/events/{id}/complete`, setting flyer and Instagram-post completion together without touching story completion. Both are available to either board role and return the new version. Clearing either item reopens marketing work; completing event information alone never marks anything done. Incomplete information does not block a manual completion decision.
- `delete_event()` handles `DELETE /api/events/{id}`, core only, using a transaction and foreign-key cascades. There are no attendance/photos yet; Part 4 must add its cleanup before those features are enabled.

#### `backend/checklists.py` (new)

`compute_checklist_dates(event_date)` returns calendar dates at minus seven days, minus five days, minus one day, and the event day. `club_today(now, timezone)` converts an injectable aware timestamp to the configured club date. `checklist_status(due_date, completed_at, today)` marks an unfinished item late only when its due date is strictly earlier than today; display Late: post now. A deadline today is not overdue. `marketing_complete(checklist)` checks flyer and post completion only. Date edits recalculate suggested dates and retain completion timestamps. These are ordinary date calculations without model involvement, scheduling, or notifications.

#### `backend/tasks.py` (new)

`list_my_tasks()` handles `GET /api/my-tasks`, selecting events assigned to the authenticated account, not an arbitrary requested user. `task_status()` derives Waiting on info, Ready to make, or Complete from the same readiness and checklist functions used by the calendar. `sort_tasks()` puts unfinished ready events first, waiting events second, completed events last, then orders by event date and ID. Include exact missing fields and director display name (or Director not assigned). Story states remain visible even after marketing Complete. No copied task record or handoff notification is created.

#### `backend/auth.py`, `backend/main.py`, `backend/accounts.py` (changed)

Extend the central `authorize_request()` registry for every route above: board for event reads/creation/editing/checklist/Complete and My Tasks, core for event deletion. Register the `club_events` and `tasks` routers in `create_app()`. Extend `remove_account()` as specified above to clear assignments while preserving event history and invalidating old versions. The shared authorization dependency remains the only role check.

#### `backend/static/app.js`, `backend/static/index.html`, `backend/static/styles.css` (changed)

Add `renderCalendar()`, `loadCalendarMonth()`, `renderEventForm()`, `saveEvent()`, `renderReadiness()`, `renderChecklist()`, `submitChecklistItem()`, `submitMarketingComplete()`, `submitEventDeletion()`, `renderMyTasks()`, and `showEditConflict()`. Render a month grid with dated event links and separate information/marketing statuses. The form saves incomplete records and shows missing-field guidance; speaker and agenda each have an explicit Not applicable choice. Use account choices for director/marketing. My Tasks lists status, missing details, director, and computed dates, with ready work first. Refresh the current event/calendar/tasks after saves and when views are reopened; no push notifications are required.

Keep form input on 409 and offer Reload latest for review rather than automatically overwriting or retrying the old version. Hide delete controls for e-board while retaining server enforcement. Insert user content with text nodes; allow only validated HTTP(S) links. Update the HTML app region and CSS for the calendar grid, forms, status badges, tasks, and narrow screens. No calendar library is needed for this small month view.

#### Tests and acceptance mapping

**Required:** Python HTTP/service tests below; optional browser checks do not gate the showcase. Add `tests/test_club_events.py`: `test_incomplete_event_can_be_saved()`, `test_na_choices_and_required_details()`, `test_readiness_updates_after_edit()`, `test_stale_edit_rejected()`, `test_assignment_removed_without_deleting_event()`, `test_complete_marks_flyer_and_post_only()`, `test_event_date_change_preserves_completed_work()`, and `test_core_only_event_delete()`. Add `tests/test_checklists.py`: `test_november_20_deadlines()`, `test_month_year_and_leap_boundaries()`, `test_today_is_not_late()`, `test_completed_item_is_not_late()`, and `test_club_timezone_date_boundary()`.

Add `tests/test_tasks.py`: `test_assigned_incomplete_event_appears_immediately()`, `test_ready_waiting_complete_order()`, `test_exact_missing_fields_and_director()`, `test_other_members_tasks_not_returned()`, and `test_readiness_changes_without_handoff()`. Extend `tests/test_database.py` with `test_event_migration_and_reopen()` and `test_failed_migration_rolls_back()`, and extend the route matrix in `tests/test_permissions.py` for all added routes.

**Last, only if time allows:** add `tests/club_hub_ui.cjs` as a browser smoke harness with `checkCalendarAndTasks()` and `checkEditConflict()`; `tests/test_club_hub_ui.py` exposes `test_calendar_and_tasks_flow()` and `test_stale_form_keeps_input()`. Run against temporary databases and fake accounts. Only in that optional final step, add Playwright as a development-only browser-test dependency through `package.json` and `package-lock.json` (new), and HTTPX under test extras in `pyproject.toml`; no browser-test dependency ships to product users. `README.md` records the test commands and local browser setup. These UI files will also host Part 3 draft checks below.

| Acceptance example | Files and functions providing coverage |
| --- | --- |
| 1 — missing fields clear automatically | `club_events.missing_event_fields()`, `information_status()`, `update_event()`; `tasks.list_my_tasks()`; `app.js` readiness/calendar/tasks renderers; `test_readiness_updates_after_edit()` and UI `checkCalendarAndTasks()` |
| 2 — Not applicable | `club_events.validate_event_payload()`, `missing_event_fields()`; `app.js.renderEventForm()`; `test_na_choices_and_required_details()` |
| 3 — dates/late flags | `checklists.compute_checklist_dates()`, `club_today()`, `checklist_status()`; `app.js.renderChecklist()`; all named tests in `test_checklists.py` |
| 4 — marketing completion distinct | `club_events.complete_marketing()`, `set_checklist_item()`; `checklists.marketing_complete()`; `app.js.submitMarketingComplete()`; `test_complete_marks_flyer_and_post_only()` |
| 6 — core-only event deletion portion | `club_events.delete_event()`, `auth.authorize_request()`, `app.js.submitEventDeletion()`; `test_core_only_event_delete()` and permission matrix. Photo portions remain Part 4. |

### Part 3 — Generate, Accept, Edit, Redo, and Toolkit

#### `backend/toolkit.py` (new)

`build_draft_prompt()` selects only event text needed for the requested caption, flyer notes, or optional agenda, plus an optional bounded Redo note. Exclude attendee data, photos, passwords, roles, and keys. `request_draft_text()` makes one asynchronous HTTP request to the verified Toolkit endpoint/model with the server key; use a 30-second timeout, bounded output, and no automatic retries. No shell, subprocess, tools, or container is available to the model. The first real verification call uses this same request shape with fake details; record the verified configuration in the implementation ledger, never the key. Use the response format supported by that verified endpoint, not an assumed provider feature.

`parse_draft_response()` requires a text response encoding an object with exactly the requested draft keys, nonempty string values, no unknown fields, and at most 8,000 characters per draft. Reject malformed output rather than applying partial results. `ToolkitDraftError` carries a safe user-facing message for missing key, timeout, rejected credentials, or invalid/unavailable response, without propagating raw upstream bodies or secrets. Bound the total response body to 128 KiB. No alternate model is chosen silently.

#### `backend/db/schema.sql` and `backend/database.py` (changed)

Add `event_drafts` keyed by `(event_id, kind)`, with cascading event deletion; kind restricted to caption, flyer notes, or agenda; text, state (proposed/accepted/edited), integer version, and updated UTC timestamp. Add `database.migrate_drafts()` using the migration framework from Part 2. Do not place generated content in event fields, checklist state, or permissions. Draft text is stored as plain text, not trusted HTML.

#### `backend/drafts.py` (new)

`list_drafts()` handles `GET /api/events/{id}/drafts`. `generate_drafts()` handles `POST /api/events/{id}/drafts/generate` for caption/flyer notes plus the optional agenda choice. `redo_draft()` handles `POST /api/events/{id}/drafts/{kind}/redo` for one kind and optional note. Both use `toolkit.request_draft_text()` exactly once per user action and preserve all prior content on failure. Return a plain error and allow a manual Retry; never mark event work complete.

Before a call, `snapshot_draft_versions()` reads the event version and affected draft versions without holding a write transaction during the network wait. After parsing, `save_generated_drafts()` opens a short transaction, checks that the event still exists and all captured versions still match (including a previously absent draft), then saves the whole requested set as proposed. A conflicting edit or deleted event discards the response and returns a safe 409/404, preserving newer content. Re-resolve the session before committing so a removed account cannot save an in-flight result.

`accept_draft()` handles `POST /api/events/{id}/drafts/{kind}/accept`, requiring its expected version and marking the stored text accepted. `edit_draft()` handles `PUT /api/events/{id}/drafts/{kind}`, accepting bounded plain text and expected version and marking it edited. Both call `validate_draft_kind()` and `save_draft_change()` and reject unknown fields or stale versions. Draft accept/edit never rewrites event details or checklist completion. Independent draft versions let changes to one kind preserve the others.

#### `backend/settings.py`, `backend/auth.py`, `backend/main.py`, `pyproject.toml` (changed)

Make `Settings.from_env()` read `UMGPT_TOOLKIT_API_KEY`, `UMGPT_TOOLKIT_BASE_URL`, and `UMGPT_TOOLKIT_MODEL`, with the verified endpoint/model documented before integration. Leave the key optional at startup; missing-key errors arise only from Generate/Redo. Add bounded-call settings used by `request_draft_text()`. Keep credentials out of settings representations and logs. Add HTTPX for the server request (also used by the test client); no OpenAI SDK, Codex dependency, or agent runtime is needed. Select/pin its version during implementation, recording the choice.

Register the drafts router in `create_app()`, adding board access to the central `authorize_request()` registry for every draft route. Preserve same-origin protection on mutations. Account/role revalidation after the external call uses the same shared authorization function; no second role checker is introduced. `main.unexpected_error()` logs a redacted failure, not provider request bodies, headers, or prompt content.

#### `backend/static/app.js`, `backend/static/index.html`, `backend/static/styles.css` (changed)

Add `renderDrafts()`, `submitGenerate()`, `submitAcceptDraft()`, `beginEditDraft()`, `submitEditDraft()`, and `submitRedoDraft()`. Present each draft independently with Accept, Edit, and Redo plus an optional revision-note input. Disable the relevant buttons while a request is in flight; keep existing text visible. On failure, show a plain inline error and Retry for the same action without clearing edits or blocking the rest of the page. On conflict, preserve local edits and offer to reload the affected draft.

Use text nodes/textarea values for all generated and edited text, never `innerHTML` or Markdown-to-HTML. The client accepts only the requested known draft fields; server validation remains authoritative. `renderEventForm()` incorporates the draft region without counting it toward readiness. HTML/CSS provide the draft cards, edit fields, busy states, and plain errors.

#### Tests and acceptance mapping

Add `tests/test_toolkit.py`: `test_missing_key_is_plain_error()`, `test_one_call_uses_configured_endpoint_and_model()`, `test_prompt_omits_private_data()`, `test_timeout_and_provider_error_redacted()`, `test_invalid_extra_or_oversize_output_rejected()`, and `test_no_automatic_retry()`, using a mocked HTTP transport. The one real-call prerequisite remains separate from repeatable tests and never runs automatically against paid credentials.

Add `tests/test_drafts.py`: `test_generate_requested_fields_only()`, `test_accept_edit_redo_are_independent()`, `test_redo_note_and_selected_kind()`, `test_failed_generate_preserves_previous_text()`, `test_missing_key_leaves_event_routes_working()`, `test_stale_or_deleted_event_does_not_save_response()`, `test_concurrent_draft_edit_preserved()`, `test_removed_session_cannot_save_response()`, and `test_drafts_never_change_event_dates_or_completion()`. Extend `tests/test_database.py` with `test_draft_migration_and_reopen()` and `tests/test_permissions.py` with the draft route matrix.

**Last, only if time allows:** extend `tests/club_hub_ui.cjs` with `checkDraftActions()` and `checkDraftTextSafety()` and `tests/test_club_hub_ui.py` with `test_generate_accept_edit_redo_and_retry()` and `test_model_html_displays_as_text()`. Use fake model responses containing script/HTML-like text and a simulated failed call; verify no execution, prior content retained, and the calendar still usable.

| Acceptance example | Files and functions providing coverage |
| --- | --- |
| 7 — failed generation preserves drafts and Retry | `toolkit.request_draft_text()`, `drafts.generate_drafts()`, `redo_draft()`, `save_generated_drafts()`; `app.js.submitGenerate()`, `submitRedoDraft()`; failure tests in `test_toolkit.py`, `test_drafts.py`, and UI `checkDraftActions()` |
| 1, 2, 4 — AI does not alter readiness or marketing completion | Draft-only schema and `drafts.save_generated_drafts()`/`save_draft_change()`; `test_drafts_never_change_event_dates_or_completion()`; event functions remain authoritative |

Generate/Accept/Edit/Redo, escaped output, and key isolation also satisfy the spec's AI requirements beyond the numbered examples. Example 5 and the photo/upload portions of examples 6–7 remain explicitly for Part 4, if time allows. Part 4 below is an optional outline, not required showcase scope.

### Demo data — required showcase support

- `scripts/seed_demo.py` (new): `main()`, `assert_demo_database_safe()`, `seed_demo_accounts()`, and `seed_demo_events_and_drafts()`. Create fake core/e-board accounts and several events in each state: Empty, Partly filled, Ready to make, and marketing Complete, with sample draft text. Use only synthetic names and reserved example-domain emails; no real attendee data, photos, or live model call. Make the script rerunnable without duplicating rows.
- Safety: run in an immediate transaction. Seed an empty Club Hub database only, or an existing database whose accounts match the script's fixed synthetic account IDs and emails and whose singleton `demo_seed` marker records the script's ownership. Refuse if any account is unrecognized, if a nonempty database lacks the marker, or if the schema is legacy. Never delete accounts or reset a populated database to make it pass. Add the marker table to `backend/db/schema.sql` and the schema migration in `backend/database.py`. Marked demo databases must reject ordinary signup in `auth.signup()` so real accounts cannot be added to a demo database accidentally; use a separate database for real use.
- `tests/test_seed_demo.py` (new): `test_seed_empty_database()`, `test_seed_has_each_state_and_sample_drafts()`, `test_seed_rerun_is_idempotent()`, `test_real_or_unmarked_accounts_refused_without_changes()`, and `test_demo_database_rejects_signup()`. Extend `README.md` with the local fake-data seed command and separate demo database path. Seeded states support acceptance examples 1–4 and draft demonstrations; they do not replace required Python HTTP tests.

### Part 4 — Attendance and photos: if time allows (outline only)

Attendance comes before photos; cut the gallery first. Expand this outline before implementing an optional feature if unresolved details would require guessing.

- `backend/attendance.py` (new): `upload_csv()`, `preview_csv()`, `confirm_import()`, `list_event_attendees()`, `attendance_tracker()`, and `cleanup_expired_uploads()`. Upload the Google Form CSV, map name/email columns, report invalid rows, normalize emails, and add each email once per event. Repeat uploads add only new attendees. Import atomically; preserve existing records on failure and show Retry. No replacement imports, points, credits, or requirements. Temporary CSVs are private, session-owned, deleted after import or one-hour expiry.
- `backend/photos.py` (new): `upload_photo()`, `create_thumbnail()`, `strip_gps_metadata()`, `list_photos()`, `serve_photo()`, and `delete_photo()`. Enforce 20 photos total per event across uploads and 10 MB per photo; random storage names, GPS removal, thumbnails, private runtime storage. Both board roles upload/view; only core deletes. Authenticate originals and thumbnails; never expose the storage directory as static files. Failed uploads preserve existing photos and do not consume a permanent slot.
- `backend/db/schema.sql` and `backend/database.py` (changed): `migrate_attendance()` adds attendees keyed by normalized email, unique event-attendee rows, and temporary-upload metadata tied to session/event; `migrate_photos()` adds event-linked photo metadata. Event deletion cascades related rows. No real CSVs or images enter git.
- `backend/settings.py`, `backend/main.py`, `backend/auth.py`, and `backend/club_events.py` (changed): configure upload limits/private paths, register optional routes in `create_app()` and `authorize_request()`, stream bounded uploads through `JsonBodyLimitMiddleware` exceptions, and extend `delete_event()` for private file cleanup. `startup()` and upload requests call expired-upload cleanup; no job scheduler. Detailed cleanup/race behavior remains to be specified before optional implementation.
- `backend/static/app.js`, `backend/static/index.html`, and `backend/static/styles.css` (changed): `renderAttendance()`, `submitCsvUpload()`, `submitColumnMapping()`, `renderAttendanceTracker()`, `renderGallery()`, `submitPhotoUpload()`, and `submitPhotoDeletion()`. Show attendees/counts, mappings/import errors, thumbnails, and Retry without losing existing data. `pyproject.toml` adds an image-processing dependency only if the gallery is built; `README.md` documents optional-feature availability and storage.
- `tests/test_attendance.py` (new): `test_repeat_csv_only_adds_new_attendees()`, `test_case_insensitive_email_deduplication()`, `test_csv_mapping_and_invalid_rows()`, `test_private_temporary_csv_expiry()`, and `test_failed_import_rolls_back()`. `tests/test_photos.py` (new): `test_event_total_and_file_size_limits()`, `test_random_names_and_gps_removed()`, `test_original_and_thumbnail_require_login()`, `test_core_only_photo_deletion()`, and `test_failed_upload_preserves_gallery()`. Extend `tests/test_permissions.py` with optional route policies.
- Acceptance mapping: example **5** → `attendance.confirm_import()`/`attendance_tracker()` and deduplication tests; photo portions of **6** → `photos.upload_photo()`/`serve_photo()`/`delete_photo()` and photo-limit/auth tests; upload portions of **7** → attendance transaction/rollback and photo failure tests. Event deletion in example 6 remains covered by Part 2. No optional browser tests are required.
