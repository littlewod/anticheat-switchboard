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


if __name__ == '__main__':
    unittest.main()
