"""Windows SCM access. No kernel helper, process kill, registry service edits or shell commands."""
import base64
from contextlib import contextmanager
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import winreg

from .catalog import PROVIDERS, binary_path, candidate
from .core import Component

advapi = C.WinDLL("advapi32", use_last_error=True)


class Status(C.Structure):
    _fields_ = [(n, W.DWORD) for n in ("type", "state", "controls", "win32_exit", "service_exit", "checkpoint", "wait_hint")]


class Config(C.Structure):
    _fields_ = [("type", W.DWORD), ("start", W.DWORD), ("error", W.DWORD),
                ("binary", W.LPWSTR), ("group", W.LPWSTR), ("tag", W.DWORD),
                ("dependencies", W.LPWSTR), ("account", W.LPWSTR), ("display", W.LPWSTR)]


def bind(name, args, result=W.BOOL):
    fn = getattr(advapi, name)
    fn.argtypes, fn.restype = args, result
    return fn


open_manager = bind("OpenSCManagerW", [W.LPCWSTR, W.LPCWSTR, W.DWORD], W.HANDLE)
open_service = bind("OpenServiceW", [W.HANDLE, W.LPCWSTR, W.DWORD], W.HANDLE)
close_handle = bind("CloseServiceHandle", [W.HANDLE])
query_status = bind("QueryServiceStatus", [W.HANDLE, C.POINTER(Status)])
query_config = bind("QueryServiceConfigW", [W.HANDLE, C.c_void_p, W.DWORD, C.POINTER(W.DWORD)])
change_config = bind("ChangeServiceConfigW", [W.HANDLE, W.DWORD, W.DWORD, W.DWORD, W.LPCWSTR, W.LPCWSTR, C.c_void_p, W.LPCWSTR, W.LPCWSTR, W.LPCWSTR, W.LPCWSTR])
change_config2 = bind("ChangeServiceConfig2W", [W.HANDLE, W.DWORD, C.c_void_p])
control_service = bind("ControlService", [W.HANDLE, W.DWORD, C.POINTER(Status)])
start_service = bind("StartServiceW", [W.HANDLE, W.DWORD, C.c_void_p])


def check(ok):
    if not ok:
        raise C.WinError(C.get_last_error())
    return ok


@contextmanager
def handle(name, access=5):
    manager = check(open_manager(None, None, 1))
    service = None
    try:
        service = check(open_service(manager, name, access))
        yield service
    finally:
        if service:
            close_handle(service)
        close_handle(manager)


def config_of(service):
    needed = W.DWORD()
    query_config(service, None, 0, C.byref(needed))
    if not needed.value:
        raise C.WinError(C.get_last_error())
    buffer = C.create_string_buffer(needed.value)
    check(query_config(service, buffer, needed, C.byref(needed)))
    c = C.cast(buffer, C.POINTER(Config)).contents
    return {"command": c.binary or "", "start": c.start, "error_control": c.error,
            "service_type": c.type, "display": c.display or ""}


def state_of(service):
    return read_status(service)[0]


def read_status(service):
    status = Status()
    check(query_status(service, C.byref(status)))
    state = {1: "Stopped", 2: "StartPending", 3: "StopPending", 4: "Running", 7: "Paused"}.get(status.state, "Unknown")
    return state, status.controls


def powershell(script, payload=None, timeout=60):
    # Only constant scripts. Data goes over stdin; never interpreted as PowerShell code.
    executable = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    prefix = "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; [Console]::InputEncoding=[Text.UTF8Encoding]::new(); [Console]::OutputEncoding=[Text.UTF8Encoding]::new(); "
    encoded = base64.b64encode((prefix + script).encode("utf-16le")).decode("ascii")
    environment = os.environ.copy()
    # A parent PowerShell 7 host can otherwise inject incompatible modules into 5.1.
    environment["PSModulePath"] = str(executable.parent / "Modules")
    result = subprocess.run([str(executable), "-NoLogo", "-NoProfile", "-NonInteractive", "-OutputFormat", "Text", "-EncodedCommand", encoded],
                            input=json.dumps(payload) if payload is not None else "", capture_output=True,
                            encoding="utf-8", errors="replace", timeout=timeout,
                            creationflags=subprocess.CREATE_NO_WINDOW, env=environment)
    if result.returncode:
        raise RuntimeError("Windows 查询失败：" + result.stderr[-1200:])
    return json.loads(result.stdout.lstrip("\ufeff") or "null")


