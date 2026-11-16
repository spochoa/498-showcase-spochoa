# Club Hub

Design status: in progress. Product requirements are in [the Club Hub spec](../club-hub-spec.md). This design covers the whole platform; it is not ready for implementation.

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

**Limitations:** credit tracking (points, weighted credits, and requirements) is out of scope. The showcase runs on one laptop; online deployment for separate-device access is future work.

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

This part establishes the shared backend and login boundary. Parts 2–4 will be drafted and reviewed separately. The first implementation action remains the real Toolkit/Luna verification call described in Section 2, using fake input and recording only the endpoint, model identifier, and success/failure in `docs/egm/club-hub/IMPLEMENT.md`. That verification precedes the feature work below; Part 3 will enumerate the permanent Toolkit functions. No model call or application code is created during design.

#### `backend/settings.py` (changed)

Keep `Settings`, `Settings.from_env()`, `_bool_env()`, and `Settings.validate()`, replacing agent configuration with Club Hub settings. Keep `SESSION_SECRET`, `SESSION_COOKIE_SECURE`, session lifetime, and password/body limits. Add configurable database and private runtime paths, club timezone (default `America/Detroit`), initial join code (`CLUB_JOIN_CODE`), `UMGPT_TOOLKIT_API_KEY`, Toolkit base URL, and Luna model identifier. Use the candidates in `docs/codex.md` only until the first real call verifies them. The key and initial join code must not appear in logs, responses, or committed files.

Default to `runtime/club-hub.sqlite3`, separate from the old platform database. `validate()` requires the session secret and a valid timezone/path configuration, but a missing Toolkit key never prevents startup. Require `CLUB_JOIN_CODE` only when initializing a new club; subsequent starts use the stored hash. The photo and CSV limits/expiry settings belong to Part 4 if those features are built. No Docker, Codex login, MCP secret, or scheduler configuration remains.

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
