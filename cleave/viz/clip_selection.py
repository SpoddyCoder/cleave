"""The strip's clip selection: any clips on any rows, plus an anchor.

A selected clip is named by its slot and its start time, the same key
``cleave.timeline.clip_starting_at`` finds it by. The anchor is the clip
clicked or stepped to last: Shift+click extends from it, Left/Right step
from it, and a single-clip page shows it. The selection is one value for the
whole strip; rows do not remember a clip of their own.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

ClipKey = tuple[str, float]


@dataclass(frozen=True)
class ClipSelection:
    clips: frozenset[ClipKey] = frozenset()
    anchor: ClipKey | None = None

    @staticmethod
    def only(slot: str, start: float) -> ClipSelection:
        """Just the clip at *start* on *slot*."""
        key = (slot, start)
        return ClipSelection(frozenset((key,)), key)

    @staticmethod
    def of(keys: Iterable[ClipKey], anchor: ClipKey | None = None) -> ClipSelection:
        """The clips *keys*, anchored on *anchor* when it is one of them."""
        clips = frozenset(keys)
        if anchor not in clips:
            anchor = min(clips, default=None, key=_order)
        return ClipSelection(clips, anchor)

    @property
    def count(self) -> int:
        return len(self.clips)

    @property
    def empty(self) -> bool:
        return not self.clips

    @property
    def multiple(self) -> bool:
        return len(self.clips) > 1

    def contains(self, slot: str, start: float) -> bool:
        return (slot, start) in self.clips

    def on_slot(self, slot: str) -> tuple[float, ...]:
        """The selected clip starts on *slot*, in time order."""
        return tuple(sorted(t for s, t in self.clips if s == slot))

    def slots(self) -> tuple[str, ...]:
        """The slots with a selected clip, sorted by name."""
        return tuple(sorted({slot for slot, _ in self.clips}))

    def sole_start(self, slot: str) -> float | None:
        """The start of the only selected clip, when it is the only one and on *slot*."""
        if len(self.clips) != 1:
            return None
        (only_slot, start), = self.clips
        return start if only_slot == slot else None

    def toggled(self, slot: str, start: float) -> ClipSelection:
        """Add the clip, or take it out; an added clip becomes the anchor."""
        key = (slot, start)
        if key in self.clips:
            rest = self.clips - {key}
            return ClipSelection.of(rest, self.anchor if self.anchor != key else None)
        return ClipSelection(self.clips | {key}, key)

    def with_anchor(self, slot: str, start: float) -> ClipSelection:
        key = (slot, start)
        return ClipSelection(self.clips, key) if key in self.clips else self

    def without_slot(self, slot: str) -> ClipSelection:
        return ClipSelection.of(
            (key for key in self.clips if key[0] != slot), self.anchor
        )

    def remapped(self, slot: str, starts: Mapping[float, float]) -> ClipSelection:
        """Move the starts on *slot* by *starts* (old start to new start)."""
        if not starts:
            return self

        def moved(key: ClipKey) -> ClipKey:
            return (key[0], starts.get(key[1], key[1])) if key[0] == slot else key

        anchor = None if self.anchor is None else moved(self.anchor)
        return ClipSelection(frozenset(moved(key) for key in self.clips), anchor)

    def sorted_keys(self) -> tuple[ClipKey, ...]:
        return tuple(sorted(self.clips, key=_order))


EMPTY_SELECTION = ClipSelection()


def _order(key: ClipKey) -> tuple[float, str]:
    return (key[1], key[0])
