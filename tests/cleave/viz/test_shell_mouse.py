"""Sideways drag on stepped inspector values, and column splitters. No GL window."""

from __future__ import annotations

import inspect
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pygame
import pytest
from imgui_bundle import imgui

from cleave.layer_order import POST_FX_LINE
from cleave.viz.inline_edit import InlineEditController
from cleave.viz.modal import ModalHost
from cleave.viz.context_menu import ContextMenuItem, ContextMenuState
from cleave.config_schema.editor import (
    DEFAULT_HELP_WIDTH,
    DEFAULT_INSPECTOR_WIDTH,
)
from cleave.viz.focus_nav import TimelineFocus
from cleave.viz.imgui_host import ImGuiHost
from cleave.viz.inspector import InspectorRow
from cleave.viz.menu_bar import MenuBarState
from cleave.viz.pointer_cursor import PointerShape, requested_pointer
from cleave.viz.shell_focus import CycleStop, ShellRegion
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import apply_field_horizontal, row_spec
from cleave.viz.shell_host import ShellHost
from cleave.viz.shell_inspector import (
    inspector_row_click_outcome,
    inspector_row_stepped,
)
from cleave.viz.shell_inspector_values import apply_value_drag
from cleave.viz.shell_prompts import ShellPrompts
from cleave.viz.shell_widgets import VALUE_DRAG_THRESHOLD_PX, value_drag_steps
from cleave.viz.value_nudge import value_parts
from cleave.config_schema.editor import (
    DEFAULT_UI_SCALE,
    MIN_INSPECTOR_WIDTH,
    MIN_VISUALISER_WIDTH,
)
from cleave.viz.theme import set_ui_scale_percent
from cleave.viz.shell_layout import (
    MIN_COLUMN_WIDTH,
    SPLITTER_HIT_PX,
    ShellLayout,
    clamp_column_widths,
    splitter_hit,
)
from cleave.viz.timeline_strip_layout import (
    timeline_band_height_px,
    timeline_band_min_height_px,
)
from tests.support.viz import make_controls
from tests.support.following_strip import MIDDLE, SLOT, SLOTS, FollowingStrip
from tests.support.preset_list import entries
from tests.support.shell import closed_placement_grid, no_placement
from tests.support.text_cards import put_text_layers


_OPACITY = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")


def _opacity(controls) -> int:
    return controls.session.layers["layer_1"].opacity_pct


def test_value_drag_steps_direction_count_and_remainder() -> None:
    assert value_drag_steps(25.0, 10.0) == (2, 5.0)
    assert value_drag_steps(-25.0, 10.0) == (-2, -5.0)
    assert value_drag_steps(9.0, 10.0) == (0, 9.0)
    assert value_drag_steps(-9.0, 10.0) == (0, -9.0)
    assert value_drag_steps(10.0, 10.0) == (1, 0.0)
    assert value_drag_steps(-10.0, 10.0) == (-1, 0.0)


def test_drag_delta_matches_one_horizontal_step() -> None:
    threshold = VALUE_DRAG_THRESHOLD_PX
    dragged = make_controls(("layer_1",))
    keyed = make_controls(("layer_1",))

    remaining, crossed = apply_value_drag(dragged, _OPACITY, threshold, 0.0)
    apply_field_horizontal(keyed, _OPACITY, True, False)

    assert crossed is True
    assert remaining == 0.0
    assert _opacity(dragged) == _opacity(keyed)

    dragged_back = make_controls(("layer_1",))
    keyed_back = make_controls(("layer_1",))
    apply_value_drag(dragged_back, _OPACITY, -threshold, 0.0)
    apply_field_horizontal(keyed_back, _OPACITY, False, False)
    assert _opacity(dragged_back) == _opacity(keyed_back)

    burst = make_controls(("layer_1",))
    keyed_burst = make_controls(("layer_1",))
    remaining, crossed = apply_value_drag(
        burst, _OPACITY, threshold * 2 + 5.0, 0.0
    )
    apply_field_horizontal(keyed_burst, _OPACITY, True, False)
    apply_field_horizontal(keyed_burst, _OPACITY, True, False)
    assert crossed is True
    assert remaining == 5.0
    assert _opacity(burst) == _opacity(keyed_burst)

    held = make_controls(("layer_1",))
    before = _opacity(held)
    remaining, crossed = apply_value_drag(held, _OPACITY, threshold - 1.0, 0.0)
    assert crossed is False
    assert remaining == threshold - 1.0
    assert _opacity(held) == before
    remaining, crossed = apply_value_drag(held, _OPACITY, 1.0, remaining)
    assert crossed is True
    assert remaining == 0.0
    assert _opacity(held) == before + 1


def test_locked_drag_does_not_change_the_value() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].locked = True
    before = _opacity(controls)

    remaining, crossed = apply_value_drag(
        controls, _OPACITY, VALUE_DRAG_THRESHOLD_PX * 2 + 5.0, 0.0
    )

    assert crossed is True
    assert remaining == 5.0
    assert _opacity(controls) == before
    again, crossed_again = apply_value_drag(controls, _OPACITY, 0.0, remaining)
    assert crossed_again is False
    assert again == 5.0
    assert _opacity(controls) == before


def test_plain_row_click_focuses_and_activates() -> None:
    assert inspector_row_click_outcome(
        double_click_row=False, clicked=True, activated=False, double_clicked=False
    ) == (True, True)


def test_double_click_row_only_focuses_on_a_single_click() -> None:
    assert inspector_row_click_outcome(
        double_click_row=True, clicked=True, activated=False, double_clicked=False
    ) == (True, False)


def test_double_click_row_activates_on_the_second_press() -> None:
    assert inspector_row_click_outcome(
        double_click_row=True, clicked=False, activated=True, double_clicked=True
    ) == (True, True)
    # The release after that press focuses only, so the action runs once.
    assert inspector_row_click_outcome(
        double_click_row=True, clicked=True, activated=False, double_clicked=False
    ) == (True, False)


def test_off_value_keeps_side_arrows_and_stepped_ignores_the_text() -> None:
    parts = value_parts("off", imgui.ImVec4(1.0, 1.0, 1.0, 1.0), stepped=True)
    assert [text for text, _color in parts] == ["< ", "off", " >"]

    assert tuple(inspect.signature(inspector_row_stepped).parameters) == (
        "state",
        "desc",
    )

    unlocked = make_controls(("layer_1",))
    snap = RowDescriptor(RowKind.TIMELINE_PLACEMENT_SNAP)
    unlocked.session.timeline.placement_snap = "off"
    assert unlocked.session.timeline.locked is False
    assert inspector_row_stepped(unlocked.session, snap) is True

    unlocked.session.timeline.locked = True
    assert inspector_row_stepped(unlocked.session, snap) is False

    display = RowDescriptor(RowKind.TRACK_MIXER_NOTE, slot="layer_1")
    assert row_spec(display.kind).apply_horizontal is None
    assert inspector_row_stepped(unlocked.session, display) is False

    # The limiter sits under the Mixer's lock, not Post-FX's.
    limiter = RowDescriptor(RowKind.STACK_LIMITER_ENABLED)
    unlocked.session.post_fx.locked = True
    assert inspector_row_stepped(unlocked.session, limiter) is True
    unlocked.session.layout.locked = True
    assert inspector_row_stepped(unlocked.session, limiter) is True
    unlocked.session.mixer_locked = True
    assert inspector_row_stepped(unlocked.session, limiter) is False


def _seed_placement_snap_off(controls) -> None:
    controls.session.timeline.placement_snap = "off"


