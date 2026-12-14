"""Window placement in the usable desktop area (``cleave.config_schema.window``)."""

from __future__ import annotations

from cleave.config_schema.window import (
    ASSUMED_TASKBAR_PX,
    ASSUMED_TITLE_BAR_PX,
    centred_window_position,
    usable_desktop_area,
)


def test_usable_area_keeps_a_taskbar_sdl_reports() -> None:
    display = (0, 0, 1920, 1080)
    usable = (0, 0, 1920, 1032)
    assert usable_desktop_area(usable, display) == usable


def test_usable_area_keeps_a_taskbar_clear_when_sdl_cannot_see_one() -> None:
    display = (0, 0, 5120, 1440)
    assert usable_desktop_area(display, display) == (
        0,
        0,
        5120,
        1440 - ASSUMED_TASKBAR_PX,
    )


def test_usable_area_falls_back_to_the_display_and_none_headless() -> None:
    display = (0, 0, 2560, 1440)
    assert usable_desktop_area(None, display) == (0, 0, 2560, 1440 - ASSUMED_TASKBAR_PX)
    assert usable_desktop_area(None, None) is None
    assert usable_desktop_area((0, 0, 2560, 1392), None) == (0, 0, 2560, 1392)


def test_centred_position_centres_the_frame_title_bar_included() -> None:
    area = (0, 0, 5120, 1392)
    x, y = centred_window_position(area, (2369, 1252), (31, 8, 8, 8))
    frame_top = y - 31
    frame_bottom = y + 1252 + 8
    assert abs((frame_top - area[1]) - (area[3] - frame_bottom)) <= 1
    assert frame_bottom <= area[1] + area[3]
    assert x - 8 == (5120 - (2369 + 16)) // 2


def test_centred_position_allows_a_title_bar_before_the_frame_is_drawn() -> None:
    area = (0, 0, 5120, 1392)
    for borders in (None, (0, 0, 0, 0)):
        _x, y = centred_window_position(area, (2369, 1252), borders)
        assert y - ASSUMED_TITLE_BAR_PX >= 0
        assert y + 1252 <= 1392


def test_centred_position_follows_a_taskbar_on_top_or_left() -> None:
    x, y = centred_window_position((0, 48, 1920, 1032), (1000, 600), (30, 0, 0, 0))
    assert y - 30 == 48 + (1032 - 630) // 2
    x, _y = centred_window_position((60, 0, 1860, 1080), (1000, 600), (30, 0, 0, 0))
    assert x == 60 + (1860 - 1000) // 2


def test_centred_position_keeps_a_too_big_frame_top_left_in_the_area() -> None:
    assert centred_window_position((10, 20, 800, 600), (1000, 900), (30, 4, 4, 4)) == (
        14,
        50,
    )
