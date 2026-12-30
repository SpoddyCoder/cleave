"""Shared timeline lane, controller, and strip view-state builders for unit tests."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from cleave.viz.clip_selection import ClipSelection
from cleave.config_schema.layers import DEFAULT_LAYER_SLOTS
from cleave.stems import stem_overlay_header
from cleave.timeline import (
    SlotCue,
    TimelineFadeGroup,
    TimelineLane,
    canonicalize,
    copy_lane,
    whole_song_lane,
)
from cleave.viz.session import LayerRuntime, TuningSession
from cleave.viz.timeline_controls import TimelineControls
from cleave.viz.timeline_strip_state import TextRow, TimelineViewState
from tests.support.config import TEST_LAYER_STEMS
from tests.support.viz import make_playlist, scratch_preset_root, stub_playback_state


def as_level(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    return float(value)


def make_lane(
    baseline,
    *transitions,
) -> TimelineLane:
    base = as_level(baseline)
    cues = [SlotCue(t=t, level=float(as_level(level))) for t, level in transitions]
    return TimelineLane(baseline=base, cues=canonicalize(base, cues))


def make_timeline_controls(
    *,
    slots: tuple[str, ...] = tuple(DEFAULT_LAYER_SLOTS),
    lanes: dict[str, TimelineLane] | None = None,
    focus_row: int = 0,
    armed_slots: set[str] | None = None,
    panel_open: bool = True,
    following: tuple[str, ...] = (),
    position_sec: float = 0.0,
    recording: bool = False,
    beat_times: tuple[float, ...] = (),
    bar_times: tuple[float, ...] = (),
) -> tuple[
    TimelineControls,
    TuningSession,
    list[bool],
    list[bool],
    list[float],
    list[str],
]:
    preset_root = scratch_preset_root()
    session = TuningSession(
        layer_order=list(slots),
        layers={
            slot: LayerRuntime(
                playlist=make_playlist(slot),
                browse_floor=preset_root / slot,
                stem=TEST_LAYER_STEMS.get(slot, "drums"),
                follow_stem=slot in following,
            )
            for slot in slots
        },
    )
    tl = session.timeline
    tl.panel_open = panel_open
    tl.lanes = {
        slot: copy_lane((lanes or {}).get(slot) or whole_song_lane())
        for slot in slots
        if slot not in following
    }
    tl.focus_row = focus_row
    tl.armed_slots = set(armed_slots or ())
    tl.recording = recording

    playback = stub_playback_state()
    playback.player.seek(position_sec)

    visibility_calls: list[bool] = []
    exit_calls: list[bool] = []
    seeks: list[float] = []
    notifications: list[str] = []

    controls = TimelineControls(
        session,
        playback,
        120.0,
        on_visibility_change=lambda: visibility_calls.append(True),
        on_exit_submenu=lambda: exit_calls.append(True),
        on_seek=lambda delta: seeks.append(delta),
        on_notification=notifications.append,
        beat_times=beat_times,
        bar_times=bar_times,
    )
    return controls, session, visibility_calls, exit_calls, seeks, notifications


def with_text_rows(
    state: TimelineViewState, texts: tuple[TextRow, ...], line_row: int | None = None
) -> TimelineViewState:
    """*state* with text rows on top, over the Post-FX line unless *line_row*
    says where it is."""
    return replace(
        state,
        row_keys=(*(text.key for text in texts), *state.row_keys),
        text_rows=texts,
        line_row=len(texts) if line_row is None else line_row,
    )


def strip_view_state(
    *,
    lanes: dict[str, TimelineLane] | None = None,
    enabled_slots: set[str] | None = None,
    showing_slots: set[str] | None = None,
    position_sec: float = 0.0,
    duration_sec: float = 100.0,
    focus_row: int = 0,
    submenu_focused: bool = False,
    armed_slots: set[str] | None = None,
    recording: bool = False,
    record_start_sec: float | None = None,
    record_baseline: dict[str, float] | None = None,
    record_buffer: dict[str, list[SlotCue]] | None = None,
    layer_z_order: list[str] | None = None,
    solo_slot: str | None = None,
    hover_row_target: tuple[str, int] | None = None,
    arm_flash_start_ms: dict[str, int] | None = None,
    show_bar_grid: bool = False,
    bar_grid_times: tuple[float, ...] = (),
    beat_grid_times: tuple[float, ...] = (),
    song_marker_times: tuple[float, ...] = (),
    song_marker_types: tuple[str, ...] = (),
    song_marker_intensities: tuple[str, ...] | None = None,
    selected_song_marker_index: int | None = None,
    hover_song_marker_index: int | None = None,
    song_marker_flash_start_ms: int | None = None,
    hard_cut_fades_enabled: bool = False,
    hard_cut_fade_in: float = 2.0,
    hard_cut_fade_out: float = 2.0,
    hard_cut_crossfade: bool = False,
    soft_cut_fades_enabled: bool = False,
    soft_cut_fade_in: float = 2.0,
    soft_cut_fade_out: float = 2.0,
    soft_cut_crossfade: bool = False,
    clip_selection: ClipSelection | None = None,
    hover_clip: tuple[int, float, str | None] | None = None,
    locked: bool = False,
    selected_clip_flash_start_ms: int | None = None,
) -> TimelineViewState:
    order = list(layer_z_order or list(DEFAULT_LAYER_SLOTS))
    lane_map = dict(lanes or {})
    return TimelineViewState(
        row_keys=tuple(order),
        layer_names={
            slot: stem_overlay_header(TEST_LAYER_STEMS.get(slot, "drums"))
            for slot in order
        },
        lanes=lane_map,
        enabled_slots=frozenset(order if enabled_slots is None else enabled_slots),
        showing_slots=frozenset(showing_slots or ()),
        position_sec=position_sec,
        duration_sec=duration_sec,
        focus_row=focus_row,
        solo_slot=solo_slot,
        hover_row_target=hover_row_target,
        armed_slots=set(armed_slots or ()),
        recording=recording,
        record_start_sec=record_start_sec,
        record_baseline={slot: float(as_level(level)) for slot, level in dict(record_baseline or ()).items()},
        record_buffer=dict(record_buffer or ()),
        submenu_focused=submenu_focused,
        arm_flash_start_ms=dict(arm_flash_start_ms or ()),
        show_bar_grid=show_bar_grid,
        bar_grid_times=bar_grid_times,
        beat_grid_times=beat_grid_times,
        song_marker_times=song_marker_times,
        song_marker_types=song_marker_types,
        song_marker_intensities=(
            ("normal",) * len(song_marker_types)
            if song_marker_intensities is None
            else song_marker_intensities
        ),
        selected_song_marker_index=selected_song_marker_index,
        hover_song_marker_index=hover_song_marker_index,
        song_marker_flash_start_ms=song_marker_flash_start_ms,
        cut_fades=dict.fromkeys(
            layer_z_order or DEFAULT_LAYER_SLOTS,
            (
                TimelineFadeGroup(
                    enabled=hard_cut_fades_enabled,
                    fade_in=hard_cut_fade_in,
                    fade_out=hard_cut_fade_out,
                    crossfade=hard_cut_crossfade,
                ),
                TimelineFadeGroup(
                    enabled=soft_cut_fades_enabled,
                    fade_in=soft_cut_fade_in,
                    fade_out=soft_cut_fade_out,
                    crossfade=soft_cut_crossfade,
                ),
            ),
        ),
        clip_selection=clip_selection or ClipSelection(),
        selected_clip_flash_start_ms=selected_clip_flash_start_ms,
        hover_clip=hover_clip,
        locked=locked,
    )
