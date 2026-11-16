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
    S --> M[Model API: draft text only]
```

Each event is one shared record used by the calendar and My Tasks. The server derives missing-field badges and readiness from that record, and computes suggested checklist dates with ordinary date arithmetic. Marketing completion is stored separately from information readiness. CSV imports map names and emails into attendance records, with one entry per email per event; attendance totals come from those records. Credit tracking remains unresolved following the student's scope correction and is not included in this plan pending clarification.

Generate makes one server-side model request for the requested text drafts; Redo makes a new request for the selected draft. The API key lives in a server environment variable, never in browser code or git. Send event details and the optional revision note, not attendee lists or photos. The model has no tools, shell, or containers, and cannot change dates or post anything. Users Accept, Edit, or Redo drafts; failed requests preserve previous content and offer Retry.

SQLite and files live in a configurable private runtime directory outside the publicly served browser assets and outside git. Store photos and thumbnails under random names after checking the 20-photo/10-MB limits and stripping GPS metadata. Authenticated file routes check board access before serving either size; only core board can delete photos. CSV uploads use size-limited temporary files in that directory while the user maps columns and confirms import. Tie each temporary upload to its uploader's session, import attendance in one database transaction, then delete the CSV; also clean abandoned uploads after one hour. Keep attendee names and emails in SQLite, with no public downloads or upload folder. Both roles can view attendance through authenticated routes. Upload failures retain saved data and provide Retry.

**Showcase recommendation:** run the application locally on one laptop for the first-week-of-December demo, using fake attendance and photos. Keep database/file paths and secrets configurable so the same application can later run online for separate-device use. This local milestone does not yet deliver remote board access. Do not choose a hosting provider now. My planning estimate for later deployment is **1–2 working days** for a single server with persistent storage, HTTPS, secrets, backup/restore setup, and separate-device checks; allow more time if campus access or account setup delays it. That time would compete with finishing and testing the showcase workflow, so defer deployment until after the demo.

## 3. Alternatives

Pending technical-plan review.

## 4. Detailed Implementation

Pending alternatives review.
