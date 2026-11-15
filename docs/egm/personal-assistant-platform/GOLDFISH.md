---
feature: personal-assistant-platform
design_doc_path: docs/designs/personal-assistant-platform.md
date_opened: 2026-11-05
human_review_gate: passed
rounds: [1, 2]
---

# GOLDFISH: personal-assistant-platform

Validation trace for `docs/designs/personal-assistant-platform.md`. The
orchestrating session appends one round entry per Goldfish round; reviewer
reports live in sibling files. Reviewers never read this directory.

<!--
Keep each header field on its own line.
human_review_gate in this header IS the gate. Only a person changes it:
pending, passed, or skipped-solo. /egm-implement's gate check reads it here.
Each round entry records a copy, so update the latest copy to match.
readiness is one word: not-yet or ready. Put nuance in the notes, not the field.
-->

---

## Round 1: 2026-11-05

- **round:** 1
- **date:** 2026-11-05
- **agent_type:** A `default context-free subagent (comprehension)`, B `default context-free subagent (critic)`, C `default context-free subagent (readiness)`; spawned in parallel in one message with `fork_turns=none`
- **prompts:** The three prompts below were sent verbatim.

  **Goldfish A:**

  ```text
  You are a Goldfish reviewer: a fresh, context-free reviewer with no shared memory of the design conversation that produced the document you are about to read.

  Your only sources of truth are:
    1. The design document path supplied in this task.
    2. The project files explicitly referenced by that design document.
    3. Repository metadata only for locating files in item 2 (`LS` of named directories, `Glob` for paths, `git ls-files` for existence), no `README.md`, `CLAUDE.md`, `package.json`, etc. unless item 2 names them.

  Do not use prior session context, project memory, or assumptions about what the author probably meant. If the design doc does not say it and the referenced files do not prove it, treat it as unknown, and say so in your report.

  Your job is not to be agreeable. Your job is to test whether the document carries enough intent for a fresh agent to understand, critique, or implement from it.

  Return the requested report directly. Do not summarize your plan.

  Read the design document at docs/designs/personal-assistant-platform.md and the files it references.

  Then tell me:
  1. What is this document trying to accomplish?
  2. How does the system currently work as it relates to this feature?
  3. What changes will this feature introduce?

  Be specific. If the document references files, read them. If something is ambiguous or unexplained, note it explicitly rather than guessing.

  Your output is the full comprehension report. That is the answer I need back, not a summary of what you intend to do.
  ```

  **Goldfish B:**

  ```text
  You are a Goldfish reviewer: a fresh, context-free reviewer with no shared memory of the design conversation that produced the document you are about to read.

  Your only sources of truth are:
    1. The design document path supplied in this task.
    2. The project files explicitly referenced by that design document.
    3. Repository metadata only for locating files in item 2 (`LS` of named directories, `Glob` for paths, `git ls-files` for existence), no `README.md`, `CLAUDE.md`, `package.json`, etc. unless item 2 names them.

  Do not use prior session context, project memory, or assumptions about what the author probably meant. If the design doc does not say it and the referenced files do not prove it, treat it as unknown, and say so in your report.

  Your job is not to be agreeable. Your job is to test whether the document carries enough intent for a fresh agent to understand, critique, or implement from it.

  Return the requested report directly. Do not summarize your plan.

  Assume the role of an expert technical reviewer. Read the design document at docs/designs/personal-assistant-platform.md and all the files it references.

  Tell me:
  - All the things the author missed.
  - All the faulty assumptions.
  - All the edge cases that are not addressed.
  - All the things that should have been considered but were not.

  Every mistake and ambiguity you find makes you more helpful. Do not soften criticism. Do not say "this is mostly good." Find the holes.

  Your output is the full critique. That is the answer I need back, not a summary of what you intend to do.
  ```

  **Goldfish C:**

  ```text
  You are a Goldfish reviewer: a fresh, context-free reviewer with no shared memory of the design conversation that produced the document you are about to read.

  Your only sources of truth are:
    1. The design document path supplied in this task.
    2. The project files explicitly referenced by that design document.
    3. Repository metadata only for locating files in item 2 (`LS` of named directories, `Glob` for paths, `git ls-files` for existence), no `README.md`, `CLAUDE.md`, `package.json`, etc. unless item 2 names them.

  Do not use prior session context, project memory, or assumptions about what the author probably meant. If the design doc does not say it and the referenced files do not prove it, treat it as unknown, and say so in your report.

  Your job is not to be agreeable. Your job is to test whether the document carries enough intent for a fresh agent to understand, critique, or implement from it.

  Return the requested report directly. Do not summarize your plan.

  You are an experienced software engineer about to implement a feature. Your specific job in this Goldfish role is implementation READINESS, not implementation. You will use your planning capability internally to PROBE the design document, but the output you return is the verdict plus unresolved questions, NOT the plan itself.

  Read the design document at docs/designs/personal-assistant-platform.md. Then internally walk through what implementing this feature would require: which files you would touch, in what order, with what dependencies, and what decisions you would have to make along the way.

  Capture as a question every place where:
  - You would need to ask the design author a follow-up before proceeding.
  - You would have to GUESS at a decision the doc does not make explicit.
  - A file the doc names is missing, empty, or contradicts the doc's claim.
  - You found yourself making an assumption you cannot justify from the doc alone.

  Default to asking. If you find yourself thinking "I could probably figure that out from context", that IS a question. "Probably figure that out" is the exact silent assumption this review exists to surface.

  Your output is ONLY:

  1. A one-line verdict: READY (no unresolved questions) or NOT-READY (one or more questions remain).
  2. A numbered list of every question. For each question, cite the doc section or file path that is silent or ambiguous on the point.

  Example output format (not content):

      NOT-READY

      1. §3.2 leaves the failure mode of the retry queue unspecified:
         does it drop, requeue, or escalate? (doc: §3.2 "Error handling")

  Do NOT return the implementation plan itself. Do NOT return a summary of what you intend to do. Do NOT return a confidence score on the plan. The verdict and the question list are the entire deliverable.
  ```

