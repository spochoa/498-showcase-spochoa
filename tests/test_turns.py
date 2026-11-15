"""Failure-path regressions for independently owned Codex clients."""
import asyncio
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from backend import turns
from backend.database import initialize_database, transaction
from backend.events import EventHub
from backend.settings import Settings
from backend.jobs import create_job, cancel_job, list_jobs, list_job_runs
from backend.scheduler import collect_due_runs
from fastapi import HTTPException
from datetime import datetime, timezone


async def hang(*args, **kwargs):
    await asyncio.Event().wait()


async def empty_stream():
    if False:
        yield


class TurnTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.settings = replace(Settings.from_env(),
            database_path=Path(self.folder.name) / 'test.db',
            codex_client_close_timeout_seconds=0.02)
        initialize_database(self.settings.database_path)
        with transaction(self.settings.database_path) as db:
            db.execute("INSERT INTO users VALUES ('u','test@example.com','unused','now')")
            db.execute("INSERT INTO agents (id,user_id,name,model,workspace_volume,codex_home_volume,last_activity_at,created_at) VALUES ('a','u','Agent','gpt-6-luna','w','c',0,'now')")
        self.app = SimpleNamespace(state=SimpleNamespace(
            settings=self.settings, events=EventHub(), queue_tasks={}))
        turns._turn_locks.clear()
        self.addCleanup(turns._active_turns.clear)
        self.addCleanup(turns._active_scheduled.clear)

    def chat(self, status='running'):
        turn_id, _ = turns.enqueue_chat_message(self.settings, 'a', 'Hello')
        with transaction(self.settings.database_path) as db:
            db.execute('UPDATE chat_turns SET status = ? WHERE id = ?', (status, turn_id))
        return turn_id

    async def test_stop_bounds_interrupt_and_releases_lock(self):
        turn_id = self.chat()
        client = SimpleNamespace(close=AsyncMock())
        turns._active_turns[('a', turn_id)] = turns.ActiveChatTurn(
            client, None, SimpleNamespace(interrupt=hang))
        with patch.object(turns, 'start_chat_queue', AsyncMock()):
            result = await asyncio.wait_for(turns.stop_chat_turn(self.app,'a',turn_id), 0.5)
        self.assertEqual(result['status'], 'cancelled')
        client.close.assert_awaited_once()
        self.assertFalse(turns._turn_lock('a',turn_id).locked())

    async def test_chat_shutdown_failure_preserves_scheduled_run_and_allows_retry(self):
        turn_id = self.chat()
        job, run = self.job_run()
        client = SimpleNamespace(close=AsyncMock(side_effect=[TimeoutError(),None]))
        scheduled = SimpleNamespace(close=AsyncMock())
        turns._active_turns[('a',turn_id)] = turns.ActiveChatTurn(client,None,SimpleNamespace(interrupt=AsyncMock()))
        turns._active_scheduled[('a',run['id'])] = turns.ActiveChatTurn(scheduled,None,None)
        with patch('backend.containers.stop_agent_container',AsyncMock()) as stop_container, \
             patch.object(turns,'start_chat_queue',AsyncMock()):
            with self.assertRaises(HTTPException) as raised:
                await turns.stop_chat_turn(self.app,'a',turn_id)
            self.assertEqual(raised.exception.status_code,503)
            self.assertEqual(turns.get_turn_for_agent(self.settings,'a',turn_id)['status'],'running')
            self.assertEqual(list_job_runs(self.settings,'a',job['id'])[0]['status'],'running')
            self.assertIn(('a',run['id']),turns._active_scheduled)
            stop_container.assert_not_awaited()
            scheduled.close.assert_not_awaited()
            result = await turns.stop_chat_turn(self.app,'a',turn_id)
            self.assertEqual(result['status'],'cancelled')

    async def test_stalled_history_read_releases_stop_lock(self):
        turn_id = self.chat()
        turns._active_turns[('a',turn_id)] = turns.ActiveChatTurn(
            None, SimpleNamespace(read=AsyncMock(side_effect=hang)), None)
        with self.assertRaises(TimeoutError):
            await asyncio.wait_for(turns.read_active_chat_thread(self.settings,'a'),0.5)
        self.assertFalse(turns._turn_lock('a',turn_id).locked())

    async def test_completion_bounds_close(self):
        turn_id = self.chat('starting')
        client = SimpleNamespace(__aenter__=AsyncMock(), close=AsyncMock(side_effect=hang))
        thread = SimpleNamespace(id='thread',turn=AsyncMock(return_value=SimpleNamespace(stream=empty_stream)))
        with patch.object(turns,'ensure_agent_container',AsyncMock(return_value='agent-a')), \
             patch.object(turns,'new_chat_client',return_value=client), \
             patch.object(turns,'open_chat_thread',AsyncMock(return_value=thread)):
            await asyncio.wait_for(turns.run_chat_turn(self.app,'a',turn_id),0.5)
        self.assertFalse(turns._turn_lock('a',turn_id).locked())
        self.assertNotIn(('a',turn_id), turns._active_turns)

    async def test_prompt_submission_cannot_hold_stop_lock_forever(self):
        turn_id = self.chat('starting')
        client = SimpleNamespace(__aenter__=AsyncMock(), close=AsyncMock())
        thread = SimpleNamespace(id='thread',turn=AsyncMock(side_effect=hang))
        with patch.object(turns,'ensure_agent_container',AsyncMock(return_value='agent-a')), \
             patch.object(turns,'new_chat_client',return_value=client), \
             patch.object(turns,'open_chat_thread',AsyncMock(return_value=thread)):
            await asyncio.wait_for(turns.run_chat_turn(self.app,'a',turn_id),0.5)
        self.assertEqual(turns.get_turn_for_agent(self.settings,'a',turn_id)['status'],'failed')
        self.assertFalse(turns._turn_lock('a',turn_id).locked())

    def job_run(self, status='running'):
        job = create_job(self.settings,'a','user','u','Work',
                         {'type':'once','run_at':'2026-11-08T12:00:00Z'})
        collect_due_runs(self.settings, datetime(2026,11,8,12,0,tzinfo=timezone.utc))
        run = list_job_runs(self.settings,'a',job['id'])[0]
        with transaction(self.settings.database_path) as db:
            db.execute('UPDATE job_runs SET status = ? WHERE id = ?', (status,run['id']))
        return job, run

    async def test_failed_job_shutdown_stays_pending_and_retry_stops_it(self):
        job, run = self.job_run()
        client = SimpleNamespace(close=AsyncMock(side_effect=[TimeoutError(), None]))
        interrupt = AsyncMock(side_effect=RuntimeError('interrupt failed'))
        turns._active_scheduled[('a',run['id'])] = turns.ActiveChatTurn(
            client,None,SimpleNamespace(interrupt=interrupt))
        with self.assertRaises(HTTPException) as raised:
            await cancel_job(self.app,'a',job['id'])
        self.assertEqual(raised.exception.status_code,503)
        pending = list_job_runs(self.settings,'a',job['id'])[0]
        self.assertEqual(pending['status'],'running')
        self.assertIsNone(pending['finished_at'])
        self.assertTrue(pending['cancel_requested'])
        self.assertTrue(list_jobs(self.settings,'a')[0]['cancellation_pending'])
        await cancel_job(self.app,'a',job['id'])
        self.assertEqual(client.close.await_count,2)
        self.assertEqual(list_job_runs(self.settings,'a',job['id'])[0]['status'],'cancelled')
        self.assertFalse(list_jobs(self.settings,'a')[0]['cancellation_pending'])
        # A concurrent request may already have selected this run before shutdown.
        await turns.cancel_scheduled_turn(self.app,'a',run['id'])
        self.assertEqual(client.close.await_count,2)

    async def test_starting_job_not_cancelled_before_client_shutdown(self):
        job, run = self.job_run('starting')
        with self.assertRaises(HTTPException):
            await cancel_job(self.app,'a',job['id'])
        pending = list_job_runs(self.settings,'a',job['id'])[0]
        self.assertEqual(pending['status'],'starting')
        self.assertTrue(pending['cancel_requested'])

    async def test_runner_cleanup_failure_retains_retryable_execution(self):
        self.settings = replace(self.settings, max_job_lateness_seconds=10**10)
        self.app.state.settings = self.settings
        job, run = self.job_run('starting')
        client = SimpleNamespace(__aenter__=AsyncMock(), close=AsyncMock(side_effect=TimeoutError()))
        thread = SimpleNamespace(id='thread',turn=AsyncMock(return_value=SimpleNamespace(stream=empty_stream)))
        with patch('backend.codex.new_scheduled_client',return_value=client), \
             patch('backend.codex.start_scheduled_thread',AsyncMock(return_value=thread)), \
             patch.object(turns,'capture_run_file_changes',AsyncMock(return_value={})):
            await turns.run_scheduled_turn(self.app,'a',run['id'])
        self.assertEqual(list_job_runs(self.settings,'a',job['id'])[0]['status'],'running')
        self.assertIn(('a',run['id']),turns._active_scheduled)
        client.close.side_effect = None
        turns._active_scheduled[('a',run['id'])].turn.interrupt = AsyncMock()
        await cancel_job(self.app,'a',job['id'])
        self.assertEqual(list_job_runs(self.settings,'a',job['id'])[0]['status'],'cancelled')

    async def test_evicted_completed_turn_reconnect_sends_final_and_closes(self):
        from backend import chat
        turn_id = self.chat('completed')
        request = SimpleNamespace(app=self.app,headers={},is_disconnected=AsyncMock(return_value=False))
        saved = {'messages':[], 'turns':[], 'active_turn_id':None,'queued_turn_ids':[]}
        with patch.object(chat,'require_user',return_value={'id':'u'}), \
             patch.object(chat,'get_chat_snapshot',AsyncMock(return_value=saved)):
            response = await chat.get_turn_events(request,'a',turn_id,after='999')
            async def consume():
                return [chunk async for chunk in response.body_iterator]
            chunks = await asyncio.wait_for(consume(),0.5)
        self.assertEqual(len(chunks),2)
        self.assertIn('event: snapshot',chunks[0])
        self.assertIn('event: final',chunks[1])
        self.assertIn('"status":"completed"',chunks[1])
        self.assertEqual(len(self.app.state.events._states),0)

    async def test_scheduled_run_shows_starting_during_container_start(self):
        from backend.scheduler import dispatch_run
        job,run=self.job_run('queued')
        self.settings=replace(self.settings,max_job_lateness_seconds=10**10)
        self.app.state.settings=self.settings
        async def starting(*args):
            self.assertEqual(list_job_runs(self.settings,'a',job['id'])[0]['status'],'starting')
        with patch('backend.scheduler.ensure_agent_container',side_effect=starting), \
             patch.object(turns,'run_scheduled_turn',AsyncMock()) as execute:
            await dispatch_run(self.app,'a',run['id'])
        execute.assert_awaited_once()
