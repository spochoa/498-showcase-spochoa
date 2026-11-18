# ELEPHANT: club-hub

feature: club-hub
design_doc_path: docs/designs/club-hub.md
date_opened: 2026-11-15
current_step: 5
last_update: 2026-11-17
human_review_gate: pending
next_step: Student review of Goldfish round 1 revisions. Do not implement or run another Goldfish round.

## Context loaded

- `AGENTS.md`: Club Hub scope, roles, student decisions, and whole-platform design workflow.
- `CLAUDE.md`: delegates to AGENTS.md; no custom design document path.
- `docs/club-hub-spec.md`: requirements and decisions from the completed workflow discussion.
- `README.md`: existing application is the historical personal assistant platform; Docker and agent startup are coupled to serving the web app.
- `docs/spec.md`: historical agent requirements, not Club Hub requirements.
- `backend/auth.py`: Argon2 passwords, signed random session cookies, database sessions, same-origin mutation protection; no roles or join code yet.
- `backend/database.py`: SQLite foreign keys, WAL, immediate transactions, schema version 1.
- `backend/db/schema.sql`: accounts and sessions can be reused; agent/chat/job tables are outside reuse scope.
- `backend/main.py`: reusable FastAPI factory and error response structure; startup and registered routers are coupled to agent services and must be changed for Club Hub.
- `backend/settings.py`: session configuration is reusable; current validation requires irrelevant agent secrets and resources.
- `pyproject.toml`: Python/FastAPI backend; existing dependency list includes agent-specific packages.
- Source inventory: existing browser assets live under `backend/static/`; `backend/events.py` is an agent event stream, not club event records.

## Interview decisions

- 2026-11-15: Prior conversation and the finished Club Hub spec supply the problem interview. Do not reopen settled permissions, handoff, deadline guidance, duplicate attendance, upload limits, or failure behavior.
- 2026-11-15: Proposed architecture: retain FastAPI, SQLite, password/session mechanisms, and simple browser assets; replace the agent application surface with calendar, events, My Tasks, attendance, gallery, and club settings. No application code written.
- 2026-11-15: Proposed operational boundary: one hosted application with durable database and private photo storage. Hosting details and AI provider integration still need technical design; the proposal is not yet student-approved.
- 2026-11-15: Student chose online use from separate devices rather than a local-only class demo. Design for a shared hosted application with durable database and private photo storage. A hosting provider has not been selected.

## Section status

- Section 1 (Problem): approved 2026-11-16 after the calendar/checklist gap was made primary and secondary claims were softened.
- Section 2 (Technical Plan): approved with requested edits 2026-11-16; key name, first-call verification, local-showcase limitation, and cut line applied.
- Section 3 (Alternatives): approved with requested existing-tools addition 2026-11-16; addition applied.
- Section 4 (Detailed Implementation): Part 1 approved with four edits 2026-11-16, applied. Parts 2 and 3 drafted together at student request, awaiting review. Part 4 not drafted. current_step stays 4 until the design is finished.

## Problem revision decisions (2026-11-16)

- Student retains separate-device access as the goal. Hosting provider selection belongs in the technical plan and must weigh setup time against the first-week-of-December showcase.
- Credit-rule wording originated in the earlier attendance table and the student's request to let clubs tailor it. Student now disputes that framing; remove it from Problem. Do not treat credit tracking as reaffirmed scope: reconcile the attendance specification during Technical Plan before carrying it into implementation.

## Technical plan directions (2026-11-16)

- Student explicitly requests reuse of accounts, sessions, SQLite, and FastAPI; remove agents, containers, jobs, and related startup requirements from the Club Hub application.
- Use one server-side model call for text generation, with a server-held API key and no shell or containers. Redo is a separate user-requested call.
- Student chooses a local showcase milestone, retaining later deployment for separate-device use. This supersedes online access as a requirement for the initial demo; no hosting provider selected.
- Proposed deployment effort is a planning estimate of 1–2 working days plus any external account/access delays, to weigh against the early-December showcase.
- Section 2 proposes private runtime storage, authenticated photo access, session-owned temporary CSVs deleted after import or one-hour expiry, and transactional attendance imports. These details await review.
- Keep current_step at 4 until the design document is finished, per student direction. Stop after Section 2 for review.

## Section 2 review edits (2026-11-16)

- Credit tracking is explicitly out of scope, superseding earlier proposals; removed point/credit requirements from the spec and recorded this limitation in both documents.
- Photo limits came from the assistant's proposal accepted with “ok”: 20 total per event across uploads, 10 MB per photo. Spec now makes that explicit.
- Use U-M GPT Toolkit with Luna and server-only `UM_GPT_TOOLKIT_API_KEY`; exact accessible model identifier must be verified, not assumed. Missing key or request failure affects Generate only.
- Model output is escaped untrusted text restricted to requested draft fields. No authority to mutate event fields or completion.
- Proposed stale-edit handling: record-version check rejects stale saves while preserving unsaved input for review.
- Removed first-person plan wording. Section 2 revised and awaiting student review; Sections 3 and 4 remain undrafted, current_step remains 4.