- **what was under review:** The design doc committed as `66e13fe` (`Document personal assistant platform design`).
- **reports:** `goldfish-A-comprehension.md`, `goldfish-B-critic.md`, `goldfish-C-readiness.md`
- **verdicts:** A: comprehended the platform and implementation outline; noted absent implementation files and gaps around API contracts, hosting, event-buffer restart behavior, and probe cleanup. B: 5 high-impact gaps plus 33 detailed gaps/edge cases across security, persistence, chat, jobs, and implementation readiness. C: NOT-READY, 16 unresolved questions.
- **convergence:** API contracts and runtime integration need more precision (A, B, C); Codex/model access details and onboarding probe behavior need definition (A/B/C overlap on operational gaps); workspace symlink/race safety is underspecified (B, C); scheduler concurrency, queue/catch-up semantics, and run ownership need sharper contracts (B, C); backend restart/shutdown ownership and in-memory state need a lifecycle policy (A/B/C overlap on recovery and persistence).
- **contract note:** Held. All three reviewers were spawned with `fork_turns=none` and were instructed to use only the design doc, its explicitly referenced files, and limited path metadata. No reviewer was given `ELEPHANT.md` or prior design discussion.
- **human_review_gate:** pending
- **readiness:** not-yet

### Round 1 disposition: 2026-11-05; revision awaiting user review

- **Accepted and applied:** Added the browser/MCP API contract; fixed model IDs and the tested Python SDK/app-server launch; specified session cookie, origin, expiry, secret rotation, SQLite/WAL/foreign-key/migration, and one-process behavior; specified onboarding probe prompt, exact success, timeout, and cleanup; capped agents and running containers; and documented the owner's shared Codex login as a testing/grading limitation.
- **Accepted and applied:** On recovery, active turns/runs become failed with the backend-restart message, affected agents are marked `restart_required`, and existing containers are restarted before serving (force-stop fallback; fail startup if Docker cannot prove the old container stopped). Queued work is not replayed if it had started; pending work is rechecked. Graceful shutdown uses the same failure and restart-required handling.
- **Accepted and applied:** Defined exact browser routes/methods/request/response shapes and MCP JSON-RPC methods/tool arguments; account/agent/job ownership, common 404 behavior, plain errors, session and token identity, one-backend scheduling, durable FIFO/due-time queues, cancel races, cron syntax/timezone/boundary behavior, SDK event/thread methods, event cursors, and failure/status messages.
- **Accepted and applied:** Replaced the planned JavaScript workspace helper with a small Python helper using descriptor-relative `O_NOFOLLOW` traversal; it rejects every symlink for open/write/download, permits only regular files/directories, and uses a framed binary protocol plus a timeout. Run history merges Codex-reported changes with before/after workspace path snapshots and labels the result observed because concurrent edits can overlap.
- **Known limitations retained instead of adding out-of-spec features:** No production credential isolation, outbound network filter, multi-process backend, signup rate limiting, disk quota, backup/restore, account/agent deletion, or data-retention feature. Distinct SDK clients share the agent's `CODEX_HOME`; this concurrency needs implementation verification. No job editing is added; prompts and schedules are immutable, and jobs can be cancelled.
- **User review:** Round 1 revisions were committed as `e1486f3`; Round 2 is recorded below and awaits review. `ELEPHANT.md` remains at `current_step: 5` and `human_review_gate` remains `pending`.

