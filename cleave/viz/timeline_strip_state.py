"""Timeline strip view state and the per-row data drawn from it."""

from __future__ import annotations

import bisect
from collections.abc import Sequence
from dataclasses import dataclass, field

from cleave.layer_order import text_layer_id_of, visualizer_slots
from cleave.text_layers import TextClip
from cleave.viz.clip_selection import EMPTY_SELECTION, ClipSelection
from cleave.viz.preset_schedule import RowPresets
from cleave.viz.text_cards import text_clip_motion_sec
from cleave.song_markers import SongIntensity, SongMarkerType
from cleave.timeline import (
    ClipGrip,
    SlotCue,
    TimelineClip,
    TimelineFadeGroup,
    TimelineLane,
    lane_clips,
    lane_level_breakpoints,
    lane_tick_times,
    levels_equal,
    opening_cue,
    whole_song_lane,
)


@dataclass(frozen=True)
class TextRow:
    """A text layer's row: ``key`` is its row key (``strip_rows``), and its
    power button is ``enabled``, the layer's own on/off switch."""

    key: str
    name: str
    enabled: bool
    clips: tuple[TextClip, ...] = ()


@dataclass
class TimelineViewState:
    # Every row's key, top to bottom.
    row_keys: tuple[str, ...]
    lanes: dict[str, TimelineLane]
    position_sec: float
    duration_sec: float
    focus_row: int  # index into row_keys (0 = the top row)
    # What each layer row's label calls it.
    layer_names: dict[str, str] = field(default_factory=dict)
    # Layers that are on, whose power buttons are lit.
    enabled_slots: frozenset[str] = frozenset()
    # Layers showing at the playhead during a take, whose numbers are lit.
    showing_slots: frozenset[str] = frozenset()
    solo_slot: str | None = None
    armed_slots: set[str] = field(default_factory=set)
    recording: bool = False
    paused: bool = True
    locked: bool = False
    # Pointer hover: a row's label or header button as (target, row), drawn
    # in static chrome, or a corner button (live).
    hover_row_target: tuple[str, int] | None = None
    hover_button: str | None = None
    record_start_sec: float | None = None
    record_slot_start_sec: dict[str, float] = field(default_factory=dict)
    record_baseline: dict[str, float] = field(default_factory=dict)
    record_buffer: dict[str, list[SlotCue]] = field(default_factory=dict)
    submenu_focused: bool = False
    # The layer an open preset browser plays on; its row shows as selected.
    browse_slot: str | None = None
    # The row being reordered, by a drag or in move mode.
    moving_row: str | None = None
    arm_flash_start_ms: dict[str, int] = field(default_factory=dict)
    show_bar_grid: bool = False
    # Something snaps, so the corner grid button is lit.
    snap_on: bool = False
    bar_grid_times: tuple[float, ...] = ()
    show_preset_names: bool = True
    glide: float = 0.0
    beat_grid_times: tuple[float, ...] = ()
    song_marker_times: tuple[float, ...] = ()
    # Type of each marker, in step with the times.
    song_marker_types: tuple[SongMarkerType, ...] = ()
    song_marker_intensities: tuple[SongIntensity, ...] = ()
    selected_song_marker_index: int | None = None
    song_marker_flash_start_ms: int | None = None
    # Each layer's hard and soft cut fades. A layer left out has none.
    cut_fades: dict[str, tuple[TimelineFadeGroup, TimelineFadeGroup]] = field(
        default_factory=dict
    )
    # Layer rows whose clips Cleave placed, drawn with a muted fill.
    derived_slots: frozenset[str] = frozenset()
    # What each row with no clips says in their place, by row key.
    empty_rows: dict[str, str] = field(default_factory=dict)
    # Rows, of layers and text, whose own lock holds their clips. ``locked`` is
    # the timeline's, which holds every row's.
    locked_rows: frozenset[str] = frozenset()
    # Rows, of layers and text, that the split screen hides, drawn grey.
    hidden_rows: frozenset[str] = frozenset()
    # The first and last rows of the visualizers in the split screen, which a bar
    # beside them joins. None while it is off or has none.
    split_rows: tuple[int, int] | None = None
    # Layer rows drawn grey: off, or hidden by another layer's solo.
    dimmed_slots: frozenset[str] = frozenset()
    clip_selection: ClipSelection = EMPTY_SELECTION
    selected_clip_flash_start_ms: int | None = None
    # Clip under the pointer: (row, clip start, edge or None for the body).
    hover_clip: tuple[int, float, ClipGrip | None] | None = None
    # Song marker under the pointer or being dragged.
    hover_song_marker_index: int | None = None
    # Visible time window mapped onto the bar. An end of None is the song end.
    view_start_sec: float = 0.0
    view_end_sec: float | None = None
    # Pixels of rows scrolled off the top; the layout clamps it.
    row_offset: int = 0
    # How each row's presets change, for the names on its clips.
    presets: dict[str, RowPresets] = field(default_factory=dict)
    # What the text rows show, front to back.
    text_rows: tuple[TextRow, ...] = ()
    # The row the Post-FX line is just above, or one past the last. None with no
    # line, in preset curation.
    line_row: int | None = None
    # Whether a Post-FX effect is on. The line is dimmed while none is.
    post_fx_on: bool = False

    @property
    def layer_z_order(self) -> tuple[str, ...]:
        """The visualizer rows' keys, front to back."""
        return visualizer_slots(self.row_keys)

    @property
    def text_row_numbers(self) -> frozenset[int]:
        """Which of the rows are text rows."""
        return frozenset(
            row
            for row, key in enumerate(self.row_keys)
            if text_layer_id_of(key) is not None
        )

    def label_drags(self, key: str) -> bool:
        """Whether dragging the row's label reorders it, so hover lights it. As
        ``LayerRowControls.drag_refusal``."""
        return key not in self.locked_rows and not (
            self.recording and key in self.layer_z_order
        )

    @property
    def bar_lane(self) -> bool:
        """True when the numbered bar lane shows under the time ruler."""
        return self.show_bar_grid and bool(self.bar_grid_times)


