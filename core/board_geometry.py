"""Pure geometry helpers for mapping chess squares onto detected screen boards."""

from __future__ import annotations

from typing import Any, Sequence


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
    if (
        len(square) != 2
        or square[0] not in "abcdefgh"
        or square[1] not in "12345678"
    ):
        raise ValueError(f"Ô cờ không hợp lệ: {square}")

    tl, tr, br, bl = [_point(point) for point in corners]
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

    x = (
        (1 - u) * (1 - v) * tl[0]
        + u * (1 - v) * tr[0]
        + u * v * br[0]
        + (1 - u) * v * bl[0]
    )
    y = (
        (1 - u) * (1 - v) * tl[1]
        + u * (1 - v) * tr[1]
        + u * v * br[1]
        + (1 - u) * v * bl[1]
    )
    return x, y
