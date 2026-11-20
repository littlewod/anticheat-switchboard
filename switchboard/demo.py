"""Isolated fixtures: demo never imports the Windows backend."""
from contextlib import contextmanager
from dataclasses import replace
from .core import Component
from .catalog import PERFECT_MESSAGE_TRANSFER_PUBLISHER


class DemoBackend:
    def __init__(self):
        self.items = [
            Component("AntiCheatExpert Service", "AntiCheatExpert Service", "ace", "service", r"C:\Program Files\AntiCheatExpert\SGuardSvc64.exe", '"C:\\Program Files\\AntiCheatExpert\\SGuardSvc64.exe"', "Running", 2,
                      "Tencent Technology (Shenzhen) Company Limited", "Valid", "DEMO", pid=4200),
            Component("ACE-BASE", "ACE Base Driver", "ace", "driver", r"C:\Windows\System32\drivers\ACE-BASE.sys", r"\SystemRoot\System32\drivers\ACE-BASE.sys", "Running", 3,
                      "Tencent Technology (Shenzhen) Company Limited", "Valid", "DEMO", service_type=1),
            Component("MessageTransfer", "MessageTransfer", "perfect", "driver", r"C:\Windows\System32\drivers\MessageTransfer.sys", r"\SystemRoot\System32\drivers\MessageTransfer.sys", "Running", 2,
                      PERFECT_MESSAGE_TRANSFER_PUBLISHER, "Valid", "DEMO", service_type=2, controls_accepted=1),
            Component("EasyAntiCheat_EOS", "Easy Anti-Cheat (Epic Online Services)", "eac", "service", r"C:\Program Files\EasyAntiCheat_EOS\EasyAntiCheat_EOS.exe", '"C:\\Program Files\\EasyAntiCheat_EOS\\EasyAntiCheat_EOS.exe"', "Stopped", 3,
                      "EasyAntiCheat Oy", "Valid", "DEMO"),
            Component("vgk", "Vanguard kernel driver", "vanguard", "driver", r"C:\Program Files\Riot Vanguard\vgk.sys", '"C:\\Program Files\\Riot Vanguard\\vgk.sys"', "Running", 0,
                      "Riot Games, Inc.", "Valid", "DEMO", service_type=1),
            Component("SGuardSvc64.exe", "SGuardSvc64.exe", "ace", "process", r"C:\Program Files\AntiCheatExpert\SGuardSvc64.exe", "", "Running", 3, pid=4200),
        ]

    def is_admin(self):
        return True

    def scan(self):
        return [replace(i) for i in self.items], [], ["VirtualBox.exe（示例）"]

    def inspect(self, name):
        return replace(next(i for i in self.items if i.name == name))

    def blockers(self, provider):
        return []

    @contextmanager
    def session(self, item):
        target = next(i for i in self.items if i.name == item.name)

        class Session:
            def configure(self, start, delayed):
                target.start, target.delayed = start, delayed

            def stop(self):
                target.state = "Stopped"

            def start(self):
                target.state = "Running"

        yield Session()