def _seed_hard_crossfade_off(controls) -> None:
    controls.session.timeline.hard_cut_fades.crossfade = False


def _seed_soft_crossfade_off(controls) -> None:
    controls.session.timeline.soft_cut_fades.crossfade = False


def _seed_limiter_off(controls) -> None:
    controls.session.layout.limiter.enabled = False


def _seed_rolloff_mode_off(controls) -> None:
    controls.session.layout.highlight_rolloff.mode = "off"


def _seed_chroma_mode_off(controls) -> None:
    controls.session.layout.chroma_boost.mode = "off"


def _seed_invert_off(controls) -> None:
    controls.session.layout.invert = False


def _seed_trigger_off(controls) -> None:
    controls.session.layers["layer_1"].preset_switching_trigger = "off"


def _preset_switching_trigger(controls) -> str:
    return controls.session.layers["layer_1"].preset_switching_trigger


@pytest.mark.parametrize(
    ("desc", "seed", "read"),
    [
        pytest.param(
            RowDescriptor(RowKind.TIMELINE_PLACEMENT_SNAP),
            _seed_placement_snap_off,
            lambda controls: controls.session.timeline.placement_snap,
            id="placement_snap",
        ),
        pytest.param(
            RowDescriptor(RowKind.TIMELINE_HARD_CUT_CROSSFADE),
            _seed_hard_crossfade_off,
            lambda controls: controls.session.timeline.hard_cut_fades.crossfade,
            id="hard_cut_crossfade",
        ),
        pytest.param(
            RowDescriptor(RowKind.TIMELINE_SOFT_CUT_CROSSFADE),
            _seed_soft_crossfade_off,
            lambda controls: controls.session.timeline.soft_cut_fades.crossfade,
            id="soft_cut_crossfade",
        ),
        pytest.param(
            RowDescriptor(RowKind.STACK_LIMITER_ENABLED),
            _seed_limiter_off,
            lambda controls: controls.session.layout.limiter.enabled,
            id="limiter_enabled",
        ),
        pytest.param(
            RowDescriptor(RowKind.STACK_HIGHLIGHT_ROLLOFF_MODE),
            _seed_rolloff_mode_off,
            lambda controls: controls.session.layout.highlight_rolloff.mode,
            id="highlight_rolloff_mode",
        ),
        pytest.param(
            RowDescriptor(RowKind.STACK_CHROMA_BOOST_MODE),
            _seed_chroma_mode_off,
            lambda controls: controls.session.layout.chroma_boost.mode,
            id="chroma_boost_mode",
        ),
        pytest.param(
            RowDescriptor(RowKind.LAYOUT_INVERT),
            _seed_invert_off,
            lambda controls: controls.session.layout.invert,
            id="layout_invert",
        ),
        pytest.param(
            RowDescriptor(RowKind.TRACK_PRESET_SWITCHING_TRIGGER, slot="layer_1"),
            _seed_trigger_off,
            _preset_switching_trigger,
            id="preset_switching_trigger",
        ),
    ],
)
def test_off_value_drag_matches_one_horizontal_step(desc, seed, read) -> None:
    threshold = VALUE_DRAG_THRESHOLD_PX
    dragged = make_controls(("layer_1",))
    keyed = make_controls(("layer_1",))
    seed(dragged)
    seed(keyed)
    before = read(dragged)

    remaining, crossed = apply_value_drag(dragged, desc, threshold, 0.0)
    apply_field_horizontal(keyed, desc, True, False)
    assert crossed is True
    assert remaining == 0.0
    assert read(dragged) == read(keyed)
    assert read(dragged) != before

    remaining, crossed = apply_value_drag(dragged, desc, -threshold, 0.0)
    apply_field_horizontal(keyed, desc, False, False)
    assert crossed is True
    assert remaining == 0.0
    assert read(dragged) == read(keyed)


def test_locked_placement_snap_drag_consumes_steps() -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.locked = True
    controls.session.timeline.placement_snap = "off"
    desc = RowDescriptor(RowKind.TIMELINE_PLACEMENT_SNAP)

    remaining, crossed = apply_value_drag(
        controls, desc, VALUE_DRAG_THRESHOLD_PX * 2 + 5.0, 0.0
    )

    assert crossed is True
    assert remaining == 5.0
    assert controls.session.timeline.placement_snap == "off"
    again, crossed_again = apply_value_drag(controls, desc, 0.0, remaining)
    assert crossed_again is False
    assert again == 5.0
    assert controls.session.timeline.placement_snap == "off"


def test_extreme_drags_keep_visualiser_and_column_minimums() -> None:
    minimum = MIN_COLUMN_WIDTH
    wide = 1280
    assert clamp_column_widths(wide, 0, min_column=minimum) == (
        minimum,
        wide - minimum,
        0,
    )
    for stack in (1, 50_000, 40):
        got_stack, viz, got_help = clamp_column_widths(
            wide, stack, min_column=minimum
        )
        assert viz >= 1
        assert got_stack >= minimum
        assert got_help == 0
        assert got_stack + viz + got_help == wide

    # Too narrow for the stack minimum: proportional, non-negative, visualiser lives.
    narrow = 40
    assert narrow < minimum + 1
    assert clamp_column_widths(narrow, 100_000, min_column=minimum) == (
        narrow - 1,
        1,
        0,
    )


def test_clamped_request_fits_again_when_the_display_grows() -> None:
    request_stack = 500
    stack, viz, help_w = clamp_column_widths(
        400, request_stack, min_column=MIN_COLUMN_WIDTH
    )
    assert viz >= 1
    assert stack >= MIN_COLUMN_WIDTH
    assert help_w == 0
    assert stack != request_stack

    assert clamp_column_widths(
        1280, request_stack, min_column=MIN_COLUMN_WIDTH
    ) == (request_stack, 1280 - request_stack, 0)


@contextmanager
def _host() -> Iterator[ShellHost]:
    editor = SimpleNamespace(
        inspector_width=DEFAULT_INSPECTOR_WIDTH,
        help_width=DEFAULT_HELP_WIDTH,
        ui_scale=DEFAULT_UI_SCALE,
    )
    controls = SimpleNamespace(
        cfg=SimpleNamespace(editor=editor),
        settings=SimpleNamespace(
            set_shell_column_widths=MagicMock(),
            reset_splitter=MagicMock(),
            set_navigator_height=MagicMock(),
            set_timeline_height=MagicMock(),
        ),
        session=SimpleNamespace(
            layer_order=["post_fx", "layer_1", "layer_2"],
            layer_z_order=("layer_1", "layer_2"),
            settings=SimpleNamespace(editor_mode="visualizer"),
            text=SimpleNamespace(text_layers=[]),
        ),
        bar_lane_shown=False,
        set_shell_region=MagicMock(),
        press_strip=MagicMock(),
        disarm_value_nudge=MagicMock(),
        context_menu=ContextMenuState(),
        modal_host=ModalHost(),
        inline_edit=InlineEditController(),
        preset_browser=SimpleNamespace(active=False, view_state=lambda: None),
        placement=no_placement(),
        placement_grid=closed_placement_grid(),
    )
    with patch("cleave.viz.imgui_host._gl_context_current", return_value=False):
        imgui_host = ImGuiHost.create()
    host = ShellHost(
        imgui_host,
        MenuBarState(),
        controls,
        23,
    )
    host.set_layout(ShellLayout.compute(1280, 720, 23, 0, navigator_side="left"))
    try:
        yield host
    finally:
        host.imgui.destroy()


