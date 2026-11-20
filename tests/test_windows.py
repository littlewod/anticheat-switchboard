"""Native reads only: these tests never request service mutation access."""
import sys
import unittest
from unittest.mock import patch


@unittest.skipUnless(sys.platform == 'win32', 'Windows only')
class WindowsReadTests(unittest.TestCase):
    def test_process_snapshot_contains_self(self):
        import os
        from switchboard.windows import process_snapshot
        self.assertIn(os.getpid(), {p['ProcessId'] for p in process_snapshot()})

    def test_signature_pipeline_handles_one_and_many(self):
        from switchboard.windows import attest
        from pathlib import Path
        for paths in ([sys.executable], [sys.executable, str(Path(sys.executable).with_name('python313.dll'))]):
            with self.subTest(count=len(paths)):
                result = attest(paths)
                self.assertEqual(set(result), {p.casefold() for p in paths})
                self.assertTrue(all(isinstance(s['publisher'], str) for s in result.values()))
                self.assertTrue(all(s['status'] not in ('Unknown', 'Unreadable') for s in result.values()))

    def test_no_signature_work_for_empty_paths(self):
        from switchboard.windows import attest
        with patch('switchboard.windows.powershell') as run:
            self.assertEqual(attest(['']), {})
            run.assert_not_called()

    def test_driver_restore_does_not_set_delayed_auto_start(self):
        from switchboard.windows import ServiceSession
        with patch('switchboard.windows.change_config', return_value=True), patch('switchboard.windows.change_config2') as delayed, patch('switchboard.windows.config_of', return_value={'service_type': 2, 'start': 2}):
            ServiceSession(123).configure(2, False)
            delayed.assert_not_called()

    def test_service_restore_preserves_delayed_auto_start(self):
        from switchboard.windows import ServiceSession
        with patch('switchboard.windows.change_config', return_value=True), patch('switchboard.windows.change_config2', return_value=True) as delayed, patch('switchboard.windows.config_of', return_value={'service_type': 16, 'start': 2}):
            ServiceSession(123).configure(2, True)
            delayed.assert_called_once()

    def test_recheck_stop_controls_before_sending_request(self):
        from switchboard.windows import ServiceSession
        with patch('switchboard.windows.read_status', return_value=('Running', 0)), patch('switchboard.windows.control_service') as stop:
            with self.assertRaises(RuntimeError):
                ServiceSession(123).stop()
            stop.assert_not_called()


if __name__ == '__main__':
    unittest.main()
