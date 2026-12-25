"""Adaptive engine think-time policy.

A short MultiPV probe estimates how obvious a position is. Complex positions
receive more search time, while the side-to-move clock strictly caps the budget.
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


def _score_cp(info: dict[str, Any], turn: chess.Color) -> int | None:
    score = info.get("score")
    if score is None:
        return None
    try:
        value = score.pov(turn).score(mate_score=100_000)
        return int(value) if value is not None else None
    except (AttributeError, TypeError, ValueError):
        return None


def estimate_complexity(board: chess.Board, multipv_info: Sequence[dict[str, Any]]) -> tuple[float, str]:
    """Return a 0..1 complexity estimate and a short explanation."""
    legal_moves = list(board.legal_moves)
    move_count = len(legal_moves)
    if move_count == 0:
        return 0.0, "Không còn nước hợp lệ"

    branching = min(1.0, move_count / 40.0)
    tactical_count = sum(
        1 for move in legal_moves
        if board.is_capture(move) or board.gives_check(move)
    )
    tactical = min(1.0, tactical_count / 12.0)

    scores = [s for s in (_score_cp(info, board.turn) for info in multipv_info) if s is not None]
    if len(scores) >= 2:
        gap = abs(scores[0] - scores[1])
        ambiguity = 1.0 - min(1.0, gap / 350.0)
        score_reason = f"chênh lệch top 2 khoảng {gap} cp"
    else:
        ambiguity = 0.55
        score_reason = "chưa đủ dữ liệu so sánh các phương án"

    in_check = board.is_check()
    check_factor = 0.25 if in_check else 0.0
    complexity = min(1.0, 0.28 * branching + 0.30 * tactical + 0.42 * ambiguity + check_factor)
    reason = (
        f"{move_count} nước hợp lệ, {tactical_count} nước chiến thuật; "
        f"{score_reason}" + ("; đang bị chiếu" if in_check else "")
    )
    return complexity, reason


def choose_think_time(
    board: chess.Board,
    multipv_info: Sequence[dict[str, Any]],
    remaining_seconds: float,
    *,
    min_seconds: float = 0.08,
    max_seconds: float = 3.0,
) -> ThinkDecision:
    """Choose a search duration that grows with complexity and shrinks on low time."""
    complexity, reason = estimate_complexity(board, multipv_info)
    remaining = max(0.0, float(remaining_seconds))
    if remaining <= 0.0:
        return ThinkDecision(0.0, complexity, "Đã hết thời gian")

    desired = 0.18 + (complexity ** 1.35) * 2.35
    clock_cap = max(min_seconds, remaining * 0.035)
    safe_remaining = max(min_seconds, remaining - max(0.06, remaining * 0.015))
    allowed = min(max_seconds, clock_cap, safe_remaining)
    chosen = max(min_seconds, min(desired, allowed))
    if remaining < 12:
        reason += "; đồng hồ thấp nên rút ngắn thời gian tìm kiếm"
    return ThinkDecision(round(chosen, 2), complexity, reason)


def get_engine_move(
    engine: chess.engine.SimpleEngine,
    board: chess.Board,
    remaining_seconds: float,
    *,
    probe_seconds: float = 0.18,
) -> tuple[chess.Move, ThinkDecision, int | None]:
    """Probe the position, calculate a budget, then ask Stockfish for the move."""
    probe_limit = chess.engine.Limit(time=max(0.05, min(probe_seconds, remaining_seconds * 0.15)))
    try:
        probe = engine.analyse(board, probe_limit, multipv=3)
        if isinstance(probe, dict):
            probe = [probe]
    except (chess.engine.EngineError, chess.engine.EngineTerminatedError):
        probe = []

    decision = choose_think_time(board, probe, remaining_seconds)
    if decision.seconds <= 0:
        raise TimeoutError("Đồng hồ đã hết.")

    result = engine.play(board, chess.engine.Limit(time=decision.seconds))
    if result.move is None:
        raise RuntimeError("Stockfish không trả về nước đi.")
    info = getattr(result, "info", {})
    depth = info.get("depth") if isinstance(info, dict) else None
    return result.move, decision, depth
