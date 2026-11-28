"""Non-authoritative display preferences. Never used as service configuration or trust."""
import json
import os
from pathlib import Path


class Preferences:
    def __init__(self, path=None, memory=False):
        self.path = None if memory else Path(path or Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'AntiCheatSwitchboard' / 'ui.json')
        self.data = {}
        self.error = ''
        if self.path and self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding='utf-8'))
                if not isinstance(data, dict):
                    raise ValueError('Expected object')
                self.data = data
            except (OSError, ValueError) as exc:
                self.error = str(exc)

    def save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix('.tmp')
            with temporary.open('w', encoding='utf-8') as file:
                json.dump(self.data, file, ensure_ascii=False, indent=2)
                file.flush()
                os.fsync(file.fileno())
            temporary.replace(self.path)

    def batch(self):
        value = self.data.get('compat_snapshots', [])
        return value if isinstance(value, list) and all(isinstance(i, str) for i in value) else []
