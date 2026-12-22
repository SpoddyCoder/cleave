"""Transport readout text for the shell bar."""

from __future__ import annotations

from imgui_bundle import imgui
import pytest

from cleave.viz.button_paint import ButtonTone
from cleave.viz.commands import CommandContext
from cleave.viz.material_icons import (
    FAST_FORWARD_GLYPH,
    FAST_REWIND_GLYPH,
    PAUSE_GLYPH,
    PLAY_GLYPH,
)
from cleave.viz.shell_host import draw_shell_frame
from cleave.viz.shell_transport import (
    TransportPart,
    TransportReadout,
    transport_button_box,
    transport_button_tone,
    transport_content_pad_y,
    transport_parts,
    transport_step_sec,
    transport_tooltip,
)
from cleave.viz.shell_windows import panel_border_overlap_px
from cleave.viz.theme import palette, set_ui_scale_percent, ui_scale_percent
from cleave.viz.transport_controls import TransportField
from tests.support.shell import headless_shell_host


def test_transport_parts_while_playing() -> None:
    readout = TransportReadout(
        paused=False,
        position_sec=83.4,
        duration_sec=252.0,
        bar_text="34",
        fps=60.0,
    )
    assert transport_parts(readout) == [
        TransportPart("", palette().value, TransportField.REWIND, icon=FAST_REWIND_GLYPH),
        TransportPart(
            "", palette().value, TransportField.PLAY, gap=False, icon=PLAY_GLYPH
        ),
        TransportPart(
            "", palette().value, TransportField.FORWARD, gap=False, icon=FAST_FORWARD_GLYPH
        ),
        TransportPart("01:23", palette().value, TransportField.TIME),
        TransportPart("/ 04:12", palette().value, gap=False),
        TransportPart("BAR 34", palette().value, TransportField.BAR),
    ]


def test_transport_parts_while_paused() -> None:
    readout = TransportReadout(
        paused=True,
        position_sec=0.0,
        duration_sec=0.0,
        bar_text="—",
        fps=None,
    )
    assert transport_parts(readout) == [
        TransportPart("", palette().value, TransportField.REWIND, icon=FAST_REWIND_GLYPH),
        TransportPart(
            "", palette().value, TransportField.PLAY, gap=False, icon=PAUSE_GLYPH
        ),
        TransportPart(
            "", palette().value, TransportField.FORWARD, gap=False, icon=FAST_FORWARD_GLYPH
        ),
        TransportPart("00:00", palette().value, TransportField.TIME),
        TransportPart("/ 00:00", palette().value, gap=False),
        TransportPart("BAR —", palette().value),
    ]


def test_icon_only_part_measures_its_icon() -> None:
    part = TransportPart("", palette().value, TransportField.REWIND, icon=FAST_REWIND_GLYPH)
    assert part.label == FAST_REWIND_GLYPH


def test_panel_border_overlap_shares_one_row() -> None:
    assert panel_border_overlap_px(1.0) == 1
    assert panel_border_overlap_px(2.0) == 2
    assert panel_border_overlap_px(0.0) == 0


def test_transport_content_pad_centers_one_line_above_the_rule() -> None:
    assert transport_content_pad_y(23.0, 17.0, 0.0) == 3.0
    assert transport_content_pad_y(25.0, 17.0, 2.0) == 3.0
    assert transport_content_pad_y(24.0, 17.0, 2.0) == 2.0
    assert transport_content_pad_y(10.0, 17.0, 2.0) == 0.0


def test_transport_tooltips_name_the_shortcuts() -> None:
    assert transport_tooltip(TransportField.PLAY, paused=False) == "Pause (Space)"
    assert transport_tooltip(TransportField.PLAY, paused=True) == "Play (Space)"
    assert transport_tooltip(TransportField.REWIND, paused=False) == (
        "Shift+Left: back 2s\nCtrl+Left: back 30s"
    )
    assert transport_tooltip(TransportField.FORWARD, paused=True) == (
        "Shift+Right: forward 2s\nCtrl+Right: forward 30s"
    )
    assert transport_tooltip(TransportField.TIME, paused=False) is None


def test_transport_step_sec_follows_the_seek_keys() -> None:
    assert transport_step_sec(ctrl=False, shift=False) == 10.0
    assert transport_step_sec(ctrl=False, shift=True) == 2.0
    assert transport_step_sec(ctrl=True, shift=False) == 30.0
    assert transport_step_sec(ctrl=True, shift=True) == 30.0


