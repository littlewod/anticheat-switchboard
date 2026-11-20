"""Start the packaged EXE in isolated demo mode, find its window, then close normally."""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
import subprocess
import time

executable = Path(__file__).resolve().parents[1] / 'dist/AntiCheatSwitchboard.exe'
user = C.WinDLL('user32', use_last_error=True)
callback_type = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
user.EnumWindows.argtypes = [callback_type, W.LPARAM]
user.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, C.c_int]
user.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
user.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
kernel = C.WinDLL('kernel32', use_last_error=True)
kernel.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
kernel.OpenProcess.restype = W.HANDLE
kernel.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD)]
kernel.CloseHandle.argtypes = [W.HANDLE]
found = []


@callback_type
def visitor(hwnd, _):
    title = C.create_unicode_buffer(512)
    user.GetWindowTextW(hwnd, title, 512)
    if 'AntiCheat Switchboard' not in title.value or '演示模式' not in title.value:
        return True
    pid = W.DWORD()
    user.GetWindowThreadProcessId(hwnd, C.byref(pid))
    process = kernel.OpenProcess(0x1000, False, pid)
    if process:
        try:
            size = W.DWORD(32768)
            path = C.create_unicode_buffer(size.value)
            if kernel.QueryFullProcessImageNameW(process, 0, path, C.byref(size)) and Path(path.value).resolve() == executable:
                found.append(hwnd)
        finally:
            kernel.CloseHandle(process)
    return True


startup = subprocess.STARTUPINFO()
startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
startup.wShowWindow = 0
process = subprocess.Popen([str(executable), '--demo'], startupinfo=startup)
try:
    deadline = time.monotonic() + 25
    while not found and time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f'Packaged application exited before creating its UI: {process.returncode}')
        user.EnumWindows(visitor, 0)
        time.sleep(.2)
    assert found, 'Packaged demo window was not created'
    time.sleep(.5)
    for window in found:
        user.PostMessageW(window, 0x10, 0, 0)
    assert process.wait(timeout=10) == 0, 'Packaged application exited with an error'
    print('Packaged EXE smoke passed: created demo UI and exited normally')
finally:
    if process.poll() is None:
        # Only this test-owned process; never target a discovered game/service.
        process.terminate()
