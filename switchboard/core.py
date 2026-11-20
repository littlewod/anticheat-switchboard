"""Policy, transaction journal and verified operations; independent of the desktop UI."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import threading
import uuid

from .catalog import candidate, reviewed_message_transfer


@dataclass
class Component:
    name: str
    display: str
    provider: str
    kind: str
    path: str
    command: str
    state: str
    start: int
    publisher: str = ""
    signature: str = "Unknown"
    digest: str = ""
    pid: int = 0
    delayed: bool = False
    error_control: int = 1
    service_type: int = 16
    note: str = ""
    controls_accepted: int = 0

    def identity(self):
        return (self.name.casefold(), self.path.casefold(), self.command, self.digest,
                self.publisher, self.service_type, self.error_control)


START_LABELS = {0: "引导启动", 1: "系统启动", 2: "自动", 3: "按需", 4: "已禁用"}
STATE_LABELS = {"Running": "运行中", "Stopped": "已停止", "StartPending": "正在启动", "StopPending": "正在停止"}


def rejection(item: Component, trusted=()) -> str:
    provider = candidate(item.name, item.path)
    if not provider or provider.key != item.provider:
        return "未纳入反作弊目录"
    if item.kind == "process":
        return "独立进程只读；请从平台菜单退出。服务进程通过服务开关管理。"
    if provider.discovery_only and not reviewed_message_transfer(item) and list(item.identity()) not in trusted:
        return "请先核对文件签名，并用“登记本机组件”绑定当前文件身份"
    if item.name.casefold() not in {n.casefold() for n in provider.names}:
        return "服务名未通过精确匹配"
    import ntpath
    if ntpath.basename(item.path).casefold() not in {n.casefold() for n in provider.binaries}:
        return "文件名或路径无法确认"
    if item.signature != "Valid" or not item.digest:
        return "数字签名未验证或文件不可读"
    if not provider.discovery_only and item.publisher.casefold() not in {p.casefold() for p in provider.publishers} and list(item.identity()) not in trusted:
        return "签名发布者不在目录；核对官方文件后可登记本机组件"
    if item.start not in (2, 3, 4) or item.error_control >= 2:
        return "引导、系统启动或关键组件受保护，只允许查看"
    if item.service_type not in (1, 16) and not reviewed_message_transfer(item):
        return "共享进程、文件系统或其他类型组件受保护"
    if item.state not in ("Running", "Stopped"):
        return "组件状态未稳定或不可读，请刷新后重试"
    return ""


def stop_rejection(item: Component) -> str:
    """Used after identity/policy checks, in both UI and engine."""
    if item.kind != "driver":
        return ""
    if not reviewed_message_transfer(item):
        return "此驱动请使用“停用至恢复”，然后重启核验"
    if item.state == "Running" and not item.controls_accepted & 1:
        return "驱动当前不接受正常停止请求；可停用启动后重启核验"
    return ""


class Engine:
    def __init__(self, backend, journal):
        self.backend, self.journal = backend, journal
        self.lock = threading.Lock()

    def apply(self, names: list[str], action: str) -> list[str]:
        if action not in ("stop", "disable", "restore"):
            raise ValueError("不支持的操作")
        if not self.lock.acquire(blocking=False):
            raise RuntimeError("已有操作正在执行")
        try:
            if not self.backend.is_admin():
                raise PermissionError("请点击“管理员模式”后重试")
            return self._apply(list(dict.fromkeys(names)), action)
        finally:
            self.lock.release()

    def _apply(self, names, action):
        results = []
        for name in names:
            record = None
            try:
                item = self.backend.inspect(name)
                reason = rejection(item, self.journal.trusted())
                if reason:
                    raise RuntimeError(reason)
                if action == "stop" and stop_rejection(item):
                    raise RuntimeError(stop_rejection(item))
                if action != "restore":
                    blockers = self.backend.blockers(item.provider)
                    if blockers:
                        raise RuntimeError("请先退出游戏/平台：" + "、".join(blockers))
                records = self.journal.read()
                active = next((r for r in reversed(records) if r["before"]["name"].casefold() == name.casefold() and r["status"] != "restored"), None)
                if action == "restore":
                    if not active:
                        raise RuntimeError("没有本工具创建的恢复记录，不猜测原始启动设置")
                    original = Component(**active["before"])
                    if original.identity() != item.identity() or rejection(original, self.journal.trusted()):
                        raise RuntimeError("组件身份或文件已变化；请使用官方修复程序")
                    record = active
                else:
                    if active:
                        raise RuntimeError("已有未恢复记录，请先恢复原设置")
                    record = {"id": uuid.uuid4().hex, "at": datetime.now(timezone.utc).isoformat(),
                              "action": action, "before": asdict(item), "status": "prepared", "result": "操作前快照已保存"}
                    records.append(record)
                    self.journal.write(records)  # MUST succeed before the first system mutation.
                # The backend holds the SCM handle and rechecks the configuration before writing.
                with self.backend.session(item) as service:
                    if action == "restore":
                        original = Component(**record["before"])
                        service.configure(original.start, original.delayed)
                        if item.kind == "driver" and not reviewed_message_transfer(item):
                            message = "原启动设置已恢复；驱动请重启后核验"
                        elif original.state == "Running":
                            try:
                                service.start()
                            except Exception as exc:
                                if reviewed_message_transfer(item):
                                    raise RuntimeError(f"原启动设置已恢复，但驱动未确认运行：{exc}。请重启并刷新核验。") from exc
                                raise
                            message = "原启动设置与运行状态已恢复"
                        elif item.state != "Stopped":
                            service.stop()
                            message = "原启动设置与停止状态已恢复"
                        else:
                            message = "原启动设置已恢复"
                        record["status"] = "restored"
                    else:
                        if action == "disable":
                            service.configure(4, False)
                        if item.kind == "driver" and item.state == "Running" and stop_rejection(item):
                            message = "已禁用启动，但驱动仍可能驻留；请重启并刷新核验"
                        else:
                            try:
                                service.stop()
                            except Exception as exc:
                                if action == "disable":
                                    raise RuntimeError(f"启动已禁用，但正常停止未确认成功：{exc}。请刷新核验；驱动仍运行时需重启，或恢复原设置。") from exc
                                raise
                            message = "已停止" if action == "stop" else "已停止并禁用启动"
                        record["status"] = "applied"
                    record["result"] = message
                self.journal.write(records)
                results.append(f"{name}：{message}")
            except Exception as exc:
                # Prepared snapshots survive partial failure; never claim an automatic rollback.
                if record is not None:
                    record["status"] = "failed"
                    record["result"] = str(exc)
                    try:
                        self.journal.write(records)
                    except Exception:
                        results.append(f"{name}：记录更新失败；操作前快照仍需人工核对")
                results.append(f"{name}：未完成 — {exc}")
        return results


class MemoryJournal:
    def __init__(self):
        self.records = []
        self.trust = []

    def trusted(self):
        return self.trust.copy()

    def enroll(self, item):
        self.trust.append(list(item.identity()))

    def read(self):
        import copy
        return copy.deepcopy(self.records)

    def write(self, records):
        import copy
        self.records = copy.deepcopy(records)
