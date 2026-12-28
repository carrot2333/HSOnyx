"""Tests for normalized layout mapping across Windows & macOS resolutions."""

from hsonyx.vision.layout import HearthstoneLayout


def test_deck_slot_1_is_top_left_first():
    s1 = HearthstoneLayout.deck_slot_pos(1)
    s2 = HearthstoneLayout.deck_slot_pos(2)
    s4 = HearthstoneLayout.deck_slot_pos(4)
    assert s1[0] < s2[0]
    assert s1[1] < s4[1]


def test_norm_to_screen_resolutions():
    for (ox, oy, w, h) in [
        (0, 0, 1920, 1080),       # Windows FHD
        (100, 50, 2560, 1440),    # Windows/Mac 1440p windowed
        (0, 0, 1440, 900),        # macOS logical Retina
    ]:
        px, py = HearthstoneLayout.norm_to_screen((0.5, 0.5), (ox, oy), (w, h))
        assert px == ox + w // 2
        assert py == oy + h // 2


def test_hand_and_board_positions_count():
    for n in range(1, 11):
        pts = HearthstoneLayout.hand_card_positions(n)
        assert len(pts) == n
        assert all(0.0 < x < 1.0 and 0.0 < y < 1.0 for x, y in pts)

    for n in range(1, 8):
        f_pts = HearthstoneLayout.board_slot_positions(n, is_friendly=True)
        e_pts = HearthstoneLayout.board_slot_positions(n, is_friendly=False)
        assert len(f_pts) == n and len(e_pts) == n
        assert f_pts[0][1] > e_pts[0][1]
