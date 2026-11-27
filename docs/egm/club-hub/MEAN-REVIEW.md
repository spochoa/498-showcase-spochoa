---
slug: club-hub
scope: 8db758c..069a9f9
design_doc_path: docs/designs/club-hub.md
date_opened: 2026-11-27
---

# MEAN-REVIEW: club-hub

## Pass 1 — 2026-11-27

- Scope: the seven commits after `8db758c` through `069a9f9`. Git reports 60 changed files, 2,892 insertions, and 5,317 deletions.
- Counts: 8 correctness findings, 2 readability findings, and 1 nit. Two grouped findings contain the scanner inventory.

1. **High [correctness] — A stale response can replace the wrong screen.** Calendar, My Tasks, Accounts, and event loads can run concurrently, and every response can replace the shared app container. A slow calendar request can overwrite an event form opened afterward, including text already typed. Give navigation a request identity and render only the latest active view. [app.js](../../../backend/static/app.js#L214)
2. **High [correctness] — Save can silently discard edits made while it is pending.** The submit handler disables only the submit button, and a successful response rebuilds the event form or draft editor from the earlier snapshot. Lock the submitted controls until completion or preserve edits made after the snapshot. [app.js](../../../backend/static/app.js#L59)
3. **High [correctness] — Failed actions clear the unsaved-change guard.** `leaveForm()` clears both dirty flags before the replacement view succeeds, and event Save clears the draft flag before its request succeeds. A failed action can leave unsaved text on screen with no warning on the next navigation. Keep the flags until a successful replacement or an actual discard. [app.js](../../../backend/static/app.js#L189), [event form](../../../backend/static/app.js#L317)
4. **High [correctness] — Login and signup block the server's event loop.** The async handlers run synchronous Argon2 and SQLite calls, and they hold an immediate database transaction while verifying credentials. Move that work into a bounded worker, verify outside the write lock, and recheck relevant account or join-code state before committing. Keep the first-user role decision under the write lock. [auth.py](../../../backend/auth.py#L238)
5. **Medium [correctness] — The probe cannot verify the request the application sends.** The standalone probe sends two fields and the runtime adds `max_output_tokens`. Establish and test one runtime wire contract before enabling generation. The real API's reaction to that extra field is unknown because the two-field probe also returned 401. [check_toolkit.py](../../../scripts/check_toolkit.py#L38), [toolkit.py](../../../backend/toolkit.py#L80)
6. **Medium [correctness] — The conflict panel presents untouched fields as local edits.** The conflict panel compares every original form value to the latest server record, so another user's change to a field you never touched appears as a local change you can accidentally reapply. Compare against the loaded baseline first and offer only fields actually edited. [app.js](../../../backend/static/app.js#L334), [conflict panel](../../../backend/static/app.js#L361)
7. **Medium [correctness] — Draft edits and Generate do not share a pending-action guard.** A manual draft save disables its submit button only. Accept, Generate, or a second editor can run while it is pending, and whichever action completes last repaints the whole draft panel from its own snapshot. Serialize draft mutations in the panel and retain unsaved editor text until its own save settles. [app.js](../../../backend/static/app.js#L475), [draft save](../../../backend/static/app.js#L551)
8. **Medium [correctness] — Expired sessions accumulate.** Session lookup now uses a read transaction and returns early for expired rows. Each login inserts a new row, and there is no expiry cleanup. Use the existing expiry index for bounded cleanup during session creation or startup. [auth.py](../../../backend/auth.py#L98), [session creation](../../../backend/auth.py#L225)
9. **Medium [readability] — The database has two DDL sources and a third column inventory.** A migration can drift from the schema snapshot while the startup check still accepts it because it checks table and column names only. Make migration SQL canonical and verify a fresh migration against the schema snapshot and key constraints in a test. [database.py](../../../backend/database.py#L24), [schema.sql](../../../backend/db/schema.sql#L1)
10. **Low [readability][enforced] — The scanner found long uncommented logic spans across application code and tests.** Add short rationale where code enforces an invariant, especially for auth transactions, migration validation, and draft conflict handling. Declarative SQL and literal tables are excluded. The scan inventory below preserves the exact locations.
11. **Low [nit][enforced] — Generic names hide what changes hands.** Replace `data` and `result` with names that identify the object, such as `event_fields`, `draft_response`, or `accepted_drafts`. The scan inventory lists all ten sites.

Verification: 90 tests passed in a temporary environment. The browser findings are from source inspection.

### Enforced scan inventory

The scanner reported 34 hits. The schema SQL hit is declarative and discarded. Remaining locations are scanner spans, which can contain adjacent declarative lines. No function-length or silent-exception hits.

```text
backend/accounts.py:6-57  10-line  42 code lines with no comment
backend/auth.py:22-318  10-line  222 code lines with no comment
backend/club_events.py:13-260  10-line  190 code lines with no comment
backend/database.py:63-221  10-line  86 code lines with no comment
backend/drafts.py:8-145  10-line  110 code lines with no comment
backend/main.py:19-142  10-line  97 code lines with no comment
backend/settings.py:9-73  10-line  43 code lines with no comment
backend/static/app.js:1-581  10-line  441 code lines with no comment  [heuristic]
backend/tasks.py:7-31  10-line  18 code lines with no comment
backend/toolkit.py:20-97  10-line  72 code lines with no comment
scripts/check_toolkit.py:15-98  10-line  70 code lines with no comment
scripts/seed_demo.py:15-115  10-line  79 code lines with no comment
tests/test_auth.py:14-81  10-line  51 code lines with no comment
tests/test_check_toolkit.py:12-76  10-line  47 code lines with no comment
tests/test_checklists.py:6-27  10-line  14 code lines with no comment
tests/test_club_events.py:7-138  10-line  98 code lines with no comment
tests/test_database.py:9-113  10-line  85 code lines with no comment
tests/test_drafts.py:11-166  10-line  118 code lines with no comment
tests/test_permissions.py:7-63  10-line  45 code lines with no comment
tests/test_seed_demo.py:11-92  10-line  64 code lines with no comment
tests/test_startup.py:9-22  10-line  12 code lines with no comment
tests/test_tasks.py:7-59  10-line  39 code lines with no comment
tests/test_toolkit.py:10-106  10-line  67 code lines with no comment
backend/club_events.py:58  weak-name  data (variable)
backend/club_events.py:165  weak-name  data (variable)
backend/club_events.py:205  weak-name  data (variable)
backend/static/app.js:64  weak-name  data  [heuristic]
backend/static/app.js:302  weak-name  data  [heuristic]
backend/static/app.js:553  weak-name  result  [heuristic]
backend/toolkit.py:49  weak-name  result (variable)
scripts/check_toolkit.py:48  weak-name  result (variable)
tests/test_club_events.py:77  weak-name  result (variable)
tests/test_toolkit.py:53  weak-name  result (variable)
```

### Pass 1 disposition

Awaiting student review.
