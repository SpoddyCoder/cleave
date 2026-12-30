"""Dragging a timeline row by its name reorders the layer."""

from __future__ import annotations

import pygame
import pytest

from cleave.layer_order import POST_FX_LINE
from cleave.viz.strip_rows import strip_row_keys, strip_row_of
from cleave.viz.timeline_pointer import ROW_EDGE_STEP_SEC
from tests.support.timeline_strip import LOW, TOP, ComposedStrip
from tests.support.viz import keydown


def _grab(strip: ComposedStrip, key: str) -> tuple[float, float]:
    row = strip_row_of(strip.session, key)
    assert row is not None
    x, _y, _w, _h = strip.overlay.row_label_rect(row)
    at = (x + 2.0, strip.row_y(row))
    strip.pointer.press(*at)
    return at


def _drag(strip: ComposedStrip, key: str, to_row: int, *, drop: bool = True) -> None:
    x, y = _grab(strip, key)
    end = strip.row_y(to_row) + (1 if strip.row_y(to_row) > y else -1)
    strip.pointer.motion(x, end)
    strip.compose()
    if drop:
        strip.pointer.release()
        strip.compose()


def _order(strip: ComposedStrip) -> tuple[str, ...]:
    return strip_row_keys(strip.session)


def test_a_visualizer_goes_where_it_is_dropped_and_keeps_the_focus() -> None:
    strip = ComposedStrip()
    _drag(strip, "layer_1", 4)
    assert _order(strip) == (TOP, LOW, "layer_2", "layer_3", "layer_1")
    assert strip.controls.layer_rows.moving is None
    assert strip.session.timeline.focus_row == 4
    assert strip.controls.focus_cursor.row == 4
    assert strip.session.timeline.strip_hover == ("label", 4)


def test_a_row_drags_past_rows_of_the_other_type() -> None:
    strip = ComposedStrip()
    _drag(strip, TOP, 4)
    assert _order(strip) == (LOW, "layer_1", "layer_2", "layer_3", TOP)
    assert strip.session.layer_order[:2] == [LOW, POST_FX_LINE]
    assert not strip.session.above_post_fx(TOP)
    _drag(strip, "layer_3", 0)
    assert _order(strip) == ("layer_3", LOW, "layer_1", "layer_2", TOP)
    assert strip.session.above_post_fx("layer_3")
    strip.controls.undo()
    strip.controls.undo()
    assert _order(strip) == (TOP, LOW, "layer_1", "layer_2", "layer_3")


def test_crossing_the_line_is_a_move_of_its_own_and_holds_steady() -> None:
    strip = ComposedStrip()
    _x, y = _grab(strip, LOW)
    top, bottom = strip.overlay.line_span()
    past = (top + bottom) / 2 + 1
    # Down a pixel at a time: the row goes under the line once, before any row.
    seen = []
    at = y
    while at < past + 2:
        at += 1
        strip.pointer.motion(20.0, at)
        strip.compose()
        seen.append(strip.session.above_post_fx(LOW))
    assert seen == sorted(seen, reverse=True)
    assert not seen[-1]
    assert _order(strip) == (TOP, LOW, "layer_1", "layer_2", "layer_3")
    # A held pointer moves nothing more, although the row is no longer under it.
    order = list(strip.session.layer_order)
    for _ in range(5):
        strip.pointer.motion(20.0, at)
        strip.pointer.tick()
        strip.compose()
        assert strip.session.layer_order == order
    strip.pointer.release()
    strip.controls.undo()
    assert strip.session.above_post_fx(LOW)


def test_the_line_shows_on_the_strip_but_does_not_drag_there() -> None:
    strip = ComposedStrip()
    before = list(strip.session.layer_order)
    top, bottom = strip.overlay.line_span()
    y = (top + bottom) / 2
    selected = strip.controls.shell_focus.selected_id
    strip.pointer.press(20.0, y)
    strip.pointer.motion(20.0, strip.row_y(4))
    strip.pointer.release()
    assert strip.session.layer_order == before
    assert strip.controls.layer_rows.moving is None
    assert strip.controls.shell_focus.selected_id == selected


