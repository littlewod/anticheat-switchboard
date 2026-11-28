"""Desktop entry point and UI orchestration. System controls remain in core/windows."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

from . import __version__
from .core import MemoryJournal
from .ui.controller import Controller
from .ui.copy import t
from .ui.dialogs import ReviewDialog, show_text
from .ui.models import error_info, local_time
from .ui.preferences import Preferences
from .ui.theme import Theme
from .ui.views import ConsoleView


def prepare_display():
    """Request per-monitor DPI where available, with a safe system-DPI fallback."""
    if sys.platform != 'win32':
        return
    import ctypes
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()


class App:
    def __init__(self, root, backend, journal, demo=False, preferences=None):
        self.root, self.backend, self.journal, self.demo = root, backend, journal, demo
        self.preferences = preferences or Preferences(memory=demo)
        self.controller = Controller(backend, journal, self.preferences)
        self.theme = Theme(root, self.preferences.data.get('theme', 'dark'))
        self.root.title(t('title') + (f' · {t("demo")}' if demo else ''))
        width = min(self.theme.px(1420), max(980, root.winfo_screenwidth() - self.theme.px(48)))
        height = min(self.theme.px(920), max(720, root.winfo_screenheight() - self.theme.px(80)))
        self.root.geometry(f'{width}x{height}')
        self.root.minsize(min(self.theme.px(1020), width), min(self.theme.px(700), height))
        self.root.protocol('WM_DELETE_WINDOW', self.close)
        callbacks = {
            'scan': self.refresh, 'export': self.export, 'theme': self.switch_theme,
            'admin': self.admin, 'action': self.operate, 'enroll': self.enroll,
            'copy': self.copy_path, 'toggle': self.toggle_candidate,
            'compat_enter': self.enter_compatibility, 'compat_restore': self.restore_compatibility,
            'audit_details': self.audit_details, 'audit_restore': self.restore_last,
            'errors': self.error_details,
        }
        self.view = ConsoleView(root, self.theme, self.controller, self.preferences, callbacks, demo)
        self.root.after(80, self.poll)
        self.refresh()

    @property
    def busy(self):
        return self.controller.state.busy

    @property
    def items(self):
        return [entity.source for entity in self.controller.state.entities.values()]

    def refresh(self):
        if self.controller.refresh():
            self.view.render()

    def poll(self):
        event = self.controller.poll()
        if event:
            name, error = event
            self.view.render()
            if error:
                show_text(self.root, self.theme, t('backend_error'), error)
            elif name == 'operation':
                results = self.controller.state.last_results
                title = t('operation_failed') if any('未完成' in r or '失败' in r for r in results) else t('operation_result')
                show_text(self.root, self.theme, title, '\n\n'.join(results))
            elif name == 'enroll':
                show_text(self.root, self.theme, t('enroll_title'), '\n'.join(self.controller.state.last_results))
        self.root.after(80, self.poll)

    def _execute(self, plan):
        if not ReviewDialog(self.root, self.theme, plan=plan, demo=self.demo).show():
            return
        try:
            self.controller.execute(plan)
            self.view.render()
        except (ValueError, PermissionError, RuntimeError) as exc:
            show_text(self.root, self.theme, t('backend_error'), str(exc))

    def operate(self, action, entity):
        try:
            plan = self.controller.plan(action, [entity])
        except (ValueError, PermissionError) as exc:
            show_text(self.root, self.theme, t('backend_error'), str(exc))
            return
        self._execute(plan)

    def toggle_candidate(self, entity):
        if self.controller.state.busy:
            return
        key = entity.key
        if key in self.controller.state.checked:
            self.controller.state.checked.remove(key)
        elif not entity.action_reason('disable'):
            self.controller.state.checked.add(key)
        else:
            show_text(self.root, self.theme, t('backend_error'), entity.action_reason('disable'))
        self.view.render()

    def enter_compatibility(self):
        entities = [self.controller.state.entities[key] for key in self.controller.state.checked
                    if key in self.controller.state.entities]
        try:
            plan = self.controller.plan('disable', entities, compatibility=True)
        except (ValueError, PermissionError) as exc:
            show_text(self.root, self.theme, t('backend_error'), str(exc))
            return
        self._execute(plan)

    def restore_compatibility(self):
        entities, error = self.controller.state.batch_entities()
        if error:
            show_text(self.root, self.theme, t('backend_error'), error)
            return
        try:
            plan = self.controller.plan('restore', entities, compatibility=True)
        except (ValueError, PermissionError) as exc:
            show_text(self.root, self.theme, t('backend_error'), str(exc))
            return
        self._execute(plan)

    def enroll(self, entity):
        if not ReviewDialog(self.root, self.theme, enrollment=entity).show():
            return
        if not self.controller.enroll(entity):
            show_text(self.root, self.theme, t('backend_error'), t('busy_reason'))
        self.view.render()

    def copy_path(self, path):
        self.root.clipboard_clear()
        self.root.clipboard_append(path)
        self.controller.state.last_results = [t('copied')]
        self.view.render()

    def restore_last(self):
        record = next((r for r in reversed(self.controller.state.records) if r.get('status') != 'restored'), None)
        if not record:
            show_text(self.root, self.theme, t('backend_error'), t('no_snapshot'))
            return
        name = record.get('before', {}).get('name', '')
        entity = next((e for e in self.controller.state.entities.values()
                       if e.source.name.casefold() == name.casefold() and e.snapshot_id == record.get('id')), None)
        if not entity:
            show_text(self.root, self.theme, t('backend_error'), t('audit_missing'))
            return
        self.operate('restore', entity)

    def audit_details(self, row):
        result = row.get('result', '')
        code, suggestion = error_info(result)
        body = t('result_details', name=row.get('name', row.get('before', {}).get('name', t('unknown'))),
                 action=t(row.get('action')) if row.get('action') in ('stop', 'disable', 'restore') else row.get('action', ''),
                 time=local_time(row.get('at')), snapshot=row.get('snapshot') or row.get('id') or t('record_missing_id'),
                 result=result or t('not_recorded'), code=code, suggestion=suggestion)
        show_text(self.root, self.theme, t('audit_record'), body)

    def error_details(self):
        state = self.controller.state
        sections = []
        if state.scan_error:
            sections.append(f'{t("scan_failed")}\n{state.scan_error}\n{t("scan_failed_next")}')
        if state.journal_error:
            sections.append(f'{t("journal_reason")}\n{state.journal_error}')
        if state.warnings:
            sections.append('\n'.join(state.warnings))
        if self.preferences.error:
            sections.append(t('preference_read_error', error=self.preferences.error))
        if state.last_results:
            sections.append('\n'.join(state.last_results))
        show_text(self.root, self.theme, t('error_details_title'), '\n\n'.join(sections) or t('no_errors'))

    def switch_theme(self):
        self.theme.apply('light' if self.theme.name == 'dark' else 'dark')
        self.view.repaint()
        self.preferences.data['theme'] = self.theme.name
        try:
            self.preferences.save()
        except OSError as exc:
            self.controller.state.last_results = [t('preference_error', error=exc)]
            self.view.render()

    def export(self):
        destination = filedialog.asksaveasfilename(parent=self.root, defaultextension='.json',
                                                    initialfile=t('export_name'), filetypes=[('JSON', '*.json')])
        if not destination:
            return
        try:
            data = {'version': __version__, 'demo': self.demo,
                    'components': [{key: value for key, value in asdict(item).items()
                                    if key in ('name', 'provider', 'kind', 'state', 'start', 'publisher', 'signature')}
                                   for item in self.items]}
            Path(destination).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
            self.controller.state.last_results = [t('export_ok')]
            self.view.render()
        except OSError as exc:
            show_text(self.root, self.theme, t('export_error'), str(exc))

    def admin(self):
        if self.busy:
            return
        from .windows import elevate
        try:
            elevate()
            self.root.destroy()
        except Exception as exc:
            show_text(self.root, self.theme, t('admin_error'), str(exc))

    def close(self):
        if self.busy:
            messagebox.showinfo(t('operation_result'), t('busy_close'), parent=self.root)
            return
        self.view.save_preferences()
        try:
            self.preferences.save()
        except OSError:
            pass
        self.root.destroy()


def main():
    prepare_display()
    parser = argparse.ArgumentParser(description=t('title'))
    parser.add_argument('--demo', action='store_true', help=t('demo_help'))
    parser.add_argument('--wait-instance', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    mutex = None
    if args.demo:
        from .demo import DemoBackend
        backend, journal = DemoBackend(), MemoryJournal()
    else:
        if sys.platform != 'win32':
            parser.error(t('platform_error'))
        from .windows import WindowsBackend, RegistryJournal, acquire_instance
        import time
        for attempt in range(30 if args.wait_instance else 1):
            try:
                mutex = acquire_instance()
                break
            except RuntimeError as exc:
                if args.wait_instance and attempt < 29:
                    time.sleep(.2)
                else:
                    root = tk.Tk()
                    root.withdraw()
                    messagebox.showerror(t('app_open_error'), str(exc), parent=root)
                    root.destroy()
                    return
        backend, journal = WindowsBackend(), RegistryJournal()
    root = tk.Tk()
    App(root, backend, journal, args.demo)
    root.mainloop()
    if mutex:
        import ctypes
        from ctypes import wintypes
        close = ctypes.windll.kernel32.CloseHandle
        close.argtypes = [wintypes.HANDLE]
        close(mutex)
