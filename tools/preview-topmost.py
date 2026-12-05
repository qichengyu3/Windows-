"""Keep Seelen's app-preview popup above the dock, and hide it fast.

Two jobs:
1. the preview is a separate (topmost) window, but the dock is topmost too and
   gets raised on hover -> re-raise the preview so icons never cover it.
2. Seelen keeps the preview alive for ~400ms after the cursor leaves;
   hide it after ~120ms once the cursor is outside both the dock bar and the preview.

Verified safe: hiding it externally does not stop Seelen from showing it again.
"""
import ctypes
import time
from ctypes import wintypes as w

user32 = ctypes.WinDLL("user32", use_last_error=True)

HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SW_HIDE = 0

PREVIEW_TITLES = {"应用预览", "App Preview", "App preview", "预览"}
DOCK_TITLES = {"停靠栏/任务栏", "Dock", "Taskbar"}
LEAVE_GRACE = 0.08  # seconds outside before hiding

EnumProc = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)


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
    previews, docks = [], []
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

        # dock fallback: full-width window touching the bottom of the screen
        if title in DOCK_TITLES or (width > screen_h // 2 and b >= screen_h - 2):
            docks.append((l, t, r, b))
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return previews, docks


def in_rect(x, y, rect, pad=4):
    l, t, r, b = rect
    return (l - pad) <= x <= (r + pad) and (t - pad) <= y <= (b + pad)


def main():
    left_at = None
    while True:
        previews, docks = scan()
        if not previews:
            left_at = None
            time.sleep(0.04)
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
                bar_top = db - int((db - dt) * 0.24)  # only the visible bar, not the overflow area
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

        time.sleep(0.04)


if __name__ == "__main__":
    main()
