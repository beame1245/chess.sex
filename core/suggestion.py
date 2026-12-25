"""Adaptive Stockfish analysis for screen-observed positions."""

from __future__ import annotations

from dataclasses import dataclass

import chess
import chess.engine

from core.time_manager import ThinkDecision, choose_think_time


@dataclass(frozen=True)
class Candidate:
    san: str
    uci: str
    evaluation: str
    depth: int | None


@dataclass(frozen=True)
class Suggestion:
    best_san: str
    best_uci: str
    evaluation: str
    depth: int | None
    candidates: tuple[Candidate, ...]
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
    *,
    multipv: int = 3,
) -> Suggestion:
    """Probe first, then search for the adaptive budget and return top lines."""
    probe_time = min(0.35, max(0.04, remaining_seconds * 0.06))
    probe = engine.analyse(
        board,
        chess.engine.Limit(time=probe_time),
        multipv=min(multipv, max(1, board.legal_moves.count())),
    )
    probe_items = [probe] if isinstance(probe, dict) else probe
    decision = choose_think_time(
        board,
        probe_items,
        max(0.1, remaining_seconds - probe_time),
        max_seconds=180.0,
    )

    final = engine.analyse(
        board,
        chess.engine.Limit(time=decision.seconds),
        multipv=min(multipv, max(1, board.legal_moves.count())),
    )
    final_items = [final] if isinstance(final, dict) else final
    if not final_items or not final_items[0].get("pv"):
        raise RuntimeError("Stockfish không trả về biến thể chính.")

    candidates: list[Candidate] = []
    for item in final_items:
        pv = item.get("pv") or []
        if not pv:
            continue
        move = pv[0]
        candidates.append(
            Candidate(
                san=board.san(move),
                uci=move.uci(),
                evaluation=_format_score(item["score"], board.turn),
                depth=item.get("depth"),
            )
        )

    best = candidates[0]
    return Suggestion(
        best_san=best.san,
        best_uci=best.uci,
        evaluation=best.evaluation,
        depth=best.depth,
        candidates=tuple(candidates),
        decision=decision,
    )
