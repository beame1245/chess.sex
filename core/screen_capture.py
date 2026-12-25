"""Capture a selected Windows monitor to an image file."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import mss
from PIL import Image


def list_monitors() -> list[dict[str, int]]:
    """Return monitor geometry. Index 1 is the first physical monitor."""
    with mss.mss() as capture:
        return [dict(monitor) for monitor in capture.monitors[1:]]


def capture_monitor(monitor_index: int, output_path: str | Path) -> Path:
    """Capture a physical monitor; monitor_index is zero-based for the UI."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with mss.mss() as capture:
        monitors = capture.monitors[1:]
        if not monitors:
            raise RuntimeError("Không tìm thấy màn hình nào.")
        if monitor_index < 0 or monitor_index >= len(monitors):
            raise IndexError("Chỉ số màn hình không hợp lệ.")
        shot = capture.grab(monitors[monitor_index])
        image = Image.frombytes("RGB", shot.size, shot.rgb)
        image.save(output, format="PNG")
    return output
