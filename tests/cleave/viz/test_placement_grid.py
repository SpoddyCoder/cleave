"""The placement grid: what each square does, its keys, and the popover."""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import patch

import pygame
import pytest
from imgui_bundle import imgui

from cleave.placement import FULL_FRAME, PLACEMENT_SPOTS, CardPlacement, Placement
from cleave.viz import shell_inspector
from cleave.viz.controls import TuningControls
from cleave.viz.navigator import (
    LAYER_PAGE_PLACEMENT,
    layer_node_id,
    layer_page_node_id,
)
from cleave.viz.navigator_context_menu import navigator_node_menu_entries
from cleave.viz.placement_grid import FILL
from cleave.viz.shell_host import ShellHost
from cleave.viz.shell_layout import ShellLayout
from cleave.viz.shell_placement_grid import cell_rects, grid_origin, grid_size
from cleave.viz.timeline_strip_layout import grid_button_width
from tests.support.shell import (
    draw_shell,
    headless_shell_host,
    mouse_down,
    mouse_motion,
)
from tests.support.text_cards import CARD_1, add_cards, card
from tests.support.viz import make_controls

START = Placement(0.4, 0.3, 0.25, 0.25)
BUTTON = (1000, 300, 20, 20)


@pytest.fixture
def controls() -> TuningControls:
    made = make_controls(("layer_1", "layer_2"))
    layer = made.session.layers["layer_1"]
    layer.placed, layer.placement = True, START
    add_cards(made.session)
    made.shell_focus.selected_id = layer_node_id("layer_1")
    return made


def _box(controls: TuningControls) -> Placement:
    return controls.session.layers["layer_1"].placement


def _key(controls: TuningControls, key: int, mod: int = 0) -> bool:
    event = pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod)
    return controls.placement_grid.handle_keydown(event)


def test_it_opens_only_for_an_unlocked_box(controls: TuningControls) -> None:
    grid = controls.placement_grid
    controls.session.layers["layer_1"].locked = True
    grid.open()
    assert not grid.is_open
    controls.session.layers["layer_1"].locked = False
    grid.open()
    assert grid.is_open
    controls.shell_focus.selected_id = layer_node_id("layer_2")
    assert not grid.is_open


def test_it_stays_open_across_picks_and_each_undoes_alone(
    controls: TuningControls,
) -> None:
    grid = controls.placement_grid
    controls.open_placement_grid()
    for spot in ("bottom-right", "top"):
        grid.pick(spot)
        grid.release()
        assert grid.is_open and grid.current() == spot
    assert _box(controls) == Placement(0.5, 0.175, 0.25, 0.25)
    controls.undo()
    assert _box(controls) == Placement(0.825, 0.825, 0.25, 0.25)
    controls.undo()
    assert _box(controls) == START and grid.is_open


def test_a_held_slide_is_one_undo_step(controls: TuningControls) -> None:
    grid = controls.placement_grid
    grid.open()
    for spot in ("top-left", "top", "top-right"):
        grid.pick(spot)
    grid.release()
    controls.undo()
    assert _box(controls) == START


def test_a_full_frame_box_has_nowhere_to_go(controls: TuningControls) -> None:
    grid = controls.placement_grid
    grid.open()
    grid.pick(FILL)
    grid.release()
    assert _box(controls) == FULL_FRAME
    assert grid.current() == FILL
    assert grid.live_choices() == {FILL}


def test_a_full_width_box_moves_only_up_and_down(controls: TuningControls) -> None:
    controls.session.layers["layer_1"].placement = Placement(0.5, 0.4, 1.0, 0.25)
    grid = controls.placement_grid
    grid.open()
    assert grid.live_choices() == {"top", "centre", "bottom", FILL}
    grid.pick("left")
    grid.release()
    assert _box(controls).y == 0.4


def test_a_card_takes_the_square_as_its_anchor(controls: TuningControls) -> None:
    card(controls.session).placement = CardPlacement("top", 0.4, 0.4)
    controls.shell_focus.selected_id = f"layers.{CARD_1}"
    grid = controls.placement_grid
    grid.open()
    assert FILL not in grid.live_choices()
    grid.pick("bottom-right")
    grid.release()
    assert card(controls.session).placement == CardPlacement("bottom-right", 0.95, 0.95)
    assert grid.current() == "bottom-right"


