"""Semantic palettes, scalable metrics and named fonts; no external GUI dependency."""
import tkinter as tk
from tkinter import ttk, font

PALETTES = {
    'dark': dict(bg='#11151b', panel='#191f28', raised='#222b37', line='#445061', text='#edf2f8',
                 muted='#aab7c8', success='#71d6a4', warning='#efc16c', error='#ff9696',
                 focus='#9cbfff', selected='#33455f', hover='#303b4c', button='#2d3746'),
    'light': dict(bg='#f1f3f6', panel='#ffffff', raised='#e9edf3', line='#8995a5', text='#192334',
                  muted='#526174', success='#16653b', warning='#825400', error='#ad2525',
                  focus='#2359a8', selected='#dce6f5', hover='#e0e7f1', button='#e4e9f0'),
}


class Theme:
    def __init__(self, root, name='dark'):
        self.root = root
        self.scale = max(1.0, float(root.tk.call('tk', 'scaling')) / (96 / 72))
        self.fonts = {}
        for key, family, size, weight in [('body', 'Microsoft YaHei UI', 10, 'normal'),
                                           ('small', 'Microsoft YaHei UI', 9, 'normal'),
                                           ('title', 'Microsoft YaHei UI', 16, 'bold'),
                                           ('heading', 'Microsoft YaHei UI', 10, 'bold'),
                                           ('mono', 'Consolas', 10, 'normal')]:
            self.fonts[key] = font.Font(root=root, family=family, size=size, weight=weight)
        self.apply(name)

    def px(self, value):
        return round(value * self.scale)

    def apply(self, name):
        self.name = name if name in PALETTES else 'dark'
        self.c = PALETTES[self.name]
        c = self.c
        self.root.configure(bg=c['bg'])
        style = ttk.Style(self.root)
        style.theme_use('clam')
        style.configure('.', font=self.fonts['body'], background=c['bg'], foreground=c['text'])
        for prefix, color in [('', c['bg']), ('Panel.', c['panel']), ('Raised.', c['raised'])]:
            style.configure(prefix + 'TFrame', background=color)
            style.configure(prefix + 'TLabel', background=color, foreground=c['text'])
            style.configure(prefix + 'Heading.TLabel', background=color, foreground=c['text'], font=self.fonts['heading'])
        for semantic in ('muted', 'success', 'warning', 'error'):
            style.configure(semantic + '.TLabel', background=c['bg'], foreground=c[semantic])
            style.configure('Panel.' + semantic + '.TLabel', background=c['panel'], foreground=c[semantic])
            style.configure('Raised.' + semantic + '.TLabel', background=c['raised'], foreground=c[semantic])
        style.configure('Title.TLabel', font=self.fonts['title'])
        style.configure('Heading.TLabel', font=self.fonts['heading'])
        style.configure('Panel.Heading.TLabel', background=c['panel'], font=self.fonts['heading'])
        style.configure('Small.TLabel', font=self.fonts['small'], foreground=c['muted'])
        style.configure('Mono.TLabel', font=self.fonts['mono'], background=c['panel'])
        style.configure('TButton', padding=(self.px(12), self.px(8)), relief='flat', borderwidth=1,
                        background=c['button'], bordercolor=c['line'], focuscolor=c['focus'])
        style.map('TButton', background=[('active', c['hover']), ('pressed', c['selected'])],
                  foreground=[('disabled', c['muted'])], bordercolor=[('focus', c['focus'])])
        style.configure('Primary.TButton', background=c['text'], foreground=c['bg'], bordercolor=c['text'])
        style.map('Primary.TButton', background=[('disabled', c['raised']), ('active', c['muted'])],
                  foreground=[('disabled', c['muted']), ('!disabled', c['bg'])])
        style.configure('TEntry', fieldbackground=c['panel'], foreground=c['text'], insertcolor=c['text'],
                        bordercolor=c['line'], padding=self.px(7))
        style.map('TEntry', bordercolor=[('focus', c['focus'])])
        style.configure('TCombobox', fieldbackground=c['panel'], foreground=c['text'], arrowcolor=c['text'],
                        background=c['raised'], bordercolor=c['line'], padding=self.px(5))
        style.map('TCombobox', fieldbackground=[('readonly', c['panel'])], foreground=[('readonly', c['text'])])
        style.configure('Treeview', background=c['panel'], fieldbackground=c['panel'], foreground=c['text'],
                        rowheight=self.px(38), bordercolor=c['line'], lightcolor=c['line'], darkcolor=c['line'])
        style.configure('Treeview.Heading', background=c['raised'], foreground=c['muted'],
                        font=self.fonts['small'], padding=(self.px(8), self.px(9)), relief='flat')
        style.map('Treeview', background=[('selected', c['selected'])], foreground=[('selected', c['text'])])
        style.configure('TNotebook', background=c['bg'], borderwidth=0)
        style.configure('TNotebook.Tab', background=c['bg'], foreground=c['muted'], padding=(self.px(20), self.px(10)))
        style.map('TNotebook.Tab', background=[('selected', c['panel']), ('active', c['raised'])],
                  foreground=[('selected', c['text'])])
        style.configure('TCheckbutton', background=c['panel'], foreground=c['text'], focuscolor=c['focus'])
        style.map('TCheckbutton', background=[('active', c['raised'])], foreground=[('disabled', c['muted'])])
        style.configure('TPanedwindow', background=c['bg'], sashwidth=self.px(8))
        style.configure('TScrollbar', background=c['raised'], troughcolor=c['panel'], arrowcolor=c['muted'])
        self.root.option_add('*TCombobox*Listbox.background', c['panel'])
        self.root.option_add('*TCombobox*Listbox.foreground', c['text'])
        self.root.option_add('*TCombobox*Listbox.selectBackground', c['selected'])
