"""Exercise the real Tk interface against memory-only fixtures; never touch services."""
import sys
from pathlib import Path
import tkinter as tk
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from switchboard.app import App, prepare_display
from switchboard.core import MemoryJournal
from switchboard.demo import DemoBackend
from switchboard.ui.preferences import Preferences

prepare_display()
root = tk.Tk()
app = App(root, DemoBackend(), MemoryJournal(), demo=True, preferences=Preferences(memory=True))


def settle():
    deadline = time.monotonic() + 10
    while app.busy and time.monotonic() < deadline:
        root.update()
        time.sleep(.02)
    root.update()
    assert not app.busy, 'UI worker did not finish'


def entity(name):
    return next(item for item in app.controller.state.entities.values() if item.source.name == name)


settle()
assert len(app.controller.state.entities) == 6
assert len(app.view.main_table.entities) == 6
app.view.query.set('ACE-BASE')
root.update()
assert len(app.view.main_table.entities) == 1
app.view.query.set('')
root.update()

with patch('switchboard.app.ReviewDialog.show', return_value=True), patch('switchboard.app.show_text'):
    service = entity('AntiCheatExpert Service')
    app.operate('disable', service)
    settle()
    assert app.backend.items[0].start == 4
    app.operate('restore', entity('AntiCheatExpert Service'))
    settle()
    assert app.backend.items[0].start == 2

    ace_driver = entity('ACE-BASE')
    perfect_driver = entity('MessageTransfer')
    assert ace_driver.action_reason('stop')
    assert not perfect_driver.action_reason('stop')
    app.toggle_candidate(ace_driver)
    app.toggle_candidate(perfect_driver)
    assert len(app.controller.state.checked) == 2
    app.enter_compatibility()
    settle()
    assert app.backend.items[1].start == 4
    assert (app.backend.items[2].start, app.backend.items[2].state) == (4, 'Stopped')
    app.restore_compatibility()
    settle()
    assert app.backend.items[1].start == 3
    assert (app.backend.items[2].start, app.backend.items[2].state) == (2, 'Running')

app.view.selected['main'] = entity('MessageTransfer').key
app.view.render()
if '--screenshot' in sys.argv:
    from PIL import ImageGrab
    docs = Path(__file__).resolve().parents[1] / 'docs'

    def capture(name):
        root.deiconify()
        root.attributes('-topmost', True)
        root.update()
        root.lift()
        root.focus_force()
        time.sleep(.4)
        try:
            image = ImageGrab.grab(window=root.winfo_id())
        except TypeError:
            box = (root.winfo_rootx(), root.winfo_rooty(),
                   root.winfo_rootx() + root.winfo_width(), root.winfo_rooty() + root.winfo_height())
            image = ImageGrab.grab(bbox=box)
        image.save(docs / name)
        root.attributes('-topmost', False)

    capture('screenshot.png')
    app.switch_theme()
    capture('screenshot-light.png')
root.destroy()
print('UI smoke passed: grouped scan, filters, details, compatibility batch, restore, driver policy')
