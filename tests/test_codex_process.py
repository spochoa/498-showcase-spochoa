"""Exercise scoped shutdown against real processes, without a model request."""
import asyncio
import os
from pathlib import Path
import signal
import sys
import unittest
import uuid

from agent.codex_process import stop, socket_path


class CodexProcessTests(unittest.IsolatedAsyncioTestCase):
    async def test_escalation_stops_only_the_owned_process_group(self):
        sessions = [uuid.uuid4().hex,uuid.uuid4().hex]
        launchers = []
        try:
            for session in sessions:
                child = "import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); print('ready',flush=True); time.sleep(60)"
                process = await asyncio.create_subprocess_exec(
                    sys.executable, 'agent/codex_process.py', 'run', session,
                    sys.executable, '-c', child,
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                launchers.append(process)
                self.assertEqual(await asyncio.wait_for(process.stdout.readline(),3),b'ready\n')
            await asyncio.wait_for(asyncio.to_thread(stop,sessions[0]),4)
            await asyncio.wait_for(launchers[0].wait(),3)
            self.assertEqual(launchers[0].returncode,-signal.SIGKILL & 255)
            self.assertIsNone(launchers[1].returncode)
            self.assertTrue(Path(socket_path(sessions[1])).exists())
            # Closing again is safe after the launcher has reaped its process.
            await asyncio.to_thread(stop,sessions[0])
        finally:
            for session, process in zip(sessions,launchers):
                if process.returncode is None:
                    await asyncio.to_thread(stop,session)
                    await asyncio.wait_for(process.wait(),3)
