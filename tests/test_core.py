import unittest
from dataclasses import replace
from unittest.mock import patch

from switchboard.catalog import binary_path, candidate
from switchboard.core import Engine, MemoryJournal, rejection, stop_rejection
from switchboard.demo import DemoBackend


class PathTests(unittest.TestCase):
    def test_windows_paths(self):
        self.assertEqual(binary_path(r'\SystemRoot\System32\drivers\ACE-BASE.sys'), r'C:\Windows\System32\drivers\ACE-BASE.sys')
        self.assertEqual(binary_path(r'\??\C:\Windows\a.sys'), r'C:\Windows\a.sys')
        self.assertEqual(binary_path(r'"C:\Program Files\ACE\a.exe" --arg'), r'C:\Program Files\ACE\a.exe')
        self.assertEqual(binary_path(r'%SystemRoot%\a.sys'), r'C:\Windows\a.sys')

    def test_ambiguous_or_remote_paths_rejected(self):
        for path in (r'C:\Program Files\ACE\a.exe', r'\\server\share\a.sys', r'abc.exe', r'C:\a.sys:stream', r'"C:\a.exe', r'%UNKNOWN%\a.sys'):
            with self.subTest(path=path):
                self.assertEqual(binary_path(path), '')

    def test_no_substring_matching(self):
        for name in ('WinDefend', 'VBoxDrv', 'ACE-BASE-malware', 'myvgk', 'Spooler'):
            self.assertIsNone(candidate(name))


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.backend = DemoBackend()
        self.item = self.backend.items[0]

    def test_verified_item_allowed(self):
        self.assertEqual(rejection(self.item), '')

    def test_untrusted_identity_denied(self):
        for changed in ({'signature': 'NotSigned'}, {'publisher': 'Fake Tencent'}, {'digest': ''},
                        {'name': 'WinDefend'}, {'path': r'C:\other.exe'}, {'provider': 'faceit'}):
            self.assertTrue(rejection(replace(self.item, **changed)))

    def test_protected_configuration_denied(self):
        for changed in ({'start': 0}, {'start': 1}, {'error_control': 3}, {'service_type': 32}, {'service_type': 2}, {'state': 'StopPending'}):
            self.assertTrue(rejection(replace(self.item, **changed)))

    def test_process_read_only(self):
        self.assertTrue(rejection(self.backend.items[-1]))

    def test_local_enrollment_is_bound_to_file(self):
        item = replace(self.backend.items[2], name='PAC', path=r'C:\PAC.sys', service_type=1, signature='Valid', publisher='Verified vendor')
        self.assertTrue(rejection(item))
        trusted = [list(item.identity())]
        self.assertEqual(rejection(item, trusted), '')
        self.assertTrue(rejection(replace(item, digest='UPDATED'), trusted))
        self.assertTrue(rejection(replace(item, signature='NotSigned'), trusted))
        self.assertTrue(rejection(replace(item, start=0), trusted))

    def test_catalog_signer_requires_local_enrollment(self):
        item = replace(self.backend.items[1], publisher='Microsoft Windows Hardware Compatibility Publisher')
        self.assertTrue(rejection(item))
        self.assertEqual(rejection(item, [list(item.identity())]), '')
        self.assertTrue(rejection(replace(item, name='WinDefend'), [list(item.identity())]))


