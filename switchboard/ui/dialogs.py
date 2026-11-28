"""All state-changing actions use one review surface; driver acknowledgement is explicit."""
import tkinter as tk
from tkinter import ttk
from .copy import t
from .widgets import ReadText


class ReviewDialog:
    def __init__(self, parent, theme, plan=None, demo=False, enrollment=None):
        self.accepted = False
        self.window = tk.Toplevel(parent)
        self.window.title(t('enroll_title' if enrollment else 'review_title'))
        self.window.transient(parent)
        self.window.configure(bg=theme.c['panel'])
        self.window.protocol('WM_DELETE_WINDOW', self.cancel)
        self.window.bind('<Escape>', lambda _: self.cancel())
        width = min(theme.px(680), parent.winfo_screenwidth() - 80)
        height = min(theme.px(540), parent.winfo_screenheight() - 100)
        self.window.geometry(f'{width}x{height}')
        self.window.minsize(min(width, theme.px(500)), min(height, theme.px(420)))
        frame = ttk.Frame(self.window, style='Panel.TFrame', padding=theme.px(24))
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text=t('enroll_title' if enrollment else 'review_title'), style='Panel.Heading.TLabel').pack(anchor='w')
        ttk.Label(frame, text=t('review_subtitle'), style='Panel.muted.TLabel').pack(anchor='w', pady=(8, 16))
        text = ReadText(frame, theme, height=10)
        text.pack(fill='both', expand=True)
        if enrollment:
            c = enrollment.source
            body = f"{t('enroll_warning')}\n\n{c.name}\n{c.path}\n{t('publisher')}：{c.publisher}\nSHA256：{c.digest}"
            ack_required, ack_label = True, t('enroll_ack')
        else:
            body = t('review_action', action=t(plan.action)) + '\n'
            body += t('review_demo' if demo else 'review_admin') + '\n\n'
            for entity in plan.entities:
                body += (f"{entity.source.name}\n{entity.product} · {entity.kind_text} · {entity.state_text}\n"
                         f"{t('impact_text', product=entity.product)}\n{t('reboot')}：{entity.reboot_for(plan.action)}\n\n")
            body += t('review_snapshot')
            ack_required = any(e.source.kind == 'driver' for e in plan.entities)
            ack_label = t('review_ack')
        text.set(body)
        self.ack = tk.BooleanVar(value=False)
        if ack_required:
            check = ttk.Checkbutton(frame, text=ack_label, variable=self.ack, command=self.sync)
            check.pack(fill='x', pady=(16, 8))
        bar = ttk.Frame(frame, style='Panel.TFrame')
        bar.pack(fill='x', pady=(16, 0))
        self.confirm = ttk.Button(bar, text=t('review_confirm'), command=self.accept, style='Primary.TButton')
        self.confirm.pack(side='right')
        self.cancel_button = ttk.Button(bar, text=t('cancel'), command=self.cancel)
        self.cancel_button.pack(side='right', padx=(0, 8))
        self.ack_required = ack_required
        self.sync()
        self.window.update_idletasks()
        x = max(0, parent.winfo_rootx() + (parent.winfo_width() - width) // 2)
        y = max(0, parent.winfo_rooty() + (parent.winfo_height() - height) // 2)
        self.window.geometry(f'+{x}+{y}')
        self.window.grab_set()
        self.cancel_button.focus_set()

    def sync(self):
        self.confirm.configure(state='normal' if not self.ack_required or self.ack.get() else 'disabled')

    def accept(self):
        if self.ack_required and not self.ack.get():
            return
        self.accepted = True
        self.window.destroy()

    def cancel(self):
        self.window.destroy()

    def show(self):
        self.window.wait_window()
        return self.accepted


def show_text(parent, theme, title, body):
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.transient(parent)
    dialog.configure(bg=theme.c['panel'])
    dialog.geometry(f'{min(theme.px(730), parent.winfo_screenwidth()-80)}x{min(theme.px(500), parent.winfo_screenheight()-100)}')
    text = ReadText(dialog, theme, height=12)
    text.pack(fill='both', expand=True, padx=16, pady=16)
    text.set(body)
    scrollbar = ttk.Scrollbar(text, command=text.yview)
    text.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side='right', fill='y')
    button = ttk.Button(dialog, text=t('close'), command=dialog.destroy)
    button.pack(pady=(0, 16))
    dialog.bind('<Escape>', lambda _: dialog.destroy())
    button.focus_set()
    return dialog
