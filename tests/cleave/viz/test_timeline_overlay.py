"""Tests for the bottom timeline strip overlay."""

from __future__ import annotations

from dataclasses import replace

import pygame
import pytest

from cleave.viz.clip_selection import ClipSelection
from cleave.config_schema.layers import DEFAULT_LAYER_SLOTS
from tests.support.config import TEST_LAYER_STEMS
from tests.support.text_cards import text_clip
from cleave.stems import FOUR_STEM_NAMES
from cleave.layer_names import LAYER_NAME_MAX
from cleave.timeline import (
    LEVEL_EPS,
    SlotCue,
    TimelineFadeGroup,
    TimelineLane,
    canonicalize,
    lane_level_at,
    lane_level_segments,
)
from cleave.viz.icon_button import icon_gap, transport_button_gap
from cleave.viz.material_icons import (
    DRAG_INDICATOR_GLYPH,
    material_font,
    visibility_icon_slot_width,
)
from cleave.viz.overlay_primitives import overlay_font
from cleave.viz.row_present_renderers import render_drag_handle
from cleave.viz.theme import (
    line_margin_px,
    palette,
    set_ui_scale_percent,
    timeline_ui_metrics,
    tuning_ui_metrics,
    ui_scale_percent,
)
from cleave.viz.timeline_overlay import TimelineOverlay
from cleave.viz.timeline_strip_flash import (
    REC_FLASH_MS,
    ARM_FLASH_DURATION_MS,
    ARM_FLASH_HALF_MS,
    PLAYHEAD_FLASH_MS,
    SELECTED_CLIP_FLASH_DURATION_MS,
    SELECTED_CLIP_FLASH_HALF_MS,
    arm_button_lit,
    arm_flash_active,
    arm_flash_visible,
    playhead_color,
    playhead_flash_bright,
    prune_expired_arm_flashes,
    prune_expired_selected_clip_flash,
    rec_flash_visible,
    selected_clip_flash_active,
    selected_clip_flash_bright,
    selected_clip_flash_color,
)
from cleave.viz.timeline_strip_layout import (
    ROW_HEADER_BUTTONS,
    grid_button_width,
    drag_dots_left,
    drag_handle_width,
    header_button_x,
    header_buttons_width,
    layer_name_label,
    layer_name_width,
    layer_num_label,
    text_num_label,
    playhead_x,
    row_header_target_at,
    row_prefix_width,
    timeline_band_height_px,
    timeline_band_min_height_px,
    time_to_x,
)
from cleave.viz.timeline_strip_live import (
    SELECTED_CLIP_FLASH_OUTLINE_WIDTH,
    SELECTED_CLIP_FLASH_TICK_WIDTH,
)
from cleave.viz.timeline_strip_state import (
    TextRow,
    TimelineViewState,
    bar_level_breakpoints_for_row,
    bar_tick_times_for_row,
    clip_breakpoints,
    cue_times_for_stem,
)
from cleave.viz.timeline_strip_static import (
    CLIP_HANDLE_WIDTH,
    SELECTED_CLIP_OUTLINE_WIDTH,
)
from tests.support.timeline import (
    make_lane,
    strip_view_state,
    with_text_rows,
)


def _draw(
    overlay: TimelineOverlay,
    surface: pygame.Surface,
    state: TimelineViewState,
) -> None:
    overlay.draw(surface, state)


def test_row_prefix_width_includes_header_buttons() -> None:
    pygame.init()
    font = overlay_font(timeline_ui_metrics().font_size)
    layer_num_w = font.render(layer_num_label(4), True, (255, 255, 255)).get_width()
    abbrev_w = font.render(layer_name_label("Drums"), True, (255, 255, 255)).get_width()
    row_h = 20
    slot_w = visibility_icon_slot_width(row_h)
    assert slot_w == row_h
    assert row_prefix_width(layer_num_w, abbrev_w, row_h, padding=8) == (
        drag_handle_width()
        + layer_num_w
        + abbrev_w
        + header_buttons_width(slot_w)
        + 8
    )


def test_row_header_target_at_maps_each_column() -> None:
    padding, label_w, slot_w = 8, 40, 20
    def at(x: float):
        return row_header_target_at(
            x, padding=padding, label_width=label_w, slot_w=slot_w
        )
    assert at(padding - 1) is None
    assert at(padding) == "label"
    assert at(padding + label_w - 1) == "label"
    gap = int(icon_gap())
    for index, target in enumerate(ROW_HEADER_BUTTONS):
        left = padding + label_w + index * (slot_w + gap)
        assert at(left) == target
        assert at(left + slot_w - 1) == target
        assert header_button_x(target, padding=padding, label_width=label_w, slot_w=slot_w) == left
        if gap and index < len(ROW_HEADER_BUTTONS) - 1:
            assert at(left + slot_w) is None
    assert at(padding + label_w + header_buttons_width(slot_w)) is None
    assert ROW_HEADER_BUTTONS == ("arm", "follow", "solo", "power")


def test_a_takes_number_button_starts_after_the_drag_handle() -> None:
    def at(x: float):
        return row_header_target_at(
            x, padding=8, label_width=60, slot_w=20, handle_width=10, number_width=15
        )

    assert [at(x) for x in (8, 17, 18, 32, 33)] == [
        "label", "label", "number", "number", "label"
    ]


@pytest.mark.parametrize(("locked", "role"), [(False, "muted"), (True, "locked")])
def test_every_row_has_a_drag_handle_in_front_of_its_number(
    locked: bool, role: str
) -> None:
    pygame.init()
    texts = (TextRow("text_layer:1", "Text", True),)
    state = with_text_rows(strip_view_state(focus_row=9), texts)
    if locked:
        state = replace(state, locked_rows=frozenset(state.row_keys))
    surface, overlay = _header_snapshot(state)
    layout, panel = overlay.layout, overlay.panel_rect
    for row in range(layout.row_count):
        top = panel[1] + layout.row_y(row)
        assert any(
            surface.get_at((panel[0] + x, y))[:3] == getattr(palette(), role)
            for x in range(layout.padding, layout.number_x)
            for y in range(top, top + layout.row_h)
        )


def test_the_drag_dots_are_the_size_of_the_navigators_text() -> None:
    pygame.init()
    width = drag_handle_width() - drag_dots_left()
    icon = render_drag_handle(color=(255, 255, 255), width=width, line_height=40)
    dots = material_font(tuning_ui_metrics().font_size).render(
        DRAG_INDICATOR_GLYPH, True, (255, 255, 255)
    )
    assert icon.get_bounding_rect().size == dots.get_bounding_rect().size


def test_layer_num_width_probe_scales_with_eight_layers() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    order = [f"layer_{i}" for i in range(1, 9)]
    _draw(overlay, surface, strip_view_state(layer_z_order=order))

    font = overlay_font(timeline_ui_metrics().font_size)
    expected = font.render(layer_num_label(8), True, (255, 255, 255)).get_width()
    assert overlay._layer_num_width == expected


def test_bar_runs_from_header_buttons_to_right_padding() -> None:
    pygame.init()
    padding = 8
    overlay = TimelineOverlay(padding=padding)
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, strip_view_state())

    panel = overlay.panel_rect
    bar_layout = overlay.bar_layout
    assert panel is not None
    assert bar_layout is not None
    panel_w = panel[2]
    bar_left, bar_width = bar_layout
    row_h = overlay.row_layout[0][4]

    assert bar_left == padding + row_prefix_width(
        overlay._layer_num_width,
        overlay._name_width,
        row_h,
        padding=padding,
    )
    assert bar_left + bar_width == panel_w - padding


def test_armed_bg_matches_solo_bg() -> None:
    assert palette().armed_bg == palette().solo_bg


def test_rec_flash_visible_alternates_every_500ms() -> None:
    assert rec_flash_visible(0) is True
    assert rec_flash_visible(499) is True
    assert rec_flash_visible(500) is False
    assert rec_flash_visible(999) is False
    assert rec_flash_visible(1000) is True


def test_playhead_flash_alternates_color() -> None:
    half = PLAYHEAD_FLASH_MS
    assert playhead_flash_bright(0) is True
    assert playhead_flash_bright(half - 1) is True
    assert playhead_flash_bright(half) is False
    assert playhead_flash_bright(half * 2 - 1) is False
    assert playhead_flash_bright(half * 2) is True
    assert playhead_color(0) == palette().playhead_flash
    assert playhead_color(half) == palette().playhead


def test_arm_flash_visible_blinks_twice() -> None:
    start = 1000
    flash = {"layer_1": start}
    assert arm_flash_active(flash, "layer_1", ticks_ms=start) is True
    assert arm_flash_visible(flash, "layer_1", ticks_ms=start) is True
    assert arm_flash_visible(flash, "layer_1", ticks_ms=start + ARM_FLASH_HALF_MS - 1) is True
    assert arm_flash_visible(flash, "layer_1", ticks_ms=start + ARM_FLASH_HALF_MS) is False
    assert arm_flash_visible(flash, "layer_1", ticks_ms=start + ARM_FLASH_HALF_MS * 2) is True
    assert arm_flash_visible(flash, "layer_1", ticks_ms=start + ARM_FLASH_HALF_MS * 3) is False
    assert arm_flash_active(
        flash, "layer_1", ticks_ms=start + ARM_FLASH_DURATION_MS - 1
    ) is True
    assert arm_flash_active(
        flash, "layer_1", ticks_ms=start + ARM_FLASH_DURATION_MS
    ) is False


def test_prune_expired_arm_flashes() -> None:
    flash = {"layer_1": 0, "layer_2": 1000}
    prune_expired_arm_flashes(flash, ticks_ms=ARM_FLASH_DURATION_MS)
    assert flash == {"layer_2": 1000}
    prune_expired_arm_flashes(flash, ticks_ms=1000 + ARM_FLASH_DURATION_MS)
    assert flash == {}


def test_arm_button_lit_prefers_arm_flash_over_steady_armed() -> None:
    start = 5000
    flash = {"layer_1": start}
    off_tick = start + ARM_FLASH_HALF_MS
    assert arm_button_lit(
        armed=True,
        recording=False,
        flash_starts=flash,
        slot="layer_1",
        ticks_ms=off_tick,
    ) is False
    assert arm_button_lit(
        armed=True,
        recording=False,
        flash_starts={},
        slot="layer_1",
        ticks_ms=off_tick,
    ) is True


def test_disarm_flash_lights_the_arm_button_on_phase(monkeypatch) -> None:
    start = 5000
    monkeypatch.setattr("pygame.time.get_ticks", lambda: start + 10)
    pygame.init()
    overlay = TimelineOverlay()
    state = strip_view_state(
        armed_slots=set(),
        arm_flash_start_ms={"layer_2": start},
        focus_row=1,
    )
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, state)

    bass_layout = next(row for row in overlay.row_layout if row[5] == "layer_2")
    _, _, row_y, _, row_h, _ = bass_layout
    flash_on = _arm_bg_pixel(surface, overlay, row_y, row_h)

    monkeypatch.setattr("pygame.time.get_ticks", lambda: start + ARM_FLASH_HALF_MS + 10)
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, state)
    flash_off = _arm_bg_pixel(surface, overlay, row_y, row_h)

    assert flash_on[0] > flash_off[0] + 40
    assert flash_on[0] > 150


