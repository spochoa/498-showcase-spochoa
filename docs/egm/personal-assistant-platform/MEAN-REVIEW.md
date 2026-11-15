---
slug: personal-assistant-platform
scope: backend/, agent/, tests/ at b419d3d
design_doc_path: docs/designs/personal-assistant-platform.md
date_opened: 2026-11-08
---

# MEAN-REVIEW: personal-assistant-platform

## Pass 1: 2026-11-08

- **Scope:** current platform implementation in backend/, agent/, and tests/, at commit b419d3d; design and IMPLEMENT.md cross-checked. Implementation files were not modified.
- **Counts:** correctness 12, readability 57, nit 29; 86 enforced findings, 98 total.
- **Evidence:** all 15 existing unittest executions passed. Isolated temporary-directory, temporary-database, mocked-SDK, and Node VM reproductions confirmed data deletion, false cancellation, queued-chat tracking loss, malformed-cookie failure, and retained EventHub states. These reproductions do not claim Docker or model integration coverage for this review.
- **Scan:** enforced_scans.py scanned 21 files. Two SQL-schema spans were excluded as declarative. index.html, styles.css, and Dockerfile were manually checked: their markup, CSS rules and build declarations do not warrant imperative-code comment or function findings. JavaScript heuristic hits were inspected; an additional silent promise catch is listed below.
- **Known scope limits:** shared owner Codex credentials, concurrent workspace writer limitations, idle shutdown and dedicated OOM monitoring are already recorded limitations, not new regressions. No new design gate is imposed here.

1. [correctness] **P1** `agent/workspace_helper.py:131` Startup cleanup deletes every regular file matching `.upload-*.tmp`, including legitimate user uploads; a temporary-directory reproduction deleted `.upload-notes.tmp`. Fix: Distinguish platform-owned partial uploads from valid workspace files, and clean only partial uploads whose provenance is established.

2. [correctness] **P1** `backend/turns.py:536` Scheduled cancellation commits a terminal cancelled state before interrupting or closing the client, so failed shutdown leaves execution unaccounted for and subsequent cancellation skips it; injected interrupt and close failures produced a cancelled row and only one close attempt across two requests. Fix: Keep cancellation requested but nonterminal until execution has stopped, and make retries attempt shutdown again after a failed cancellation.

3. [correctness] **P1** `backend/turns.py:429` Chat Stop awaits interruption without a deadline and normal completion awaits client close without a deadline at line 398, both while holding the turn lock, allowing a stalled SDK to wedge Stop or the agent queue indefinitely. Fix: Apply the configured deadlines to both awaits and guarantee lock release plus an explicit failure state when shutdown stalls.

4. [correctness] **P1** `backend/turns.py:438` A chat client close failure stops the whole agent container, killing an independent scheduled run that shares that container. Fix: Terminate the specific chat app-server process, or explicitly reconcile and report every run affected by a necessary container stop.

5. [correctness] **P2** `backend/static/app.js:420` Finishing any turn hides the shared Stop button and reloads messages without subscribing to the next active or queued turn; a Node reproduction returned a second active turn but retained only the closed first stream and a hidden Stop button. Fix: Reconcile active and queued turns after each final event, and let only the currently tracked turn control Stop and live activity.

6. [correctness] **P2** `backend/static/app.js:394` Chat EventSource instances have no screen lifecycle cleanup, so navigating back and reopening chat leaves the previous streams alive and creates duplicate subscribers. Fix: Own streams at the chat-screen level and close them when the screen is replaced or the user logs out.

7. [correctness] **P2** `backend/events.py:38` EventHub never removes turn states, so its 1000-event bound applies per turn while total retained memory grows for the entire server lifetime; publishing 100 finalized turns left all 100 states retained. Fix: Evict finished inactive states under a bounded retention policy and use durable snapshots when an evicted turn reconnects.

8. [correctness] **P2** `backend/auth.py:224` Argon2 hashing and verification execute synchronously in async routes, and login even holds a SQLite write transaction during verification, blocking all requests and live activity on the single event loop. Fix: Move password work to a bounded worker thread and keep it outside the short database write transaction.

