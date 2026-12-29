"""Edits to text clips on the timeline strip, each recorded for undo.

``TextClipEditor`` is to a text row what ``ClipEditor`` is to a layer row: the
same names for the same gestures, so the strip's pointer, keys, menu, and
clipboard use whichever fits the row. A text clip has words where a layer clip
has a level, blend, cuts, and a preset. The timeline's lock and the text
layer's own refuse these edits, on every row one would change.
Rows are named by row key (``strip_rows``), and what each edit does to a text_layer's clips is in
``cleave.text_layers``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace

from cleave.config_schema.render.overlays import (
    NEW_TEXT_CLIP_SEC,
    NEW_TEXT_CLIP_TEXT,
    NEW_TEXT_CLIP_TITLE,
)
from cleave.text_layers import (
    TextClip,
    TextClips,
    add_text_clip,
    free_clip_start,
    move_text_clips,
    remove_text_clip,
    roll_text_clips,
    split_text_clip,
    text_clip_at,
    text_clips_move_bounds,
    trim_text_clip,
)
from cleave.timeline import MIN_CLIP_SEC, ClipGrip
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.clip_presets import clips_lock_reason, text_clips_lock_reason
from cleave.viz.edit_history import EditSnapshot
from cleave.viz.overlay_items import (
    clip_words,
    find_text_layer,
    swap_text_layer,
    text_layer_id_of,
)
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import text_row_keys
from cleave.viz.timeline_clip_edits import (
    ClipEditor,
    ask_delete_clips,
    clear_clip_selection,
    clip_edits_allowed,
    clip_selection_allowed,
    select_all_clips,
    select_clip,
    set_clip_selection,
)


# As much of a clip's words as names it in a dialog.
_SHORT_WORDS_CHARS = 60


@dataclass
class _TextDrag:
    key: str
    # As ``ClipEditor``: None moves, an edge trims, "roll" moves the boundary.
    grip: ClipGrip | None
    clip: TextClip
    # The clips a move carries, by row; just the grabbed clip for a trim.
    moving: dict[str, TextClips]
    # Each touched row's clips as the drag began.
    clips: dict[str, TextClips]
    selection: ClipSelection
    grab_offset: float
    before: EditSnapshot


class TextClipEditor:
    """Edits to the clips of text rows."""

    def __init__(self, layer_clips: ClipEditor) -> None:
        """*layer_clips* lends its history, dialogs, snap, and grid."""
        self.session = layer_clips.session
        self.history = layer_clips.history
        self.duration_sec = layer_clips.duration_sec
        self.modal = layer_clips.modal
        self._grid = layer_clips
        self._drag: _TextDrag | None = None

    @property
    def allowed(self) -> bool:
        return clip_edits_allowed(self.session)

    def row_allowed(self, key: str) -> bool:
        """Whether the clips on the row *key* can be edited now."""
        return clip_edits_allowed(self.session, key)

    def refused(self, keys: Iterable[str]) -> bool:
        """Whether a take, or a lock, keeps the clips on the rows *keys*; says
        which lock when one does."""
        if self.session.timeline.recording:
            return True
        reason = text_clips_lock_reason(self.session, keys)
        if reason is not None:
            self.history.report_refused(reason)
        return reason is not None

    def targets_lock_reason(self, key: str) -> str | None:
        """Which texts' locks keep the clips an edit from *key*'s row acts on."""
        return clips_lock_reason(self.session, [row for row, _ in self.targets(key)])

    def snap(self, t_sec: float) -> float:
        return self._grid.snap(t_sec)

    def clips(self, key: str) -> TextClips:
        text_layer = find_text_layer(self.session.overlays, text_layer_id_of(key) or "")
        return () if text_layer is None else text_layer.clips

    def write(self, key: str, clips: Iterable[TextClip]) -> None:
        """Put *clips* on the row, inside an edit the caller records."""
        overlays = self.session.overlays
        text_layer = find_text_layer(overlays, text_layer_id_of(key) or "")
        if text_layer is not None:
            swap_text_layer(overlays, replace(text_layer, clips=tuple(clips)))

    def selected(self, key: str) -> TextClip | None:
        """The selected clip when it is the only one and sits on *key*."""
        start = self.session.timeline.clip_selection.sole_start(key)
        return next((clip for clip in self.clips(key) if clip.start == start), None)

    def targets(self, key: str) -> list[tuple[str, TextClip]]:
        """The selected clips an edit from *key*'s row acts on, in time order:
        all of them, on any text rows, when one is on *key*."""
        selection = self.session.timeline.clip_selection
        if not selection.on_slot(key):
            return []
        found = [
            (row, clip)
            for row in text_row_keys(self.session)
            for clip in self.clips(row)
            if selection.contains(row, clip.start)
        ]
        return sorted(found, key=lambda item: (item[1].start, item[0]))

    def select_all(self) -> None:
        """Select every clip on every text row (Ctrl+A)."""
        if clip_selection_allowed(self.session):
            select_all_clips(
                self.session, text_row_keys(self.session), self.duration_sec
            )

    def add_clip_at(self, key: str, t_sec: float) -> bool:
        """Add a clip of sample words from *t_sec* (snapped), up to the next
        clip, and select it. False when there is no room or edits are blocked."""
        if not self.row_allowed(key):
            return False
        clips = self.clips(key)
        if text_clip_at(clips, t_sec) is not None:
            return False
        start = max(0.0, self.snap(t_sec))
        covering = text_clip_at(clips, start)
        if covering is not None:
            # The snap went into a neighbour: start against the one before, or
            # where the pointer is.
            start = covering.end if covering.end <= t_sec else t_sec
        return self._add(key, start)

    def add_clip_after(self, key: str, t_sec: float) -> bool:
        """Add a clip of sample words at *t_sec*, or in the first gap after it,
        and select it. False when there is no room or edits are blocked."""
        if not self.row_allowed(key):
            return False
        start = free_clip_start(self.clips(key), t_sec, self.duration_sec)
        return start is not None and self._add(key, round(start, 3))

    def _add(self, key: str, start: float) -> bool:
        clips = self.clips(key)
        layer = find_text_layer(self.session.overlays, text_layer_id_of(key) or "")
        titled = layer is not None and layer.type == "card"
        clip = TextClip(
            start,
            start + NEW_TEXT_CLIP_SEC,
            NEW_TEXT_CLIP_TEXT,
            NEW_TEXT_CLIP_TITLE if titled else "",
        )
        added = add_text_clip(clips, clip, self.duration_sec)
        if added == clips:
            return False
        with self.history.recording("Add text clip"):
            self.write(key, added)
            select_clip(self.session, key, start)
        return True

    def select_next(self, key: str, clip: TextClip | None, delta: int) -> None:
        """Select the clip *delta* places after *clip*, stopping at the ends."""
        clips = self.clips(key)
        if clip not in clips:
            return
        self.select_index(key, clips.index(clip) + delta)

    def select_index(self, key: str, index: int) -> None:
        """Select the row's clip at *index* from the first, or the nearest end."""
        clips = self.clips(key)
        if clips and clip_selection_allowed(self.session):
            index = max(0, min(len(clips) - 1, index))
            select_clip(self.session, key, clips[index].start)

    def prompt_delete_selected(self, key: str) -> None:
        """Ask, then delete the selected clips. One clip is named by its words."""
        targets = self.targets(key)
        if not targets or self.refused(row for row, _ in targets):
            return
        ask_delete_clips(
            self.modal,
            [clip.start for _, clip in targets],
            lambda: self.delete_selected(key),
            body=self._short_words(*targets[0]) if len(targets) == 1 else None,
        )

    def _short_words(self, key: str, clip: TextClip) -> str:
        """The clip's words on one line, cut to a length that names it."""
        layer = find_text_layer(self.session.overlays, text_layer_id_of(key) or "")
        words = clip_words(
            clip, titled=layer is not None and layer.type == "card"
        )
        if len(words) <= _SHORT_WORDS_CHARS:
            return words
        return words[: _SHORT_WORDS_CHARS - 1].rstrip() + "…"

    def delete_selected(self, key: str, *, label: str | None = None) -> None:
        """Remove the selected clips, without asking. After one, the next on its row is
        selected, else the one before; after several, none."""
        targets = self.targets(key)
        if not targets or self.refused(row for row, _ in targets):
            return
        if label is None:
            label = "Delete text clip" if len(targets) == 1 else "Delete text clips"
        with self.history.recording(label):
            for row, clip in targets:
                self.write(row, remove_text_clip(self.clips(row), clip))
            if len(targets) > 1:
                clear_clip_selection(self.session)
                return
            row, clip = targets[0]
            left = self.clips(row)
            pick = next((c for c in left if c.start > clip.start), None)
            if pick is None and left:
                pick = left[-1]
            if pick is None:
                clear_clip_selection(self.session)
            else:
                select_clip(self.session, row, pick.start)

    def split_at(self, key: str, t_sec: float) -> bool:
        """Split the clip under *t_sec*, with its words on both parts, and
        select the second. False when it cannot split there."""
        clip = text_clip_at(self.clips(key), t_sec)
        if clip is None or not _splits(clip, t_sec) or not self.row_allowed(key):
            return False
        with self.history.recording("Split text clip"):
            self.write(key, split_text_clip(self.clips(key), clip, t_sec))
            select_clip(self.session, key, t_sec)
        return True

    def split_selected_at(self, key: str, t_sec: float) -> bool:
        """Split every selected clip *t_sec* crosses, and select the second parts."""
        crossed = [item for item in self.targets(key) if _splits(item[1], t_sec)]
        if not crossed or self.refused(row for row, _ in crossed):
            return False
        with self.history.recording("Split text clips"):
            for row, clip in crossed:
                self.write(row, split_text_clip(self.clips(row), clip, t_sec))
            set_clip_selection(
                self.session,
                ClipSelection.of(
                    ((row, t_sec) for row, _ in crossed), (crossed[0][0], t_sec)
                ),
            )
        return True

    # A drag spans frames, as in ``ClipEditor``.

    @property
    def dragging(self) -> bool:
        return self._live_drag() is not None

    @property
    def drag_grip(self) -> ClipGrip | None:
        drag = self._live_drag()
        return None if drag is None else drag.grip

    def _live_drag(self) -> _TextDrag | None:
        """The drag, dropped once another edit has begun, which recorded it."""
        if self._drag is not None and not self.history.holds(self._drag.before):
            self._drag = None
        return self._drag

    def begin_drag(
        self, key: str, clip_t: float, grip: ClipGrip | None, grab_t: float
    ) -> bool:
        """Start moving (*grip* None), trimming, or rolling the clip at *clip_t*,
        with *grab_t* under the pointer. A move carries every selected clip
        when the grabbed one is selected."""
        self.cancel_drag()
        clip = text_clip_at(self.clips(key), clip_t)
        if clip is None or not self.row_allowed(key):
            return False
        moving: dict[str, TextClips] = {key: (clip,)}
        selection = self.session.timeline.clip_selection
        if grip is None and selection.contains(key, clip.start):
            grouped: dict[str, TextClips] = {}
            for row, target in self.targets(key):
                grouped[row] = (*grouped.get(row, ()), target)
            moving = grouped
        if self.refused(moving):
            return False
        label = {None: "Move text clip", "roll": "Roll text clips"}.get(
            grip, "Trim text clip"
        )
        if grip is None and sum(len(group) for group in moving.values()) > 1:
            label = "Move text clips"
        self._drag = _TextDrag(
            key=key,
            grip=grip,
            clip=clip,
            moving=moving,
            clips={row: self.clips(row) for row in moving},
            selection=selection,
            grab_offset=grab_t - clip.start,
            before=self.history.begin(label),
        )
        return True

    def update_drag(
        self,
        t_sec: float,
        *,
        marker_tolerance_sec: float = 0.0,
        snap: bool = True,
    ) -> None:
        """Place the dragged clips or edge for the pointer at *t_sec*, always
        from the clips the drag began with."""
        drag = self._live_drag()
        if drag is None:
            return
        if self.refused(drag.moving):
            # Locked while the clips were held.
            self.cancel_drag()
            return
        self._restore_drag(drag)
        offsets = (0.0,)
        if drag.grip is None:
            t_sec -= drag.grab_offset
            offsets = (0.0, drag.clip.end - drag.clip.start)
        if snap:
            t_sec = self._grid.drag_snap(t_sec, offsets, marker_tolerance_sec)
        if drag.grip is None:
            self._move(drag, t_sec - drag.clip.start)
            return
        clips = drag.clips[drag.key]
        if drag.grip == "roll":
            changed = roll_text_clips(clips, drag.clip, t_sec)
        else:
            changed = trim_text_clip(
                clips, drag.clip, drag.grip, t_sec, self.duration_sec
            )
        self._place(drag, {drag.key: changed})

    def end_drag(self) -> None:
        """Keep the drag's result as one undo step."""
        drag = self._live_drag()
        if drag is None:
            return
        if self.refused(drag.moving):
            self.cancel_drag()
            return
        self._drag = None
        self.history.commit()

    def cancel_drag(self) -> None:
        """Put the clips back where the drag began; nothing is recorded."""
        drag = self._live_drag()
        if drag is None:
            return
        self._drag = None
        self._restore_drag(drag)
        self.history.cancel()

    def _restore_drag(self, drag: _TextDrag) -> None:
        for row, clips in drag.clips.items():
            self.write(row, clips)
        _keep_selection(self.session, drag.selection)

    def _move(self, drag: _TextDrag, shift: float) -> None:
        """Shift every moving clip by the same time, so far as every row allows."""
        for row, group in drag.moving.items():
            low, high = text_clips_move_bounds(
                drag.clips[row], group, self.duration_sec
            )
            shift = max(low, min(high, shift))
        self._place(
            drag,
            {
                row: move_text_clips(drag.clips[row], group, shift, self.duration_sec)
                for row, group in drag.moving.items()
            },
        )

    def _place(self, drag: _TextDrag, rows: dict[str, TextClips]) -> None:
        """Write a drag's *rows*. A drag keeps each row's clips in order, so the
        selection follows them by place."""
        selection = drag.selection
        for row, clips in rows.items():
            self.write(row, clips)
            starts = {
                old.start: new.start
                for old, new in zip(drag.clips[row], clips, strict=True)
            }
            selection = selection.remapped(row, starts)
        _keep_selection(self.session, selection)


def _splits(clip: TextClip, t_sec: float) -> bool:
    return clip.start + MIN_CLIP_SEC <= t_sec <= clip.end - MIN_CLIP_SEC


def _keep_selection(session: TuningSession, selection: ClipSelection) -> None:
    """Follow clips that moved. The same clips stay selected, so nothing flashes."""
    session.timeline.clip_selection = selection
    anchor = selection.anchor
    layer_id = None if anchor is None else text_layer_id_of(anchor[0])
    if anchor is not None and layer_id is not None:
        session.overlays.selected_text_clip = (layer_id, anchor[1])
