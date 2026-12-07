from inference_monitor import widgets


def test_downsample_pads_short_series_and_averages_long_ones():
    assert widgets.downsample([1, 2], 4) == [None, None, 1, 2]
    assert widgets.downsample([1, 3, 5, 7], 2) == [2, 6]


def test_braille_rows_have_the_requested_shape():
    rows = widgets.braille_rows([0, 1, 2, 3, 4, 5, 6, 7], height=2, vmax=7, area=True)
    assert len(rows) == 2 and all(len(r) == 4 for r in rows)
    assert all(0x2800 <= ord(ch) <= 0x28FF for r in rows for ch in r if ch != " ")


def test_braille_area_fills_more_than_a_line():
    values = [3.0] * 16
    area = "".join(widgets.braille_rows(values, 3, 6, area=True))
    line = "".join(widgets.braille_rows(values, 3, 6, area=False))
    assert sum(bin(ord(c) & 0xFF).count("1") for c in area if c != " ") > sum(bin(ord(c) & 0xFF).count("1") for c in line if c != " ")


def test_braille_limit_line_is_drawn_where_the_curve_is_not():
    rows = widgets.braille_rows([0.0] * 8, 2, 10, area=False, limit=8)
    assert any(ch != " " for ch in "".join(rows))


def test_block_rows_scale_with_the_value():
    top = widgets.block_rows([10.0], 1, 10)[0]
    low = widgets.block_rows([1.0], 1, 10)[0]
    assert top == "█" and low != top


def test_tile_plan_makes_square_grids():
    plan = widgets.tile_plan(20, 39, 15)
    assert plan == {"cols": 5, "rows": 5, "tw": 7, "th": 3, "spare": 5}
    assert widgets.tile_plan(16, 39, 15)["spare"] == 0
    assert widgets.tile_plan(20, 30, 10)["tw"] == 5  # smaller tiles when the panel is small
    assert widgets.tile_plan(128, 30, 10) is None    # too many cores for the space: the caller falls back to strips


def test_qr_rows_are_a_rectangle_of_half_blocks():
    rows = widgets.qr_rows("http://192.168.1.2:8080#sk-test")
    assert len({len(r) for r in rows}) == 1
    assert set("".join(rows)) <= set("█▀▄ ")
    assert len(rows[0]) <= 40


def test_center_pads_both_sides():
    assert widgets.center("ab", 6) == "  ab  "
    assert widgets.center("abcdefgh", 4) == "abcd"
