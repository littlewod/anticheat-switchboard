"""UI state only: does not invent missing scan results or rewrite historical records."""
from dataclasses import dataclass, field
from .models import adapt
from .copy import t


@dataclass
class ViewState:
    entities: dict = field(default_factory=dict)
    records: list = field(default_factory=list)
    trusted: list = field(default_factory=list)
    virtual: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    busy: bool = False
    scan_error: str = ''
    journal_error: str = ''
    last_scan: str = ''
    query: str = ''
    kind: str = ''
    status: str = ''
    conflict: str = ''
    checked: set = field(default_factory=set)
    compat_ids: list = field(default_factory=list)
    last_action_ids: list = field(default_factory=list)
    last_results: list = field(default_factory=list)
    session_events: list = field(default_factory=list)

    def visible(self, compat=False):
        query = self.query.casefold().strip()
        return [e for e in self.entities.values()
                if (not compat or e.conflict != 'none')
                and (not self.kind or e.source.kind == self.kind)
                and (not self.status or ((e.failed or e.source.state == 'Error') if self.status == 'Error' else e.source.state == self.status))
                and (not self.conflict or e.conflict == self.conflict)
                and (not query or query in f'{e.product} {e.source.name} {e.source.path} {e.source.display}'.casefold())]

    def trim_checked(self):
        self.checked.intersection_update(e.key for e in self.visible(True) if not e.action_reason('disable'))

    def lock_reason(self, admin):
        if self.busy:
            return t('busy_reason')
        if not admin:
            return t('permission_hint')
        if self.scan_error or not self.last_scan:
            return t('stale_reason')
        if self.journal_error:
            return t('journal_reason')
        return ''

    def batch_entities(self):
        records = {r['id']: r for r in self.records}
        found = []
        for snapshot_id in self.compat_ids:
            record = records.get(snapshot_id)
            if record is None:
                return [], t('batch_drift')
            if record.get('status') == 'restored':
                continue
            entity = next((e for e in self.entities.values() if e.source.kind != 'process'
                           and e.source.name.casefold() == record['before']['name'].casefold()), None)
            if entity is None:
                return [], t('batch_missing')
            if entity.snapshot_id != snapshot_id:
                return [], t('batch_drift')
            found.append(entity)
        return found, '' if found else t('no_batch')

    def mode(self):
        if self.scan_error or self.journal_error or not self.last_scan:
            return t('unverified_mode'), 'warning'
        if not self.compat_ids:
            return t('standard'), 'muted'
        entities, reason = self.batch_entities()
        if reason == t('no_batch'):
            return t('standard'), 'muted'
        if reason or any(e.source.state != 'Stopped' or e.source.start != 4 or e.failed for e in entities):
            return t('pending_mode'), 'warning'
        return t('compatible'), 'success'