def _gesture_pointer(host: ShellHost) -> PointerShape:
    """The pointer the shell asks for at the last mouse position."""
    host.imgui.begin_frame(1.0 / 60.0)
    try:
        host._request_gesture_pointer()
        return requested_pointer()
    finally:
        host.imgui.end_frame()


def _motion(pos: tuple[int, int]) -> pygame.event.Event:
    return pygame.event.Event(
        pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)
    )


def _button(kind: int, pos: tuple[int, int], button: int = 1) -> pygame.event.Event:
    return pygame.event.Event(kind, pos=pos, button=button)


def _stack_edge(host: ShellHost) -> int:
    layout = host.layout
    assert layout is not None
    if layout.navigator_side == "left":
        return layout.navigator[0] + layout.navigator[2]
    return layout.navigator[0]


def test_splitter_drag_updates_session_widths_without_imgui_buttons() -> None:
    with _host() as host:
        # Presses a second apart, so the second press starts a drag.
        clock = iter(float(n) for n in range(10))
        host.splitters._clock = lambda: next(clock)
        edge = _stack_edge(host)
        host.process_event(_motion((edge, 100)))
        assert _gesture_pointer(host) is PointerShape.RESIZE_EW
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, (edge, 100)))
        host.process_event(_button(pygame.MOUSEBUTTONUP, (edge, 100)))
        assert host.insp_width is None
        assert host.splitters.active is None
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, (edge, 100)))
        assert host.imgui.queued_buttons == []
        assert not host.imgui.button_held(0)
        assert host.insp_width is None
        assert host.help_width is None
        assert host.inspector.values.value_drag_accum == 0.0
        assert host.inspector.values.value_drag_crossed is False

        host.process_event(_motion((700, 100)))
        assert host.insp_width == 700
        assert host.imgui.queued_buttons == []
        insp_request = host.insp_width
        host.process_event(_button(pygame.MOUSEBUTTONUP, (700, 120)))
        assert host.insp_width is None
        assert host.help_width is None
        assert host.splitters.active is None
        assert host.imgui.queued_buttons == []

        narrow = ShellLayout.compute(
            320,
            200,
            23,
            0,
            insp_width=insp_request,
        )
        assert insp_request == 700
        assert narrow.visualiser[2] >= 1
        assert narrow.navigator[2] >= MIN_COLUMN_WIDTH
        assert narrow.inspector[2] == narrow.navigator[2]
        assert narrow.navigator[2] < insp_request

        restored = ShellLayout.compute(
            1280,
            720,
            23,
            0,
            insp_width=insp_request,
        )
        assert restored.navigator[2] == insp_request
        assert restored.inspector[2] == insp_request

        host.process_event(_motion((100, 400)))
        assert _gesture_pointer(host) is PointerShape.ARROW


def test_splitter_drag_release_persists_requested_widths() -> None:
    with _host() as host:
        edge = _stack_edge(host)
        pointer_x = 2000
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, (edge, 100)))
        host.process_event(_motion((pointer_x, 100)))
        # The drag stops where the preview keeps its minimum width.
        assert host.insp_width == 1280 - MIN_VISUALISER_WIDTH
        request = host.insp_width
        host.process_event(_button(pygame.MOUSEBUTTONUP, (pointer_x, 120)))
        fitted = ShellLayout.compute(
            1280,
            720,
            23,
            0,
            insp_width=request,
        )
        assert fitted.inspector[2] == request
        host.context.controls.settings.set_shell_column_widths.assert_called_once_with(
            request,
            DEFAULT_HELP_WIDTH,
        )
        assert host.insp_width is None
        assert host.help_width is None


def test_inspector_splitter_drag_stops_at_the_minimum_width() -> None:
    with _host() as host:
        edge = _stack_edge(host)
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, (edge, 100)))
        host.process_event(_motion((100, 100)))
        assert host.insp_width == MIN_INSPECTOR_WIDTH
        set_ui_scale_percent(200)
        try:
            host.process_event(_motion((100, 100)))
        finally:
            set_ui_scale_percent(DEFAULT_UI_SCALE)
        assert host.insp_width == 2 * MIN_INSPECTOR_WIDTH


def test_splitter_drag_release_persists_the_other_columns_live_width() -> None:
    with _host() as host:
        host.splitters.help_width = 360
        edge = _stack_edge(host)
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, (edge, 100)))
        host.process_event(_motion((700, 100)))
        host.process_event(_button(pygame.MOUSEBUTTONUP, (700, 100)))
        host.context.controls.settings.set_shell_column_widths.assert_called_once_with(
            700, 360
        )
        assert host.insp_width is None
        assert host.help_width is None


def test_splitter_mouseup_under_one_pixel_does_not_persist() -> None:
    with _host() as host:
        host.splitters.help_width = 360
        edge = _stack_edge(host)
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, (edge, 100)))
        host.process_event(_button(pygame.MOUSEBUTTONUP, (edge, 140)))
        host.context.controls.settings.set_shell_column_widths.assert_not_called()
        assert host.insp_width is None
        assert host.help_width == 360
        assert host.splitters.active is None


def test_splitter_double_click_resets_that_splitter() -> None:
    with _host() as host:
        edge = _stack_edge(host)
        for _ in range(2):
            host.process_event(_button(pygame.MOUSEBUTTONDOWN, (edge, 100)))
            host.process_event(_button(pygame.MOUSEBUTTONUP, (edge, 100)))
        settings = host.context.controls.settings
        settings.reset_splitter.assert_called_once_with("insp")
        settings.set_shell_column_widths.assert_not_called()
        assert host.splitters.active is None


def test_splitter_presses_far_apart_do_not_reset() -> None:
    with _host() as host:
        clock = iter((0.0, 1.0))
        host.splitters._clock = lambda: next(clock)
        edge = _stack_edge(host)
        for _ in range(2):
            host.process_event(_button(pygame.MOUSEBUTTONDOWN, (edge, 100)))
            host.process_event(_button(pygame.MOUSEBUTTONUP, (edge, 100)))
        host.context.controls.settings.reset_splitter.assert_not_called()


def test_help_splitter_drag_persists_requested_width() -> None:
    with _host() as host:
        layout = ShellLayout.compute(
            1920, 1080, 23, 0, help_width=DEFAULT_HELP_WIDTH
        )
        host.set_layout(layout)
        edge = layout.help[0]
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, (edge, 100)))
        host.process_event(_motion((edge - 40, 100)))
        assert host.help_width == DEFAULT_HELP_WIDTH + 40
        assert host.insp_width is None
        host.process_event(_button(pygame.MOUSEBUTTONUP, (edge - 40, 100)))
        host.context.controls.settings.set_shell_column_widths.assert_called_once_with(
            DEFAULT_INSPECTOR_WIDTH,
            DEFAULT_HELP_WIDTH + 40,
        )
        assert host.help_width is None
        assert host.insp_width is None
        assert host.splitters.active is None


def test_help_splitter_under_one_pixel_does_not_persist() -> None:
    with _host() as host:
        layout = ShellLayout.compute(
            1280, 720, 23, 0, help_width=DEFAULT_HELP_WIDTH
        )
        host.set_layout(layout)
        edge = layout.help[0]
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, (edge, 100)))
        host.process_event(_button(pygame.MOUSEBUTTONUP, (edge, 140)))
        host.context.controls.settings.set_shell_column_widths.assert_not_called()
        assert host.help_width is None
        assert host.splitters.active is None


def test_cycle_stop_stays_on_timeline_while_help_is_open() -> None:
    controls = make_controls(("layer_1",))
    controls.session.help_visible = True
    controls.session.timeline.panel_open = True
    controls.set_shell_region(ShellRegion.TIMELINE)
    with _host() as host:
        host.context.controls = controls
        menu = MenuBarState()
        assert host._cycle_stop(menu) is CycleStop.TIMELINE


