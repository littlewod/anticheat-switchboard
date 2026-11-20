"""Chinese desktop interface. Worker threads never call Tk directly."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .catalog import PROVIDERS
from .core import Engine, MemoryJournal, START_LABELS, STATE_LABELS, rejection, stop_rejection

BG, PANEL, LINE = "#101722", "#182230", "#2a394b"
TEXT, MUTED, ACCENT = "#edf3fa", "#a6b7cc", "#6ee7c1"


def prepare_display():
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()


class App:
    def __init__(self, root, backend, journal, demo=False):
        self.root, self.backend, self.journal, self.demo = root, backend, journal, demo
        # Use consistent logical metrics on small laptops and high-DPI desktops.
        self.root.tk.call("tk", "scaling", 96 / 72)
        self.engine = Engine(backend, journal)
        self.items, self.trusted, self.busy, self.provider = [], [], False, "all"
        self.queue = queue.Queue()
        self.root.title("反作弊开关台 · AntiCheat Switchboard" + (" · 演示模式" if demo else ""))
        self.root.geometry("1180x790")
        self.root.minsize(960, 700)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.style()
        self.build()
        self.root.after(100, self.poll)
        self.refresh()

    def style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", background=BG, foreground=TEXT, font=("Microsoft YaHei UI", 10))
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                        borderwidth=0, rowheight=37)
        style.map("Treeview", background=[("selected", "#275564")], foreground=[("selected", "#ffffff")])
        style.configure("Treeview.Heading", background="#223044", foreground=MUTED, padding=(10, 10), relief="flat")
        style.configure("TCombobox", fieldbackground=PANEL, background=PANEL, foreground=TEXT, arrowcolor=TEXT)
        style.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TEXT)])
        style.configure("TScrollbar", background=LINE, troughcolor=PANEL, arrowcolor=MUTED)

    def label(self, parent, text, size=10, color=TEXT, bg=None, **kw):
        return tk.Label(parent, text=text, bg=bg or parent.cget("bg"), fg=color,
                        font=("Microsoft YaHei UI", size), anchor="w", **kw)

    def button(self, parent, text, command, primary=False):
        return tk.Button(parent, text=text, command=command, bg=ACCENT if primary else "#26364a",
                         fg="#102b25" if primary else TEXT, activebackground="#92f0d2" if primary else "#39516b",
                         activeforeground="#102b25" if primary else TEXT, disabledforeground="#778597",
                         relief="flat", bd=0, padx=14, pady=9, cursor="hand2", font=("Microsoft YaHei UI", 10),
                         highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT)

    def build(self):
        sidebar = tk.Frame(self.root, bg="#131d2a", width=210)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        self.label(sidebar, "◈  SWITCHBOARD", 14, ACCENT).pack(padx=20, pady=(28, 5), anchor="w")
        self.label(sidebar, "反作弊开关台", 11, MUTED).pack(padx=22, anchor="w")
        self.label(sidebar, "组件目录", 10, MUTED).pack(padx=22, pady=(42, 12), anchor="w")
        self.nav = {}
        for key, title in [("all", "全部组件")] + [(p.key, p.title) for p in PROVIDERS]:
            b = self.button(sidebar, title, lambda k=key: self.filter_provider(k))
            b.pack(fill="x", padx=12, pady=4)
            self.nav[key] = b
        self.label(sidebar, f"v{__version__}\n本地运行 · 无遥测", 9, MUTED, justify="left").pack(side="bottom", padx=22, pady=24, anchor="w")
        main = tk.Frame(self.root, bg=BG)
        main.pack(side="left", fill="both", expand=True, padx=26, pady=24)
        header = tk.Frame(main, bg=BG)
        header.pack(fill="x")
        self.label(header, "让工作与游戏，有序切换", 22).pack(side="left")
        self.admin_button = self.button(header, "演示模式" if self.demo else ("已是管理员" if self.backend.is_admin() else "管理员模式"), self.admin)
        self.admin_button.pack(side="right")
        if self.demo or self.backend.is_admin():
            self.admin_button.config(state="disabled")
        self.label(main, "先退出游戏和平台，再切换反作弊。请以实际状态及逐项结果为准。", 10, MUTED).pack(anchor="w", pady=(8, 20))
        cards = tk.Frame(main, bg=BG)
        cards.pack(fill="x")
        self.metrics = []
        for title, subtitle in [("识别到的组件", "服务 / 驱动 / 进程"), ("正在运行", "运行状态与启动设置分别核验"), ("待恢复记录", "保留最初的启动设置")]:
            card = tk.Frame(cards, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
            card.pack(side="left", fill="both", expand=True, padx=(0, 10))
            self.label(card, title, 10, MUTED).pack(anchor="w", padx=16, pady=(12, 0))
            number = self.label(card, "—", 25, ACCENT)
            number.pack(anchor="w", padx=16)
            self.label(card, subtitle, 9, MUTED).pack(anchor="w", padx=16, pady=(0, 12))
            self.metrics.append(number)
        self.notice = self.label(main, "正在读取本机组件…", 10, MUTED, wraplength=900, justify="left")
        self.notice.pack(fill="x", pady=(16, 12))
        filters = tk.Frame(main, bg=BG)
        filters.pack(fill="x", pady=(0, 12))
        self.label(filters, "搜索", 10, MUTED).pack(side="left", padx=(0, 10))
        self.search = tk.StringVar()
        search = tk.Entry(filters, textvariable=self.search, bg=PANEL, fg=TEXT, insertbackground=TEXT,
                          relief="flat", font=("Microsoft YaHei UI", 11), highlightthickness=1, highlightbackground=LINE)
        search.pack(side="left", fill="x", expand=True, ipady=9)
        self.search.trace_add("write", lambda *_: self.render())
        self.kind = tk.StringVar(value="全部类型")
        select = ttk.Combobox(filters, textvariable=self.kind, values=("全部类型", "服务", "驱动", "进程"), state="readonly", width=10)
        select.pack(side="left", padx=12, ipady=6)
        select.bind("<<ComboboxSelected>>", lambda _: self.render())
        self.refresh_button = self.button(filters, "刷新  ↻", self.refresh)
        self.refresh_button.pack(side="right")
        table = tk.Frame(main, bg=PANEL)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table, columns=("name", "kind", "state", "start", "trust"), show="headings", selectmode="extended", height=3)
        for key, title, width in [("name", "组件名称", 250), ("kind", "类型", 65), ("state", "当前状态", 95), ("start", "启动设置", 85), ("trust", "操作资格", 125)]:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, minwidth=60, stretch=key in ("name", "trust"))
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.selection())
        self.detail = tk.Text(main, height=4, bg=PANEL, fg=MUTED, font=("Microsoft YaHei UI", 9), wrap="word", relief="flat", padx=12, pady=6)
        self.detail.pack(fill="x", pady=(10, 12))
        self.details("请选择组件查看文件路径、签名及操作限制。可按 Ctrl 或 Shift 多选。")
        actions = tk.Frame(main, bg=BG)
        actions.pack(fill="x")
        self.action_buttons = []
        for action, title in [("stop", "临时停止"), ("disable", "停用至恢复"), ("restore", "恢复原设置")]:
            b = self.button(actions, title, lambda a=action: self.operate(a), primary=action == "disable")
            b.pack(side="left", padx=(0, 10))
            self.action_buttons.append(b)
        self.enroll_button = self.button(actions, "登记本机组件", self.enroll)
        self.enroll_button.pack(side="right")
        footer = tk.Frame(main, bg=BG)
        footer.pack(fill="x", pady=(16, 0))
        self.button(footer, "操作记录", self.history).pack(side="left", padx=(0, 10))
        self.button(footer, "导出诊断", self.export).pack(side="left")
        self.status = self.label(footer, "就绪", 9, MUTED)
        self.status.pack(side="right")
        self.root.bind("<F5>", lambda _: self.refresh())
        self.root.bind("<Control-f>", lambda _: search.focus_set())
        self.filter_provider("all")

    def details(self, text):
        self.detail.config(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.config(state="disabled")

    def filter_provider(self, key):
        self.provider = key
        for k, button in self.nav.items():
            button.config(bg="#284b52" if k == key else "#26364a")
        self.render()

    def render(self):
        selected = {self.tree.item(i, "values")[0] for i in self.tree.selection()}
        self.tree.delete(*self.tree.get_children())
        query = self.search.get().casefold()
        kinds = {"service": "服务", "driver": "驱动", "process": "进程"}
        for index, item in enumerate(self.items):
            if self.provider != "all" and item.provider != self.provider:
                continue
            if self.kind.get() != "全部类型" and self.kind.get() != kinds[item.kind]:
                continue
            if query and query not in (item.name + item.display + item.path).casefold():
                continue
            reason = rejection(item, self.trusted)
            self.tree.insert("", "end", iid=str(index), values=(item.name, kinds[item.kind], STATE_LABELS.get(item.state, "未知"),
                            "—" if item.kind == "process" else START_LABELS.get(item.start, "未知"), "只读 / 待核验" if reason else "已核验"))
            if item.name in selected:
                self.tree.selection_add(str(index))
        self.selection()

    def selected(self):
        return [self.items[int(i)] for i in self.tree.selection()]

    def selection(self):
        items = self.selected()
        enabled = bool(items) and not self.busy and self.backend.is_admin() and all(not rejection(i, self.trusted) for i in items)
        for index, button in enumerate(self.action_buttons):
            allowed = enabled and (index != 0 or all(not stop_rejection(i) for i in items))
            button.config(state="normal" if allowed else "disabled")
        enrollable = len(items) == 1 and items[0].kind != "process" and items[0].signature == "Valid" and bool(items[0].digest) and bool(rejection(items[0], self.trusted))
        self.enroll_button.config(state="normal" if enrollable and not self.busy and self.backend.is_admin() else "disabled")
        if items:
            i = items[0]
            self.details(f"已选择 {len(items)} 项  ·  {i.name}" + (f"  ·  PID {i.pid}" if i.pid else "") +
                         f"\n文件：{i.path or '不可读 / 路径有歧义'}\n签名：{i.signature}  ·  {i.publisher or '未知发布者'}\n" +
                         (rejection(i, self.trusted) or (stop_rejection(i) or "身份已核验；支持正常停止及原状态恢复。")))
        else:
            self.details("请选择组件查看详情。搜索框支持组件名称和路径；Ctrl / Shift 可多选。")

    def work(self, task, done, label):
        if self.busy:
            return
        self.busy = True
        self.status.config(text=label)
        self.refresh_button.config(state="disabled")
        self.selection()

        def worker():
            try:
                self.queue.put((done, task(), None))
            except Exception as exc:
                self.queue.put((done, None, str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            done, result, error = self.queue.get_nowait()
            self.busy = False
            self.refresh_button.config(state="normal")
            self.status.config(text="操作失败" if error else "已更新")
            if error:
                self.notice.config(text="读取或操作失败；请重试。未取得完整状态。", fg="#ffb59e")
                messagebox.showerror("未完成", error, parent=self.root)
            else:
                done(result)
            self.selection()
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def refresh(self):
        def scan():
            result = self.backend.scan()
            return result, self.journal.read(), self.journal.trusted()

        def done(data):
            (self.items, warnings, virtual), records, self.trusted = data
            for label, value in zip(self.metrics, (len(self.items), sum(i.state == "Running" for i in self.items), sum(r["status"] != "restored" for r in records))):
                label.config(text=str(value))
            prefix = "演示数据 · 所有操作仅作用于内存。  " if self.demo else ""
            if warnings:
                text = f"{len(warnings)} 项组件无法读取：" + "；".join(warnings[:2]) + ("；其余请以管理员模式刷新" if len(warnings) > 2 else "")
            elif not self.items:
                text = "未发现目录内组件。这不代表电脑没有反作弊；新版本可能尚未收录。"
            else:
                text = "发现虚拟机相关进程：" + "、".join(virtual) if virtual else "已完成扫描。已禁用且仍运行的驱动，需要重启后再次核验。"
            self.notice.config(text=prefix + text, fg=ACCENT if self.demo else MUTED)
            self.render()
        self.work(scan, done, "正在读取与核验…")

    def operate(self, action):
        names = [i.name for i in self.selected()]
        if not names or self.busy:
            return
        descriptions = {"stop": "请求正常停止所选服务或已核验的 MessageTransfer；启动设置不变，平台可能再次启动它。", "disable": "禁用启动并尝试正常停止服务及已核验的 MessageTransfer。其他运行中驱动需重启。恢复前游戏可能无法启动。", "restore": "恢复本工具保存的原设置与服务运行状态；MessageTransfer 尝试恢复原运行状态，其他驱动需重启核验。"}
        if not messagebox.askokcancel("确认切换", descriptions[action] + "\n\n" + "\n".join(names) + "\n\n请确认已保存工作并退出所有游戏及游戏平台。", parent=self.root):
            return

        def done(results):
            messagebox.showinfo("逐项操作结果", "\n\n".join(results), parent=self.root)
            self.refresh()
        self.work(lambda: self.engine.apply(names, action), done, "正在保存记录并切换…")

    def enroll(self):
        items = self.selected()
        if len(items) != 1 or self.busy:
            return
        current = items[0]
        if not messagebox.askokcancel("核对本机反作弊组件", f"仅当你已通过官方安装包或文件属性确认这是反作弊组件时，才登记。微软代签本身不能证明组件用途。\n\n名称：{current.name}\n文件：{current.path}\n有效签名：{current.publisher}\nSHA256：{current.digest}\n\n登记只信任此文件身份；文件更新后需要重新核验。启动关键组件仍不可操作。", parent=self.root):
            return

        def task():
            item = self.backend.inspect(current.name)
            if item.identity() != current.identity() or item.signature != "Valid" or not item.publisher or not item.digest:
                raise RuntimeError("文件身份已变化或签名不可验证")
            if item.kind == "process":
                raise RuntimeError("独立进程不允许登记")
            reason = rejection(item, [list(item.identity())])
            if reason:
                raise RuntimeError(reason)
            self.journal.enroll(item)
        self.work(task, lambda _: self.refresh(), "正在登记当前文件身份…")

    def history(self):
        try:
            records = self.journal.read()
        except Exception as exc:
            messagebox.showerror("无法读取记录", str(exc))
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("操作记录与恢复")
        dialog.geometry("780x480")
        dialog.configure(bg=BG)
        area = tk.Text(dialog, bg=PANEL, fg=TEXT, font=("Microsoft YaHei UI", 10), padx=18, pady=18, wrap="word")
        area.pack(fill="both", expand=True, padx=15, pady=15)
        if not records:
            area.insert("end", "暂无操作记录。每次切换前会先保存原始设置。")
        for record in reversed(records):
            before = record["before"]
            area.insert("end", f"{record['at']}  |  {before['name']}  |  {record['status']}\n原设置：{START_LABELS.get(before['start'])} / {STATE_LABELS.get(before['state'], before['state'])}\n{record.get('result', '')}\n\n")
        area.config(state="disabled")
        self.button(dialog, "恢复全部未恢复记录", lambda: self.restore_pending(dialog, records)).pack(pady=(0, 15))

    def restore_pending(self, dialog, records):
        if self.busy:
            return
        names = list(dict.fromkeys(r["before"]["name"] for r in records if r["status"] != "restored"))
        if names and messagebox.askokcancel("恢复原设置", "恢复以下组件的原设置：\n\n" + "\n".join(names), parent=dialog):
            dialog.destroy()

            def done(result):
                messagebox.showinfo("恢复结果", "\n\n".join(result), parent=self.root)
                self.refresh()
            self.work(lambda: self.engine.apply(names, "restore"), done, "正在恢复…")

    def export(self):
        destination = filedialog.asksaveasfilename(parent=self.root, defaultextension=".json", initialfile="switchboard-diagnostics.json", filetypes=[("JSON", "*.json")])
        if destination:
            try:
                # Explicitly omit full paths, usernames, host identifiers and command lines.
                data = {"version": __version__, "demo": self.demo, "components": [{k: v for k, v in asdict(i).items() if k in ("name", "provider", "kind", "state", "start", "publisher", "signature")} for i in self.items]}
                Path(destination).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                self.status.config(text="已导出诊断（不含完整路径）")
            except OSError as exc:
                messagebox.showerror("导出失败", str(exc), parent=self.root)

    def admin(self):
        if self.busy:
            return
        from .windows import elevate
        try:
            elevate()
            self.root.destroy()
        except Exception as exc:
            messagebox.showerror("管理员模式", str(exc), parent=self.root)

    def close(self):
        if self.busy:
            messagebox.showinfo("正在处理", "请等待当前操作完成后关闭窗口。", parent=self.root)
        else:
            self.root.destroy()


def main():
    prepare_display()
    parser = argparse.ArgumentParser(description="反作弊开关台 / AntiCheat Switchboard")
    parser.add_argument("--demo", action="store_true", help="仅使用示例数据，不访问系统服务")
    parser.add_argument("--wait-instance", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    mutex = None
    if args.demo:
        from .demo import DemoBackend
        backend, journal = DemoBackend(), MemoryJournal()
    else:
        if sys.platform != "win32":
            parser.error("实际管理仅支持 Windows；可使用 --demo 预览")
        from .windows import WindowsBackend, RegistryJournal, acquire_instance
        import time
        for attempt in range(30 if args.wait_instance else 1):
            try:
                mutex = acquire_instance()
                break
            except RuntimeError as exc:
                if args.wait_instance and attempt < 29:
                    time.sleep(0.2)
                else:
                    root = tk.Tk()
                    root.withdraw()
                    messagebox.showerror("无法打开", str(exc), parent=root)
                    root.destroy()
                    return
        backend, journal = WindowsBackend(), RegistryJournal()
    root = tk.Tk()
    App(root, backend, journal, args.demo)
    root.mainloop()
    if mutex:
        import ctypes
        from ctypes import wintypes
        close = ctypes.windll.kernel32.CloseHandle
        close.argtypes = [wintypes.HANDLE]
        close(mutex)