def test_play_lights_primary_only_while_playing() -> None:
    assert transport_button_tone(TransportField.PLAY, paused=False) is ButtonTone.PRIMARY
    assert transport_button_tone(TransportField.PLAY, paused=True) is ButtonTone.PLAIN
    assert transport_button_tone(TransportField.REWIND, paused=False) is ButtonTone.PLAIN


def test_transport_button_box_pads_the_label_and_fills_above_the_rule() -> None:
    box = transport_button_box(10.4, 20.0, 5.0, 100.0, 30.0, 1.0, 2.0)
    assert box == (10.0, 102.0, 30.0, 25.0)


@pytest.mark.parametrize("field", [TransportField.TIME, TransportField.BAR])
def test_open_field_border_has_room_and_is_not_clipped(field: TransportField) -> None:
    with headless_shell_host() as host:
        host.context.controls.inline_edit.begin_text(field, "12", lambda _text: None)
        seen = []
        paint = host.transport._inline.paint

        def spy(field_min, field_max, view, *, text_y=None):
            draw = imgui.get_window_draw_list()
            clip_min, clip_max = draw.get_clip_rect_min(), draw.get_clip_rect_max()
            line = imgui.get_text_line_height()
            seen.append(
                (field_min.y, field_max.y, clip_min.y, clip_max.y, text_y, line)
            )
            return paint(field_min, field_max, view, text_y=text_y)

        host.transport._inline.paint = spy
        draw_shell_frame(
            host,
            host.context.menu_state,
            CommandContext(),
            1.0 / 60.0,
            readout=TransportReadout(True, 83.4, 200.0, "42", 60.0),
        )
        assert seen
        for top, bottom, clip_top, clip_bottom, text_y, line in seen:
            assert clip_top <= top and bottom <= clip_bottom
            assert top < text_y and text_y + line < bottom


def _draw(host: object, readout: TransportReadout) -> tuple[int, int, int, int]:
    draw_shell_frame(
        host, host.context.menu_state, CommandContext(), 1.0 / 60.0, readout=readout
    )
    return host.transport_rect


def test_transport_shares_the_menu_row_at_its_right_end() -> None:
    with headless_shell_host() as host:
        x, y, width, height = _draw(host, TransportReadout(False, 1.0, 200.0, "1", None))
        assert (x + width, y, height) == (1280, 0, host.menu_bar_height_px)
        assert host.layout.visualiser[1] == host.menu_bar_height_px


def test_transport_holds_still_as_the_song_plays() -> None:
    with headless_shell_host() as host:
        rects = {
            _draw(host, TransportReadout(paused, position, 200.0, bar, None))
            for paused, position, bar in (
                (False, 0.0, "1"),
                (True, 83.0, "42"),
                (False, 199.0, "100"),
                (False, 199.0, "—"),
            )
        }
        assert len(rects) == 1


@pytest.mark.parametrize("percent", [95, 100, 125, 150, 175])
def test_buttons_are_evenly_spaced_at_every_ui_scale(monkeypatch, percent: int) -> None:
    boxes = []

    def spy(*args):
        boxes.append(transport_button_box(*args))
        return boxes[-1]

    monkeypatch.setattr("cleave.viz.shell_transport.transport_button_box", spy)
    before = ui_scale_percent()
    set_ui_scale_percent(percent)
    try:
        with headless_shell_host() as host:
            boxes.clear()
            _draw(host, TransportReadout(True, 1.0, 200.0, "1", None))
    finally:
        set_ui_scale_percent(before)
    # One draw makes several passes; the last is what shows.
    rewind, play, forward = boxes[-3:]
    left = play[0] - (rewind[0] + rewind[2])
    assert left > 0
    assert forward[0] - (play[0] + play[2]) == left


def test_menus_and_transport_fit_the_smallest_window() -> None:
    from cleave.config_schema.window import WINDOW_MIN_WIDTH

    with headless_shell_host() as host:
        ends = []
        update = host.menu_bar._draw_update_available

        def spy(*args) -> None:
            # An offered update draws from here as a one-glyph button.
            ends.append(imgui.get_cursor_screen_pos().x)
            update(*args)

        host.menu_bar._draw_update_available = spy
        _x, _y, width, _h = _draw(host, TransportReadout(False, 1.0, 200.0, "1", None))
        assert ends[0] + 48 <= WINDOW_MIN_WIDTH - width