def _set_rec_flash(monkeypatch, visible: bool) -> None:
    """Pin the clock to the lit or dark half of the REC blink."""
    monkeypatch.setattr(
        "pygame.time.get_ticks", lambda: 0 if visible else REC_FLASH_MS
    )


def _header_x(overlay: TimelineOverlay, target: str) -> int:
    layout = overlay.layout
    assert layout is not None
    return header_button_x(
        target,
        padding=overlay._padding,
        label_width=layout.label_width,
        slot_w=layout.slot_w,
    )


def _header_bg_pixel(
    surface: pygame.Surface,
    overlay: TimelineOverlay,
    target: str,
    row_y: int,
    row_h: int,
) -> tuple[int, ...]:
    """A pixel at the top-left corner of a header button's box, clear of its glyph."""
    panel = overlay.panel_rect
    assert panel is not None
    panel_x, panel_y, _, _ = panel
    layout = overlay.layout
    assert layout is not None
    sample_x = panel_x + _header_x(overlay, target) + 1
    sample_y = panel_y + row_y + (row_h - layout.slot_w) // 2 + 1
    return surface.get_at((sample_x, sample_y))[:3]


def _arm_bg_pixel(surface: pygame.Surface, overlay: TimelineOverlay, row_y: int, row_h: int) -> tuple[int, ...]:
    return _header_bg_pixel(surface, overlay, "arm", row_y, row_h)


def test_armed_recording_arm_button_flashes_with_rec(monkeypatch) -> None:
    _set_rec_flash(monkeypatch, True)
    pygame.init()
    overlay = TimelineOverlay()
    state = strip_view_state(armed_slots={"layer_2"}, recording=True, focus_row=0, submenu_focused=True)
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, state)

    bass_layout = next(row for row in overlay.row_layout if row[5] == "layer_2")
    _, _, row_y, _, row_h, _ = bass_layout
    flash_on = _arm_bg_pixel(surface, overlay, row_y, row_h)

    _set_rec_flash(monkeypatch, False)
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, state)
    flash_off = _arm_bg_pixel(surface, overlay, row_y, row_h)

    assert flash_on[0] > flash_off[0] + 40
    assert flash_on[0] > 150


def test_armed_not_recording_arm_button_always_red() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    armed_state = strip_view_state(armed_slots={"layer_2"}, recording=False, focus_row=0)
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, armed_state)

    bass_layout = next(row for row in overlay.row_layout if row[5] == "layer_2")
    _, _, row_y, _, row_h, _ = bass_layout
    armed_color = _arm_bg_pixel(surface, overlay, row_y, row_h)

    _draw(overlay, surface, strip_view_state(armed_slots=set(), recording=False, focus_row=0))
    unarmed_color = _arm_bg_pixel(surface, overlay, row_y, row_h)

    assert armed_color[0] > unarmed_color[0] + 40
    assert armed_color[0] > 150


def test_armed_stem_label_uses_highlight() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    state = strip_view_state(armed_slots={"layer_2"}, recording=False, focus_row=0)
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, state)

    bass_layout = next(row for row in overlay.row_layout if row[5] == "layer_2")
    _, _, row_y, _, row_h, _ = bass_layout
    panel = overlay.panel_rect
    assert panel is not None
    panel_x, panel_y, _, _ = panel
    abbrev_x = overlay.layout.name_x
    left = panel_x + abbrev_x
    top = panel_y + row_y
    found_highlight = any(
        surface.get_at((x, y))[:3] == palette().highlight
        for y in range(top, top + row_h)
        for x in range(left, left + overlay._name_width)
    )
    assert found_highlight


def _number_bg(surface: pygame.Surface, overlay: TimelineOverlay, row: int) -> tuple:
    layout, panel = overlay.layout, overlay.panel_rect
    x, y, w, _ = layout.number_button_rect(layout.row_y(row))
    return tuple(surface.get_at((panel[0] + x + w // 2, panel[1] + y + 1)))


def test_the_number_is_a_button_only_on_rows_in_a_take() -> None:
    pygame.init()

    def draw(**kwargs) -> tuple[pygame.Surface, TimelineOverlay]:
        return _header_snapshot(strip_view_state(focus_row=2, **kwargs))

    take = {
        "armed_slots": {"layer_2"},
        "recording": True,
        "record_baseline": {"layer_2": True},
    }
    plain, overlay = draw(armed_slots={"layer_2"})
    hidden, _ = draw(**take)
    shown, live = draw(showing_slots={"layer_2"}, **take)
    # Lit while the layer shows, framed while it does not, bare elsewhere.
    assert _number_bg(shown, live, 1)[:3] == palette().nav_on_bg
    assert _number_bg(hidden, live, 1) != _number_bg(shown, live, 1)
    assert _number_bg(shown, live, 0) == _number_bg(plain, overlay, 0)

    def target_at(strip: TimelineOverlay) -> str | None:
        x, y, w, h = strip.layout.number_button_rect(strip.layout.row_y(1))
        px, py, _, _ = strip.panel_rect
        return strip.hit_at(px + x + w // 2, py + y + h // 2).target

    assert target_at(live) == "number"
    assert target_at(overlay) == "label"


def test_power_is_lit_while_the_layer_is_on() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, strip_view_state(enabled_slots={"layer_2"}, focus_row=2))
    rows = {row[5]: row for row in overlay.row_layout}
    _, _, row_y, _, row_h, _ = rows["layer_2"]
    assert _header_bg_pixel(surface, overlay, "power", row_y, row_h) == palette().nav_on_bg
    _, _, row_y, _, row_h, _ = rows["layer_1"]
    assert _header_bg_pixel(surface, overlay, "power", row_y, row_h) != palette().nav_on_bg


def _header_snapshot(state: TimelineViewState) -> tuple[pygame.Surface, TimelineOverlay]:
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, state)
    return surface, overlay


def _row_header_pixels(surface: pygame.Surface, overlay: TimelineOverlay, row: int) -> list:
    panel = overlay.panel_rect
    assert panel is not None
    _, _, row_y, _, row_h, _ = overlay.row_layout[row]
    bar_left, _ = overlay.bar_layout
    y = panel[1] + row_y + row_h // 2
    return [surface.get_at((panel[0] + x, y)) for x in range(overlay._padding, bar_left)]


@pytest.mark.parametrize(
    ("target", "locked", "washed"),
    [("label", False, True), ("label", True, False), ("number", False, False)],
)
def test_a_hovered_label_draws_a_wash_while_its_row_can_be_dragged(
    target: str, locked: bool, washed: bool
) -> None:
    pygame.init()

    def draw(**kwargs):
        state = strip_view_state(focus_row=1, **kwargs)
        state.locked_rows = frozenset(("layer_1",) if locked else ())
        return _header_snapshot(state)

    plain, overlay = draw()
    hovered, _ = draw(hover_row_target=(target, 0))
    same = _row_header_pixels(hovered, overlay, 0) == _row_header_pixels(plain, overlay, 0)
    assert same is not washed


@pytest.mark.parametrize("on", (True, False))
def test_hovered_buttons_draw_a_wash(on: bool) -> None:
    pygame.init()
    enabled = {"layer_1"} if on else set()

    def draw(**kwargs):
        return _header_snapshot(
            strip_view_state(focus_row=1, enabled_slots=enabled, **kwargs)
        )

    plain, overlay = draw()
    _, _, row_y, _, row_h, _ = overlay.row_layout[0]
    for target in ("arm", "follow", "solo", "power"):
        hovered, _ = draw(hover_row_target=(target, 0))
        assert _header_bg_pixel(hovered, overlay, target, row_y, row_h) != (
            _header_bg_pixel(plain, overlay, target, row_y, row_h)
        )


def test_only_the_corner_buttons_are_framed_at_rest() -> None:
    pygame.init()
    state = strip_view_state(focus_row=1)
    state.paused = True
    surface, overlay = _header_snapshot(state)
    panel, layout = overlay.panel_rect, overlay.layout
    assert panel is not None and layout is not None
    border = palette().button_border
    for x, y, w, h in layout.transport_rects():
        y += panel[1] - layout.badge_reserve
        assert surface.get_at((panel[0] + x, y))[:3] == border
        assert surface.get_at((panel[0] + x + w - 1, y + h - 1))[:3] == border
    for target in ("arm", "follow", "solo", "power"):
        x, y, _, _ = layout.header_button_rect(target, layout.row_y(0))
        assert surface.get_at((panel[0] + x, panel[1] + y))[:3] != border


def test_corner_buttons_sit_the_transport_gap_apart() -> None:
    pygame.init()
    _, overlay = _header_snapshot(strip_view_state())
    assert overlay.layout is not None
    play, record, grid = overlay.layout.transport_rects()
    assert record[0] - (play[0] + play[2]) == transport_button_gap()
    assert grid[0] - (record[0] + record[2]) == transport_button_gap()
    assert record[0] == overlay.layout.header_button_x("arm")


@pytest.mark.parametrize("percent", [100, 150])
def test_grid_button_width_is_the_corner_buttons(percent: int) -> None:
    pygame.init()
    before = ui_scale_percent()
    set_ui_scale_percent(percent)
    try:
        _, overlay = _header_snapshot(strip_view_state())
        assert overlay.layout is not None
        assert overlay.layout.transport_rects()[2][2] == grid_button_width()
    finally:
        set_ui_scale_percent(before)


def test_solo_row_lights_its_solo_button() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, strip_view_state(solo_slot="layer_2", focus_row=0))
    rows = {row[5]: row for row in overlay.row_layout}
    _, _, row_y, _, row_h, _ = rows["layer_2"]
    assert _header_bg_pixel(surface, overlay, "solo", row_y, row_h) == palette().solo_bg
    _, _, row_y, _, row_h, _ = rows["layer_1"]
    assert _header_bg_pixel(surface, overlay, "solo", row_y, row_h) != palette().solo_bg


def test_recording_baseline_does_not_draw_cue_tick() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    state = strip_view_state(
        lanes={"layer_1": make_lane(False)},
        position_sec=10.0,
        armed_slots={"layer_1"},
        recording=True,
        record_start_sec=10.0,
        record_baseline={"layer_1": True},
    )
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, state)

    assert bar_tick_times_for_row(state, "layer_1") == []


def test_draw_take_state_does_not_crash() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    state = strip_view_state(
        lanes={"layer_1": make_lane(True, (25.0, False))},
        position_sec=25.0,
        focus_row=1,
        armed_slots={"layer_2"},
        recording=True,
    )
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, state)
    assert overlay.panel_rect is not None


def test_clip_breakpoints_interpolates_at_edges() -> None:
    bps = [(0.0, 0.0), (10.0, 1.0), (20.0, 0.5)]
    clipped = clip_breakpoints(bps, 5.0, 15.0)
    assert clipped[0][0] == 5.0
    assert clipped[0][1] == pytest.approx(0.5)
    assert clipped[-1][0] == 15.0
    assert clipped[-1][1] == pytest.approx(0.75)
    assert any(abs(t - 10.0) < 1e-9 for t, _ in clipped)


