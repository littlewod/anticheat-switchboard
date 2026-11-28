"""Composable Tk views for the console. No backend operation is implemented here."""
from collections import defaultdict
import tkinter as tk
from tkinter import ttk

from .copy import KINDS, SIGNATURES, STATES, t
from .models import error_info, local_time, shorten_path
from .widgets import ScrollFrame, Tooltip, status_icon


KIND_ORDER = {'process': 0, 'service': 1, 'driver': 2}
FILTER_KINDS = [(t('kind_filter'), ''), (KINDS['process'], 'process'),
                (KINDS['service'], 'service'), (KINDS['driver'], 'driver')]
FILTER_STATES = [(t('status_filter'), ''), (STATES['Running'], 'Running'), (STATES['Stopped'], 'Stopped'),
                 (STATES['Error'], 'Error'), (STATES['Unknown'], 'Unknown')]
FILTER_CONFLICTS = [(t('conflict_filter'), ''), (t('reported'), 'reported'),
                    (t('possible'), 'possible'), (t('no_conflict'), 'none')]


class EntityTable(ttk.Frame):
    """Grouped entity table. Compatibility selection is a separate checkbox state."""
    def __init__(self, parent, theme, preferences, compatibility, on_select, on_toggle):
        super().__init__(parent, style='Panel.TFrame')
        self.theme, self.preferences = theme, preferences
        self.compatibility = compatibility
        self.on_select, self.on_toggle = on_select, on_toggle
        self.entities, self.images = {}, {}
        columns = ('name', 'kind', 'start', 'conflict', 'path')
        self.tree = ttk.Treeview(self, columns=columns, show='tree headings', selectmode='browse')
        self.tree.heading('#0', text=t('product_state'), anchor='w')
        for column, label in [('name', t('name')), ('kind', t('kind')), ('start', t('start')),
                              ('conflict', t('conflict')), ('path', t('path'))]:
            self.tree.heading(column, text=label, anchor='w')
        defaults = {'#0': 245, 'name': 225, 'kind': 92, 'start': 92, 'conflict': 108, 'path': 330}
        saved = preferences.data.get('columns', {}) if isinstance(preferences.data.get('columns', {}), dict) else {}
        for column, width in defaults.items():
            value = saved.get(column, width)
            self.tree.column(column, width=theme.px(max(64, int(value))), minwidth=theme.px(64), stretch=column in ('name', 'path'))
        self.tree.tag_configure('group', font=theme.fonts['heading'])
        self.tree.tag_configure('muted', foreground=theme.c['muted'])
        self.tree.pack(side='left', fill='both', expand=True)
        yscroll = ttk.Scrollbar(self, orient='vertical', command=self.tree.yview)
        xscroll = ttk.Scrollbar(self, orient='horizontal', command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        yscroll.pack(side='right', fill='y')
        xscroll.pack(side='bottom', fill='x')
        self.empty = ttk.Label(self, style='Panel.muted.TLabel', justify='center', anchor='center')
        self.tree.bind('<<TreeviewSelect>>', self._select)
        self.tree.bind('<Return>', self._select)
        self.tree.bind('<space>', self._space)
        self.tree.bind('<Button-1>', self._click, add='+')
        self.tree.bind('<Double-1>', self._double, add='+')
        Tooltip(self.tree, theme, self._tooltip)

    def _entity(self):
        selected = self.tree.selection()
        return self.entities.get(selected[0]) if selected else None

    def _select(self, event=None):
        entity = self._entity()
        if entity:
            self.on_select(entity)

    def _space(self, event=None):
        entity = self._entity()
        if self.compatibility and entity:
            self.on_toggle(entity)
            return 'break'

    def _double(self, event):
        if self.compatibility and self.tree.identify_row(event.y) in self.entities:
            self._space()

    def _click(self, event):
        if not self.compatibility or self.tree.identify_column(event.x) != '#0':
            return
        key = self.tree.identify_row(event.y)
        entity = self.entities.get(key)
        if entity:
            self.tree.selection_set(key)
            self.on_toggle(entity)

    def _tooltip(self):
        entity = self._entity()
        if not entity:
            return ''
        return f'{entity.source.path or t("no_path")}\n{entity.state_text} · {entity.conflict_text}'

    def render(self, entities, checked=frozenset(), selected='', loading=False, empty_text=''):
        self.tree.delete(*self.tree.get_children())
        self.entities, self.images = {}, {}
        self.empty.place_forget()
        if loading and not entities:
            for index in range(5):
                self.tree.insert('', 'end', iid=f'loading:{index}', text=t('loading_row'),
                                 values=('············', '····', '····', '····', '··············'), tags=('muted',))
            return
        if not entities:
            self.empty.configure(text=empty_text)
            self.empty.place(relx=.5, rely=.5, anchor='center')
            return
        groups = defaultdict(list)
        for entity in entities:
            groups[entity.product].append(entity)
        collapsed = set(self.preferences.data.get('collapsed_groups', []))
        for group_index, product in enumerate(sorted(groups)):
            values = sorted(groups[product], key=lambda e: (KIND_ORDER.get(e.source.kind, 9), e.source.display.casefold()))
            group_id = f'group:{group_index}'
            self.tree.insert('', 'end', iid=group_id, text=t('group_count', product=product, count=len(values)),
                             open=product not in collapsed, tags=('group',))
            for entity in values:
                self.entities[entity.key] = entity
                icon = status_icon(self.theme, entity.tone)
                self.images[entity.key] = icon
                mark = ('☑  ' if entity.key in checked else '☐  ') if self.compatibility else ''
                self.tree.insert(group_id, 'end', iid=entity.key, text=mark + entity.state_text, image=icon,
                                 values=(entity.source.display or entity.source.name, entity.kind_text,
                                         entity.start_text, entity.conflict_text,
                                         shorten_path(entity.source.path or t('no_path'))))
        if selected in self.entities:
            self.tree.selection_set(selected)
            self.tree.see(selected)

    def save_preferences(self):
        columns = {}
        for column in ('#0', 'name', 'kind', 'start', 'conflict', 'path'):
            columns[column] = max(64, round(self.tree.column(column, 'width') / self.theme.scale))
        self.preferences.data['columns'] = columns
        collapsed = []
        for item in self.tree.get_children():
            if item.startswith('group:') and not self.tree.item(item, 'open'):
                text = self.tree.item(item, 'text')
                collapsed.append(text.rsplit('  ·  ', 1)[0])
        self.preferences.data['collapsed_groups'] = collapsed


class DetailsPanel(ScrollFrame):
    def __init__(self, parent, theme, compatibility, on_action, on_enroll, on_copy):
        super().__init__(parent, theme)
        self.compatibility = compatibility
        self.on_action, self.on_enroll, self.on_copy = on_action, on_enroll, on_copy
        self.current = None

    def _clear(self):
        for child in self.body.winfo_children():
            child.destroy()

    def _label(self, text, style='Panel.TLabel', **kwargs):
        label = ttk.Label(self.body, text=text, style=style, wraplength=self.theme.px(310), justify='left', **kwargs)
        label.pack(fill='x', padx=16, pady=(0, 6), anchor='w')
        return label

    def _field(self, name, value, mono=False):
        self._label(name, 'Panel.muted.TLabel')
        style = 'Mono.TLabel' if mono else 'Panel.TLabel'
        self._label(value or t('unknown'), style)

    def render(self, entity, locked_reason=''):
        self.current = entity
        self._clear()
        self._label(t('details'), 'Panel.Heading.TLabel')
        if not entity:
            self._label(t('details_empty'), 'Panel.muted.TLabel')
            return
        c = entity.source
        self._label(c.display or c.name, 'Panel.Heading.TLabel')
        self._label(f'{entity.product}  ·  {entity.kind_text}')
        self._label(entity.state_text, f'Panel.{entity.tone}.TLabel')
        if entity.restart_notice:
            self._label(entity.restart_notice, 'Panel.warning.TLabel')
        ttk.Separator(self.body).pack(fill='x', padx=16, pady=(8, 14))
        self._field(t('identity'), c.name, True)
        self._field(t('start'), entity.start_text)
        self._field(t('path'), c.path or t('no_path'), True)
        if c.path:
            ttk.Button(self.body, text=t('copy_path'), command=lambda: self.on_copy(c.path)).pack(anchor='w', padx=16, pady=(0, 12))
        self._field(t('publisher'), c.publisher or t('not_recorded'))
        self._field(t('signature'), SIGNATURES.get(c.signature, c.signature or t('unknown')))
        if c.pid:
            self._field(t('pid'), str(c.pid), True)
        self._field(t('digest'), c.digest or t('not_recorded'), True)
        self._field(t('conflict'), entity.conflict_text)
        explanation = t({'reported': 'conflict_reported', 'possible': 'conflict_possible', 'none': 'conflict_none'}[entity.conflict])
        self._label(explanation, 'Panel.muted.TLabel')
        if entity.conflict == 'reported':
            self._label(t('conflict_source'), 'Panel.muted.TLabel')
        self._field(t('impact'), t('impact_text', product=entity.product))
        self._field(t('dependency'), t('dependency_text'))
        self._field(t('policy'), entity.blocked or t('allowed'))
        self._field(t('snapshot'), entity.snapshot_id or t('no_snapshot'), True)
        if entity.latest_result:
            self._field(t('last_result'), entity.latest_result)
        if self.compatibility:
            return
        ttk.Separator(self.body).pack(fill='x', padx=16, pady=(8, 14))
        bar = ttk.Frame(self.body, style='Panel.TFrame')
        bar.pack(fill='x', padx=16, pady=(0, 16))
        for action in ('stop', 'disable', 'restore'):
            reason = locked_reason or entity.action_reason(action)
            button = ttk.Button(bar, text=t(action), command=lambda a=action: self.on_action(a, entity))
            button.pack(fill='x', pady=(0, 6))
            if reason:
                button.state(['disabled'])
                Tooltip(button, self.theme, reason)
        if entity.blocked and c.kind != 'process' and c.signature == 'Valid' and c.publisher and c.digest:
            enroll = ttk.Button(bar, text=t('enroll'), command=lambda: self.on_enroll(entity))
            enroll.pack(fill='x', pady=(6, 0))
            if locked_reason:
                enroll.state(['disabled'])
                Tooltip(enroll, self.theme, locked_reason)


class AuditPanel(ttk.Frame):
    def __init__(self, parent, theme, on_details, on_restore):
        super().__init__(parent, style='Panel.TFrame', padding=(16, 12))
        self.theme, self.on_details, self.on_restore = theme, on_details, on_restore
        head = ttk.Frame(self, style='Panel.TFrame')
        head.pack(fill='x', pady=(0, 8))
        ttk.Label(head, text=t('audit'), style='Panel.Heading.TLabel').pack(side='left')
        ttk.Label(head, text=t('audit_hint'), style='Panel.muted.TLabel').pack(side='left', padx=12)
        self.details = ttk.Button(head, text=t('audit_record'), command=self._details)
        self.details.pack(side='right')
        self.restore = ttk.Button(head, text=t('audit_restore_last'), command=on_restore)
        self.restore.pack(side='right', padx=(0, 8))
        columns = ('time', 'target', 'action', 'result', 'snapshot', 'error')
        self.tree = ttk.Treeview(self, columns=columns, show='tree headings', height=5, selectmode='browse')
        self.tree.heading('#0', text='')
        self.tree.column('#0', width=26, stretch=False)
        for column, label, width in [('time', t('audit_time'), 130), ('target', t('audit_target'), 180),
                                     ('action', t('audit_action'), 90), ('result', t('audit_result'), 170),
                                     ('snapshot', t('audit_snapshot'), 150), ('error', t('audit_error'), 250)]:
            self.tree.heading(column, text=label, anchor='w')
            self.tree.column(column, width=theme.px(width), minwidth=theme.px(70), stretch=column in ('result', 'error'))
        self.tree.pack(side='left', fill='both', expand=True)
        scrollbar = ttk.Scrollbar(self, orient='vertical', command=self.tree.yview)
        scrollbar.pack(side='right', fill='y')
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.rows = {}
        self.tree.bind('<Double-1>', lambda _: self._details())
        self.tree.bind('<Return>', lambda _: self._details())

    def _details(self):
        selected = self.tree.selection()
        if selected and selected[0] in self.rows:
            self.on_details(self.rows[selected[0]])

    def render(self, state, can_restore):
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        if not state.session_events and not state.records:
            self.tree.insert('', 'end', text='', values=('', t('audit_empty'), '', '', '', ''))
        if state.session_events:
            parent = self.tree.insert('', 'end', text='', values=('', t('session'), '', '', '', ''), open=True, tags=('group',))
            for index, event in enumerate(reversed(state.session_events)):
                code, suggestion = error_info(event.get('result', ''))
                status = event.get('status', 'failed')
                diagnostic = f'{code} · {suggestion}' if status in ('failed', 'prepared') else t('not_applicable')
                row = f'session:{index}'
                values = (local_time(event.get('at')), event.get('name'), t(event.get('action')),
                          t(status) if status in ('prepared', 'applied', 'failed', 'restored') else status,
                          event.get('snapshot') or t('record_missing_id'), diagnostic)
                self.tree.insert(parent, 'end', iid=row, values=values)
                self.rows[row] = dict(event, kind='session')
        if state.records:
            parent = self.tree.insert('', 'end', text='', values=('', t('history'), '', '', '', ''), open=True, tags=('group',))
            for index, record in enumerate(reversed(state.records)):
                before = record.get('before', {})
                code, suggestion = error_info(record.get('result', ''))
                status = record.get('status', 'failed')
                diagnostic = f'{code} · {suggestion}' if status in ('failed', 'prepared') else t('not_applicable')
                row = f'history:{index}'
                values = (local_time(record.get('at')), before.get('name', t('unknown')),
                          t(record.get('action')) if record.get('action') in ('stop', 'disable', 'restore') else record.get('action', ''),
                          t(status) if status in ('prepared', 'applied', 'failed', 'restored') else status,
                          record.get('id', t('record_missing_id')), diagnostic)
                self.tree.insert(parent, 'end', iid=row, values=values)
                self.rows[row] = dict(record, name=before.get('name', ''), snapshot=record.get('id', ''), kind='history')
        self.restore.configure(state='normal' if can_restore else 'disabled')


class ConsoleView:
    def __init__(self, root, theme, controller, preferences, callbacks, demo=False):
        self.root, self.theme, self.controller, self.preferences = root, theme, controller, preferences
        self.callbacks, self.demo = callbacks, demo
        self.selected = {'main': '', 'compat': ''}
        self.details_visible = bool(preferences.data.get('details_visible', True))
        self._build()

    def _build(self):
        p = self.theme.px
        header = ttk.Frame(self.root, padding=(p(20), p(14), p(20), p(10)))
        header.pack(fill='x')
        title = ttk.Frame(header)
        title.pack(fill='x')
        ttk.Label(title, text=t('brand'), style='Title.TLabel').pack(side='left')
        ttk.Label(title, text=t('subtitle'), style='muted.TLabel').pack(side='left', padx=12)
        self.scan = ttk.Button(title, text=t('scan'), command=self.callbacks['scan'], style='Primary.TButton')
        self.scan.pack(side='right')
        ttk.Button(title, text=t('export'), command=self.callbacks['export']).pack(side='right', padx=(0, 8))
        self.errors = ttk.Button(title, text=t('errors'), command=self.callbacks['errors'])
        self.errors.pack(side='right', padx=(0, 8))
        self.theme_button = ttk.Button(title, command=self.callbacks['theme'])
        self.theme_button.pack(side='right', padx=(0, 8))
        self.details_button = ttk.Button(title, text=t('details_toggle'), command=self.toggle_details)
        self.details_button.pack(side='right', padx=(0, 8))
        status = ttk.Frame(header, style='Raised.TFrame', padding=(p(12), p(10)))
        status.pack(fill='x', pady=(12, 0))
        self.mode = ttk.Label(status, style='Raised.Heading.TLabel')
        self.mode.pack(side='left')
        self.permission = ttk.Label(status, style='Raised.TLabel')
        self.permission.pack(side='left', padx=(20, 0))
        self.admin = ttk.Button(status, text=t('elevate'), command=self.callbacks['admin'])
        self.admin.pack(side='left', padx=(8, 0))
        self.metrics = ttk.Label(status, style='Raised.TLabel')
        self.metrics.pack(side='left', padx=(20, 0))
        self.last_scan = ttk.Label(status, style='Raised.muted.TLabel')
        self.last_scan.pack(side='right')
        self.environment = ttk.Label(header, style='muted.TLabel')
        self.environment.pack(fill='x', pady=(8, 0))
        self.notice = ttk.Label(header, style='warning.TLabel')
        self.notice.pack(fill='x', pady=(4, 0))

        filters = ttk.Frame(self.root, padding=(p(20), p(2), p(20), p(10)))
        filters.pack(fill='x')
        ttk.Label(filters, text=t('search'), style='muted.TLabel').pack(side='left', padx=(0, 8))
        self.query = tk.StringVar()
        self.search = ttk.Entry(filters, textvariable=self.query, width=32)
        self.search.pack(side='left')
        self.search.insert(0, '')
        self.kind = tk.StringVar(value=FILTER_KINDS[0][0])
        self.status = tk.StringVar(value=FILTER_STATES[0][0])
        self.conflict = tk.StringVar(value=FILTER_CONFLICTS[0][0])
        for variable, values in [(self.kind, FILTER_KINDS), (self.status, FILTER_STATES), (self.conflict, FILTER_CONFLICTS)]:
            combo = ttk.Combobox(filters, textvariable=variable, values=[v[0] for v in values], state='readonly', width=14)
            combo.pack(side='left', padx=(8, 0))
            combo.bind('<<ComboboxSelected>>', lambda _: self._filters())
        self.count = ttk.Label(filters, style='muted.TLabel')
        self.count.pack(side='right')
        self.query.trace_add('write', lambda *_: self._filters())

        vertical = ttk.Panedwindow(self.root, orient='vertical')
        vertical.pack(fill='both', expand=True, padx=p(20), pady=(0, p(14)))
        self.notebook = ttk.Notebook(vertical)
        vertical.add(self.notebook, weight=4)
        self.main_tab = ttk.Frame(self.notebook, style='Panel.TFrame')
        self.compat_tab = ttk.Frame(self.notebook, style='Panel.TFrame')
        self.notebook.add(self.main_tab, text=t('all_tab'))
        self.notebook.add(self.compat_tab, text=t('compat_tab'))
        self.main_pane = ttk.Panedwindow(self.main_tab, orient='horizontal')
        self.main_pane.pack(fill='both', expand=True)
        self.main_table = EntityTable(self.main_pane, self.theme, self.preferences, False,
                                      lambda e: self._select('main', e), lambda e: None)
        self.main_details = DetailsPanel(self.main_pane, self.theme, False, self.callbacks['action'],
                                         self.callbacks['enroll'], self.callbacks['copy'])
        self.main_pane.add(self.main_table, weight=4)
        self.main_pane.add(self.main_details, weight=1)

        compat_head = ttk.Frame(self.compat_tab, style='Panel.TFrame', padding=(16, 12))
        compat_head.pack(fill='x')
        copy = ttk.Frame(compat_head, style='Panel.TFrame')
        copy.pack(side='left', fill='x', expand=True)
        ttk.Label(copy, text=t('compat_title'), style='Panel.Heading.TLabel').pack(anchor='w')
        ttk.Label(copy, text=t('compat_intro'), style='Panel.muted.TLabel').pack(anchor='w', pady=(4, 0))
        ttk.Label(copy, text=t('compat_scope'), style='Panel.muted.TLabel').pack(anchor='w', pady=(2, 0))
        self.restore_compat = ttk.Button(compat_head, text=t('restore_play'), command=self.callbacks['compat_restore'])
        self.restore_compat.pack(side='right')
        self.enter_compat = ttk.Button(compat_head, text=t('enter_compat'), command=self.callbacks['compat_enter'], style='Primary.TButton')
        self.enter_compat.pack(side='right', padx=(0, 8))
        self.compat_count = ttk.Label(compat_head, style='Panel.muted.TLabel')
        self.compat_count.pack(side='right', padx=12)
        self.compat_pane = ttk.Panedwindow(self.compat_tab, orient='horizontal')
        self.compat_pane.pack(fill='both', expand=True)
        self.compat_table = EntityTable(self.compat_pane, self.theme, self.preferences, True,
                                        lambda e: self._select('compat', e), self.callbacks['toggle'])
        self.compat_details = DetailsPanel(self.compat_pane, self.theme, True, self.callbacks['action'],
                                           self.callbacks['enroll'], self.callbacks['copy'])
        self.compat_pane.add(self.compat_table, weight=4)
        self.compat_pane.add(self.compat_details, weight=1)
        self.audit = AuditPanel(vertical, self.theme, self.callbacks['audit_details'], self.callbacks['audit_restore'])
        vertical.add(self.audit, weight=1)
        if not self.details_visible:
            self._hide_details()
        self.notebook.bind('<<NotebookTabChanged>>', lambda _: self.render())
        self.root.bind('<Control-f>', lambda _: self.search.focus_set())
        self.root.bind('<F5>', lambda _: self.callbacks['scan']())

    def _filters(self):
        state = self.controller.state
        state.query = self.query.get()
        state.kind = dict(FILTER_KINDS).get(self.kind.get(), '')
        state.status = dict(FILTER_STATES).get(self.status.get(), '')
        state.conflict = dict(FILTER_CONFLICTS).get(self.conflict.get(), '')
        state.trim_checked()
        self.render()

    def _select(self, tab, entity):
        self.selected[tab] = entity.key
        locked = self.controller.state.lock_reason(self.controller.admin)
        (self.main_details if tab == 'main' else self.compat_details).render(entity, locked)

    def _hide_details(self):
        for pane, details in [(self.main_pane, self.main_details), (self.compat_pane, self.compat_details)]:
            try:
                pane.forget(details)
            except tk.TclError:
                pass

    def toggle_details(self):
        self.details_visible = not self.details_visible
        if self.details_visible:
            for pane, details in [(self.main_pane, self.main_details), (self.compat_pane, self.compat_details)]:
                try:
                    pane.add(details, weight=1)
                except tk.TclError:
                    pass
        else:
            self._hide_details()
        self.preferences.data['details_visible'] = self.details_visible

    def render(self):
        state = self.controller.state
        mode, tone = state.mode()
        self.mode.configure(text=mode, style=f'Raised.{tone}.TLabel')
        is_admin = self.controller.admin
        self.permission.configure(text=t('demo_permission') if self.demo else t('admin' if is_admin else 'readonly'))
        if self.demo or is_admin:
            self.admin.pack_forget()
        elif not self.admin.winfo_manager():
            self.admin.pack(side='left', padx=(8, 0), after=self.permission)
        values = list(state.entities.values())
        drivers = sum(e.source.kind == 'driver' and e.source.state == 'Running' for e in values)
        processes = sum(e.source.kind == 'process' and e.source.state == 'Running' for e in values)
        services = sum(e.source.kind == 'service' for e in values)
        self.metrics.configure(text=t('metrics', drivers=drivers, processes=processes, services=services))
        self.last_scan.configure(text=t('last_scan', time=state.last_scan) if state.last_scan else t('never_scan'))
        vm = t('vm_found', names='、'.join(state.virtual)) if state.virtual else t('vm_none')
        self.environment.configure(text=f'{vm}    ·    {t("hyperv")}    ·    {t("vm_scope")}')
        notice_tone = 'muted'
        if state.busy:
            notice = t('scan_old') if state.entities else t('scan_initial')
            notice_tone = 'warning'
        elif state.scan_error:
            notice = f'{t("scan_failed")} · {t("scan_failed_next")}'
            notice_tone = 'error'
        elif state.warnings:
            notice = t('partial_scan', count=len(state.warnings))
            notice_tone = 'warning'
        elif state.journal_error:
            notice = t('journal_reason')
            notice_tone = 'error'
        elif self.preferences.error:
            notice = t('preference_read_error', error=self.preferences.error)
            notice_tone = 'warning'
        elif not is_admin and not self.demo:
            notice = t('permission_hint')
            notice_tone = 'warning'
        elif state.last_results:
            failed = any('未完成' in result or '失败' in result for result in state.last_results)
            notice = t('operation_failed') if failed else t('operation_done')
            notice_tone = 'error' if failed else 'success'
        elif state.entities and all(e.source.state == 'Stopped' for e in state.entities.values()):
            notice = f'{t("all_stopped")} · {t("all_stopped_hint")}'
        else:
            notice = t('scan_ok') if state.last_scan else t('scan_initial')
            notice_tone = 'success' if state.last_scan else 'muted'
        self.notice.configure(text=notice, style=f'{notice_tone}.TLabel')
        has_details = bool(state.scan_error or state.journal_error or state.warnings or self.preferences.error or state.last_results)
        if has_details and not self.errors.winfo_manager():
            self.errors.pack(side='right', padx=(0, 8), before=self.theme_button)
        elif not has_details and self.errors.winfo_manager():
            self.errors.pack_forget()
        self.scan.configure(state='disabled' if state.busy else 'normal')
        main = state.visible(False)
        compat = state.visible(True)
        if not state.entities and state.last_scan:
            main_empty = f'{t("empty")}\n{t("empty_hint")}'
        elif state.entities and not main:
            main_empty = t('empty_filter')
        elif state.entities and all(e.source.state == 'Stopped' for e in state.entities.values()):
            main_empty = f'{t("all_stopped")}\n{t("all_stopped_hint")}'
        else:
            main_empty = t('no_results')
        compat_empty = t('compat_empty') if not state.entities or not state.query else t('empty_filter')
        self.main_table.render(main, selected=self.selected['main'], loading=state.busy and not state.last_scan, empty_text=main_empty)
        self.compat_table.render(compat, state.checked, self.selected['compat'], state.busy and not state.last_scan, compat_empty)
        main_entity = state.entities.get(self.selected['main'])
        compat_entity = state.entities.get(self.selected['compat'])
        locked = state.lock_reason(is_admin)
        self.main_details.render(main_entity, locked)
        self.compat_details.render(compat_entity, locked)
        shown = len(compat) if self.notebook.index('current') == 1 else len(main)
        total = sum(e.conflict != 'none' for e in state.entities.values()) if self.notebook.index('current') == 1 else len(state.entities)
        self.count.configure(text=t('filter_count', shown=shown, total=total))
        self.compat_count.configure(text=t('compat_checked', count=len(state.checked)))
        batch, batch_error = state.batch_entities()
        self.enter_compat.configure(state='normal' if state.checked and not locked else 'disabled')
        self.restore_compat.configure(state='normal' if batch and not batch_error and not locked else 'disabled')
        self.audit.render(state, bool(any(r.get('status') != 'restored' for r in state.records)) and not locked)
        self.theme_button.configure(text=t('light' if self.theme.name == 'dark' else 'dark'))

    def repaint(self):
        self.main_table.tree.tag_configure('muted', foreground=self.theme.c['muted'])
        self.compat_table.tree.tag_configure('muted', foreground=self.theme.c['muted'])
        self.main_details.paint()
        self.compat_details.paint()
        self.render()

    def save_preferences(self):
        self.main_table.save_preferences()
        self.preferences.data['theme'] = self.theme.name
        self.preferences.data['details_visible'] = self.details_visible
