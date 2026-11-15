"""Run browser controller regressions with Node's built-in test runner."""
import subprocess
import unittest


class ChatUITests(unittest.TestCase):
    def test_browser_controller(self):
        completed = subprocess.run(
            ['node', '--test', 'tests/chat_ui.cjs'], capture_output=True, text=True,
            timeout=15,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