def attest(paths):
    paths = list(dict.fromkeys(p for p in paths if p))
    if not paths:
        return {}
    values = powershell(r"""
    $items = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $out = @(foreach ($entry in $items) {
      $p = [string]$entry
      try {
        $before = (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash
        $s = Get-AuthenticodeSignature -LiteralPath $p
        $publisher = ''
        if ($s.SignerCertificate) { $publisher = $s.SignerCertificate.GetNameInfo([Security.Cryptography.X509Certificates.X509NameType]::SimpleName, $false) }
        $hash = (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash
        if ($before -ne $hash) { throw 'File changed during verification' }
        [pscustomobject]@{path=$p; status=[string]$s.Status; publisher=$publisher; digest=$hash}
      } catch { [pscustomobject]@{path=$p; status='Unreadable'; publisher=''; digest=''} }
    })
    ConvertTo-Json -InputObject $out -Compress
    """, paths)
    return {v["path"].casefold(): v for v in values}


class RegistryJournal:
    """HKLM inherits administrator-write ACLs; no unprivileged editable recovery files."""
    KEY = r"SOFTWARE\AntiCheatSwitchboard"

    def read(self):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, self.KEY, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
                data = json.loads(winreg.QueryValueEx(key, "JournalV1")[0])
        except FileNotFoundError:
            return []
        if not isinstance(data, list) or any(not isinstance(r, dict) or not {"id", "at", "before", "status"} <= r.keys() for r in data):
            raise ValueError("恢复记录格式损坏，已停止操作")
        return data

    def write(self, records):
        with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, self.KEY, 0, winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY) as key:
            winreg.SetValueEx(key, "JournalV1", 0, winreg.REG_SZ, json.dumps(records, ensure_ascii=False))
            winreg.FlushKey(key)

    def trusted(self):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, self.KEY, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
                value = json.loads(winreg.QueryValueEx(key, "TrustV1")[0])
                if not isinstance(value, list):
                    raise ValueError("本机登记记录损坏")
                return value
        except FileNotFoundError:
            return []

    def enroll(self, item):
        trusted = self.trusted()
        trusted.append(list(item.identity()))
        with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, self.KEY, 0, winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY) as key:
            winreg.SetValueEx(key, "TrustV1", 0, winreg.REG_SZ, json.dumps(trusted, ensure_ascii=False))
            winreg.FlushKey(key)


class WindowsBackend:
    @staticmethod
    def is_admin():
        return bool(C.windll.shell32.IsUserAnAdmin())

    def inspect(self, name, verify=True):
        with handle(name) as service:
            values = config_of(service)
            state, controls = read_status(service)
        path = binary_path(values["command"], os.environ["SystemRoot"])
        provider = candidate(name, path)
        if provider is None:
            raise ValueError("不属于反作弊目录")
        delayed = False
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, "SYSTEM\\CurrentControlSet\\Services\\" + name) as key:
            try:
                delayed = bool(winreg.QueryValueEx(key, "DelayedAutoStart")[0])
            except FileNotFoundError:
                pass
        item = Component(name=name, provider=provider.key, kind="driver" if values["service_type"] & 3 else "service",
                         path=path, state=state, delayed=delayed, controls_accepted=controls, **values)
        if verify:
            self.add_signature(item, attest([path]))
        return item

    @staticmethod
    def add_signature(item, signatures):
        sig = signatures.get(item.path.casefold(), {})
        item.signature, item.publisher, item.digest = sig.get("status", "Unknown"), sig.get("publisher", ""), sig.get("digest", "")

    def processes(self):
        return process_snapshot()

    def blockers(self, provider):
        # The list is intentionally advisory, not a claim that all games are discoverable.
        games = {g.casefold() for p in PROVIDERS for g in p.games}
        return sorted({p["Name"] for p in self.processes() if p["Name"].casefold() in games})

    def scan(self):
        items, warnings = [], []
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services") as root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                name = winreg.EnumKey(root, i)
                try:
                    with winreg.OpenKey(root, name) as sub:
                        try:
                            command = winreg.QueryValueEx(sub, "ImagePath")[0]
                        except FileNotFoundError:
                            command = ""
                    if not candidate(name, binary_path(command, os.environ["SystemRoot"])):
                        continue
                    items.append(self.inspect(name, verify=False))
                except OSError as exc:
                    if candidate(name):
                        warnings.append(f"{name}：无法读取（{exc.winerror}）")
        procs = self.processes()  # Failure must be visible, not silently treated as an empty process list.
        for p in procs:
            provider = candidate("", p.get("ExecutablePath") or p["Name"])
            if provider:
                items.append(Component(name=p["Name"], display=p["Name"], provider=provider.key, kind="process",
                                       path=p.get("ExecutablePath") or "", command="", state="Running", start=3, pid=p["ProcessId"]))
        signatures = attest([i.path for i in items])
        for item in items:
            self.add_signature(item, signatures)
        virtual = [p["Name"] for p in procs if p["Name"].casefold() in ("virtualbox.exe", "virtualboxvm.exe", "vboxheadless.exe", "vmware.exe", "vmware-vmx.exe")]
        return items, warnings, sorted(set(virtual))

    @contextmanager
    def session(self, expected):
        with handle(expected.name, 0x37) as service:
            actual = config_of(service)
            if any(actual[k] != getattr(expected, k) for k in ("command", "start", "service_type", "error_control")):
                raise RuntimeError("服务设置已变化，请刷新后重试")
            if state_of(service) != expected.state:
                raise RuntimeError("运行状态已变化，请刷新后重试")
            # Recheck content after signature verification and before the first write.
            with open(expected.path, "rb") as file:
                digest = hashlib.file_digest(file, "sha256").hexdigest().upper()
            if digest != expected.digest.upper():
                raise RuntimeError("组件文件在核验后发生变化")
            yield ServiceSession(service)