class OperationTests(unittest.TestCase):
    def setUp(self):
        self.backend = DemoBackend()
        self.journal = MemoryJournal()
        self.engine = Engine(self.backend, self.journal)
        self.name = self.backend.items[0].name

    def test_disable_restore_roundtrip(self):
        self.engine.apply([self.name], 'disable')
        self.assertEqual(self.backend.inspect(self.name).start, 4)
        self.assertEqual(self.backend.inspect(self.name).state, 'Stopped')
        self.engine.apply([self.name], 'restore')
        self.assertEqual(self.backend.inspect(self.name).start, 2)
        self.assertEqual(self.backend.inspect(self.name).state, 'Running')
        self.assertEqual(self.journal.read()[0]['status'], 'restored')

    def test_temporary_stop_preserves_start(self):
        self.engine.apply([self.name], 'stop')
        self.assertEqual(self.backend.inspect(self.name).start, 2)
        self.assertEqual(self.backend.inspect(self.name).state, 'Stopped')

    def test_driver_not_hot_unloaded(self):
        self.engine.apply(['ACE-BASE'], 'disable')
        self.assertEqual(self.backend.inspect('ACE-BASE').state, 'Running')
        self.assertEqual(self.backend.inspect('ACE-BASE').start, 4)

    def test_driver_stop_rejected_without_snapshot(self):
        self.engine.apply(['ACE-BASE'], 'stop')
        self.assertEqual(self.journal.read(), [])
        self.assertEqual(self.backend.inspect('ACE-BASE').state, 'Running')

    def test_no_admin_no_operations(self):
        with patch.object(self.backend, 'is_admin', return_value=False):
            with self.assertRaises(PermissionError):
                self.engine.apply([self.name], 'disable')
        self.assertEqual(self.journal.read(), [])

    def test_no_snapshot_no_change(self):
        with patch.object(self.journal, 'write', side_effect=OSError('disk full')):
            self.engine.apply([self.name], 'disable')
        self.assertEqual(self.backend.inspect(self.name).start, 2)

    def test_game_running_blocks_change(self):
        with patch.object(self.backend, 'blockers', return_value=['cs2.exe']):
            self.engine.apply([self.name], 'disable')
        self.assertEqual(self.journal.read(), [])

    def test_repeat_disable_does_not_overwrite_original(self):
        self.engine.apply([self.name, self.name], 'disable')
        self.engine.apply([self.name], 'disable')
        self.assertEqual(len(self.journal.read()), 1)
        self.assertEqual(self.journal.read()[0]['before']['start'], 2)

    def test_restore_rejects_changed_binary(self):
        self.engine.apply([self.name], 'disable')
        self.backend.items[0].digest = 'MODIFIED'
        self.engine.apply([self.name], 'restore')
        self.assertEqual(self.backend.inspect(self.name).start, 4)

    def test_restore_without_snapshot_denied(self):
        self.backend.items[0].start = 4
        self.engine.apply([self.name], 'restore')
        self.assertEqual(self.backend.inspect(self.name).start, 4)

    def test_partial_failure_keeps_original(self):
        from contextlib import contextmanager

        @contextmanager
        def failing(item):
            target = self.backend.items[0]

            class Session:
                def configure(self, start, delayed):
                    target.start = start

                def stop(self):
                    raise PermissionError('protected service')
            yield Session()

        with patch.object(self.backend, 'session', failing):
            self.engine.apply([self.name], 'disable')
        self.assertEqual(self.backend.inspect(self.name).start, 4)
        self.assertEqual(self.journal.read()[0]['status'], 'failed')
        self.engine.apply([self.name], 'restore')
        self.assertEqual(self.backend.inspect(self.name).start, 2)

    def test_stopped_service_stays_stopped_on_restore(self):
        name = 'EasyAntiCheat_EOS'
        self.engine.apply([name], 'disable')
        self.engine.apply([name], 'restore')
        self.assertEqual(self.backend.inspect(name).state, 'Stopped')

    def test_batch_reports_independent_failure(self):
        results = self.engine.apply(['vgk', self.name], 'disable')
        self.assertEqual(len(results), 2)
        self.assertEqual(self.backend.inspect('vgk').start, 0)
        self.assertEqual(self.backend.inspect(self.name).start, 4)

    def test_concurrent_operation_rejected(self):
        self.engine.lock.acquire()
        try:
            with self.assertRaises(RuntimeError):
                self.engine.apply([self.name], 'disable')
        finally:
            self.engine.lock.release()


if __name__ == '__main__':
    unittest.main()