def view_window(state: TimelineViewState) -> tuple[float, float]:
    """Visible ``(start, end)`` in song seconds."""
    if state.view_end_sec is None:
        return (0.0, state.duration_sec)
    return (state.view_start_sec, state.view_end_sec)


def cue_times_for_stem(
    lane: TimelineLane,
    duration_sec: float,
) -> list[float]:
    """Cue times within ``[0, duration_sec]`` (every stored cue is a real transition)."""
    return lane_tick_times(lane, duration_sec)


def lane_for_view(state: TimelineViewState, slot: str) -> TimelineLane:
    return state.lanes.get(slot) or whole_song_lane()


def recording_view_lane(state: TimelineViewState, slot: str) -> TimelineLane:
    return TimelineLane(
        baseline=state.record_baseline[slot],
        cues=list(state.record_buffer.get(slot, [])),
    )


def level_at_breakpoints(
    breakpoints: list[tuple[float, float]],
    t: float,
) -> float:
    """Linear level along a breakpoint polyline (strip geometry, not smoothstep)."""
    if not breakpoints:
        return 0.0
    if t <= breakpoints[0][0]:
        return float(breakpoints[0][1])
    if t >= breakpoints[-1][0]:
        return float(breakpoints[-1][1])
    for index in range(len(breakpoints) - 1):
        t0, v0 = breakpoints[index]
        t1, v1 = breakpoints[index + 1]
        # Half-open [t0, t1) so a hard step at t1 wins over the prior segment end.
        if t >= t1:
            continue
        if t1 <= t0:
            last = index + 1
            while (
                last + 1 < len(breakpoints)
                and breakpoints[last + 1][0] <= t0
            ):
                last += 1
            return float(breakpoints[last][1])
        u = (t - t0) / (t1 - t0)
        return float(v0 + (v1 - v0) * u)
    return float(breakpoints[-1][1])


def clip_breakpoints(
    breakpoints: list[tuple[float, float]],
    start: float,
    end: float,
) -> list[tuple[float, float]]:
    """Clip a breakpoint polyline to ``[start, end]``, interpolating at the edges.

    A step exactly at ``start`` or ``end`` is kept as its own vertical pair,
    so the segment next to it stays flat instead of ramping across the clip.
    """
    if end <= start or not breakpoints:
        return []
    clipped: list[tuple[float, float]] = [
        (float(t), float(level))
        for t, level in breakpoints
        if start <= t <= end
    ]
    if not clipped or clipped[0][0] > start:
        clipped.insert(0, (start, level_at_breakpoints(breakpoints, start)))
    if clipped[-1][0] < end:
        clipped.append((end, level_at_breakpoints(breakpoints, end)))
    return clipped


def _span_breakpoints_for_lane(
    state: TimelineViewState,
    slot: str,
    lane: TimelineLane,
    *,
    duration_sec: float,
) -> list[tuple[float, float]]:
    """Breakpoints covering ``[0, duration_sec]`` for strip drawing."""
    if duration_sec <= 0.0:
        return []
    hard_cut_fades, soft_cut_fades = state.cut_fades.get(
        slot, (TimelineFadeGroup(), TimelineFadeGroup())
    )
    breakpoints = lane_level_breakpoints(
        lane,
        hard_cut_fades=hard_cut_fades,
        soft_cut_fades=soft_cut_fades,
        duration_sec=duration_sec,
        glide=state.glide,
    )
    if not breakpoints:
        level = float(lane.baseline)
        return [(0.0, level), (duration_sec, level)]
    spanned = list(breakpoints)
    if spanned[0][0] > 0.0:
        spanned.insert(0, (0.0, spanned[0][1]))
    if spanned[-1][0] < duration_sec:
        spanned.append((duration_sec, spanned[-1][1]))
    return spanned


