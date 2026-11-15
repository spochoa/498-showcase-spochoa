"""Deterministic jobs contract tests; Docker/model smoke tests run separately."""
import asyncio
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from dataclasses import replace

from fastapi import HTTPException

from backend.database import initialize_database, transaction
from backend.jobs import create_job, get_job_for_agent, list_jobs, cancel_job, validate_schedule
from backend.settings import Settings


class JobsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.settings = replace(Settings.from_env(), database_path=Path(self.temp.name) / 'test.db')
        initialize_database(self.settings.database_path)
        with transaction(self.settings.database_path) as db:
            db.execute("INSERT INTO users VALUES ('user', 'test@example.com', 'unused', 'now')")
            for agent_id in ('a', 'b'):
                db.execute("INSERT INTO agents (id,user_id,name,model,workspace_volume,codex_home_volume,last_activity_at,created_at) VALUES (?, 'user', ?, 'gpt-6-luna', ?, ?, 0, 'now')",
                           (agent_id, agent_id, agent_id+'-workspace', agent_id+'-codex'))

    def job(self, schedule=None, agent='a'):
        return create_job(self.settings, agent, 'user', 'user', 'Do the work', schedule or {'type':'once','run_at':'2026-11-08T12:00:00Z'})

    def test_schedule_validation(self):
        for schedule in (None, {}, {'type':'once','run_at':'2026-11-08T12:00:00'},
                         {'type':'once','run_at':'2026-11-08T12:00:00-05:00'},
                         {'type':'cron','expression':'* * * * * *'},
                         {'type':'cron','expression':'0 0 31 2 *'},
                         {'type':'once','run_at':'2026-11-08T12:00:00Z','agent_id':'b'}):
            with self.subTest(schedule=schedule), self.assertRaises(HTTPException) as raised:
                validate_schedule(schedule)
            self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(validate_schedule({'type':'cron','expression':'0 9 * * 1-5'},datetime(2026,11,8,tzinfo=timezone.utc))[3], '2026-11-09T09:00:00.000000Z')

    def test_scoped_lookup_and_idempotent_cancel(self):
        job = self.job()
        self.assertEqual(len(list_jobs(self.settings,'a')),1)
        self.assertEqual(list_jobs(self.settings,'b'),[])
        with self.assertRaises(HTTPException) as raised:
            get_job_for_agent(self.settings,'b',job['id'])
        self.assertEqual(raised.exception.status_code,404)
        app=SimpleNamespace(state=SimpleNamespace(settings=self.settings))
        for _ in range(2):
            self.assertEqual(asyncio.run(cancel_job(app,'a',job['id']))['status'],'cancelled')
        self.assertIsNone(get_job_for_agent(self.settings,'a',job['id'])['next_run_at'])


class SchedulerTests(JobsTests):
    def setUp(self):
        super().setUp()
        self.now = datetime(2026, 11, 8, 13, 0, tzinfo=timezone.utc)

    def collect(self):
        from backend.scheduler import collect_due_runs
        collect_due_runs(self.settings, self.now)

    def runs(self, job):
        from backend.jobs import list_job_runs
        return list_job_runs(self.settings, 'a', job['id'])

    def test_once_claim_is_idempotent(self):
        job = self.job({'type': 'once', 'run_at': '2026-11-08T12:59:00Z'})
        self.collect(); self.collect()
        self.assertEqual(len(self.runs(job)), 1)
        self.assertEqual(self.runs(job)[0]['status'], 'queued')
        self.assertIsNone(get_job_for_agent(self.settings, 'a', job['id'])['next_run_at'])

    def test_old_once_is_missed(self):
        job = self.job({'type': 'once', 'run_at': '2026-11-08T06:59:59Z'})
        self.collect()
        self.assertEqual(self.runs(job)[0]['status'], 'missed')
        self.assertEqual(get_job_for_agent(self.settings, 'a', job['id'])['status'], 'completed')

    def test_recurring_misses_and_inclusive_catchup(self):
        job = self.job({'type': 'cron', 'expression': '0 * * * *'})
        with transaction(self.settings.database_path) as db:
            db.execute("UPDATE jobs SET next_run_at = '2026-11-08T06:00:00.000000Z' WHERE id = ?", (job['id'],))
        self.collect(); self.collect()
        runs = self.runs(job)
        self.assertEqual(len(runs), 2)
        self.assertEqual({r['status'] for r in runs}, {'missed', 'queued'})
        queued = next(r for r in runs if r['status'] == 'queued')
        self.assertEqual(queued['coalesced_count'], 7)
        self.assertTrue(queued['catch_up'])
        self.assertEqual(queued['due_at'], '2026-11-08T13:00:00.000000Z')
        self.assertEqual(get_job_for_agent(self.settings, 'a', job['id'])['next_run_at'], '2026-11-08T14:00:00.000000Z')

    def test_cancel_and_terminal_results_do_not_get_overwritten(self):
        from backend.scheduler import finalize_run
        job = self.job()
        self.collect()
        run = self.runs(job)[0]
        app = SimpleNamespace(state=SimpleNamespace(settings=self.settings))
        asyncio.run(cancel_job(app, 'a', job['id']))
        finalize_run(self.settings, 'a', run['id'], 'completed', 'Too late')
        self.assertEqual(self.runs(job)[0]['status'], 'cancelled')
        self.assertTrue(self.runs(job)[0]['cancel_requested'])

    def test_recovery_marks_active_runs_failed_without_reclaiming(self):
        from backend.scheduler import recover_interrupted_runs
        job = self.job()
        self.collect()
        with transaction(self.settings.database_path) as db:
            db.execute("UPDATE job_runs SET status = 'running' WHERE job_id = ?", (job['id'],))
        self.assertEqual(recover_interrupted_runs(self.settings), ['a'])
        self.collect()
        self.assertEqual(len(self.runs(job)), 1)
        self.assertEqual(self.runs(job)[0]['summary_message'], 'Backend restarted mid-run.')
        self.assertEqual(get_job_for_agent(self.settings, 'a', job['id'])['status'], 'completed')

    def test_capacity_leaves_run_queued(self):
        from unittest.mock import AsyncMock, patch
        from backend.containers import ContainerCapacityError
        from backend.scheduler import dispatch_run
        # Dispatch uses wall time, so create a run due at the current instant.
        job = self.job({'type': 'once', 'run_at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')})
        from backend.scheduler import collect_due_runs
        collect_due_runs(self.settings)
        run = self.runs(job)[0]
        app = SimpleNamespace(state=SimpleNamespace(settings=self.settings))
        with patch('backend.scheduler.ensure_agent_container', new=AsyncMock(side_effect=ContainerCapacityError)):
            asyncio.run(dispatch_run(app, 'a', run['id']))
        self.assertEqual(self.runs(job)[0]['status'], 'queued')