def test_clip_breakpoints_keeps_step_at_end_vertical() -> None:
    """A step exactly at the clip end must not ramp the segment before it."""
    bps = [(0.0, 0.0), (10.0, 0.0), (10.0, 1.0)]
    clipped = clip_breakpoints(bps, 5.0, 10.0)
    assert clipped == [(5.0, 0.0), (10.0, 0.0), (10.0, 1.0)]


def test_clip_breakpoints_keeps_step_at_start_vertical() -> None:
    """A step exactly at the clip start must not ramp the segment after it."""
    bps = [(0.0, 0.0), (0.0, 1.0), (50.0, 1.0)]
    clipped = clip_breakpoints(bps, 0.0, 30.0)
    assert clipped == [(0.0, 0.0), (0.0, 1.0), (30.0, 1.0)]


def test_partial_level_bar_shorter_than_full() -> None:
    """Partial level yields a shorter filled height than level 1.0."""
    import pygame as _pygame

    from cleave.viz.timeline_strip_static import bar_level_y

    bar_rect = _pygame.Rect(0, 0, 100, 20)
    assert bar_level_y(bar_rect, 0.25) > bar_level_y(bar_rect, 1.0)
    assert bar_level_y(bar_rect, 0.0) == bar_rect.bottom
    assert bar_level_y(bar_rect, 1.0) == bar_rect.y


def test_lane_level_segments_default_only() -> None:
    lane = TimelineLane(baseline=0.0, cues=[])
    segments = lane_level_segments(lane, 60.0)
    assert segments == [(0.0, 60.0, 0.0)]


def test_lane_level_segments_from_cues() -> None:
    lane = make_lane(True, (10.0, False), (30.0, True))
    segments = lane_level_segments(lane, 60.0)
    assert segments == [
        (0.0, 10.0, 1.0),
        (10.0, 30.0, 0.0),
        (30.0, 60.0, 1.0),
    ]


def test_lane_level_segments_other_stem_unchanged_across_unrelated_cue() -> None:
    lane = make_lane(True)
    segments = lane_level_segments(lane, 20.0)
    assert segments == [(0.0, 20.0, 1.0)]


def test_cue_times_for_stem_lists_lane_transitions() -> None:
    lane = make_lane(True, (5.0, False), (15.0, True))
    assert cue_times_for_stem(lane, 30.0) == [5.0, 15.0]


def test_cue_times_for_stem_clamps_to_duration() -> None:
    lane = make_lane(True, (5.0, False), (50.0, True))
    assert cue_times_for_stem(lane, 10.0) == [5.0]


def test_layer_row_labels() -> None:
    assert layer_num_label(1) + layer_name_label("Drums") == " V1: Drums "
    # As a take's button, the number gives up its colon and keeps its width.
    assert layer_num_label(4, button=True) == " V4 "


def test_the_header_widens_only_for_a_name_longer_than_any_stem() -> None:
    pygame.init()
    font = overlay_font(timeline_ui_metrics().font_size)
    stems = layer_name_width(font, ["Drums"])
    assert layer_name_width(font, ["Vocals", "Mix"]) == stems
    longest = layer_name_width(font, ["Drums", "M" * LAYER_NAME_MAX])
    assert longest > stems
    # A project file may hold a longer name than the editor takes.
    assert layer_name_width(font, ["M" * 40]) == longest


def test_a_text_name_of_any_length_the_editor_takes_fits_its_row() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, strip_view_state())
    font = overlay_font(timeline_ui_metrics().font_size)
    layout = overlay.layout
    name_w = font.size(layer_name_label("M" * LAYER_NAME_MAX))[0]
    assert layout.name_x + name_w <= layout.padding + layout.text_label_width


@pytest.mark.parametrize("extra", [0, 100])
@pytest.mark.parametrize("line_row", [0, 2, 6])
def test_the_post_fx_line_is_a_margin_clear_of_the_rows(line_row: int, extra: int) -> None:
    pygame.init()
    overlay = TimelineOverlay()
    texts = tuple(TextRow(f"text_layer:{i}", "Text", True) for i in range(2))
    state = with_text_rows(strip_view_state(), texts, line_row)
    rows = len(state.row_keys)
    assert rows == 6
    # The strip is as tall wherever the line is.
    band_h = timeline_band_height_px(rows, line=True) + extra
    overlay.compose_panel(
        state,
        viewport_width=900,
        viewport_height=700,
        timeline_rect=(0, 700 - band_h, 900, band_h),
    )
    layout = overlay.layout
    margin = line_margin_px()
    line_y = layout.line_y()
    if line_row > 0:
        assert line_y - (layout.row_y(line_row - 1) + layout.row_h) >= margin
    if line_row < rows:
        assert layout.row_y(line_row) - (line_y + 1) == margin
    assert layout.bar_top <= line_y < layout.bar_bottom
    # The strip grows for it, so every row still shows, down to the last pixel.
    assert layout.rows_scrollbar_rect is None
    assert layout.row_y(rows - 1) + layout.row_h <= layout.bar_bottom
    # It has a tooltip, and is no row to press.
    x = layout.panel_x + layout.padding + 1
    hit = overlay.hit_at(x, layout.panel_y + line_y)
    assert (hit.target, hit.row, hit.t_sec) == ("post_fx_line", None, None)
    top, bottom = overlay.line_span()
    assert top <= layout.panel_y + line_y < bottom


def test_a_row_is_drawn_by_its_own_type_wherever_it_is() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    text = TextRow("text_layer:1", "Text", True)
    state = replace(
        strip_view_state(layer_z_order=["layer_1", "layer_2"]),
        row_keys=("layer_1", text.key, "layer_2"),
        text_rows=(text,),
        line_row=1,
    )
    _draw(overlay, surface, state)
    layout = overlay.layout
    x = layout.header_button_x("arm") + 1
    assert [layout.header_target_at(row, x) for row in range(3)] == ["arm", "label", "arm"]


def _text_row_pixels(animation_type: str, words: str = "") -> tuple:
    """A text row drawn with one clip, from 20 to 80 s of 100, animating for 20 s."""
    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    clip = text_clip(20.0, 80.0, words, animation_type=animation_type, duration=20.0)
    text = TextRow("text_layer:1", "Text", True, (clip,))
    _draw(overlay, surface, with_text_rows(strip_view_state(duration_sec=100.0), (text,)))
    layout = overlay.layout
    bar = layout.bar_rect(layout.row_y(0)).move(layout.panel_x, layout.panel_y)

    def at(t_sec: float, height: float) -> tuple[int, int, int]:
        x = bar.x + round(bar.w * t_sec / 100.0)
        return tuple(surface.get_at((x, bar.bottom - 1 - round(bar.h * height))))[:3]

    return at, bar, surface


def test_a_text_clip_slopes_for_as_long_as_its_animation() -> None:
    at, _, _ = _text_row_pixels("slide")
    empty = at(10.0, 0.5)
    for t_sec in (25.0, 75.0):
        assert at(t_sec, 0.8) == empty
        assert at(t_sec, 0.1) != empty
    for t_sec in (42.0, 58.0):
        assert at(t_sec, 0.9) != empty

    square, _, _ = _text_row_pixels("none")
    for t_sec in (22.0, 50.0, 78.0):
        assert square(t_sec, 0.9) not in (empty, at(25.0, 0.1))


def test_words_over_a_slope_are_light_where_the_bar_is_empty() -> None:
    _, bar, plain = _text_row_pixels("fade")
    at, _, worded = _text_row_pixels("fade", "WWWWWWWWWWWWWWWWWWWWWWWW")
    empty = sum(at(10.0, 0.5))
    lighter = darker = 0
    for x in range(bar.x + bar.w * 21 // 100, bar.x + bar.w * 39 // 100):
        for y in range(bar.top, bar.bottom):
            before = sum(plain.get_at((x, y))[:3])
            change = sum(worded.get_at((x, y))[:3]) - before
            if before == empty:
                assert change >= 0
                lighter += change > 0
            else:
                darker += change < 0
    assert lighter and darker


def test_the_number_column_fits_text_and_visualizer_numbers() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    texts = tuple(TextRow(f"text_layer:{i}", "Text", True) for i in range(12))
    _draw(overlay, surface, with_text_rows(strip_view_state(), texts))
    font = overlay_font(timeline_ui_metrics().font_size)
    assert text_num_label(12) == " T12:"
    for label in (text_num_label(12), layer_num_label(4)):
        assert font.size(label)[0] <= overlay.layout.layer_num_width


def test_playhead_x_at_known_position() -> None:
    bar_left = 40
    bar_width = 200
    duration = 100.0
    assert playhead_x(0.0, bar_left, bar_width, 0.0, duration) == bar_left
    assert playhead_x(50.0, bar_left, bar_width, 0.0, duration) == bar_left + 100
    assert playhead_x(100.0, bar_left, bar_width, 0.0, duration) == bar_left + bar_width


def test_time_to_x_clamps_out_of_range() -> None:
    bar_left = 10
    bar_width = 90
    assert time_to_x(-5.0, bar_left, bar_width, 0.0, 60.0) == bar_left
    assert time_to_x(120.0, bar_left, bar_width, 0.0, 60.0) == bar_left + bar_width


def test_draw_does_not_crash() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    state = strip_view_state(
        lanes={"layer_1": make_lane(True, (25.0, False))},
        position_sec=25.0,
        focus_row=1,
        armed_slots={"layer_2"},
        recording=True,
    )
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, state)

    panel = overlay.panel_rect
    assert panel is not None
    px, py, pw, ph = panel
    sw, sh = surface.get_size()
    assert px >= 0 and py >= 0
    assert px + pw <= sw and py + ph <= sh
    surface.subsurface(panel)


def test_compose_panel_occupies_timeline_band() -> None:
    pygame.init()
    from cleave.viz.theme import timeline_panel_height_px
    from cleave.viz.timeline_strip_layout import timeline_band_height_px

    overlay = TimelineOverlay()
    state = strip_view_state()
    row_count = len(state.layer_z_order)
    viewport_w, viewport_h = 1280, 720
    band_h = timeline_band_height_px(row_count)
    band = (0, viewport_h - band_h, viewport_w, band_h)
    composed = overlay.compose_panel(
        state,
        viewport_width=viewport_w,
        viewport_height=viewport_h,
        timeline_rect=band,
    )
    assert composed is not None
    panel = overlay.panel_rect
    assert panel is not None
    px, py, pw, ph = panel
    assert px == 0
    assert pw == viewport_w
    assert ph == timeline_panel_height_px(row_count)
    assert py == viewport_h - ph


def test_compose_panel_fills_band_width_inside_container() -> None:
    pygame.init()
    from cleave.viz.timeline_strip_layout import timeline_band_height_px

    overlay = TimelineOverlay()
    state = strip_view_state()
    band_h = timeline_band_height_px(len(state.layer_z_order))
    band = (40, 720 - band_h, 1000, band_h)
    overlay.compose_panel(
        state, viewport_width=1280, viewport_height=720, timeline_rect=band
    )
    assert overlay.panel_rect is not None
    px, _py, pw, _ph = overlay.panel_rect
    assert (px, pw) == (40, 1000)


