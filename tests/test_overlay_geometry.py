import pytest

from core.board_geometry import square_center


CORNERS = [(0, 0), (800, 0), (800, 800), (0, 800)]


def test_white_orientation_maps_white_home_rank_to_bottom():
    x, y = square_center(CORNERS, "e2", "white")
    assert x == pytest.approx(450)
    assert y == pytest.approx(650)


def test_black_orientation_rotates_board_coordinates():
    x, y = square_center(CORNERS, "e2", "black")
    assert x == pytest.approx(350)
    assert y == pytest.approx(150)


def test_rejects_invalid_square_name():
    with pytest.raises(ValueError):
        square_center(CORNERS, "i9", "white")
