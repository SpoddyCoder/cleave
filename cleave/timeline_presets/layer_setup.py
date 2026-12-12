"""What Generate timeline may change on the layers themselves (session only)."""

from __future__ import annotations

import random
import statistics
from collections.abc import Sequence
from typing import Literal

from cleave.config_schema.layers import (
    PRESET_DURATION_MAX,
    PRESET_DURATION_MIN,
)

# Layer opacity multiplies clip opacity, so the planned brightness shows only at 100%.
DEFAULT_TIMELINE_PRESET_FULL_OPACITY = True
# Set to 100% first: it is the choice that shows the plan as planned.
TIMELINE_PRESET_OPACITY_OPTIONS: tuple[bool, ...] = (True, False)

FULL_OPACITY_PCT = 100

# The trigger Generate gives each layer's preset switching, or keep.
TimelinePresetSwitching = Literal["timeline", "projectm", "timer", "keep"]
KEEP_SWITCHING: TimelinePresetSwitching = "keep"
# The planned preset changes show only on layers whose presets change on each clip.
DEFAULT_TIMELINE_PRESET_SWITCHING: TimelinePresetSwitching = "timeline"
TIMELINE_PRESET_SWITCHING_OPTIONS: tuple[TimelinePresetSwitching, ...] = (
    "timeline",
    "projectm",
    "timer",
    "keep",
)

_SWITCHING_DISPLAY: dict[TimelinePresetSwitching, str] = {
    "timeline": "each timeline clip",
    "projectm": "projectM decides",
    "timer": "timer",
    "keep": "keep current",
}

# Timer lengths Generate deals, in bars, short to long. Normal density centres
# on eight bars; each step of density moves the centre two places.
_TIMER_BARS: tuple[int, ...] = (2, 3, 4, 6, 8, 12, 16, 24, 32)
_TIMER_CENTRE = _TIMER_BARS.index(8)
_TIMER_WEIGHTS: tuple[int, ...] = (1, 2, 3, 2, 1)


def opacity_display(full: bool) -> str:
    return "set to 100%" if full else "keep current"


def preset_switching_display(choice: TimelinePresetSwitching) -> str:
    return _SWITCHING_DISPLAY[choice]


def bar_seconds(bar_times: Sequence[float]) -> float | None:
    """The song's typical bar length, or None with fewer than two bars."""
    gaps = [b - a for a, b in zip(bar_times, bar_times[1:]) if b > a]
    return statistics.median(gaps) if gaps else None


def timer_durations(
    slots: Sequence[str],
    bar_times: Sequence[float],
    density_bias: int,
    rng: random.Random,
) -> dict[str, float]:
    """A timer length for each layer: a whole number of bars, dealt at random.

    Denser timelines lean to shorter timers. Each layer prefers a bar count no
    other layer has yet, so the layers seldom switch on the same bar. Counts
    whose length falls outside the timer's range are left out. Empty when the
    bar length is unknown.
    """
    bar_sec = bar_seconds(bar_times)
    if bar_sec is None:
        return {}
    centre = _TIMER_CENTRE - 2 * max(-2, min(2, density_bias))
    weighted: list[tuple[int, int]] = []
    for offset, weight in zip(range(-2, 3), _TIMER_WEIGHTS):
        index = centre + offset
        if not 0 <= index < len(_TIMER_BARS):
            continue
        bars = _TIMER_BARS[index]
        if PRESET_DURATION_MIN <= bars * bar_sec <= PRESET_DURATION_MAX:
            weighted.append((bars, weight))
    if not weighted:
        # Very slow or very fast songs: the count whose length fits best.
        bars = min(
            _TIMER_BARS,
            key=lambda n: abs(
                min(PRESET_DURATION_MAX, max(PRESET_DURATION_MIN, n * bar_sec))
                - n * bar_sec
            ),
        )
        weighted = [(bars, 1)]
    used: set[int] = set()
    out: dict[str, float] = {}
    for slot in slots:
        fresh = [(bars, weight) for bars, weight in weighted if bars not in used]
        pool = fresh or weighted
        bars = rng.choices(
            [bars for bars, _ in pool], weights=[weight for _, weight in pool]
        )[0]
        used.add(bars)
        seconds = max(PRESET_DURATION_MIN, min(PRESET_DURATION_MAX, bars * bar_sec))
        out[slot] = round(seconds, 2)
    return out
