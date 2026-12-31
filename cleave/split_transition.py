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

from cleave.playhead import SEEK_JUMP_SEC

HARD_LAYOUT_MASK_TYPES = frozenset({"strips", "bars", "radial"})

MaskTransitionKind = Literal["hard_layout", "weight_field", "clear"]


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
    ``channels`` gives, for each layer now, its place in the numbering ``from_slots``
    uses, or -1 for one that was not there. None when no layer has changed place.
    """

    kind: MaskTransitionKind
    start_sec: float
    duration: float
    from_slots: tuple[bool, ...]
    channels: tuple[int, ...] | None = None

    def place_before(self, index: int) -> int:
        """Where layer *index* was in the numbering before, or -1."""
        return index if self.channels is None else self.channels[index]


class SplitTransitionTracker:
    """Holds the previous active set and emits ``MaskTransition`` commands.

    Given the *slots* that the flags are for, it follows each layer through a
    change of order. Up to *held* layers at the end are only wiping out: they have
    left the split, and have no place in it.
    """

    def __init__(self) -> None:
        self._last_active_slots: tuple[bool, ...] | None = None
        self._last_slots: tuple[str, ...] = ()
        self._last_held = 0
        self._last_song_time_sec: float | None = None

    @property
    def last_active_slots(self) -> tuple[bool, ...] | None:
        return self._last_active_slots

    @property
    def last_slots(self) -> tuple[tuple[str, bool], ...]:
        """Each layer of the last frame, and whether it held a region."""
        return tuple(zip(self._last_slots, self._last_active_slots or ()))

    def _places_before(self, slots: tuple[str, ...]) -> tuple[int, ...] | None:
        """Each of *slots*' place on the last frame, or -1. None when no layer that
        is still here has changed place."""
        last = self._last_slots
        if not slots or not last:
            return None
        places = tuple(last.index(slot) if slot in last else -1 for slot in slots)
        return None if places == tuple(range(len(slots))) else places

    def _changed(
        self,
        active_slots: tuple[bool, ...],
        slots: tuple[str, ...],
        last: tuple[bool, ...],
    ) -> bool:
        """Whether other layers hold regions than on the last frame."""
        if not slots or not self._last_slots:
            return active_slots != last
        now = {slot for slot, flag in zip(slots, active_slots, strict=True) if flag}
        return now != {slot for slot, flag in self.last_slots if flag}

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
        slots: tuple[str, ...] = (),
    ) -> MaskTransition | None:
        """Return a wipe command when the active set changed. Does not mutate.

        A seek returns ``clear`` even when the set did not change, so a wipe
        in progress is dropped rather than replayed at the new time. A change
        while paused also returns ``clear``: song time is not moving, so a wipe
        would hold at its start. Layers that only change places cut as well, which
        drops a wipe in progress along with the numbering it was made for.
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
        channels = self._places_before(slots)
        changed = self._changed(active_slots, slots, last)
        if not changed and channels is None:
            return None
        duration = max(0.0, float(duration))
        if paused or duration <= 0.0 or not changed:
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
            from_slots=last[: len(last) - self._last_held],
            channels=channels,
        )

    def commit(
        self,
        active_slots: tuple[bool, ...],
        song_time_sec: float,
        *,
        slots: tuple[str, ...] = (),
        held: int = 0,
    ) -> None:
        self._last_active_slots = tuple(bool(flag) for flag in active_slots)
        self._last_slots = tuple(slots)
        self._last_held = held
        self._last_song_time_sec = float(song_time_sec)

    def reset(self) -> None:
        self._last_active_slots = None
        self._last_slots = ()
        self._last_held = 0
        self._last_song_time_sec = None
