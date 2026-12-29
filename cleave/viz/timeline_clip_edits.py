"""Clip selection and clip edits shared by the strip, inspector, and menus.

A clip is one visible span of a layer's lane: an on cue up to the next cue
or the song end (``cleave.timeline.lane_clips``). Clips are read from the
lane each time; nothing is cached on the session. The clips of a row that
follows its stem are selected like any others, and the first edit to one makes
the row the user's own (``EditHistory.take_over_rows``). The selection
(``ClipSelection``) names clips by slot and start time, on any rows.

Selection helpers are plain functions on the session. Every clip edit goes
through ``ClipEditor``, which turns it into cue operations and records it in
``EditHistory`` so it can be undone. The selection helpers also take a text
row's key; ``TextClipEditor`` (``timeline_text_edits.py``) edits those clips. The strip calls it for its focused
row; the inspector for the row page's slot; the clip context menu for the
row it opened on.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace

import numpy as np
import pygame

from cleave.blend_modes import BlendMode
from cleave.cut_types import CutType
from cleave.timeline import (
    LEVEL_EDIT_MIN,
    LEVEL_STEP_LARGE,
    LEVEL_STEP_SMALL,
    MIN_CLIP_SEC,
    ClipEdge,
    ClipGrip,
    TimelineClip,
    TimelineLane,
    add_clip,
    clip_at,
    clip_butts_previous,
    clip_starts_preset,
    clips_move_bounds,
    clip_starting_at,
    clip_trim_bounds,
    copy_lane,
    lane_clips,
    lane_last_on_level,
    matches_song_marker,
    levels_equal,
    move_clips,
    remove_clip,
    set_clip_preset,
    shift_bars_by_beats,
    snap_placement_time,
    split_clip,
    trim_clip,
    update_clip,
)
from cleave.preset_list_entry import PresetListEntry
from cleave.song_markers import format_marker_time
from cleave.viz.clip_presets import (
    ClipPresetPick,
    clips_lock_reason,
    first_spare,
    is_each_clip,
    set_clip_preset_and_list,
    spare_presets,
    start_new_clips,
)
from cleave.viz.clip_selection import EMPTY_SELECTION, ClipSelection
from cleave.text_layers import TextClip
from cleave.viz.overlay_items import find_text_layer, text_layer_id_of
from cleave.viz.placement_snap import marker_snap_start
from cleave.viz.row_lanes import row_lane
from cleave.viz.session import TuningSession
from cleave.viz.edit_history import EditHistory, EditSnapshot
from cleave.viz.modal import ModalHost
from cleave.viz.strip_rows import is_text_key, rows_like

# Length of a new clip, and the large trim step, when the song has no bar grid.
DEFAULT_BAR_SEC = 2.0
# Trim step of the inspector's Start and End rows with placement snap off.
FREE_TRIM_STEP_SEC = 0.1


def follows_stem(session: TuningSession, key: str) -> bool:
    """Whether the strip row *key* is a layer whose clips Cleave places."""
    layer = session.layers.get(key)
    return layer is not None and layer.follow_stem


def clip_selection_allowed(session: TuningSession) -> bool:
    """Clip selection pauses while recording."""
    return not session.timeline.recording


def clip_edits_allowed(session: TuningSession) -> bool:
    """Layer clip edits need the timeline unlocked, and no take running."""
    tl = session.timeline
    return not tl.locked and not tl.recording


def text_edits_allowed(session: TuningSession) -> bool:
    """Text clip edits need an unlocked Overlay, whatever the timeline's lock
    says, and no take running."""
    return not session.overlays.locked and not session.timeline.recording


def snap_for_session(
    session: TuningSession,
    t_sec: float,
    beat_times: Sequence[float],
    bar_times: Sequence[float],
) -> float:
    """Snap *t_sec* by the timeline's placement snap and bar phase."""
    return snap_placement_time(
        t_sec,
        session.timeline.placement_snap,
        beat_times=beat_times,
        bar_times=bar_times,
        bar_phase=session.timeline.bar_phase_offset,
    )


def bar_length_sec(bar_times: Sequence[float]) -> float:
    """Median bar length, or ``DEFAULT_BAR_SEC`` without a bar grid."""
    if len(bar_times) < 2:
        return DEFAULT_BAR_SEC
    interval = float(np.median(np.diff(np.asarray(bar_times, dtype=np.float64))))
    if not np.isfinite(interval) or interval <= 0.0:
        return DEFAULT_BAR_SEC
    return interval


def row_clips(
    session: TuningSession, slot: str, duration_sec: float
) -> list[TimelineClip]:
    """The clips of *slot*'s row, in time order, whoever placed them."""
    return lane_clips(row_lane(session, slot), duration_sec=duration_sec)


def strip_clips(
    session: TuningSession, key: str, duration_sec: float
) -> Sequence[TimelineClip] | Sequence[TextClip]:
    """The clips that can be selected on the strip row *key*, a layer's or a
    text's, in time order."""
    layer_id = text_layer_id_of(key)
    if layer_id is None:
        return row_clips(session, key, duration_sec)
    text_layer = find_text_layer(session.overlays, layer_id)
    return () if text_layer is None else text_layer.clips


