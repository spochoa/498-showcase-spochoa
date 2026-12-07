# Club Hub

Private event planning for one college club board.

> **Trying Club Hub for the showcase? Start with the fake-data demo below.** It runs on your laptop with synthetic accounts, events, and meetings. Use the demo database and keep real club information out of it.

## Run the fake-data demo locally

Open Bash or Zsh in the cloned Club Hub folder. Use Python 3.11 or later. If your system calls it `python3`, use `python3` for the first command.

1. Create a Python environment and install Club Hub.

   ```sh
   python -m venv .venv
   source .venv/bin/activate
   python -m pip install -e .
   ```

2. Create the demo database and start the app. When prompted, choose a demo password at least 12 characters long. The terminal hides what you type.

   ```sh
   export DATABASE_PATH=runtime/club-hub-demo.sqlite3
   export SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
   export CLUB_JOIN_CODE="$(python -c 'import secrets; print(secrets.token_urlsafe(16))')"
   printf 'Choose a demo password: '
   IFS= read -rs CLUB_DEMO_PASSWORD
   printf '\n'
   export CLUB_DEMO_PASSWORD
   python -m scripts.seed_demo && unset CLUB_DEMO_PASSWORD && python -m uvicorn backend.main:app
   ```

3. Open [http://127.0.0.1:8000](http://127.0.0.1:8000) and sign in with one of the demo emails below and the password you chose.

   | Demo account | Try this |
   | --- | --- |
   | `morgan@example.test` | Open Meetings to try the president's reschedule, cancel, and restore controls. |
   | `riley@example.test` | Open My Tasks to see waiting, ready, and completed examples. |

The demo needs no Toolkit key. Try taking an event to **All set** to see the celebration. Rerunning the seed keeps your changes and the password you set the first time. Press **Ctrl+C** in the terminal to stop the app. See the [five showcase notes](docs/showcase-notes.md) for a walkthrough.

## Start with an empty local database

Use this option to try account creation and add your own events. If the demo server is running, press **Ctrl+C** before starting. Open Bash or Zsh in the cloned Club Hub folder and use Python 3.11 or later.

1. Create a Python environment and install Club Hub. If you already installed the demo, run only the activation line.

   ```sh
   python -m venv .venv
   source .venv/bin/activate
   python -m pip install -e .
   ```

2. Choose the database and start the app. Enter a join code of 8–128 characters when prompted and remember it for signup.

   ```sh
   export DATABASE_PATH=runtime/club-hub.sqlite3
   export SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
   printf 'Choose your club join code: '
   IFS= read -rs CLUB_JOIN_CODE
   printf '\n'
   export CLUB_JOIN_CODE
   python -m uvicorn backend.main:app
   ```

3. Open [http://127.0.0.1:8000](http://127.0.0.1:8000), click **Create account**, and enter your name, email, a password at least 12 characters long, and the join code from step 2. The first account is **core board**.

To reopen your club later, use the same database path and sign in with the account you created. If the database file already exists, Club Hub opens its saved data. Choose a new filename to start fresh. The initial join code only takes effect when the database is first created. Keep credentials out of Git.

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