def test_navigator_content_height_is_measured_for_the_next_frame() -> None:
    from cleave.viz.commands import command_context
    from cleave.viz.shell_host import draw_shell_frame
    from cleave.viz.shell_layout import navigator_row_px

    controls = make_controls(("layer_1",))
    with _host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)
        assert host.nav_content_height_px == 0
        draw_shell_frame(
            host, MenuBarState(), command_context(controls), 1 / 60
        )
        measured = host.nav_content_height_px
        assert measured > navigator_row_px()
        draw_shell_frame(
            host, MenuBarState(), command_context(controls), 1 / 60
        )
        assert host.nav_content_height_px == measured


def test_the_post_fx_line_is_a_row_like_the_others_in_the_navigator() -> None:
    from cleave.viz import shell_navigator
    from cleave.viz.commands import command_context
    from cleave.viz.shell_host import draw_shell_frame
    from cleave.viz.text_items import blank_text_layer

    controls = make_controls(("layer_1",))
    controls.shell_focus.nav_expanded.add("layers")
    with _host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)

        def frame() -> None:
            draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)

        frame()
        put_text_layers(controls.session, [*controls.session.text.text_layers, blank_text_layer("text_1")])
        # The height is right before the row is first drawn.
        predicted = host.nav_content_height_px
        spans: list[tuple[float, float]] = []
        real = shell_navigator.drawn_row_rect

        def record(left_x):
            spans.append((imgui.get_item_rect_min().y, imgui.get_item_rect_max().y))
            return real(left_x)

        with patch.object(shell_navigator, "drawn_row_rect", record):
            frame()
        assert host.nav_content_height_px == predicted
        gaps = [below[0] - above[1] for above, below in zip(spans, spans[1:])]
        row_height = spans[0][1] - spans[0][0]
        # Only pages report a rect here, so the line shows as one row's gap.
        line = [node.is_line for node in host.navigator.visible_nodes()].index(True)
        assert gaps.pop(line - 1) == row_height
        assert set(gaps) == {0.0}


def test_a_hovered_handle_has_one_outline_round_its_glyph_and_tag() -> None:
    from cleave.viz import imgui_icon_button, shell_widgets

    row_drag = shell_widgets.RowDrag(MagicMock())
    boxes: list[tuple[float, ...]] = []
    with _host():
        io = imgui.get_io()
        io.display_size = imgui.ImVec2(400.0, 200.0)

        def frame() -> tuple[float, float]:
            boxes.clear()
            imgui.new_frame()
            imgui.set_next_window_pos(imgui.ImVec2(0.0, 0.0))
            imgui.set_next_window_size(imgui.ImVec2(400.0, 200.0))
            imgui.begin("rows")
            lead = shell_widgets.drag_glyph_lead()
            row_drag.draw_handle(
                "##handle", 20.0, (50.0, 74.0), blocked=False, lead=lead, text="VIZ 1"
            )
            widths = tuple(
                imgui.calc_text_size(text).x
                for text in (lead, shell_widgets.space_lead("VIZ 1"))
            )
            imgui.end()
            imgui.render()
            return widths

        with (
            patch.object(shell_widgets, "paint_hover", boxes.append),
            patch.object(imgui_icon_button, "paint_hover", boxes.append),
        ):
            frame()
            assert boxes == []
            io.add_mouse_pos_event(25.0, 60.0)
            frame()
            widths = frame()
    assert len(boxes) == 1
    assert boxes[0][2] == pytest.approx(sum(widths))


def test_navigator_end_row_bands_stay_inside_the_clipped_margins() -> None:
    from cleave.viz import shell_navigator
    from cleave.viz.commands import command_context
    from cleave.viz.shell_host import draw_shell_frame

    controls = make_controls(("layer_1",))
    with _host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)
        spans: list[tuple[float, float]] = []
        bounds: list[tuple[float, float]] = []
        real = shell_navigator.drawn_row_rect

        def record(left_x):
            spans.append((imgui.get_item_rect_min().y, imgui.get_item_rect_max().y))
            pos_y = imgui.get_window_pos().y
            bounds.append((pos_y, imgui.get_style().window_padding.y))
            return real(left_x)

        panels: list[tuple[float, float]] = []
        real_title = shell_navigator._draw_navigator_title

        def title(*args):
            pos = imgui.get_window_pos()
            panels.append((pos.x, pos.y))
            real_title(*args)

        with (
            patch.object(shell_navigator, "drawn_row_rect", record),
            patch.object(shell_navigator, "_draw_navigator_title", title),
        ):
            draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)
        # The rows scroll in a child, so its top is where the first band starts.
        rows_top, pad = bounds[0]
        assert spans[0][0] == rows_top
        assert spans[-1][1] == panels[0][1] + host.nav_content_height_px - pad


def test_navigator_title_bar_sits_like_the_inspectors() -> None:
    from cleave.viz import shell_inspector_title, shell_navigator
    from cleave.viz.commands import command_context
    from cleave.viz.shell_host import draw_shell_frame

    controls = make_controls(("layer_1",))
    with _host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)
        nav: list[tuple[float, ...]] = []
        insp: list[tuple[float, ...]] = []
        real_bar = shell_navigator.paint_title_bar
        real_crumbs = shell_inspector_title._draw_crumb_links

        def bar(draw, x0, y0, x1, y1):
            pos = imgui.get_window_pos()
            nav.append((x0 - pos.x, y0 - pos.y, y1 - pos.y))
            real_bar(draw, x0, y0, x1, y1)

        def crumbs(title, targets, text_x, space_w, clip, band):
            pos = imgui.get_window_pos()
            insp.append((clip[0] - pos.x, band[0] - pos.y, band[1] - pos.y))
            return real_crumbs(title, targets, text_x, space_w, clip, band)

        with (
            patch.object(shell_navigator, "paint_title_bar", bar),
            patch.object(shell_inspector_title, "_draw_crumb_links", crumbs),
        ):
            draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)
        assert nav and nav == insp


def _click_navigator_title(controls) -> bool:
    """Click the project name as it draws. Returns whether it drew as a link."""
    from cleave.viz import shell_navigator
    from cleave.viz.commands import command_context
    from cleave.viz.shell_host import draw_shell_frame

    boxes: list[tuple[float, float, float, float]] = []
    real = shell_navigator.box_button

    def record(item_id, box, **kwargs):
        boxes.append(box)
        return real(item_id, box, **kwargs)

    with _host() as host, patch.object(shell_navigator, "box_button", record):
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)

        def frame() -> None:
            draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)

        frame()
        frame()
        if not boxes:
            return False
        x, y, w, h = boxes[-1]
        pos = (int(x + w / 2), int(y + h / 2))
        host.process_event(_motion(pos))
        frame()
        frame()
        assert requested_pointer() is PointerShape.HAND
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, pos))
        frame()
        host.process_event(_button(pygame.MOUSEBUTTONUP, pos))
        frame()
    return True


def test_click_on_an_unsaved_project_name_asks_to_save() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].opacity_pct -= 10
    assert controls.config_dirty
    assert _click_navigator_title(controls)
    view = controls.modal_host.view_state()
    assert view is not None and view.message == "Save project"
    assert controls.config_dirty
    controls.modal_host.activate_option(0)
    assert not controls.config_dirty


def test_project_name_is_no_link_when_there_is_nothing_to_save() -> None:
    controls = make_controls(("layer_1",))
    assert not controls.config_dirty
    assert not _click_navigator_title(controls)
    assert not controls.modal_host.active


