"""Tests for per-lane timeline beat snapping and bar-grid nudge."""

from __future__ import annotations

import pytest

from cleave.timeline import (
    SlotCue,
    TimelineLane,
    shift_bars_by_beats,
    shift_times_on_grid,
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


_UNEVEN_BEATS = (2.0, 3.0, 4.0, 5.1, 6.0, 7.0, 8.0, 9.0, 10.0)
# Detected a little off beats 0, 4, and 8.
_OFF_BEAT_BARS = (2.03, 6.02, 9.96)


def _shifted(t: float, delta: int, bar_phase: int = 0) -> float | None:
    result = shift_times_on_grid(
        (t,), _UNEVEN_BEATS, _OFF_BEAT_BARS, bar_phase, delta
    )
    return result.get(t)


@pytest.mark.parametrize("delta", range(-4, 5))
def test_a_time_off_the_grid_never_shifts(delta: int) -> None:
    for t in (5.0, 5.12, 6.01, 2.5, 1.02, 11.4):
        assert _shifted(t, delta) is None


def test_times_on_beats_and_bars_shift_by_whole_beats() -> None:
    assert _shifted(4.0, 1) == 5.1
    assert _shifted(4.0, -2) == 2.0
    # The bar, and the beat beside it.
    assert _shifted(6.02, 1) == 7.0
    assert _shifted(6.0, 1) == 7.0


def test_a_time_on_a_bar_goes_back_to_the_bar() -> None:
    assert _shifted(7.0, -1, bar_phase=1) == 6.02
    # A whole bar on: the bar lands on a bar, the beat beside it on a beat.
    assert _shifted(6.02, 4) == 9.96
    assert _shifted(6.0, 4) == 10.0


def test_off_grid_times_keep_their_place_between_two_beats() -> None:
    def shifted(t: float, delta: int) -> float:
        return shift_times_on_grid(
            (t,), _UNEVEN_BEATS, _OFF_BEAT_BARS, 0, delta, off_grid=True
        )[t]

    assert shifted(2.5, 1) == pytest.approx(3.5)
    # Halfway through a longer beat, then a shorter one.
    assert shifted(3.5, 1) == pytest.approx(4.55)
    assert shifted(3.5, 2) == pytest.approx(5.55)
    assert shifted(3.75, 0) == pytest.approx(3.75)
    # On past the detected beats, either way.
    assert shifted(2.25, -1) == pytest.approx(1.25)
    assert shifted(9.75, 1) == pytest.approx(10.75)
    # Times on the grid move as they do without it.
    assert shifted(6.02, 4) == 9.96
    assert shifted(4.0, 1) == 5.1


def test_the_grid_carries_on_past_the_detected_beats() -> None:
    assert _shifted(1.0, 1) == 2.0
    assert _shifted(1.0, 2) == 3.0
    assert _shifted(2.0, -1) == 1.0
    # Before the song, for the caller to refuse.
    assert _shifted(1.0, -2) == -1.0
    assert _shifted(10.0, 1) == 11.0
    assert _shifted(12.0, -3) == 9.0


def test_no_grid_shifts_nothing() -> None:
    assert shift_times_on_grid((1.0,), (), (), 0, 1) == {}
    assert shift_times_on_grid((1.0,), (1.0,), (1.0,), 0, 1) == {}


def test_snap_carries_the_grid_on_from_the_last_beat() -> None:
    # Uneven beats: a grid counted from the first beat would miss the last one.
    beats = [0.0, 1.0, 2.0, 3.3]
    lane = TimelineLane(baseline=0.0, cues=[SlotCue(t=3.300001, level=1.0)])
    assert snap_lane_to_beats(lane, beats).cues[0].t == pytest.approx(3.3)
    late = TimelineLane(baseline=0.0, cues=[SlotCue(t=4.2, level=1.0)])
    assert snap_lane_to_beats(late, beats).cues[0].t == pytest.approx(4.3)
    # A cue is never pushed past the end of the song.
    assert snap_lane_to_beats(late, beats, duration_sec=4.25).cues[0].t == 4.2
