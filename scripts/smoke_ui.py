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

prepare_display()
root = tk.Tk()
app = App(root, DemoBackend(), MemoryJournal(), demo=True)


def settle():
    deadline = time.monotonic() + 10
    while app.busy and time.monotonic() < deadline:
        root.update()
        time.sleep(.02)
    root.update()
    assert not app.busy, 'UI worker did not finish'


settle()
assert len(app.tree.get_children()) == 6
app.filter_provider('ace')
assert len(app.tree.get_children()) == 3
app.search.set('ACE-BASE')
assert len(app.tree.get_children()) == 1
app.search.set('')
app.tree.selection_set('0')
app.selection()
with patch('switchboard.app.messagebox.askokcancel', return_value=True), patch('switchboard.app.messagebox.showinfo'):
    app.operate('disable')
    settle()
    assert app.backend.items[0].start == 4
    app.operate('restore')
    settle()
    assert app.backend.items[0].start == 2
app.filter_provider('all')
app.tree.selection_set('1')
app.selection()
assert str(app.action_buttons[0]['state']) == 'disabled'
app.filter_provider('perfect')
app.tree.selection_set('2')
app.selection()
assert str(app.action_buttons[0]['state']) == 'normal'
with patch('switchboard.app.messagebox.askokcancel', return_value=True), patch('switchboard.app.messagebox.showinfo'):
    app.operate('disable')
    settle()
    assert (app.backend.items[2].start, app.backend.items[2].state) == (4, 'Stopped')
    app.operate('restore')
    settle()
    assert (app.backend.items[2].start, app.backend.items[2].state) == (2, 'Running')
app.filter_provider('all')
app.tree.selection_set('2')
app.selection()
if '--screenshot' in sys.argv:
    from PIL import ImageGrab
    root.update()
    root.lift()
    time.sleep(.4)
    ImageGrab.grab(bbox=(root.winfo_rootx(), root.winfo_rooty(), root.winfo_rootx() + root.winfo_width(), root.winfo_rooty() + root.winfo_height())).save('docs/screenshot.png')
root.destroy()
print('UI smoke passed: scan, filters, selection, disable, restore, driver policy')