def test_navigator_height_follows_rows_opened_before_the_next_draw() -> None:
    from cleave.viz.commands import command_context
    from cleave.viz.shell_host import draw_shell_frame

    controls = make_controls(("layer_1",))
    with _host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)
        controls.shell_focus.nav_expanded.clear()
        draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)
        closed = host.nav_content_height_px
        controls.shell_focus.nav_expanded.add("post_fx")
        predicted = host.nav_content_height_px
        assert predicted > closed
        draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)
        assert predicted - host.nav_content_height_px in (0, 1)


def test_curation_navigator_fits_back_to_editor_under_the_rows() -> None:
    from cleave.viz import shell_navigator
    from cleave.viz.commands import command_context
    from cleave.viz.shell_host import draw_shell_frame

    controls = make_controls(("layer_1",))
    controls.session.settings.editor_mode = "preset_curation"
    with _host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)
        buttons: list[tuple[str, float, float]] = []
        tops: list[float] = []
        real = shell_navigator.draw_button

        def record(label, **kwargs):
            pressed = real(label, **kwargs)
            buttons.append(
                (
                    label,
                    imgui.get_item_rect_max().y,
                    imgui.get_style().window_padding.y,
                )
            )
            return pressed

        real_title = shell_navigator._draw_navigator_title

        def title(*args):
            tops.append(imgui.get_window_pos().y)
            real_title(*args)

        with (
            patch.object(shell_navigator, "draw_button", record),
            patch.object(shell_navigator, "_draw_navigator_title", title),
        ):
            draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)
            measured = host.nav_content_height_px
            draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)
        assert host.nav_content_height_px == measured
        label, bottom, pad = buttons[-1]
        assert label.startswith("Back to editor##")
        assert abs(bottom - (tops[-1] + measured - pad)) <= 1.0


def test_navigator_has_no_back_to_editor_outside_curation() -> None:
    from cleave.viz import shell_navigator
    from cleave.viz.commands import command_context
    from cleave.viz.shell_host import draw_shell_frame

    controls = make_controls(("layer_1",))
    with _host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)
        with patch.object(shell_navigator, "draw_button") as button:
            draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)
        button.assert_not_called()


def test_back_to_editor_press_runs_the_command() -> None:
    from cleave.viz import shell_navigator
    from cleave.viz.commands import command_context
    from cleave.viz.shell_host import draw_shell_frame

    controls = make_controls(("layer_1",))
    controls.session.settings.editor_mode = "preset_curation"
    with _host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)
        with (
            patch.object(
                shell_navigator,
                "draw_button",
                side_effect=lambda *_a, **_k: imgui.dummy(imgui.ImVec2(1.0, 1.0)) or True,
            ),
            patch.object(shell_navigator, "run_inspector_command") as run,
        ):
            draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)
        run.assert_called_once_with(controls, "view.back_to_editor")


def test_chrome_contains_open_help_column() -> None:
    with _host() as host:
        layout = ShellLayout.compute(
            1280, 720, 23, 0, help_width=DEFAULT_HELP_WIDTH
        )
        host.set_layout(layout)
        x, y, w, h = layout.help
        assert host._chrome_contains(x + w / 2, y + h / 2)
        closed = ShellLayout.compute(1280, 720, 23, 0, help_width=0)
        host.set_layout(closed)
        vx, vy, vw, vh = closed.visualiser
        assert not host._chrome_contains(vx + vw / 2, vy + vh / 2)


def test_clicks_outside_a_splitter_still_reach_imgui() -> None:
    with _host() as host:
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, (100, 100)))
        assert host.imgui.queued_buttons == [(0, True)]
        assert host.insp_width is None


def test_theme_exports_hover_role() -> None:
    from cleave.viz.theme import palette

    assert isinstance(palette().hover, tuple)
    assert len(palette().hover) == 3
    assert all(type(channel) is int for channel in palette().hover)
    assert type(palette().hover_bg_alpha) is int
    assert 0 < palette().hover_bg_alpha <= 255


def _rect_center(rect: tuple[int, int, int, int]) -> tuple[int, int]:
    x, y, w, h = rect
    return (x + w // 2, y + max(h, 1) // 2)


def _open_strip_layout() -> ShellLayout:
    return ShellLayout.compute(1280, 720, 23, 80)


def _click(host: ShellHost, pos: tuple[int, int]) -> None:
    host.process_event(_button(pygame.MOUSEBUTTONDOWN, pos))


def test_click_in_timeline_rect_sets_timeline_region() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    controls.session.timeline.focus_row = 1
    with _host() as host:
        host.context.controls = controls
        layout = _open_strip_layout()
        host.set_layout(layout)

        _click(host, _rect_center(layout.timeline))

        assert controls.shell_focus.region is ShellRegion.TIMELINE
        assert controls.session.timeline.panel_open is True
        assert controls.focus_cursor == TimelineFocus(1)
        assert host.imgui.queued_buttons == [(0, True)]


def test_click_in_navigator_sets_navigator_and_keeps_strip_open() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    controls.set_shell_region(ShellRegion.TIMELINE)
    with _host() as host:
        host.context.controls = controls
        layout = _open_strip_layout()
        host.set_layout(layout)

        _click(host, _rect_center(layout.navigator))

        assert controls.shell_focus.region is ShellRegion.NAVIGATOR
        assert controls.session.timeline.panel_open is True


def test_click_in_inspector_sets_inspector_and_keeps_strip_open() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    controls.set_shell_region(ShellRegion.TIMELINE)
    with _host() as host:
        host.context.controls = controls
        layout = _open_strip_layout()
        host.set_layout(layout)

        _click(host, _rect_center(layout.inspector))

        assert controls.shell_focus.region is ShellRegion.INSPECTOR
        assert controls.session.timeline.panel_open is True


def test_click_in_help_leaves_the_region() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    controls.set_shell_region(ShellRegion.TIMELINE)
    controls.set_timeline_focus_row(1)
    controls.session.help_visible = True
    with _host() as host:
        host.context.controls = controls
        layout = ShellLayout.compute(
            1280, 720, 23, 80, help_width=DEFAULT_HELP_WIDTH
        )
        host.set_layout(layout)

        _click(host, _rect_center(layout.help))

        assert controls.shell_focus.region is ShellRegion.TIMELINE
        assert controls.focus_cursor == TimelineFocus(1)
        assert controls.session.timeline.panel_open is True
        assert controls.session.help_visible is True
        assert host.imgui.queued_buttons == [(0, True)]


def test_click_in_visualiser_focuses_the_preview() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    controls.set_shell_region(ShellRegion.TIMELINE)
    with _host() as host:
        host.context.controls = controls
        layout = _open_strip_layout()
        host.set_layout(layout)

        _click(host, _rect_center(layout.visualiser))
        assert controls.shell_focus.region is ShellRegion.PREVIEW
        assert controls.session.timeline.panel_open is True


def test_click_in_menu_or_transport_does_not_change_region() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    controls.set_shell_region(ShellRegion.TIMELINE)
    with _host() as host:
        host.context.controls = controls
        layout = _open_strip_layout()
        host.set_layout(layout)

        _click(host, _rect_center(layout.menu))
        assert controls.shell_focus.region is ShellRegion.TIMELINE
        assert controls.session.timeline.panel_open is True

        _click(host, _rect_center(host.transport_rect))
        assert controls.shell_focus.region is ShellRegion.TIMELINE
        assert controls.session.timeline.panel_open is True


def test_splitter_hit_zone_is_six_pixels() -> None:
    assert SPLITTER_HIT_PX == 6
    layout = ShellLayout.compute(1280, 720, 23, 0, navigator_side="left")
    edge = layout.navigator[0] + layout.navigator[2]
    assert splitter_hit(layout, edge - 3, 100) == "insp"
    assert splitter_hit(layout, edge + 2, 100) == "insp"
    assert splitter_hit(layout, edge - 4, 100) is None
    assert splitter_hit(layout, edge + 3, 100) is None
    assert splitter_hit(layout, edge, 10) is None
    assert splitter_hit(layout, edge, layout.inspector[1] + 4) == "insp"


def _nav_boundary(host: ShellHost) -> tuple[int, int]:
    layout = host.layout
    assert layout is not None
    return (layout.navigator[0] + layout.navigator[2] // 2, layout.inspector[1])


def test_nav_splitter_drag_sets_and_persists_navigator_height() -> None:
    with _host() as host:
        x, y = _nav_boundary(host)
        top = host.layout.navigator[1]
        host.process_event(_motion((x, y)))
        assert _gesture_pointer(host) is PointerShape.RESIZE_NS
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, (x, y)))
        assert host.imgui.queued_buttons == []
        host.process_event(_motion((x + 30, top + 300)))
        assert host.navigator_height == 300
        assert host.insp_width is None
        host.process_event(_button(pygame.MOUSEBUTTONUP, (x + 30, top + 300)))
        host.context.controls.settings.set_navigator_height.assert_called_once_with(300)
        host.context.controls.settings.set_shell_column_widths.assert_not_called()
        assert host.navigator_height is None
        assert host.splitters.active is None


