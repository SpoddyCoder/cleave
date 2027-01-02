"""Headless inspector choice rows: segments, combos, the open list, and steppers."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import pygame

from cleave.stems import StemSource
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.shell_inspector import InspectorPanel
from cleave.viz.value_nudge import centre_pad
from tests.support.viz import keydown, make_controls
from tests.support.shell import (
    draw_shell,
    headless_shell_host,
    mouse_down,
    mouse_motion,
    rect_center,
)


_EXPAND = RowDescriptor(RowKind.SETTINGS_NAVIGATOR_EXPAND_CLICK)
_NAV_SIDE = RowDescriptor(RowKind.SETTINGS_NAVIGATOR_SIDE)


@contextmanager
def _inspector(page_id: str) -> Iterator[tuple[object, object]]:
    """A shell drawing the real inspector rows of ``page_id``."""
    controls = make_controls(("layer_1",))
    controls.navigator.open_page(page_id)
    with headless_shell_host() as host:
        host.context.controls = controls
        host.inspector.draw = lambda state: InspectorPanel.draw(host.inspector, state)
        yield host, controls


def _release(pos: tuple[int, int]) -> pygame.event.Event:
    return pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1)


def _frame(host: object, pos: tuple[int, int], *, click: bool = False) -> None:
    host.process_event(mouse_motion(pos))
    if click:
        host.process_event(mouse_down(pos))
    draw_shell(host)
    if click:
        host.process_event(_release(pos))
        draw_shell(host)


def test_a_long_list_draws_as_a_combo_and_a_click_opens_it() -> None:
    with _inspector("settings.ui") as (host, controls):
        _frame(host, (0, 0))
        combo = host.inspector.values.choice_rects[_EXPAND]
        _frame(host, rect_center(combo), click=True)
        view = controls.inline_edit.choice_view
        assert view is not None and view.target == _EXPAND
        assert view.options[view.chosen] == "dbl-click"
        assert len(host.inspector.values.choice_list_rows) == 4


def test_a_row_click_in_the_open_list_picks_that_option() -> None:
    with _inspector("settings.ui") as (host, controls):
        _frame(host, (0, 0))
        _frame(host, rect_center(host.inspector.values.choice_rects[_EXPAND]), click=True)
        _frame(host, rect_center(host.inspector.values.choice_list_rows[1]), click=True)
        assert controls.inline_edit.choice_view is None
        assert controls.cfg.editor.navigator_expand_click == "click-expand"


def test_a_click_outside_the_list_closes_it_and_keeps_the_value() -> None:
    with _inspector("settings.ui") as (host, controls):
        _frame(host, (0, 0))
        _frame(host, rect_center(host.inspector.values.choice_rects[_EXPAND]), click=True)
        _frame(host, (1200, 700), click=True)
        assert controls.inline_edit.choice_view is None
        assert controls.cfg.editor.navigator_expand_click == "dbl-click"


def test_a_short_list_draws_as_segments_and_a_click_chooses() -> None:
    with _inspector("settings.ui") as (host, controls):
        _frame(host, (0, 0))
        x, y, w, h = host.inspector.values.choice_rects[_NAV_SIDE]
        assert controls.cfg.editor.navigator_side == "right"
        _frame(host, (x + 4, y + h // 2), click=True)
        assert controls.cfg.editor.navigator_side == "left"
        assert controls.inline_edit.choice_view is None


def test_enter_opens_a_combo_row_and_enter_again_picks() -> None:
    controls = make_controls(("layer_1",))
    controls.navigator.open_page("settings.ui")
    controls.shell_focus.inspector_cursor = _EXPAND
    controls.inspector.handle_keydown(keydown(pygame.K_RETURN))
    view = controls.inline_edit.choice_view
    assert view is not None and view.highlighted == view.chosen
    controls.inline_edit.handle_keydown(keydown(pygame.K_DOWN))
    controls.inline_edit.handle_keydown(keydown(pygame.K_RETURN))
    assert controls.inline_edit.choice_view is None
    assert controls.cfg.editor.navigator_expand_click == "click-expand"


def test_escape_closes_the_list_without_a_change() -> None:
    controls = make_controls(("layer_1",))
    controls.navigator.open_page("settings.ui")
    controls.shell_focus.inspector_cursor = _EXPAND
    controls.inspector.handle_keydown(keydown(pygame.K_RETURN))
    controls.inline_edit.handle_keydown(keydown(pygame.K_DOWN))
    controls.inline_edit.handle_keydown(keydown(pygame.K_ESCAPE))
    assert controls.inline_edit.choice_view is None
    assert controls.cfg.editor.navigator_expand_click == "dbl-click"


def test_enter_on_a_segment_row_opens_nothing() -> None:
    controls = make_controls(("layer_1",))
    controls.navigator.open_page("settings.ui")
    controls.shell_focus.inspector_cursor = _NAV_SIDE
    controls.inspector.handle_keydown(keydown(pygame.K_RETURN))
    assert controls.inline_edit.choice_view is None


def test_a_jump_pick_changes_the_stem_once() -> None:
    controls = make_controls(("layer_1",))
    changes: list[str] = []
    controls._layer_bindings = None
    original = controls.layer_mutations.set_stem

    def counted(slot: str, stem: StemSource) -> None:
        changes.append(slot)
        original(slot, stem)

    controls.layer_mutations.set_stem = counted
    from cleave.viz.row_spec import apply_field_choice

    stem = RowDescriptor(RowKind.TRACK_STEM, slot="layer_1")
    assert apply_field_choice(controls, stem, 3) is True
    assert changes == ["layer_1"]
    assert controls.session.layers["layer_1"].stem == "other"


def test_centre_pad_fixes_the_width() -> None:
    assert centre_pad("5", 3) == " 5 "
    assert centre_pad("10", 3) == "10 "
    assert centre_pad("1000", 3) == "1000"


def test_a_stepper_keeps_the_widest_width_it_has_shown() -> None:
    with _inspector("settings.latency") as (host, _controls):
        kind = RowKind.SETTINGS_AUDIO_LATENCY_MS
        assert host.inspector.values.fixed_width_value(kind, "100 ms") == "100 ms"
        assert host.inspector.values.fixed_width_value(kind, "5 ms") == " 5 ms "


def test_a_second_click_on_the_open_combo_closes_it() -> None:
    with _inspector("settings.ui") as (host, controls):
        _frame(host, (0, 0))
        combo = rect_center(host.inspector.values.choice_rects[_EXPAND])
        _frame(host, combo, click=True)
        assert controls.inline_edit.choice_view is not None
        _frame(host, combo, click=True)
        _frame(host, combo)
        assert controls.inline_edit.choice_view is None
        assert controls.cfg.editor.navigator_expand_click == "dbl-click"


def test_a_click_on_the_open_row_label_closes_the_list() -> None:
    with _inspector("settings.ui") as (host, controls):
        _frame(host, (0, 0))
        x, y, _w, h = host.inspector.values.choice_rects[_EXPAND]
        _frame(host, rect_center(host.inspector.values.choice_rects[_EXPAND]), click=True)
        _frame(host, (x - 40, y + h // 2), click=True)
        _frame(host, (x - 40, y + h // 2))
        assert controls.inline_edit.choice_view is None


def test_a_second_click_on_an_open_dialog_combo_closes_it() -> None:
    from cleave.viz.modal import FormField, FormSpec, ModalHost
    from cleave.viz.modal_surface import ImGuiTextMeasure, ModalPointerKind, ModalSurface, apply_modal_pointer

    modal = ModalHost()
    modal.prompt_form(
        FormSpec(
            title="Pick",
            fields=(FormField("shape", "shape", ("one", "two", "three", "four"), 0),),
            confirm_label="Go",
            on_confirm=lambda _values: None,
        )
    )

    def frame(host: object, pos: tuple[int, int], *, click: bool = False) -> None:
        for event in ([mouse_motion(pos), mouse_down(pos)] if click else [mouse_motion(pos)]):
            host.process_event(event)
            surface = ModalSurface(modal.view_state(), ImGuiTextMeasure())
            host.top_layer.push(surface)
            draw_shell(host)
            apply_modal_pointer(modal, surface.intent)
        if click:
            host.process_event(_release(pos))
            surface = ModalSurface(modal.view_state(), ImGuiTextMeasure())
            host.top_layer.push(surface)
            draw_shell(host)
            apply_modal_pointer(modal, surface.intent)
        frame.surface = surface

    with headless_shell_host() as host:
        frame(host, (0, 0))
        combo = next(
            hit.rect
            for hit in frame.surface._form_hits
            if hit.kind is ModalPointerKind.OPEN_FORM_CHOICE
        )
        frame(host, rect_center(combo), click=True)
        assert modal.view_state().form_choice is not None
        frame(host, rect_center(combo), click=True)
        frame(host, rect_center(combo))
        assert modal.view_state().form_choice is None
        assert modal.view_state().form_rows[0].value == 0


def test_navigator_expand_draws_as_a_combo_with_four_options() -> None:
    expand = RowDescriptor(RowKind.SETTINGS_NAVIGATOR_EXPAND_CLICK)
    with _inspector("settings.ui") as (host, controls):
        _frame(host, (0, 0))
        _frame(host, rect_center(host.inspector.values.choice_rects[expand]), click=True)
        view = controls.inline_edit.choice_view
        assert view is not None and view.target == expand
        assert len(host.inspector.values.choice_list_rows) == 4


def test_the_open_list_draws_over_the_panel_focus_outline() -> None:
    from imgui_bundle import imgui

    from cleave.viz.shell_focus import ShellRegion

    with _inspector("settings.ui") as (host, controls):
        _frame(host, (0, 0))
        combo = host.inspector.values.choice_rects[_EXPAND]
        _frame(host, rect_center(combo), click=True)
        assert controls.inline_edit.choice_view is not None
        assert controls.shell_focus.region is ShellRegion.INSPECTOR
        draw_shell(host)
        names = [str(draw_list._owner_name) for draw_list in imgui.get_draw_data().cmd_lists]
    assert names.index("##shell-focus-border") < names.index("##inspector-choice-list")


def test_a_press_on_the_open_list_does_not_reach_the_strip_under_it() -> None:
    with _inspector("settings.ui") as (host, controls):
        _frame(host, (0, 0))
        _frame(host, rect_center(host.inspector.values.choice_rects[_EXPAND]), click=True)
        row = rect_center(host.inspector.values.choice_list_rows[1])
        assert host.top_layer.captures_pointer(*row)
        presses: list[tuple[float, float]] = []
        host.strip.press = lambda x, y, button=0: presses.append((x, y))
        _frame(host, row, click=True)
        assert presses == []
        assert controls.cfg.editor.navigator_expand_click == "click-expand"
        assert not host.top_layer.captures_pointer(*row)
