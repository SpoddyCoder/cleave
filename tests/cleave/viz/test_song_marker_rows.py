"""The Song Markers page: its headings, and typing a marker's time."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import MagicMock

import pygame

from cleave.song_markers import SongMarker
from cleave.viz import shell_inspector
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import apply_field_double_click, second_choice_target
from cleave.viz.shell_inspector import InspectorPanel
from cleave.viz.song_marker_controls import FIRST_MARKER_FIXED_TEXT
from tests.support.shell import draw_shell, headless_shell_host, mouse_down, mouse_motion
from tests.support.viz import keydown, make_controls


def _marker(index: int) -> RowDescriptor:
    return RowDescriptor(RowKind.SONG_MARKER_ITEM, marker_index=index)


@contextmanager
def _page(*times: float) -> Iterator[tuple[object, object]]:
    controls = make_controls(("layer_1",))
    controls.session.song_markers.markers = [SongMarker(t, "drop") for t in times]
    controls.seek_to = MagicMock()
    controls.show_notification = MagicMock()
    controls.navigator.select("timeline.song_markers")
    with headless_shell_host() as host:
        host.context.controls = controls
        host.inspector.draw = lambda state: InspectorPanel.draw(host.inspector, state)
        draw_shell(host)
        draw_shell(host)
        yield host, controls


def _click(host: object, pos: tuple[int, int]) -> None:
    host.process_event(mouse_motion(pos))
    host.process_event(mouse_down(pos))
    draw_shell(host)
    host.process_event(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1))
    draw_shell(host)


def _time_pos(host: object, index: int) -> tuple[int, int]:
    (x, y, _w, h), _row = host.inspector.row_rects[_marker(index)]
    return int(x + 12), int(y + h // 2)


def test_headings_sit_over_their_columns(monkeypatch) -> None:
    seen: list[tuple] = []
    draw = shell_inspector._draw_column_headings

    def record(headings, rule_y, **kwargs):
        from imgui_bundle import imgui

        x = imgui.get_cursor_screen_pos().x
        seen.append(tuple((x + offset, label) for offset, label, _column in headings))
        return draw(headings, rule_y, **kwargs)

    monkeypatch.setattr(shell_inspector, "_draw_column_headings", record)
    with _page(0.0, 30.0) as (host, controls):
        (_time_x, time), (type_x, kind), (intensity_x, intensity) = seen[-1]
        assert (time, kind, intensity) == ("time", "type", "intensity")
        rects = host.inspector.values.choice_rects
        assert abs(rects[_marker(1)][0] - type_x) <= 1
        assert abs(rects[second_choice_target(_marker(1))][0] - intensity_x) <= 1
        controls.session.song_markers.markers = []
        draw_shell(host)
        assert seen[-1] == ()


def test_double_click_types_a_new_time_and_a_click_seeks() -> None:
    with _page(0.0, 30.0, 60.0) as (host, controls):
        pos = _time_pos(host, 1)
        _click(host, pos)
        controls.seek_to.assert_called_once_with(30.0)
        assert not controls.inline_edit.active
        _click(host, pos)
        assert controls.inline_edit.text_target == _marker(1)
        assert controls.inline_edit.text_view().draft == "00:30.00"
        draw_shell(host)
        # The dropdowns stay in view beside the field.
        assert _marker(1) in host.inspector.values.choice_rects
        controls.inline_edit.handle_text_input("0:30.25")
        controls.inline_edit.handle_keydown(keydown(pygame.K_RETURN))
        assert controls.session.song_markers.times == [0.0, 30.25, 60.0]
        assert controls.session.song_markers.markers[1].marker_type == "drop"
        controls.seek_to.assert_called_once()


def test_double_click_on_the_first_marker_warns() -> None:
    with _page(0.0, 30.0) as (host, controls):
        pos = _time_pos(host, 0)
        _click(host, pos)
        controls.show_notification.assert_not_called()
        _click(host, pos)
        controls.show_notification.assert_called_once_with(FIRST_MARKER_FIXED_TEXT)
        assert not controls.inline_edit.active


def test_a_press_on_the_dropdown_closes_the_open_field_and_keeps_its_time() -> None:
    with _page(0.0, 30.0) as (host, controls):
        assert apply_field_double_click(controls, _marker(1))
        controls.inline_edit.handle_text_input("31")
        draw_shell(host)
        x, y, w, h = host.inspector.values.choice_rects[_marker(1)]
        _click(host, (x + w // 2, y + h // 2))
        assert controls.inline_edit.text_target is None
        assert controls.session.song_markers.times == [0.0, 31.0]


def test_a_time_past_a_neighbour_is_refused() -> None:
    with _page(0.0, 30.0, 60.0) as (_host, controls):
        apply_field_double_click(controls, _marker(1))
        controls.inline_edit.handle_text_input("60")
        controls.inline_edit.handle_keydown(keydown(pygame.K_RETURN))
        assert controls.inline_edit.text_view().error == (
            "Enter a time from 00:00.01 to 00:59.99"
        )
        controls.inline_edit.handle_keydown(keydown(pygame.K_ESCAPE))
        assert controls.session.song_markers.times == [0.0, 30.0, 60.0]


def test_a_locked_timeline_opens_no_field() -> None:
    with _page(0.0, 30.0) as (_host, controls):
        controls.session.timeline.locked = True
        apply_field_double_click(controls, _marker(1))
        assert not controls.inline_edit.active


def test_a_first_marker_off_the_start_can_move() -> None:
    with _page(5.0, 30.0) as (_host, controls):
        controls.song_markers.set_time(0, 6.5)
        assert controls.session.song_markers.times == [6.5, 30.0]
        controls.show_notification.assert_not_called()