def test_nav_splitter_under_one_pixel_does_not_persist() -> None:
    with _host() as host:
        x, y = _nav_boundary(host)
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, (x, y)))
        host.process_event(_button(pygame.MOUSEBUTTONUP, (x + 40, y)))
        host.context.controls.settings.set_navigator_height.assert_not_called()
        assert host.splitters.active is None


def test_timeline_splitter_drag_sets_and_persists_band_height() -> None:
    with _host() as host:
        host.set_layout(_open_strip_layout())
        top = host.layout.timeline[1]
        host.process_event(_motion((640, top)))
        assert _gesture_pointer(host) is PointerShape.RESIZE_NS
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, (640, top)))
        assert host.imgui.queued_buttons == []
        host.process_event(_motion((640, 420)))
        assert host.timeline_height == 300
        host.process_event(_button(pygame.MOUSEBUTTONUP, (640, 420)))
        host.context.controls.settings.set_timeline_height.assert_called_once_with(300)
        host.context.controls.settings.set_navigator_height.assert_not_called()
        assert host.timeline_height is None
        assert host.splitters.active is None


def test_timeline_splitter_below_the_fit_saves_fit_to_rows() -> None:
    with _host() as host:
        host.set_layout(_open_strip_layout())
        top = host.layout.timeline[1]
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, (640, top)))
        host.process_event(_button(pygame.MOUSEBUTTONUP, (640, 715)))
        host.context.controls.settings.set_timeline_height.assert_called_once_with(0)


def test_timeline_splitter_keeps_a_height_shorter_than_the_rows() -> None:
    fit = timeline_band_height_px(8, line=True)
    shortest = timeline_band_min_height_px(8, line=True)
    between = (fit + shortest) // 2
    for height, saved in ((between, between), (5, shortest), (fit, 0)):
        with _host() as host:
            host.context.controls.session.layer_order = [
                POST_FX_LINE,
                *(f"layer_{n}" for n in range(1, 9)),
            ]
            host.set_layout(_open_strip_layout())
            top = host.layout.timeline[1]
            host.process_event(_button(pygame.MOUSEBUTTONDOWN, (640, top)))
            host.process_event(_button(pygame.MOUSEBUTTONUP, (640, 720 - height)))
            host.context.controls.settings.set_timeline_height.assert_called_once_with(
                saved
            )


def test_strip_pointer_gets_press_drag_and_release_in_timeline_rect() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    pointer = MagicMock()
    with _host() as host:
        host.context.controls = controls
        host.strip.pointer = pointer
        layout = _open_strip_layout()
        host.set_layout(layout)
        pos = _rect_center(layout.timeline)

        _click(host, pos)
        host.process_event(_motion((pos[0] + 30, pos[1])))
        host.process_event(_button(pygame.MOUSEBUTTONUP, pos))

        assert controls.shell_focus.region is ShellRegion.TIMELINE
        pointer.press.assert_called_once_with(
            float(pos[0]), float(pos[1]), 0, ctrl=False, shift=False
        )
        pointer.motion.assert_called_with(float(pos[0] + 30), float(pos[1]))
        pointer.release.assert_called_once()


def test_strip_pointer_ignores_clicks_outside_strip_or_when_closed() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    pointer = MagicMock()
    with _host() as host:
        host.context.controls = controls
        host.strip.pointer = pointer
        layout = _open_strip_layout()
        host.set_layout(layout)

        _click(host, _rect_center(layout.navigator))
        controls.session.timeline.panel_open = False
        _click(host, _rect_center(layout.timeline))

        pointer.press.assert_not_called()


def test_wheel_over_the_open_strip_zooms_it_and_skips_imgui() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    pointer = MagicMock()
    with _host() as host:
        host.context.controls = controls
        host.strip.pointer = pointer
        layout = _open_strip_layout()
        host.set_layout(layout)
        wheel = pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=1)

        pos = _rect_center(layout.navigator)
        host.process_event(_motion(pos))
        host.process_event(wheel)
        pointer.wheel.assert_not_called()
        assert host.imgui._wheel_y == 1.0

        pos = _rect_center(layout.timeline)
        host.process_event(_motion(pos))
        host.process_event(wheel)
        pointer.wheel.assert_called_once_with(
            float(pos[0]), float(pos[1]), 0.0, 1.0, shift=False, ctrl=False
        )
        assert host.imgui._wheel_y == 1.0


def test_middle_press_on_the_strip_pans_without_taking_the_region() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    pointer = MagicMock()
    with _host() as host:
        host.context.controls = controls
        host.strip.pointer = pointer
        layout = _open_strip_layout()
        host.set_layout(layout)
        pos = _rect_center(layout.timeline)
        region = controls.shell_focus.region

        host.process_event(_button(pygame.MOUSEBUTTONDOWN, pos, button=2))
        host.process_event(_button(pygame.MOUSEBUTTONUP, pos, button=2))

        pointer.press.assert_called_once_with(
            float(pos[0]), float(pos[1]), 2, ctrl=False, shift=False
        )
        pointer.release.assert_called_once()
        assert controls.shell_focus.region is region


def test_strip_pan_asks_for_move_and_the_scrollbar_for_left_right() -> None:
    with _host() as host:
        _strip_host(host, panning=True)
        assert _gesture_pointer(host) is PointerShape.MOVE
        _strip_host(host, scrollbar_active=True)
        assert _gesture_pointer(host) is PointerShape.RESIZE_EW
        _strip_host(host, rows_scrollbar_active=True)
        assert _gesture_pointer(host) is PointerShape.RESIZE_NS


def test_strip_pointer_cancels_when_window_loses_focus() -> None:
    pointer = MagicMock()
    with _host() as host:
        host.strip.pointer = pointer
        host.process_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        pointer.cancel.assert_called_once()


