"""Retained surfaces and signatures for the bottom timeline strip."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pygame

from cleave.config_schema.layers import MAX_LAYER_COUNT
from cleave.song_markers import SongIntensity, SongMarkerType
from cleave.timeline import SlotCue, TimelineFadeGroup, TimelineLane
from cleave.viz.preset_schedule import RowPresets
from cleave.viz.overlay_primitives import overlay_font, visibility_bucket
from cleave.viz.overlay_upload import OverlayGpuState, UploadSignature
from cleave.viz.theme import (
    palette_generation,
    timeline_panel_height_px,
    timeline_ui_metrics,
    ui_scale_generation,
)
from cleave.viz.timeline_ruler import ruler_font

if TYPE_CHECKING:
    from cleave.viz.timeline_strip_state import TextRow, TimelineViewState


# A cue's drawn fields: time, level, blend, role, cut, recast, anchor, preset.
CueFingerprint = tuple[
    float, float, str | None, str | None, str | None, bool, bool, str | None
]


@dataclass(frozen=True)
class TimelineStaticSignature:
    """Everything affecting strip chrome except live transport/playhead.

    While recording, ``record_playhead_sec`` is included because armed-row bars
    grow with the playhead (see ``bar_level_breakpoints_for_row``). Outside
    recording the playhead is live-patched only.
    """

    row_keys: tuple[str, ...]
    line_row: int | None
    post_fx_on: bool
    text_rows: tuple[TextRow, ...]
    lanes_fingerprint: tuple[
        tuple[
            str,
            float,
            tuple[CueFingerprint, ...],
        ],
        ...,
    ]
    derived_slots: frozenset[str]
    empty_rows: tuple[tuple[str, str], ...]
    locked_rows: frozenset[str]
    dimmed_slots: frozenset[str]
    hidden_rows: frozenset[str]
    split_rows: tuple[int, int] | None
    duration_sec: float
    focus_row: int
    enabled_slots: frozenset[str]
    showing_slots: frozenset[str]
    solo_slot: str | None
    layer_names: tuple[tuple[str, str], ...]
    armed_slots: frozenset[str]
    recording: bool
    submenu_focused: bool
    browse_slot: str | None
    moving_row: str | None
    hover_row_target: tuple[str, int] | None
    record_start_sec: float | None
    record_slot_start_sec: tuple[tuple[str, float], ...]
    record_baseline: tuple[tuple[str, float], ...]
    record_buffer_fingerprint: tuple[
        tuple[str, tuple[CueFingerprint, ...]],
        ...,
    ]
    record_playhead_sec: float | None
    panel_w: int
    panel_h: int
    row_offset: int
    visibility_bucket: int
    show_bar_grid: bool
    show_preset_names: bool
    glide: float
    bar_grid_times: tuple[float, ...]
    beat_grid_times: tuple[float, ...]
    song_marker_times: tuple[float, ...]
    song_marker_types: tuple[SongMarkerType, ...]
    song_marker_intensities: tuple[SongIntensity, ...]
    selected_song_marker_index: int | None
    cut_fades: tuple[tuple[str, tuple[TimelineFadeGroup, TimelineFadeGroup]], ...]
    selected_clips: tuple[tuple[str, float], ...]
    hover_clip: tuple[int, float, str | None] | None
    hover_song_marker_index: int | None
    locked: bool
    view_start_sec: float
    view_end_sec: float | None
    presets: tuple[tuple[str, RowPresets], ...]
    ui_scale_generation: int
    palette_generation: int


@dataclass
class TimelinePanelCache:
    panel: pygame.Surface | None = None
    static_signature: TimelineStaticSignature | None = None
    panel_size: tuple[int, int] | None = None
    gpu: OverlayGpuState = field(default_factory=OverlayGpuState)
    last_live_signature: tuple | None = None
    last_playhead_rect: tuple[int, int, int, int] | None = None
    last_transport_rect: tuple[int, int, int, int] | None = None
    last_flash_rects: tuple[tuple[int, int, int, int], ...] = ()


def _slot_cues_fingerprint(cues: list[SlotCue]) -> tuple[CueFingerprint, ...]:
    return tuple(
        (
            cue.t,
            cue.level,
            cue.blend,
            cue.role,
            cue.cut,
            cue.recast,
            cue.anchor,
            None if cue.preset is None else cue.preset.path,
        )
        for cue in cues
    )


def _lane_fingerprint(
    lane: TimelineLane,
) -> tuple[
    float, tuple[CueFingerprint, ...]
]:
    return (lane.baseline, _slot_cues_fingerprint(lane.cues))


def _lanes_fingerprint(
    lanes: dict[str, TimelineLane],
) -> tuple[
    tuple[
        str,
        float,
        tuple[CueFingerprint, ...],
    ],
    ...,
]:
    return tuple(
        (slot, *_lane_fingerprint(lane))
        for slot, lane in sorted(lanes.items())
    )


def _record_buffer_fingerprint(
    record_buffer: dict[str, list[SlotCue]],
) -> tuple[
    tuple[str, tuple[CueFingerprint, ...]],
    ...,
]:
    return tuple(
        (slot, _slot_cues_fingerprint(cues))
        for slot, cues in sorted(record_buffer.items())
    )


def timeline_static_signature(
    state: TimelineViewState,
    *,
    panel_w: int,
    panel_h: int,
    visibility: float,
    row_offset: int = 0,
) -> TimelineStaticSignature:
    return TimelineStaticSignature(
        row_keys=state.row_keys,
        line_row=state.line_row,
        post_fx_on=state.post_fx_on,
        text_rows=state.text_rows,
        lanes_fingerprint=_lanes_fingerprint(state.lanes),
        derived_slots=state.derived_slots,
        empty_rows=tuple(sorted(state.empty_rows.items())),
        locked_rows=state.locked_rows,
        dimmed_slots=state.dimmed_slots,
        hidden_rows=state.hidden_rows,
        split_rows=state.split_rows,
        duration_sec=state.duration_sec,
        focus_row=state.focus_row,
        enabled_slots=state.enabled_slots,
        showing_slots=state.showing_slots,
        solo_slot=state.solo_slot,
        layer_names=tuple(sorted(state.layer_names.items())),
        armed_slots=frozenset(state.armed_slots),
        recording=state.recording,
        submenu_focused=state.submenu_focused,
        browse_slot=state.browse_slot,
        moving_row=state.moving_row,
        hover_row_target=state.hover_row_target,
        record_start_sec=state.record_start_sec,
        record_slot_start_sec=tuple(sorted(state.record_slot_start_sec.items())),
        record_baseline=tuple(sorted(state.record_baseline.items())),
        record_buffer_fingerprint=_record_buffer_fingerprint(state.record_buffer),
        record_playhead_sec=state.position_sec if state.recording else None,
        panel_w=panel_w,
        panel_h=panel_h,
        row_offset=row_offset,
        visibility_bucket=visibility_bucket(visibility),
        show_bar_grid=state.show_bar_grid,
        show_preset_names=state.show_preset_names,
        glide=state.glide,
        bar_grid_times=state.bar_grid_times,
        beat_grid_times=state.beat_grid_times,
        song_marker_times=state.song_marker_times,
        song_marker_types=state.song_marker_types,
        song_marker_intensities=state.song_marker_intensities,
        selected_song_marker_index=state.selected_song_marker_index,
        cut_fades=tuple(sorted(state.cut_fades.items(), key=lambda item: item[0])),
        selected_clips=state.clip_selection.sorted_keys(),
        hover_clip=state.hover_clip,
        hover_song_marker_index=state.hover_song_marker_index,
        locked=state.locked,
        view_start_sec=state.view_start_sec,
        view_end_sec=state.view_end_sec,
        presets=tuple(sorted(state.presets.items(), key=lambda item: item[0])),
        ui_scale_generation=ui_scale_generation(),
        palette_generation=palette_generation(),
    )


def timeline_upload_signature(
    static_sig: TimelineStaticSignature,
    screen_rect: tuple[int, int, int, int],
    live_sig: tuple,
) -> UploadSignature:
    return UploadSignature(
        active_size=(screen_rect[2], screen_rect[3]),
        screen_rect=screen_rect,
        content_hash=(static_sig, live_sig),
    )


def timeline_bar_lane_px(font_size: int) -> int:
    """Height of the bar lane: one line of the ruler's font."""
    return ruler_font(font_size).get_height()


def timeline_badge_reserve_px(
    *,
    font_size: int | None = None,
    padding: int | None = None,
    bar_lane: bool = False,
) -> int:
    """Height added above the strip for the badge row (time scale, REC) and,
    with *bar_lane*, the bar numbers under it.

    The badge row sits at the top of the band and takes the place of the
    strip's top padding, so only the part taller than that padding is added.
    """
    metrics = timeline_ui_metrics()
    if font_size is None:
        font_size = metrics.font_size
    if padding is None:
        padding = metrics.padding
    badge_h = overlay_font(font_size).get_height() + metrics.rec_badge_pad_y * 2
    lane_h = timeline_bar_lane_px(font_size) if bar_lane else 0
    return max(0, badge_h + metrics.rec_badge_gap - padding) + lane_h


def timeline_panel_max_dimensions(viewport_w: int, viewport_h: int) -> tuple[int, int]:
    """Upload capacity: the full eight-row fit, or the viewport for a taller band."""
    panel_w = max(1, viewport_w)
    panel_h = timeline_panel_height_px(MAX_LAYER_COUNT)
    badge_reserve = timeline_badge_reserve_px(bar_lane=True)
    return panel_w, max(panel_h + badge_reserve, viewport_h)
