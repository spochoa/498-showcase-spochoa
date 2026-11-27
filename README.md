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
