"""The Add layer menu: from the + on the Layers row, the page's button, Ctrl+L,
and the submenu on every layer's row."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock

import pygame
import pytest

from cleave.layer_order import text_layer_key
from cleave.viz import imgui_theme
from cleave.viz.commands import command_context, command_for_shortcut
from cleave.viz.context_menu import ContextMenuItem, ContextSubmenu
from cleave.viz.controls import TuningControls
from cleave.viz.inspector_controls import run_inspector_command
from cleave.viz.menu_bar import MenuBarState
from cleave.viz.navigator import row_node_id
from cleave.viz.navigator_context_menu import navigator_node_menu_entries
from cleave.viz.shell_host import ShellHost, draw_shell_frame
from cleave.viz.shell_layout import ShellLayout
from tests.cleave.viz.test_shell_mouse import _button, _host, _motion
from tests.support.text_cards import put_text_layers, text_layer
from tests.support.viz import keydown, make_controls_with_manager

SLOTS = tuple(f"layer_{number}" for number in range(1, 9))
ADD_IDS = ["layers.add.visualizer", "layers.add.text"]
SUBMENU_IDS = ["navigator.add.visualizer", "navigator.add.text"]

Frame = Callable[[], None]


def _controls(count: int = 2, *, texts: int = 1) -> tuple[TuningControls, MagicMock]:
    controls, manager = make_controls_with_manager(SLOTS[:count], can_add=count < 8)
    put_text_layers(controls.session, [*controls.session.text.text_layers, *(
        replace(text_layer(), id=f"text_{number}", name=f"Text {number}")
        for number in range(1, texts + 1)
    )])
    return controls, manager


@contextmanager
def _shell(
    controls: TuningControls, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[ShellHost, MenuBarState, Frame]]:
    # The bold face the host loads goes with its context.
    monkeypatch.setattr(imgui_theme, "_heading_font", None)
    with _host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)
        bar = host.context.menu_state

        def frame() -> None:
            # As the app does, the navigator is as tall as its rows ask for.
            host.set_layout(
                ShellLayout.compute(
                    1280,
                    720,
                    23,
                    0,
                    navigator_side="left",
                    nav_content_h=host.nav_content_height_px,
                )
            )
            draw_shell_frame(host, bar, command_context(controls), 1 / 60)

        frame()
        frame()
        yield host, bar, frame


def _click(host: ShellHost, frame: Frame, rect: tuple[int, int, int, int]) -> None:
    x, y, w, h = rect
    pos = (x + w // 2, y + h // 2)
    host.process_event(_motion(pos))
    frame()
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        host.process_event(_button(kind, pos))
        frame()


def _ctrl_l(controls: TuningControls) -> None:
    command = command_for_shortcut(pygame.K_l, pygame.KMOD_CTRL)
    assert command is not None
    command.run(controls)


def _open_ids(controls: TuningControls) -> list[str]:
    return [entry.id for entry in controls.context_menu.items()]


def _open_menu(
    source: str, controls: TuningControls, host: ShellHost, frame: Frame
) -> None:
    menu = controls.add_layer_menu
    if source == "shortcut":
        _ctrl_l(controls)
        frame()
        return
    if source == "page":
        controls.navigator.select("layers")
        frame()
    rect = menu.row_button if source == "row" else menu.page_button
    assert rect is not None
    _click(host, frame, rect)
    frame()


def _submenu(controls: TuningControls, node_id: str) -> tuple[ContextMenuItem, ...]:
    entries = navigator_node_menu_entries(controls, node_id, lambda _id: None)
    (found,) = [
        entry
        for entry in entries
        if isinstance(entry, ContextSubmenu) and entry.id == "navigator.add"
    ]
    assert found.label == "Add layer" and found.enabled
    return found.items


@pytest.mark.parametrize("source", ("row", "page", "shortcut"))
def test_each_button_and_the_shortcut_open_the_same_menu(
    source: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    controls, manager = _controls()
    with _shell(controls, monkeypatch) as (host, _bar, frame):
        _open_menu(source, controls, host, frame)
        assert _open_ids(controls) == ADD_IDS
        assert [entry.label for entry in controls.context_menu.items()] == [
            "Visualizer\u2026",
            "Text\u2026",
        ]
        menu = controls.add_layer_menu
        assert controls.context_menu.button_rect == (
            menu.page_button if source == "page" else menu.row_button
        )
        # From the keyboard, Enter is enough.
        assert controls.context_menu.highlight == (0 if source == "shortcut" else None)
        assert controls.context_menu.activate(0)
        assert controls.modal_host.view_state().cta == "Add visualizer"
        controls.modal_host.cancel()
        controls.modal_host.cancel()
        manager.add_layer.assert_not_called()
        _open_menu(source, controls, host, frame)
        controls.context_menu.activate(1)
        assert controls.modal_host.view_state().cta == "Add text layer"
        controls.modal_host.cancel()
        frame()
    assert len(controls.session.text.text_layers) == 1


@pytest.mark.parametrize(
    "node_id", ("layers", "layer:layer_1", row_node_id(text_layer_key("text_1")))
)
def test_every_row_in_the_list_has_the_same_submenu(node_id: str) -> None:
    controls, manager = _controls()
    items = _submenu(controls, node_id)
    assert [item.id for item in items] == SUBMENU_IDS
    assert all(item.enabled for item in items)
    items[0].run()
    assert controls.modal_host.view_state().cta == "Add visualizer"
    manager.add_layer.assert_not_called()
    items[1].run()
    assert controls.modal_host.view_state().cta == "Add text layer"


@pytest.mark.parametrize(
    "count,recording,hint",
    (
        (8, False, "A project has at most 8 visualizers"),
        (2, True, "Stop recording to add a visualizer"),
    ),
)
def test_the_limit_and_a_take_hold_only_the_visualizer(
    count: int, recording: bool, hint: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    controls, manager = _controls(count)
    controls.session.timeline.recording = recording
    with _shell(controls, monkeypatch) as (host, _bar, frame):
        for source in ("row", "page", "shortcut"):
            _open_menu(source, controls, host, frame)
            visualizer, text = controls.context_menu.items()
            assert (visualizer.enabled, visualizer.hint) == (False, hint)
            assert (text.enabled, text.hint) == (True, None)
            controls.context_menu.close()
            frame()
    visualizer, text = _submenu(controls, "layers")
    assert (visualizer.enabled, visualizer.hint) == (False, hint)
    assert text.enabled
    manager.add_layer.assert_not_called()


def test_the_shortcut_brings_the_layers_row_into_view(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controls, _manager = _controls(8, texts=30)
    with _shell(controls, monkeypatch) as (host, _bar, frame):
        controls.navigator.select("layer:layer_8")
        for _ in range(3):
            frame()
        assert host.layout is not None
        _x, top, _w, height = host.layout.navigator
        button = controls.add_layer_menu.row_button
        assert button is not None and button[1] < top
        _ctrl_l(controls)
        frame()
        assert not controls.context_menu.is_open
        frame()
        assert _open_ids(controls) == ADD_IDS
        button = controls.context_menu.button_rect
        assert button is not None
        assert top <= button[1] and button[1] + button[3] <= top + height
        # The page stays, and does not pull the list back down.
        assert controls.shell_focus.selected_id == "layer:layer_8"
        frame()
        assert controls.context_menu.button_rect == button


def test_esc_closes_the_menu_and_leaves_the_focus(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controls, manager = _controls()
    controls.navigator.select("layer:layer_2")
    controls.navigator.activate()
    focus = controls.shell_focus

    def where() -> tuple[object, ...]:
        return (
            focus.selected_id,
            focus.region,
            focus.inspector_cursor,
            focus.inspector_command_id,
        )

    before = where()
    with _shell(controls, monkeypatch) as (_shell_host, _bar, frame):
        _ctrl_l(controls)
        frame()
        assert controls.context_menu.is_open
        controls.context_menu.handle_keydown(keydown(pygame.K_ESCAPE))
        frame()
        assert not controls.context_menu.is_open
    assert where() == before
    manager.add_layer.assert_not_called()


def test_an_open_menu_bar_menu_gives_way(monkeypatch: pytest.MonkeyPatch) -> None:
    controls, _manager = _controls()
    with _shell(controls, monkeypatch) as (_shell_host, bar, frame):
        bar.focused = bar.dropdown_open = True
        _ctrl_l(controls)
        frame()
        frame()
        assert not bar.dropdown_open
        assert _open_ids(controls) == ADD_IDS


def test_curation_adds_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    controls, _manager = _controls()
    controls.session.settings.editor_mode = "preset_curation"
    with _shell(controls, monkeypatch) as (_shell_host, _bar, frame):
        _ctrl_l(controls)
        run_inspector_command(controls, "layers.add")
        frame()
        frame()
        assert not controls.context_menu.is_open
        assert not controls.add_layer_menu.asked
    for node_id in ("layers", "layer:layer_1"):
        entries = navigator_node_menu_entries(controls, node_id, lambda _id: None)
        assert not any(isinstance(entry, ContextSubmenu) for entry in entries)


def test_the_preset_browser_says_to_close_it_first() -> None:
    controls, _manager = _controls()
    controls.preset_browser = SimpleNamespace(active=True, browser=None)
    said: list[str] = []
    controls.show_notification = said.append
    _ctrl_l(controls)
    assert said == ["Close the preset browser to add a layer"]
    assert not controls.add_layer_menu.asked