def test_static_panel_has_no_border() -> None:
    pygame.init()
    from cleave.viz.theme import palette

    overlay = TimelineOverlay()
    surface = pygame.Surface((800, 400), pygame.SRCALPHA)
    _draw(overlay, surface, strip_view_state())
    panel = overlay._cache.panel
    assert panel is not None
    assert panel.get_at((0, 0))[:3] != palette().panel_edge
    edge = (panel.get_width() - 1, panel.get_height() // 2)
    assert panel.get_at(edge)[:3] != palette().panel_edge


def _marker_upload(
    overlay: TimelineOverlay, state: TimelineViewState
) -> tuple[pygame.Surface, int, int, int]:
    """Compose *state*; return the upload, bar left/width, and ruler tick-top y."""
    from cleave.viz.timeline_panel_cache import timeline_badge_reserve_px
    from cleave.viz.timeline_ruler import ruler_tick_top

    composed = overlay.compose_panel(state, viewport_width=1280, viewport_height=720)
    assert composed is not None
    assert overlay.bar_layout is not None
    bar_left, bar_width = overlay.bar_layout
    tick_top = ruler_tick_top(timeline_badge_reserve_px() + overlay._padding)
    return composed.upload_surface, bar_left, bar_width, tick_top


def test_song_markers_rise_through_ruler_and_rows() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    state = strip_view_state(
        duration_sec=100.0,
        song_marker_times=(25.0, 75.0),
        selected_song_marker_index=1,
    )
    upload, bar_left, bar_width, tick_top = _marker_upload(overlay, state)
    from cleave.viz.timeline_panel_cache import timeline_badge_reserve_px

    row_y = timeline_badge_reserve_px() + overlay._padding + overlay.row_layout[0][4] // 2
    x_plain = time_to_x(25.0, bar_left, bar_width, 0.0, 100.0)
    x_selected = time_to_x(75.0, bar_left, bar_width, 0.0, 100.0)
    for y in (tick_top + 1, row_y):
        assert upload.get_at((x_plain, y))[:3] == palette().song_marker
        assert upload.get_at((x_selected, y))[:3] == palette().song_marker_selected
    assert upload.get_at((x_plain, tick_top - 1))[:3] != palette().song_marker
    # Plain is SONG_MARKER_WIDTH wide; the selected one is wider.
    assert upload.get_at((x_plain + 1, row_y))[:3] == palette().song_marker
    assert upload.get_at((x_plain + 2, row_y))[:3] != palette().song_marker
    assert upload.get_at((x_selected + 2, row_y))[:3] == palette().song_marker_selected
    # Markers are drawn live, so the static panel has none.
    static = overlay._cache.panel
    assert static is not None
    static_y = overlay._padding + overlay.row_layout[0][4] // 2
    assert static.get_at((x_plain, static_y))[:3] != palette().song_marker


def test_the_song_marker_under_the_pointer_thickens_and_settles_back() -> None:
    pygame.init()
    overlay = TimelineOverlay()

    def beside_marker(hover: int | None) -> tuple[int, ...]:
        state = strip_view_state(
            duration_sec=100.0,
            song_marker_times=(25.0, 75.0),
            hover_song_marker_index=hover,
        )
        upload, bar_left, bar_width, tick_top = _marker_upload(overlay, state)
        x = time_to_x(25.0, bar_left, bar_width, 0.0, 100.0)
        return tuple(upload.get_at((x + 2, tick_top + 1))[:3])

    assert beside_marker(None) != palette().song_marker
    assert beside_marker(0) == palette().song_marker
    assert beside_marker(1) != palette().song_marker


def test_sections_tint_the_rows_and_name_themselves_in_the_ruler() -> None:
    from cleave.viz.timeline_strip_static import section_color

    pygame.init()
    overlay = TimelineOverlay()
    state = strip_view_state(
        duration_sec=100.0,
        lanes={f"layer_{i}": TimelineLane(0.0, []) for i in range(1, 5)},
        song_marker_times=(20.0, 60.0, 80.0, 81.0),
        song_marker_types=("drop", "standard", "verse", "standard"),
    )
    upload, bar_left, bar_width, _tick_top = _marker_upload(overlay, state)
    static = overlay._cache.panel
    assert static is not None
    row_y = overlay.row_layout[0][2] + overlay.row_layout[0][4] // 2

    def row_at(t: float):
        x = time_to_x(t, bar_left, bar_width, 0.0, 100.0)
        return static.get_at((x, row_y))[:3]

    assert row_at(40.5) != row_at(70.5)
    ruler = overlay._ruler
    assert ruler is not None

    def named(section_type: str) -> bool:
        color = section_color(section_type)
        return any(
            ruler.get_at((x, y))[:3] == color
            for x in range(ruler.get_width())
            for y in range(ruler.get_height())
        )

    assert named("drop")
    # One second is too narrow for its name.
    assert not named("verse")


def test_selected_song_marker_flashes_and_dirties_its_column(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pygame.init()
    overlay = TimelineOverlay()
    start = 10_000
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: start)
    state = strip_view_state(
        duration_sec=100.0,
        song_marker_times=(40.0,),
        selected_song_marker_index=0,
        song_marker_flash_start_ms=start,
    )
    upload, bar_left, bar_width, tick_top = _marker_upload(overlay, state)
    x = time_to_x(40.0, bar_left, bar_width, 0.0, 100.0)
    half = SELECTED_CLIP_FLASH_TICK_WIDTH // 2
    assert upload.get_at((x + half, tick_top + 1))[:3] == palette().highlight
    assert any(
        rx <= x < rx + rw and ry <= tick_top + 1 < ry + rh
        for rx, ry, rw, rh in overlay._cache.last_flash_rects
    )

    monkeypatch.setattr(
        pygame.time, "get_ticks", lambda: start + SELECTED_CLIP_FLASH_HALF_MS
    )
    upload, *_ = _marker_upload(overlay, state)
    assert upload.get_at((x, tick_top + 1))[:3] == palette().armed_bg

    monkeypatch.setattr(
        pygame.time, "get_ticks", lambda: start + SELECTED_CLIP_FLASH_DURATION_MS
    )
    upload, *_ = _marker_upload(overlay, state)
    assert upload.get_at((x, tick_top + 1))[:3] == palette().song_marker_selected
    assert upload.get_at((x + half, tick_top + 1))[:3] != palette().song_marker_selected


def test_hit_at_reports_song_marker_on_ruler_and_rows() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, strip_view_state(duration_sec=100.0, song_marker_times=(30.0,)))
    px, py, _, _ = overlay.panel_rect
    bar_left, bar_width = overlay.bar_layout
    x = px + time_to_x(30.0, bar_left, bar_width, 0.0, 100.0)
    row_y = py + overlay.row_layout[0][2] + 1

    assert overlay.hit_at(x, py - 2).marker_index == 0
    assert overlay.hit_at(x + 2, row_y).marker_index == 0
    assert overlay.hit_at(x + 40, row_y).marker_index is None
    assert overlay.hit_at(px + 10, row_y).marker_index is None


def test_draw_skipped_when_visibility_zero() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    state = strip_view_state()
    composed = overlay.compose_panel(
        state,
        viewport_width=640,
        viewport_height=360,
        visibility=0.0,
    )
    assert composed is None
    assert overlay.panel_rect is None


def test_armed_row_layout_recorded() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    state = strip_view_state(armed_slots={"layer_1"}, layer_z_order=list(DEFAULT_LAYER_SLOTS))
    surface = pygame.Surface((800, 400), pygame.SRCALPHA)
    _draw(overlay, surface, state)

    drums_layout = next(row for row in overlay.row_layout if row[5] == "layer_1")
    row_index, x, y, w, h, stem = drums_layout
    assert stem == "layer_1"
    assert row_index == 0
    assert w > 0 and h > 0
    assert overlay.panel_rect is not None


def test_focus_row_index_matches_stem() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    state = strip_view_state(focus_row=2, layer_z_order=list(DEFAULT_LAYER_SLOTS))
    surface = pygame.Surface((800, 400), pygame.SRCALPHA)
    _draw(overlay, surface, state)

    vocals_layout = next(row for row in overlay.row_layout if row[5] == "layer_3")
    assert vocals_layout[0] == 2
    assert overlay.panel_rect is not None


def test_corner_buttons_drop_below_the_band_top() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((800, 400), pygame.SRCALPHA)
    _draw(overlay, surface, strip_view_state(position_sec=30.0, recording=True))
    from cleave.viz.timeline_strip_layout import TRANSPORT_BUTTON_DROP_PX

    play, record, grid = overlay.layout.transport_rects()
    assert play[1] == record[1] == grid[1] == TRANSPORT_BUTTON_DROP_PX


def test_grid_button_stops_padding_short_of_ruler() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((800, 400), pygame.SRCALPHA)
    _draw(overlay, surface, strip_view_state(position_sec=0.0))
    _, _, grid = overlay.layout.transport_rects()
    bar_left, _ = overlay.bar_layout
    assert grid[0] + grid[2] == bar_left - overlay.layout.padding


def test_upscale_expands_bar_width_not_row_height() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    state = strip_view_state()

    baseline_surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, baseline_surface, state)
    baseline_panel = overlay.panel_rect
    baseline_row_h = overlay.row_layout[0][4]
    _, baseline_bar_width = overlay.bar_layout
    assert baseline_panel is not None
    assert overlay.bar_layout is not None

    upscaled_surface = pygame.Surface((2560, 1440), pygame.SRCALPHA)
    _draw(overlay, upscaled_surface, state)
    upscaled_panel = overlay.panel_rect
    upscaled_row_h = overlay.row_layout[0][4]
    _, upscaled_bar_width = overlay.bar_layout
    assert upscaled_panel is not None
    assert overlay.bar_layout is not None

    assert upscaled_row_h == baseline_row_h
    assert upscaled_panel[3] == baseline_panel[3]
    assert upscaled_bar_width > baseline_bar_width
    assert upscaled_panel[2] > baseline_panel[2]


def _bar_level_at(
    state: TimelineViewState,
    slot: str,
    t: float,
) -> float:
    """Return the strip level for a slot at time t from breakpoints."""
    from cleave.viz.timeline_strip_state import level_at_breakpoints

    bps = bar_level_breakpoints_for_row(state, slot)
    return level_at_breakpoints(bps, t)


def _bar_visible_at(
    state: TimelineViewState,
    slot: str,
    t: float,
) -> bool:
    return _bar_level_at(state, slot, t) > LEVEL_EPS


