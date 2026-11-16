# ELEPHANT: club-hub

feature: club-hub
design_doc_path: docs/designs/club-hub.md
date_opened: 2026-11-15
current_step: 5
last_update: 2026-11-16
human_review_gate: pending
next_step: Review Problem section, then develop Technical Plan.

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

- Section 1 (Problem): drafted 2026-11-15; revised 2026-11-16 following student feedback. Centers calendar events with empty pre-event checklists and marketing discovering gaps by noticing and texting. Instagram dates worked out by hand and attendance/photos kept in separate places are secondary. Removes credit-rule wording and claims about errors. Revised text awaits review.
- Sections 2–4: not drafted or approved. The technical proposal is preliminary; selecting online use does not imply approval of every architectural detail.

## Problem revision decisions (2026-11-16)

- Student retains separate-device access as the goal. Hosting provider selection belongs in the technical plan and must weigh setup time against the first-week-of-December showcase.
- Credit-rule wording originated in the earlier attendance table and the student's request to let clubs tailor it. Student now disputes that framing; remove it from Problem. Do not treat credit tracking as reaffirmed scope: reconcile the attendance specification during Technical Plan before carrying it into implementation.
