# IMPLEMENT: club-hub

feature: club-hub
design_doc_path: docs/designs/club-hub.md
goldfish_path: docs/egm/club-hub/GOLDFISH.md
goldfish_round_used: 1
human_review_gate: passed
start_date: 2026-11-27
status: complete
end_date: 2026-11-27
next_step: /mean-review

Build order is the Toolkit probe, accounts foundation, events and tasks, drafts, demo seed, and showcase notes. Attendance, photos, and Playwright are excluded.

## Files touched

| Path | Change | Status |
| --- | --- | --- |
| scripts/check_toolkit.py | Standalone Toolkit verification | done |
| tests/test_check_toolkit.py | HTTP transport and import isolation | done |
| backend/settings.py | Settings and isolated Toolkit configuration | done |

| README.md | Club Hub foundation | done |
| agent/Dockerfile | Removed historical agent code or tests | done |
| agent/codex_process.py | Removed historical agent code or tests | done |
| agent/workspace_helper.py | Removed historical agent code or tests | done |
| backend/activity.py | Removed historical agent code or tests | done |
| backend/agents.py | Removed historical agent code or tests | done |
| backend/auth.py | Club Hub foundation | done |
| backend/chat.py | Removed historical agent code or tests | done |
| backend/codex.py | Removed historical agent code or tests | done |
| backend/containers.py | Removed historical agent code or tests | done |
| backend/database.py | Club Hub foundation | done |
| backend/db/schema.sql | Club Hub foundation | done |
| backend/errors.py | Removed historical agent code or tests | done |
| backend/events.py | Removed historical agent code or tests | done |
| backend/idle.py | Removed historical agent code or tests | done |
| backend/jobs.py | Removed historical agent code or tests | done |
| backend/main.py | Club Hub foundation | done |
| backend/mcp.py | Removed historical agent code or tests | done |
| backend/ownership.py | Removed historical agent code or tests | done |
| backend/scheduler.py | Removed historical agent code or tests | done |
| backend/static/app.js | Club Hub foundation | done |
| backend/static/index.html | Club Hub foundation | done |
| backend/static/styles.css | Club Hub foundation | done |
| backend/turns.py | Removed historical agent code or tests | done |
| backend/workspace.py | Removed historical agent code or tests | done |
| pyproject.toml | Club Hub foundation | done |
| tests/chat_ui.cjs | Removed historical agent code or tests | done |
| tests/test_chat_downloads.py | Removed historical agent code or tests | done |
| tests/test_chat_ui.py | Removed historical agent code or tests | done |
| tests/test_codex_process.py | Removed historical agent code or tests | done |
| tests/test_events.py | Removed historical agent code or tests | done |
| tests/test_idle.py | Removed historical agent code or tests | done |
| tests/test_jobs.py | Removed historical agent code or tests | done |
| tests/test_turns.py | Removed historical agent code or tests | done |
| tests/test_workspace.py | Removed historical agent code or tests | done |
| backend/accounts.py | Club Hub foundation | done |
| tests/test_auth.py | Club Hub foundation | done |
| tests/test_database.py | Club Hub foundation | done |
| tests/test_permissions.py | Club Hub foundation | done |
| tests/test_startup.py | Club Hub foundation | done |
| backend/checklists.py | Date arithmetic and completion | done |
| backend/club_events.py | Event API, readiness, and versioned mutations | done |
| backend/tasks.py | My Tasks status and ordering | done |
| tests/test_checklists.py | Deadline edge cases | done |
| tests/test_club_events.py | Event HTTP and version checks | done |
| tests/test_tasks.py | Assignment and status checks | done |
| backend/toolkit.py | Bounded request adapter and strict response validation | done |
| backend/drafts.py | Versioned Generate, Accept, Edit, and Redo routes | done |
| tests/test_toolkit.py | HTTP transport, limits, and response safety tests | done |
| tests/test_drafts.py | Draft HTTP workflow and concurrent update tests | done |
| scripts/seed_demo.py | Guarded synthetic demo fixtures | done |
| tests/test_seed_demo.py | Demo login, scope, and rerun HTTP coverage | done |
| docs/showcase-notes.md | Five showcase notes checked against the seeded application | done |

## Drift

- The live Toolkit probe could list models but could not confirm a generation contract. The approved fallback leaves runtime unconfigured. The tested Responses adapter is conditional on a matching successful probe before activation.

## Verification

- Step 1: `.venv/bin/python -m pytest -q tests/test_check_toolkit.py` — 3 passed.
- Live check: `.venv/bin/python -m scripts.check_toolkit` reached `https://api.toolkit.umgpt.umich.edu/v1`. The `GET /models` listing worked, but `POST /responses` with the historical Luna candidate returned HTTP 401 and the listed low-cost fallback failed. A bounded supplemental `POST /chat/completions` check returned 401 for listed `gpt-4o-mini`, `gpt-4.1-mini`, and `gpt-4.1-nano`. Low-cost choices came from https://its.umich.edu/computing/ai/pricing. No generation endpoint/model pair verified. Leave runtime model unset and proceed under the approved fallback. Probe requests used synthetic event text. Browser check is inapplicable to the probe.

- Step 2: `.venv/bin/python -m pytest tests/ -m "not browser" -q` — 24 passed. Local Chrome screen check created a core account with the join code, inspected Accounts, logged out and signed in again.

- Step 3: `.venv/bin/python -m pytest -q` — 56 passed. `node --check backend/static/app.js` passed. Chrome local check created an assigned incomplete event, verified the calculated flyer date, completed the flyer/post, and found the event through My Tasks and the month calendar.

- Step 4: `.venv/bin/python -m pytest -q` — 82 passed. Concurrent HTTP mutation cases use a worker thread to keep the test client out of its own event loop. Chrome checked manual editing, canceled/confirmed replacement, the real missing-model error and Retry, plus Generate/Accept/Edit/Redo and literal HTML rendering with synthetic replies. Live generation remains unverified.

- Step 5: `.venv/bin/python -m pytest -q` — 89 passed. The standalone seed command initialized a disposable database and printed synthetic addresses. Chrome signed in as Riley, checked all three task states, opened the waiting item guidance, and inspected the sample draft. The CLI requires an explicit database path to keep demo setup separate.

- Step 6: `.venv/bin/python -m pytest tests/ -m "not browser" -q` — 89 passed. Rehearsed the five notes in Chrome on the local seeded application. Board game night moved from waiting to ready and then marketing Complete. The Portfolio workshop draft stayed saved after Generate showed the configured unavailable error and Retry. `git diff --check` passed.

- Toolkit follow-up: sent one live `POST https://api.toolkit.umgpt.umich.edu/v1/responses` with the environment bearer key and only `model: gpt-6-luna` and synthetic `input`. Result: **HTTP 401 Unauthorized**. No additional model was tried. Runtime configuration and the draft adapter were unchanged. Added mocked HTTP coverage for the exact standalone probe request.
