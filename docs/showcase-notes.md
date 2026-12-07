# Club Hub showcase notes

## Problem

Board members kept event details in a spreadsheet, dates in a calendar, and marketing follow-ups in texts. Marketing had to ask directors for missing information and count backward by hand to plan flyers, Instagram posts, and stories.

## Build

Club Hub runs locally on one laptop. Join-code signup gives the first account the core board role. Both board roles can create, edit, and schedule events. One event record feeds the calendar, the checklist, and the assigned marketing member’s My Tasks.

For the demo, sign in as Riley using the [synthetic demo setup](../README.md#run-the-fake-data-demo-locally). Open My Tasks, then open **Board game night** and add a room. Save and return to My Tasks to see it move from **Waiting on info** to **Ready to make**. Open its checklist and use **Complete** to mark the flyer and Instagram post done. The two stories are still separate.

## AI use

Generate requests a caption and flyer notes, with an optional agenda outline. Each draft supports Accept, Edit, and Redo. Generate and Redo ask before replacing accepted or edited text. Users copy and post manually. Checklist dates are calculated in code.

The Toolkit could list models with the available credentials, but the live text calls did not authorize generation. The demo shows the plain Generate error and Retry. Open **Portfolio workshop** to show a seeded caption and try editing it. Successful generation and replacement were checked with synthetic responses.

## Decisions

Assignment adds work to My Tasks immediately, even while details are missing. **Complete** means the flyer is finished and the Instagram post is published. It takes precedence in My Tasks while missing event details remain visible. Changing the event date moves the suggested deadlines and preserves any completed checklist items.

## Limitations

Saved drafts stay as written when event details change. Marketing has to review them against the current event before use. Live generation still needs a successful Toolkit probe. The demo uses synthetic data and local access only. Attendance CSV import, photos, and remote deployment are deferred. Password reset and login rate limiting are outside this version.

The draft panel can still repaint out of order when a manual draft save overlaps Generate or Accept. Expired sessions remain in SQLite until their account is removed. The migration SQL and the schema snapshot are maintained separately and can drift. Review findings about missing rationale comments and generic variable names were deferred.