9. [correctness] **P2** `backend/scheduler.py:48` Cron catch-up enumerates and writes every old minute in one synchronous transaction called directly from the async scheduler, so a long outage with a frequent job freezes requests while holding the database writer lock. Fix: Process missed occurrences in bounded batches off the event loop while preserving durable progress and the specified per-occurrence history.

10. [correctness] **P2** `backend/auth.py:56` A cookie with a valid-length session id and a non-ASCII signature raises uncaught TypeError in compare_digest instead of being rejected; the direct parser reproduction used a signature of `é`. Fix: Validate the signature as canonical ASCII base64url before comparison and return an unauthenticated result for malformed cookies.

11. [correctness] **P2** `backend/static/app.js:510` File preview requests have no generation guard, so a slow response for file A can overwrite the preview and status after the user opens file B. Fix: Track the current preview request and discard or abort stale responses, including responses from a directory the user has left.

12. [correctness][enforced] **P2** `backend/static/app.js:424` The empty promise catch silently discards failures restoring chat history after completion, leaving stale messages without an error; the scan misses this JavaScript spelling of a silent catch. Fix: Surface the failure in the chat status and provide a history refresh retry.

13. [readability] **P2** `tests/test_jobs.py:17` The committed suite covers jobs contracts but contains no repeatable regression coverage for chat streaming, failed SDK shutdown, workspace cleanup, or attachments, and four of its 15 reported tests are inherited repetitions. Fix: Check in targeted tests for the confirmed failure paths and make shared fixtures independent of test inheritance so the suite count reflects distinct contracts.

14. [readability][enforced] **P3** `agent/workspace_helper.py:10` The logic span through line 174 has 143 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

15. [readability][enforced] **P3** `agent/workspace_helper.py:176` The logic span through line 201 has 26 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

16. [readability][enforced] **P3** `agent/workspace_helper.py:203` The logic span through line 217 has 13 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

17. [readability][enforced] **P3** `backend/agents.py:25` The logic span through line 146 has 103 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

18. [readability][enforced] **P3** `backend/auth.py:22` The logic span through line 253 has 192 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

19. [readability][enforced] **P3** `backend/chat.py:29` The logic span through line 189 has 137 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

20. [readability][enforced] **P3** `backend/codex.py:9` The logic span through line 57 has 35 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

21. [readability][enforced] **P3** `backend/codex.py:59` The logic span through line 92 has 27 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

22. [readability][enforced] **P3** `backend/containers.py:17` The logic span through line 133 has 80 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

23. [readability][enforced] **P3** `backend/containers.py:135` The logic span through line 152 has 15 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

24. [readability][enforced] **P3** `backend/containers.py:154` The logic span through line 171 has 14 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

25. [readability][enforced] **P3** `backend/containers.py:173` The logic span through line 200 has 25 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

26. [readability][enforced] **P3** `backend/containers.py:202` The logic span through line 222 has 18 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

27. [readability][enforced] **P3** `backend/containers.py:224` The logic span through line 344 has 98 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

28. [readability][enforced] **P3** `backend/containers.py:358` The logic span through line 373 has 13 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

29. [readability][enforced] **P3** `backend/containers.py:375` The logic span through line 434 has 46 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

30. [readability][enforced] **P3** `backend/database.py:9` The logic span through line 50 has 33 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

31. [readability][enforced] **P3** `backend/errors.py:4` The logic span through line 36 has 29 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

32. [readability][enforced] **P3** `backend/events.py:10` The logic span through line 98 has 67 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

33. [readability][enforced] **P3** `backend/jobs.py:23` The logic span through line 112 has 73 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

34. [readability][enforced] **P3** `backend/jobs.py:114` The logic span through line 212 has 79 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

35. [readability][enforced] **P3** `backend/main.py:29` The logic span through line 44 has 13 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

36. [readability][enforced] **P3** `backend/main.py:47` The logic span through line 136 has 73 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

37. [readability][enforced] **P3** `backend/main.py:138` The logic span through line 177 has 32 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

38. [readability][enforced] **P3** `backend/mcp.py:38` The logic span through line 65 has 19 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

39. [readability][enforced] **P3** `backend/mcp.py:67` The logic span through line 139 has 69 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

