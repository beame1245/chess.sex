import chess
import chess.engine

from core.time_manager import choose_think_time


class VeryComplexPosition:
    turn = chess.WHITE
    legal_moves = list(range(40))

    def is_capture(self, move):
        return True

    def gives_check(self, move):
        return False

    def is_check(self):
        return False

    def piece_map(self):
        return {i: object() for i in range(32)}


def _pv(score: int):
    return {"score": chess.engine.PovScore(chess.engine.Cp(score), chess.WHITE)}


def test_low_clock_reduces_search_budget():
    board = chess.Board()
    low = choose_think_time(board, [], 8.0)
    high = choose_think_time(board, [], 600.0)
    assert low.seconds <= high.seconds
    assert low.seconds > 0


def test_clear_move_uses_fraction_of_a_second():
    board = chess.Board()
    # A large gap between first and second options makes the best move obvious.
    decision = choose_think_time(board, [_pv(900), _pv(100)], 600.0)
    assert decision.seconds < 1.0


def test_very_complex_position_can_receive_minutes():
    board = VeryComplexPosition()
    decision = choose_think_time(board, [_pv(10), _pv(12)], 600.0)
    assert decision.complexity >= 0.98
    assert decision.seconds >= 60.0
    assert decision.seconds <= 132.0


def test_low_clock_caps_even_a_complex_position():
    board = VeryComplexPosition()
    decision = choose_think_time(board, [_pv(10), _pv(12)], 8.0)
    assert decision.seconds <= 1.77
    assert decision.seconds > 0
