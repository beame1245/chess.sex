"""Adaptive Stockfish analysis returning one best move only."""

from __future__ import annotations

from dataclasses import dataclass

import chess
import chess.engine

from core.time_manager import ThinkDecision, choose_think_time


@dataclass(frozen=True)
class Suggestion:
    best_san: str
    best_uci: str
    evaluation: str
    depth: int | None
    decision: ThinkDecision


def _format_score(score: chess.engine.PovScore, pov: chess.Color) -> str:
    cp = score.pov(pov).score(mate_score=10000)
    if cp is None:
        return "?"
    if cp >= 9900:
        return "+M"
    if cp <= -9900:
        return "-M"
    return f"{cp / 100:+.2f}"


def analyze_suggestion(
    engine: chess.engine.SimpleEngine,
    board: chess.Board,
    remaining_seconds: float,
) -> Suggestion:
    """Use a small MultiPV probe to estimate complexity, then return one best move."""
    legal_count = board.legal_moves.count()
    if legal_count == 0:
        raise ValueError("Vị trí không còn nước đi hợp lệ.")

    probe_time = min(0.35, max(0.04, remaining_seconds * 0.06))
    probe = engine.analyse(
        board,
        chess.engine.Limit(time=probe_time),
        multipv=min(3, legal_count),
    )
    probe_items = [probe] if isinstance(probe, dict) else probe
    decision = choose_think_time(
        board,
        probe_items,
        max(0.1, remaining_seconds - probe_time),
        max_seconds=180.0,
    )

    # Only one line is requested for the final recommendation.
    result = engine.analyse(
        board,
        chess.engine.Limit(time=decision.seconds),
        multipv=1,
    )
    if not result.get("pv"):
        raise RuntimeError("Stockfish không trả về nước đi tốt nhất.")
    best_move = result["pv"][0]
    return Suggestion(
        best_san=board.san(best_move),
        best_uci=best_move.uci(),
        evaluation=_format_score(result["score"], board.turn),
        depth=result.get("depth"),
        decision=decision,
    )
