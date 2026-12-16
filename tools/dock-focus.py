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

# Apps that expose their own global wake hotkey. For these we MUST NOT:
#   - re-launch the exe (Weixin opens a NEW login window instead of focusing)
#   - force ShowWindow on a hidden window (fights Qt show-hide state machine
#     and freezes the UI — the original "Weixin hangs" bug)
# Instead we send the app's own wake hotkey, which is its sanctioned wake path.
HOTKEY_WAKE = {
    "weixin": ((0x11, 0x12, 0x57),),  # Ctrl + Alt + W
}

# Traditional Win32 self-drawn apps (KuGou etc.). Unlike Qt/Chromium apps,
# these have no fragile show-hide state machine, so restoring the main window
# with ShowWindow(SW_RESTORE) + SetForegroundWindow is safe and does NOT hang
# the UI. Their exe is single-instance, so re-launching only spawns a process
# without opening a window — that is why the taskbar click looked dead.
SHOWWINDOW_SAFE = {
    "kugou",
}

# Main-window class whitelist per app stem. Helper/sub windows of the same app
# use sibling classes, so we lock the class instead of trusting window area.
MAIN_WINDOW_CLASSES = {
    "kugou": ("kugou_ui",),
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
SW_SHOWNORMAL = 1
SW_RESTORE = 9
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_SHOWWINDOW = 0x0040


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
    # KuGou internal helper windows — AsyncDNSWinClass is full-screen sized
    # (1920x964) so a naive "biggest window" pick grabs it instead of the
    # real main window, popping an empty white box.
    "AsyncDNSWinClass",
    "Kugou::MediaEventNotifyWindow",
    "Kugou_infra_WidgetWin_0",
    "FilterGraphWindow",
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
        user32.ShowWindow(hwnd, SW_SHOWNORMAL)

    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0,  # HWND_TOP
                        SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
    # async repaint (never blocks on a hung target)
    user32.InvalidateRect(hwnd, None, True)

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


def is_hung(hwnd, timeout_ms=400):
    """True when the window's thread does not answer WM_NULL within timeout."""
    result = ctypes.c_size_t(0)
    ok = user32.SendMessageTimeoutW(
        hwnd, 0x0000, 0, 0, 0x0002, timeout_ms, ctypes.byref(result)  # SMTO_ABORTIFHUNG
    )
    return not ok


def restart_app(target, pids):
    """Kill the whole process tree (Chromium apps spawn many children), then relaunch."""
    # taskkill /T /F kills the tree, which TerminateProcess on the root does not.
    exe = os.path.basename(target)
    subprocess.run(
        ["taskkill", "/F", "/T", "/IM", exe],
        capture_output=True, creationflags=0x08000000,  # CREATE_NO_WINDOW
    )
    time.sleep(1.0)
    subprocess.Popen([target], close_fds=True, creationflags=0x00000008)


def hotkey_wake_for(target):
    """Return the wake-hotkey combos for this app, or None if it has none.

    Matches either the alias key (e.g. 'weixin') or the exe stem.
    """
    base = os.path.basename(target).lower()
    stem = os.path.splitext(base)[0]
    if stem in HOTKEY_WAKE:
        return HOTKEY_WAKE[stem]
    if target.lower() in HOTKEY_WAKE:
        return HOTKEY_WAKE[target.lower()]
    return None


def send_hotkey(combo):
    """Simulate a key combo (tuple of virtual-key codes)."""
    KEYEVENTF_KEYUP = 0x0002
    for vk in combo:
        user32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(combo):
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


def showwindow_safe_for(target):
    """True when the app is a traditional Win32 self-drawn app whose main
    window can be safely restored with ShowWindow (no fragile state machine)."""
    base = os.path.basename(target).lower()
    stem = os.path.splitext(base)[0]
    return stem in SHOWWINDOW_SAFE or target.lower() in SHOWWINDOW_SAFE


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
        # Apps with a wake hotkey (Weixin/KuGou): send it. This is their own
        # sanctioned wake path — never re-launch (Weixin opens a NEW login
        # window) and never force ShowWindow on a hidden window (freezes Qt UI).
        combos = hotkey_wake_for(target)
        if combos:
            wins = windows_for_pids(pids)
            visible_main = any(
                w["visible"] and w["title"] for w in wins if w["area"] > 40000
            )
            if visible_main:
                # already on screen -> just bring the biggest titled window up
                best = max(
                    (w for w in wins if w["title"]),
                    key=lambda w: (w["visible"], w["area"]),
                    default=None,
                )
                if best:
                    log(f"already visible, focusing hwnd={best['hwnd']}")
                    bring_to_front(best["hwnd"])
                    return 0
            log(f"hidden -> sending wake hotkey {combos[0]}")
            send_hotkey(combos[0])
            return 0

        # Traditional Win32 self-drawn apps (KuGou): safe to restore the main
        # window directly. Re-launching only spawns a process with no window.
        if showwindow_safe_for(target):
            wins = windows_for_pids(pids)
            for winfo in wins:
                log(f"  window visible={winfo['visible']} area={winfo['area']} class={winfo['class']!r} title={winfo['title']!r}")
            # Pick the real main window: it must match a known main-window class
            # and carry the app name in its title. Area alone is unreliable —
            # helper windows (AsyncDNSWinClass) can be larger than the main one.
            mainwins = [
                w for w in wins
                if w["class"] in MAIN_WINDOW_CLASSES.get(
                    os.path.splitext(os.path.basename(target).lower())[0], ()
                )
                and w["area"] > 40000
                and not any(
                    bad in w["title"]
                    for bad in ("桌面歌词", "消息中心", "传歌", "歌单信息",
                                "歌曲信息", "专辑信息", "手机传歌")
                )
            ]
            best = max(
                mainwins,
                key=lambda w: (w["visible"], bool(w["title"]), w["area"]),
                default=None,
            )
            if best:
                log(f"showwindow-safe app, restoring hwnd={best['hwnd']} class={best['class']!r}")
                bring_to_front(best["hwnd"])
                return 0
            log("showwindow-safe app but no main window found, launching anyway")

        wins = windows_for_pids(pids)
        # visible + titled first, then biggest
        wins.sort(key=lambda x: (x["visible"], bool(x["title"]), x["area"]), reverse=True)
        for winfo in wins:
            log(f"  window visible={winfo['visible']} area={winfo['area']} class={winfo['class']!r} title={winfo['title']!r}")
        for winfo in wins:
            if winfo["visible"] or (winfo["title"] and winfo["area"] > 40000):
                bring_to_front(winfo["hwnd"])
                time.sleep(0.4)
                if user32.IsHungAppWindow(winfo["hwnd"]) or is_hung(winfo["hwnd"], 600):
                    # give a busy (not dead) app a second chance before killing it
                    time.sleep(1.5)
                    if user32.IsHungAppWindow(winfo["hwnd"]) or is_hung(winfo["hwnd"], 800):
                        log(f"hwnd={winfo['hwnd']} still not responding -> restarting app")
                        restart_app(target, pids)
                        return 0
                    log(f"hwnd={winfo['hwnd']} recovered after wait")
                log(f"focused hwnd={winfo['hwnd']}")
                return 0
        log("process running but no usable window, launching anyway")

    cmd = [target] + extra
    subprocess.Popen(cmd, close_fds=True, creationflags=0x00000008)  # DETACHED_PROCESS
    log(f"launched {cmd}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
