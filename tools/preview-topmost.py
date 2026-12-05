"""Keep Seelen's app-preview popup above the dock.

The preview is a separate top-level window; the dock is also topmost, so when
the dock gets activated (hover) it paints over the preview. This tiny loop
re-raises the preview whenever it becomes visible.
"""
import ctypes
import time
from ctypes import wintypes as w

user32 = ctypes.WinDLL("user32", use_last_error=True)

HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010

TITLES = {"应用预览", "App Preview", "App preview", "预览"}

EnumProc = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)


def find_preview():
    found = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if cls.value != "Tauri Window":
            return True
        title = ctypes.create_unicode_buffer(128)
        user32.GetWindowTextW(hwnd, title, 128)

        rect = w.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        width = rect.right - rect.left
        height = rect.bottom - rect.top

        by_title = title.value in TITLES
        # fallback: small popup in the lower half of the screen
        by_geom = 120 < width < 900 and 140 < height < 600 and rect.top > 900
        if by_title or by_geom:
            found.append(hwnd)
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return found


def main():
    while True:
        for hwnd in find_preview():
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        time.sleep(0.15)


if __name__ == "__main__":
    main()
