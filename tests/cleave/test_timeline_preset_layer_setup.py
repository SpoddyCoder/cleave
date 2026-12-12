from __future__ import annotations

import random

import pytest

from cleave.config_schema.layers import PRESET_DURATION_MAX, PRESET_DURATION_MIN
from cleave.timeline_presets.layer_setup import bar_seconds, timer_durations

_SLOTS = ("layer_1", "layer_2", "layer_3", "layer_4")


def _bars(bar_sec: float, count: int = 100) -> list[float]:
    return [i * bar_sec for i in range(count)]


@pytest.mark.parametrize("seed", range(20))
def test_timers_are_whole_bars_and_seldom_match(seed: int) -> None:
    durations = timer_durations(_SLOTS, _bars(2.0), 0, random.Random(seed))
    assert set(durations) == set(_SLOTS)
    for seconds in durations.values():
        assert (seconds / 2.0).is_integer()
        assert PRESET_DURATION_MIN <= seconds <= PRESET_DURATION_MAX
    # Normal density offers five lengths, so four layers never share one.
    assert len(set(durations.values())) == len(_SLOTS)


def test_denser_timelines_get_shorter_timers() -> None:
    def mean(bias: int) -> float:
        rng = random.Random(1)
        runs = [timer_durations(_SLOTS, _bars(2.0), bias, rng) for _ in range(50)]
        values = [s for run in runs for s in run.values()]
        return sum(values) / len(values)

    assert mean(2) < mean(0) < mean(-2)


def test_timers_stay_in_range_on_slow_songs() -> None:
    durations = timer_durations(_SLOTS, _bars(20.0), -2, random.Random(0))
    assert all(
        PRESET_DURATION_MIN <= s <= PRESET_DURATION_MAX for s in durations.values()
    )


def test_no_timers_without_bars() -> None:
    assert timer_durations(_SLOTS, [1.0], 0, random.Random(0)) == {}
    assert bar_seconds([0.0, 2.0, 4.1, 6.0]) == pytest.approx(2.0)
