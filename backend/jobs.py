"""Browser jobs and shared services; every lookup is scoped to its owning agent."""
from __future__ import annotations

import json
import re
import uuid
from contextlib import closing
from datetime import datetime, timezone

from croniter import croniter
from fastapi import APIRouter, HTTPException, Request

from backend.auth import json_object, require_same_origin, require_user
from backend.database import connect, transaction, utc_timestamp
from backend.ownership import require_owned_agent

router = APIRouter(prefix='/api/agents/{agent_id}/jobs')
UTC = timezone.utc


def iso_utc(value: datetime) -> str:
    # Fixed-width UTC timestamps sort chronologically in SQLite, including fractions.
    return value.astimezone(UTC).isoformat(timespec='microseconds').replace('+00:00', 'Z')


def parse_utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(UTC)


def validate_schedule(schedule, now=None) -> tuple[str, str | None, str | None, str]:
    now = now or datetime.now(UTC)
    try:
        if not isinstance(schedule, dict):
            raise ValueError('Schedule must be an object')
        if schedule.get('type') == 'once' and set(schedule) == {'type', 'run_at'}:
            value = schedule['run_at']
            if not isinstance(value, str) or not re.fullmatch(
                r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)', value
            ):
                raise ValueError('Expected an RFC3339 UTC time')
            due = iso_utc(parse_utc(value))
            return 'once', due, None, due
        if schedule.get('type') == 'cron' and set(schedule) == {'type', 'expression'}:
            expression = schedule['expression']
            if not isinstance(expression, str) or len(expression.split()) != 5:
                raise ValueError('Expected five cron fields')
            due = croniter(expression, now).get_next(datetime)
            return 'cron', None, expression, iso_utc(due)
        raise ValueError('Invalid schedule fields')
    except (ValueError, TypeError, OverflowError, KeyError) as exc:
        raise HTTPException(400, 'Invalid schedule.') from exc


def serialize_job(row):
    schedule = ({'type': 'once', 'run_at': row['run_at']} if row['schedule_type'] == 'once'
                else {'type': 'cron', 'expression': row['cron_expression']})
    return dict(id=row['id'], creator=row['creator'], prompt=row['prompt'], schedule=schedule,
                status=row['status'], next_run_at=row['next_run_at'],
                cancellation_pending=bool(row['cancellation_pending']) if 'cancellation_pending' in row.keys() else False)


def get_job_for_agent(settings, agent_id, job_id):
    with closing(connect(settings.database_path)) as db:
        row = db.execute('SELECT * FROM jobs WHERE agent_id = ? AND id = ?', (agent_id, job_id)).fetchone()
    if row is None:
        raise HTTPException(404, 'Not found.')
    return row


def list_jobs(settings, agent_id):
    with closing(connect(settings.database_path)) as db:
        rows = db.execute("SELECT j.*, EXISTS(SELECT 1 FROM job_runs r WHERE r.job_id = j.id AND r.cancel_requested = 1 AND r.status IN ('starting', 'running')) AS cancellation_pending FROM jobs j WHERE j.agent_id = ? ORDER BY j.created_at, j.id", (agent_id,)).fetchall()
    return [serialize_job(row) for row in rows]


def create_job(settings, agent_id, creator, creator_id, prompt, schedule):
    if not isinstance(prompt, str) or not prompt.strip():
        raise HTTPException(400, 'Enter a job prompt.')
    try:
        size = len(prompt.encode('utf-8'))
    except UnicodeError as exc:
        raise HTTPException(400, 'Enter a valid job prompt.') from exc
    if size > settings.max_prompt_bytes:
        raise HTTPException(413, 'Request is too large.')
    kind, run_at, expression, next_due = validate_schedule(schedule)
    job_id = str(uuid.uuid4())
    with transaction(settings.database_path) as db:
        db.execute(
            'INSERT INTO jobs (id, agent_id, creator, creator_id, prompt, schedule_type, '
            'run_at, cron_expression, next_run_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (job_id, agent_id, creator, creator_id, prompt, kind, run_at, expression, next_due, utc_timestamp()),
        )
    return serialize_job(get_job_for_agent(settings, agent_id, job_id))


def list_job_runs(settings, agent_id, job_id):
    get_job_for_agent(settings, agent_id, job_id)
    with closing(connect(settings.database_path)) as db:
        rows = db.execute('SELECT * FROM job_runs WHERE agent_id = ? AND job_id = ? ORDER BY due_at DESC, id',
                          (agent_id, job_id)).fetchall()
    runs = []
    for row in rows:
        run = dict(row)
        run['changed_files'] = json.loads(run['changed_files'])
        for flag in ('late', 'catch_up', 'cancel_requested', 'changed_files_incomplete'):
            run[flag] = bool(run[flag])
        runs.append(run)
    return runs