def test_bar_shows_the_take_up_to_the_playhead_and_the_old_clips_after() -> None:
    slot = "layer_1"
    state = strip_view_state(
        layer_z_order=["layer_1"],
        position_sec=25.0,
        duration_sec=100.0,
        recording=True,
        record_start_sec=20.0,
        record_baseline={"layer_1": True},
        record_buffer={"layer_1": [SlotCue(t=20.0, level=0.0)]},
    )
    assert _bar_visible_at(state, slot, 10.0) is True
    assert _bar_visible_at(state, slot, 22.0) is False
    assert _bar_visible_at(state, slot, 30.0) is True


def test_bar_shows_the_old_clips_while_a_snapped_start_is_ahead() -> None:
    slot = "layer_1"
    state = strip_view_state(
        layer_z_order=["layer_1"],
        lanes={"layer_1": make_lane(False, (21.0, True), (22.0, False))},
        position_sec=19.0,
        duration_sec=100.0,
        recording=True,
        record_start_sec=20.0,
        record_baseline={"layer_1": False},
    )
    points = bar_level_breakpoints_for_row(state, slot)
    assert points == sorted(points, key=lambda point: point[0])


def test_draw_with_selected_clip_and_role_does_not_crash() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    state = strip_view_state(
        lanes={
            "layer_1": TimelineLane(
                baseline=0.0,
                cues=[
                    SlotCue(t=10.0, level=1.0, blend="add", role="lead"),
                    SlotCue(t=20.0, level=0.0),
                ],
            )
        },
        position_sec=12.0,
        focus_row=0,
        submenu_focused=True,
        clip_selection=ClipSelection.only("layer_1", 10.0),
    )
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, state)
    assert overlay.panel_rect is not None


def test_bar_cues_include_synthetic_opening_baseline() -> None:
    from cleave.viz.timeline_strip_state import bar_cues_for_row

    state = strip_view_state(
        layer_z_order=["layer_1"],
        lanes={
            "layer_1": TimelineLane(
                baseline=0.5,
                cues=[SlotCue(t=10.0, level=0.0), SlotCue(t=20.0, level=1.0)],
            )
        },
        duration_sec=100.0,
    )
    cues = bar_cues_for_row(state, "layer_1")
    assert cues[0] == SlotCue(t=0.0, level=0.5)
    assert [cue.t for cue in cues] == [0.0, 10.0, 20.0]


def _clip_strip(overlay: TimelineOverlay, **kwargs):
    """Compose one row with a clip from 25 s to 75 s; return the static panel and its geometry."""
    state = strip_view_state(
        layer_z_order=["layer_1"],
        lanes={
            "layer_1": TimelineLane(
                baseline=0.0,
                cues=[SlotCue(t=25.0, level=1.0), SlotCue(t=75.0, level=0.0)],
            )
        },
        duration_sec=100.0,
        focus_row=0,
        **kwargs,
    )
    composed = overlay.compose_panel(state, viewport_width=1280, viewport_height=720)
    assert composed is not None
    static = overlay._cache.panel
    assert static is not None
    assert overlay.bar_layout is not None
    bar_left, bar_width = overlay.bar_layout
    start_x = time_to_x(25.0, bar_left, bar_width, 0.0, 100.0)
    end_x = time_to_x(75.0, bar_left, bar_width, 0.0, 100.0)
    row_h = overlay.row_layout[0][4]
    return composed, static, start_x, end_x, overlay._padding, row_h


def test_selected_clip_outline_drawn_on_static_panel() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    _, static, start_x, end_x, top, row_h = _clip_strip(
        overlay, clip_selection=ClipSelection.only("layer_1", 25.0)
    )
    mid_x = (start_x + end_x) // 2
    mid_y = top + row_h // 2
    # The outline runs along the top and bottom of the clip, and down each edge.
    assert static.get_at((mid_x, top))[:3] == palette().highlight
    assert static.get_at((mid_x, top + row_h - 1))[:3] == palette().highlight
    assert static.get_at((start_x, mid_y))[:3] == palette().highlight
    assert static.get_at((end_x - 1, mid_y))[:3] == palette().highlight
    # It stays on the clip: not inside it, and not past its edges.
    assert static.get_at((mid_x, mid_y))[:3] != palette().highlight
    assert static.get_at((start_x - 2, mid_y))[:3] != palette().highlight
    assert static.get_at((end_x + 2, mid_y))[:3] != palette().highlight
    assert static.get_at((mid_x, top + SELECTED_CLIP_OUTLINE_WIDTH))[:3] != (
        palette().highlight
    )


def test_hovered_clip_draws_edge_handles_only_where_clips_can_be_edited() -> None:
    pygame.init()

    def edge_rgb(**kwargs) -> tuple[int, int, int]:
        _, static, start_x, _end_x, top, row_h = _clip_strip(TimelineOverlay(), **kwargs)
        return static.get_at((start_x + CLIP_HANDLE_WIDTH - 1, top + row_h // 2))[:3]

    plain = edge_rgb()
    assert edge_rgb(hover_clip=(0, 25.0, None)) == palette().label != plain
    # A hover on another row, or on a locked timeline, draws no handles.
    assert edge_rgb(hover_clip=(1, 25.0, None)) == plain
    assert edge_rgb(hover_clip=(0, 25.0, None), locked=True) == plain


def test_every_selected_clip_is_outlined_whichever_row_has_focus() -> None:
    """The selection spans rows; each selected clip draws its outline."""
    pygame.init()
    overlay = TimelineOverlay()
    lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=[SlotCue(t=25.0, level=1.0)],
        ),
        "layer_2": TimelineLane(
            baseline=0.0,
            cues=[SlotCue(t=50.0, level=1.0)],
        ),
    }
    selected = ClipSelection.of((("layer_1", 25.0), ("layer_2", 50.0)))
    base_kwargs = dict(
        layer_z_order=["layer_1", "layer_2"],
        lanes=lanes,
        duration_sec=100.0,
        clip_selection=selected,
    )

    def _compose(focus_row: int):
        return overlay.compose_panel(
            strip_view_state(focus_row=focus_row, **base_kwargs),
            viewport_width=1280,
            viewport_height=720,
        )

    def _tick_rgb(cue_t: float, row_index: int) -> tuple[int, int, int]:
        static = overlay._cache.panel
        assert static is not None
        assert overlay.bar_layout is not None
        bar_left, bar_width = overlay.bar_layout
        tick_x = time_to_x(cue_t, bar_left, bar_width, 0.0, 100.0)
        row_h = overlay.row_layout[row_index][4]
        y = overlay._padding + row_index * (row_h + overlay._row_gap) + row_h // 2
        return static.get_at((tick_x, y))[:3]

    for focus_row in (0, 1):
        assert _compose(focus_row) is not None
        assert _tick_rgb(25.0, 0) == palette().highlight
        assert _tick_rgb(50.0, 1) == palette().highlight


def test_prune_expired_selected_clip_flash() -> None:
    assert prune_expired_selected_clip_flash(None, ticks_ms=0) is None
    assert prune_expired_selected_clip_flash(1000, ticks_ms=1000) == 1000
    assert (
        prune_expired_selected_clip_flash(
            1000, ticks_ms=1000 + SELECTED_CLIP_FLASH_DURATION_MS - 1
        )
        == 1000
    )
    assert (
        prune_expired_selected_clip_flash(
            1000, ticks_ms=1000 + SELECTED_CLIP_FLASH_DURATION_MS
        )
        is None
    )


def test_selected_clip_flash_blink_colors() -> None:
    start = 1000
    assert selected_clip_flash_active(start, ticks_ms=start)
    assert selected_clip_flash_bright(start, ticks_ms=start)
    assert selected_clip_flash_color(start, ticks_ms=start) == palette().highlight
    alt_t = start + SELECTED_CLIP_FLASH_HALF_MS
    assert selected_clip_flash_active(start, ticks_ms=alt_t)
    assert not selected_clip_flash_bright(start, ticks_ms=alt_t)
    assert selected_clip_flash_color(start, ticks_ms=alt_t) == palette().armed_bg
    expired = start + SELECTED_CLIP_FLASH_DURATION_MS
    assert not selected_clip_flash_active(start, ticks_ms=expired)
    assert not selected_clip_flash_bright(start, ticks_ms=expired)
    assert selected_clip_flash_color(start, ticks_ms=expired) == palette().highlight


def test_selected_clip_flash_live_patches_yellow(monkeypatch) -> None:
    pygame.init()
    overlay = TimelineOverlay()
    start = 5000
    state = strip_view_state(
        layer_z_order=["layer_1"],
        lanes={
            "layer_1": TimelineLane(
                baseline=0.0,
                cues=[SlotCue(t=25.0, level=1.0)],
            )
        },
        duration_sec=100.0,
        focus_row=0,
        clip_selection=ClipSelection.only("layer_1", 25.0),
        selected_clip_flash_start_ms=start,
    )
    # Yellow half of the blink: a thicker outline live-patched over the settled one.
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: start)
    composed = overlay.compose_panel(
        state,
        viewport_width=1280,
        viewport_height=720,
    )
    assert composed is not None
    upload = composed.upload_surface
    assert overlay.bar_layout is not None
    bar_left, bar_width = overlay.bar_layout
    tick_x = time_to_x(25.0, bar_left, bar_width, 0.0, 100.0)
    from cleave.viz.timeline_panel_cache import timeline_badge_reserve_px

    row_h = overlay.row_layout[0][4]
    top = timeline_badge_reserve_px() + overlay._padding
    mid_x = tick_x + 40
    inner = SELECTED_CLIP_FLASH_OUTLINE_WIDTH - 1
    assert upload.get_at((mid_x, top + inner))[:3] == palette().highlight
    assert upload.get_at((mid_x, top + row_h - 1 - inner))[:3] == (
        palette().highlight
    )
    static = overlay._cache.panel
    assert static is not None
    assert static.get_at((mid_x, overlay._padding))[:3] == palette().highlight
    # The settled outline is thinner than the flash.
    assert static.get_at((mid_x, overlay._padding + inner))[:3] != palette().highlight
    assert any(
        rx <= mid_x < rx + rw and ry <= top < ry + rh
        for rx, ry, rw, rh in overlay._cache.last_flash_rects
    )


def test_row_height_constant_across_layer_counts() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    expected_row_h = timeline_ui_metrics().row_height

    for row_count in (1, 2, 4, 8):
        order = [f"layer_{i}" for i in range(1, row_count + 1)]
        state = strip_view_state(layer_z_order=order)
        _draw(overlay, surface, state)
        assert overlay.row_layout
        assert overlay.row_layout[0][4] == expected_row_h
        assert overlay.panel_rect is not None
        assert overlay.panel_rect[3] == (
            timeline_ui_metrics().padding * 2
            + row_count * expected_row_h
            + max(0, row_count - 1) * timeline_ui_metrics().row_gap
            + timeline_ui_metrics().scrollbar_gap
            + timeline_ui_metrics().scrollbar_height
        )