def test_in_a_take_only_text_moves() -> None:
    strip = ComposedStrip()
    strip.session.timeline.recording = True
    before = _order(strip)
    _drag(strip, "layer_1", 4)
    assert _order(strip) == before
    _drag(strip, TOP, 4)
    assert _order(strip) == (LOW, "layer_1", "layer_2", "layer_3", TOP)


def test_a_text_drag_is_one_undo_step() -> None:
    strip = ComposedStrip()
    _drag(strip, TOP, 1)
    assert _order(strip)[:2] == (LOW, TOP)
    strip.controls.undo()
    assert _order(strip)[:2] == (TOP, LOW)


@pytest.mark.parametrize("key", [TOP, "layer_1"])
def test_esc_puts_the_row_back_and_the_held_button_moves_nothing_more(key: str) -> None:
    strip = ComposedStrip()
    before = _order(strip)
    row = before.index(key)
    _drag(strip, key, row + 1, drop=False)
    assert _order(strip) != before
    assert strip.controls.handle_move_mode_keydown(keydown(pygame.K_ESCAPE))
    strip.compose()
    strip.pointer.tick()
    strip.pointer.motion(20.0, strip.row_y(row + 1) + 1)
    strip.pointer.release()
    assert _order(strip) == before
    assert strip.session.timeline.focus_row == row


def test_losing_the_pointer_puts_the_row_back() -> None:
    strip = ComposedStrip()
    before = _order(strip)
    _drag(strip, "layer_1", 3, drop=False)
    strip.pointer.cancel()
    assert _order(strip) == before
    assert strip.controls.layer_rows.moving is None


def test_a_click_or_a_small_slip_moves_nothing() -> None:
    strip = ComposedStrip()
    before = _order(strip)
    x, y = _grab(strip, "layer_1")
    strip.pointer.motion(x + 30, y + 2)
    assert strip.controls.layer_rows.moving is None
    strip.pointer.release()
    assert _order(strip) == before


def test_a_locked_row_stays_and_says_why() -> None:
    strip = ComposedStrip()
    strip.session.layers["layer_1"].locked = True
    before = _order(strip)
    _drag(strip, "layer_1", 4)
    assert _order(strip) == before
    assert "Unlock" in strip.controls.notification_active().message
    strip.pointer.motion(20.0, strip.row_y(2))
    assert not strip.pointer.row_grabbable
    assert strip.pointer.row_move_hint(2) == "Locked: unlock to reorder"
    strip.pointer.motion(20.0, strip.row_y(3))
    assert strip.pointer.row_grabbable
    assert strip.pointer.row_move_hint(3) == "Drag to reorder"


def test_visualizers_wait_for_a_take_and_text_does_not() -> None:
    strip = ComposedStrip()
    strip.session.timeline.recording = True
    strip.pointer.motion(20.0, strip.row_y(0))
    assert strip.pointer.row_grabbable
    assert strip.pointer.row_move_hint(2) == "Stop recording to reorder visualizers"


def test_past_the_edge_the_row_moves_on_a_step_at_a_time_and_scrolls() -> None:
    strip = ComposedStrip(texts=False)
    row_h = strip.overlay.layout.rows.pitch
    strip.height = strip.overlay.layout.panel_h + strip.overlay.layout.badge_reserve - row_h
    strip.compose()
    view = strip.session.timeline.strip_view
    assert view.rows.max_offset > 0
    x, _y = _grab(strip, "layer_1")
    strip.pointer.motion(x, strip.overlay.rows_area()[1] + 2)
    strip.compose()
    assert _order(strip) == ("layer_2", "layer_1", "layer_3")
    strip.pointer.tick()
    assert _order(strip) == ("layer_2", "layer_1", "layer_3")
    strip.now += ROW_EDGE_STEP_SEC
    strip.pointer.tick()
    strip.compose()
    assert _order(strip) == ("layer_2", "layer_3", "layer_1")
    assert view.row_offset == view.rows.max_offset