def test_the_highlight_previews_its_place(controls: TuningControls) -> None:
    grid = controls.placement_grid
    grid.open()
    assert grid.preview_box() is None
    grid.highlight = "right"
    assert grid.preview_box() == Placement(0.825, 0.5, 0.25, 0.25)
    assert _box(controls) == START
    grid.pick("right")
    grid.release()
    assert grid.preview_box() is None


def test_keys(controls: TuningControls) -> None:
    assert not _key(controls, pygame.K_RIGHT)
    grid = controls.placement_grid
    grid.open()
    assert _key(controls, pygame.K_RIGHT) and grid.highlight == "centre"
    for key, expected in (
        (pygame.K_RIGHT, "right"),
        (pygame.K_RIGHT, "right"),
        (pygame.K_DOWN, "bottom-right"),
        (pygame.K_DOWN, FILL),
        (pygame.K_UP, "bottom"),
    ):
        assert _key(controls, key)
        assert grid.highlight == expected
    _key(controls, pygame.K_RETURN)
    assert _box(controls) == Placement(0.5, 0.825, 0.25, 0.25)
    assert not _key(controls, pygame.K_SPACE)
    assert not _key(controls, pygame.K_z, pygame.KMOD_CTRL)
    assert _key(controls, pygame.K_l)
    assert _key(controls, pygame.K_ESCAPE) and not grid.is_open


def test_the_navigator_menu_opens_it(controls: TuningControls) -> None:
    def item(node_id: str):
        controls.shell_focus.selected_id = node_id
        controls.shell_focus.nav_expanded.update({"layers", "layer:layer_1"})
        controls.shell_focus.nav_expanded.add(layer_node_id("layer_1"))
        entries = navigator_node_menu_entries(controls, node_id, lambda _id: None)
        return next(
            (e for e in entries if getattr(e, "id", "") == "navigator.placement_grid"),
            None,
        )

    page = layer_page_node_id("layer_1", LAYER_PAGE_PLACEMENT)
    item(page).run()
    assert controls.placement_grid.is_open
    # A text layer's is on its Placement page, where the grid's button is.
    controls.shell_focus.nav_expanded.add(f"layers.{CARD_1}")
    assert item(f"layers.{CARD_1}") is None
    assert item(f"layers.{CARD_1}:placement") is not None
    controls.session.layers["layer_1"].placed = False
    assert item(page) is None


def test_geometry() -> None:
    assert grid_size(1920, 1080) == pytest.approx((168.0, 94.5))
    assert grid_size(1080, 1920) == pytest.approx((94.5, 168.0))
    assert grid_size(8000, 1000)[1] == 72.0
    rects = cell_rects((0.0, 0.0, 304.0, 154.0), 2.0, 0.0)
    assert tuple(rects) == PLACEMENT_SPOTS
    assert rects["bottom-right"] == (204.0, 104.0, 100.0, 50.0)
    assert grid_origin(BUTTON, (200, 100), (1280, 720)) == (820.0, 320.0)
    assert grid_origin((1000, 700, 20, 20), (200, 100), (1280, 720)) == (820.0, 600.0)


@pytest.fixture
def host(controls: TuningControls) -> Iterator[ShellHost]:
    with headless_shell_host() as made:
        fake = made.context.controls
        made.context.controls = controls
        controls.placement_grid.button_rect = BUTTON
        try:
            yield made
        finally:
            controls.placement_grid.close()
            made.context.controls = fake
            made.inspector.draw = made.navigator.draw = lambda _frame: None
            made.navigator.visible_nodes = lambda: ()


def _square(host: ShellHost, choice: str) -> tuple[int, int]:
    x, y, w, h = host._placement_grid_surface.rects[choice]
    return round(x + w / 2), round(y + h / 2)


def _up(pos: tuple[int, int]) -> pygame.event.Event:
    return pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1)


def _frames(host: ShellHost, count: int = 2) -> None:
    for _ in range(count):
        host.imgui.begin_frame(1 / 60)
        try:
            if host.context.controls.placement_grid.is_open:
                host.top_layer.push(host._placement_grid_surface)
            host.top_layer.draw()
        finally:
            host.imgui.end_frame()