def test_compose_panel_draws_time_scale_above_first_row() -> None:
    pygame.init()
    from cleave.viz.theme import palette
    from cleave.viz.timeline_strip_layout import timeline_band_height_px

    overlay = TimelineOverlay()
    # Keep the playhead off the zero tick it would cover.
    state = strip_view_state(position_sec=50.0)
    band_h = timeline_band_height_px(len(state.layer_z_order))
    band = (0, 720 - band_h, 1280, band_h)
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    overlay.draw(surface, state, timeline_rect=band)
    bar_left, _bar_width = overlay.bar_layout
    panel = overlay.panel_rect
    assert panel is not None
    first_row_y = panel[1] + timeline_ui_metrics().padding
    # Zero-second major tick sits at the bar's left edge, just above row one.
    from cleave.viz.timeline_ruler import RULER_BOTTOM_GAP_PX

    baseline_y = first_row_y - 1 - RULER_BOTTOM_GAP_PX
    assert tuple(surface.get_at((bar_left, baseline_y - 1)))[:3] == palette().muted
    # The song end mark runs from the ruler to the bottom of the last row.
    end_x = bar_left + _bar_width - 1
    metrics = timeline_ui_metrics()
    last_row_bottom = (
        panel[1]
        + panel[3]
        - metrics.padding
        - metrics.scrollbar_height
        - metrics.scrollbar_gap
        - 1
    )
    assert tuple(surface.get_at((end_x, baseline_y)))[:3] == palette().muted
    for y in (baseline_y + 1, first_row_y + 1, last_row_bottom):
        assert tuple(surface.get_at((end_x, y)))[:3] == palette().song_bound


def test_playhead_rises_to_ruler_major_tick_top() -> None:
    pygame.init()
    from cleave.viz.timeline_strip_layout import playhead_x, timeline_band_height_px
    from cleave.viz.timeline_ruler import ruler_tick_top

    overlay = TimelineOverlay()
    state = strip_view_state(position_sec=50.0)
    band_h = timeline_band_height_px(len(state.layer_z_order))
    band = (0, 720 - band_h, 1280, band_h)
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    overlay.draw(surface, state, timeline_rect=band)
    bar_left, bar_width = overlay.bar_layout
    panel = overlay.panel_rect
    assert panel is not None
    x = playhead_x(state.position_sec, bar_left, bar_width, 0.0, state.duration_sec)
    first_row_y = panel[1] + timeline_ui_metrics().padding
    ruler_h = first_row_y - band[1]
    tick_top_y = band[1] + ruler_tick_top(ruler_h)
    colour = tuple(surface.get_at((x, tick_top_y)))[:3]
    # Same colour as the line through row one, whichever blink phase drew it.
    assert colour == tuple(surface.get_at((x, first_row_y + 1)))[:3]
    assert tuple(surface.get_at((x, tick_top_y - 1)))[:3] != colour


def test_moving_playhead_keeps_ruler_baseline() -> None:
    pygame.init()
    from cleave.viz.timeline_strip_layout import playhead_x, timeline_band_height_px

    state = strip_view_state(position_sec=50.0)
    band_h = timeline_band_height_px(len(state.layer_z_order))
    band = (0, 720 - band_h, 1280, band_h)
    moved = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    moved.draw(surface, state, timeline_rect=band)
    old_x = playhead_x(50.0, *moved.bar_layout, 0.0, state.duration_sec)
    state.position_sec = 60.0
    surface.fill((0, 0, 0, 0))
    moved.draw(surface, state, timeline_rect=band)

    fresh = TimelineOverlay()
    expected = pygame.Surface((1280, 720), pygame.SRCALPHA)
    fresh.draw(expected, state, timeline_rect=band)

    panel = moved.panel_rect
    assert panel is not None
    # Every ruler pixel the old strip covered, baseline included, is back.
    for y in range(band[1], panel[1] + timeline_ui_metrics().padding):
        assert surface.get_at((old_x, y)) == expected.get_at((old_x, y)), y


def test_hit_at_maps_ruler_rows_prefix_and_gaps() -> None:
    from cleave.viz.timeline_strip_layout import time_to_x, x_to_time

    pygame.init()
    overlay = TimelineOverlay(padding=8, row_gap=4)
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    assert overlay.hit_at(10, 700) is None
    _draw(overlay, surface, strip_view_state(duration_sec=100.0))

    px, py, _, _ = overlay.panel_rect
    bar_left, bar_width = overlay.bar_layout
    rows = overlay.row_layout
    mid_x = px + bar_left + bar_width // 2

    ruler = overlay.hit_at(mid_x, py + 2)
    assert ruler is not None and ruler.row is None
    assert ruler.t_sec == pytest.approx(50.0, abs=0.2)

    for row_index, _, row_y, _, row_h, _ in rows:
        hit = overlay.hit_at(mid_x, py + row_y + row_h // 2)
        assert hit is not None and hit.row == row_index
        assert hit.tolerance_sec == pytest.approx(4 * 100.0 / bar_width)

    prefix = overlay.hit_at(px + 10, py + rows[0][2] + 1)
    assert prefix is not None and prefix.row == 0 and prefix.t_sec is None
    assert prefix.target == "label"
    for target in ("arm", "follow", "solo", "power"):
        hit = overlay.hit_at(px + _header_x(overlay, target) + 1, py + rows[0][2] + 1)
        assert hit is not None and hit.row == 0 and hit.target == target
        assert hit.t_sec is None
    assert ruler.target is None

    corner_y = py - 2
    play = overlay.hit_at(px + 9, corner_y)
    record = overlay.hit_at(
        px + 8 + overlay.layout.label_width + 2, corner_y
    )
    assert play is not None and play.target == "play" and play.row is None
    assert record is not None and record.target == "record"
    gx, gy, gw, gh = overlay.grid_button_rect()
    grid = overlay.hit_at(gx + gw // 2, gy + gh // 2)
    assert grid is not None and grid.target == "grid" and grid.row is None

    gap_y = py + rows[0][2] + rows[0][4] + 1
    assert overlay.hit_at(mid_x, gap_y) is None

    assert overlay.hit_at(px + bar_left, py + rows[0][2] + 1).t_sec == 0.0
    assert overlay.time_at_x(px + bar_left + bar_width + 50) == 100.0
    assert overlay.time_at_x(px - 50) == 0.0


    for t in (0.0, 12.5, 63.0, 100.0):
        x = time_to_x(t, bar_left, bar_width, 0.0, 100.0)
        back = x_to_time(x, bar_left, bar_width, 0.0, 100.0)
        assert abs(time_to_x(back, bar_left, bar_width, 0.0, 100.0) - x) <= 1

def test_ruler_hit_starts_at_major_tick_top() -> None:
    from cleave.viz.timeline_panel_cache import timeline_badge_reserve_px
    from cleave.viz.timeline_ruler import ruler_tick_top

    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, strip_view_state(duration_sec=100.0))
    px, py, _, _ = overlay.panel_rect
    bar_left, bar_width = overlay.bar_layout
    mid_x = px + bar_left + bar_width // 2
    reserve = timeline_badge_reserve_px()
    ruler_top = py - reserve
    tick_top = ruler_top + ruler_tick_top(reserve + overlay._padding)
    hit = overlay.hit_at(mid_x, tick_top)
    assert hit is not None and hit.row is None and hit.t_sec is not None
    # Time labels and the band's top edge belong to nothing, so the resize
    # splitter there is not shadowed by the scrub.
    assert overlay.hit_at(mid_x, tick_top - 1) is None
    assert overlay.hit_at(mid_x, ruler_top) is None
    # The corner buttons keep their full height.
    play = overlay.hit_at(px + overlay._padding + 1, ruler_top + 4)
    assert play is not None and play.target == "play"


def _zoomed(state: TimelineViewState, start: float, end: float) -> TimelineViewState:
    from dataclasses import replace

    return replace(state, view_start_sec=start, view_end_sec=end)


def test_zoomed_hit_at_maps_the_window_and_tightens_cue_tolerance() -> None:
    pygame.init()
    overlay = TimelineOverlay(padding=8, row_gap=4)
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, _zoomed(strip_view_state(duration_sec=100.0), 40.0, 60.0))

    px, py, _, _ = overlay.panel_rect
    bar_left, bar_width = overlay.bar_layout
    row_y = py + overlay.row_layout[0][2] + 2
    hit = overlay.hit_at(px + bar_left + bar_width // 2, row_y)
    assert hit is not None and hit.row == 0
    assert hit.t_sec == pytest.approx(50.0, abs=0.1)
    assert hit.tolerance_sec == pytest.approx(4 * 20.0 / bar_width)
    assert overlay.view_sec_per_px() == pytest.approx(20.0 / bar_width)
    assert overlay.time_at_x(px - 50) == 40.0
    assert overlay.time_at_x(px + bar_left + bar_width + 50) == 60.0


def test_scrollbar_thumb_span_tracks_the_window() -> None:
    from cleave.viz.timeline_strip_layout import scrollbar_thumb_span

    assert scrollbar_thumb_span(1000, 0.0, 100.0, 100.0, min_thumb=12) == (0, 1000)
    assert scrollbar_thumb_span(1000, 40.0, 60.0, 100.0, min_thumb=12) == (400, 200)
    assert scrollbar_thumb_span(1000, 80.0, 100.0, 100.0, min_thumb=12) == (800, 200)
    # A tiny window keeps a grabbable thumb that still reaches both ends.
    assert scrollbar_thumb_span(1000, 0.0, 0.1, 100.0, min_thumb=12) == (0, 12)
    assert scrollbar_thumb_span(1000, 99.9, 100.0, 100.0, min_thumb=12) == (988, 12)
    assert scrollbar_thumb_span(0, 0.0, 10.0, 100.0, min_thumb=12) == (0, 0)


def test_scrollbar_hits_thumb_and_track_under_the_rows() -> None:
    from cleave.viz.theme import palette

    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, _zoomed(strip_view_state(duration_sec=100.0), 40.0, 60.0))

    px, py, _, ph = overlay.panel_rect
    bar_left, bar_width = overlay.bar_layout
    metrics = timeline_ui_metrics()
    bar_y = py + ph - metrics.padding - metrics.scrollbar_height // 2 - 1
    thumb_x = px + bar_left + bar_width // 2
    track_x = px + bar_left + bar_width // 10

    thumb = overlay.hit_at(thumb_x, bar_y)
    assert thumb is not None and thumb.target == "scroll_thumb" and thumb.row is None
    track = overlay.hit_at(track_x, bar_y)
    assert track is not None and track.target == "scroll_track"
    assert track.t_sec == pytest.approx(10.0, abs=0.2)
    assert overlay.hit_at(px + 4, bar_y) is None
    assert tuple(surface.get_at((thumb_x, bar_y)))[:3] == palette().timeline_scroll_thumb
    assert tuple(surface.get_at((track_x, bar_y)))[:3] == palette().timeline_scroll_rail
    # 80 hidden seconds over the thumb's free travel.
    travel = bar_width - round(bar_width * 0.2)
    assert overlay.scrollbar_sec_per_px() == pytest.approx(80.0 / travel, rel=0.01)