40. [readability][enforced] **P3** `backend/ownership.py:11` The logic span through line 23 has 13 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

41. [readability][enforced] **P3** `backend/scheduler.py:21` The logic span through line 46 has 23 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

42. [readability][enforced] **P3** `backend/scheduler.py:48` The logic span through line 64 has 15 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

43. [readability][enforced] **P3** `backend/scheduler.py:66` The logic span through line 96 has 27 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

44. [readability][enforced] **P3** `backend/scheduler.py:98` The logic span through line 143 has 40 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

45. [readability][enforced] **P3** `backend/settings.py:8` The logic span through line 99 has 57 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

46. [readability][enforced] **P3** `backend/static/app.js:1` The logic span through line 319 has 258 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

47. [readability][enforced] **P3** `backend/static/app.js:321` The logic span through line 356 has 29 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

48. [readability][enforced] **P3** `backend/static/app.js:358` The logic span through line 660 has 249 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

49. [readability][enforced] **P3** `backend/turns.py:25` The logic span through line 296 has 219 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

50. [readability][enforced] **P3** `backend/turns.py:300` The logic span through line 486 has 164 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

51. [readability][enforced] **P3** `backend/turns.py:493` The logic span through line 542 has 44 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

52. [readability][enforced] **P3** `backend/turns.py:544` The logic span through line 584 has 38 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

53. [readability][enforced] **P3** `backend/turns.py:586` The logic span through line 610 has 25 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

54. [readability][enforced] **P3** `backend/turns.py:612` The logic span through line 638 has 27 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

55. [readability][enforced] **P3** `backend/workspace.py:19` The logic span through line 64 has 39 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

56. [readability][enforced] **P3** `backend/workspace.py:66` The logic span through line 124 has 53 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

57. [readability][enforced] **P3** `backend/workspace.py:126` The logic span through line 175 has 42 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

58. [readability][enforced] **P3** `tests/test_jobs.py:17` The logic span through line 122 has 93 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

59. [readability][enforced] **P3** `tests/test_jobs.py:124` The logic span through line 185 has 56 code lines with no comment, obscuring the reasons for its state transitions and IO policy. Fix: Add short rationale comments at the meaningful logic boundaries; do not annotate declarations or restate each statement.

60. [readability][enforced] **P3** `agent/workspace_helper.py:140` main() body is 73 lines (limit 50); the function combines multiple stages behind one entry point. Fix: Extract named stages with clear inputs and outputs so lifecycle and error paths can be reviewed separately.

61. [readability][enforced] **P3** `backend/agents.py:58` create_agent_route() body is 85 lines (limit 50); the function combines multiple stages behind one entry point. Fix: Extract named stages with clear inputs and outputs so lifecycle and error paths can be reviewed separately.

62. [readability][enforced] **P3** `backend/chat.py:50` get_chat_snapshot() body is 66 lines (limit 50); the function combines multiple stages behind one entry point. Fix: Extract named stages with clear inputs and outputs so lifecycle and error paths can be reviewed separately.

63. [readability][enforced] **P3** `backend/main.py:99` create_app() body is 66 lines (limit 50); the function combines multiple stages behind one entry point. Fix: Extract named stages with clear inputs and outputs so lifecycle and error paths can be reviewed separately.

64. [readability][enforced] **P3** `backend/static/app.js:283` addChatAttachments() body is about 65 lines (limit 50); the function combines multiple stages behind one entry point. Fix: Extract named stages with clear inputs and outputs so lifecycle and error paths can be reviewed separately.

65. [readability][enforced] **P3** `backend/static/app.js:457` showWorkspace() body is about 95 lines (limit 50); the function combines multiple stages behind one entry point. Fix: Extract named stages with clear inputs and outputs so lifecycle and error paths can be reviewed separately.

66. [readability][enforced] **P3** `backend/static/app.js:560` showJobs() body is about 101 lines (limit 50); the function combines multiple stages behind one entry point. Fix: Extract named stages with clear inputs and outputs so lifecycle and error paths can be reviewed separately.

67. [readability][enforced] **P3** `backend/turns.py:253` run_chat_turn() body is 142 lines (limit 50); the function combines multiple stages behind one entry point. Fix: Extract named stages with clear inputs and outputs so lifecycle and error paths can be reviewed separately.

