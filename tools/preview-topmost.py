"""Seelen helpers (no WebView, ~15 MB):
1. keep the app-preview popup above the dock;
2. hide the preview quickly after the cursor leaves;
3. keep the Seelen settings window invisible right after a restart (WinEvent hook,
   so it is hidden the moment it is shown instead of flashing);
4. watchdog: if dock/toolbar windows vanish while seelen-ui is still running
   (e.g. after a display hot-plug, Seelen 2.8.13 fails to recreate them with
   WebviewLabelAlreadyExists), restart seelen-ui to bring them back.
"""
import ctypes
import json
import os
import subprocess
import time
from ctypes import wintypes as w

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SW_HIDE = 0
WM_CLOSE = 0x0010
PM_REMOVE = 0x0001

EVENT_OBJECT_SHOW = 0x8002
WINEVENT_OUTOFCONTEXT = 0x0000
WINEVENT_SKIPOWNPROCESS = 0x0002

PREVIEW_TITLES = {"应用预览", "App Preview", "App preview", "预览"}
DOCK_TITLES = {"停靠栏/任务栏", "Dock", "Taskbar"}
SETTINGS_TITLES = {"Seelen UI 设置", "Seelen UI Settings"}
LEAVE_GRACE = 0.06  # seconds outside before hiding the preview
SETTINGS_GRACE = 25.0  # keep settings hidden for N seconds after Seelen (re)starts
DOCK_MISSING_GRACE = 35.0  # let widgets load this long before treating a missing dock as broken
WATCHDOG_INTERVAL = 2.0
RESTART_COOLDOWN = 90.0

_WATCHDOG_LOG = os.path.join(
    os.environ.get("LOCALAPPDATA", ""), "SeelenTools", "watchdog.log"
)


def log(msg):
    try:
        os.makedirs(os.path.dirname(_WATCHDOG_LOG), exist_ok=True)
        with open(_WATCHDOG_LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def dock_enabled_in_settings():
    """True/False from settings.json; None if unreadable (then do not act)."""
    path = os.path.join(
        os.environ.get("APPDATA", ""), "com.seelen.seelen-ui", "settings.json"
    )
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return bool(data.get("byWidget", {}).get("@seelen/weg", {}).get("enabled", False))
    except (OSError, ValueError, AttributeError):
        return None


def has_dock_window():
    found = False

    def cb(hwnd, _):
        nonlocal found
        if _class(hwnd) == "Tauri Window" and _title(hwnd) in DOCK_TITLES:
            found = True
            return False
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return found


def seelen_exe_path(pid):
    """Resolve seelen-ui.exe path; fall back to the default install location."""
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if h:
        try:
            size = w.DWORD(1024)
            buf = ctypes.create_unicode_buffer(1024)
            if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return buf.value
        finally:
            kernel32.CloseHandle(h)
    default = r"C:\Program Files\Seelen\Seelen UI\seelen-ui.exe"
    return default if os.path.exists(default) else ""


def restart_seelen(pid):
    exe = seelen_exe_path(pid)
    if not exe:
        log("watchdog: dock missing but seelen-ui.exe path unknown; skip restart")
        return False
    log(f"watchdog: dock window missing (pid={pid}); restarting seelen-ui")
    subprocess.run(["taskkill", "/F", "/IM", "seelen-ui.exe"], capture_output=True)
    time.sleep(1.5)
    subprocess.Popen(
        [exe], cwd=os.path.dirname(exe), close_fds=True, creationflags=0x00000008
    )
    return True

EnumProc = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
WinEventProc = ctypes.WINFUNCTYPE(None, w.HANDLE, w.DWORD, w.HWND, w.LONG, w.LONG, w.DWORD, w.DWORD)

user32.SetWinEventHook.restype = w.HANDLE
user32.SetWinEventHook.argtypes = [
    w.DWORD, w.DWORD, w.HANDLE, WinEventProc, w.DWORD, w.DWORD, w.DWORD
]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", w.HWND), ("message", w.UINT), ("wParam", w.WPARAM),
        ("lParam", w.LPARAM), ("time", w.DWORD), ("pt", w.POINT),
    ]


TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", w.DWORD), ("cntUsage", w.DWORD), ("th32ProcessID", w.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)), ("th32ModuleID", w.DWORD),
        ("cntThreads", w.DWORD), ("th32ParentProcessID", w.DWORD), ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", w.DWORD), ("szExeFile", w.WCHAR * 260),
    ]


kernel32.CreateToolhelp32Snapshot.restype = w.HANDLE
kernel32.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
kernel32.Process32FirstW.argtypes = [w.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.OpenProcess.restype = w.HANDLE
kernel32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
kernel32.QueryFullProcessImageNameW.restype = w.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [
    w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)
]


def seelen_pid():
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return 0
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == "seelen-ui.exe":
                return int(entry.th32ProcessID)
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return 0


def seelen_count():
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return 0
    n = 0
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == "seelen-ui.exe":
                n += 1
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return n


def _class(hwnd):
    buf = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, buf, 64)
    return buf.value


