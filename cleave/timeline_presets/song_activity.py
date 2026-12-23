"""What the music does, bar by bar: which stems play, how full it is, and its events.

Generate places its changes on these events, so a layer comes in as its stem
does. Reads the ``signals.json`` envelopes only.
"""

from __future__ import annotations

import bisect
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np

from cleave.signals import Signals
from cleave.stem_presence import STEM_PRESENCE_KEY
from cleave.stems import StemSource

SongEventKind = Literal["enter", "leave", "rise", "fall"]

# A stem starts playing above the first share of its usual loud bar, and stops
# below the second, so a wavering stem does not flicker.
_ENTER_SHARE = 0.35
_LEAVE_SHARE = 0.15
# A stem whose loud bars are quieter than this has only bleed or noise.
_STEM_SILENCE = 0.02
# Playing or resting for fewer bars than this is a gap or a stray note.
_HOLD_BARS = 2
# Bars either side of a bar line compared to find a jump in the whole song.
_JUMP_BARS = 2
# The smallest jump in fullness (0 to 1) that counts.
_JUMP_MIN = 0.12
# A stem that stays in or out this long makes the strongest entrance or exit.
_LONG_STAY_BARS = 8
# How far a bar's loudness sits from the song's usual moves ``busy`` this much.
_BUSY_GAIN = 2.0
BUSY_USUAL = 0.5

# Events this strong get a change of their own.
STRONG_EVENT = 0.5


@dataclass(frozen=True)
class SongEvent:
    """Something the music does on a bar line.

    ``strength`` runs from 0 to 1. ``stem`` is the stem that enters or leaves,
    None for a jump in the whole song.
    """

    t: float
    kind: SongEventKind
    strength: float
    stem: StemSource | None = None


