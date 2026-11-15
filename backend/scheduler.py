"""Single-process scheduler with durable claims and one scheduled runner per agent."""
from __future__ import annotations

import asyncio
import logging
import uuid
from contextlib import closing
from datetime import datetime, timedelta

from croniter import croniter

from backend.containers import ContainerCapacityError, DockerOperationError, ensure_agent_container
from backend.database import connect, transaction, utc_timestamp
from backend.jobs import UTC, iso_utc, parse_utc

LOGGER = logging.getLogger('personal_assistant.scheduler')


def claim_run(db, job, due, *, status='queued', late=False, catch_up=False, count=1):
    # The unique due key plus advancing next_run_at in this transaction prevents replay.
    run_id = str(uuid.uuid4())
    db.execute(
        'INSERT INTO job_runs (id, job_id, agent_id, due_at, status, late, catch_up, '
        'coalesced_count, summary_message, finished_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(job_id, due_at) DO NOTHING',
        (run_id, job['id'], job['agent_id'], iso_utc(due), status, int(late), int(catch_up), count,
         'The scheduled run was missed.' if status == 'missed' else '',
         utc_timestamp() if status == 'missed' else None),
    )


def collect_due_runs(settings, now=None):
    now = now or datetime.now(UTC)
    cutoff = now - timedelta(seconds=settings.max_job_lateness_seconds)
    with transaction(settings.database_path) as db:
        jobs = db.execute("SELECT * FROM jobs WHERE status = 'active' AND next_run_at <= ? ORDER BY next_run_at, agent_id, id",
                          (iso_utc(now),)).fetchall()
        for job in jobs:
            due = parse_utc(job['next_run_at'])
            if job['schedule_type'] == 'once':
                missed = due < cutoff
                claim_run(db, job, due, status='missed' if missed else 'queued', late=due < now)
                db.execute('UPDATE jobs SET next_run_at = NULL, status = ? WHERE id = ?',
                           ('completed' if missed else 'active', job['id']))
                continue
            iterator = croniter(job['cron_expression'], due)
            eligible = []
            # Old occurrences are visible individually; recent misses are coalesced.
            while due <= now:
                if due < cutoff:
                    claim_run(db, job, due, status='missed', late=True)
                else:
                    eligible.append(due)
                due = iterator.get_next(datetime)
            if eligible:
                claim_run(db, job, eligible[-1], late=eligible[-1] < now,
                          catch_up=len(eligible) > 1, count=len(eligible))
            db.execute('UPDATE jobs SET next_run_at = ? WHERE id = ?', (iso_utc(due), job['id']))


def finalize_run(settings, agent_id, run_id, status, summary):
    with transaction(settings.database_path) as db:
        row = db.execute('SELECT * FROM job_runs WHERE agent_id = ? AND id = ?', (agent_id, run_id)).fetchone()
        if row is None:
            return
        # Cancellation requested before terminal commit wins; a saved terminal result is immutable.
        if row['status'] not in ('queued', 'starting', 'running'):
            return
        if row['cancel_requested']:
            status, summary = 'cancelled', 'Cancelled by user.'
        db.execute('UPDATE job_runs SET status = ?, summary_message = ?, finished_at = ? WHERE id = ?',
                   (status, summary, utc_timestamp(), run_id))
        db.execute("UPDATE jobs SET status = 'completed', next_run_at = NULL WHERE id = ? AND schedule_type = 'once' AND status = 'active'",
                   (row['job_id'],))


def recover_interrupted_runs(settings):
    with transaction(settings.database_path) as db:
        agents = [row[0] for row in db.execute("SELECT DISTINCT agent_id FROM job_runs WHERE status IN ('starting', 'running')")]
        db.execute("UPDATE job_runs SET status = 'failed', finished_at = ?, summary_message = 'Backend restarted mid-run.' WHERE status IN ('starting', 'running')", (utc_timestamp(),))
        db.execute("UPDATE jobs SET status = 'completed', next_run_at = NULL WHERE schedule_type = 'once' AND status = 'active' AND next_run_at IS NULL AND EXISTS (SELECT 1 FROM job_runs r WHERE r.job_id = jobs.id AND r.status = 'failed')")
        for agent_id in agents:
            db.execute('UPDATE agents SET restart_required = 1 WHERE id = ?', (agent_id,))
        return agents


