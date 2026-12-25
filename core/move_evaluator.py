"""Explain move quality using engine evaluation and Expected-Points-like loss.

The labels are inspired by publicly documented Chess.com Game Review categories.
This is an independent approximation, not a reproduction of Chess.com's model.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import chess
import chess.engine


@dataclass(frozen=True)
class MoveReview:
    san: str
    label: str
    symbol: str
    expected_points_lost: float
    best_move: str
    best_eval: str
    played_eval: str
    explanation: str


def _cp(info: dict, pov: chess.Color) -> int:
    score = info["score"].pov(pov).score(mate_score=10000)
    return int(score if score is not None else 0)


def _expected_points(cp: int) -> float:
    """Smooth 0..1 approximation of a side's expected score from centipawns."""
    bounded = max(-3000, min(3000, cp))
    return 1.0 / (1.0 + math.exp(-bounded / 400.0))


def _format_eval(cp: int) -> str:
    if cp >= 9900:
        return "+M"
    if cp <= -9900:
        return "-M"
    return f"{cp / 100:+.2f}"


def _is_sacrifice_candidate(
    before: chess.Board,
    move: chess.Move,
    mover: chess.Color,
    after_score_cp: int,
) -> bool:
    """Conservative heuristic: a valuable piece is legally capturable after the move."""
    piece = before.piece_at(move.from_square)
    if piece is None or piece.color != mover or piece.piece_type in (chess.PAWN, chess.KING):
        return False
    if after_score_cp < 0:
        return False

    after = before.copy(stack=False)
    after.push(move)
    target_piece = after.piece_at(move.to_square)
    if target_piece is None or target_piece.color != mover:
        return False
    return any(
        reply.to_square == move.to_square and after.is_capture(reply)
        for reply in after.legal_moves
    )


def classify_move(
    engine: chess.engine.SimpleEngine,
    before: chess.Board,
    move: chess.Move,
    *,
    analysis_seconds: float = 0.45,
) -> MoveReview:
    """Compare the played move to the engine's best continuation."""
    if move not in before.legal_moves:
        raise ValueError("Nước vừa quan sát không hợp lệ theo vị trí đã theo dõi.")

    mover = before.turn
    san = before.san(move)
    legal_count = before.legal_moves.count()
    before_info = engine.analyse(
        before,
        chess.engine.Limit(time=analysis_seconds),
        multipv=min(3, max(1, legal_count)),
    )
    if isinstance(before_info, dict):
        before_info = [before_info]
    best_info = before_info[0]
    best_score = _cp(best_info, mover)
    pv = best_info.get("pv") or []
    best_move_obj = pv[0] if pv else None
    best_move = best_move_obj.uci() if best_move_obj else "?"

    after = before.copy(stack=False)
    after.push(move)
    if after.is_checkmate():
        played_score = -10000
    else:
        after_info = engine.analyse(
            after,
            chess.engine.Limit(time=analysis_seconds),
        )
        played_score = _cp(after_info, mover)

    expected_loss = max(
        0.0,
        _expected_points(best_score) - _expected_points(played_score),
    )

    if best_score >= 250 and played_score <= 100:
        label, symbol = "Miss", "?"
        explanation = "Bỏ lỡ cơ hội tạo lợi thế lớn."
    elif expected_loss <= 0.002:
        label, symbol = "Best", "★"
        explanation = "Trùng với lựa chọn tốt nhất của engine hoặc gần như tương đương."
    elif expected_loss <= 0.02:
        label, symbol = "Excellent", "!"
        explanation = "Rất gần với nước tốt nhất."
    elif expected_loss <= 0.05:
        label, symbol = "Good", "✓"
        explanation = "Nước đi ổn, nhưng vẫn có lựa chọn tốt hơn."
    elif expected_loss <= 0.10:
        label, symbol = "Inaccuracy", "?!"
        explanation = "Làm giảm nhẹ chất lượng thế cờ."
    elif expected_loss <= 0.20:
        label, symbol = "Mistake", "?"
        explanation = "Làm thế cờ xấu đi đáng kể."
    else:
        label, symbol = "Blunder", "??"
        explanation = "Sai lầm nghiêm trọng theo đánh giá engine."

    # Only award special labels when the move is effectively the engine's best.
    if expected_loss <= 0.002 and best_move_obj == move:
        second_scores = [_cp(item, mover) for item in before_info[1:]]
        second_best = max(second_scores) if second_scores else None
        is_critical = second_best is not None and best_score - second_best >= 220
        if _is_sacrifice_candidate(before, move, mover, played_score) and best_score < 500:
            label, symbol = "Brilliant", "‼"
            explanation = "Nước tốt nhất có yếu tố hy sinh quân; đánh giá này là heuristic."
        elif is_critical:
            label, symbol = "Great", "!"
            explanation = "Tìm được phương án vượt trội trong một vị trí then chốt."

    if legal_count == 1 and expected_loss <= 0.02:
        label, symbol = "Forced", "→"
        explanation = "Gần như chỉ có một nước hợp lệ."

    return MoveReview(
        san=san,
        label=label,
        symbol=symbol,
        expected_points_lost=expected_loss,
        best_move=best_move,
        best_eval=_format_eval(best_score),
        played_eval=_format_eval(played_score),
        explanation=explanation,
    )
