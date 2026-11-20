"""MessageTransfer-specific policy; all mutation tests use the memory backend."""
from contextlib import contextmanager
from dataclasses import replace
import unittest
from unittest.mock import patch

from switchboard.catalog import candidate, reviewed_message_transfer
from switchboard.core import Engine, MemoryJournal, rejection, stop_rejection
from switchboard.demo import DemoBackend


class PerfectTests(unittest.TestCase):
    def setUp(self):
        self.backend = DemoBackend()
        self.item = self.backend.items[2]
        self.journal = MemoryJournal()
        self.engine = Engine(self.backend, self.journal)

    def test_reviewed_filter_is_usable_without_enrollment(self):
        self.assertEqual(rejection(self.item), '')
        self.assertEqual(stop_rejection(self.item), '')

    def test_exception_requires_exact_identity_and_filter_type(self):
        changes = ({'publisher': 'Unrelated company'}, {'name': 'MessageTransferOther'},
                   {'path': r'C:\other.sys'}, {'signature': 'NotSigned'}, {'digest': ''},
                   {'provider': 'ace'}, {'kind': 'service'}, {'service_type': 1})
        for change in changes:
            with self.subTest(change=change):
                item = replace(self.item, **change)
                self.assertFalse(reviewed_message_transfer(item))
                if item.service_type == 2:
                    self.assertTrue(rejection(item, [list(item.identity())]))

    def test_boot_and_critical_versions_remain_protected(self):
        for change in ({'start': 0}, {'start': 1}, {'error_control': 2}, {'error_control': 3}):
            self.assertTrue(rejection(replace(self.item, **change)))

    def test_other_filters_cannot_be_enrolled(self):
        item = replace(self.item, name='PAC', path=r'C:\PAC.sys')
        self.assertTrue(rejection(item, [list(item.identity())]))

    def test_temporary_stop_and_restore_running(self):
        self.engine.apply([self.item.name], 'stop')
        self.assertEqual((self.item.start, self.item.state), (2, 'Stopped'))
        self.engine.apply([self.item.name], 'restore')
        self.assertEqual((self.item.start, self.item.state), (2, 'Running'))
        self.assertEqual(self.journal.read()[0]['status'], 'restored')

    def test_disable_then_restore_exact_original_start(self):
        self.item.start = 3
        self.engine.apply([self.item.name], 'disable')
        self.assertEqual((self.item.start, self.item.state), (4, 'Stopped'))
        self.engine.apply([self.item.name], 'restore')
        self.assertEqual((self.item.start, self.item.state), (3, 'Running'))

    def test_originally_stopped_filter_stays_stopped(self):
        self.item.state = 'Stopped'
        self.engine.apply([self.item.name], 'disable')
        self.engine.apply([self.item.name], 'restore')
        self.assertEqual((self.item.start, self.item.state), (2, 'Stopped'))

    def test_unsupported_stop_leaves_snapshot_empty(self):
        self.item.controls_accepted = 0
        self.assertTrue(stop_rejection(self.item))
        self.engine.apply([self.item.name], 'stop')
        self.assertEqual(self.journal.read(), [])
        self.assertEqual(self.item.state, 'Running')

    def test_unsupported_stop_can_disable_with_reboot_notice(self):
        self.item.controls_accepted = 0
        result = self.engine.apply([self.item.name], 'disable')
        self.assertEqual((self.item.start, self.item.state), (4, 'Running'))
        self.assertIn('重启', result[0])

    def test_stop_failure_does_not_claim_success_and_keeps_backup(self):
        session = self.backend.session

        @contextmanager
        def denied(item):
            with session(item) as service:
                with patch.object(service, 'stop', side_effect=PermissionError('access denied')):
                    yield service

        with patch.object(self.backend, 'session', denied):
            result = self.engine.apply([self.item.name], 'disable')
        self.assertEqual((self.item.start, self.item.state), (4, 'Running'))
        self.assertIn('未确认成功', result[0])
        self.assertEqual(self.journal.read()[0]['status'], 'failed')
        self.engine.apply([self.item.name], 'restore')
        self.assertEqual((self.item.start, self.item.state), (2, 'Running'))

    def test_start_failure_keeps_recovery_and_requests_reboot(self):
        self.engine.apply([self.item.name], 'disable')
        session = self.backend.session

        @contextmanager
        def denied(item):
            with session(item) as service:
                with patch.object(service, 'start', side_effect=PermissionError('access denied')):
                    yield service

        with patch.object(self.backend, 'session', denied):
            result = self.engine.apply([self.item.name], 'restore')
        self.assertEqual((self.item.start, self.item.state), (2, 'Stopped'))
        self.assertIn('重启', result[0])
        self.assertEqual(self.journal.read()[0]['status'], 'failed')

    def test_perfect_processes_are_exact_read_only_candidates(self):
        for name in ('perfectworld.exe', 'pwautil.exe', 'WmgpOptimizer.exe'):
            self.assertEqual(candidate('', name).key, 'perfect')
        self.assertIsNone(candidate('', 'not-perfectworld.exe'))

    def test_reason_security_is_outside_anticheat_scope(self):
        self.assertIsNone(candidate('rsKernelEngine', r'C:\rsKernelEngine.sys'))
