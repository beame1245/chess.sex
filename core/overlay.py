"""Transparent, click-through, always-on-top arrow overlay for Windows."""

from __future__ import annotations

import platform
import tkinter as tk
from typing import Any, Sequence

TRANSPARENT_KEY = "#010203"


def _point(value: Any) -> tuple[float, float]:
    if hasattr(value, "tolist"):
        value = value.tolist()
    if isinstance(value, dict):
        return float(value["x"]), float(value["y"])
    return float(value[0]), float(value[1])


def square_center(
    corners: Sequence[Any],
    square: str,
    orientation: str,
) -> tuple[float, float]:
    """Map an algebraic square to a pixel center using TL,TR,BR,BL corners."""
    if len(corners) != 4:
        raise ValueError("Cần đủ bốn góc TL, TR, BR, BL của bàn cờ.")
    if len(square) != 2 or square[0] not in "abcdefgh" or square[1] not in "12345678":
        raise ValueError(f"Ô cờ không hợp lệ: {square}")

    tl, tr, br, bl = [_point(p) for p in corners]
    file_index = ord(square[0]) - ord("a")
    rank_index = int(square[1]) - 1

    if orientation.lower() == "black":
        col = 7 - file_index
        row = rank_index
    else:
        col = file_index
        row = 7 - rank_index

    u = (col + 0.5) / 8.0
    v = (row + 0.5) / 8.0

    x = (1 - u) * (1 - v) * tl[0] + u * (1 - v) * tr[0] + u * v * br[0] + (1 - u) * v * bl[0]
    y = (1 - u) * (1 - v) * tl[1] + u * (1 - v) * tr[1] + u * v * br[1] + (1 - u) * v * bl[1]
    return x, y


class SuggestionOverlay:
    """A single-arrow transparent overlay that does not intercept mouse clicks."""

    def __init__(self, parent: tk.Misc) -> None:
        if platform.system() != "Windows":
            raise OSError("Overlay trong suốt click-through hiện chỉ hỗ trợ Windows.")

        self.window = tk.Toplevel(parent)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.window.configure(bg=TRANSPARENT_KEY)
        self.window.wm_attributes("-transparentcolor", TRANSPARENT_KEY)

        self.canvas = tk.Canvas(
            self.window,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)

        self.visible = False
        self._clickthrough_ready = False
        self._monitor: dict[str, int] | None = None
        self._initialize_clickthrough()

    def _initialize_clickthrough(self) -> None:
        try:
            import win32api
            import win32con
            import win32gui
        except ImportError as exc:
            self.window.destroy()
            raise RuntimeError("Thiếu pywin32. Chạy pip install -r requirements.txt.") from exc

        self.window.update_idletasks()
        hwnd = self.window.winfo_id()
        try:
            top_level = win32gui.GetAncestor(hwnd, win32con.GA_ROOT)
            if top_level:
                hwnd = top_level
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            style |= (
                win32con.WS_EX_LAYERED
                | win32con.WS_EX_TRANSPARENT
                | win32con.WS_EX_TOOLWINDOW
                | win32con.WS_EX_NOACTIVATE
            )
            win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, style)
            key_color = win32api.RGB(1, 2, 3)
            win32gui.SetLayeredWindowAttributes(
                hwnd,
                key_color,
                0,
                win32con.LWA_COLORKEY,
            )
            self._clickthrough_ready = True
        except Exception as exc:
            self.window.destroy()
            raise RuntimeError(f"Không bật được chế độ overlay click-through: {exc}") from exc

    def set_monitor(self, monitor: dict[str, int]) -> None:
        new_monitor = dict(monitor)
        if self._monitor == new_monitor:
            return
        self._monitor = new_monitor
        left = int(monitor["left"])
        top = int(monitor["top"])
        width = int(monitor["width"])
        height = int(monitor["height"])
        self.window.geometry(f"{width}x{height}{left:+d}{top:+d}")
        self.canvas.configure(width=width, height=height)
        self.canvas.delete("all")

    def set_suggestion(
        self,
        corners: Sequence[Any] | None,
        orientation: str,
        from_square: str,
        to_square: str,
        caption: str,
    ) -> None:
        self.canvas.delete("all")
        if not corners:
            return
        try:
            x1, y1 = square_center(corners, from_square, orientation)
            x2, y2 = square_center(corners, to_square, orientation)
        except (TypeError, ValueError, KeyError, IndexError):
            return

        # Dark outline + bright foreground makes the single best-move arrow
        # visible on both light and dark chessboard themes.
        self.canvas.create_line(
            x1, y1, x2, y2,
            fill="#101010",
            width=15,
            arrow=tk.LAST,
            arrowshape=(30, 36, 15),
            capstyle=tk.ROUND,
            tags=("suggestion",),
        )
        self.canvas.create_line(
            x1, y1, x2, y2,
            fill="#40FF72",
            width=8,
            arrow=tk.LAST,
            arrowshape=(28, 34, 14),
            capstyle=tk.ROUND,
            tags=("suggestion",),
        )
        self.canvas.create_oval(
            x1 - 10, y1 - 10, x1 + 10, y1 + 10,
            fill="#F8D948", outline="#111111", width=2,
        )
        self.canvas.create_oval(
            x2 - 13, y2 - 13, x2 + 13, y2 + 13,
            outline="#40FF72", width=4,
        )

        label_x = max(8, min(x2 + 18, int(self.canvas.winfo_width()) - 260))
        label_y = max(8, min(y2 - 34, int(self.canvas.winfo_height()) - 46))
        self.canvas.create_rectangle(
            label_x, label_y, label_x + 250, label_y + 34,
            fill="#101820", outline="#40FF72", width=2,
        )
        self.canvas.create_text(
            label_x + 125, label_y + 17,
            text=caption,
            fill="#FFFFFF",
            font=("Segoe UI", 11, "bold"),
        )

    def clear(self) -> None:
        self.canvas.delete("all")

    def show(self) -> None:
        if not self._clickthrough_ready:
            return
        self.window.deiconify()
        self.window.lift()
        try:
            import win32con
            import win32gui
            hwnd = self.window.winfo_id()
            top_level = win32gui.GetAncestor(hwnd, win32con.GA_ROOT)
            if top_level:
                hwnd = top_level
            win32gui.SetWindowPos(
                hwnd,
                win32con.HWND_TOPMOST,
                0, 0, 0, 0,
                win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                win32con.SWP_NOACTIVATE | win32con.SWP_SHOWWINDOW,
            )
        except Exception:
            pass
        self.visible = True

    def hide(self) -> None:
        self.window.withdraw()
        self.visible = False

    def toggle(self) -> bool:
        if self.visible:
            self.hide()
        else:
            self.show()
        return self.visible

    def close(self) -> None:
        try:
            self.window.destroy()
        except tk.TclError:
            pass