async def dispatch_run(app, agent_id, run_id):
    settings = app.state.settings
    with closing(connect(settings.database_path)) as db:
        agent = db.execute('SELECT * FROM agents WHERE id = ?', (agent_id,)).fetchone()
        run = db.execute('SELECT * FROM job_runs WHERE agent_id = ? AND id = ?', (agent_id, run_id)).fetchone()
    if agent is None or run is None or run['status'] != 'queued':
        return
    if (datetime.now(UTC) - parse_utc(run['due_at'])).total_seconds() > settings.max_job_lateness_seconds:
        finalize_run(settings, agent_id, run_id, 'missed', 'The scheduled run was missed.')
        return
    with transaction(settings.database_path) as db:
        claimed = db.execute("UPDATE job_runs SET status = 'starting' WHERE id = ? AND agent_id = ? AND status = 'queued' AND cancel_requested = 0",
                             (run_id, agent_id)).rowcount
    if not claimed:
        return
    try:
        await ensure_agent_container(agent_id, agent['workspace_volume'], agent['codex_home_volume'], settings)
    except ContainerCapacityError:
        # Capacity waiting is not an execution attempt; keep the same queued run.
        with transaction(settings.database_path) as db:
            db.execute("UPDATE job_runs SET status = 'queued' WHERE id = ? AND status = 'starting' AND cancel_requested = 0", (run_id,))
            cancelled = db.execute('SELECT cancel_requested FROM job_runs WHERE id = ?', (run_id,)).fetchone()[0]
        if cancelled:
            finalize_run(settings, agent_id, run_id, 'cancelled', 'Cancelled by user.')
        return
    except DockerOperationError:
        LOGGER.exception('Scheduled container start failed')
        finalize_run(settings, agent_id, run_id, 'failed', 'The container could not start.')
        return
    from backend.turns import run_scheduled_turn
    await run_scheduled_turn(app, agent_id, run_id)


async def scheduler_loop(app):
    settings = app.state.settings
    while True:
        try:
            collect_due_runs(settings)
            with closing(connect(settings.database_path)) as db:
                queued = db.execute("SELECT r.id, r.agent_id FROM job_runs r WHERE r.status = 'queued' "
                                    "AND NOT EXISTS (SELECT 1 FROM job_runs a WHERE a.agent_id = r.agent_id AND a.status IN ('starting', 'running')) "
                                    "ORDER BY r.due_at, r.agent_id, r.job_id").fetchall()
            for row in queued:
                current = app.state.scheduled_tasks.get(row['agent_id'])
                if current is not None and not current.done():
                    continue
                if current is not None and not current.cancelled() and current.exception():
                    LOGGER.error('Scheduled dispatcher failed', exc_info=current.exception())
                app.state.scheduled_tasks[row['agent_id']] = asyncio.create_task(
                    dispatch_run(app, row['agent_id'], row['id']), name=f"job-run-{row['id']}")
        except Exception:
            LOGGER.exception('Scheduler poll failed; retrying on next poll')
        await asyncio.sleep(settings.scheduler_poll_seconds)


def start_scheduler(app):
    app.state.scheduled_tasks = {}
    app.state.scheduler_task = asyncio.create_task(scheduler_loop(app), name='scheduler')


async def stop_scheduler(app):
    app.state.scheduler_task.cancel()
    await asyncio.gather(app.state.scheduler_task, return_exceptions=True)
    # Runs interrupted by process shutdown remain nonterminal for startup reconciliation.
    tasks = list(app.state.scheduled_tasks.values())
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
