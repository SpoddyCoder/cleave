"""Explicit split-mask wipe commands.

Compose emits slot-set changes (on/off) and optional recasts. A recast is a
preset switch on a continuing slot, not a wipe. ``LayerFramePipeline`` turns a
slot-set change into a ``MaskTransition``; the masked compositor applies that
command and does not infer wipes from slot diffs.

Wipes are timed in song time, so they only make sense while the playhead plays
forward. A seek (time going back, a forward jump past ``SEEK_JUMP_SEC``, or any
move while paused) cuts: the tracker issues ``clear`` and the frame shows the
layout for the new time at once. A slot-set change while paused cuts too.

Add-then-remove overlap is a compose concern: the overlap set is kept only when
the two changes are at least about ``transition_duration`` apart.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from cleave.config_schema.render.layout import LayoutTransitionUnit
from cleave.playhead import SEEK_JUMP_SEC
from cleave.song_tempo import SongTempo

HARD_LAYOUT_MASK_TYPES = frozenset({"strips", "bars", "radial"})

MaskTransitionKind = Literal["hard_layout", "weight_field", "clear"]


def transition_seconds(
    amount: float, unit: LayoutTransitionUnit, tempo: SongTempo
) -> float:
    """How long a wipe of *amount* beats, bars, or seconds takes at *tempo*."""
    if unit == "beats":
        return amount * tempo.beat_sec
    if unit == "bars":
        return amount * tempo.bar_sec
    return amount


def uses_hard_layout_morph(mask_type: str) -> bool:
    """Strips/bars/radial lerp 1D cuts; checker/plasma dissolve via weight fields."""
    return mask_type in HARD_LAYOUT_MASK_TYPES


def mask_transition_kind(mask_type: str) -> Literal["hard_layout", "weight_field"]:
    if uses_hard_layout_morph(mask_type):
        return "hard_layout"
    return "weight_field"


@dataclass(frozen=True)
class MaskTransition:
    """Wipe issued by the layer pipeline; compositor does not infer from diffs.

    ``kind`` is ``hard_layout`` (strips/bars/radial 1D cut lerp), ``weight_field``
    (checker/plasma dissolve), or ``clear`` (slot-set changed with duration 0).
    ``from_slots`` is the active set before this change (departing morph source).
    """

    kind: MaskTransitionKind
    start_sec: float
    duration: float
    from_slots: tuple[bool, ...]


class SplitTransitionTracker:
    """Holds the previous active set and emits ``MaskTransition`` commands."""

    def __init__(self) -> None:
        self._last_active_slots: tuple[bool, ...] | None = None
        self._last_song_time_sec: float | None = None

    @property
    def last_active_slots(self) -> tuple[bool, ...] | None:
        return self._last_active_slots

    def is_seek(self, song_time_sec: float, *, paused: bool) -> bool:
        """True when *song_time_sec* is not the next frame after the last commit.

        Time going back, or forward by more than ``SEEK_JUMP_SEC``, is a seek.
        While paused, any move is a seek.
        """
        last = self._last_song_time_sec
        if last is None:
            return False
        t = float(song_time_sec)
        if paused:
            return t != last
        return t < last or t - last > SEEK_JUMP_SEC

    def peek(
        self,
        active_slots: tuple[bool, ...],
        *,
        song_time_sec: float,
        duration: float,
        mask_type: str,
        paused: bool = False,
    ) -> MaskTransition | None:
        """Return a wipe command when the active set changed. Does not mutate.

        A seek returns ``clear`` even when the set did not change, so a wipe
        in progress is dropped rather than replayed at the new time. A change
        while paused also returns ``clear``: song time is not moving, so a wipe
        would hold at its start.
        """
        last = self._last_active_slots
        if last is None:
            return None
        if self.is_seek(song_time_sec, paused=paused):
            return MaskTransition(
                kind="clear",
                start_sec=float(song_time_sec),
                duration=0.0,
                from_slots=last,
            )
        if active_slots == last:
            return None
        duration = max(0.0, float(duration))
        if paused or duration <= 0.0:
            return MaskTransition(
                kind="clear",
                start_sec=float(song_time_sec),
                duration=0.0,
                from_slots=last,
            )
        return MaskTransition(
            kind=mask_transition_kind(mask_type),
            start_sec=float(song_time_sec),
            duration=duration,
            from_slots=last,
        )

    def commit(self, active_slots: tuple[bool, ...], song_time_sec: float) -> None:
        self._last_active_slots = tuple(bool(flag) for flag in active_slots)
        self._last_song_time_sec = float(song_time_sec)

    def reset(self) -> None:
        self._last_active_slots = None
        self._last_song_time_sec = None
