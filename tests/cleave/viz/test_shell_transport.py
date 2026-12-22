"""Transport readout text for the shell bar."""

from __future__ import annotations

from imgui_bundle import imgui
import pytest

from cleave.viz.button_paint import ButtonTone
from cleave.viz.commands import CommandContext
from cleave.viz.material_icons import FAST_FORWARD_GLYPH, FAST_REWIND_GLYPH
from cleave.viz.panel_notification import PanelNotificationActive
from cleave.viz.shell_host import draw_shell_frame
from cleave.viz.shell_transport import (
    TransportPart,
    TransportReadout,
    transport_button_box,
    transport_button_tone,
    transport_content_pad_y,
    transport_fps_text,
    transport_notice,
    transport_notice_span,
    transport_parts,
    transport_step_sec,
    transport_tooltip,
)
from cleave.viz.shell_windows import panel_border_overlap_px
from cleave.viz.theme import palette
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
            "PLAYING", palette().value, TransportField.PLAY, gap=False, icon="\u25b6"
        ),
        TransportPart(
            "", palette().value, TransportField.FORWARD, gap=False, icon=FAST_FORWARD_GLYPH
        ),
        TransportPart("01:23", palette().value, TransportField.TIME),
        TransportPart("/ 04:12", palette().value, gap=False),
        TransportPart("BAR 34", palette().value, TransportField.BAR),
    ]
    assert transport_fps_text(readout) == "60 FPS"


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
            "PAUSED", palette().value, TransportField.PLAY, gap=False, icon="\u275a\u275a"
        ),
        TransportPart(
            "", palette().value, TransportField.FORWARD, gap=False, icon=FAST_FORWARD_GLYPH
        ),
        TransportPart("00:00", palette().value, TransportField.TIME),
        TransportPart("/ 00:00", palette().value, gap=False),
        TransportPart("BAR —", palette().value),
    ]
    assert transport_fps_text(readout) == "— FPS"


def test_icon_only_part_measures_its_icon() -> None:
    part = TransportPart("", palette().value, TransportField.REWIND, icon=FAST_REWIND_GLYPH)
    assert part.label == FAST_REWIND_GLYPH


def _active(
    *,
    persistent: str | None = None,
    persistent_elapsed: float = 0.0,
    message: str | None = None,
    elapsed: float = 0.0,
) -> PanelNotificationActive:
    return PanelNotificationActive(
        persistent_message=persistent,
        persistent_elapsed_sec=persistent_elapsed,
        message=message,
        remaining_sec=2.0 if message is not None else 0.0,
        elapsed_sec=elapsed,
    )


def test_transport_notice_prefers_the_timed_warning() -> None:
    warning = transport_notice(_active(message="Saved", elapsed=0.1))
    assert warning is not None
    assert warning.text == "Saved"
    assert warning.accent == palette().highlight
    assert warning.timed is True
    assert warning.elapsed_sec == 0.1

    both = transport_notice(
        _active(persistent="Missing stem", message="Saved", elapsed=0.2)
    )
    assert both is not None
    assert both.text == "Saved"
    assert both.timed is True


def test_transport_notice_uses_the_persistent_error_when_no_warning() -> None:
    error = transport_notice(
        _active(persistent="Missing stem", persistent_elapsed=3.0)
    )
    assert error is not None
    assert error.text == "Missing stem"
    assert error.accent == palette().error_notification
    assert error.timed is False
    assert error.elapsed_sec == 3.0
    assert transport_notice(_active()) is None


def test_panel_border_overlap_shares_one_row() -> None:
    assert panel_border_overlap_px(1.0) == 1
    assert panel_border_overlap_px(2.0) == 2
    assert panel_border_overlap_px(0.0) == 0


def test_transport_content_pad_centers_one_line_above_the_rule() -> None:
    assert transport_content_pad_y(23.0, 17.0, 0.0) == 3.0
    assert transport_content_pad_y(25.0, 17.0, 2.0) == 3.0
    assert transport_content_pad_y(24.0, 17.0, 2.0) == 2.0
    assert transport_content_pad_y(10.0, 17.0, 2.0) == 0.0


def test_transport_notice_span_centres_a_chip_that_fits() -> None:
    assert transport_notice_span(100.0, 0.0, 1000.0, 300.0, 900.0) == (450.0, 100.0)


def test_transport_notice_span_slides_off_centre_to_clear_the_labels() -> None:
    # Centred would start at 350, inside the left labels ending at 400.
    assert transport_notice_span(300.0, 0.0, 1000.0, 400.0, 900.0) == (400.0, 300.0)


def test_transport_notice_span_fills_the_room_when_too_long() -> None:
    assert transport_notice_span(2000.0, 0.0, 1000.0, 400.0, 900.0) == (400.0, 500.0)
    assert transport_notice_span(100.0, 0.0, 1000.0, 600.0, 500.0) == (600.0, 0.0)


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
