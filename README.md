# Club Hub

Private event planning for one college club board.

> **Trying Club Hub for the showcase? Start with the fake-data demo below.** It runs on your laptop with synthetic accounts, events, and meetings. Use the demo database and keep real club information out of it.

## Synthetic demo

From the repository root, run these commands in Bash or Zsh. Use Python 3.11 or later.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
export DATABASE_PATH=runtime/club-hub-demo.sqlite3
export SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export CLUB_JOIN_CODE="$(python -c 'import secrets; print(secrets.token_urlsafe(16))')"
printf 'Choose a demo password (at least 12 characters): '
IFS= read -rs CLUB_DEMO_PASSWORD
printf '\n'
export CLUB_DEMO_PASSWORD
python -m scripts.seed_demo && unset CLUB_DEMO_PASSWORD && python -m uvicorn backend.main:app
```

Open [Club Hub on your laptop](http://127.0.0.1:8000). Sign in with the password you chose when you first seeded this database.

| Demo account | Try this |
| --- | --- |
| `morgan@example.test` | Explore the president's meeting controls, including reschedule, cancel, and restore. |
| `riley@example.test` | Open My Tasks to see waiting, ready, and completed examples. |

On a fresh demo, the calendar includes fake events and meetings. Try taking an event to **All set** to see the celebration. Rerunning the seed preserves edits and existing passwords. No Toolkit key is needed for the fake-data demo.

See the [five showcase notes](docs/showcase-notes.md) for a walkthrough and current limitations.

## Start with an empty local database

Use a separate database to try sign-up. In the same activated environment, set `DATABASE_PATH=runtime/club-hub.sqlite3` and use an initial `CLUB_JOIN_CODE` you control. Start with `python -m uvicorn backend.main:app`. The first signup is core board. The initial join code is required only on a fresh database. Keep credentials out of git. The default club timezone is `America/Detroit`.

## Tests and Toolkit

Install test dependencies with `python -m pip install -e '.[test]'`, then run `python -m pytest tests/ -m "not browser"`. To verify Toolkit using fake event text, set `UMGPT_TOOLKIT_API_KEY` in the environment and run `python -m scripts.check_toolkit`. Configure the verified base URL and model after a successful probe.

Attendance, photos, and remote deployment are deferred.

## Board meetings

Everyone on the board can open Meetings or find meetings on the Calendar. To
enable meeting management on an existing club database, set
`CLUB_PRESIDENT_EMAIL` to the email of an existing core board account and
restart. This selects the first president once. Later transfers happen in
Meetings. The synthetic demo already designates Morgan.

To alternate core and full board meetings, create two biweekly schedules whose
first Sundays are one week apart. Use a meeting's details to reschedule,
cancel, or restore that occurrence.
