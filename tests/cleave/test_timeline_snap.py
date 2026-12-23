"""Tests for per-lane timeline beat snapping and bar-grid nudge."""

from __future__ import annotations

import pytest

from cleave.timeline import (
    SlotCue,
    TimelineLane,
    shift_bars_by_beats,
    shift_lane_cues_by_beats,
    snap_lane_to_beats,
    snap_placement_time,
    snap_time_to_grid,
)


def _as_level(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    return float(value)


def _lane(
    baseline,
    *transitions,
) -> TimelineLane:
    base = _as_level(baseline)
    return TimelineLane(
        baseline=base,
        cues=[SlotCue(t=t, level=float(_as_level(level))) for t, level in transitions],
    )


def test_snap_time_to_grid_nearest_beat() -> None:
    assert snap_time_to_grid(0.4, (0.0, 1.0, 2.0)) == 0.0
    assert snap_time_to_grid(0.6, (0.0, 1.0, 2.0)) == 1.0


def test_snap_time_to_grid_nearest_bar() -> None:
    bars = (0.0, 4.0, 8.0)
    assert snap_time_to_grid(3.1, bars) == 4.0
    assert snap_time_to_grid(1.0, bars) == 0.0


def test_snap_time_to_grid_earlier_on_tie() -> None:
    assert snap_time_to_grid(0.5, (0.0, 1.0)) == 0.0


def test_snap_time_to_grid_empty_returns_t() -> None:
    assert snap_time_to_grid(1.25, ()) == 1.25


def test_snap_placement_time_modes() -> None:
    beats = (0.0, 1.0, 2.0)
    bars = (0.0, 4.0)
    assert snap_placement_time(0.6, "off", beat_times=beats, bar_times=bars) == 0.6
    assert snap_placement_time(0.6, "beat", beat_times=beats, bar_times=bars) == 1.0
    assert snap_placement_time(1.5, "bar", beat_times=beats, bar_times=bars) == 0.0
    assert snap_placement_time(0.6, "beat", beat_times=(), bar_times=bars) == 0.6


def test_snap_placement_time_bar_uses_phase() -> None:
    beats = tuple(float(b) for b in range(12))
    bars = (0.0, 4.0, 8.0)
    # +1 phase moves the bar grid to 1, 5, 9.
    assert snap_placement_time(
        4.4, "bar", beat_times=beats, bar_times=bars, bar_phase=1
    ) == 5.0
    assert snap_placement_time(
        4.4, "bar", beat_times=beats, bar_times=bars, bar_phase=0
    ) == 4.0
    # Phase does not affect beat snap.
    assert snap_placement_time(
        4.4, "beat", beat_times=beats, bar_times=bars, bar_phase=1
    ) == 4.0


def test_snap_placement_time_free_outside_grid() -> None:
    beats = (10.0, 11.0, 12.0, 13.0)
    bars = (10.0, 14.0, 18.0)
    # Intro before the grid (minus half an interval) places freely.
    assert snap_placement_time(2.0, "beat", beat_times=beats) == 2.0
    assert snap_placement_time(9.4, "beat", beat_times=beats) == 9.4
    assert snap_placement_time(9.6, "beat", beat_times=beats) == 10.0
    assert snap_placement_time(7.9, "bar", bar_times=bars) == 7.9
    assert snap_placement_time(8.1, "bar", bar_times=bars) == 10.0
    # Outro past the grid (plus half an interval) places freely.
    assert snap_placement_time(13.4, "beat", beat_times=beats) == 13.0
    assert snap_placement_time(13.6, "beat", beat_times=beats) == 13.6
    assert snap_placement_time(19.9, "bar", bar_times=bars) == 18.0
    assert snap_placement_time(20.1, "bar", bar_times=bars) == 20.1


def test_snap_empty_cues_noop() -> None:
    lane = _lane(True)
    assert snap_lane_to_beats(lane, (0.0, 1.0, 2.0)).cues == []


def test_snap_empty_beats_noop() -> None:
    lane = _lane(None, (0.4, True))
    result = snap_lane_to_beats(lane, [])
    assert result.cues == [SlotCue(t=0.4, level=1.0)]


def test_snap_nearest_beat() -> None:
    lane = _lane(False, (0.1, True), (0.9, False))
    result = snap_lane_to_beats(lane, (0.0, 1.0, 2.0))
    assert result.cues == [
        SlotCue(t=0.0, level=1.0),
        SlotCue(t=1.0, level=0.0),
    ]


def test_snap_midpoint_tie_prefers_earlier() -> None:
    lane = _lane(False, (0.5, True))
    result = snap_lane_to_beats(lane, (0.0, 1.0))
    assert result.cues == [SlotCue(t=0.0, level=1.0)]


def test_snap_extrapolates_outside_range_via_median_interval() -> None:
    lane = _lane(False, (-0.4, True), (4.4, False))
    result = snap_lane_to_beats(lane, (1.0, 2.0, 3.0))
    assert result.cues == [
        SlotCue(t=0.0, level=1.0),
        SlotCue(t=4.0, level=0.0),
    ]


def test_snap_extrapolation_before_zero_clamps_non_negative() -> None:
    # Late first beat: cue at 0 must not snap to a virtual negative grid point.
    lane = _lane(False, (0.0, True))
    result = snap_lane_to_beats(lane, (6.24, 6.82, 7.4, 7.98))
    assert result.cues == [SlotCue(t=0.0, level=1.0)]


def test_snap_extrapolation_midpoint_prefers_earlier() -> None:
    lane = _lane(False, (3.5, True))
    result = snap_lane_to_beats(lane, (1.0, 2.0, 3.0))
    assert result.cues == [SlotCue(t=3.0, level=1.0)]


def test_snap_merges_collisions_within_lane() -> None:
    lane = _lane(False, (0.1, True), (0.2, False), (0.9, True))
    result = snap_lane_to_beats(lane, (0.0, 1.0))
    # 0.1 and 0.2 both snap to 0.0; last-wins -> False; 0.9 -> 1.0 True
    assert result.cues == [SlotCue(t=1.0, level=1.0)]


def test_snap_single_beat_snaps_everything() -> None:
    lane = _lane(True, (0.0, True), (10.0, False))
    result = snap_lane_to_beats(lane, (2.5,))
    assert result.cues == [SlotCue(t=2.5, level=0.0)]


def test_snap_preserves_baseline() -> None:
    lane = _lane(True, (0.1, False))
    result = snap_lane_to_beats(lane, (0.0, 1.0))
    assert result.baseline == 1.0
    assert result.cues == [SlotCue(t=0.0, level=0.0)]


def test_shift_bars_by_beats_offsets() -> None:
    beat_times = tuple(float(i) for i in range(8))
    downbeats = (0.0, 4.0)
    assert shift_bars_by_beats(downbeats, beat_times, 0) == (0.0, 4.0)
    assert shift_bars_by_beats(downbeats, beat_times, 1) == (1.0, 5.0)
    assert shift_bars_by_beats(downbeats, beat_times, 2) == (2.0, 6.0)
    assert shift_bars_by_beats(downbeats, beat_times, 3) == (3.0, 7.0)


def test_shift_bars_by_beats_clamps() -> None:
    beat_times = (0.0, 1.0, 2.0, 3.0)
    assert shift_bars_by_beats((0.0, 3.0), beat_times, 2) == (2.0, 3.0)
    assert shift_bars_by_beats((0.0,), beat_times, -1) == (0.0,)


def test_shift_bars_by_beats_nearest_and_empty() -> None:
    beat_times = (0.0, 1.0, 2.0, 3.0, 4.0)
    assert shift_bars_by_beats((0.4, 3.6), beat_times, 1) == (1.0, 4.0)
    assert shift_bars_by_beats((), beat_times, 1) == ()
    assert shift_bars_by_beats((0.0,), (), 1) == ()


def test_shift_lane_cues_by_beats_offsets() -> None:
    lane = _lane(False, (0.1, True), (2.1, False))
    result = shift_lane_cues_by_beats(lane, (0.0, 1.0, 2.0, 3.0), 1)
    assert result.cues == [
        SlotCue(t=1.0, level=1.0),
        SlotCue(t=3.0, level=0.0),
    ]


def test_shift_lane_cues_by_beats_clamps_and_canonicalizes() -> None:
    lane = _lane(False, (0.0, True), (0.1, False))
    result = shift_lane_cues_by_beats(lane, (0.0, 1.0), -1)
    assert result.cues == []
    # Both cues collapse onto beat 1 as False; matches baseline -> dropped.
    result_fwd = shift_lane_cues_by_beats(lane, (0.0, 1.0), 1)
    assert result_fwd.cues == []
    lane_on = _lane(False, (0.0, True), (0.9, True))
    result_on = shift_lane_cues_by_beats(lane_on, (0.0, 1.0), 1)
    assert result_on.cues == [SlotCue(t=1.0, level=1.0)]


def test_shift_lane_cues_before_first_beat_keeps_song_start() -> None:
    # Intro before beat tracking: a cue at 0 shifts by one beat, not onto
    # the first detected beat.
    beats = (10.0, 11.0, 12.0, 13.0)
    lane = _lane(False, (0.0, True), (12.0, False))
    result = shift_lane_cues_by_beats(lane, beats, 1)
    assert result.cues == [
        SlotCue(t=1.0, level=1.0),
        SlotCue(t=13.0, level=0.0),
    ]
    restored = shift_lane_cues_by_beats(result, beats, -1)
    assert restored.cues == [
        SlotCue(t=0.0, level=1.0),
        SlotCue(t=12.0, level=0.0),
    ]


def test_shift_lane_cues_by_beats_empty_noop() -> None:
    lane = _lane(None, (0.4, True))
    assert shift_lane_cues_by_beats(lane, (), 1).cues == [SlotCue(t=0.4, level=1.0)]
    assert shift_lane_cues_by_beats(_lane(True), (0.0, 1.0), 1).cues == []


def test_snap_carries_the_grid_on_from_the_last_beat() -> None:
    # Uneven beats: a grid counted from the first beat would miss the last one.
    beats = [0.0, 1.0, 2.0, 3.3]
    lane = TimelineLane(baseline=0.0, cues=[SlotCue(t=3.300001, level=1.0)])
    assert snap_lane_to_beats(lane, beats).cues[0].t == pytest.approx(3.3)
    late = TimelineLane(baseline=0.0, cues=[SlotCue(t=4.2, level=1.0)])
    assert snap_lane_to_beats(late, beats).cues[0].t == pytest.approx(4.3)
    # A cue is never pushed past the end of the song.
    assert snap_lane_to_beats(late, beats, duration_sec=4.25).cues[0].t == 4.2
