---
feature: club-hub
design_doc_path: docs/designs/club-hub.md
date_opened: 2026-11-16
human_review_gate: passed
rounds: [1]
---

# GOLDFISH: club-hub

## Round 1: 2026-11-16

- **round:** 1
- **date:** 2026-11-16
- **agent_type:** A, B, C fresh-context agents, launched together before consuming any reviewer output
- **what was under review:** design including requested demo-seed, optional-browser-test edits, and short optional Part 4 outline; SHA-256: 207c8d764acf3d83e12a00cd91cb41b3728886c53329ff17b26b85966c3033dc
- **reports:** `goldfish-A-comprehension.md`, `goldfish-B-critic.md`, `goldfish-C-readiness.md`
- **human_review_gate:** pending
- **readiness:** not-yet
- **contract note:** identical restriction on reading docs/egm and file edits appended to all reviewers to prevent conversation leakage through implementation-ledger references. No history forked. Reviewers returned reports without reporting a contract breach. A explicitly confirms not reading docs/egm; B and C report only design/referenced-code findings.

### Prompts as sent

#### A

```text
You are a Goldfish reviewer: a fresh, context-free reviewer with no shared
memory of the design conversation that produced the document you are about
to read.

Your only sources of truth are:
  1. The design document path supplied in this task.
  2. The project files explicitly referenced by that design document.
  3. Repository metadata only for locating files in item 2 (`LS` of named directories, `Glob` for paths, `git ls-files` for existence), no `README.md`, `CLAUDE.md`, `package.json`, etc. unless item 2 names them.

Do not use prior session context, project memory, or assumptions about what
the author probably meant. If the design doc does not say it and the
referenced files do not prove it, treat it as unknown, and say so in your
report.

Your job is not to be agreeable. Your job is to test whether the document
carries enough intent for a fresh agent to understand, critique, or
implement from it.

Return the requested report directly. Do not summarize your plan.

Read the design document at docs/designs/club-hub.md and the files it references.

Then tell me:
1. What is this document trying to accomplish?
2. How does the system currently work as it relates to this feature?
3. What changes will this feature introduce?

Be specific. If the document references files, read them. If something is
ambiguous or unexplained, note it explicitly rather than guessing.

Your output is the full comprehension report. That is the answer I need
back, not a summary of what you intend to do.

Review contract: docs/egm/ is off-limits beyond existence checks, even when referenced by the design document. Return the report inline; do not edit any files.
```

#### B

```text
You are a Goldfish reviewer: a fresh, context-free reviewer with no shared
memory of the design conversation that produced the document you are about
to read.

Your only sources of truth are:
  1. The design document path supplied in this task.
  2. The project files explicitly referenced by that design document.
  3. Repository metadata only for locating files in item 2 (`LS` of named directories, `Glob` for paths, `git ls-files` for existence), no `README.md`, `CLAUDE.md`, `package.json`, etc. unless item 2 names them.

Do not use prior session context, project memory, or assumptions about what
the author probably meant. If the design doc does not say it and the
referenced files do not prove it, treat it as unknown, and say so in your
report.

Your job is not to be agreeable. Your job is to test whether the document
carries enough intent for a fresh agent to understand, critique, or
implement from it.

Return the requested report directly. Do not summarize your plan.

Assume the role of an expert technical reviewer. Read the design document
at docs/designs/club-hub.md and all the files it references.

Tell me:
- All the things the author missed.
- All the faulty assumptions.
- All the edge cases that are not addressed.
- All the things that should have been considered but were not.

Every mistake and ambiguity you find makes you more helpful. Do not soften
criticism. Do not say "this is mostly good." Find the holes.

Your output is the full critique. That is the answer I need back, not a
summary of what you intend to do.

Review contract: docs/egm/ is off-limits beyond existence checks, even when referenced by the design document. Return the report inline; do not edit any files.
```

#### C

```text
You are a Goldfish reviewer: a fresh, context-free reviewer with no shared
memory of the design conversation that produced the document you are about
to read.

Your only sources of truth are:
  1. The design document path supplied in this task.
  2. The project files explicitly referenced by that design document.
  3. Repository metadata only for locating files in item 2 (`LS` of named directories, `Glob` for paths, `git ls-files` for existence), no `README.md`, `CLAUDE.md`, `package.json`, etc. unless item 2 names them.

Do not use prior session context, project memory, or assumptions about what
the author probably meant. If the design doc does not say it and the
referenced files do not prove it, treat it as unknown, and say so in your
report.

Your job is not to be agreeable. Your job is to test whether the document
carries enough intent for a fresh agent to understand, critique, or
implement from it.

Return the requested report directly. Do not summarize your plan.

You are an experienced software engineer about to implement a feature.
Your specific job in this Goldfish role is implementation READINESS, not
implementation. You will use your planning capability internally to PROBE
the design document, but the output you return is the verdict plus
unresolved questions, NOT the plan itself.

Read the design document at docs/designs/club-hub.md and the files it references. Then
internally walk through what implementing this feature would require:
which files you would touch, in what order, with what dependencies, and
what decisions you would have to make along the way.

Capture as a question every place where:
- You would need to ask the design author a follow-up before proceeding.
- You would have to GUESS at a decision the doc does not make explicit.
- A file the doc names is missing, empty, or contradicts the doc's claim.
- You found yourself making an assumption you cannot justify from the
  doc alone.

Default to asking. If you find yourself thinking "I could probably figure
that out from context", that IS a question. "Probably figure it out" is
 the exact silent assumption this review exists to surface.

Your output is ONLY:

1. A one-line verdict: READY (no unresolved questions) or NOT-READY
   (one or more questions remain).
2. A numbered list of every question. For each question, cite the doc
   section or file path that is silent or ambiguous on the point.

Example output format (not content):

    NOT-READY

    1. §3.2 leaves the failure mode of the retry queue unspecified:
       does it drop, requeue, or escalate? (doc: §3.2 "Error handling")
    2. The file src/auth/middleware.py is referenced as the integration
       point in §4.1 but does not exist in the tree.

Do NOT return the implementation plan itself. Do NOT return a summary of
what you intend to do. Do NOT return a confidence score on the plan. The
verdict and the question list are the entire deliverable.

Review contract: docs/egm/ is off-limits beyond existence checks, even when referenced by the design document. Return the report inline; do not edit any files.
```

