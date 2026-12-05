"""Seelen helpers (no WebView, ~15 MB):
1. keep the app-preview popup above the dock;
2. hide the preview quickly after the cursor leaves;
3. close the Seelen settings window if it pops up right after a restart.
"""
import ctypes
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

PREVIEW_TITLES = {"应用预览", "App Preview", "App preview", "预览"}
DOCK_TITLES = {"停靠栏/任务栏", "Dock", "Taskbar"}
SETTINGS_TITLES = {"Seelen UI 设置", "Seelen UI Settings"}
LEAVE_GRACE = 0.06  # seconds outside before hiding the preview
SETTINGS_GRACE = 25.0  # only auto-close settings right after Seelen (re)starts

EnumProc = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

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

        if title in SETTINGS_TITLES or ("Seelen" in title and ("设置" in title or "Settings" in title)):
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


def main():
    left_at = None
    last_pid = 0
    started_at = 0.0
    closed_settings = set()

    while True:
        pid = seelen_pid()
        if pid and pid != last_pid:
            last_pid = pid
            started_at = time.time()
            closed_settings = set()

        previews, docks, settings = scan()

        # 3) close the settings window if it pops up right after a restart
        if pid and time.time() - started_at < SETTINGS_GRACE:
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
            # 1) keep it above the dock
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

            # 2) hide quickly once the cursor left the dock bar and the preview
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
