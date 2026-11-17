NOT-READY

1. Must `POST /api/events/{id}/complete` require an expected event version, like individual checklist writes? If so, what happens on a stale version? The endpoint description does not specify this despite Complete changing the shared checklist. (doc: §4, Part 2, `backend/club_events.py`)

2. After an event date changes, should completed checklist items display their original suggested deadline or the newly calculated deadline? The spec updates dates for unfinished work and preserves completed work, while the design recalculates suggested dates and retains completion timestamps without storing historical deadlines. (doc: §4, Part 2, `backend/checklists.py`; `docs/club-hub-spec.md`, “Checklist dates”)

3. Should Generate overwrite existing accepted or edited drafts immediately on success, or preserve those drafts until the user accepts replacements? The design saves the whole requested set as proposed but does not explicitly resolve replacement of previously reviewed content. (doc: §4, Part 3, `backend/drafts.py`)

4. What should happen if the required first real Toolkit call fails because credentials are missing, Luna is unavailable, or the endpoint does not support the required request shape: stop implementation, continue non-AI work, or seek a configuration decision? Verification is mandatory and precedes feature work, but its failure path is unspecified. (doc: §2 “First implementation step”; §4, Part 1 introduction)

5. Which dependency and command run the required Part 1 HTTP tests before Part 3? HTTPX is introduced in Part 3 or the optional browser-test step, while the existing `pyproject.toml` has no HTTPX or test dependencies. (doc: §4, Parts 1–3 validation/dependency instructions; `pyproject.toml`)

6. What initial credentials should the demo seed use, and how should the demonstrator obtain them without committing logins? The seed requires fake accounts but specifies neither password input nor credential delivery. (doc: §4, “Demo data — required showcase support”)

7. Is this review intended to approve only the required showcase implementation or the whole platform? The document calls itself a whole-platform design, but explicitly leaves optional attendance/photo routes, cleanup races, and other implementation details unresolved before implementation. (doc: opening status; §4, “Part 4 — Attendance and photos: if time allows”)
