"""Image-to-FEN recognition helpers."""

from __future__ import annotations

import re
from pathlib import Path

import chess


def normalize_piece_placement(raw: str) -> str:
    """Normalize recognizer output where empty squares may be encoded as '1's."""
    text = raw.strip()
    if not text:
        raise ValueError("Bộ nhận diện không trả về dữ liệu.")
    placement = text.split()[0]
    ranks = placement.split("/")
    if len(ranks) != 8:
        raise ValueError("Không nhận diện được đủ 8 hàng của bàn cờ.")

    normalized: list[str] = []
    for rank in ranks:
        rank = re.sub(r"1+", lambda match: str(len(match.group(0))), rank)
        total = 0
        for char in rank:
            if char.isdigit():
                total += int(char)
            elif char in "pnbrqkPNBRQK":
                total += 1
            else:
                raise ValueError(f"Ký tự không hợp lệ trong FEN: {char!r}")
        if total != 8:
            raise ValueError("Một hàng của bàn cờ không có đúng 8 ô; hãy thử ảnh rõ và thẳng hơn.")
        normalized.append(rank)
    return "/".join(normalized)


def recognize_image(image_path: str | Path) -> str:
    """Recognize a board image and return a standard six-field FEN string."""
    path = Path(image_path)
    if not path.is_file():
        raise FileNotFoundError(f"Không tìm thấy ảnh: {path}")

    try:
        from chessimg2pos import predict_fen  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "Chưa cài chessimg2pos. Hãy chạy: pip install chessimg2pos"
        ) from exc

    result = predict_fen(str(path))
    if not isinstance(result, str):
        result = str(result)

    fields = result.strip().split()
    placement = normalize_piece_placement(fields[0])
    if len(fields) >= 6:
        fen = " ".join([placement, *fields[1:6]])
    else:
        # A screenshot cannot reliably reveal castling/en-passant history.
        fen = f"{placement} w - - 0 1"

    try:
        board = chess.Board(fen)
        if not board.is_valid():
            raise ValueError("Vị trí được nhận diện có cấu trúc không hợp lệ.")
    except ValueError as exc:
        raise ValueError(f"FEN nhận diện chưa hợp lệ: {exc}") from exc
    return board.fen()