def _strip_host(
    host: ShellHost,
    *,
    hover=None,
    over_ruler=False,
    scrubbing=False,
    panning=False,
    scrollbar_active=False,
    rows_scrollbar_active=False,
    clip_gesture=None,
    marker_grabbable=False,
    row_grabbable=False,
):
    host.strip.pointer = SimpleNamespace(
        clip_gesture=clip_gesture,
        marker_grabbable=marker_grabbable,
        row_grabbable=row_grabbable,
        dragged_marker=None,
        over_ruler=over_ruler,
        scrubbing=scrubbing,
        panning=panning,
        scrollbar_active=scrollbar_active,
        rows_scrollbar_active=rows_scrollbar_active,
        hover_pressable=hover is not None and hover != ("power", 3),
    )
    host.context.controls.session = SimpleNamespace(
        layer_order=["post_fx"],
        layer_z_order=(),
        settings=SimpleNamespace(editor_mode="visualizer"),
        text=SimpleNamespace(text_layers=[]),
        timeline=SimpleNamespace(
            panel_open=True,
            enabled=True,
            strip_hover=hover,
            strip_hover_clip=None,
            strip_hover_marker=None,
            strip_hover_gap=None,
            recording=False,
            armed_slots=set(),
            locked=False,
        ),
    )
    return host


def test_strip_buttons_ask_for_the_hand_and_the_ruler_for_left_right() -> None:
    with _host() as host:
        host.imgui.process_mouse_event(_motion((640, 400)))
        _strip_host(host)
        assert _gesture_pointer(host) is PointerShape.ARROW
        _strip_host(host, hover=("record", None))
        assert _gesture_pointer(host) is PointerShape.HAND
        _strip_host(host, hover=("label", 1))
        assert _gesture_pointer(host) is PointerShape.HAND
        _strip_host(host, hover=("label", 1), row_grabbable=True)
        assert _gesture_pointer(host) is PointerShape.MOVE
        _strip_host(host, hover=("power", 3))
        assert _gesture_pointer(host) is PointerShape.ARROW
        _strip_host(host, over_ruler=True)
        assert _gesture_pointer(host) is PointerShape.RESIZE_EW
        _strip_host(host, marker_grabbable=True)
        assert _gesture_pointer(host) is PointerShape.RESIZE_EW
        _strip_host(host, hover=("power", 0), scrubbing=True)
        assert _gesture_pointer(host) is PointerShape.RESIZE_EW
        host.context.controls.session.timeline.panel_open = False
        assert _gesture_pointer(host) is PointerShape.ARROW


def test_strip_clips_ask_for_move_trim_and_roll_pointers() -> None:
    with _host() as host:
        host.imgui.process_mouse_event(_motion((640, 400)))
        _strip_host(host, clip_gesture="move")
        assert _gesture_pointer(host) is PointerShape.MOVE
        _strip_host(host, clip_gesture="trim_start")
        assert _gesture_pointer(host) is PointerShape.TRIM_START
        _strip_host(host, clip_gesture="trim_end")
        assert _gesture_pointer(host) is PointerShape.TRIM_END
        _strip_host(host, clip_gesture="roll")
        assert _gesture_pointer(host) is PointerShape.RESIZE_EW


def test_a_song_marker_shows_its_time_and_type_on_hover_and_while_dragged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cleave.song_markers import SongMarker
    from cleave.viz import shell_strip

    shown: list[str] = []
    monkeypatch.setattr(shell_strip, "show_tooltip", shown.append)
    with _host() as host:
        host.imgui.process_mouse_event(_motion((640, 400)))
        _strip_host(host)
        session = host.context.controls.session
        session.song_markers = SimpleNamespace(
            markers=[SongMarker(0.0), SongMarker(64.25, "chorus")]
        )
        _gesture_pointer(host)
        assert shown == []
        session.timeline.strip_hover_marker = 0
        _gesture_pointer(host)
        host.imgui.process_mouse_event(
            _button(pygame.MOUSEBUTTONDOWN, (640, 400))
        )
        _gesture_pointer(host)
        host.strip.pointer.dragged_marker = 1
        _gesture_pointer(host)
        assert shown == ["00:00.00", "01:04.25 chorus"]


def test_a_dialog_opened_by_a_strip_press_stays_open() -> None:
    strip = FollowingStrip()
    strip.select(MIDDLE)
    strip.editor.delete_selected(SLOT)
    modal = strip.controls.modal_host
    row = SLOTS.index(SLOT)
    x, y, w, h = strip.overlay.layout.header_button_rect(
        "follow", strip.overlay.layout.row_y(row)
    )
    left, top = strip.overlay.panel_rect[0], strip.overlay.layout.panel_y
    button = (left + x + w // 2, top + y + h // 2)
    with _host() as host:
        host.context.controls = strip.controls
        host.strip.pointer = strip.pointer
        host.set_layout(
            replace(_open_strip_layout(), timeline=strip.overlay.panel_rect)
        )
        host.imgui.set_display_size(1280, 720)
        prompts = ShellPrompts(strip.controls, modal)

        def frame() -> None:
            host.imgui.begin_frame(1.0 / 60.0)
            try:
                prompts.push(host.top_layer)
                host.top_layer.draw()
                prompts.apply()
            finally:
                host.imgui.end_frame()

        frame()
        host.process_event(_motion(button))
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, button))
        assert modal.active
        frame()
        assert modal.active
        host.process_event(_button(pygame.MOUSEBUTTONUP, button))
        frame()
        frame()
        assert modal.active
        assert not strip.layer.follow_stem

        # A new press outside the dialog still cancels it.
        host.process_event(_motion((2, 2)))
        frame()
        host.process_event(_button(pygame.MOUSEBUTTONDOWN, (2, 2)))
        frame()
        assert not modal.active
        assert not strip.layer.follow_stem


def test_modal_keeps_the_splitter_and_strip_pointers_away() -> None:
    with _host() as host:
        edge = _stack_edge(host)
        host.imgui.process_mouse_event(_motion((edge, 100)))
        _strip_host(host, hover=("play", None))
        assert _gesture_pointer(host) is PointerShape.RESIZE_EW
        host.context.controls.modal_host = SimpleNamespace(active=True)
        assert _gesture_pointer(host) is PointerShape.ARROW


def test_right_click_on_a_strip_row_opens_its_menu_and_outside_click_closes() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    pointer = MagicMock()
    pointer.open_button_menu.return_value = False
    pointer.context_menu_at.return_value = lambda: (
        ContextMenuItem("x", "Item", lambda: None),
    )
    with _host() as host:
        host.context.controls = controls
        host.strip.pointer = pointer
        layout = _open_strip_layout()
        host.set_layout(layout)
        pos = _rect_center(layout.timeline)

        host.process_event(_button(pygame.MOUSEBUTTONDOWN, pos, button=3))
        host.process_event(_button(pygame.MOUSEBUTTONUP, pos, button=3))

        assert controls.shell_focus.region is ShellRegion.TIMELINE
        pointer.context_menu_at.assert_called_once_with(
            float(pos[0]), float(pos[1])
        )
        pointer.press.assert_not_called()
        assert controls.context_menu.is_open
        assert controls.context_menu.anchor == (float(pos[0]), float(pos[1]))

        _click(host, pos)
        assert not controls.context_menu.is_open
        pointer.press.assert_not_called()