ClipEdgeRef = tuple[str, TimelineClip, ClipEdge]


def clip_edges_at(
    session: TuningSession, t_sec: float, duration_sec: float
) -> list[ClipEdgeRef]:
    """The clip edge on *t_sec* on each row that has one, as slot, clip, and edge.

    A boundary two clips share is one edge, the later clip's start. A clip
    that runs to the song end has no edge there. Rows that follow their stems
    are left out: their clips move by themselves. So are locked layers.
    """
    edges: list[ClipEdgeRef] = []
    for slot in session.layer_z_order:
        if follows_stem(session, slot) or session.layers[slot].locked:
            continue
        clips = row_clips(session, slot, duration_sec)
        for clip in clips:
            if clip.start > 0.0 and matches_song_marker(clip.start, (t_sec,)):
                edges.append((slot, clip, "start"))
                break
        else:
            for clip in clips:
                if clip.has_end_cue and matches_song_marker(clip.end, (t_sec,)):
                    edges.append((slot, clip, "end"))
                    break
    return edges


def move_clip_edges(
    session: TuningSession,
    edges: Sequence[ClipEdgeRef],
    t_sec: float,
    duration_sec: float,
) -> int:
    """Move *edges* to *t_sec*, each as far as its clips allow. Returns how many moved.

    The lanes must be as they were when ``clip_edges_at`` found the edges. A
    shared boundary rolls, and moved clips stay selected.
    """
    moved = 0
    timeline = session.timeline
    for slot, clip, edge in edges:
        low, high = clip_trim_bounds(
            row_clips(session, slot, duration_sec),
            clip,
            edge,
            MIN_CLIP_SEC,
            duration_sec,
        )
        target = max(low, min(high, t_sec))
        if target == (clip.start if edge == "start" else clip.end):
            continue
        timeline.lanes[slot] = trim_clip(
            session.timeline.lanes[slot],
            clip,
            edge,
            target,
            duration_sec=duration_sec,
        )
        if edge == "start":
            timeline.clip_selection = timeline.clip_selection.remapped(
                slot, {clip.start: target}
            )
        moved += 1
    return moved


def selected_clip(
    session: TuningSession, slot: str, duration_sec: float
) -> TimelineClip | None:
    """The selected clip when it is the only one and sits on *slot*, else None."""
    start = session.timeline.clip_selection.sole_start(slot)
    if start is None:
        return None
    return clip_starting_at(row_clips(session, slot, duration_sec), start)


def selected_clips(
    session: TuningSession, duration_sec: float
) -> list[tuple[str, TimelineClip]]:
    """Every selected layer clip that still exists, in time order, with its
    slot. Empty while text clips are selected."""
    found: list[tuple[str, TimelineClip]] = []
    selection = session.timeline.clip_selection
    for slot in selection.slots():
        if slot not in session.layers:
            continue
        clips = row_clips(session, slot, duration_sec)
        for start in selection.on_slot(slot):
            clip = clip_starting_at(clips, start)
            if clip is not None:
                found.append((slot, clip))
    found.sort(key=lambda item: (item[1].start, item[0]))
    return found


def selection_touches(session: TuningSession, slot: str) -> bool:
    """Whether a selected clip sits on *slot*, so its row page and keys act on the selection."""
    return bool(session.timeline.clip_selection.on_slot(slot))


def set_clip_selection(session: TuningSession, selection: ClipSelection) -> None:
    """Replace the selection; a new anchor starts its flash and title swipe.

    A text clip that becomes the anchor is the one its page shows, and leaving
    text clips lets that go.
    """
    tl = session.timeline
    before = tl.clip_selection
    layer_id = text_layer_id_of(None if selection.anchor is None else selection.anchor[0])
    if layer_id is not None and selection.anchor is not None:
        session.overlays.selected_text_clip = (layer_id, selection.anchor[1])
    elif before.anchor is not None and is_text_key(before.anchor[0]):
        session.overlays.selected_text_clip = None
    if before == selection:
        return
    anchor_changed = before.anchor != selection.anchor
    tl.clip_selection = selection
    if selection.empty:
        tl.selected_clip_flash_start_ms = None
    elif anchor_changed:
        tl.selected_clip_flash_start_ms = pygame.time.get_ticks()
        tl.selected_clip_serial += 1


def select_clip(session: TuningSession, slot: str, start: float) -> None:
    """Select only the clip at *start* on *slot*."""
    set_clip_selection(session, ClipSelection.only(slot, start))


def clear_clip_selection(session: TuningSession) -> None:
    set_clip_selection(session, EMPTY_SELECTION)


def _starting_at(
    clips: Sequence[TimelineClip] | Sequence[TextClip], start: float
) -> TimelineClip | TextClip | None:
    return next((clip for clip in clips if clip.start == start), None)


