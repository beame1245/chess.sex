"""Adaptive Stockfish think-time policy.

Quiet/obvious positions are played almost immediately. Ambiguous tactical
positions can receive tens of seconds or (rarely) a few minutes, bounded by
the side-to-move clock so the engine does not spend its entire clock on one move.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

import chess
import chess.engine


@dataclass(frozen=True)
class ThinkDecision:
    seconds: float
    complexity: float
    reason: str
    max_budget: float


def _score_cp(info: dict[str, Any], turn: chess.Color) -> int | None:
    score = info.get("score")
    if score is None:
        return None
    try:
        value = score.pov(turn).score(mate_score=100_000)
        return int(value) if value is not None else None
    except (AttributeError, TypeError, ValueError):
        return None


def estimate_complexity(
    board: chess.Board,
    multipv_info: Sequence[dict[str, Any]],
) -> tuple[float, str]:
    """Estimate position difficulty on a 0..1 scale using legal moves and MultiPV."""
    legal_moves = list(board.legal_moves)
    move_count = len(legal_moves)
    if move_count == 0:
        return 0.0, "Không còn nước hợp lệ"

    # More legal moves create more candidate lines. Tactical options add complexity.
    branching = min(1.0, max(0, move_count - 1) / 30.0)
    tactical_count = sum(
        1 for move in legal_moves
        if board.is_capture(move) or board.gives_check(move)
    )
    tactical = min(1.0, tactical_count / 8.0)

    scores = [
        score for score in (_score_cp(info, board.turn) for info in multipv_info)
        if score is not None
    ]
    if len(scores) >= 2:
        gap = abs(scores[0] - scores[1])
        # Close top candidates are difficult to distinguish; a large gap is clearer.
        ambiguity = 1.0 - min(1.0, gap / 500.0)
        score_reason = f"chênh lệch top 2 khoảng {gap} cp"
    else:
        ambiguity = 0.55
        score_reason = "chưa đủ dữ liệu MultiPV để so sánh các phương án"

    in_check = board.is_check()
    complexity = min(
        1.0,
        0.30 * branching
        + 0.25 * tactical
        + 0.45 * ambiguity
        + (0.20 if in_check else 0.0),
    )
    reason = (
        f"{move_count} nước hợp lệ, {tactical_count} nước chiến thuật; "
        f"{score_reason}" + ("; vua đang bị chiếu" if in_check else "")
    )
    return complexity, reason


def _expected_moves_left(board: chess.Board) -> int:
    """Rough phase-based estimate used only to protect the clock."""
    pieces = len(board.piece_map())
    if pieces >= 24:
        return 36
    if pieces >= 16:
        return 28
    if pieces >= 10:
        return 20
    return 14


def choose_think_time(
    board: chess.Board,
    multipv_info: Sequence[dict[str, Any]],
    remaining_seconds: float,
    *,
    min_seconds: float = 0.08,
    max_seconds: float = 180.0,
) -> ThinkDecision:
    """Choose a complexity-scaled budget, with a clock-aware cap.

    With 10 minutes left, an extremely difficult position can receive roughly
    two minutes. A clearly winning/forced move may be played in about 0.1–0.5s.
    The budget automatically shrinks as the clock runs low.
    """
    complexity, reason = estimate_complexity(board, multipv_info)
    remaining = max(0.0, float(remaining_seconds))
    if remaining <= 0.0:
        return ThinkDecision(0.0, complexity, "Đã hết thời gian", 0.0)

    # Keep a reserve and avoid spending too much of the clock on one decision.
    reserve = min(max(1.0, remaining * 0.08), remaining * 0.20)
    spendable = max(0.0, remaining - reserve)
    average_share = spendable / _expected_moves_left(board)
    max_budget = min(
        max_seconds,
        remaining * 0.22,
        spendable * 0.30,
        average_share * 10.0,
    )

    # If virtually out of time, allow a very short emergency search.
    if remaining <= min_seconds:
        emergency = max(0.01, remaining * 0.50)
        return ThinkDecision(
            round(emergency, 3),
            complexity,
            "Đồng hồ gần hết; dùng tìm kiếm khẩn cấp",
            round(emergency, 3),
        )

    max_budget = max(min_seconds, max_budget)
    # A quiet/easy position stays near the minimum. Only high complexity
    # unlocks the large portion of the available clock (fourth-power curve).
    scaled_complexity = max(
        0.0,
        min(1.0, (complexity - 0.18) / 0.82),
    )
    desired = min_seconds + (max_budget - min_seconds) * (scaled_complexity ** 4)
    chosen = min(max_budget, max(min_seconds, desired))

    if complexity >= 0.80:
        reason += "; vị trí rất phức tạp nên được cấp ngân sách tìm kiếm lớn"
    elif complexity <= 0.25:
        reason += "; nước đi khá rõ nên trả lời nhanh"
    if remaining < 30:
        reason += "; đồng hồ thấp nên tự động giảm thời gian"
    return ThinkDecision(round(chosen, 2), complexity, reason, round(max_budget, 2))


def get_engine_move(
    engine: chess.engine.SimpleEngine,
    board: chess.Board,
    remaining_seconds: float,
    *,
    probe_seconds: float = 0.35,
) -> tuple[chess.Move, ThinkDecision, int | None]:
    """Run a short MultiPV probe, then search for the selected adaptive budget."""
    remaining = max(0.0, float(remaining_seconds))
    if remaining <= 0:
        raise TimeoutError("Đồng hồ đã hết.")

    # Spend only a small slice on estimating complexity; preserve the rest for search.
    probe_time = min(probe_seconds, max(0.02, remaining * 0.08))
    try:
        probe = engine.analyse(
            board,
            chess.engine.Limit(time=probe_time),
            multipv=3,
        )
        if isinstance(probe, dict):
            probe = [probe]
    except (chess.engine.EngineError, chess.engine.EngineTerminatedError):
        probe = []

    decision = choose_think_time(
        board,
        probe,
        max(0.0, remaining - probe_time),
    )
    if decision.seconds <= 0:
        raise TimeoutError("Đồng hồ đã hết.")

    result = engine.play(board, chess.engine.Limit(time=decision.seconds))
    if result.move is None:
        raise RuntimeError("Stockfish không trả về nước đi.")
    info = getattr(result, "info", {})
    depth = info.get("depth") if isinstance(info, dict) else None
    return result.move, decision, depth
