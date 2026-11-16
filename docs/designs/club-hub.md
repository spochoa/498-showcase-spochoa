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
- **Keep the full agent platform for AI.** Rejected because text drafts need one model call; agents, containers, shell access, and jobs add work without helping this workflow.
- **Deploy online before the showcase.** Deferred because the estimated 1–2 working days for deployment compete with completing the required workflow. Separate-device access remains a future goal.
- **Require attendance and photos for the showcase.** Rejected because roughly two weeks remain. Attendance is included if time allows; photos are cut first.
- **Carry forward credit tracking.** Rejected by the student as out of scope; attendance records and counts remain the intended attendance feature.
- **Replace Google Forms or let AI schedule and publish posts.** Rejected because Forms remains the collection tool, code computes dates, and the board reviews drafts and posts manually.

## 4. Detailed Implementation

Pending alternatives review.