def _extend_breakpoints(
    dest: list[tuple[float, float]],
    more: list[tuple[float, float]],
) -> None:
    for t, level in more:
        if (
            dest
            and dest[-1][0] == t
            and levels_equal(dest[-1][1], level)
        ):
            continue
        dest.append((t, level))


def bar_level_breakpoints_for_row(
    state: TimelineViewState,
    slot: str,
) -> list[tuple[float, float]]:
    """Level breakpoints for one timeline row, including live record preview."""
    duration = state.duration_sec
    if duration <= 0:
        return []
    lane = lane_for_view(state, slot)
    if not (state.recording and slot in state.record_baseline):
        return _span_breakpoints_for_lane(
            state, slot, lane, duration_sec=duration
        )

    record_start = state.record_slot_start_sec.get(slot, state.record_start_sec)
    if record_start is None:
        record_start = state.position_sec
    record_start = max(0.0, min(record_start, duration))
    playhead = max(0.0, min(state.position_sec, duration))

    committed = _span_breakpoints_for_lane(
        state, slot, lane, duration_sec=duration
    )
    result: list[tuple[float, float]] = []

    if record_start > 0.0:
        _extend_breakpoints(result, clip_breakpoints(committed, 0.0, record_start))

    # A start snapped ahead of the playhead has nothing recorded yet.
    effective_end = max(playhead, record_start)
    if effective_end > record_start:
        live = _span_breakpoints_for_lane(
            state,
            slot,
            recording_view_lane(state, slot),
            duration_sec=effective_end,
        )
        _extend_breakpoints(
            result, clip_breakpoints(live, record_start, effective_end)
        )

    if effective_end < duration:
        _extend_breakpoints(
            result, clip_breakpoints(committed, effective_end, duration)
        )
    return result


def row_clips_for_view(state: TimelineViewState, slot: str) -> list[TimelineClip]:
    """The committed clips of one timeline row."""
    return lane_clips(
        lane_for_view(state, slot),
        duration_sec=state.duration_sec,
    )


def clips_for_key(
    state: TimelineViewState, key: str
) -> Sequence[TimelineClip] | Sequence[TextClip]:
    """The clips on the row named *key*, a layer's or a text layer's."""
    for row in state.text_rows:
        if row.key == key:
            return row.clips
    return row_clips_for_view(state, key)


def text_row_breakpoints(
    row: TextRow, duration_sec: float
) -> list[tuple[float, float]]:
    """A text row's level breakpoints: off between its clips, and on each a slope
    up and down as long as its animation, whatever the type."""
    points = [(0.0, 0.0)]
    for clip in row.clips:
        # The animation ends with the song on a clip that runs past it.
        end = min(clip.end, duration_sec) if clip.start < duration_sec else clip.end
        motion = text_clip_motion_sec(clip, duration_sec)
        points += [
            (clip.start, 0.0),
            (clip.start + motion, 1.0),
            (end - motion, 1.0),
            (end, 0.0),
        ]
    points.append((max(duration_sec, points[-1][0]), 0.0))
    return points


def bar_cues_for_row(state: TimelineViewState, slot: str) -> list[SlotCue]:
    """Cues whose ticks are drawn for one timeline row.

    Includes a synthetic ``t=0`` cue when the opening period is on via baseline
    only, so the first section can be selected for cast/blend.
    """
    duration = state.duration_sec
    lane = lane_for_view(state, slot)
    if not (state.recording and slot in state.record_baseline):
        cues = [cue for cue in lane.cues if 0.0 <= cue.t <= duration]
        synthetic = opening_cue(lane)
        if synthetic is not None and duration >= 0.0:
            cues = [synthetic, *cues]
        return cues

    record_start = state.record_slot_start_sec.get(slot, state.record_start_sec)
    if record_start is None:
        record_start = state.position_sec
    playhead = state.position_sec
    effective_end = playhead
    committed = [
        cue
        for cue in lane.cues
        if 0.0 <= cue.t <= duration
        and (cue.t < record_start or cue.t > effective_end)
    ]
    live = [
        cue
        for cue in recording_view_lane(state, slot).cues
        if record_start <= cue.t <= effective_end and cue.t <= duration
    ]
    by_t = {cue.t: cue for cue in committed}
    for cue in live:
        by_t[cue.t] = cue
    synthetic = opening_cue(lane)
    if synthetic is not None and 0.0 not in by_t and duration >= 0.0:
        by_t[0.0] = synthetic
    return [by_t[t] for t in sorted(by_t)]


def bar_tick_times_for_row(state: TimelineViewState, slot: str) -> list[float]:
    """Cue tick times for one timeline row."""
    return [cue.t for cue in bar_cues_for_row(state, slot)]


def playback_bar_text(position_sec: float, downbeat_times: Sequence[float]) -> str:
    """1-based bar at the playhead. Empty grids show an em dash."""
    if not downbeat_times:
        return "—"
    count = bisect.bisect_right(downbeat_times, position_sec)
    return str(max(1, count))