class MCPTests(JobsTests):
    def test_bearer_token_is_bound_to_agent(self):
        from backend.mcp import derive_agent_token, verify_agent_token
        token = derive_agent_token(self.settings, 'a')
        self.assertTrue(verify_agent_token(self.settings, 'a', token))
        for candidate in (None, '', token.upper(), 'bad', '0'*64):
            self.assertFalse(verify_agent_token(self.settings, 'a', candidate))
        self.assertFalse(verify_agent_token(self.settings, 'b', token))

    def test_tools_only_use_verified_context(self):
        from backend.mcp import AgentToolContext, current_agent_context, call_agent_tool
        app = SimpleNamespace(state=SimpleNamespace(settings=self.settings))
        foreign = self.job(agent='b')
        token = current_agent_context.set(AgentToolContext(app, 'a'))
        try:
            created = asyncio.run(call_agent_tool('create_job', {'prompt': 'Agent work', 'schedule': {'type':'once','run_at':'2026-11-08T12:00:00Z'}}))
            self.assertFalse(created['isError'])
            own = list_jobs(self.settings, 'a')
            self.assertEqual(own[0]['creator'], 'agent')
            self.assertEqual(get_job_for_agent(self.settings, 'a', own[0]['id'])['creator_id'], 'a')
            self.assertTrue(asyncio.run(call_agent_tool('list_jobs', {'agent_id':'b'}))['isError'])
            self.assertTrue(asyncio.run(call_agent_tool('cancel_job', {'job_id':foreign['id']}))['isError'])
            self.assertEqual(get_job_for_agent(self.settings, 'b', foreign['id'])['status'], 'active')
            self.assertFalse(asyncio.run(call_agent_tool('cancel_job', {'job_id':own[0]['id']}))['isError'])
        finally:
            current_agent_context.reset(token)
        with self.assertRaises(LookupError):
            current_agent_context.get()

    def test_generated_config_has_no_credentials_and_docker_inherits_token(self):
        import tomllib
        from backend.containers import write_agent_config, _container_args, _docker_environment, AGENT_LABEL
        from backend.mcp import derive_agent_token
        settings = replace(self.settings, agent_runtime_dir=Path(self.temp.name)/'agents', mcp_token_secret='private-placeholder-secret-longer-than-32-bytes')
        config = write_agent_config('a', settings)
        parsed = tomllib.loads(config.read_text())
        self.assertEqual(config.stat().st_mode & 0o777, 0o400)
        server = parsed['mcp_servers']['personal_assistant_jobs']
        self.assertEqual(server['bearer_token_env_var'], 'AGENT_MCP_TOKEN')
        self.assertTrue(server['url'].endswith('/mcp/agents/a'))
        token = derive_agent_token(settings, 'a')
        self.assertNotIn(token, config.read_text())
        args = _container_args('agent-a','workspace-a','codex-a',settings,AGENT_LABEL)
        self.assertNotIn(token, str(args))
        self.assertNotIn(settings.mcp_token_secret, str(args))
        self.assertEqual(_docker_environment(args, settings)['AGENT_MCP_TOKEN'], token)
        rotated = replace(settings, mcp_token_secret='different-placeholder-secret-longer-than-32-bytes')
        self.assertNotEqual(_docker_environment(args, rotated)['AGENT_MCP_TOKEN'], token)


if __name__ == '__main__':
    unittest.main()
