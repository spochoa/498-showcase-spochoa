# Club Hub specification

Status: product specification from the November 15, 2026 board workflow discussion. The [Club Hub design](designs/club-hub.md) includes the Goldfish revisions and awaits student review. Implementation has not started.

## Problem and scope

Club Hub is a private website for one college club's board. Today event information lives in a spreadsheet separate from the calendar, and marketing texts directors to find missing details. Posting dates are calculated by hand. Attendance stays in Google Forms and photos stay on individual phones.

The first priority is a single event record shared by the calendar, pre-event checklist, and marketing tasks. Secondary priorities are attendance tracking across events and an event photo gallery.

The existing hackathon platform is historical context. Reuse only its accounts, sessions, and backend structure, after inspecting their implementation during technical design. Its agent features, requirements, deadlines, and previous design approval do not apply to Club Hub.

## Access and permissions

- All logged-in users are board members and can see all club information. Attendees are attendance records, not login accounts. There are no public pages or member accounts.
- Sign-up requires the club join code. It is first set by `CLUB_JOIN_CODE`; core board can change it afterward. The first account created becomes core board.
- Directors and e-board mean the same role. Both e-board and core board can create and edit events, use checklists and AI drafts, upload attendance, add photos, and view attendance.
- Only core board can change the join code, remove accounts, promote someone to core board, and delete events or photos.
- Every route enforces authentication and the relevant role permissions on the server, including file access.

## Events and calendar

The calendar and event details use the same event record. An event can be saved with incomplete information so marketing can see it before it is ready. At minimum it needs a name and event date to appear meaningfully on the calendar; missing remaining details do not block saving.

The event form includes:

| Field | Readiness rule |
| --- | --- |
| Director in charge | Required board account |
| Event name | Required |
| Event date and time | Both required |
| Event type | Required |
| Location or Zoom link | One is required |
| Event description | Required, with guidance to write 3–5 sentences |
| Attendance Google Form link | Required; available for inclusion in flyer/sign-in materials |
| Food | Assign a board member or choose No food |
| Guest speaker | Details or an explicit Not applicable choice required |
| Event agenda | Link or an explicit Not applicable choice required |
| Assigned marketing member | Required for readiness; incomplete events may remain unassigned |

Other requested flyer links can be stored with the event. The spreadsheet's separate entry Date is represented by the record's creation date. Newsletter and GroupMe posting dates are omitted.

All event details above must be supplied before the event is ready to make. A manually written caption and AI outputs are optional creative content, not readiness requirements; generated drafts must not block handoff.

The calendar shows information completeness independently of marketing completion: Empty, Partly filled, or Complete. Empty means no readiness details beyond the minimum name and date; Partly filled means some required details remain missing; Complete means all readiness details are supplied. These statuses describe the information, not whether marketing has posted. Opening an event shows exactly which fields are missing.

**All set** means every readiness requirement is satisfied and the flyer and Instagram post are done. Stories remain separate. Each event shows progress across seven grouped detail steps and two marketing steps. The month board shows Needs info, Ready to make, In marketing (one marketing step done), and All set, with friendly gap messages and reduced-motion-aware confetti on completion.

Either board role can cancel with confirmation and an optional reason, or restore an event. Cancelled events remain visible and greyed out on the calendar and board and are excluded from needs-info counts. The assigned marketer sees them under Cancelled for seven days with “Take down the post if it’s already up.” A current-version repeat leaves the status and reason as saved. Deletion remains core-only.

## Board meetings

The Meetings page shows upcoming board meetings. The shared calendar shows the same meetings alongside events. A core-board meeting and a full-board meeting can each repeat every two weeks, starting one Sunday apart. Meetings have a title, local date and time, and optional room or meeting link.

All board members can see meetings. One existing core board account is designated president. Only the president can create or change schedules, reschedule individual meetings, cancel or restore meetings, or transfer the designation to another core board account.

A rescheduled meeting appears once, at its new time, with a Rescheduled label and its original date and time. A cancelled meeting stays visible with a grey Cancelled label. Moving or cancelling one occurrence leaves the rest of the schedule in place. The calendar and Meetings page provide in-app reminders through their upcoming lists.

## Marketing handoff and My Tasks

Assigning a marketing member immediately puts the event in that person's My Tasks, even when information is missing. No separate director submission or approval is needed.

- Incomplete events show Waiting on info, the exact missing fields (for example, location and speaker), and the director's name.
- Events with all required information show Ready to make and sort ahead of tasks waiting on information.
- Readiness is derived from current event details. Filling missing fields automatically clears the waiting badge; removing required information makes it return.
- The Complete button means marketing has finished the flyer and posted it on Instagram. It does not mean merely that the director finished entering information.
- Completed work shows Complete even when event details are missing. Missing fields remain visible, and the calendar still shows information completeness independently. My Tasks sorts Ready to make first, Waiting on info second, and Complete last. Instagram stories remain separately trackable.
- There are no handoff notifications. Marketing uses the page for visibility and coordinates with directors directly.

## Checklist dates

Plain code computes these suggested deadlines from the event date:

| Item | Suggested deadline |
| --- | --- |
| Flyer | Seven days before |
| Instagram post | Five days before |
| Instagram story | Day before |
| Instagram story | Event day |

Track completion of the flyer, post, and individual stories. An overdue unfinished item shows the requested Late: post now flag. Completion removes its overdue flag.

Dates are guidance, not enforced posting times. Every suggested deadline is always computed from the current event date, including for completed items. Date changes preserve completion timestamps and never reopen completed work; historical suggested dates are not retained. There is no approval, notification, or rescheduling workflow; the board coordinates changes by phone. AI never calculates or changes deadlines.

