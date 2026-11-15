"""Idle shutdown rechecks durable work and serializes with lazy container starts."""
import asyncio
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from backend import activity, containers, idle
from backend.database import initialize_database, transaction
from backend.settings import Settings


class IdleShutdownTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.settings = replace(Settings.from_env(), database_path=Path(self.folder.name)/'test.db',idle_timeout_seconds=900)
        initialize_database(self.settings.database_path)
        activity._runtime_locks.clear()
        activity._active_operations.clear()
        with transaction(self.settings.database_path) as db:
            db.execute("INSERT INTO users VALUES ('u','idle@example.com','unused','now')")
            db.execute("INSERT INTO agents (id,user_id,name,model,workspace_volume,codex_home_volume,last_activity_at,created_at,container_state) VALUES ('a','u','Agent','gpt-6-luna','w','c',0,'now','running')")

    def state(self):
        with transaction(self.settings.database_path,immediate=False) as db:
            return dict(db.execute("SELECT * FROM agents WHERE id='a'").fetchone())

    async def test_idle_container_stopped_and_marked_stopped(self):
        with patch.object(idle,'stop_agent_container',AsyncMock()) as stop:
            await idle.stop_idle_containers(self.settings,now=1000)
        stop.assert_awaited_once_with('a',self.settings)
        self.assertEqual(self.state()['container_state'],'stopped')

    async def test_active_chat_and_scheduled_run_never_stopped(self):
        for status in ('starting','running'):
            with self.subTest(kind='chat',status=status):
                with transaction(self.settings.database_path) as db:
                    db.execute("INSERT INTO chat_turns (id,agent_id,message,status,queue_position,created_at) VALUES ('chat','a','Work',?,1,'now')",(status,))
                with patch.object(idle,'stop_agent_container',AsyncMock()) as stop:
                    await idle.stop_idle_containers(self.settings,now=10000)
                stop.assert_not_awaited()
                with transaction(self.settings.database_path) as db:
                    db.execute('DELETE FROM chat_turns')
            with self.subTest(kind='scheduled',status=status):
                with transaction(self.settings.database_path) as db:
                    db.execute("INSERT OR IGNORE INTO jobs (id,agent_id,creator,creator_id,prompt,schedule_type,run_at,created_at) VALUES ('job','a','user','u','Work','once','now','now')")
                    db.execute("INSERT INTO job_runs (id,job_id,agent_id,due_at,status) VALUES ('run','job','a','now',?)",(status,))
                with patch.object(idle,'stop_agent_container',AsyncMock()) as stop:
                    await idle.stop_idle_containers(self.settings,now=10000)
                stop.assert_not_awaited()
                with transaction(self.settings.database_path) as db:
                    db.execute('DELETE FROM job_runs')

    async def test_activity_resets_the_timer(self):
        with patch.object(activity.time,'time',return_value=950):
            activity.record_activity('a',self.settings)
        with patch.object(idle,'stop_agent_container',AsyncMock()) as stop:
            await idle.stop_idle_containers(self.settings,now=1000)
            stop.assert_not_awaited()
            await idle.stop_idle_containers(self.settings,now=1850)
            stop.assert_awaited_once()

    async def test_activity_is_rechecked_after_waiting_for_runtime_lock(self):
        lock = activity.agent_runtime_lock('a')
        with patch.object(idle,'stop_agent_container',AsyncMock()) as stop:
            async with lock:
                sweep = asyncio.create_task(idle.stop_idle_containers(self.settings,now=1000))
                await asyncio.sleep(0)
                with patch.object(activity.time,'time',return_value=1000):
                    activity.record_activity('a',self.settings)
            await sweep
        stop.assert_not_awaited()

    async def test_sdk_cleanup_is_protected_after_terminal_commit(self):
        with activity.agent_operation('a',self.settings):
            with transaction(self.settings.database_path) as db:
                db.execute("UPDATE agents SET last_activity_at=0 WHERE id='a'")
            with patch.object(idle,'stop_agent_container',AsyncMock()) as stop:
                await idle.stop_idle_containers(self.settings,now=10000)
            stop.assert_not_awaited()
        self.assertFalse(activity.agent_in_use('a'))
        self.assertGreater(self.state()['last_activity_at'],0)

    async def test_restart_waits_for_idle_stop_and_publishes_starting(self):
        stopping, finish = asyncio.Event(), asyncio.Event()
        async def stop(*args):
            stopping.set()
            await finish.wait()
        async def start(*args):
            self.assertEqual(self.state()['container_state'],'starting')
            return 'agent-a'
        with patch.object(idle,'stop_agent_container',side_effect=stop), \
             patch.object(containers,'_ensure_agent_container',side_effect=start) as ensure:
            sweep = asyncio.create_task(idle.stop_idle_containers(self.settings,now=1000))
            await stopping.wait()
            restart = asyncio.create_task(containers.ensure_agent_container('a','w','c',self.settings))
            await asyncio.sleep(0)
            ensure.assert_not_awaited()
            finish.set()
            await sweep
            self.assertEqual(await restart,'agent-a')
        self.assertEqual(self.state()['container_state'],'running')

    async def test_failed_stop_keeps_running_state(self):
        with patch.object(idle,'stop_agent_container',AsyncMock(side_effect=RuntimeError('Docker unavailable'))):
            await idle.stop_idle_containers(self.settings,now=1000)
        self.assertEqual(self.state()['container_state'],'running')

    async def test_shutdown_cancellation_keeps_restart_blocked_until_docker_finishes(self):
        stopping,finish=asyncio.Event(),asyncio.Event()
        async def stop(*args):
            stopping.set()
            await finish.wait()
        with patch.object(idle,'stop_agent_container',side_effect=stop):
            sweep=asyncio.create_task(idle.stop_idle_containers(self.settings,now=1000))
            await stopping.wait()
            sweep.cancel()
            await asyncio.sleep(0)
            self.assertTrue(activity.agent_runtime_lock('a').locked())
            finish.set()
            with self.assertRaises(asyncio.CancelledError):
                await sweep
        self.assertEqual(self.state()['container_state'],'stopped')
        self.assertFalse(activity.agent_runtime_lock('a').locked())

    async def test_loop_starts_and_stops_cleanly(self):
        app=SimpleNamespace(state=SimpleNamespace(settings=self.settings))
        swept=asyncio.Event()
        async def sweep(*args): swept.set()
        with patch.object(idle,'stop_idle_containers',side_effect=sweep):
            idle.start_idle_shutdown(app)
            await asyncio.wait_for(swept.wait(),1)
            await idle.stop_idle_shutdown(app)
        self.assertTrue(app.state.idle_task.done())
