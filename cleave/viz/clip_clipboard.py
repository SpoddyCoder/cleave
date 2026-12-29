"""Copied timeline clips: cut, copy, paste, and duplicate on the strip.

Copy keeps the selected clips' look, cuts, and presets, with each clip's
place relative to the others: rows below the topmost copied layer, and time
from the earliest start. Paste puts them at a time on a top row, over
whatever clips are there (``cleave.timeline.overwrite_span``), as one undo
step, then selects them. A preset comes along only onto a layer whose
presets change on each clip, where the layer's list picks it up as the edit
is recorded. Duplicate pastes a copy of the selection straight after it
without touching the clipboard. Text clips copy and paste the same way
between text rows, with their words in place of a look, and the clipboard
holds one kind at a time: each pastes only onto its own kind of row. The clipboard lasts for the editor session
and is separate from the copied preset (``PresetClipboard``).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from cleave.blend_modes import BlendMode
from cleave.cue_roles import CueRole
from cleave.cut_types import CutType
from cleave.preset_list_entry import PresetListEntry
from cleave.text_layers import TextClip, paste_text_clip
from cleave.timeline import (
    MIN_CLIP_SEC,
    TimelineClip,
    add_clip,
    lane_clips,
    overwrite_span,
)
from cleave.viz.clip_presets import clips_lock_reason, is_each_clip, start_new_clips
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.edit_history import OVERLAY_SCOPE, TIMELINE_SCOPE
from cleave.viz.strip_rows import is_text_key, rows_like
from cleave.viz.timeline_clip_edits import (
    ClipEditor,
    set_clip_selection,
)
from cleave.viz.timeline_text_edits import TextClipEditor

NOTHING_COPIED_HINT = "No clips copied"
NO_ROOM_BELOW_HINT = "Not enough layers below this one to paste into"
NO_TEXT_BELOW_HINT = "Not enough texts below this one to paste into"
TEXT_COPIED_HINT = "Text clips paste onto a text row"
LAYER_COPIED_HINT = "Layer clips paste onto a layer row"


@dataclass(frozen=True)
class CopiedText:
    # Rows below the topmost copied text, in stack order.
    row: int
    # Seconds after the earliest copied start.
    offset: float
    length: float
    text: str
    title: str


@dataclass(frozen=True)
class CopiedClip:
    # Rows below the topmost copied layer, in stack order.
    row: int
    # Seconds after the earliest copied start.
    offset: float
    length: float
    level: float
    blend: BlendMode | None
    role: CueRole | None
    cut_in: CutType | None
    # None when the clip had no end cue of its own.
    cut_out: CutType | None
    recast: bool
    preset: PresetListEntry | None


class ClipClipboard:
    """Holds copied clips and pastes them through the clip editor's session and history."""

    def __init__(
        self,
        editor: ClipEditor,
        text_editor: TextClipEditor | None = None,
        *,
        seek_to: Callable[[float], None] | None = None,
        on_notification: Callable[[str], None] | None = None,
    ) -> None:
        self._editor = editor
        self._text_editor = (
            text_editor if text_editor is not None else TextClipEditor(editor)
        )
        self._seek_to = seek_to
        self._notify = on_notification
        self._clips: tuple[CopiedClip | CopiedText, ...] = ()

    @property
    def has_clips(self) -> bool:
        return bool(self._clips)

    @property
    def copied(self) -> tuple[CopiedClip | CopiedText, ...]:
        return self._clips

    def _editor_for(self, slot: str) -> ClipEditor | TextClipEditor:
        return self._text_editor if is_text_key(slot) else self._editor

    def copy(self, slot: str) -> bool:
        """Copy the selection when it touches *slot*'s row. False with nothing to copy."""
        copied = self._capture(slot)
        if not copied:
            return False
        self._clips = copied
        count = len(copied)
        self._say(f"Copied {count} clip{'s' if count != 1 else ''}")
        return True

    def cut(self, slot: str) -> bool:
        """Copy the selection, then delete it."""
        editor = self._editor_for(slot)
        if not editor.allowed:
            return False
        if isinstance(editor, ClipEditor):
            reason = editor.targets_lock_reason(slot)
            if reason is not None:
                self._say(reason)
                return False
        if not self.copy(slot):
            return False
        editor.delete_selected(slot, label="Cut clips")
        return True

    def paste(self, slot: str, t_sec: float, *, seek_after: bool = True) -> bool:
        """Paste at *t_sec* (snapped), the topmost copied row on *slot*.

        Moves the playhead to the end of the pasted clips when *seek_after*,
        so pasting again lays the copies end to end.
        """
        if not self._clips:
            self._say(NOTHING_COPIED_HINT)
            return False
        start = self._editor.snap(t_sec)
        end = self._place(slot, start, self._clips, "Paste clips")
        if end is None:
            return False
        if seek_after and self._seek_to is not None:
            self._seek_to(end)
        return True

    def duplicate(self, slot: str) -> bool:
        """Paste a copy of the selection straight after it, on the same rows."""
        copied = self._capture(slot)
        if not copied:
            return False
        found = self._editor_for(slot).targets(slot)
        order = rows_like(self._editor.session, slot)
        top_slot = order[min(order.index(target) for target, _ in found)]
        after = max(clip.end for _, clip in found)
        return self._place(top_slot, after, copied, "Duplicate clips") is not None

    def paste_hint(self, slot: str | None) -> str | None:
        """Why Paste cannot run on *slot*'s row now, or None when it can."""
        if not self._clips:
            return NOTHING_COPIED_HINT
        return None if slot is None else self._row_hint(slot, self._clips)

    def _row_hint(
        self, slot: str, clips: Sequence[CopiedClip | CopiedText]
    ) -> str | None:
        """Why *clips* cannot go on the rows from *slot* down, or None."""
        text = is_text_key(slot)
        if text != isinstance(clips[0], CopiedText):
            return LAYER_COPIED_HINT if text else TEXT_COPIED_HINT
        order = rows_like(self._editor.session, slot)
        if slot not in order:
            return None
        top = order.index(slot)
        if top + max(clip.row for clip in clips) >= len(order):
            return NO_TEXT_BELOW_HINT if text else NO_ROOM_BELOW_HINT
        if text:
            return None
        return clips_lock_reason(
            self._editor.session, {order[top + clip.row] for clip in clips}
        )

    def _capture(self, slot: str) -> tuple[CopiedClip | CopiedText, ...]:
        targets = self._editor_for(slot).targets(slot)
        if not targets:
            return ()
        order = rows_like(self._editor.session, slot)
        top = min(order.index(target) for target, _ in targets)
        earliest = min(clip.start for _, clip in targets)
        return tuple(
            _copied(clip, order.index(target) - top, clip.start - earliest)
            for target, clip in sorted(
                targets, key=lambda item: (order.index(item[0]), item[1].start)
            )
        )

    def _place(
        self,
        top_slot: str,
        start: float,
        clips: Sequence[CopiedClip | CopiedText],
        label: str,
    ) -> float | None:
        """Write *clips* from *start* on rows from *top_slot*; the pasted span's end, or None."""
        editor = self._editor_for(top_slot)
        session = editor.session
        order = rows_like(session, top_slot)
        if not editor.allowed or top_slot not in order:
            return None
        hint = self._row_hint(top_slot, clips)
        if hint is not None:
            self._say(hint)
            return None
        top = order.index(top_slot)
        text = is_text_key(top_slot)
        scope = OVERLAY_SCOPE if text else TIMELINE_SCOPE
        rows = () if text else {order[top + clip.row] for clip in clips}
        duration = editor.duration_sec
        placed: list[tuple[str, float, float]] = []
        with editor.history.recording(label, scope=scope, rows=rows) as edit:
            for clip in clips:
                slot = order[top + clip.row]
                clip_start = start + clip.offset
                clip_end = min(clip_start + clip.length, duration)
                if clip_end - clip_start < MIN_CLIP_SEC:
                    continue
                if isinstance(clip, CopiedText):
                    self._write_text(slot, clip, clip_start, clip_end)
                else:
                    self._write(slot, clip, clip_start, clip_end)
                placed.append((slot, clip_start, clip_end))
            if not placed:
                return None
            set_clip_selection(
                session,
                ClipSelection.of(
                    ((slot, clip_start) for slot, clip_start, _ in placed),
                    (placed[0][0], placed[0][1]),
                ),
            )
        if edit.refused is not None:
            return None
        return max(clip_end for _, _, clip_end in placed)

    def _write_text(
        self, key: str, clip: CopiedText, start: float, end: float
    ) -> None:
        editor = self._text_editor
        editor.write(
            key,
            paste_text_clip(
                editor.clips(key),
                TextClip(start, end, clip.text, clip.title),
                editor.duration_sec,
            ),
        )

    def _write(
        self, slot: str, clip: CopiedClip, start: float, end: float
    ) -> None:
        session = self._editor.session
        duration = self._editor.duration_sec
        lane = session.timeline.lanes[slot]
        before = lane_clips(lane, duration_sec=duration)
        # A clip the paste cuts in two leaves a tail that continues the paste;
        # on an each-clip layer it takes a spare preset when there is one.
        split_tail = next(
            (other for other in before if other.start < start and other.end > end),
            None,
        )
        each_clip = is_each_clip(session, slot)
        cleared = overwrite_span(
            lane, start, end, duration_sec=duration
        )
        session.timeline.lanes[slot] = add_clip(
            cleared,
            start,
            end,
            clip.level,
            duration_sec=duration,
            blend=clip.blend,
            role=clip.role,
            cut_in=clip.cut_in,
            cut_out=clip.cut_out,
            recast=clip.recast and each_clip,
            preset=clip.preset if each_clip else None,
        )
        if each_clip and split_tail is not None:
            start_new_clips(session, slot, duration, (end,))

    def _say(self, message: str) -> None:
        if self._notify is not None:
            self._notify(message)


def _copied(
    clip: TimelineClip | TextClip, row: int, offset: float
) -> CopiedClip | CopiedText:
    if isinstance(clip, TextClip):
        return CopiedText(row, offset, clip.end - clip.start, clip.text, clip.title)
    return CopiedClip(
        row=row,
        offset=offset,
        length=clip.end - clip.start,
        level=clip.level,
        blend=clip.blend,
        role=clip.role,
        cut_in=clip.cut_in,
        cut_out=clip.cut_out if clip.has_end_cue else None,
        recast=clip.recast,
        preset=clip.preset,
    )
