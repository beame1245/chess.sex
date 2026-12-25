from core.recognition import normalize_piece_placement


def test_normalizes_repeated_empty_square_markers():
    assert normalize_piece_placement(
        "11111111/11111111/11111111/11111111/11111111/11111111/11111111/11111111"
    ) == "8/8/8/8/8/8/8/8"


def test_keeps_standard_fen_digits_and_pieces():
    assert normalize_piece_placement(
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"
    ) == "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"
