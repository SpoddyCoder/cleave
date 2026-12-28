"""Tests for stem presence lanes: where each stem plays, snapped to bars or markers."""

from __future__ import annotations

from cleave.stem_presence import (
    StemPresenceCache,
    stem_presence_lanes,
    stem_threshold,
)
from cleave.timeline import lane_level_at
from tests.support.stem_signals import BAR_SEC, bar_signals

ON, OFF = 1.0, 0.0


def _states(lane, bars: int) -> list[bool]:
    return [
        lane_level_at(lane, (i + 0.5) * BAR_SEC, inherit=1.0) > 0.5 for i in range(bars)
    ]


def _lanes(signals, slot_stems, **overrides):
    kwargs = dict(
        bar_times=signals.downbeat_times,
        marker_times=(),
        silent_stems=frozenset(),
        sensitivity=50,
        hold_bars=1,
        hold_sec=0.5,
        snap="bar",
    )
    kwargs.update(overrides)
    return stem_presence_lanes(signals, slot_stems, **kwargs)


def test_sensitivity_lowers_the_threshold() -> None:
    assert stem_threshold(0) > stem_threshold(50) > stem_threshold(100) > 0.0


def test_layer_follows_playing_and_quiet_bars() -> None:
    signals = bar_signals(
        {"vocals": [OFF, OFF, ON, ON, OFF, OFF], "drums": [ON] * 6}
    )
    lanes = _lanes(signals, {"v": "vocals", "d": "drums"})
    assert _states(lanes["v"], 6) == [False, False, True, True, False, False]
    assert _states(lanes["d"], 6) == [True] * 6
    assert [cue.t for cue in lanes["v"].cues] == [2 * BAR_SEC, 4 * BAR_SEC]


def test_hold_rides_over_a_short_gap() -> None:
    signals = bar_signals(
        {"vocals": [ON, ON, OFF, ON, ON, OFF, OFF, OFF], "drums": [ON] * 8}
    )
    lanes = _lanes(signals, {"v": "vocals", "d": "drums"}, hold_bars=2)
    assert _states(lanes["v"], 8) == [True] * 5 + [False] * 3


def test_full_mix_always_plays_and_a_silent_stem_never_does() -> None:
    signals = bar_signals({"vocals": [ON, ON, ON], "bass": [OFF, OFF, OFF]})
    lanes = _lanes(
        signals,
        {"m": "full_mix", "v": "vocals"},
        silent_stems=frozenset({"vocals"}),
    )
    assert _states(lanes["m"], 3) == [True] * 3
    assert _states(lanes["v"], 3) == [False] * 3


def test_frame_never_goes_dark() -> None:
    signals = bar_signals(
        {"vocals": [OFF, 0.2, ON, OFF, OFF], "drums": [OFF, 0.01, OFF, OFF, ON]}
    )
    lanes = _lanes(signals, {"v": "vocals", "d": "drums"}, sensitivity=0)
    vocals = _states(lanes["v"], 5)
    drums = _states(lanes["d"], 5)
    assert all(v or d for v, d in zip(vocals, drums))
    # The quiet bars after the vocals keep the vocals on until the drums play.
    assert vocals[2:4] == [True, True]
    assert drums[4] is True


def test_a_lane_can_stay_dark_with_its_stem() -> None:
    signals = bar_signals({"vocals": [OFF, ON, OFF, ON, OFF]})
    kept_lit = _lanes(signals, {"v": "vocals"})
    alone = _lanes(signals, {"v": "vocals"}, never_dark=False)
    assert _states(kept_lit["v"], 5) == [True] * 5
    assert _states(alone["v"], 5) == [False, True, False, True, False]


def test_marker_snap_changes_only_at_markers() -> None:
    signals = bar_signals(
        {"vocals": [OFF, ON, ON, ON, OFF, OFF, ON, OFF], "drums": [ON] * 8}
    )
    lanes = _lanes(
        signals,
        {"v": "vocals", "d": "drums"},
        snap="marker",
        marker_times=(4 * BAR_SEC,),
    )
    assert _states(lanes["v"], 8) == [True] * 4 + [False] * 4


def test_marker_snap_without_markers_follows_bars() -> None:
    signals = bar_signals({"vocals": [OFF, ON, ON], "drums": [ON] * 3})
    lanes = _lanes(signals, {"v": "vocals", "d": "drums"}, snap="marker")
    assert _states(lanes["v"], 3) == [False, True, True]


def test_cache_rebuilds_only_when_inputs_change() -> None:
    signals = bar_signals({"vocals": [OFF, ON], "drums": [ON, ON]})
    cache = StemPresenceCache()
    args = dict(
        bar_times=signals.downbeat_times,
        marker_times=(),
        silent_stems=frozenset(),
        sensitivity=50,
        hold_bars=1,
        hold_sec=0.5,
        snap="bar",
    )
    first = cache.lanes(signals, {"v": "vocals"}, **args)
    assert cache.lanes(signals, {"v": "vocals"}, **args) is first
    args["sensitivity"] = 60
    assert cache.lanes(signals, {"v": "vocals"}, **args) is not first


def test_any_time_changes_off_the_bar_after_the_hold() -> None:
    signals = bar_signals({"vocals": [OFF, ON, ON, OFF], "drums": [ON] * 4})
    lanes = _lanes(signals, {"v": "vocals", "d": "drums"}, snap="any", hold_sec=1.0)
    assert [cue.t for cue in lanes["v"].cues] == [BAR_SEC, 3 * BAR_SEC]


def test_any_time_hold_rides_over_a_short_gap() -> None:
    signals = bar_signals(
        {"vocals": [ON, ON, ON, ON], "drums": [ON] * 4}
    )
    gap = signals.stems["vocals"]["rms"]
    gap[30:35] = 0.0  # half a second of silence at 3.0 s
    lanes = _lanes(signals, {"v": "vocals", "d": "drums"}, snap="any", hold_sec=1.0)
    assert lanes["v"].cues == []
    lanes = _lanes(signals, {"v": "vocals", "d": "drums"}, snap="any", hold_sec=0.5)
    assert [cue.t for cue in lanes["v"].cues] == [3.0, 3.5]


def test_bar_snap_without_bars_counts_the_hold_in_seconds() -> None:
    signals = bar_signals({"vocals": [OFF, ON, ON, OFF], "drums": [ON] * 4})
    lanes = _lanes(
        signals, {"v": "vocals", "d": "drums"}, bar_times=(), hold_bars=8, hold_sec=0.5
    )
    assert [cue.t for cue in lanes["v"].cues] == [BAR_SEC, 3 * BAR_SEC]
