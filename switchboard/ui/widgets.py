"""Small reusable keyboard-accessible desktop widgets."""
import tkinter as tk
from tkinter import ttk


class Tooltip:
    def __init__(self, widget, theme, text):
        self.widget, self.theme, self.text = widget, theme, text
        self.window = None
        self.pending = None
        widget.bind('<Enter>', self.schedule, add='+')
        widget.bind('<FocusIn>', self.schedule, add='+')
        widget.bind('<Leave>', self.hide, add='+')
        widget.bind('<FocusOut>', self.hide, add='+')
        widget.bind('<Destroy>', self.hide, add='+')

    def schedule(self, event=None):
        self.hide()
        self.pending = self.widget.after(450, self.show)

    def show(self):
        self.pending = None
        value = self.text() if callable(self.text) else self.text
        if not value or not self.widget.winfo_exists():
            return
        top = self.window = tk.Toplevel(self.widget)
        top.overrideredirect(True)
        c = self.theme.c
        tk.Label(top, text=value, bg=c['raised'], fg=c['text'], justify='left',
                 font=self.theme.fonts['small'], wraplength=self.theme.px(600), padx=12, pady=8,
                 highlightbackground=c['line'], highlightthickness=1).pack()
        top.update_idletasks()
        x = min(self.widget.winfo_rootx(), top.winfo_screenwidth() - top.winfo_reqwidth() - 12)
        y = min(self.widget.winfo_rooty() + self.widget.winfo_height() + 4,
                top.winfo_screenheight() - top.winfo_reqheight() - 12)
        top.geometry(f'+{max(0,x)}+{max(0,y)}')

    def hide(self, event=None):
        if self.pending:
            self.widget.after_cancel(self.pending)
            self.pending = None
        if self.window:
            self.window.destroy()
            self.window = None


class ReadText(tk.Text):
    def __init__(self, parent, theme, height=3, mono=False, **kwargs):
        self.theme = theme
        super().__init__(parent, height=height, width=1, wrap='word', relief='flat', borderwidth=0,
                         padx=8, pady=8, font=theme.fonts['mono' if mono else 'small'],
                         highlightthickness=1, takefocus=True, **kwargs)
        self.paint()
        self.bind('<Control-a>', self.select_all)

    def select_all(self, _):
        self.tag_add('sel', '1.0', 'end')
        return 'break'

    def paint(self):
        c = self.theme.c
        self.config(bg=c['panel'], fg=c['text'], insertbackground=c['text'],
                    selectbackground=c['selected'], highlightbackground=c['line'], highlightcolor=c['focus'])

    def set(self, text):
        self.config(state='normal')
        self.delete('1.0', 'end')
        self.insert('1.0', text)
        self.config(state='disabled')


def status_icon(theme, tone):
    size = theme.px(12)
    icon = tk.PhotoImage(master=theme.root, width=size, height=size)
    color = theme.c[tone]
    radius = size / 2 - 1
    for y in range(size):
        for x in range(size):
            if (x-size/2)**2 + (y-size/2)**2 <= radius**2:
                icon.put(color, (x, y))
    return icon


class ScrollFrame(ttk.Frame):
    def __init__(self, parent, theme):
        super().__init__(parent, style='Panel.TFrame')
        self.theme = theme
        self.canvas = tk.Canvas(self, bg=theme.c['panel'], highlightthickness=0, width=theme.px(310))
        scrollbar = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side='left', fill='both', expand=True)
        scrollbar.pack(side='right', fill='y')
        self.body = ttk.Frame(self.canvas, style='Panel.TFrame')
        self.window = self.canvas.create_window(0, 0, window=self.body, anchor='nw')
        self.body.bind('<Configure>', lambda _: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(self.window, width=e.width))
        self.canvas.bind('<MouseWheel>', self.wheel)

    def wheel(self, event):
        self.canvas.yview_scroll(-int(event.delta / 120), 'units')
        return 'break'

    def paint(self):
        self.canvas.configure(bg=self.theme.c['panel'])
