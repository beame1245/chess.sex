"""Recognize chessboards in full-screen captures and track legal single moves."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chess

from core.recognition import normalize_piece_placement


@dataclass(frozen=True)
class BoardDetection:
    placement: str
    orientation: str
    confidence: float | None
    corners: Any = None


def detect_board(image_path: str | Path) -> BoardDetection:
    """Find a board anywhere in a screenshot and return its piece placement."""
    try:
        from chessimg2pos import predict_fen
    except ImportError as exc:
        raise RuntimeError(
            "Thiếu chessimg2pos. Chạy pip install -r requirements.txt."
        ) from exc

    result = predict_fen(str(image_path), output_type="full")
    if isinstance(result, dict):
        raw_fen = result.get("fen") or result.get("fen_as_drawn")
        orientation = str(result.get("orientation") or "unknown")
        confidence_raw = result.get("confidence")
        confidence = float(confidence_raw) if confidence_raw is not None else None
        corners = result.get("board_corners")
    else:
        raw_fen = str(result)
        orientation = "unknown"
        confidence = None
        corners = None

    if not raw_fen:
        raise ValueError("Không tìm thấy bàn cờ trong ảnh chụp màn hình.")
    placement = normalize_piece_placement(str(raw_fen).strip().split()[0])
    # Validate the piece placement by constructing a position with neutral metadata.
    board = chess.Board(f"{placement} w - - 0 1")
    if board.king(chess.WHITE) is None or board.king(chess.BLACK) is None:
        raise ValueError("Ảnh được nhận diện nhưng thiếu vua của một bên.")
    return BoardDetection(
        placement=placement,
        orientation=orientation,
        confidence=confidence,
        corners=corners,
    )


def board_from_detection(
    detection: BoardDetection,
    *,
    turn: str = "w",
    castling: str = "-",
) -> chess.Board:
    """Create a starting board; turn and castling rights must be supplied by the user."""
    if turn not in ("w", "b"):
        raise ValueError("Lượt đi ban đầu phải là w hoặc b.")
    if castling == "none":
        castling = "-"
    fen = f"{detection.placement} {turn} {castling} - 0 1"
    board = chess.Board(fen)
    if not board.is_valid():
        raise ValueError(
            "Vị trí nhận diện chưa hợp lệ. Hãy kiểm tra bên đang đi và quyền nhập thành."
        )
    return board


def match_observed_move(
    previous: chess.Board,
    new_placement: str,
) -> tuple[chess.Move | None, str]:
    """Match a newly observed board to exactly one legal move from previous."""
    if previous.board_fen() == new_placement:
        return None, "unchanged"

    matches: list[chess.Move] = []
    for move in list(previous.legal_moves):
        candidate = previous.copy(stack=False)
        candidate.push(move)
        if candidate.board_fen() == new_placement:
            matches.append(move)

    if len(matches) == 1:
        return matches[0], "matched"
    if len(matches) > 1:
        return None, "ambiguous"

    return None, "desynchronized"