async def cancel_job(app, agent_id, job_id):
    settings = app.state.settings
    get_job_for_agent(settings, agent_id, job_id)
    # Disable future claims and flag all outstanding runs in the same transaction.
    with transaction(settings.database_path) as db:
        db.execute("UPDATE jobs SET status = 'cancelled', next_run_at = NULL WHERE agent_id = ? AND id = ? AND status = 'active'",
                   (agent_id, job_id))
        db.execute("UPDATE job_runs SET cancel_requested = 1 WHERE agent_id = ? AND job_id = ? AND status IN ('queued', 'starting', 'running')",
                   (agent_id, job_id))
        db.execute("UPDATE job_runs SET status = 'cancelled', finished_at = ?, summary_message = 'Cancelled by user.' "
                   "WHERE agent_id = ? AND job_id = ? AND status = 'queued'", (utc_timestamp(), agent_id, job_id))
    from backend.turns import cancel_scheduled_turn
    with closing(connect(settings.database_path)) as db:
        active = db.execute("SELECT id FROM job_runs WHERE agent_id = ? AND job_id = ? AND status IN ('starting', 'running')", (agent_id, job_id)).fetchall()
    for run in active:
        await cancel_scheduled_turn(app, agent_id, run['id'])
    return {'job_id': job_id, 'status': get_job_for_agent(settings, agent_id, job_id)['status']}


def owned_agent(request, agent_id):
    user = require_user(request)
    require_owned_agent(request.app.state.settings, user['id'], agent_id)
    return user


@router.get('')
async def list_jobs_route(request: Request, agent_id: str):
    owned_agent(request, agent_id)
    return {'jobs': list_jobs(request.app.state.settings, agent_id)}


@router.post('', status_code=201)
async def create_job_route(request: Request, agent_id: str):
    user = owned_agent(request, agent_id)
    require_same_origin(request)
    body = await json_object(request)
    if set(body) != {'prompt', 'schedule'}:
        raise HTTPException(400, 'Invalid request data.')
    return {'job': create_job(request.app.state.settings, agent_id, 'user', user['id'], body['prompt'], body['schedule'])}


@router.get('/{job_id}/runs')
async def list_job_runs_route(request: Request, agent_id: str, job_id: str):
    owned_agent(request, agent_id)
    return {'runs': list_job_runs(request.app.state.settings, agent_id, job_id)}


@router.post('/{job_id}/cancel')
async def cancel_job_route(request: Request, agent_id: str, job_id: str):
    owned_agent(request, agent_id)
    require_same_origin(request)
    return await cancel_job(request.app, agent_id, job_id)


async def get_run_conversation(app, agent_id, job_id, run_id):
    from backend.codex import messages_from_thread, read_scheduled_thread
    from backend.containers import ensure_agent_container
    from backend.turns import read_active_scheduled_thread
    settings = app.state.settings
    get_job_for_agent(settings, agent_id, job_id)
    with closing(connect(settings.database_path)) as db:
        run = db.execute('SELECT * FROM job_runs WHERE agent_id = ? AND job_id = ? AND id = ?', (agent_id, job_id, run_id)).fetchone()
        agent = db.execute('SELECT * FROM agents WHERE id = ?', (agent_id,)).fetchone()
    if run is None:
        raise HTTPException(404, 'Not found.')
    if not run['thread_id']:
        raise HTTPException(503, 'The saved conversation could not be loaded.')
    try:
        response = await read_active_scheduled_thread(settings, agent_id, run_id)
        if response is None:
            if run['status'] in ('starting', 'running'):
                raise HTTPException(503, 'The saved conversation could not be loaded.')
            await ensure_agent_container(agent_id, agent['workspace_volume'], agent['codex_home_volume'], settings)
            response = await read_scheduled_thread(agent_id, agent['model'], run['thread_id'])
        return {'thread_id': run['thread_id'], 'messages': messages_from_thread(response)}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, 'The saved conversation could not be loaded.') from exc


@router.get('/{job_id}/runs/{run_id}/thread')
async def open_job_run_route(request: Request, agent_id: str, job_id: str, run_id: str):
    owned_agent(request, agent_id)
    return await get_run_conversation(request.app, agent_id, job_id, run_id)


def create_agent_job(prompt, schedule):
    from backend.mcp import current_agent_context
    context = current_agent_context.get()
    return create_job(context.app.state.settings, context.agent_id, 'agent', context.agent_id, prompt, schedule)


def list_agent_jobs():
    from backend.mcp import current_agent_context
    context = current_agent_context.get()
    return list_jobs(context.app.state.settings, context.agent_id)


async def cancel_agent_job(job_id):
    from backend.mcp import current_agent_context
    context = current_agent_context.get()
    return await cancel_job(context.app, context.agent_id, job_id)
