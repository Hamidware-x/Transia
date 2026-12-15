"""Where the box goes on a second monitor, and the user's own position correction."""
from transia.overlay.placement import compute_placement, to_logical
from transia.overlay.style import SubtitleStyle

SECOND = (1920, 0, 1920, 1080)


def test_scaled_second_monitor_keeps_the_box_where_it_was_computed():
    screen = (1920, 0, 1536, 864)                       # the same monitor as Qt sees it at 125 %
    x, y, w, h = to_logical((1920 + 460, 800, 1000, 100), SECOND, screen)
    assert (x, y, w, h) == (1920 + 368, 640, 800, 80)   # dividing by 1.25 would give x=1904: left of the monitor


def test_unscaled_screens_are_unchanged():
    assert to_logical((2100, 50, 300, 40), SECOND, SECOND) == (2100, 50, 300, 40)


def test_horizontal_choice_and_offsets():
    region, size = (2000, 300, 400, 80), (600, 100)
    assert compute_placement("below", region, size, SECOND, horizontal="screen_center")[0] == 1920 + 660
    assert compute_placement("below", region, size, SECOND, horizontal="screen_right")[0] == 1920 + 1920 - 600 - 38
    x, y = compute_placement("below", region, size, SECOND, horizontal="screen_center", offset=(10, -10))
    assert (x, y) == (1920 + 660 + 192, 300 + 80 + 6 - 108)
    assert compute_placement("cover", region, size, SECOND, offset=(-100, 100)) == (1920, 980)


def test_position_settings_are_validated():
    values = {"style.box": "nowhere", "style.offset_x": 900, "style.offset_y": "x"}
    st = SubtitleStyle.from_settings(lambda k, d=None: values.get(k, d))
    assert (st.box, st.offset_x, st.offset_y) == ("region", 100.0, 0.0)