## AI drafts

Generate uses the event details to draft an Instagram caption, flyer notes, and, optionally, an agenda outline. Each draft supports Accept, Edit, and Redo independently. Redo accepts an optional instruction or note. Generate and Redo require confirmation before replacing any accepted or edited draft; confirmation applies to the versions shown, and stale versions require a fresh review. Successful replacement becomes a proposed draft; failure preserves prior text. Manual draft text can be created without generating first. Accepted or edited content is saved with the event.

Use one server-side U-M GPT Toolkit call preferring Luna (or another listed cheap model verified and recorded by the standalone Toolkit check) for captions and flyer notes (and the optional agenda draft), with the key in the server environment variable `UMGPT_TOOLKIT_API_KEY`. A missing key or failed call shows a plain Generate error, preserves existing content, and leaves the rest of the app working. Treat model output as untrusted text: escape it for display and allow it to fill only the requested draft fields. AI never posts, marks marketing work complete, or sets dates. The board reviews and uses the drafts manually.

## Attendance

Google Forms remains the collection tool. Board members upload an event's exported CSV and map its name and email columns. The event page shows attendees and a unique attendee count.

Email identifies an attendee across events; trim surrounding whitespace and compare emails without case differences. Duplicate emails within a file or already present for that event are skipped. A later upload adds newly seen attendees to that event; it never replaces the existing list or counts the same email twice for the same event. Invalid rows are reported with a reason rather than silently imported.

The board-only tracker contains one attendee row per email, one column per event, and attendance counts. Names are display information, not the deduplication key. People with the same name and different emails remain distinct.

There is no corrected-file replacement workflow in this version. Re-uploading a file cannot remove a mistaken attendance record; manual correction tools are deferred. This is a limitation of the agreed additive upload model.

## Photos

Each event has a gallery with thumbnails. Allow up to 20 photos total per event across all uploads, and 10 MB per photo. These limits were proposed during the workflow discussion and accepted by the student; 20 is not a per-upload allowance. Uploaded images receive random storage names and have GPS metadata stripped before serving. Original filenames do not become storage paths. Serve images and thumbnails only to logged-in board members.

Both roles can upload photos; only core board can delete them. Photos and attendance data must not be committed to git. Use fake data for demos.

## Removal and failures

Keep removal simple. Removing an account preserves event records and attendance history and clears its account assignments, including director or marketing assignments where applicable. Missing required assignments become visible through the normal completeness rules; there is no special reassignment workflow.

Deleting an event removes it from the calendar, tasks, gallery, and attendance tracker, including its contribution to attendance counts. Event deletion is core-board-only. Treat this as deletion of the event's associated records, not of attendee records or attendance at other events.

Failed generation or uploads preserve existing saved information and entered form details and show a short error with Retry. Failed operations do not mark work complete. A failed CSV import must not partially import attendance; repeated successful uploads remain safe through per-event email deduplication. Failed photo uploads do not leave visible broken gallery entries or consume a permanent upload slot.

## Acceptance examples

1. A director creates an event, assigns marketing, and leaves its location blank. The calendar shows incomplete information. My Tasks shows Waiting on info, location, and the director's name. Filling in the final missing field changes it to Ready to make without a notification.
2. An event without a speaker or agenda becomes ready when each is explicitly marked Not applicable and its other required details are filled in.
3. For an event on November 20, the flyer is due November 13, the Instagram post November 15, and stories November 19 and 20. Past unfinished deadlines show Late: post now; completed items do not.
4. Finishing event details does not activate marketing completion. Marketing uses Complete after the flyer is finished and the Instagram post is published manually.
5. Uploading a CSV twice records each email once for that event. A subsequent CSV containing an additional email adds only that attendee. The same email can attend another event.
6. A 21st photo or a photo exceeding 10 MB is rejected with a useful error. Logged-out requests cannot retrieve gallery files or thumbnails. E-board cannot delete a photo or event through either the interface or a direct request.
7. A failed generation preserves previous drafts and allows Retry. A failed upload leaves existing attendance or photos intact.

## Limitations

No password reset and no login rate limiting in this version. Drafts are not regenerated when event details change; their text/state stays as saved, and marketing reviews it manually. No automatic stale-draft badge is included.

Credit tracking is out of scope: no event points, weighted credits, category credit totals, or requirement tracking. Attendance records and counts remain in scope.

The showcase runs on one laptop. Online deployment for separate-device access is future work. With roughly two weeks remaining, the required showcase scope is login with join code and roles, event form and calendar, readiness and My Tasks, computed dates, and Generate with Accept/Edit/Redo. Attendance CSV import and tracker are included if time allows; the photo gallery is cut first. Design approval covers the must-ship scope only. Part 4 attendance/photos remain blocked until their detailed design is expanded and reviewed. Deferred feature requirements apply when those features are built.

## Boundaries and next step

Out of scope: public pages, member accounts, money handling, email sending, notifications, automatic social posting, AI scheduling, replacing Google Forms, newsletter and GroupMe scheduling, and elaborate removal or rescheduling workflows.

The whole-platform technical design must inspect the reusable accounts, sessions, and backend, define the implementation and validation plan, and record the accepted limitations above. That design is reviewed through Goldfish before implementation; approval of the historical hackathon design does not satisfy this step.

For the course showcase in the first week of December, prepare `docs/showcase-notes.md` with five notes: the problem, the build, AI use, decisions, and limitations.
