"""Lengths counted in beats, bars, or time: transitions, clip fades, and glide."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from cleave.song_tempo import SongTempo

# What a length is counted in: beats or bars of the song, or seconds.
SongLengthUnit = Literal["beats", "bars", "seconds"]

SONG_LENGTH_UNITS: tuple[SongLengthUnit, ...] = ("beats", "bars", "seconds")
# The lengths on offer when counting in beats or bars.
SONG_LENGTH_BEATS: tuple[float, ...] = (0.0, 0.25, 0.5, 1.0, 2.0, 3.0, 4.0)
SONG_LENGTH_BARS: tuple[float, ...] = (0.0, 0.5, 1.0, 2.0, 4.0)
SONG_LENGTH_SECONDS_STEP = 0.1
SONG_LENGTH_SECONDS_STEP_LARGE = 1.0

_UNIT_LABELS: dict[SongLengthUnit, str] = {
    "beats": "beats",
    "bars": "bars",
    "seconds": "time",
}
_FRACTIONS = {0.25: "1/4", 0.5: "1/2"}


def song_length_steps(unit: SongLengthUnit) -> tuple[float, ...] | None:
    """The lengths on offer in beats or bars; None for seconds."""
    if unit == "beats":
        return SONG_LENGTH_BEATS
    if unit == "bars":
        return SONG_LENGTH_BARS
    return None


def parse_song_length_unit(value: object, label: str) -> SongLengthUnit:
    if value not in SONG_LENGTH_UNITS:
        allowed = ", ".join(f"'{item}'" for item in SONG_LENGTH_UNITS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value  # type: ignore[return-value]


def clamp_song_length(
    value: float, unit: SongLengthUnit, *, max_seconds: float
) -> float:
    """*value* as a length *unit* allows: the nearest step for beats or bars."""
    steps = song_length_steps(unit)
    if steps is not None:
        return min(steps, key=lambda step: abs(step - float(value)))
    return round(max(0.0, min(max_seconds, float(value))), 1)


def step_song_length(
    value: float,
    unit: SongLengthUnit,
    *,
    forward: bool,
    large: bool,
    max_seconds: float,
) -> float:
    """The next length: one step of beats or bars, or 0.1s (1s when large)."""
    value = clamp_song_length(value, unit, max_seconds=max_seconds)
    steps = song_length_steps(unit)
    if steps is not None:
        index = steps.index(value) + (1 if forward else -1)
        return steps[max(0, min(len(steps) - 1, index))]
    step = SONG_LENGTH_SECONDS_STEP_LARGE if large else SONG_LENGTH_SECONDS_STEP
    return clamp_song_length(
        value + (step if forward else -step), unit, max_seconds=max_seconds
    )


def song_length_seconds(
    amount: float, unit: SongLengthUnit, tempo: SongTempo
) -> float:
    """How long *amount* beats, bars, or seconds takes at *tempo*."""
    if unit == "beats":
        return amount * tempo.beat_sec
    if unit == "bars":
        return amount * tempo.bar_sec
    return amount


def convert_song_length(
    amount: float,
    unit: SongLengthUnit,
    new_unit: SongLengthUnit,
    tempo: SongTempo,
    *,
    max_seconds: float,
) -> float:
    """*amount* of *unit* counted in *new_unit*, as near as its lengths go."""
    seconds = song_length_seconds(amount, unit, tempo)
    per_unit = song_length_seconds(1.0, new_unit, tempo)
    return clamp_song_length(
        seconds / per_unit if per_unit > 0.0 else seconds,
        new_unit,
        max_seconds=max_seconds,
    )


def song_length_unit_display(unit: SongLengthUnit) -> str:
    return _UNIT_LABELS[unit]


def song_length_display(amount: float, unit: SongLengthUnit) -> str:
    """*amount* of *unit* as the inspector shows it: 1/2 beat, 2 bars, 0.5s."""
    if unit == "seconds":
        return f"{amount:.1f}s"
    if amount <= 0.0:
        return "0 (instant)"
    word = "beat" if unit == "beats" else "bar"
    count = _FRACTIONS.get(amount, f"{amount:g}")
    return f"{count} {word}" if amount <= 1.0 else f"{count} {word}s"
