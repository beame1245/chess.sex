"""Register a system-wide F8 hotkey on Windows."""

from __future__ import annotations

import ctypes
import platform
import threading
from ctypes import wintypes
from typing import Callable

WM_HOTKEY = 0x0312
VK_F8 = 0x77
HOTKEY_ID = 0x4A31


class GlobalF8Hotkey:
    def __init__(self, callback: Callable[[], None]) -> None:
        self.callback = callback
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.error: str | None = None

    def start(self) -> None:
        if platform.system() != "Windows":
            self.error = "Phím nóng toàn hệ thống chỉ hỗ trợ Windows."
            return
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        user32 = ctypes.windll.user32
        if not user32.RegisterHotKey(None, HOTKEY_ID, 0, VK_F8):
            self.error = "Không đăng ký được F8; có thể ứng dụng khác đang sử dụng phím này."
            return

        message = wintypes.MSG()
        try:
            while not self._stop.is_set():
                result = user32.GetMessageW(ctypes.byref(message), None, 0, 0)
                if result <= 0:
                    break
                if message.message == WM_HOTKEY and message.wParam == HOTKEY_ID:
                    self.callback()
        finally:
            user32.UnregisterHotKey(None, HOTKEY_ID)

    def stop(self) -> None:
        self._stop.set()
        # Post a benign thread message to wake GetMessageW.
        if self._thread and self._thread.is_alive():
            user32 = ctypes.windll.user32
            thread_id = getattr(self._thread, "native_id", None)
            if thread_id:
                user32.PostThreadMessageW(thread_id, 0x0012, 0, 0)
