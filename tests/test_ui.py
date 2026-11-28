import json
from contextlib import contextmanager
from pathlib import Path
import tempfile
import time
import unittest

from switchboard.core import MemoryJournal
from switchboard.demo import DemoBackend
from switchboard.ui.controller import Controller
from switchboard.ui.models import error_info, shorten_path
from switchboard.ui.preferences import Preferences
from switchboard.ui.theme import PALETTES


def settle(controller, timeout=3):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        event = controller.poll()
        if event:
            return event
        time.sleep(.01)
    raise AssertionError('controller worker did not finish')


class NoAdminBackend(DemoBackend):
    def is_admin(self):
        return False


class EmptyBackend(DemoBackend):
    def scan(self):
        return [], [], []


class FailingStopBackend(DemoBackend):
    @contextmanager
    def session(self, item):
        target = next(value for value in self.items if value.name == item.name)

        class Session:
            def configure(self, start, delayed):
                target.start, target.delayed = start, delayed

            def stop(self):
                raise OSError('[WinError 1061] component is busy')

            def start(self):
                target.state = 'Running'

        yield Session()


class UiStateTests(unittest.TestCase):
    def controller(self, backend=None, journal=None, preferences=None):
        value = Controller(backend or DemoBackend(), journal or MemoryJournal(), preferences or Preferences(memory=True))
        self.assertTrue(value.refresh())
        settle(value)
        return value

    def test_virtualbox_present_and_absent_are_visible_state(self):
        present = self.controller()
        self.assertTrue(any('VirtualBox' in value for value in present.state.virtual))
        absent = self.controller(EmptyBackend())
        self.assertEqual(absent.state.virtual, [])
        self.assertEqual(absent.state.entities, {})

    def test_non_admin_is_read_only(self):
        controller = self.controller(NoAdminBackend())
        entity = next(iter(controller.state.entities.values()))
        with self.assertRaisesRegex(ValueError, '管理员'):
            controller.plan('disable', [entity])

    def test_compatibility_batch_is_exact_and_restorable(self):
        controller = self.controller()
        targets = [entity for entity in controller.state.entities.values()
                   if entity.source.name in ('ACE-BASE', 'MessageTransfer')]
        controller.state.checked = {entity.key for entity in targets}
        plan = controller.plan('disable', targets, compatibility=True)
        self.assertTrue(controller.execute(plan))
        settle(controller)
        self.assertEqual(len(controller.state.compat_ids), 2)
        batch, error = controller.state.batch_entities()
        self.assertFalse(error)
        self.assertEqual({entity.source.name for entity in batch}, {'ACE-BASE', 'MessageTransfer'})
        restore = controller.plan('restore', batch, compatibility=True)
        controller.execute(restore)
        settle(controller)
        self.assertEqual(controller.state.compat_ids, [])

    def test_stop_failure_keeps_snapshot_and_reports_partial_state(self):
        controller = self.controller(FailingStopBackend())
        entity = next(value for value in controller.state.entities.values()
                      if value.source.name == 'AntiCheatExpert Service')
        controller.execute(controller.plan('disable', [entity]))
        settle(controller)
        refreshed = next(value for value in controller.state.entities.values()
                         if value.source.name == entity.source.name)
        self.assertEqual(refreshed.source.start, 4)
        self.assertEqual(refreshed.source.state, 'Running')
        self.assertTrue(refreshed.snapshot_id)
        self.assertTrue(refreshed.failed)
        self.assertIn('未完成', controller.state.last_results[0])

    def test_compatibility_batch_survives_controller_restart(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder:
            path = Path(folder) / 'ui.json'
            backend, journal = DemoBackend(), MemoryJournal()
            first = self.controller(backend, journal, Preferences(path=path))
            target = next(value for value in first.state.entities.values() if value.source.name == 'MessageTransfer')
            first.state.checked = {target.key}
            first.execute(first.plan('disable', [target], compatibility=True))
            settle(first)
            second = self.controller(backend, journal, Preferences(path=path))
            batch, error = second.state.batch_entities()
            self.assertFalse(error)
            self.assertEqual([value.source.name for value in batch], ['MessageTransfer'])

    def test_error_code_and_path_copy_are_honest(self):
        code, suggestion = error_info('normal stop failed [WinError 5]')
        self.assertEqual(code, '5')
        self.assertIn('管理员', suggestion)
        path = r'C:\very\long\path\with\many\folders\MessageTransfer.sys'
        self.assertIn('MessageTransfer.sys', shorten_path(path, 32))


class PreferenceAndThemeTests(unittest.TestCase):
    def test_preferences_roundtrip_and_invalid_file(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder:
            path = Path(folder) / 'ui.json'
            prefs = Preferences(path=path)
            prefs.data['theme'] = 'light'
            prefs.data['compat_snapshots'] = ['abc']
            prefs.save()
            restored = Preferences(path=path)
            self.assertEqual(restored.data['theme'], 'light')
            self.assertEqual(restored.batch(), ['abc'])
            path.write_text('[]', encoding='utf-8')
            invalid = Preferences(path=path)
            self.assertTrue(invalid.error)

    def test_semantic_text_contrast(self):
        def luminance(hex_color):
            values = [int(hex_color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
            values = [value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4 for value in values]
            return .2126 * values[0] + .7152 * values[1] + .0722 * values[2]

        for palette in PALETTES.values():
            bright, dark = sorted((luminance(palette['text']), luminance(palette['panel'])), reverse=True)
            self.assertGreaterEqual((bright + .05) / (dark + .05), 4.5)


if __name__ == '__main__':
    unittest.main()
