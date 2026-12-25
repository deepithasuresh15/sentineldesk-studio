"""Regression tests for the disposable browser test harness."""
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from scripts.run_browser_smoke import isolated_environment, isolated_port, reap


class BrowserRunnerTest(unittest.TestCase):
    def test_environment_never_inherits_live_storage_or_provider(self):
        with patch.dict(os.environ, {
            "SENTINELDESK_DB": "live-example.sqlite",
            "SENTINEL_AI_MODE": "remote",
            "SENTINEL_API_KEY": "synthetic-placeholder",
            "SENTINEL_MODEL_URL": "https://example.invalid",
            "SENTINEL_ALLOW_REMOTE_AI": "true",
            "SENTINEL_TEST_URL": "http://127.0.0.1:8100",
        }):
            env = isolated_environment(Path("disposable.sqlite"), 49152)
        self.assertEqual(env["SENTINELDESK_DB"], "disposable.sqlite")
        self.assertEqual(env["SENTINEL_AI_MODE"], "evidence")
        self.assertEqual(env["SENTINEL_TEST_MODE"], "true")
        self.assertEqual(env["SENTINEL_TEST_URL"], "http://127.0.0.1:49152")
        self.assertNotIn("SENTINEL_API_KEY", env)
        self.assertNotIn("SENTINEL_MODEL_URL", env)
        self.assertNotIn("SENTINEL_ALLOW_REMOTE_AI", env)

    def test_port_never_selects_live_demo(self):
        port = isolated_port()
        self.assertTrue(0 < port < 65536)
        self.assertNotEqual(port, 8100)

    def test_reap_terminates_only_owned_process(self):
        child = Mock()
        child.poll.return_value = None
        with patch("scripts.run_browser_smoke.os.name", "posix"):
            reap(child)
        child.terminate.assert_called_once_with()
        child.wait.assert_called_once_with(timeout=8)
        child.kill.assert_not_called()


    def test_windows_reaps_only_owned_process_tree(self):
        child = Mock()
        child.pid = 1234
        child.poll.return_value = None
        with patch("scripts.run_browser_smoke.os.name", "nt"), patch(
                "scripts.run_browser_smoke.subprocess.run") as run:
            run.return_value.returncode = 0
            reap(child)
        command = run.call_args.args[0]
        self.assertEqual(command, ["taskkill.exe", "/PID", "1234", "/T", "/F"])
        child.wait.assert_called_once_with(timeout=8)
        child.terminate.assert_not_called()