class ServiceSession:
    def __init__(self, service):
        self.service = service

    def configure(self, start, delayed):
        check(change_config(self.service, 0xFFFFFFFF, start, 0xFFFFFFFF, None, None, None, None, None, None, None))
        # SERVICE_CONFIG_DELAYED_AUTO_START_INFO applies to Win32 services, not drivers.
        if start == 2 and config_of(self.service)["service_type"] == 16:
            flag = W.BOOL(delayed)
            check(change_config2(self.service, 3, C.byref(flag)))
        if config_of(self.service)["start"] != start:
            raise RuntimeError("启动设置验证失败")

    def wait_for(self, wanted):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if state_of(self.service) == wanted:
                return
            time.sleep(0.25)
        raise TimeoutError("等待超时；请刷新核验，不代表操作已成功")

    def stop(self):
        state, controls = read_status(self.service)
        if state == "Stopped":
            return
        if state != "Running" or not controls & 1:
            raise RuntimeError("组件当前不接受正常停止请求，请刷新核验")
        status = Status()
        check(control_service(self.service, 1, C.byref(status)))
        self.wait_for("Stopped")

    def start(self):
        if state_of(self.service) == "Running":
            return
        check(start_service(self.service, 0, None))
        self.wait_for("Running")


def acquire_instance():
    kernel = C.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [C.c_void_p, W.BOOL, W.LPCWSTR]
    kernel.CreateMutexW.restype = W.HANDLE
    mutex = kernel.CreateMutexW(None, False, "Global\\AntiCheatSwitchboard.Desktop.v1")
    if not mutex or C.get_last_error() == 183:
        raise RuntimeError("已有管理窗口运行，或无法取得独占锁。请关闭另一窗口后重试。")
    return mutex


def process_snapshot():
    """Toolhelp works without WMI and without administrator privileges."""
    class Entry(C.Structure):
        _fields_ = [("size", W.DWORD), ("usage", W.DWORD), ("pid", W.DWORD),
                    ("heap", C.c_size_t), ("module", W.DWORD), ("threads", W.DWORD),
                    ("parent", W.DWORD), ("priority", W.LONG), ("flags", W.DWORD), ("exe", W.WCHAR * 260)]
    kernel = C.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes = [W.DWORD, W.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = W.HANDLE
    kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = [W.HANDLE, C.POINTER(Entry)]
    kernel.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    kernel.OpenProcess.restype = W.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD)]
    kernel.CloseHandle.argtypes = [W.HANDLE]
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    if snapshot == C.c_void_p(-1).value:
        raise C.WinError(C.get_last_error())
    entries = []
    try:
        entry = Entry()
        entry.size = C.sizeof(Entry)
        ok = kernel.Process32FirstW(snapshot, C.byref(entry))
        while ok:
            path = ""
            process = kernel.OpenProcess(0x1000, False, entry.pid)
            if process:
                try:
                    size = W.DWORD(32768)
                    buffer = C.create_unicode_buffer(size.value)
                    if kernel.QueryFullProcessImageNameW(process, 0, buffer, C.byref(size)):
                        path = buffer.value
                finally:
                    kernel.CloseHandle(process)
            entries.append({"Name": entry.exe, "ProcessId": entry.pid, "ExecutablePath": path})
            ok = kernel.Process32NextW(snapshot, C.byref(entry))
        if C.get_last_error() != 18:
            raise C.WinError(C.get_last_error())
    finally:
        kernel.CloseHandle(snapshot)
    return entries


def elevate():
    import sys
    executable = sys.executable
    args = [] if getattr(sys, "frozen", False) else [str(Path(__file__).resolve().parents[1] / "run.py")]
    shell = C.windll.shell32.ShellExecuteW
    shell.argtypes = [W.HWND, W.LPCWSTR, W.LPCWSTR, W.LPCWSTR, W.LPCWSTR, C.c_int]
    shell.restype = C.c_void_p
    result = shell(None, "runas", executable, subprocess.list2cmdline(args + ["--wait-instance"]), str(Path(executable).parent), 1)
    if result is None or result <= 32:
        raise RuntimeError("管理员授权未完成")
