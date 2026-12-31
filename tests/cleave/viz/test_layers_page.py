"""The Layers page: every layer in one list, with the Post-FX line among them."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace

import pygame
import pytest

from cleave.layer_order import POST_FX_LINE, SPLIT_SCREEN, text_layer_key
from cleave.viz import imgui_theme
from cleave.viz.commands import command_context
from cleave.viz.context_menu import ContextMenuItem, ContextSubmenu
from cleave.viz.drag_reorder import DRAG_LAYER_LIST, DRAG_MIXER
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.inspector_controls import run_inspector_command
from cleave.viz.navigator import row_node_id
from cleave.viz.navigator_context_menu import (
    layer_list_menu,
    navigator_node_menu_entries,
)
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import format_row_value, row_spec
from cleave.viz.session import set_layer_order
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_host import ShellHost, draw_shell_frame
from tests.cleave.viz.test_shell_mouse import _button, _host, _motion
from tests.support.text_cards import put_text_layers, text_clip, text_layer
from tests.support.viz import keydown, make_controls

A = text_layer_key("a")
LINE = POST_FX_LINE
WORDS = text_clip(1.0, 2.0, "Hold on to the light")
VIZ_1 = RowDescriptor(RowKind.LAYERS_ITEM, slot="layer_1")
VIZ_2 = RowDescriptor(RowKind.LAYERS_ITEM, slot="layer_2")
TEXT = RowDescriptor(RowKind.LAYERS_ITEM, text_layer=A)


@pytest.fixture
def controls():
    controls = make_controls(("layer_1", "layer_2"))
    put_text_layers(controls.session, [text_layer(WORDS, layer_id="a")])
    assert controls.session.layer_order == [A, LINE, "layer_1", "layer_2"]
    controls.navigator.select("layers")
    return controls


def _rows(controls):
    return build_inspector_rows(controls.build_view_state(paused=True), "layers")


def _listed(controls) -> list[str]:
    return [
        LINE
        if row.descriptor.kind is RowKind.LAYERS_POST_FX_LINE
        else row.descriptor.text_layer or row.descriptor.slot
        for row in _rows(controls)
        if row.descriptor is not None and not row.is_heading
    ]


def _says(controls, desc: RowDescriptor, t_sec: float) -> str:
    return format_row_value(
        controls.build_view_state(paused=True, position_sec=t_sec), desc
    )


def test_it_lists_the_order_between_add_layer_and_the_visualizer_buttons(
    controls,
) -> None:
    assert _listed(controls) == [A, LINE, "layer_1", "layer_2"]
    order = ["layer_2", A, "layer_1", LINE]
    set_layer_order(controls.session, order)
    assert _listed(controls) == order
    rows = _rows(controls)
    assert rows[0].command_ids == ("layers.add",)
    assert rows[-1].command_ids == ("layers.randomize_presets", "layers.mixer")
    assert rows[-2].descriptor.kind is RowKind.LAYERS_VISUALIZERS_HEADER


def test_a_row_says_what_shows_or_why_nothing_does(controls) -> None:
    view = controls.build_view_state(paused=True, position_sec=1.5)
    preset = view.tracks["layer_1"].preset_label
    assert _says(controls, VIZ_1, 1.5) == preset.removesuffix(".milk")
    assert _says(controls, TEXT, 1.5) == '"Hold on to the light"'
    assert _says(controls, TEXT, 0.0) == "next clip at 0:01"
    assert _says(controls, TEXT, 5.0) == "no more clips"
    controls.session.layers["layer_1"].enabled = False
    assert _says(controls, VIZ_1, 1.5) == "layer is off"
    tooltip = row_spec(RowKind.LAYERS_ITEM).tooltip
    assert tooltip(
        controls.build_view_state(paused=True, position_sec=1.5), VIZ_1
    ) == "Not on screen: layer is off"


def test_the_words_are_those_of_the_clip_playing_whichever_is_selected(controls) -> None:
    second = text_clip(3.0, 4.0, "Second line")
    put_text_layers(controls.session, [text_layer(WORDS, second, layer_id="a")])
    controls.session.text.selected_text_clip = ("a", 1.0)
    assert _says(controls, TEXT, 3.5) == '"Second line"'


def test_the_playhead_does_not_rebuild_the_page(controls) -> None:
    builder = controls._view_state
    builder.build(paused=True, position_sec=0.0)
    before = builder._structure
    shown = builder.build(paused=True, position_sec=1.5)
    assert shown.text.text_layer(A).on_screen.showing
    assert builder._structure is before


def test_up_and_down_step_over_the_line_and_enter_opens_a_layer(controls) -> None:
    controls.navigator.activate()
    focus = controls.shell_focus
    assert focus.inspector_command_id == "layers.add"
    seen = []
    for _ in range(3):
        controls.inspector.handle_keydown(keydown(pygame.K_DOWN))
        seen.append(focus.inspector_cursor)
    assert seen == [TEXT, VIZ_1, VIZ_2]
    controls.inspector.handle_keydown(keydown(pygame.K_RETURN))
    assert focus.selected_id == "layer:layer_2"
    assert focus.region is ShellRegion.INSPECTOR


def test_the_keys_of_a_navigator_row_work_on_a_listed_layer(controls) -> None:
    session = controls.session
    controls.navigator.activate()
    controls.shell_focus.inspector_command_id = None

    def press(desc: RowDescriptor, key: int) -> None:
        controls.shell_focus.inspector_cursor = desc
        assert controls.inspector.handle_hotkey(keydown(key))

    press(VIZ_1, pygame.K_e)
    assert not session.layers["layer_1"].enabled
    press(VIZ_2, pygame.K_s)
    assert session.solo_slot == "layer_2"
    press(TEXT, pygame.K_l)
    assert session.text.text_layers[0].locked
    press(TEXT, pygame.K_l)
    press(TEXT, pygame.K_m)
    assert controls.layer_rows.moving == A
    controls.handle_move_mode_keydown(keydown(pygame.K_DOWN))
    controls.handle_move_mode_keydown(keydown(pygame.K_RETURN))
    assert session.layer_order == [LINE, A, "layer_1", "layer_2"]
    press(TEXT, pygame.K_DELETE)
    assert controls.modal_host.active
    assert controls.shell_focus.selected_id == "layers"


def test_the_mixer_button_opens_the_mixer(controls) -> None:
    run_inspector_command(controls, "layers.mixer")
    assert controls.shell_focus.selected_id == "mixer"


def _ids(entries) -> list[str]:
    return [
        entry.id
        for entry in entries
        if isinstance(entry, (ContextMenuItem, ContextSubmenu))
    ]


@pytest.mark.parametrize("key", [A, "layer_1"])
@pytest.mark.parametrize("closed", [False, True])
def test_a_rows_menu_is_its_navigator_rows(controls, key: str, closed: bool) -> None:
    in_navigator = _ids(
        navigator_node_menu_entries(controls, row_node_id(key), lambda _id: None)
    )
    if closed:
        controls.shell_focus.nav_expanded.clear()
    listed = _ids(layer_list_menu(controls, key)())
    assert listed == [item for item in in_navigator if item != "navigator.expand"]


def test_add_clip_in_the_menu_is_for_that_layer_with_the_list_open(controls) -> None:
    def item() -> ContextMenuItem:
        return next(
            entry
            for entry in layer_list_menu(controls, A)()
            if isinstance(entry, ContextMenuItem) and entry.id.endswith("add_clip")
        )

    assert controls.shell_focus.selected_id == "layers"
    item().run()
    assert len(controls.session.text.text_layers[0].clips) == 2
    layer = controls.session.text.text_layers[0]
    controls.session.text.text_layers[0] = replace(layer, locked=True)
    assert not item().enabled
    assert item().hint


Frame = Callable[[], None]


@contextmanager
def _shell(controls, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[ShellHost, Frame]]:
    # The bold face the host loads goes with its context.
    monkeypatch.setattr(imgui_theme, "_heading_font", None)
    with _host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)

        def frame() -> None:
            draw_shell_frame(
                host, host.context.menu_state, command_context(controls), 1 / 60
            )

        frame()
        frame()
        yield host, frame


def _middle(host: ShellHost, desc: RowDescriptor) -> tuple[int, int]:
    x, y, w, h = host.inspector.row_rects[desc][0]
    return x + w // 2, y + h // 2


def _send(host: ShellHost, frame: Frame, *events: pygame.event.Event) -> None:
    for event in events:
        host.process_event(event)
        frame()


def test_a_click_opens_the_layer(controls, monkeypatch: pytest.MonkeyPatch) -> None:
    with _shell(controls, monkeypatch) as (host, frame):
        at = _middle(host, VIZ_2)
        _send(host, frame, _motion(at), _button(pygame.MOUSEBUTTONDOWN, at))
        assert controls.shell_focus.selected_id == "layers"
        _send(host, frame, _button(pygame.MOUSEBUTTONUP, at))
        assert controls.shell_focus.selected_id == "layer:layer_2"


@pytest.mark.parametrize("locked", [False, True])
def test_a_handle_drags_a_layer_and_the_line(
    controls, monkeypatch: pytest.MonkeyPatch, locked: bool
) -> None:
    session = controls.session
    session.layers["layer_2"].locked = locked
    before = list(session.layer_order)
    handles: dict[str, tuple[float, float]] = {}
    with _shell(controls, monkeypatch) as (host, frame):
        row_drag = host.inspector._row_drag
        real = row_drag.draw_layer_handle

        def record(kind, key, x, band, **kwargs):
            if kind == DRAG_LAYER_LIST:
                handles[key] = (x + 4.0, 0.5 * (band[0] + band[1]))
            return real(kind, key, x, band, **kwargs)

        row_drag.draw_layer_handle = record
        frame()

        def drag(key: str, onto: str) -> None:
            start = handles[key]
            x, y = handles[onto]
            # Just past the middle of the row it goes to.
            end = (x, y + (3.0 if y > start[1] else -3.0))
            _send(
                host, frame, _motion(start), _button(pygame.MOUSEBUTTONDOWN, start)
            )
            _send(host, frame, _motion(end), _motion(end))
            _send(host, frame, _button(pygame.MOUSEBUTTONUP, end))
            assert controls.layer_rows.moving is None

        drag("layer_2", A)
        if locked:
            assert session.layer_order == before
        else:
            assert session.layer_order == ["layer_2", A, LINE, "layer_1"]
            controls.undo()
            frame()
        drag(LINE, "layer_1")
        assert session.layer_order == [A, "layer_1", LINE, "layer_2"]
        # The page stays open through all of it.
        assert controls.shell_focus.selected_id == "layers"


@pytest.mark.parametrize("empty", [False, True])
def test_a_drag_goes_into_the_split_screen_and_out(
    controls, monkeypatch: pytest.MonkeyPatch, empty: bool
) -> None:
    session = controls.session
    session.layers["layer_1"].in_split = False
    session.layers["layer_2"].in_split = not empty
    session.layout.mode = "split"
    split_row = RowDescriptor(RowKind.LAYERS_SPLIT_SCREEN)
    handles: dict[str, tuple[float, float]] = {}
    with _shell(controls, monkeypatch) as (host, frame):
        row_drag = host.inspector._row_drag
        real = row_drag.draw_layer_handle

        def record(kind, key, x, band, **kwargs):
            if kind == DRAG_LAYER_LIST:
                handles[key] = (x + 4.0, 0.5 * (band[0] + band[1]))
            return real(kind, key, x, band, **kwargs)

        row_drag.draw_layer_handle = record
        frame()

        def drag(desc: RowDescriptor, onto: RowDescriptor, past: float) -> None:
            start = handles[desc.slot]
            _x, onto_y, _w, onto_h = host.inspector.row_rects[onto][0]
            end = (start[0], round(onto_y + onto_h * past))
            _send(
                host, frame, _motion(start), _button(pygame.MOUSEBUTTONDOWN, start)
            )
            _send(host, frame, _motion(end), _motion(end))
            _send(host, frame, _button(pygame.MOUSEBUTTONUP, end))
            frame()

        if empty:
            drag(VIZ_1, split_row, 0.9)
            assert session.split_group == ("layer_1",)
        else:
            drag(VIZ_1, VIZ_2, 0.3)
            assert session.split_group == ("layer_1", "layer_2")
            drag(VIZ_1, TEXT, 0.9)
            assert session.split_group == ("layer_2",)


@pytest.mark.parametrize(
    "page",
    ("timeline.visualizer_cuts", "mixer.washout_guards", "mixer", "split_screen.animation"),
)
def test_pages_draw_while_every_visualizer_is_in_the_split_screen(
    controls, monkeypatch: pytest.MonkeyPatch, page: str
) -> None:
    controls.session.layout.mode = "split"
    assert not controls.session.guards_act
    controls.navigator.select(page)
    with _shell(controls, monkeypatch) as (_host_, frame):
        frame()


def test_the_mixer_drags_the_split_screen_and_folds_it(
    controls, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = controls.session
    session.layers["layer_1"].in_split = False
    session.layout.mode = "split"
    controls.navigator.select("mixer")
    split = RowDescriptor(RowKind.MIXER_SPLIT)
    card = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    member = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_2")
    handles: dict[str, tuple[float, float]] = {}
    with _shell(controls, monkeypatch) as (host, frame):
        row_drag = host.inspector._row_drag
        real = row_drag.draw_layer_handle

        def record(kind, key, x, band, **kwargs):
            if kind == DRAG_MIXER:
                handles[key] = (x + 4.0, 0.5 * (band[0] + band[1]))
            return real(kind, key, x, band, **kwargs)

        row_drag.draw_layer_handle = record
        frame()

        def drag(key: str, onto: RowDescriptor, past: float) -> None:
            start = handles[key]
            _x, y, _w, h = host.inspector.row_rects[onto][0]
            end = (start[0], round(y + h * past))
            _send(host, frame, _motion(start), _button(pygame.MOUSEBUTTONDOWN, start))
            _send(host, frame, _motion(end), _motion(end))
            _send(host, frame, _button(pygame.MOUSEBUTTONUP, end))
            frame()

        drag(SPLIT_SCREEN, card, 0.2)
        assert session.layer_order == [A, LINE, "layer_2", "layer_1"]
        x, y, _w, h = host.inspector.row_rects[split][0]
        at = (x + 9, y + h // 2)
        _send(host, frame, _motion(at), _button(pygame.MOUSEBUTTONDOWN, at))
        _send(host, frame, _button(pygame.MOUSEBUTTONUP, at))
        frame()
        assert member not in host.inspector.row_rects
        # Folded, a card passes it whole and cannot go in.
        drag("layer_1", split, 0.2)
        assert session.layer_order == [A, LINE, "layer_1", "layer_2"]
        assert session.split_group == ("layer_2",)
        controls.shell_focus.toggle_split_fold("mixer")
        frame()
        drag("layer_1", member, 0.3)
        assert session.split_group == ("layer_1", "layer_2")