class SongActivity:
    def __init__(
        self,
        windows: Sequence[tuple[float, float]],
        levels: dict[StemSource, np.ndarray],
        energy: np.ndarray,
    ) -> None:
        self._windows = list(windows)
        self._starts = [t0 for t0, _t1 in windows]
        self._levels = levels
        self._playing = {stem: _playing(level) for stem, level in levels.items()}
        spans = np.asarray([t1 - t0 for t0, t1 in windows], dtype=np.float64)
        self._usual = _weighted_median(energy, spans)
        self._energy = energy
        self.events: tuple[SongEvent, ...] = tuple(self._find_events())

    @classmethod
    def build(
        cls,
        signals: Signals | None,
        stems: Iterable[StemSource],
        bars: Sequence[float],
    ) -> SongActivity | None:
        """None without audio analysis or a bar grid to hear it on."""
        if signals is None:
            return None
        duration = signals.duration_sec
        lines = sorted({float(t) for t in bars if 0.0 < float(t) < duration})
        if len(lines) < 2:
            return None
        edges = [0.0, *lines, duration]
        windows = list(zip(edges, edges[1:]))

        def series(stem: str, key: str) -> np.ndarray:
            return np.asarray(
                [signals.window_mean(stem, key, t0, t1) for t0, t1 in windows],
                dtype=np.float64,
            )

        try:
            levels = {
                stem: _share_of_loud(series(stem, STEM_PRESENCE_KEY[stem]))
                for stem in dict.fromkeys(stems)
            }
            energy = _share_of_loud(
                0.65 * series("full_mix", "rms")
                + 0.35 * series("full_mix", "onset_strength")
            )
        except KeyError:
            return None
        return cls(windows, levels, energy)

    def busy(self, t0: float, t1: float) -> float:
        """How full the music is, 0 to 1; 0.5 is this song's usual.

        It moves with the real difference in loudness, so a song that hardly
        changes stays near 0.5 throughout.
        """
        level = self._mean(self._energy, t0, t1)
        return max(0.0, min(1.0, BUSY_USUAL + _BUSY_GAIN * (level - self._usual)))

    def level(self, stem: StemSource, t0: float, t1: float) -> float:
        """How loud *stem* is against its own loud bars, 0 to 1."""
        return self._mean(self._levels[stem], t0, t1)

    def plays(self, stem: StemSource, t0: float, t1: float) -> bool:
        """Whether *stem* plays for at least half of the stretch."""
        return self._mean(self._playing[stem].astype(np.float64), t0, t1) >= 0.5

    def events_between(
        self, t0: float, t1: float, *, strength: float = 0.0
    ) -> list[SongEvent]:
        """Events after *t0* and before *t1*, in time order."""
        return [e for e in self.events if t0 < e.t < t1 and e.strength >= strength]

    def _mean(self, values: np.ndarray, t0: float, t1: float) -> float:
        first = max(0, bisect.bisect_right(self._starts, t0) - 1)
        total = weight = 0.0
        for index in range(first, len(self._windows)):
            a, b = self._windows[index]
            if a >= t1:
                break
            overlap = min(b, t1) - max(a, t0)
            if overlap > 0.0:
                total += overlap * float(values[index])
                weight += overlap
        return total / weight if weight > 0.0 else float(values[first])

    def _find_events(self) -> list[SongEvent]:
        events: list[SongEvent] = []
        for stem, playing in self._playing.items():
            level = self._levels[stem]
            edges = [i for i in range(1, len(playing)) if playing[i] != playing[i - 1]]
            for place, i in enumerate(edges):
                before = i - (edges[place - 1] if place else 0)
                after = (edges[place + 1] if place + 1 < len(edges) else len(playing)) - i
                stay = min(1.0, min(before, after) / _LONG_STAY_BARS)
                jump = abs(float(_ahead(level, i) - _behind(level, i)))
                strength = min(1.0, 0.3 + 0.3 * stay + 0.5 * jump)
                kind: SongEventKind = "enter" if playing[i] else "leave"
                events.append(SongEvent(self._starts[i], kind, strength, stem))
        jumps = [0.0] * len(self._energy)
        for i in range(1, len(self._energy)):
            jumps[i] = float(_ahead(self._energy, i) - _behind(self._energy, i))
        for i in range(1, len(jumps)):
            near = jumps[max(1, i - _JUMP_BARS) : i + _JUMP_BARS + 1]
            if abs(jumps[i]) < _JUMP_MIN or abs(jumps[i]) < max(map(abs, near)):
                continue
            strength = min(1.0, 0.3 + 2.0 * abs(jumps[i]))
            events.append(
                SongEvent(self._starts[i], "rise" if jumps[i] > 0 else "fall", strength)
            )
        return sorted(events, key=lambda e: (e.t, -e.strength))


def _ahead(values: np.ndarray, i: int) -> np.floating:
    return values[i : i + _JUMP_BARS].mean()


def _behind(values: np.ndarray, i: int) -> np.floating:
    return values[max(0, i - _JUMP_BARS) : i].mean()


def _share_of_loud(values: np.ndarray) -> np.ndarray:
    """Each bar against the series' own loud bars; all 0 when it never plays."""
    loud = float(np.percentile(values, 90.0)) if len(values) else 0.0
    # A stem heard for less than a tenth of the song still has loud bars.
    loud = max(loud, 0.5 * float(values.max(initial=0.0)))
    if loud < _STEM_SILENCE:
        return np.zeros_like(values)
    return np.minimum(1.0, values / loud)


def _playing(level: np.ndarray) -> np.ndarray:
    """Whether the stem plays in each bar, without flicker or stray notes."""
    out = np.zeros(len(level), dtype=bool)
    state = False
    for i, value in enumerate(level):
        state = value >= (_LEAVE_SHARE if state else _ENTER_SHARE)
        out[i] = state
    for wanted in (False, True):
        # Short rests are filled first, then short notes dropped.
        start = 0
        while start < len(out):
            end = start
            while end < len(out) and out[end] == out[start]:
                end += 1
            inside = start > 0 and end < len(out)
            if inside and out[start] == wanted and end - start < _HOLD_BARS:
                out[start:end] = not wanted
            start = end
    return out


def _weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    order = np.argsort(values)
    running = np.cumsum(weights[order])
    return float(values[order][np.searchsorted(running, 0.5 * running[-1])])
