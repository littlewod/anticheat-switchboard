"""One presentation Entity shared by all views. No persisted backend fields are changed."""
from dataclasses import dataclass
from datetime import datetime
import ntpath
import re

from ..catalog import PROVIDERS, reviewed_message_transfer
from ..core import Component, rejection, stop_rejection
from .copy import t, KINDS, STATES, STARTS

PRODUCTS = {p.key: p.title for p in PROVIDERS}


def entity_key(component):
    suffix = f':{component.pid}' if component.kind == 'process' else ''
    return f'{component.kind}:{component.name.casefold()}{suffix}'


def active_record(records, name):
    return next((r for r in reversed(records) if r.get('before', {}).get('name', '').casefold() == name.casefold()
                 and r.get('status') != 'restored'), None)


def conflict_kind(component):
    if component.kind != 'driver':
        return 'none'
    if (component.provider, component.name.casefold()) in {
        ('perfect', 'messagetransfer'), ('ace', 'ace-base'), ('ace', 'ace-game')
    }:
        return 'reported'
    return 'possible'


@dataclass(frozen=True)
class Entity:
    source: Component
    key: str
    product: str
    conflict: str
    blocked: str
    stop_blocked: str
    snapshot_id: str | None
    restart_notice: str
    latest_result: str
    failed: bool
    snapshot_changed: bool

    @property
    def state_text(self):
        return STATES.get(self.source.state, STATES['Unknown'])

    @property
    def tone(self):
        return {'Running': 'success', 'Stopped': 'muted', 'Error': 'error', 'Unknown': 'muted'}.get(self.source.state, 'warning')

    @property
    def kind_text(self):
        return KINDS[self.source.kind]

    @property
    def conflict_text(self):
        return t({'none': 'no_conflict', 'reported': 'reported', 'possible': 'possible'}[self.conflict])

    @property
    def start_text(self):
        return '—' if self.source.kind == 'process' else STARTS.get(self.source.start, t('unknown'))

    def action_reason(self, action):
        if self.blocked:
            return self.blocked
        if action == 'restore':
            if self.snapshot_changed:
                return t('changed_identity')
            return '' if self.snapshot_id else t('no_snapshot')
        if self.snapshot_id:
            return t('has_snapshot')
        if action == 'stop':
            return self.stop_blocked or (t('no_change') if self.source.state == 'Stopped' else '')
        if self.source.start == 4 and self.source.state == 'Stopped':
            return t('no_change')
        return ''

    def reboot_for(self, action):
        if self.source.kind != 'driver':
            return t('restart_no')
        if reviewed_message_transfer(self.source):
            return t('restart_maybe')
        return t('restart_restore' if action == 'restore' else 'restart_yes')


def adapt(component, records, trusted):
    record = active_record(records, component.name) if component.kind != 'process' else None
    latest = next((r for r in reversed(records) if r.get('before', {}).get('name', '').casefold() == component.name.casefold()), {})
    notice = ''
    if component.kind == 'driver':
        if component.start == 4 and component.state == 'Running':
            notice = t('needs_reboot')
        elif (latest.get('status') == 'restored' and latest.get('before', {}).get('state') == 'Running'
              and component.state != 'Running'):
            notice = t('reboot_check')
    snapshot_changed = False
    if record:
        try:
            snapshot_changed = Component(**record['before']).identity() != component.identity()
        except (KeyError, TypeError):
            snapshot_changed = True
    return Entity(component, entity_key(component), PRODUCTS.get(component.provider, component.provider),
                  conflict_kind(component), rejection(component, trusted), stop_rejection(component),
                  record.get('id') if record else None, notice, latest.get('result', ''),
                  latest.get('status') == 'failed', snapshot_changed)


def shorten_path(path, limit=52):
    if len(path) <= limit:
        return path
    tail = ntpath.basename(path)
    if len(tail) > limit - 8:
        return path[:max(3, limit // 3)] + '…' + path[-(limit - max(3, limit // 3) - 1):]
    return path[:max(3, limit - len(tail) - 2)] + '…\\' + tail


def local_time(value):
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone().strftime('%m-%d %H:%M:%S')
    except (ValueError, AttributeError):
        return value or t('not_recorded')


def error_info(message):
    match = re.search(r'\[(?:WinError|Error|错误)\s+(\d+)\]', message, re.I)
    code = match.group(1) if match else t('not_recorded')
    if code == '5':
        suggestion = t('suggest_access')
    elif code == '1060':
        suggestion = t('suggest_missing')
    elif code in ('1051', '1061'):
        suggestion = t('suggest_busy')
    elif code == '1053' or '超时' in message:
        suggestion = t('suggest_timeout')
    elif '身份' in message or '文件已变化' in message:
        suggestion = t('suggest_changed')
    else:
        suggestion = t('suggest_default')
    return code, suggestion