def toggle_clip_selected(session: TuningSession, slot: str, start: float) -> None:
    """Add the clip to the selection (as its anchor), or take it out (Ctrl+click).

    A selection holds layer clips or text clips, never both, so a clip of the
    other kind starts a new one.
    """
    anchor = session.timeline.clip_selection.anchor
    if anchor is not None and is_text_key(anchor[0]) != is_text_key(slot):
        select_clip(session, slot, start)
        return
    set_clip_selection(session, session.timeline.clip_selection.toggled(slot, start))


def extend_clip_selection(
    session: TuningSession, slot: str, start: float, duration_sec: float
) -> None:
    """Select every clip over the time span from the anchor clip to this one,
    on the rows from the anchor's row to this one (Shift+click).

    With no anchor, or one of the other kind, selects only this clip.
    """
    anchor = session.timeline.clip_selection.anchor
    order = rows_like(session, slot)
    if anchor is None or anchor[0] not in order or slot not in order:
        select_clip(session, slot, start)
        return
    anchor_clip = _starting_at(strip_clips(session, anchor[0], duration_sec), anchor[1])
    clicked = _starting_at(strip_clips(session, slot, duration_sec), start)
    if anchor_clip is None or clicked is None:
        select_clip(session, slot, start)
        return
    low = min(anchor_clip.start, clicked.start)
    high = max(anchor_clip.end, clicked.end)
    first, last = sorted((order.index(anchor[0]), order.index(slot)))
    keys = [
        (row_slot, clip.start)
        for row_slot in order[first : last + 1]
        for clip in strip_clips(session, row_slot, duration_sec)
        if clip.start < high and clip.end > low
    ]
    selection = ClipSelection.of(keys, anchor)
    tl = session.timeline
    if tl.clip_selection != selection:
        tl.clip_selection = selection


def select_all_clips(
    session: TuningSession, rows: Sequence[str], duration_sec: float
) -> None:
    """Select every clip on *rows*: every layer, or every text (Ctrl+A)."""
    keys = [
        (key, clip.start)
        for key in rows
        for clip in strip_clips(session, key, duration_sec)
    ]
    anchor = session.timeline.clip_selection.anchor
    set_clip_selection(session, ClipSelection.of(keys, anchor))


def prune_clip_selection(session: TuningSession, duration_sec: float) -> None:
    """Drop selected clips that no longer exist (merged, deleted, or a row gone)."""
    tl = session.timeline
    keys = [(slot, clip.start) for slot, clip in selected_clips(session, duration_sec)]
    if len(keys) != tl.clip_selection.count:
        tl.clip_selection = ClipSelection.of(keys, tl.clip_selection.anchor)


def drop_moved_selection(session: TuningSession, duration_sec: float) -> None:
    """Deselect clips on rows that follow their stems once they have moved
    away, as when a stem setting changes."""
    tl = session.timeline
    selection = tl.clip_selection
    gone = {
        (slot, start)
        for slot in selection.slots()
        if follows_stem(session, slot)
        for start in set(selection.on_slot(slot)).difference(
            clip.start for clip in row_clips(session, slot, duration_sec)
        )
    }
    if gone:
        tl.clip_selection = ClipSelection.of(selection.clips - gone, selection.anchor)


def step_clip_selection(
    session: TuningSession,
    slot: str,
    *,
    forward: bool,
    playhead_sec: float,
    duration_sec: float,
) -> None:
    """Select only the next or previous clip on *slot*, stopping at the ends.

    Steps from the anchor when it is on *slot*. Otherwise picks the first
    clip starting at or after the playhead going forward, or the last
    starting at or before it going back.
    """
    if not clip_selection_allowed(session):
        return
    starts = [clip.start for clip in strip_clips(session, slot, duration_sec)]
    if not starts:
        return
    anchor = session.timeline.clip_selection.anchor
    current = anchor[1] if anchor is not None and anchor[0] == slot else None
    if current is None or current not in starts:
        if forward:
            pick = next((t for t in starts if t >= playhead_sec), starts[-1])
        else:
            pick = next((t for t in reversed(starts) if t <= playhead_sec), starts[0])
        select_clip(session, slot, pick)
        return
    index = starts.index(current)
    index = min(index + 1, len(starts) - 1) if forward else max(index - 1, 0)
    select_clip(session, slot, starts[index])


@dataclass
class _ClipDrag:
    slot: str
    # None moves the selected clips; an edge trims the grabbed clip, and
    # "roll" moves the boundary it shares with the next clip.
    grip: ClipGrip | None
    clip: TimelineClip
    # Each touched row's lane as it was.
    lanes: dict[str, TimelineLane]
    selection: ClipSelection
    # Pointer time minus the grabbed clip's start, held while clips move.
    grab_offset: float
    # The clips a move carries, by row; just the grabbed clip for a trim.
    moving: dict[str, tuple[TimelineClip, ...]]
    # The history's state from before the drag, naming its pending edit.
    before: EditSnapshot


