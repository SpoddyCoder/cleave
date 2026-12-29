"""The box over the preview: pointer mapping, hit testing, routing, and keys."""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from unittest.mock import patch

import pygame
import pytest
from imgui_bundle import imgui

from cleave.placement import HANDLES, Handle, Placement
from cleave.viz.controls import TuningControls
from cleave.viz.navigator import layer_node_id
from cleave.viz.pointer_cursor import PointerShape
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_host import ShellHost
from cleave.viz.shell_placement import (
    ShellPlacement,
    box_rect,
    handle_at,
    handle_point,
    reachable_rect,
)
from tests.support.shell import headless_shell_host, mouse_down, mouse_motion
from tests.support.text_cards import CARD_1, add_cards
from tests.support.viz import make_controls

START = Placement(0.5, 0.5, 0.4, 0.4)


def _controls() -> TuningControls:
    controls = make_controls(("layer_1", "layer_2"))
    layer = controls.session.layers["layer_1"]
    layer.placed, layer.placement = True, START
    controls.shell_focus.selected_id = layer_node_id("layer_1")
    return controls


@pytest.fixture
def host() -> Iterator[ShellHost]:
    with headless_shell_host() as made:
        fake = made.context.controls
        made.context.controls = _controls()
        try:
            yield made
        finally:
            made.context.controls = fake


def _box(host: ShellHost) -> Placement:
    return host.context.controls.session.layers["layer_1"].placement


def _screen(host: ShellHost, x: float, y: float) -> tuple[int, int]:
    """The window pixel at a share of the frame."""
    frame = host.placement._frame()
    assert frame is not None
    return (round(frame[0] + x * frame[2]), round(frame[1] + y * frame[3]))


def _up(pos: tuple[int, int], button: int = 1) -> pygame.event.Event:
    return pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=button)


def _drag(host: ShellHost, start: tuple[float, float], end: tuple[float, float]) -> None:
    host.process_event(mouse_down(_screen(host, *start)))
    host.process_event(mouse_motion(_screen(host, *end)))


@pytest.mark.parametrize(
    ("content", "bars"),
    [((1000, 1000), "sides"), ((3000, 500), "top"), ((1920, 1080), None)],
)
def test_the_box_follows_the_pointer_whatever_the_bars(
    content: tuple[int, int], bars: str | None
) -> None:
    preview = (100, 50, 800, 450)
    controls = _controls()
    controls.visualiser_resolution = SimpleNamespace(applied_size=content)
    context = SimpleNamespace(
        controls=controls, layout=SimpleNamespace(visualiser=preview)
    )
    shell = ShellPlacement(context, snap_bypassed=lambda: True)
    frame = shell._frame()
    assert frame is not None
    assert (frame[0] > preview[0]) is (bars == "sides")
    assert (frame[1] > preview[1]) is (bars == "top")

    middle = (frame[0] + frame[2] / 2, frame[1] + frame[3] / 2)
    assert shell.press(*middle)
    shell.motion(middle[0] + frame[2] * 0.2, middle[1] - frame[3] * 0.1)
    box = controls.session.layers["layer_1"].placement
    assert (box.x, box.y) == pytest.approx((0.7, 0.4), abs=1e-3)


@pytest.mark.parametrize("handle", HANDLES)
def test_a_press_on_each_handle_holds_it(handle: Handle) -> None:
    rect = (100.0, 100.0, 200.0, 100.0)
    assert handle_at(rect, *handle_point(rect, handle), 6.0) == handle


def test_hits_inside_outside_and_on_a_tiny_box() -> None:
    rect = (100.0, 100.0, 200.0, 100.0)
    assert handle_at(rect, 200, 150, 6.0) == Handle(0, 0)
    assert handle_at(rect, 90, 150, 6.0) is None
    # An edge holds away from its handle too.
    assert handle_at(rect, 101, 130, 6.0) == Handle(-1, 0)
    # A box smaller than its handles can still be moved by its middle.
    assert handle_at((0.0, 0.0, 10.0, 8.0), 5, 4, 6.0) == Handle(0, 0)


def test_handles_of_a_box_off_the_frame_stay_on_the_preview() -> None:
    preview = (0, 0, 800, 450)
    rect = box_rect(Placement(0.0, 1.0, 0.5, 0.5), (0.0, 0.0, 800.0, 450.0))
    shown = reachable_rect(rect, preview, 8.0)
    for handle in HANDLES:
        x, y = handle_point(shown, handle)
        assert 8.0 <= x <= 792.0 and 8.0 <= y <= 442.0


def test_a_drag_moves_the_box_and_focuses_the_preview(host: ShellHost) -> None:
    host.placement._snap_bypassed = lambda: True
    _drag(host, (0.5, 0.5), (0.6, 0.7))
    assert (_box(host).x, _box(host).y) == pytest.approx((0.6, 0.7), abs=5e-3)
    controls = host.context.controls
    assert controls.shell_focus.region is ShellRegion.PREVIEW
    assert host.placement.pointer_shape(0, 0) is PointerShape.MOVE
    host.process_event(_up(_screen(host, 0.6, 0.7)))
    assert not controls.placement.dragging
    assert controls.edit_history.undo_label == "Move visualizer"