def test_scrollbar_cannot_move_at_full_zoom() -> None:
    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    _draw(overlay, surface, strip_view_state(duration_sec=100.0))
    assert overlay.scrollbar_sec_per_px() == 0.0
    # Only the rail shows: no thumb to mistake for a full level bar.
    from cleave.viz.theme import palette

    px, py, _, ph = overlay.panel_rect
    bar_left, bar_width = overlay.bar_layout
    metrics = timeline_ui_metrics()
    mid_y = py + ph - metrics.padding - metrics.scrollbar_height // 2 - 1
    top_y = py + ph - metrics.padding - metrics.scrollbar_height
    mid_x = px + bar_left + bar_width // 2
    assert tuple(surface.get_at((mid_x, mid_y)))[:3] == palette().timeline_scroll_rail
    assert tuple(surface.get_at((mid_x, top_y)))[:3] != palette().timeline_scroll_rail


def test_playhead_and_cues_outside_the_window_are_not_drawn() -> None:
    from cleave.viz.theme import palette

    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    lanes = {"layer_1": TimelineLane(baseline=1.0, cues=[SlotCue(t=10.0, level=0.0)])}
    state = strip_view_state(duration_sec=100.0, position_sec=10.0, lanes=lanes)
    _draw(overlay, surface, _zoomed(state, 40.0, 60.0))

    px, py, _, _ = overlay.panel_rect
    bar_left, bar_width = overlay.bar_layout
    _, _, row_y, _, row_h, _ = overlay.row_layout[0]
    y = py + row_y + row_h // 2
    row = {
        tuple(surface.get_at((px + bar_left + dx, y)))[:3] for dx in range(bar_width)
    }
    # The cue at 10s switched the layer off, so the window shows one flat bar.
    assert row == {palette().timeline_off_segment}
    assert palette().playhead not in row and palette().playhead_flash not in row
    assert overlay._cache.last_playhead_rect is None


