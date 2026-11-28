"""Presentation controller around existing read/control APIs; never implements service operations."""
from dataclasses import dataclass
from datetime import datetime
import queue
import threading

from ..core import Engine, rejection
from .copy import t
from .models import adapt, active_record
from .state import ViewState


@dataclass(frozen=True)
class OperationPlan:
    action: str
    entities: tuple
    compatibility: bool = False


class Controller:
    def __init__(self, backend, journal, preferences):
        self.backend, self.journal, self.preferences = backend, journal, preferences
        self.engine = Engine(backend, journal)
        self.state = ViewState(compat_ids=preferences.batch())
        self.messages = queue.Queue()
        self.job = ''

    @property
    def admin(self):
        return self.backend.is_admin()

    def submit(self, name, function):
        if self.state.busy:
            return False
        self.state.busy, self.job = True, name

        def work():
            try:
                self.messages.put((name, function(), None))
            except Exception as exc:
                self.messages.put((name, None, str(exc)))
        threading.Thread(target=work, daemon=True).start()
        return True

    def _read(self):
        data = {'scan': None, 'records': None, 'trusted': None, 'scan_error': '', 'journal_error': ''}
        try:
            data['scan'] = self.backend.scan()
        except Exception as exc:
            data['scan_error'] = str(exc)
        try:
            data['records'], data['trusted'] = self.journal.read(), self.journal.trusted()
        except Exception as exc:
            data['journal_error'] = str(exc)
        return data

    def refresh(self):
        return self.submit('scan', self._read)

    def enroll(self, entity):
        def operation():
            item = self.backend.inspect(entity.source.name)
            if (item.identity() != entity.source.identity() or item.signature != 'Valid'
                    or not item.publisher or not item.digest or item.kind == 'process'):
                raise RuntimeError(t('enroll_changed'))
            reason = rejection(item, [list(item.identity())])
            if reason:
                raise RuntimeError(reason)
            self.journal.enroll(item)
            data = self._read()
            data['results'] = [t('enroll_done')]
            return data
        return self.submit('enroll', operation)

    def plan(self, action, entities, compatibility=False):
        reason = self.state.lock_reason(self.admin)
        if reason:
            raise ValueError(reason)
        if action not in ('stop', 'disable', 'restore') or not entities:
            raise ValueError(t('no_checked'))
        if not compatibility and len(entities) != 1:
            raise ValueError(t('no_checked'))
        resolved = []
        for entity in entities:
            current = self.state.entities.get(entity.key)
            if current is None:
                raise ValueError(t('stale_reason'))
            if (current.source.identity() != entity.source.identity() or current.source.state != entity.source.state
                    or current.source.start != entity.source.start or current.snapshot_id != entity.snapshot_id):
                raise ValueError(t('stale_reason'))
            if current.action_reason(action):
                raise ValueError(current.action_reason(action))
            resolved.append(current)
        if compatibility:
            if action == 'disable':
                if {e.key for e in entities} != self.state.checked:
                    raise ValueError(t('no_checked'))
                if not self.state.checked <= {e.key for e in self.state.visible(True)}:
                    raise ValueError(t('no_checked'))
                previous, error = self.state.batch_entities()
                if previous or (self.state.compat_ids and error != t('no_batch')):
                    raise ValueError(t('has_snapshot'))
            elif action == 'restore':
                batch, error = self.state.batch_entities()
                if error or {e.key for e in batch} != {e.key for e in entities}:
                    raise ValueError(error or t('batch_drift'))
            else:
                raise ValueError(t('no_checked'))
        return OperationPlan(action, tuple(resolved), compatibility)

    def execute(self, plan):
        # Revalidate the preview immediately before dispatch; workers never access widgets.
        self.plan(plan.action, plan.entities, plan.compatibility)

        def operation():
            before = self.journal.read()
            for entity in plan.entities:
                current = self.backend.inspect(entity.source.name)
                if (current.identity() != entity.source.identity() or current.state != entity.source.state
                        or current.start != entity.source.start):
                    raise ValueError(t('stale_reason'))
            if plan.action == 'restore':
                for entity in plan.entities:
                    record = active_record(before, entity.source.name)
                    if not record or record['id'] != entity.snapshot_id:
                        raise ValueError(t('batch_drift'))
            results = self.engine.apply([e.source.name for e in plan.entities], plan.action)
            data = self._read()
            data.update(results=results, plan=plan, before_ids={r['id'] for r in before},
                        completed=datetime.now().astimezone().isoformat())
            return data
        return self.submit('operation', operation)

    def poll(self):
        try:
            name, data, error = self.messages.get_nowait()
        except queue.Empty:
            return None
        self.state.busy = False
        if error:
            if name == 'scan':
                self.state.scan_error = error
            self.state.last_results = [error]
            return name, error
        if data is None:  # enrollment uses a normal subsequent refresh
            return name, None
        state = self.state
        state.scan_error, state.journal_error = data['scan_error'], data['journal_error']
        if data['records'] is not None:
            state.records, state.trusted = data['records'], data['trusted']
        if data['scan'] is not None:
            items, state.warnings, state.virtual = data['scan']
            state.entities = {e.key: e for e in (adapt(i, state.records, state.trusted) for i in items)}
            state.last_scan = datetime.now().astimezone().strftime('%H:%M:%S')
        if name == 'enroll':
            state.last_results = data.get('results', [t('enroll_done')])
        if name == 'operation':
            plan = data['plan']
            state.last_results = data['results']
            records = data['records'] or []
            if plan.action == 'restore':
                ids = [e.snapshot_id for e in plan.entities]
            else:
                names = {e.source.name.casefold() for e in plan.entities}
                ids = [r['id'] for r in records if r['id'] not in data['before_ids'] and r['before']['name'].casefold() in names]
            state.last_action_ids = ids
            for entity in plan.entities:
                matching = [r for r in records if r['id'] in ids and r['before']['name'].casefold() == entity.source.name.casefold()]
                record = matching[-1] if matching else {}
                result_text = '\n'.join(v for v in data['results'] if v.startswith(entity.source.name + '：')) or '\n'.join(data['results'])
                state.session_events.append({'at': data['completed'], 'name': entity.source.name, 'action': plan.action,
                                             'snapshot': record.get('id', ''), 'status': record.get('status', 'failed'),
                                             'result': result_text})
            if plan.compatibility and plan.action == 'disable':
                state.compat_ids = ids
                self.preferences.data['compat_snapshots'] = ids
                try:
                    self.preferences.save()
                except OSError as exc:
                    state.last_results.append(t('preference_error', error=exc))
            elif plan.compatibility and plan.action == 'restore':
                active_ids = {r.get('id') for r in records if r.get('status') != 'restored'}
                if not active_ids.intersection(state.compat_ids):
                    state.compat_ids = []
                    self.preferences.data['compat_snapshots'] = []
                    try:
                        self.preferences.save()
                    except OSError as exc:
                        state.last_results.append(t('preference_error', error=exc))
        state.trim_checked()
        return name, None