def test_alt_drags_free_of_the_lines(host: ShellHost) -> None:
    free = False
    host.placement._snap_bypassed = lambda: free
    # The right edge heads for 0.505, near the centre line.
    _drag(host, (0.5, 0.5), (0.305, 0.5))
    placement = host.context.controls.placement
    assert _box(host).x == pytest.approx(0.3)
    assert 0.5 in placement.guides.guide_xs
    assert not host.placement.ignoring_snap
    # Alt takes effect with the pointer at rest.
    free = True
    assert host.placement.ignoring_snap
    host.placement.tick()
    assert _box(host).x == pytest.approx(0.305, abs=2e-3)
    assert placement.guides.guide_xs == ()


def test_a_click_that_barely_moves_leaves_the_box(host: ShellHost) -> None:
    x, y = _screen(host, 0.5, 0.5)
    host.process_event(mouse_down((x, y)))
    host.process_event(mouse_motion((x + 1, y + 1)))
    host.process_event(_up((x + 1, y + 1)))
    assert _box(host) == START
    assert not host.context.controls.edit_history.can_undo


def test_a_press_outside_the_box_only_focuses_the_preview(host: ShellHost) -> None:
    _drag(host, (0.1, 0.5), (0.3, 0.5))
    assert _box(host) == START
    assert host.context.controls.shell_focus.region is ShellRegion.PREVIEW


def test_a_locked_box_is_not_dragged(host: ShellHost) -> None:
    host.context.controls.session.layers["layer_1"].locked = True
    _drag(host, (0.5, 0.5), (0.7, 0.5))
    assert _box(host) == START
    said = host.context.controls.notification_active().message
    assert said == "Unlock visualizer 1 to move it"


def test_losing_the_window_puts_the_box_back(host: ShellHost) -> None:
    _drag(host, (0.5, 0.5), (0.7, 0.5))
    assert _box(host) != START
    host.process_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
    assert _box(host) == START


def test_play_full_screen_drops_the_drag(host: ShellHost) -> None:
    _drag(host, (0.5, 0.5), (0.7, 0.5))
    host.context.controls.window.play_fullscreen = True
    host.placement.tick()
    assert _box(host) == START


def test_a_right_press_during_a_drag_opens_no_menu(host: ShellHost) -> None:
    _drag(host, (0.5, 0.5), (0.7, 0.5))
    pos = _screen(host, 0.7, 0.5)
    host.process_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=3))
    assert not host.context.controls.context_menu.is_open
    assert host.placement.dragging


def test_pointer_shapes(host: ShellHost) -> None:
    host.imgui.begin_frame(1 / 60)
    try:
        shape = host.placement.pointer_shape
        assert shape(*_screen(host, 0.5, 0.5)) is PointerShape.MOVE
        assert shape(*_screen(host, 0.3, 0.3)) is PointerShape.RESIZE_NWSE
        assert shape(*_screen(host, 0.7, 0.3)) is PointerShape.RESIZE_NESW
        assert shape(*_screen(host, 0.7, 0.5)) is PointerShape.RESIZE_EW
        assert shape(*_screen(host, 0.5, 0.7)) is PointerShape.RESIZE_NS
        assert shape(*_screen(host, 0.1, 0.1)) is None
    finally:
        host.imgui.end_frame()


def _vertices(host: ShellHost) -> int:
    host.imgui.begin_frame(1 / 60)
    try:
        before = imgui.get_background_draw_list().vtx_buffer.size()
        host.placement.draw()
        return imgui.get_background_draw_list().vtx_buffer.size() - before
    finally:
        host.imgui.end_frame()


def test_handles_draw_for_a_box_an_outline_when_locked_and_nothing_without(
    host: ShellHost,
) -> None:
    layer = host.context.controls.session.layers["layer_1"]
    shown = _vertices(host)
    layer.locked = True
    outline = _vertices(host)
    layer.placed = False
    assert shown > outline > 0
    assert _vertices(host) == 0


@pytest.mark.parametrize(
    "kind", [RowKind.TEXT_LAYER_BORDER_WIDTH, RowKind.TEXT_LAYER_BORDER_COLOUR]
)
def test_setting_a_cards_border_hides_its_box_until_pointed_at(
    host: ShellHost, kind: RowKind
) -> None:
    controls = host.context.controls
    add_cards(controls.session)
    controls.navigator.select(f"layers.{CARD_1}")
    focus = controls.shell_focus
    target = controls.placement.target()
    assert target is not None
    box = target.box()
    away = _screen(host, 1.0 - box.x, 1.0 - box.y)

    def shown(pos: tuple[int, int] = away) -> bool:
        host.process_event(mouse_motion(pos))
        _vertices(host)
        return _vertices(host) > 0

    assert shown()
    focus.region = ShellRegion.INSPECTOR
    focus.inspector_cursor = RowDescriptor(kind, text_layer=CARD_1)
    assert not shown()
    assert shown(_screen(host, box.x, box.y))
    assert not shown()
    controls.open_placement_grid()
    assert shown()
    controls.placement_grid.close()
    focus.inspector_cursor = RowDescriptor(RowKind.TEXT_LAYER_OPACITY, text_layer=CARD_1)
    assert shown()
    focus.inspector_cursor = RowDescriptor(kind, text_layer=CARD_1)
    focus.region = ShellRegion.PREVIEW
    assert shown()


def test_play_full_screen_draws_no_box(host: ShellHost) -> None:
    with patch.object(ShellPlacement, "draw") as draw:
        host.draw_play_frame(1 / 60)
    draw.assert_not_called()
