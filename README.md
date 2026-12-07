# Club Hub

Private event planning for one college club board. Run locally with Python 3.11 or later.

```sh
python -m pip install -e '.[test]'
export SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
read -rs 'CLUB_JOIN_CODE?Initial club join code: '
export CLUB_JOIN_CODE
python -m uvicorn backend.main:app
```

Visit http://127.0.0.1:8000. The first signup is core board. The initial join code is required only on a fresh database. Keep credentials out of git. The default database is `runtime/club-hub.sqlite3`. Use `DATABASE_PATH` to choose a separate database. The default club timezone is `America/Detroit`.

Run HTTP tests with `python -m pytest tests/ -m "not browser"`. To verify Toolkit using fake event text, set `UMGPT_TOOLKIT_API_KEY` in the environment and run `python -m scripts.check_toolkit`. Configure the verified base URL and model only after a successful probe. Club Hub works without Toolkit configuration.

The must-ship showcase runs on one laptop. Attendance, photos, and remote deployment are deferred.

## Synthetic demo

Use a separate database. With the local settings above still exported, run:

```sh
export DATABASE_PATH=runtime/club-hub-demo.sqlite3
read -rs 'CLUB_DEMO_PASSWORD?Password for the synthetic demo accounts: '
export CLUB_DEMO_PASSWORD
python -m scripts.seed_demo
unset CLUB_DEMO_PASSWORD
python -m uvicorn backend.main:app
```

Sign in as `morgan@example.test` (core board) or `riley@example.test` (e-board) using the password entered when seeding first succeeded. Use Riley's My Tasks to see waiting, ready, and completed examples. Fresh fixtures appear in the current month and include a cancelled event and an All set event. Reruns preserve saved changes and existing passwords. Create real board accounts only in a separate Club Hub database.

See the [five showcase notes](docs/showcase-notes.md) for the demo walkthrough and current limitations.

## Board meetings

Everyone on the board can open Meetings or find meetings on the Calendar. To
enable meeting management on an existing club database, set
`CLUB_PRESIDENT_EMAIL` to the email of an existing core board account and
restart. This selects the first president once. Later transfers happen in
Meetings. The synthetic demo already designates Morgan.

To alternate core and full board meetings, create two biweekly schedules whose
first Sundays are one week apart. Use a meeting's details to reschedule,
cancel, or restore that occurrence.
