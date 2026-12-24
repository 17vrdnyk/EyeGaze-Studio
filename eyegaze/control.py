"""Interaction logic independent of the OS. Nothing here opens a camera on import."""

import ctypes
import sys

import numpy as np


class Desktop:
    """Only the tracking thread calls these methods. Preview never emits input."""

    def __init__(self, enabled, size):
        self.enabled, self.size = enabled, size
        self.win = ctypes.windll.user32 if sys.platform == "win32" else None
        if enabled and self.win is None:
            raise RuntimeError(
                "Choose Preview or a BLE route on this operating system."
            )
        self.f8 = False

    def keys(self):
        if self.win is None:
            return False, False
        key = self.win.GetAsyncKeyState
        down = bool(key(0x77) & 0x8000)
        toggle, self.f8 = down and not self.f8, down
        return bool(key(0x1B) & 0x8000), toggle

    def emit(self, point, click):
        if not self.enabled or point is None:
            return
        if (self.win.GetSystemMetrics(0), self.win.GetSystemMetrics(1)) != self.size:
            raise RuntimeError("Primary display changed. Restart and recalibrate.")
        if self.win.GetAsyncKeyState(0x1B) & 0x8000:
            return
        x, y = np.rint(point).astype(int)
        if not self.win.SetCursorPos(int(x), int(y)):
            raise RuntimeError("Windows refused pointer control.")
        if click:
            down, up = (2, 4) if click == "left" else (8, 16)
            self.win.mouse_event(down, 0, 0, 0, 0)
            self.win.mouse_event(up, 0, 0, 0, 0)
