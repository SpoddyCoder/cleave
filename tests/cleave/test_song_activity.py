"""The music's events, as Generate hears them."""

from __future__ import annotations

import pytest

from cleave.timeline_presets.song_activity import BUSY_USUAL, SongActivity
from tests.support.stem_signals import BAR_SEC, bar_signals


def _activity(**levels) -> SongActivity:
    signals = bar_signals(levels)
    stems = [stem for stem in levels if stem != "full_mix"]
    activity = SongActivity.build(signals, stems, signals.downbeat_times)
    assert activity is not None
    return activity


def _stem_events(activity: SongActivity) -> list[tuple[float, str]]:
    return [(e.t / BAR_SEC, e.kind) for e in activity.events if e.stem is not None]


def test_a_stem_enters_and_leaves_on_its_bar() -> None:
    activity = _activity(bass=[0.0] * 8 + [1.0] * 8 + [0.0] * 8)
    assert _stem_events(activity) == [(8.0, "enter"), (16.0, "leave")]
    assert not activity.plays("bass", 0.0, 8 * BAR_SEC)
    assert activity.plays("bass", 8 * BAR_SEC, 16 * BAR_SEC)


def test_one_bar_gaps_and_stray_notes_are_not_events() -> None:
    gap = _activity(vocals=[1.0] * 6 + [0.0] + [1.0] * 6)
    assert _stem_events(gap) == []
    stray = _activity(vocals=[0.0] * 6 + [1.0] + [0.0] * 6 + [1.0] * 6)
    assert _stem_events(stray) == [(13.0, "enter")]


def test_a_silent_stem_never_plays() -> None:
    activity = _activity(vocals=[0.0] * 8)
    assert _stem_events(activity) == []
    assert not activity.plays("vocals", 0.0, 8 * BAR_SEC)


def test_a_longer_stay_makes_a_stronger_entrance() -> None:
    activity = _activity(bass=[0.0] * 2 + [1.0] * 2 + [0.0] * 8 + [1.0] * 12)
    first, _leave, last = [e.strength for e in activity.events]
    assert last > first


def test_the_whole_songs_jumps_are_events() -> None:
    activity = _activity(bass=[1.0] * 24, full_mix=[0.4] * 8 + [1.0] * 8 + [0.4] * 8)
    assert [(e.t / BAR_SEC, e.kind) for e in activity.events] == [
        (8.0, "rise"),
        (16.0, "fall"),
    ]


def test_busy_follows_real_differences_not_rank() -> None:
    flat = _activity(bass=[1.0] * 16, full_mix=[1.0, 0.98] * 8)
    for bar in range(16):
        busy = flat.busy(bar * BAR_SEC, (bar + 1) * BAR_SEC)
        assert busy == pytest.approx(BUSY_USUAL, abs=0.05)
    wide = _activity(bass=[1.0] * 16, full_mix=[0.1] * 4 + [0.6] * 8 + [1.0] * 4)
    assert wide.busy(0.0, 4 * BAR_SEC) == 0.0
    assert wide.busy(4 * BAR_SEC, 12 * BAR_SEC) == pytest.approx(BUSY_USUAL)
    assert wide.busy(12 * BAR_SEC, 16 * BAR_SEC) == 1.0


def test_needs_signals_and_bars() -> None:
    signals = bar_signals({"bass": [1.0] * 4})
    assert SongActivity.build(None, ["bass"], signals.downbeat_times) is None
    assert SongActivity.build(signals, ["bass"], []) is None