def test_zoomed_level_bar_cuts_segments_at_the_window_edges() -> None:
    from cleave.viz.theme import palette
    from cleave.viz.timeline_strip_static import track_color

    pygame.init()
    overlay = TimelineOverlay()
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=[SlotCue(t=10.0, level=1.0), SlotCue(t=50.0, level=0.0)],
        )
    }
    state = strip_view_state(duration_sec=100.0, position_sec=0.0, lanes=lanes)
    _draw(overlay, surface, _zoomed(state, 40.0, 60.0))

    px, py, _, _ = overlay.panel_rect
    bar_left, bar_width = overlay.bar_layout
    _, _, row_y, _, row_h, _ = overlay.row_layout[0]
    y = py + row_y + row_h // 2
    # On from before the window to its middle, then off.
    assert tuple(surface.get_at((px + bar_left + 2, y)))[:3] == track_color(0)
    assert tuple(surface.get_at((px + bar_left + bar_width // 4, y)))[:3] == track_color(0)
    assert (
        tuple(surface.get_at((px + bar_left + 3 * bar_width // 4, y)))[:3]
        == palette().timeline_off_segment
    )


def test_each_track_has_its_own_on_colour() -> None:
    from cleave.viz.timeline_strip_static import track_color

    colors = [track_color(index) for index in range(8)]
    assert len(set(colors)) == 8


def _hit_clips() -> list:
    from cleave.timeline import lane_clips

    lane = TimelineLane(
        baseline=0.0,
        cues=[
            SlotCue(t=20.0, level=1.0),
            SlotCue(t=40.0, level=0.5),
            SlotCue(t=60.0, level=0.0),
            SlotCue(t=80.0, level=1.0),
            SlotCue(t=80.4, level=0.0),
        ],
    )
    return lane_clips(lane, duration_sec=100.0)


def _clip_hit(x: float):
    from cleave.viz.timeline_strip_hit import clip_hit_at_x

    # One pixel per tenth of a second: bar pixel = 100 + t * 10.
    return clip_hit_at_x(
        _hit_clips(),
        x,
        bar_left=100,
        bar_width=1000,
        view_start_sec=0.0,
        view_end_sec=100.0,
    )


def test_clip_hit_edge_wins_over_body_at_the_threshold() -> None:
    from cleave.viz.timeline_strip_hit import CLIP_EDGE_HIT_PX

    start_x = 100 + 200
    assert _clip_hit(start_x) == (20.0, "start")
    assert _clip_hit(start_x + CLIP_EDGE_HIT_PX) == (20.0, "start")
    assert _clip_hit(start_x + CLIP_EDGE_HIT_PX + 1) == (20.0, None)
    # An edge is reachable from just outside the clip; beyond that is a gap.
    assert _clip_hit(start_x - CLIP_EDGE_HIT_PX) == (20.0, "start")
    assert _clip_hit(start_x - CLIP_EDGE_HIT_PX - 1) is None
    end_x = 100 + 600
    assert _clip_hit(end_x - 1) == (40.0, "end")
    assert _clip_hit(end_x + CLIP_EDGE_HIT_PX) == (40.0, "end")


def test_clip_hit_butted_boundary_rolls_in_the_middle_and_trims_each_side() -> None:
    from cleave.viz.timeline_strip_hit import CLIP_EDGE_HIT_PX, CLIP_ROLL_HIT_PX

    boundary_x = 100 + 400
    reach = CLIP_ROLL_HIT_PX + CLIP_EDGE_HIT_PX
    assert _clip_hit(boundary_x) == (20.0, "roll")
    assert _clip_hit(boundary_x - CLIP_ROLL_HIT_PX) == (20.0, "roll")
    assert _clip_hit(boundary_x + CLIP_ROLL_HIT_PX) == (20.0, "roll")
    # Just inside the earlier clip trims its end; just inside the later clip
    # trims its start.
    assert _clip_hit(boundary_x - CLIP_ROLL_HIT_PX - 1) == (20.0, "end")
    assert _clip_hit(boundary_x - reach) == (20.0, "end")
    assert _clip_hit(boundary_x - reach - 1) == (20.0, None)
    assert _clip_hit(boundary_x + CLIP_ROLL_HIT_PX + 1) == (40.0, "start")
    assert _clip_hit(boundary_x + reach) == (40.0, "start")
    assert _clip_hit(boundary_x + reach + 1) == (40.0, None)


def test_clip_hit_keeps_the_body_of_a_narrow_clip_grabbable() -> None:
    # The clip at 80 s is four pixels wide.
    assert _clip_hit(100 + 800) == (80.0, "start")
    assert _clip_hit(100 + 802) == (80.0, None)
    assert _clip_hit(100 + 804) == (80.0, "end")


def test_hit_at_reports_the_clip_and_edge_under_a_row_point() -> None:
    from cleave.viz.timeline_strip_layout import time_to_x

    pygame.init()
    overlay = TimelineOverlay(padding=8, row_gap=4)
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    state = strip_view_state(
        duration_sec=100.0,
        layer_z_order=["layer_1", "layer_2"],
        lanes={
            "layer_1": TimelineLane(
                baseline=0.0,
                cues=[SlotCue(t=20.0, level=1.0), SlotCue(t=60.0, level=0.0)],
            ),
            "layer_2": make_lane(False),
        },
    )
    _draw(overlay, surface, state)
    px, py, _, _ = overlay.panel_rect
    bar_left, bar_width = overlay.bar_layout
    rows = overlay.row_layout

    def hit(t_sec: float, row: int = 0, dx: int = 0):
        x = px + time_to_x(t_sec, bar_left, bar_width, 0.0, 100.0) + dx
        return overlay.hit_at(x, py + rows[row][2] + rows[row][4] // 2)

    body = hit(40.0)
    assert (body.clip_start, body.clip_grip) == (20.0, None)
    assert (hit(20.0).clip_start, hit(20.0).clip_grip) == (20.0, "start")
    assert (hit(60.0, dx=-2).clip_start, hit(60.0, dx=-2).clip_grip) == (20.0, "end")
    gap = hit(80.0)
    assert (gap.clip_start, gap.clip_grip) == (None, None)
    other_row = hit(40.0, row=1)
    assert (other_row.clip_start, other_row.clip_grip) == (None, None)
    # The ruler and the row label name no clip.
    assert overlay.hit_at(px + 10, py + rows[0][2] + 1).clip_start is None


def _compose_bytes(overlay: TimelineOverlay, state: TimelineViewState) -> bytes:
    from cleave.viz.timeline_strip_layout import timeline_band_height_px

    band_h = timeline_band_height_px(len(state.layer_z_order))
    composed = overlay.compose_panel(
        state,
        viewport_width=1280,
        viewport_height=720,
        timeline_rect=(0, 720 - band_h, 1280, band_h),
    )
    assert composed is not None
    return pygame.image.tobytes(composed.upload_surface, "RGBA")


def test_incremental_compose_matches_full_rebuild(monkeypatch) -> None:
    """Each live change, patched in place, leaves the pixels a fresh compose draws."""
    pygame.init()
    ticks = [100_000]
    monkeypatch.setattr("pygame.time.get_ticks", lambda: ticks[0])
    slot = DEFAULT_LAYER_SLOTS[0]
    lanes = {
        slot: TimelineLane(
            baseline=0.0,
            cues=[
                SlotCue(t=10.0, level=1.0, role="lead"),
                SlotCue(t=30.0, level=0.0, role="pulse"),
            ],
        )
    }
    state = strip_view_state(
        lanes=lanes,
        position_sec=5.0,
        song_marker_times=(20.0, 40.0),
        selected_song_marker_index=1,
        armed_slots={DEFAULT_LAYER_SLOTS[1]},
    )
    overlay = TimelineOverlay()
    _compose_bytes(overlay, state)

    steps = [
        # The playhead crosses a marker and the selected marker.
        dict(position_sec=10.0),
        dict(position_sec=20.0),
        dict(position_sec=30.0),
        dict(position_sec=40.0),
        dict(hover_button="play"),
        dict(hover_button="record"),
        dict(hover_button="grid"),
        dict(snap_on=True),
        dict(hover_button=None),
        dict(arm_flash_start_ms={DEFAULT_LAYER_SLOTS[2]: ticks[0]}),
        dict(arm_flash_start_ms={}),
        dict(song_marker_flash_start_ms=ticks[0]),
        dict(song_marker_flash_start_ms=None),
        dict(paused=False, position_sec=41.0),
    ]
    for step in steps:
        ticks[0] += 1_000
        for name, value in step.items():
            setattr(state, name, value)
        incremental = _compose_bytes(overlay, state)
        assert incremental == _compose_bytes(TimelineOverlay(), state), step


def test_unchanged_frame_skips_fill_and_live_patch(monkeypatch) -> None:
    pygame.init()
    monkeypatch.setattr("pygame.time.get_ticks", lambda: 100_000)
    state = strip_view_state(position_sec=50.0)
    overlay = TimelineOverlay()
    _compose_bytes(overlay, state)

    calls: list[str] = []
    monkeypatch.setattr(
        "cleave.viz.timeline_strip_static.StaticLayers.lay",
        lambda *a, **k: calls.append("compose"),
    )
    monkeypatch.setattr(
        "cleave.viz.timeline_overlay.patch_live_overlay",
        lambda *a, **k: calls.append("patch") or [],
    )
    _compose_bytes(overlay, state)
    assert calls == []

    state.position_sec = 51.0
    _compose_bytes(overlay, state)
    assert calls == ["patch"]


def _draw_grid_strip(*, show: bool, level: float = 1.0):
    pygame.init()
    overlay = TimelineOverlay()
    state = strip_view_state(
        lanes={"layer_1": TimelineLane(baseline=0.0, cues=[SlotCue(t=0.0, level=level)])},
        layer_z_order=["layer_1", "layer_2"],
        show_bar_grid=show,
        bar_grid_times=(0.0, 25.0, 50.0, 75.0),
        beat_grid_times=(),
    )
    surface = pygame.Surface((1280, 400), pygame.SRCALPHA)
    overlay.draw(surface, state, timeline_rect=(0, 100, 1280, 300))
    layout = overlay.layout
    assert layout is not None
    return overlay, layout, surface


def _bar_pixel(layout, surface, x: int, row: int, where: float):
    rect = layout.bar_rect(layout.row_y(row))
    return tuple(surface.get_at((x, layout.panel_y + rect.y + int(rect.h * where))))


@pytest.mark.parametrize("where", (0.25, 0.9))
def test_bar_grid_shows_over_clips_and_off_rows(where: float) -> None:
    for row in (0, 1):
        _overlay, layout, surface = _draw_grid_strip(show=True, level=0.5)
        x = layout.bar_left + layout.bar_width // 4
        on_line = _bar_pixel(layout, surface, x, row, where)
        assert on_line != _bar_pixel(layout, surface, x + 4, row, where)
        assert on_line[3] == 255
        _overlay, layout, surface = _draw_grid_strip(show=False, level=0.5)
        assert _bar_pixel(layout, surface, x, row, where) == _bar_pixel(
            layout, surface, x + 4, row, where
        )


def test_bar_lane_adds_height_and_seeks_like_the_ruler() -> None:
    _o, plain, _s = _draw_grid_strip(show=False)
    overlay, layout, surface = _draw_grid_strip(show=True)
    assert plain.bar_lane_h == 0
    assert layout.bar_lane_h > 0
    assert layout.band_h == plain.band_h + layout.bar_lane_h
    assert layout.ruler_h == plain.ruler_h
    assert layout.transport_rects() == plain.transport_rects()
    lane_y = layout.panel_y - layout.badge_reserve + layout.ruler_h
    x = layout.bar_left + layout.bar_width // 2
    hit = overlay.hit_at(x, lane_y + layout.bar_lane_h // 2)
    assert hit is not None
    assert hit.row is None
    assert hit.t_sec == pytest.approx(50.0, abs=0.2)
    bottom = lane_y + layout.bar_lane_h - 1
    assert tuple(surface.get_at((x, bottom)))[:3] == palette().muted


def test_band_height_makes_room_for_the_bar_lane() -> None:
    from cleave.viz.timeline_strip_layout import timeline_band_height_px

    _o, layout, _s = _draw_grid_strip(show=True)
    assert (
        timeline_band_height_px(2, bar_lane=True) - timeline_band_height_px(2)
        == layout.bar_lane_h
    )


def test_hidden_preset_names_draw_no_names_or_continue_arrows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from dataclasses import replace

    from cleave.viz.preset_schedule import RowPresets

    pygame.init()
    # The first clip names what the row does; the second shows the arrow.
    state = strip_view_state(
        lanes={
            "layer_1": TimelineLane(
                baseline=1.0,
                cues=[SlotCue(t=40.0, level=0.0), SlotCue(t=60.0, level=1.0)],
            )
        },
        layer_z_order=["layer_1"],
        submenu_focused=False,
    )
    state = replace(state, presets={"layer_1": RowPresets("off", layer_preset="x.milk")})
    calls: list[object] = []
    monkeypatch.setattr(
        "cleave.viz.timeline_strip_static._draw_clip_label",
        lambda *a, **k: calls.append(a),
    )

    def draw(view) -> int:
        calls.clear()
        surface = pygame.Surface((1280, 400), pygame.SRCALPHA)
        TimelineOverlay().draw(surface, view, timeline_rect=(0, 100, 1280, 300))
        return len(calls)

    assert draw(state) == 2
    assert draw(replace(state, show_preset_names=False)) == 0


def test_clip_label_font_size_follows_opacity_and_row_height() -> None:
    from cleave.viz.timeline_strip_static import clip_label_font_size

    assert clip_label_font_size(1.0, 40) == 33
    assert clip_label_font_size(0.5, 40) == 33
    assert clip_label_font_size(0.45, 40) == 30
    # Floors at the smallest size and never hides.
    assert clip_label_font_size(0.0, 40) == 27
    # Taller rows grow the name a little, up to 30% more.
    assert clip_label_font_size(1.0, 40, row_growth=1.2) == 35
    assert clip_label_font_size(1.0, 40, row_growth=3.0) == 43
    assert clip_label_font_size(1.0, 40, row_growth=0.5) == 33


_EIGHT = [f"layer_{n}" for n in range(1, 9)]


def _compose_short(
    overlay: TimelineOverlay, *, row_offset: int = 0, band_h: int | None = None, **kwargs
):
    """Eight rows in a band with room for two, unless *band_h* says otherwise."""
    pygame.init()
    state = strip_view_state(
        layer_z_order=list(_EIGHT), **kwargs
    )
    state.row_offset = row_offset
    if band_h is None:
        band_h = timeline_band_min_height_px(8)
    composed = overlay.compose_panel(
        state,
        viewport_width=900,
        viewport_height=700,
        timeline_rect=(0, 700 - band_h, 900, band_h),
    )
    assert composed is not None and overlay.layout is not None
    return composed, overlay.layout


def test_a_short_band_keeps_its_ruler_and_scrollbar_and_scrolls_the_rows() -> None:
    overlay = TimelineOverlay()
    composed, layout = _compose_short(overlay)
    assert layout.panel_h + layout.badge_reserve == timeline_band_min_height_px(8)
    assert layout.rows.viewport_h == 2 * layout.row_h + layout.row_gap
    assert layout.row_h == timeline_ui_metrics().row_height
    assert [entry[0] for entry in overlay.row_layout] == [0, 1]
    assert overlay.rows_extent(
        strip_view_state(layer_z_order=list(_EIGHT)), timeline_band_min_height_px(8)
    ) == layout.rows
    _composed, scrolled = _compose_short(overlay, row_offset=10_000)
    assert scrolled.row_offset == scrolled.rows.max_offset
    assert [entry[0] for entry in overlay.row_layout] == [6, 7]
    assert scrolled.scrollbar_rect == layout.scrollbar_rect
    assert scrolled.bar_bottom == layout.bar_bottom


def test_no_rows_scrollbar_while_every_row_is_in_view() -> None:
    overlay = TimelineOverlay()
    fit = timeline_band_height_px(8)
    for band_h in (fit, fit + 100):
        _composed, layout = _compose_short(overlay, band_h=band_h, row_offset=50)
        assert layout.row_offset == 0 and layout.rows_scrollbar_rect is None
        assert layout.rows_right == layout.panel_w - layout.padding
        assert not overlay.wheel_scrolls_rows_at(layout.padding + 1, 700 - 40)


def test_hits_on_scrolled_rows_stop_at_the_rows_area() -> None:
    overlay = TimelineOverlay()
    _composed, first = _compose_short(overlay)
    half = first.row_h // 2
    _composed, layout = _compose_short(overlay, row_offset=first.rows.pitch + half)
    x = layout.panel_x + layout.padding + 1
    top = layout.panel_y + layout.bar_top
    bottom = layout.panel_y + layout.bar_bottom

    def row_at(y: float):
        hit = overlay.hit_at(x, y)
        return None if hit is None else hit.row

    # Row 1 is half hidden: its lower half is on, its upper half is the ruler's.
    assert row_at(top) == 1
    assert row_at(top + layout.row_h - half) is None
    assert row_at(top + layout.row_h - half + layout.row_gap) == 2
    assert row_at(top - 1) is None
    assert row_at(bottom) is None
    bar_x = layout.panel_x + layout.bar_left + 5
    assert overlay.hit_at(bar_x, bottom).target in ("scroll_thumb", "scroll_track")
    assert overlay.row_label_rect(0)[3] == 0
    assert overlay.row_label_rect(1)[1:4:2] == (top, layout.row_h - half)


def test_rows_scrollbar_hits_and_wheel_area() -> None:
    overlay = TimelineOverlay()
    _composed, layout = _compose_short(overlay)
    x = layout.panel_x + layout.rows_right + 2
    top = layout.panel_y + layout.bar_top
    assert overlay.hit_at(x, top).target == "rows_thumb"
    assert overlay.hit_at(x, top + layout.rows.viewport_h - 1).target == "rows_track"
    assert overlay.wheel_scrolls_rows_at(x, top)
    assert overlay.wheel_scrolls_rows_at(layout.panel_x + layout.padding, top)
    assert not overlay.wheel_scrolls_rows_at(layout.panel_x + layout.bar_left, top)
    assert not overlay.wheel_scrolls_rows_at(layout.panel_x + layout.padding, top - 2)
    _thumb_y, thumb_h = layout.rows_thumb_span()
    travel = layout.rows.viewport_h - thumb_h
    assert overlay.rows_px_per_px() * travel == pytest.approx(layout.rows.max_offset)
    middle = overlay.rows_offset_centred_at(top + layout.rows.viewport_h / 2)
    assert middle == pytest.approx(layout.rows.max_offset / 2)


def test_half_hidden_row_never_draws_outside_the_rows_area(monkeypatch) -> None:
    """Armed, selected, and focused rows at both edges leave the rest alone."""
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: 0)

    def outside(**kwargs) -> tuple[bytes, bytes]:
        overlay = TimelineOverlay()
        composed, layout = _compose_short(overlay, row_offset=33, **kwargs)
        upload = composed.upload_surface
        top = layout.badge_reserve + layout.bar_top
        bottom = layout.badge_reserve + layout.bar_bottom
        width = upload.get_width()
        corner = layout.transport_rects()[-1]
        ruler_x = corner[0] + corner[2]
        return (
            pygame.image.tobytes(
                upload.subsurface((ruler_x, 0, width - ruler_x, top)), "RGBA"
            ),
            pygame.image.tobytes(
                upload.subsurface((0, bottom, width, upload.get_height() - bottom)),
                "RGBA",
            ),
        )

    plain = outside()
    for row in (1, 3):
        slot = _EIGHT[row]
        assert plain == outside(
            armed_slots={slot},
            focus_row=row,
            submenu_focused=True,
            clip_selection=ClipSelection.of([(slot, 0.0)]),
            selected_clip_flash_start_ms=0,
        )


def test_scrolling_redraws_the_same_as_a_fresh_strip() -> None:
    kept = TimelineOverlay()
    for offset in (0, 13, 200, 0):
        state = dict(row_offset=offset, armed_slots={"layer_1", "layer_2"})
        reused, _layout = _compose_short(kept, **state)
        fresh, _layout = _compose_short(TimelineOverlay(), **state)
        assert pygame.image.tobytes(reused.upload_surface, "RGBA") == pygame.image.tobytes(
            fresh.upload_surface, "RGBA"
        )
