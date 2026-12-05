"""
dock-focus.py - click behaviour for dock items.

Usage:
    pythonw dock-focus.py <exe-name-or-path> [launch-args...]

Behaviour:
    1. find processes whose image name matches
    2. find their top-level windows (visible OR hidden)
    3. if found -> restore / show / bring to foreground
    4. if no process -> launch it
"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes as w

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LOG_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "SeelenTools")
LOG = os.path.join(LOG_DIR, "dock-focus.log")

# short aliases so the dock can call it without quoting paths that contain spaces
ALIASES = {
    "weixin": r"C:\Program Files\Tencent\Weixin\Weixin.exe",
    "antigravity": r"C:\Users\22972\AppData\Local\Programs\antigravity\Antigravity.exe",
    "bilibili": r"D:\apps\bilibili\哔哩哔哩.exe",
    "kugou": r"E:\HRSoftstore\Install\kugouyinyue\KuGou.exe",
    "btclient": r"D:\apps\bt-client\bt-client.exe",
    "workbuddy": r"D:\apps\WorkBuddy\versions\5.12.3\WorkBuddy-app.exe",
}


def log(msg):
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except Exception:
        pass


TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
SW_SHOW = 5
SW_RESTORE = 9


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", w.DWORD),
        ("cntUsage", w.DWORD),
        ("th32ProcessID", w.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", w.DWORD),
        ("cntThreads", w.DWORD),
        ("th32ParentProcessID", w.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", w.DWORD),
        ("szExeFile", w.WCHAR * 260),
    ]


kernel32.CreateToolhelp32Snapshot.restype = w.HANDLE
kernel32.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
kernel32.Process32FirstW.argtypes = [w.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]


def pids_by_name(exe_name):
    """All pids whose image name matches exe_name (case-insensitive)."""
    target = os.path.basename(exe_name).lower()
    if not target.endswith(".exe"):
        target += ".exe"
    pids = set()
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE_VALUE or not snap:
        return pids
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == target:
                pids.add(int(entry.th32ProcessID))
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return pids


NOISE_CLASSES = {
    "IME",
    "MSCTFIME UI",
    "Base_PowerMessageWindow",
    "Chrome_SystemMessageWindow",
    "DisplayICC_SystemMessageWindow",
    "libusb-1.0-windows-hotplug",
    "WxTrayIconMessageWindowClass",
    "ToolTipWindow",
    "Windows.UI.Core.CoreWindow",
}

EnumProc = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)


def windows_for_pids(pids):
    found = []

    def cb(hwnd, _):
        pid = w.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value not in pids:
            return True
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        if cls.value in NOISE_CLASSES or "messagewindow" in cls.value.lower():
            return True
        ex = user32.GetWindowLongW(hwnd, -20)
        if ex & 0x00000080:  # WS_EX_TOOLWINDOW
            return True
        rect = w.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        width, height = rect.right - rect.left, rect.bottom - rect.top
        if width <= 0 or height <= 0:
            return True
        title = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, title, 512)
        if "messagewindow" in title.value.lower():
            return True
        visible = bool(user32.IsWindowVisible(hwnd))
        found.append(
            {
                "hwnd": hwnd,
                "visible": visible,
                "title": title.value,
                "class": cls.value,
                "area": width * height,
            }
        )
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return found


def bring_to_front(hwnd):
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    else:
        user32.ShowWindow(hwnd, SW_SHOW)

    fg = user32.GetForegroundWindow()
    tid_fg = user32.GetWindowThreadProcessId(fg, None)
    tid_me = kernel32.GetCurrentThreadId()
    attached = False
    if tid_fg and tid_fg != tid_me:
        attached = bool(user32.AttachThreadInput(tid_me, tid_fg, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(tid_me, tid_fg, False)


def main():
    if len(sys.argv) < 2:
        log("no target")
        return 2
    target = sys.argv[1]
    extra = sys.argv[2:]
    target = ALIASES.get(target.lower(), target)

    pids = pids_by_name(target)
    log(f"target={target!r} pids={sorted(pids)}")

    if pids:
        wins = windows_for_pids(pids)
        # visible + titled first, then biggest
        wins.sort(key=lambda x: (x["visible"], bool(x["title"]), x["area"]), reverse=True)
        for winfo in wins:
            log(f"  window visible={winfo['visible']} area={winfo['area']} class={winfo['class']!r} title={winfo['title']!r}")
        for winfo in wins:
            if winfo["visible"] or (winfo["title"] and winfo["area"] > 40000):
                bring_to_front(winfo["hwnd"])
                log(f"focused hwnd={winfo['hwnd']}")
                return 0
        log("process running but no usable window, launching anyway")

    cmd = [target] + extra
    subprocess.Popen(cmd, close_fds=True, creationflags=0x00000008)  # DETACHED_PROCESS
    log(f"launched {cmd}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
