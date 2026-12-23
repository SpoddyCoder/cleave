"""The Mixer's audio switch: a framed button at the end of the headings row."""

from __future__ import annotations

import os

import pytest
from imgui_bundle import imgui

from cleave.viz import shell_inspector
from cleave.viz.button_paint import ButtonState, ButtonTone
from cleave.viz.mixer_context_menu import MixerColumn


@pytest.mark.parametrize(("on", "tone"), [(False, ButtonTone.PLAIN), (True, ButtonTone.PRIMARY)])
def test_audio_switch_is_a_framed_button_that_lights_and_presses(
    monkeypatch: pytest.MonkeyPatch, on: bool, tone: ButtonTone
) -> None:
    painted: list[tuple[ButtonTone, ButtonState]] = []
    paint = shell_inspector.paint_button

    def record(draw, rect, tone, state) -> None:
        painted.append((tone, state))
        paint(draw, rect, tone, state)

    monkeypatch.setattr(shell_inspector, "paint_button", record)
    context = imgui.create_context()
    try:
        io = imgui.get_io()
        io.set_ini_filename(os.devnull)
        io.display_size = imgui.ImVec2(640.0, 200.0)
        io.backend_flags = int(io.backend_flags) | int(imgui.BackendFlags_.renderer_has_textures)

        def frame():
            imgui.new_frame()
            imgui.set_next_window_pos(imgui.ImVec2(0.0, 0.0))
            imgui.set_next_window_size(imgui.ImVec2(600.0, 180.0))
            imgui.begin("inspector")
            result = shell_inspector._draw_column_headings(
                ((None, "audio", MixerColumn.AUDIO),),
                imgui.get_cursor_screen_pos().y,
                audio_on=on,
            )
            # The rows follow the headings in the editor.
            imgui.dummy(imgui.ImVec2(1.0, 1.0))
            imgui.end()
            imgui.render()
            return result

        frame()
        hits, pressed = frame()
        assert pressed is None
        assert painted[-1] == (tone, ButtonState.REST)

        ((x, y, w, h), _column), = hits
        io.add_mouse_pos_event(x + w / 2, y + h / 2)
        frame()
        frame()
        assert painted[-1] == (tone, ButtonState.HOVER)
        io.add_mouse_button_event(0, True)
        frame()
        assert painted[-1] == (tone, ButtonState.PRESSED)
        io.add_mouse_button_event(0, False)
        _hits, pressed = frame()
        assert pressed is not None and pressed[1] is MixerColumn.AUDIO
    finally:
        imgui.destroy_context(context)