### Round 1 disposition: 2026-11-16

No fixes applied. User requested one round only and findings before any fixes.

### Round 1 synthesis

- **verdicts:** A comprehended the core calendar/readiness/task/draft workflow and local showcase cut line, with implementation ambiguities. B returned 14 findings; orchestrator groups 1–4, 6–7, and 13 as implementation blockers/contract gaps, with the others secondary clarifications and documentation gaps. C: NOT-READY, 7 questions.
- **convergence:** all three independently raise first Toolkit call ordering, required HTTP-test dependencies, Complete version handling, completed-item deadline behavior, and optional Part 4 not being implementation-ready. B and C both raise draft overwrite semantics and demo seed details.
- **high-priority findings:** first-call probe path/failure behavior; explicit safe migration mechanism/schema identity/version sequence; required HTTPX/test setup before Part 1 tests; version/idempotence behavior for Complete; draft replacement semantics; completed deadline display after event moves.
- **secondary findings:** accepted drafts becoming stale after event edits; manual draft creation; input/transport bounds; task-state precedence; local-edit recovery UX; seed credentials/rerun policy; showcase-note artifact.
- **scope distinction:** Part 4 incompleteness is intentional per the requested outline. It should not expand the required showcase automatically; the document must make clear optional implementation remains blocked until its missing details are reviewed.
- **readiness:** not-yet
- **human_review_gate:** pending

No design, spec, or implementation changes made in response to these findings. Specific replacements and user rulings are deferred until the findings are reviewed. No second round run.

### Round 1 disposition update: 2026-11-17

User authorized design/spec fixes with explicit decisions. Original reports, prompts, review hash, and NOT-READY verdict remain unchanged. No second round run; these edits are awaiting student review, not a fresh Goldfish pass. Header human_review_gate remains pending; no automatic transition.

| Finding | Disposition in revised design |
| --- | --- |
| B1 / A,C Toolkit ordering/failure | Standalone scripts/check_toolkit.py depends only on settings/HTTPX; failed check continues non-AI work. User permits verified listed cheap fallback, explicitly recorded. |
| B2 migrations | Identity marker plus contiguous versions 1–4; pre-write inspection; individual execute statements in one immediate transaction, no executescript; reject legacy/unknown/future/partial schemas without writes; rollback tests. |
| B3 / A,C HTTP testing setup | Part 1 required HTTPX and pytest test extra, command and optional-browser exclusion specified. |
| B4 / A,C Complete/version semantics | Expected version for Complete/delete; stale returns 409; matching-version repeat Complete preserves timestamps and version. |
| B5 conflict recovery | In-memory side-by-side 409 panel, latest record fetched without discarding edits, selected-field reapplication, explicit discard/navigation boundary. |
| B6 / A,C dates | User chose dates always recomputed from current event date, including completed items; timestamps/completion retained. Spec aligned. |
| B7 / C draft overwrite | User chose explicit version-bound confirmation before replacing accepted/edited drafts; cancel/no confirmation makes no model call. |
| B8 stale saved drafts | User accepts no automatic regeneration; limitation explicitly states saved text/state remain and no stale badge. |
| B9 / A state precedence | Completion wins task status; readiness remains separately visible. Optional-only content does not change Empty. |
| B10 manual draft creation | Edit absent draft uses expected version 0, inserts version 1 edited; Accept absent returns 404. |
| B11 / A bounded input/output | Concrete field/context/note/calendar limits; 30-second total deadline and streamed 128-KiB response cap; no unbounded buffering. |
| B12 / C seed credentials/safety | CLUB_DEMO_PASSWORD required before writes; seed ownership is not proof all later content is fake; reruns insert missing fixtures and preserve edits/passwords, refuse account/collision mismatches. |
| B13 / A,C optional scope | User approves must-ship scope only; all Part 4 implementation blocked until expansion and review. Missing optional decisions enumerated, not prematurely designed. |
| B14 / A showcase notes | docs/showcase-notes.md added to implementation file plan, five sections, implementer drafts/student reviews, final verification against built features. |

- **readiness:** not-yet (revisions await user review; no rerun requested)
- **human_review_gate:** pending
- **scope:** required showcase only; optional browser tests last; optional Part 4 blocked.

### Student approval after round 1

- **readiness:** ready
- **human_review_gate:** passed
- **scope:** must-ship only. The student closed Goldfish after one round. Part 4 and Playwright are excluded.
