import chess

from core.board_tracker import BoardDetection, board_from_detection, match_observed_move


def test_finds_a_single_observed_legal_move():
    before = chess.Board()
    after = before.copy()
    after.push_uci("e2e4")

    move, state = match_observed_move(before, after.board_fen())

    assert state == "matched"
    assert move == chess.Move.from_uci("e2e4")


def test_unchanged_screen_position_is_ignored():
    board = chess.Board()
    move, state = match_observed_move(board, board.board_fen())
    assert move is None
    assert state == "unchanged"


def test_two_missed_moves_requires_resynchronization():
    before = chess.Board()
    after = before.copy()
    after.push_uci("e2e4")
    after.push_uci("e7e5")

    move, state = match_observed_move(before, after.board_fen())

    assert move is None
    assert state == "desynchronized"


def test_initial_board_metadata_comes_from_user_settings():
    detection = BoardDetection(
        placement=chess.STARTING_BOARD_FEN,
        orientation="white",
        confidence=0.99,
    )
    board = board_from_detection(detection, turn="w", castling="KQkq")
    assert board.turn == chess.WHITE
    assert board.castling_rights == chess.BB_CORNERS
