"""Where each stem plays in a song, as on/off lanes snapped to bars or markers.

Shared by the conductor (which stems are silent in a phrase) and the Layout's
automatic layer visibility (which layers are on while the timeline is off). Reads ``signals.json`` envelopes only; no viz imports.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Literal

import numpy as np

from cleave.signals import Signals
from cleave.stems import StemSource
from cleave.timeline import SlotCue, TimelineLane, canonicalize

# The envelope that says a stem is playing: drum hits for drums, loudness for
# the rest.
STEM_PRESENCE_KEY: dict[StemSource, str] = {
    "drums": "onset_strength",
    "bass": "rms",
    "vocals": "rms",
    "guitar": "rms",
    "piano": "rms",
    "other": "rms",
    "full_mix": "rms",
}

# Where a layer may change: on a bar, at a song marker, or at any time.
StemSnap = Literal["bar", "marker", "any"]

STEM_SNAPS: tuple[StemSnap, ...] = ("bar", "marker", "any")

# What the hold is counted in: bars on the bar grid, seconds otherwise.
StemHoldUnit = Literal["bars", "seconds"]

# Sensitivity maps onto the per-window mean of the stem's percentile-normalised
# envelope: 0% asks for a loud bar, 100% counts almost any sound.
STEM_SENSITIVITY_MIN = 0
STEM_SENSITIVITY_MAX = 100
_THRESHOLD_AT_MIN = 0.4
_THRESHOLD_AT_MAX = 0.01

# Window length off the bar grid: changing at any time, or with no bars.
ANY_TIME_WINDOW_SEC = 0.25


def stem_hold_unit(snap: StemSnap, has_bars: bool) -> StemHoldUnit | None:
    """What the hold counts in for *snap*; None at song markers, which need none."""
    if snap == "marker":
        return None
    if snap == "any" or not has_bars:
        return "seconds"
    return "bars"


def stem_threshold(sensitivity: int) -> float:
    """Per-window envelope mean at or above which a stem counts as playing."""
    s = max(STEM_SENSITIVITY_MIN, min(STEM_SENSITIVITY_MAX, int(sensitivity)))
    frac = s / STEM_SENSITIVITY_MAX
    return float(_THRESHOLD_AT_MIN * (_THRESHOLD_AT_MAX / _THRESHOLD_AT_MIN) ** frac)


def _song_bars(bar_times: Sequence[float], duration_sec: float) -> list[float]:
    duration = float(duration_sec)
    return sorted({float(t) for t in bar_times if 0.0 <= float(t) < duration})


def _window_bounds(
    bars: Sequence[float], duration_sec: float
) -> list[tuple[float, float]]:
    """``[t0, t1)`` per bar, with a lead-in window before the first bar.

    With no bars, short windows of ``ANY_TIME_WINDOW_SEC``.
    """
    duration = float(duration_sec)
    if not bars:
        edges = list(np.arange(0.0, duration, ANY_TIME_WINDOW_SEC))
    else:
        edges = list(bars) if bars[0] <= 0.0 else [0.0, *bars]
    edges = [float(t) for t in edges]
    if not edges:
        return [(0.0, duration)] if duration > 0.0 else []
    edges.append(duration)
    return [(edges[i], edges[i + 1]) for i in range(len(edges) - 1)]


def _hold(raw: np.ndarray, hold: int) -> np.ndarray:
    """Change state only where the new state lasts at least *hold* windows."""
    n = len(raw)
    out = np.zeros(n, dtype=bool)
    if n == 0:
        return out
    hold = max(1, int(hold))
    state = bool(raw[0])
    i = 0
    while i < n:
        if bool(raw[i]) != state:
            run = 1
            while i + run < n and bool(raw[i + run]) != state:
                run += 1
            if run >= hold:
                state = not state
            else:
                out[i : i + run] = state
                i += run
                continue
        out[i] = state
        i += 1
    return out


def _marker_states(
    raw: np.ndarray,
    windows: Sequence[tuple[float, float]],
    marker_times: Sequence[float],
    duration_sec: float,
) -> np.ndarray:
    """Each window takes the majority state of its marker span."""
    edges = sorted(
        {float(t) for t in marker_times if 0.0 < float(t) < float(duration_sec)}
    )
    spans = list(zip([0.0, *edges], [*edges, float(duration_sec)]))
    out = np.zeros(len(windows), dtype=bool)
    for s0, s1 in spans:
        members = [i for i, (t0, _t1) in enumerate(windows) if s0 <= t0 < s1]
        if not members:
            continue
        total = sum(windows[i][1] - windows[i][0] for i in members)
        playing = sum(windows[i][1] - windows[i][0] for i in members if raw[i])
        state = total > 0.0 and playing / total >= 0.5
        out[members] = state
    return out


def stem_presence_lanes(
    signals: Signals,
    slot_stems: Mapping[str, StemSource],
    *,
    bar_times: Sequence[float],
    marker_times: Sequence[float],
    silent_stems: frozenset[StemSource] | set[StemSource],
    sensitivity: int,
    hold_bars: int,
    hold_sec: float,
    snap: StemSnap,
    never_dark: bool = True,
) -> dict[str, TimelineLane]:
    """One on/off lane per slot: on where its stem plays.

    A full-mix slot is always on and a stem with no sound is always off.
    Bar snap changes a slot on a bar once the change lasts *hold_bars* bars.
    Any-time snap, or bar snap with no bars, changes it on the next
    ``ANY_TIME_WINDOW_SEC`` once the change lasts *hold_sec* seconds. Marker
    snap changes it only at song markers, by the majority of each span, and
    falls back to bar snap when there are no markers. When no slot plays, the
    slots on just before stay on, or at the start the slot nearest its
    threshold, so the frame never goes dark. *never_dark* False leaves those
    gaps, so each lane depends on its own stem alone.
    """
    bars = [] if snap == "any" else _song_bars(bar_times, signals.duration_sec)
    windows = _window_bounds(bars, signals.duration_sec)
    if bars:
        hold_windows = int(hold_bars)
    else:
        hold_windows = int(np.ceil(float(hold_sec) / ANY_TIME_WINDOW_SEC - 1e-9))
    if not windows or not slot_stems:
        return {slot: TimelineLane(baseline=1.0, cues=[]) for slot in slot_stems}
    threshold = stem_threshold(sensitivity)
    use_markers = snap == "marker" and any(
        0.0 < float(t) < signals.duration_sec for t in marker_times
    )

    slots = list(slot_stems)
    ratios: dict[str, np.ndarray] = {}
    states: dict[str, np.ndarray] = {}
    for slot in slots:
        stem = slot_stems[slot]
        if stem == "full_mix":
            ratios[slot] = np.full(len(windows), np.inf)
            states[slot] = np.ones(len(windows), dtype=bool)
            continue
        if stem in silent_stems or stem not in signals.stems:
            ratios[slot] = np.zeros(len(windows))
            states[slot] = np.zeros(len(windows), dtype=bool)
            continue
        key = STEM_PRESENCE_KEY[stem]
        values = np.asarray(
            [signals.window_mean(stem, key, t0, t1) for t0, t1 in windows],
            dtype=np.float64,
        )
        ratios[slot] = values / threshold
        raw = values >= threshold
        if use_markers:
            states[slot] = _marker_states(
                raw, windows, marker_times, signals.duration_sec
            )
        else:
            states[slot] = _hold(raw, hold_windows)

    previous: set[str] = set()
    for i in range(len(windows)) if never_dark else ():
        on = {slot for slot in slots if states[slot][i]}
        if not on:
            if previous:
                on = set(previous)
            else:
                on = {max(slots, key=lambda s: float(ratios[s][i]))}
            for slot in on:
                states[slot][i] = True
        previous = on

    lanes: dict[str, TimelineLane] = {}
    for slot in slots:
        series = states[slot]
        baseline = 1.0 if series[0] else 0.0
        cues = [
            SlotCue(t=windows[i][0], level=1.0 if series[i] else 0.0, cut="hard")
            for i in range(1, len(windows))
            if series[i] != series[i - 1]
        ]
        lanes[slot] = TimelineLane(
            baseline=baseline, cues=canonicalize(baseline, cues)
        )
    return lanes


class StemPresenceCache:
    """Holds the last lanes built, rebuilt only when their inputs change."""

    def __init__(self) -> None:
        self._key: tuple | None = None
        self._lanes: dict[str, TimelineLane] = {}

    def lanes(
        self,
        signals: Signals,
        slot_stems: Mapping[str, StemSource],
        *,
        bar_times: Sequence[float],
        marker_times: Sequence[float],
        silent_stems: frozenset[StemSource],
        sensitivity: int,
        hold_bars: int,
        hold_sec: float,
        snap: StemSnap,
        never_dark: bool = True,
    ) -> dict[str, TimelineLane]:
        key = (
            id(signals),
            tuple(slot_stems.items()),
            tuple(bar_times),
            tuple(marker_times),
            silent_stems,
            int(sensitivity),
            int(hold_bars),
            float(hold_sec),
            snap,
            never_dark,
        )
        if key != self._key:
            self._lanes = stem_presence_lanes(
                signals,
                slot_stems,
                bar_times=bar_times,
                marker_times=marker_times,
                silent_stems=silent_stems,
                sensitivity=sensitivity,
                hold_bars=hold_bars,
                hold_sec=hold_sec,
                snap=snap,
                never_dark=never_dark,
            )
            self._key = key
        return self._lanes