## Section 3 handoff decisions (2026-11-16)

- Standardize active design and spec on `UMGPT_TOOLKIT_API_KEY`, matching the env_key in docs/codex.md. Earlier ledger entries retain their historical spelling and are superseded.
- First implementation step is one real Toolkit call with fake event details to verify the endpoint and Luna identifier. docs/codex.md provides candidates, not proof that the current key works. No call made during design.
- Showcase runs on one laptop; online separate-device deployment is future work. About two weeks remain: must ship authentication/join code/roles, events/calendar, readiness/My Tasks, computed dates, and Generate with Accept/Edit/Redo; attendance if time allows; photos cut first.
- Section 3 records rejected or deferred alternatives and is awaiting review. Section 4 remains untouched. current_step stays 4 until the document is finished.

## Section 4 Part 1 draft (2026-11-16)

- Student approved Section 3 with an entry rejecting Sheets/Airtable/Notion plus scripts because the combined calendar/readiness/deadline/task workflow requires extra glue. Entry added.
- Student requests four separately reviewed implementation parts: foundation/removal; events/calendar/tasks/dates; AI drafts/Toolkit; optional attendance/photos. Only Part 1 drafted this turn.
- Foundation draft names settings, schema, database/auth/account functions, a shared default-deny route-policy function, UI shell functions, exact obsolete source/test deletions, supporting files, and new tests. Acceptance examples 1–7 mapped to current foundations and explicitly pending later parts.
- Proposed implementation choices for review: separate Club Hub database with legacy schema rejection; join-code hash seeded on first startup; atomic first-core signup; last-core removal protection; authenticated data routes with explicit public auth/static-shell exceptions.
- No application code or real model call performed. First real Toolkit verification remains the first implementation action, ahead of feature work.

## Section 4 Parts 2 and 3 draft (2026-11-16)

- Verified all 26 files in the Part 1 deletion manifest exist. Recorded additional agent references in retained files and historical/development materials; no additional tracked runtime module outside the manifest found. This is source verification only, not deletion.
- Club event module is `backend/club_events.py`, distinct from the deleted agent stream `backend/events.py`.
- Added no password reset/no login rate limiting to design and spec limitations; explicit initial `CLUB_JOIN_CODE` setup followed by core-board rotation.
- Student requested Parts 2 and 3 together. Draft names event/checklist/task/schema/UI functions and tests, and Toolkit/draft/versioning/UI functions and tests. Maps numbered examples 1–4 and event deletion from 6 to Part 2, AI failures from 7 to Part 3; attendance/photo mappings deferred to optional Part 4.
- Implementation choices proposed: simple native month grid, optimistic event/draft version checks, HTTPX for one bounded model call, Playwright for focused browser smoke checks. No application code, tests, or real Toolkit request executed during this design turn.
- Stop for review before Part 4. current_step remains 4.

## Goldfish handoff (2026-11-16)

- Parts 2–3 approved with edits: demo seeding plan added, browser tests/package manifests moved to last/optional, required Python HTTP tests retained.
- Added short Part 4 outline only, explicitly if time allows. No optional feature implemented.
- Added scripts/seed_demo.py safety plan: only empty or script-owned synthetic-account database; refuse unrecognized/real accounts and preserve existing data. Demo databases prohibit ordinary signup.
- current_step set to 5 at student request. Run Goldfish once, persist raw reports and present findings before applying any fixes. Human review gate remains pending.

## Goldfish round 1 result (2026-11-16)

- One fresh-context comprehension, critic, and readiness review completed. Full reports and exact prompts persisted in the sibling Goldfish artifacts.
- A understood the intended core workflow; B returned 14 findings; C returned NOT-READY with 7 questions. Repeated gaps include Toolkit prerequisite order, required HTTP test dependencies, event mutation versions, completed-item deadline behavior, and optional-feature readiness.
- No findings fixed; no second round. current_step remains 5 as requested. Human review gate stays pending and readiness is not-yet.

## Goldfish round 1 response (2026-11-17)

- User authorized fixes and supplied Toolkit probe/fallback, current-date deadline, draft confirmation, stale-draft limitation, and must-ship-only scope decisions. Applied to design and aligned spec.
- Remaining findings resolved with minimal design choices: numbered atomic identity-marked migrations; required Part 1 pytest/HTTPX; versioned idempotent completion; explicit bounds/status precedence/manual draft semantics; 409 recovery panel; environment-only demo credentials with insert-only reruns; showcase notes plan.
- GOLDFISH.md records each finding's disposition. Raw reports unchanged. No second Goldfish round, no application code, no tests executed beyond document checks, and no live Toolkit call.
- current_step remains 5. Revisions await student review; Part 4 blocked until expanded/reviewed. Human review gate remains pending and review readiness is not-yet, not silently promoted by must-ship scope approval.