def ask_delete_clips(
    modal: ModalHost,
    starts: Sequence[float],
    delete: Callable[[], None],
    *,
    body: str | None = None,
) -> None:
    """Confirm before *delete* removes the clips starting at *starts*."""
    several = len(starts) > 1
    modal.prompt_confirm(
        f"Delete {len(starts)} clips?"
        if several
        else f"Delete clip at {format_marker_time(starts[0])}?",
        "Delete clips" if several else "Delete clip",
        delete,
        body=body,
        destructive=True,
    )


class ClipEditor:
    """Edits to one layer's clips, each recorded for undo."""

    def __init__(
        self,
        session: TuningSession,
        history: EditHistory,
        *,
        duration_sec: float,
        beat_times: Sequence[float] = (),
        bar_times: Sequence[float] = (),
        pick_preset: ClipPresetPick | None = None,
        modal: ModalHost | None = None,
    ) -> None:
        """``pick_preset`` chooses a preset for a clip that starts a new one
        on a layer whose presets change on each clip."""
        self.session = session
        self.history = history
        self.duration_sec = duration_sec
        self.modal = modal if modal is not None else ModalHost()
        self._pick_preset = pick_preset
        self._beat_times = tuple(beat_times)
        self._bar_times = tuple(bar_times)
        self._drag: _ClipDrag | None = None

    def snap(self, t_sec: float) -> float:
        """Snap *t_sec* by the timeline's placement snap."""
        return snap_for_session(
            self.session, t_sec, self._beat_times, self._bar_times
        )

    @property
    def allowed(self) -> bool:
        return clip_edits_allowed(self.session)

    def row_allowed(self, slot: str) -> bool:
        """Whether the clips on *slot*'s row can be edited now."""
        return self.allowed and not self.session.layers[slot].locked

    def _refused(self, slots: Iterable[str]) -> bool:
        """Whether a layer's lock keeps the clips on *slots*; says which when one does."""
        reason = clips_lock_reason(self.session, slots)
        if reason is not None:
            self.history.report_refused(reason)
        return reason is not None

    def clips(self, slot: str) -> list[TimelineClip]:
        return row_clips(self.session, slot, self.duration_sec)

    def selected(self, slot: str) -> TimelineClip | None:
        return selected_clip(self.session, slot, self.duration_sec)

    def cut_out_hint(self, slot: str) -> str | None:
        """Why the selected clip has no cut out of its own, or None when it has."""
        clip = self.selected(slot)
        if clip is None or clip.has_end_cue:
            return None
        return cut_out_unavailable_hint(clip)

    def add_clip_at(self, slot: str, t_sec: float) -> bool:
        """Add a clip from *t_sec* (snapped) and select it.

        It runs to the next clip's start or one bar on, whichever is sooner,
        at the lane's last on level. A snap that lands inside the clip before
        starts the new one where that clip ends. False when edits are blocked
        or there is no room at *t_sec*.
        """
        session = self.session
        if not self.row_allowed(slot):
            return False
        clips = self.clips(slot)
        start = self.snap(t_sec)
        covering = clip_at(clips, start)
        if covering is not None:
            if covering.end <= t_sec:
                start = covering.end
            elif clip_at(clips, t_sec) is None:
                start = t_sec
            else:
                return False
        start = max(0.0, start)
        following = next((clip.start for clip in clips if clip.start > start), None)
        end = min(
            start + bar_length_sec(self._bar_times),
            self.duration_sec if following is None else following,
        )
        if end - start < MIN_CLIP_SEC or clip_at(clips, start) is not None:
            return False
        with self.history.recording("Add clip", rows=(slot,)) as edit:
            lane = session.timeline.lanes[slot]
            session.timeline.lanes[slot] = add_clip(
                lane,
                start,
                end,
                lane_last_on_level(lane, start),
                duration_sec=self.duration_sec,
                # On an each-clip layer a new clip starts a preset of its
                # own, even against the clip before; the first spare fills it
                # as the edit is recorded.
                recast=is_each_clip(session, slot),
            )
            select_clip(session, slot, start)
        return edit.refused is None

    def select_all(self) -> None:
        """Select every clip on every layer (Ctrl+A); not while recording."""
        if clip_selection_allowed(self.session):
            select_all_clips(
                self.session, self.session.layer_z_order, self.duration_sec
            )

    def targets(self, slot: str) -> list[tuple[str, TimelineClip]]:
        """The selected clips an edit from *slot*'s row acts on.

        The whole selection, on any rows, when it has a clip on *slot*;
        otherwise none, so a row shows and edits only a selection it is part of.
        """
        if not selection_touches(self.session, slot):
            return []
        return selected_clips(self.session, self.duration_sec)

    def lead(self, slot: str) -> TimelineClip | None:
        """The anchor clip of a selection touching *slot*, whose values cycles start from."""
        targets = self.targets(slot)
        if not targets:
            return None
        anchor = self.session.timeline.clip_selection.anchor
        for target_slot, clip in targets:
            if anchor == (target_slot, clip.start):
                return clip
        return targets[0][1]

    def targets_lock_reason(self, slot: str) -> str | None:
        """Which layers' locks keep the clips an edit from *slot*'s row acts on."""
        return clips_lock_reason(
            self.session, [target_slot for target_slot, _ in self.targets(slot)]
        )

    def prompt_delete_selected(self, slot: str) -> None:
        """Ask, then delete the selected clips."""
        targets = self.targets(slot)
        if not self.allowed or not targets:
            return
        if self._refused(target_slot for target_slot, _ in targets):
            return
        ask_delete_clips(
            self.modal,
            [clip.start for _, clip in targets],
            lambda: self.delete_selected(slot),
        )

    def delete_selected(self, slot: str, *, label: str | None = None) -> None:
        """Turn the selected clips off, without asking; *label* names the undo step (Cut clips).

        One clip: the next clip on its row is selected, else the previous.
        Several: the selection is cleared.
        """
        session = self.session
        if not clip_edits_allowed(session):
            return
        targets = self.targets(slot)
        rows = {target_slot for target_slot, _ in targets}
        if not targets or self._refused(rows):
            return
        if label is None:
            label = "Delete clip" if len(targets) == 1 else "Delete clips"
        with self.history.recording(label, rows=rows):
            for target_slot, clip in sorted(
                targets, key=lambda item: item[1].start, reverse=True
            ):
                session.timeline.lanes[target_slot] = remove_clip(
                    session.timeline.lanes[target_slot],
                    clip,
                    duration_sec=self.duration_sec,
                )
            if len(targets) > 1:
                clear_clip_selection(session)
                return
            target_slot, clip = targets[0]
            starts = [other.start for other in self.clips(target_slot)]
            pick = next((t for t in starts if t > clip.start), None)
            if pick is None:
                pick = next((t for t in reversed(starts) if t < clip.start), None)
            if pick is None:
                clear_clip_selection(session)
            else:
                select_clip(session, target_slot, pick)

    def split_at(self, slot: str, t_sec: float) -> bool:
        """Split the clip under *t_sec* in two and select the second part.

        On an each-clip layer the second part takes the first spare preset,
        or continues the first part's without one.

        False when edits are blocked, no clip is there, or either part would
        be too short.
        """
        session = self.session
        if not self.row_allowed(slot):
            return False
        clip = clip_at(self.clips(slot), t_sec)
        if (
            clip is None
            or t_sec < clip.start + MIN_CLIP_SEC
            or t_sec > clip.end - MIN_CLIP_SEC
        ):
            return False
        with self.history.recording("Split clip", rows=(slot,)) as edit:
            session.timeline.lanes[slot] = split_clip(
                session.timeline.lanes[slot],
                clip,
                t_sec,
                duration_sec=self.duration_sec,
            )
            start_new_clips(session, slot, self.duration_sec, (t_sec,))
            select_clip(session, slot, t_sec)
        return edit.refused is None

    def split_selected_at(self, slot: str, t_sec: float) -> bool:
        """Split every selected clip that *t_sec* crosses; the second parts are selected.

        False when edits are blocked or no selected clip can split there.
        """
        session = self.session
        if not clip_edits_allowed(session):
            return False
        crossed = [
            (target_slot, clip)
            for target_slot, clip in self.targets(slot)
            if clip.start + MIN_CLIP_SEC <= t_sec <= clip.end - MIN_CLIP_SEC
        ]
        rows = {target_slot for target_slot, _ in crossed}
        if not crossed or self._refused(rows):
            return False
        with self.history.recording("Split clips", rows=rows) as edit:
            for target_slot, clip in crossed:
                session.timeline.lanes[target_slot] = split_clip(
                    session.timeline.lanes[target_slot],
                    clip,
                    t_sec,
                    duration_sec=self.duration_sec,
                )
                start_new_clips(session, target_slot, self.duration_sec, (t_sec,))
            set_clip_selection(
                session,
                ClipSelection.of(
                    ((target_slot, t_sec) for target_slot, _ in crossed),
                    (crossed[0][0], t_sec),
                ),
            )
        return edit.refused is None

    def nudge_level(self, slot: str, *, forward: bool, large: bool) -> None:
        """Step each selected clip's opacity by 1% (10% when *large*), each clamped to its range."""
        if not clip_edits_allowed(self.session):
            return
        # Integer percent math matches the layer opacity fader (1% / 10%).
        step_pct = int(
            round((LEVEL_STEP_LARGE if large else LEVEL_STEP_SMALL) * 100.0)
        )
        delta = step_pct if forward else -step_pct
        self._set_levels(
            slot, lambda clip: int(round(float(clip.level) * 100.0)) + delta
        )

    def set_level_pct(self, slot: str, pct: int) -> None:
        """Set the selected clips' opacity in percent, clamped to its range."""
        if not clip_edits_allowed(self.session):
            return
        self._set_levels(slot, lambda _clip: int(pct))

    def _set_levels(self, slot: str, pct_for: Callable[[TimelineClip], int]) -> None:
        targets = self.targets(slot)
        if self._refused(target_slot for target_slot, _ in targets):
            return
        changes = []
        for target_slot, clip in targets:
            new_pct = max(clip_level_min_pct(), min(100, pct_for(clip)))
            new_level = new_pct / 100.0
            if not levels_equal(new_level, clip.level):
                changes.append((target_slot, replace(clip, level=new_level)))
        self._update(changes, "Clip level", "level")

    def set_blend(self, slot: str, blend: BlendMode | None) -> None:
        """Set the selected clips' blend mode; None inherits the layer's."""
        self._update_each(slot, "Clip blend", "blend", lambda clip: (
            None if clip.blend == blend else replace(clip, blend=blend)
        ))

    def set_cut_in(self, slot: str, cut: CutType) -> None:
        """Set how the selected clips start."""
        self._update_each(slot, "Clip cut", "cut_in", lambda clip: (
            None if clip.cut_in == cut else replace(clip, cut_in=cut)
        ))

    def set_cut_out(self, slot: str, cut: CutType) -> None:
        """Set how the selected clips end. A clip with no end cue of its own is skipped."""
        self._update_each(slot, "Clip cut", "cut_out", lambda clip: (
            None
            if not clip.has_end_cue or clip.cut_out == cut
            else replace(clip, cut_out=cut)
        ))

    def _update_each(
        self,
        slot: str,
        label: str,
        kind: str,
        change: Callable[[TimelineClip], TimelineClip | None],
    ) -> None:
        if not clip_edits_allowed(self.session):
            return
        targets = self.targets(slot)
        if self._refused(target_slot for target_slot, _ in targets):
            return
        changes = []
        for target_slot, clip in targets:
            changed = change(clip)
            if changed is not None:
                changes.append((target_slot, changed))
        self._update(changes, label, kind)

    def set_starts_preset(self, slot: str, starts: bool) -> None:
        """Make the selected clip start a preset of its own, or continue the one before.

        Only a clip butting the one before can continue it. Starting one takes
        the list's first spare, else picks a preset from the layer's folder.
        """
        clip = self._editable(slot)
        if clip is None:
            return
        clips = self.clips(slot)
        if not clip_butts_previous(clips, clip):
            return
        if clip_starts_preset(clips, clip) == starts:
            return
        if not starts:
            with self.history.recording("Clip continues preset", rows=(slot,)):
                self._write_preset(slot, clip, None)
            return
        label = "Clip starts new preset"
        spare = first_spare(self.session, slot, self.duration_sec)
        if spare is not None:
            # Only the clip changes: the spare is already in the list.
            with self.history.recording(label, rows=(slot,)):
                self._write_preset(slot, clip, spare)
            return
        preset = None if self._pick_preset is None else self._pick_preset(slot)
        if preset is not None:
            self._set_preset(slot, clip, preset, label)

    def pick_another_preset(self, slot: str) -> None:
        """Give the selected clip another preset from the layer's folder."""
        clip = self._editable(slot)
        if clip is None or self._pick_preset is None:
            return
        if not clip_starts_preset(self.clips(slot), clip):
            return
        preset = self._pick_preset(slot)
        if preset is None:
            return
        self._set_preset(slot, clip, preset, "Pick clip preset")

    def use_spare(self, slot: str, spare: PresetListEntry) -> None:
        """Give the selected clip a preset no clip holds. Its own becomes the last spare."""
        clip = self._editable(slot)
        if clip is None or not clip_starts_preset(self.clips(slot), clip):
            return
        if spare not in spare_presets(self.session, slot, self.duration_sec):
            return
        # Only the clip changes: the list follows as the edit is recorded.
        with self.history.recording("Use spare preset", rows=(slot,)):
            self._write_preset(slot, clip, spare)

    def set_preset(self, slot: str, preset: PresetListEntry) -> None:
        """Give the selected clip *preset* (Paste, or chosen in the browser)."""
        clip = self._editable(slot)
        if clip is None or clip.preset == preset:
            return
        self._set_preset(slot, clip, preset, "Paste clip preset")

    def _set_preset(
        self, slot: str, clip: TimelineClip, preset: PresetListEntry, label: str
    ) -> None:
        with self.history.recording(label, rows=(slot,)):
            set_clip_preset_and_list(
                self.session, slot, clip.start, preset, self.duration_sec
            )

    def _write_preset(
        self, slot: str, clip: TimelineClip, preset: PresetListEntry | None
    ) -> None:
        self.session.timeline.lanes[slot] = set_clip_preset(
            self.session.timeline.lanes[slot],
            clip.start,
            preset,
            duration_sec=self.duration_sec,
        )

    def trim_step(
        self, slot: str, edge: ClipEdge, *, forward: bool, large: bool
    ) -> None:
        """Move one edge of the selected clip by a snap step (a bar when *large*)."""
        clip = self._editable(slot)
        if clip is None:
            return
        current = clip.start if edge == "start" else clip.end
        target = self.step_time(current, forward=forward, large=large)
        with self.history.recording(
            "Trim clip", merge_key=("trim", slot, edge), rows=(slot,)
        ):
            self._trim(slot, clip, edge, target)

    def trim_to(self, slot: str, edge: ClipEdge, t_sec: float) -> None:
        """Move one edge of the selected clip to *t_sec*, within its trim bounds."""
        clip = self._editable(slot)
        if clip is None:
            return
        with self.history.recording(
            "Trim clip", merge_key=("trim", slot, edge), rows=(slot,)
        ):
            self._trim(slot, clip, edge, t_sec)

    def trim_limits(self, slot: str, edge: ClipEdge) -> tuple[float, float] | None:
        """Where the selected clip's *edge* can go, or None with no clip to trim."""
        clip = self.selected(slot)
        if clip is None or not self.row_allowed(slot):
            return None
        return clip_trim_bounds(
            self.clips(slot), clip, edge, MIN_CLIP_SEC, self.duration_sec, roll=True
        )

    # A drag spans frames: begin on the first motion, update per motion, then
    # end on release or cancel on Esc.

    @property
    def dragging(self) -> bool:
        return self._live_drag() is not None

    @property
    def drag_grip(self) -> ClipGrip | None:
        """The edge grip being dragged, or None for a move or no drag."""
        drag = self._live_drag()
        return None if drag is None else drag.grip

    def _live_drag(self) -> _ClipDrag | None:
        """The drag, dropped once another edit has begun, which recorded it."""
        if self._drag is not None and not self.history.holds(self._drag.before):
            self._drag = None
        return self._drag

    def begin_drag(
        self, slot: str, clip_t: float, grip: ClipGrip | None, grab_t: float
    ) -> bool:
        """Start moving (*grip* None), trimming, or rolling *slot*'s clip at *clip_t*.

        *grab_t* is the song time under the pointer.

        A move carries every selected clip when the grabbed one is selected.
        A ``"start"`` or ``"end"`` grip trims only the grabbed clip, opening a
        gap at a boundary it shares with a neighbour; ``"roll"`` moves the
        clip's end and the next clip's start together. A row that follows its
        stem becomes the user's own here, until ``cancel_drag``.
        """
        self.cancel_drag()
        session = self.session
        if not self.row_allowed(slot):
            return False
        clip = clip_at(self.clips(slot), clip_t)
        if clip is None:
            return False
        moving: dict[str, tuple[TimelineClip, ...]] = {slot: (clip,)}
        selection = session.timeline.clip_selection
        if grip is None and selection.contains(slot, clip.start):
            grouped: dict[str, list[TimelineClip]] = {}
            for target_slot, target in selected_clips(session, self.duration_sec):
                grouped.setdefault(target_slot, []).append(target)
            moving = {key: tuple(value) for key, value in grouped.items()}
        if self._refused(moving):
            return False
        label = {None: "Move clip", "roll": "Roll clips"}.get(grip, "Trim clip")
        if grip is None and sum(len(group) for group in moving.values()) > 1:
            label = "Move clips"
        before = self.history.begin(label, rows=moving)
        lanes = session.timeline.lanes
        self._drag = _ClipDrag(
            slot=slot,
            grip=grip,
            clip=clip,
            lanes={key: copy_lane(lanes[key]) for key in moving},
            selection=selection,
            grab_offset=grab_t - clip.start,
            moving=moving,
            before=before,
        )
        return True

    def drag_snap(
        self, t_sec: float, offsets: Sequence[float], marker_tolerance_sec: float
    ) -> float:
        """Snap a dragged point: onto a song marker near one of *offsets* from
        it, else by placement snap."""
        if self.session.timeline.marker_snap:
            on_marker = marker_snap_start(
                t_sec, offsets, self.session.song_markers.times, marker_tolerance_sec
            )
            if on_marker is not None:
                return on_marker
        return self.snap(t_sec)

    def update_drag(
        self,
        t_sec: float,
        *,
        marker_tolerance_sec: float = 0.0,
        snap: bool = True,
    ) -> None:
        """Place the dragged clips or edge for the pointer at *t_sec*, snapped.

        With marker snap on, an edge within *marker_tolerance_sec* of a song
        marker lands on it; a move tries both ends of the grabbed clip.
        *snap* False places freely.

        Each update starts again from the lanes the drag began with, so
        snapping and clamping never accumulate.
        """
        drag = self._live_drag()
        if drag is None:
            return
        self._restore_drag_lanes(drag)
        offsets = (0.0,)
        if drag.grip is None:
            t_sec -= drag.grab_offset
            offsets = (0.0, drag.clip.end - drag.clip.start)
        if snap:
            t_sec = self.drag_snap(t_sec, offsets, marker_tolerance_sec)
        if drag.grip is None:
            self._move_group(drag, t_sec - drag.clip.start)
        elif drag.grip == "roll":
            self._trim(drag.slot, drag.clip, "end", t_sec)
        else:
            self._trim(drag.slot, drag.clip, drag.grip, t_sec, roll=False)

    def end_drag(self) -> None:
        """Keep the drag's result as one undo step."""
        if self._live_drag() is None:
            return
        self._drag = None
        self.history.commit()

    def cancel_drag(self) -> None:
        """Put the clips back where the drag began; nothing is recorded, and a
        row the drag took over follows its stem again."""
        drag = self._live_drag()
        if drag is None:
            return
        self._drag = None
        self._restore_drag_lanes(drag)
        self.session.timeline.clip_selection = drag.selection
        self.history.cancel()

    def _restore_drag_lanes(self, drag: _ClipDrag) -> None:
        lanes = self.session.timeline.lanes
        for slot, lane in drag.lanes.items():
            lanes[slot] = copy_lane(lane)
        self.session.timeline.clip_selection = drag.selection

    def _move_group(self, drag: _ClipDrag, delta: float) -> None:
        """Shift every moving clip by one *delta*, clamped so no row collides."""
        low, high = -self.duration_sec, self.duration_sec
        for slot, group in drag.moving.items():
            slot_low, slot_high = clips_move_bounds(
                self.clips(slot), group, self.duration_sec
            )
            low, high = max(low, slot_low), min(high, slot_high)
        shift = max(low, min(high, delta))
        session = self.session
        selection = session.timeline.clip_selection
        grabbed_selected = selection.contains(drag.slot, drag.clip.start)
        for slot, group in drag.moving.items():
            session.timeline.lanes[slot] = move_clips(
                session.timeline.lanes[slot],
                group,
                shift,
                duration_sec=self.duration_sec,
            )
            selection = selection.remapped(
                slot, {clip.start: clip.start + shift for clip in group}
            )
        if not grabbed_selected:
            selection = ClipSelection.only(drag.slot, drag.clip.start + shift)
        session.timeline.clip_selection = selection

    def _editable(self, slot: str) -> TimelineClip | None:
        """*slot*'s selected clip when it can be edited now. Says why when the
        layer's lock keeps it."""
        if not clip_edits_allowed(self.session):
            return None
        clip = self.selected(slot)
        return None if clip is None or self._refused((slot,)) else clip

    def step_time(self, t_sec: float, *, forward: bool, large: bool) -> float:
        """The next grid time from *t_sec*: the snap grid, or bars when *large*."""
        tl = self.session.timeline
        bars = (
            shift_bars_by_beats(self._bar_times, self._beat_times, tl.bar_phase_offset)
            if tl.bar_phase_offset
            else self._bar_times
        )
        if large or tl.placement_snap == "bar":
            grid: Sequence[float] = bars
        elif tl.placement_snap == "beat":
            grid = self._beat_times
        else:
            grid = ()
        eps = 1e-6
        if forward:
            pick = next((float(t) for t in grid if t > t_sec + eps), None)
        else:
            pick = next((float(t) for t in reversed(grid) if t < t_sec - eps), None)
        if pick is not None:
            return pick
        if large:
            step = bar_length_sec(self._bar_times)
        elif grid:
            # Past the grid's end, keep stepping at its usual interval.
            step = (
                bar_length_sec(grid) if len(grid) > 1 else FREE_TRIM_STEP_SEC
            )
        else:
            step = FREE_TRIM_STEP_SEC
        return t_sec + step if forward else t_sec - step

    def _trim(
        self,
        slot: str,
        clip: TimelineClip,
        edge: ClipEdge,
        t_sec: float,
        *,
        roll: bool = True,
    ) -> None:
        """Trim *edge*; a shared edge rolls unless *roll* is False."""
        session = self.session
        lane = session.timeline.lanes[slot]
        low, high = clip_trim_bounds(
            self.clips(slot), clip, edge, MIN_CLIP_SEC, self.duration_sec, roll=roll
        )
        target = max(low, min(high, t_sec))
        session.timeline.lanes[slot] = trim_clip(
            lane,
            clip,
            edge,
            target,
            duration_sec=self.duration_sec,
            roll=roll,
        )
        if edge == "start":
            tl = session.timeline
            tl.clip_selection = tl.clip_selection.remapped(
                slot, {clip.start: target}
            )

    def _update(
        self, changes: Sequence[tuple[str, TimelineClip]], label: str, kind: str
    ) -> None:
        """Write each changed clip; a run of the same edit on the same clips is one step."""
        if not changes:
            return
        session = self.session
        merge_key = (kind, session.timeline.clip_selection.clips)
        rows = {target_slot for target_slot, _ in changes}
        with self.history.recording(label, merge_key=merge_key, rows=rows):
            for target_slot, clip in changes:
                session.timeline.lanes[target_slot] = update_clip(
                    session.timeline.lanes[target_slot],
                    clip,
                )
            # A level change can merge a clip into a matching neighbour.
            prune_clip_selection(session, self.duration_sec)


def clip_level_min_pct() -> int:
    """The lowest opacity, in percent, a clip edit can set."""
    return int(round(LEVEL_EDIT_MIN * 100.0))


def cut_out_unavailable_hint(clip: TimelineClip) -> str:
    """Why *clip* (one without an end cue) has no cut out to set."""
    if clip.butts_next:
        return "Butts the next clip; set its Cut in"
    return "Runs to the song end"
