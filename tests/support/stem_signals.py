"""Synthetic ``Signals`` with one value per bar, for stem presence tests."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np

from cleave.signals import Signals

BAR_SEC = 2.0
SAMPLE_RATE_HZ = 10.0


def bar_signals(levels: Mapping[str, Sequence[float]]) -> Signals:
    """One 2 s bar per value; each stem's envelope holds that value for the bar.

    The loudest value of each stem should be 1.0, since window means are
    percentile-normalised per stem.
    """
    bars = len(next(iter(levels.values())))
    per_bar = int(BAR_SEC * SAMPLE_RATE_HZ)
    stems: dict[str, dict[str, np.ndarray]] = {}
    for stem, values in levels.items():
        series = np.repeat(np.asarray(values, dtype=np.float64), per_bar)
        stems[stem] = {"rms": series, "onset_strength": series}
    if "full_mix" not in stems:
        ones = np.ones(bars * per_bar)
        stems["full_mix"] = {"rms": ones, "onset_strength": ones}
    downbeats = tuple(i * BAR_SEC for i in range(bars))
    beats = tuple(i * BAR_SEC / 4 for i in range(bars * 4))
    return Signals(
        sample_rate_hz=SAMPLE_RATE_HZ,
        duration_sec=bars * BAR_SEC,
        path=Path("/tmp/signals.json"),
        stems=stems,
        beat_times=beats,
        downbeat_times=downbeats,
    )