68. [readability][enforced] **P3** `backend/turns.py:403` stop_chat_turn() body is 61 lines (limit 50); the function combines multiple stages behind one entry point. Fix: Extract named stages with clear inputs and outputs so lifecycle and error paths can be reviewed separately.

69. [readability][enforced] **P3** `backend/turns.py:547` run_scheduled_turn() body is 90 lines (limit 50); the function combines multiple stages behind one entry point. Fix: Extract named stages with clear inputs and outputs so lifecycle and error paths can be reviewed separately.

70. [nit][enforced] **P3** `agent/workspace_helper.py:164` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

71. [nit][enforced] **P3** `backend/codex.py:79` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

72. [nit][enforced] **P3** `backend/containers.py:52` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

73. [nit][enforced] **P3** `backend/containers.py:93` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

74. [nit][enforced] **P3** `backend/containers.py:107` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

75. [nit][enforced] **P3** `backend/containers.py:123` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

76. [nit][enforced] **P3** `backend/events.py:14` The identifier `data` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

77. [nit][enforced] **P3** `backend/events.py:40` The identifier `data` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

78. [nit][enforced] **P3** `backend/events.py:97` The identifier `data` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

79. [nit][enforced] **P3** `backend/mcp.py:121` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

80. [nit][enforced] **P3** `backend/static/app.js:106` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

81. [nit][enforced] **P3** `backend/static/app.js:128` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

82. [nit][enforced] **P3** `backend/static/app.js:367` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

83. [nit][enforced] **P3** `backend/static/app.js:409` The identifier `data` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

84. [nit][enforced] **P3** `backend/static/app.js:430` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

85. [nit][enforced] **P3** `backend/static/app.js:439` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

86. [nit][enforced] **P3** `backend/static/app.js:484` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

87. [nit][enforced] **P3** `backend/turns.py:178` The identifier `data` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

88. [nit][enforced] **P3** `backend/turns.py:496` The identifier `process` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

89. [nit][enforced] **P3** `backend/workspace.py:50` The identifier `process` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

90. [nit][enforced] **P3** `backend/workspace.py:74` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

91. [nit][enforced] **P3** `backend/workspace.py:90` The identifier `process` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

92. [nit][enforced] **P3** `backend/workspace.py:104` The identifier `process` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

93. [nit][enforced] **P3** `backend/workspace.py:104` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

94. [nit][enforced] **P3** `backend/workspace.py:137` The identifier `process` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

95. [nit][enforced] **P3** `backend/workspace.py:137` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

96. [nit][enforced] **P3** `backend/workspace.py:144` The identifier `process` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

97. [nit][enforced] **P3** `backend/workspace.py:144` The identifier `result` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

98. [nit][enforced] **P3** `tests/test_jobs.py:19` The identifier `temp` does not name the domain value it carries. Fix: Rename it for the concrete payload, subprocess, response, or temporary resource in this scope.

### Pass 1 disposition: 2026-11-08

Awaiting the user's review. No findings have been fixed or rejected; no implementation files were changed. Correctness findings must be resolved or explicitly accepted before this pass can be considered complete.


### User-directed fixes: 2026-11-08

Fixed findings 1–7: marked-partial cleanup; truthful, retryable job cancellation; bounded Stop/client/prompt/history waits; per-client process shutdown instead of container termination; queued-chat tracking; screen stream disposal; and finished event-buffer eviction with terminal snapshot reconnects. Finding 12's empty promise catch was removed as part of queued-chat reconciliation. Added targeted regression coverage, partially addressing finding 13; this does not claim whole-platform coverage. Findings 8–11 and the readability/naming list were left outside this requested pass. No unaddressed finding is marked accepted or rejected.

Validation: 31 host unittest executions passed (two Linux-only workspace tests skipped on macOS and passed separately in the rebuilt agent image); the browser wrapper includes two Node controller cases. Real Docker checks initialized two independent Codex app-server clients and confirmed that the second still accepted thread/start after the first shut down. Each requested fix was committed separately. A full adversarial re-review has not been run.
