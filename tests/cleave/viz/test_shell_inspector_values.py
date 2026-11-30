"""Unit tests for the inspector's value controls."""

from __future__ import annotations

from cleave.viz.shell_inspector_values import colour_picker_origin

_DISPLAY = (1000.0, 800.0)
_SIZE = (300.0, 400.0)


def test_colour_picker_opens_under_its_swatch_when_it_fits() -> None:
    assert colour_picker_origin((100.0, 200.0, 220.0), _SIZE, _DISPLAY) == (100.0, 220.0)


def test_colour_picker_opens_over_its_swatch_near_the_bottom() -> None:
    assert colour_picker_origin((100.0, 700.0, 720.0), _SIZE, _DISPLAY) == (100.0, 300.0)


def test_colour_picker_stays_on_screen_with_no_room_either_side() -> None:
    # 400 tall in 500: neither under (from 260) nor over (to 240) fits.
    assert colour_picker_origin((100.0, 240.0, 260.0), _SIZE, (1000.0, 500.0)) == (
        100.0,
        100.0,
    )


def test_colour_picker_moves_left_at_the_right_edge() -> None:
    assert colour_picker_origin((900.0, 200.0, 220.0), _SIZE, _DISPLAY) == (700.0, 220.0)


def test_colour_picker_before_its_first_draw_opens_under_the_swatch() -> None:
    assert colour_picker_origin((100.0, 780.0, 800.0), (0.0, 0.0), _DISPLAY) == (
        100.0,
        800.0,
    )