@pytest.mark.parametrize("button", (1, 3))
def test_a_second_click_on_a_menu_button_closes_its_menu(button: int) -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    menu = controls.context_menu
    pointer = MagicMock()
    with _host() as host:
        host.context.controls = controls
        host.strip.pointer = pointer
        layout = _open_strip_layout()
        host.set_layout(layout)
        pos = _rect_center(layout.timeline)

        def open_menu(x: float, y: float, *_args, **_mods) -> bool:
            menu.open_from_button(
                lambda: (ContextMenuItem("x", "Item", lambda: None),),
                lambda: (int(x) - 5, int(y) - 5, 10, 10),
            )
            return True

        pointer.press.side_effect = open_menu
        pointer.open_button_menu.side_effect = open_menu
        for is_open in (True, False, True):
            host.process_event(_button(pygame.MOUSEBUTTONDOWN, pos, button=button))
            host.process_event(_button(pygame.MOUSEBUTTONUP, pos, button=button))
            assert menu.is_open is is_open


def test_right_click_off_a_strip_row_opens_nothing() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    pointer = MagicMock()
    pointer.open_button_menu.return_value = False
    pointer.context_menu_at.return_value = None
    with _host() as host:
        host.context.controls = controls
        host.strip.pointer = pointer
        layout = _open_strip_layout()
        host.set_layout(layout)
        host.process_event(
            _button(pygame.MOUSEBUTTONDOWN, _rect_center(layout.navigator), button=3)
        )
        host.process_event(
            _button(pygame.MOUSEBUTTONDOWN, _rect_center(layout.timeline), button=3)
        )
        assert not controls.context_menu.is_open


def test_focus_context_menu_opens_at_the_focused_strip_row() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    controls.session.timeline.focus_row = 1
    pointer = MagicMock()
    pointer.row_menu_anchor.return_value = (10.0, 40.0)
    pointer.row_menu.return_value = lambda: (
        ContextMenuItem("x", "Item", lambda: None),
    )
    with _host() as host:
        host.context.controls = controls
        host.strip.pointer = pointer
        assert host.open_focus_context_menu() is False
        controls.set_shell_region(ShellRegion.TIMELINE)
        assert host.open_focus_context_menu() is True
        pointer.row_menu.assert_called_once_with(1)
        assert controls.context_menu.anchor == (10.0, 40.0)
        assert controls.context_menu.highlight == 0


def test_right_click_on_a_navigator_row_selects_it_and_opens_its_menu() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    with _host() as host:
        host.context.controls = controls
        layout = _open_strip_layout()
        host.set_layout(layout)
        x, y, w, _h = layout.navigator
        host.navigator.row_rects = {"layer:layer_2": (x, y + 10, w, 15)}
        pos = (x + w // 2, y + 15)

        host.process_event(_button(pygame.MOUSEBUTTONDOWN, pos, button=3))

        assert controls.shell_focus.selected_id == "layer:layer_2"
        assert controls.shell_focus.region is ShellRegion.NAVIGATOR
        assert controls.context_menu.is_open
        assert controls.context_menu.highlight is None

        controls.context_menu.close()
        host.process_event(
            _button(pygame.MOUSEBUTTONDOWN, (x + w // 2, y + 2), button=3)
        )
        assert not controls.context_menu.is_open
        assert controls.shell_focus.selected_id == "layer:layer_2"


def test_focus_context_menu_opens_under_the_selected_navigator_row() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    with _host() as host:
        host.context.controls = controls
        controls.navigator.select("layer:layer_1")
        assert host.open_focus_context_menu() is False
        host.navigator.row_rects = {"layer:layer_1": (4, 60, 200, 20)}
        assert host.open_focus_context_menu() is True
        assert controls.context_menu.anchor == (4.0, 80.0)
        assert controls.context_menu.highlight == 0


def _preset_item_row(index: int) -> InspectorRow:
    return InspectorRow(
        descriptor=RowDescriptor(
            RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=index
        ),
        is_heading=False,
        depth=0,
        navigable=True,
    )


def test_right_click_on_a_preset_list_row_focuses_it_and_opens_its_menu() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].preset_list = entries("/tmp/a.milk", "/tmp/b.milk")
    with _host() as host:
        host.context.controls = controls
        layout = _open_strip_layout()
        host.set_layout(layout)
        x, y, w, _h = layout.inspector
        row = _preset_item_row(1)
        host.inspector.row_rects = {row.descriptor: ((x, y + 10, w, 15), row)}

        host.process_event(
            _button(pygame.MOUSEBUTTONDOWN, (x + w // 2, y + 15), button=3)
        )

        assert controls.shell_focus.region is ShellRegion.INSPECTOR
        assert controls.shell_focus.inspector_cursor == row.descriptor
        assert controls.context_menu.is_open

        controls.context_menu.close()
        host.process_event(
            _button(pygame.MOUSEBUTTONDOWN, (x + w // 2, y + 2), button=3)
        )
        assert not controls.context_menu.is_open


def test_focus_context_menu_opens_under_the_focused_preset_list_row() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].preset_list = entries("/tmp/a.milk")
    with _host() as host:
        host.context.controls = controls
        row = _preset_item_row(0)
        controls.set_shell_region(ShellRegion.INSPECTOR)
        controls.shell_focus.inspector_cursor = row.descriptor
        assert host.open_focus_context_menu() is False
        host.inspector.row_rects = {row.descriptor: ((4, 300, 200, 20), row)}
        assert host.open_focus_context_menu() is True
        assert controls.context_menu.anchor == (4.0, 320.0)


def test_one_frame_builds_the_navigator_once_for_every_panel(monkeypatch) -> None:
    from cleave.viz import (
        navigator,
        navigator_controls,
        shell_inspector_title,
        shell_navigator,
    )
    from cleave.viz.commands import command_context
    from cleave.viz.shell_host import draw_shell_frame

    builds: list[bool] = []
    real = navigator.build_navigator

    def counted(session, expanded=None, **kwargs):
        builds.append(expanded is navigator._EVERY_ID)
        return real(session, expanded, **kwargs)

    for module in (
        navigator,
        navigator_controls,
        shell_inspector_title,
        shell_navigator,
    ):
        monkeypatch.setattr(module, "build_navigator", counted)

    controls = make_controls(("layer_1", "layer_2"))
    with _host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)
        draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)
        builds.clear()
        ctx = command_context(controls)
        # One build with every node open, for the page history targets.
        assert builds == [True]
        builds.clear()
        draw_shell_frame(host, MenuBarState(), ctx, 1 / 60)
        # One build of the visible rows, shared by the navigator and inspector.
        assert builds == [False]


@pytest.mark.parametrize("mode", ["stack", "split"])
def test_mixer_page_draws_its_cards_and_output_in_either_layout(monkeypatch, mode) -> None:
    from cleave.viz.commands import command_context
    from cleave.viz.mixer_meters import MeterReading, OutputReading
    from cleave.viz.shell_host import draw_shell_frame

    controls = make_controls(("layer_1", "layer_2"))
    controls.session.layout.mode = mode
    controls.navigator.select("mixer")
    output = OutputReading(
        light=0.6,
        light_peak=0.8,
        hot_fraction=0.05,
        hot_until=float("inf"),
        drive=None if mode == "split" else 0.7,
        threshold=0.5,
        cut=None if mode == "split" else 0.3,
        cut_figure=0.3,
        shares=(("layer_1", 0.4), ("layer_2", 0.6)) if mode == "split" else None,
    )
    reading = MeterReading(audio=0.5, light=0.3, light_peak=0.5, limiter_cut=0.15)
    monkeypatch.setattr(controls.mixer_meters, "output", lambda: output)
    monkeypatch.setattr(controls.mixer_meters, "reading", lambda _slot: reading)
    with _host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)
        ctx = command_context(controls)
        draw_shell_frame(host, MenuBarState(), ctx, 1 / 60)
        draw_shell_frame(host, MenuBarState(), ctx, 1 / 60)
    assert controls.shell_focus.selected_id == "mixer"