## Round 2: 2026-11-05

- **round:** 2
- **date:** 2026-11-05
- **agent_type:** A `context-free subagent (comprehension)`, B `context-free subagent (critic)`, C `context-free subagent (implementation readiness)`; spawned in parallel in one message with `fork_turns=none`
- **prompts:** The three prompts below were sent verbatim.

  **Goldfish A:**

  ```text
  You are a Goldfish reviewer: a fresh, context-free reviewer with no shared memory of the design conversation that produced the document you are about to read.

  Your only sources of truth are:
    1. The design document path supplied in this task.
    2. The project files explicitly referenced by that design document.
    3. Repository metadata only for locating files in item 2 (`LS` of named directories, `Glob` for paths, `git ls-files` for existence), no `README.md`, `CLAUDE.md`, `package.json`, etc. unless item 2 names them.

  Do not use prior session context, project memory, or assumptions about what the author probably meant. If the design doc does not say it and the referenced files do not prove it, treat it as unknown, and say so in your report.

  Your job is not to be agreeable. Your job is to test whether the document carries enough intent for a fresh agent to understand, critique, or implement from it.

  Return the requested report directly. Do not summarize your plan.

  Read the design document at docs/designs/personal-assistant-platform.md and the files it references.

  Then tell me:
  1. What is this document trying to accomplish?
  2. How does the system currently work as it relates to this feature?
  3. What changes will this feature introduce?

  Be specific. If the document references files, read them. If something is ambiguous or unexplained, note it explicitly rather than guessing.

  Your output is the full comprehension report. That is the answer I need back, not a summary of what you intend to do.
  ```

  **Goldfish B:**

  ```text
  You are a Goldfish reviewer: a fresh, context-free reviewer with no shared memory of the design conversation that produced the document you are about to read.

  Your only sources of truth are:
    1. The design document path supplied in this task.
    2. The project files explicitly referenced by that design document.
    3. Repository metadata only for locating files in item 2 (`LS` of named directories, `Glob` for paths, `git ls-files` for existence), no `README.md`, `CLAUDE.md`, `package.json`, etc. unless item 2 names them.

  Do not use prior session context, project memory, or assumptions about what the author probably meant. If the design doc does not say it and the referenced files do not prove it, treat it as unknown, and say so in your report.

  Your job is not to be agreeable. Your job is to test whether the document carries enough intent for a fresh agent to understand, critique, or implement from it.

  Return the requested report directly. Do not summarize your plan.

  Assume the role of an expert technical reviewer. Read the design document at docs/designs/personal-assistant-platform.md and all the files it references.

  Tell me:
  - All the things the author missed.
  - All the faulty assumptions.
  - All the edge cases that are not addressed.
  - All the things that should have been considered but were not.

  Every mistake and ambiguity you find makes you more helpful. Do not soften criticism. Do not say "this is mostly good." Find the holes.

  Your output is the full critique. That is the answer I need back, not a summary of what you intend to do.
  ```

  **Goldfish C:**

  ```text
  You are a Goldfish reviewer: a fresh, context-free reviewer with no shared memory of the design conversation that produced the document you are about to read.

  Your only sources of truth are:
    1. The design document path supplied in this task.
    2. The project files explicitly referenced by that design document.
    3. Repository metadata only for locating files in item 2 (`LS` of named directories, `Glob` for paths, `git ls-files` for existence), no `README.md`, `CLAUDE.md`, `package.json`, etc. unless item 2 names them.

  Do not use prior session context, project memory, or assumptions about what the author probably meant. If the design doc does not say it and the referenced files do not prove it, treat it as unknown, and say so in your report.

  Your job is not to be agreeable. Your job is to test whether the document carries enough intent for a fresh agent to understand, critique, or implement from it.

  Return the requested report directly. Do not summarize your plan.

  You are an experienced software engineer about to implement a feature. Your specific job in this Goldfish role is implementation READINESS, not implementation. You will use your planning capability internally to PROBE the design document, but the output you return is the verdict plus unresolved questions, NOT the plan itself.

  Read the design document at docs/designs/personal-assistant-platform.md and the files it references. Then internally walk through what implementing this feature would require: which files you would touch, in what order, with what dependencies, and what decisions you would have to make along the way.

  Capture as a question every place where:
  - You would need to ask the design author a follow-up before proceeding.
  - You would have to GUESS at a decision the doc does not make explicit.
  - A file the doc names is missing, empty, or contradicts the doc's claim.
  - You found yourself making an assumption you cannot justify from the doc alone.

  Default to asking. If you find yourself thinking "I could probably figure that out from context", that IS a question. "Probably figure it out" is the exact silent assumption this review exists to surface.

  Your output is ONLY:

  1. A one-line verdict: READY (no unresolved questions) or NOT-READY (one or more questions remain).
  2. A numbered list of every question. For each question, cite the doc section or file path that is silent or ambiguous.

  Example output format (not content):

      NOT-READY

      1. §3.2 leaves the failure mode of the retry queue unspecified:
         does it drop, requeue, or escalate? (doc: §3.2 "Error handling")
      2. The file src/auth/middleware.py is referenced as the integration
         point in §4.1 but does not exist in the tree.

  Do NOT return the implementation plan itself. Do NOT return a summary of what you intend to do. Do NOT return a confidence score on the plan. The verdict and the question list are the entire deliverable.
  ```