def test_pressing_and_sliding_moves_the_box(
    host: ShellHost, controls: TuningControls
) -> None:
    controls.placement_grid.open()
    _frames(host, 3)
    pos = _square(host, "top-left")
    host.process_event(mouse_motion(pos))
    _frames(host)
    assert controls.placement_grid.highlight == "top-left"
    assert _box(controls) == START
    host.process_event(mouse_down(pos))
    _frames(host)
    assert _box(controls) == Placement(0.175, 0.175, 0.25, 0.25)
    for choice in ("bottom-right", FILL):
        host.process_event(mouse_motion(_square(host, choice)))
        _frames(host)
        assert _box(controls) == Placement(0.825, 0.825, 0.25, 0.25)
    host.process_event(_up(_square(host, FILL)))
    _frames(host)
    assert controls.placement_grid.is_open
    controls.undo()
    assert _box(controls) == START


def test_a_press_outside_only_closes_it(
    host: ShellHost, controls: TuningControls
) -> None:
    controls.placement_grid.open()
    _frames(host, 3)
    assert host.context.input_blocked()
    region = controls.shell_focus.region
    layout = host.layout
    assert layout is not None
    x, y, w, h = layout.visualiser
    host.process_event(mouse_down((x + w // 2, y + h // 2)))
    assert not controls.placement_grid.is_open
    assert not host.placement.dragging and controls.shell_focus.region is region


def test_losing_the_window_closes_it(host: ShellHost, controls: TuningControls) -> None:
    controls.placement_grid.open()
    host.process_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
    assert not controls.placement_grid.is_open


@pytest.mark.parametrize(
    "page", [layer_page_node_id("layer_1", LAYER_PAGE_PLACEMENT), f"layers.{CARD_1}:placement"]
)
def test_the_heading_button_opens_it(
    host: ShellHost, controls: TuningControls, page: str
) -> None:
    del host.inspector.draw
    del host.navigator.draw, host.navigator.visible_nodes
    card(controls.session).enabled = True
    controls.navigator.select(page)
    draw_shell(host)
    rect = controls.placement_grid.button_rect
    assert rect is not None and rect != BUTTON
    assert host.layout is not None
    x, _y, w, _h = host.layout.inspector
    assert rect[2] == grid_button_width()
    assert x + w / 2 < rect[0] and rect[0] + rect[2] <= x + w
    pos = (rect[0] + rect[2] // 2, rect[1] + rect[3] // 2)
    host.process_event(mouse_motion(pos))
    draw_shell(host)
    host.process_event(mouse_down(pos))
    draw_shell(host)
    host.process_event(_up(pos))
    draw_shell(host)
    assert controls.placement_grid.is_open
    host.process_event(mouse_down(pos))
    host.process_event(_up(pos))
    draw_shell(host)
    assert not controls.placement_grid.is_open
    controls.session.layers["layer_1"].placed = False
    card(controls.session).enabled = False
    draw_shell(host)
    assert controls.placement_grid.button_rect is None


def test_a_page_without_the_heading_closes_it(
    host: ShellHost, controls: TuningControls
) -> None:
    del host.inspector.draw
    controls.navigator.select(layer_page_node_id("layer_1", LAYER_PAGE_PLACEMENT))
    controls.placement_grid.open()
    draw_shell(host)
    assert controls.placement_grid.is_open
    controls.navigator.select(layer_node_id("layer_1"))
    draw_shell(host)
    assert not controls.placement_grid.is_open


def test_opening_from_the_menu_scrolls_the_heading_into_view(
    host: ShellHost, controls: TuningControls
) -> None:
    del host.inspector.draw
    card(controls.session).enabled = True
    controls.navigator.select(f"layers.{CARD_1}:placement")
    # Too short a window to show the whole page.
    host.imgui.display_size = (1280, 200)
    host.set_layout(ShellLayout.compute(1280, 200, host.menu_bar_height_px, 0))
    draw_shell(host)
    child_end = imgui.end_child

    def scrolled_down() -> None:
        imgui.set_scroll_y(imgui.get_scroll_max_y())
        child_end()

    with patch.object(shell_inspector.imgui, "end_child", scrolled_down):
        draw_shell(host)
        draw_shell(host)
    draw_shell(host)
    assert host.layout is not None
    top = host.layout.inspector[1]
    rect = controls.placement_grid.button_rect
    assert rect is not None and rect[1] < top
    controls.open_placement_grid()
    draw_shell(host)
    draw_shell(host)
    rect = controls.placement_grid.button_rect
    assert rect is not None and rect[1] > top