def _title(hwnd):
    buf = ctypes.create_unicode_buffer(128)
    user32.GetWindowTextW(hwnd, buf, 128)
    return buf.value


def _rect(hwnd):
    r = w.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


def is_settings(hwnd):
    return _class(hwnd) == "Tauri Window" and _title(hwnd) in SETTINGS_TITLES


def scan():
    previews, docks, settings = [], [], []
    screen_h = user32.GetSystemMetrics(1)

    def cb(hwnd, _):
        if _class(hwnd) != "Tauri Window":
            return True
        title = _title(hwnd)
        l, t, r, b = _rect(hwnd)
        width, height = r - l, b - t

        if title in PREVIEW_TITLES:
            if user32.IsWindowVisible(hwnd):
                previews.append((hwnd, (l, t, r, b)))
            return True

        if is_settings(hwnd):
            if user32.IsWindowVisible(hwnd):
                settings.append(hwnd)
            return True

        if title in DOCK_TITLES or (width > screen_h // 2 and b >= screen_h - 2):
            docks.append((l, t, r, b))
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return previews, docks, settings


def in_rect(x, y, rect, pad=4):
    l, t, r, b = rect
    return (l - pad) <= x <= (r + pad) and (t - pad) <= y <= (b + pad)


state = {"started_at": 0.0, "second_launch_at": 0.0}


def on_object_show(hook, event, hwnd, id_object, id_child, thread_id, event_time):
    """Close the settings window the instant it is shown, right after a restart
    or when a second seelen-ui.exe instance is launched (that is what opens it)."""
    if not hwnd:
        return
    within_grace = time.time() - state["started_at"] < SETTINGS_GRACE
    second_launch = time.time() - state["second_launch_at"] < 3.0 or seelen_count() >= 2
    if not (within_grace or second_launch):
        return
    if is_settings(hwnd):
        user32.SendMessageW(hwnd, WM_CLOSE, 0, 0)


def main():
    # single instance: a second copy would fight over the same windows
    kernel32.CreateMutexW.restype = w.HANDLE
    kernel32.CreateMutexW.argtypes = [w.LPVOID, w.BOOL, w.LPCWSTR]
    ctypes.set_last_error(0)
    mutex = kernel32.CreateMutexW(None, False, "Local\\SeelenTools.PreviewTopmost")
    if ctypes.get_last_error() == 183 or not mutex:  # ERROR_ALREADY_EXISTS
        return
    globals()["_mutex"] = mutex  # keep the handle alive for the process lifetime

    hook_proc = WinEventProc(on_object_show)
    hook = user32.SetWinEventHook(
        EVENT_OBJECT_SHOW, EVENT_OBJECT_SHOW, 0, hook_proc, 0, 0,
        WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS,
    )

    left_at = None
    last_pid = 0
    closed_settings = set()
    msg = MSG()
    last_watchdog = 0.0
    last_restart = 0.0

    while True:
        # dispatch WinEvent callbacks
        while user32.PeekMessageW(ctypes.byref(msg), 0, 0, 0, PM_REMOVE):
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        pid = seelen_pid()
        if pid and pid != last_pid:
            last_pid = pid
            state["started_at"] = time.time()
            closed_settings = set()

        # a second seelen-ui.exe launch is what makes Tauri pop the settings window
        if seelen_count() >= 2:
            state["second_launch_at"] = time.time()

        previews, docks, settings = scan()

        # watchdog: seelen-ui alive but its dock/toolbar windows never came back
        # (Seelen 2.8.13 loses widget webviews on display hot-plug / Explorer change)
        now = time.time()
        if (
            pid
            and now - last_watchdog >= WATCHDOG_INTERVAL
            and now - state["started_at"] >= DOCK_MISSING_GRACE
            and now - last_restart >= RESTART_COOLDOWN
        ):
            last_watchdog = now
            if dock_enabled_in_settings() and not has_dock_window():
                if restart_seelen(pid):
                    last_restart = now
                    state["started_at"] = now
                    time.sleep(0.05)
                    continue

        # fallback: close any settings window that slipped past the hook
        recent = time.time() - state["second_launch_at"] < 3.0
        if pid and (recent or time.time() - state["started_at"] < SETTINGS_GRACE):
            for hwnd in settings:
                if hwnd not in closed_settings:
                    user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
                    closed_settings.add(hwnd)

        if not previews:
            left_at = None
            time.sleep(0.03)
            continue

        pt = w.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        x, y = pt.x, pt.y

        for hwnd, rect in previews:
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

            over_bar = False
            for d in docks:
                dl, dt, dr, db = d
                bar_top = db - int((db - dt) * 0.24)
                if dl - 2 <= x <= dr + 2 and y >= bar_top:
                    over_bar = True
                    break
            over_preview = in_rect(x, y, rect)
            if over_bar or over_preview:
                left_at = None
            else:
                if left_at is None:
                    left_at = time.time()
                elif time.time() - left_at >= LEAVE_GRACE:
                    user32.ShowWindow(hwnd, SW_HIDE)
                    left_at = None

        time.sleep(0.03)


if __name__ == "__main__":
    main()