- **what was under review:** Design commit `e1486f3` (`Revise design for Goldfish round 1`).
- **reports:** `goldfish-A-comprehension-r2.md`, `goldfish-B-critic-r2.md`, `goldfish-C-readiness-r2.md`
- **verdicts:** A: comprehension passed; identified open parent-directory upload behavior and local use of `Secure` session cookies. B: implementation-critical gaps and contradictions remain, especially MCP registration/configuration, cancellation and capacity races, recovery scope, incomplete protocol contracts, and unbounded resource/content-serving behavior. C: NOT-READY, 8 unresolved questions.
- **convergence:** MCP configuration/token delivery was independently flagged by B and C; workspace-helper wire fields were independently flagged by B and C; local `Secure` cookie behavior was flagged by A and C. B also found API/state race contradictions and unresolved operational behavior. No issue has been fixed in the design in this round.
- **contract note:** All reviewers were spawned in parallel with `fork_turns=none` and received only the verbatim role prompt plus the design path; no reviewer received `ELEPHANT.md`, the Goldfish ledger, previous reports, or design discussion.
- **human_review_gate:** passed
- **readiness:** ready

### Round 2 disposition: revisions applied; user approved

- **Accepted and applied:** Registered the agent-scoped MCP endpoint in a generated read-only `config.toml` using `bearer_token_env_var`, passed the HMAC token in the Codex container environment, and made the local HTTP cookie's `Secure` flag configurable and off locally. Added the password-hash field, full transcript response, tool JSON Schemas, workspace-helper wire messages and path rules, and one-time completed-job cancellation behavior.
- **Accepted and applied:** Resolved capacity, Stop, and job-cancel races with durable status transitions and compare-and-set checks; clarified startup scope, thread-ID persistence, Codex history read ownership, OOM attribution, snapshot incompleteness, schedule boundary/catch-up records, and plain error responses. Added bounded request/input sizes, Docker and client-close timeouts, image startup requirements, and safe workspace content responses.
- **Known v1 limitations retained:** No signup/login rate limiting, workspace disk quota, download size cap, history pagination/retention, backup/restore, orphan-volume collector, outbound network filtering, or cross-agent fairness. Concurrent clients sharing `CODEX_HOME` must pass the stated implementation check before overlap is enabled.
- **User review:** On 2026-11-05, the user approved the revised design and declared Goldfish complete after two rounds. Round 2 findings were addressed before this approval; no third round was run. The user-approved readiness is `ready`, and the review gate is `passed`.
