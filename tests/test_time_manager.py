import chess

from core.time_manager import choose_think_time


def test_low_clock_reduces_think_time():
    board = chess.Board()
    low = choose_think_time(board, [], 8.0)
    high = choose_think_time(board, [], 600.0)
    assert low.seconds <= high.seconds
    assert low.seconds > 0


def test_think_time_is_never_negative():
    board = chess.Board()
    decision = choose_think_time(board, [], 30.0)
    assert decision.seconds >= 0
