"""Undo and redo for timeline, song marker, preset list, and placement edits.

Each entry holds the timeline (with its bar phase), the song markers, every
layer's preset list, switching trigger, and placement, and the
text layers, before and after one edit: a bulk command, a
hand edit to a clip or song marker, a recorded take, a bar phase nudge, a preset
list edit, a change of when presets change, a layer or text layer placed,
moved, or resized, a text layer added, removed, or its clips edited,
which covers their looks and places, or any layer or the Post-FX line
reordered. Undo runs only while that state still matches
what the edit left behind, so a change made outside the history is never
thrown away. Layer changes count, since lanes and preset lists are keyed by
slot.

Each entry names its scopes, so the Undo command can refuse one that changes
a locked section: :data:`TIMELINE_SCOPE`, :func:`preset_list_scope`,
:func:`placement_scope`, :func:`clips_scope`, and :func:`layer_order_scope` for each
layer, :data:`POST_FX_LINE_SCOPE`, and
:func:`text_layer_scope` for each text layer, whose clips, looks and all, count
as the timeline's too. They are
the scope the edit was begun with plus whatever it changed. An edit a lock forbids is put back as it finishes, unrecorded.

An edit to a row that follows its stem names the row (``rows``, or
:meth:`EditHistory.take_over_rows` part way through). It takes the stem's
clips as its own first, inside the edit, so Undo puts it back to following. A
row whose clips the edit leaves as they were goes on following.

Edits that share a merge key and follow each other closely fold into one
entry, so a held nudge key or a whole drag undoes as one step. The clip
selection is restored with the lanes but does not count as a change. The
selected song marker is the same, restored only when the markers change.

A take is one step from start to stop (:meth:`EditHistory.begin_take`). An
edit recorded while it runs joins it, except one to a preset list, which is put
back: it would move presets between clips the take is changing.

Each layer's own preset and browse folder are captured too. Most edits
restore them only for a layer whose switching they turn on or off; an edit
begun with ``restores_browse`` (Randomize presets) counts them as a change
and puts them back on every layer.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Hashable, Iterable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import dataclass, replace
from pathlib import Path

from cleave.config import TextLayerConfig
from cleave.config_schema.layers import preset_switching_mode_for_trigger
from cleave.layer_order import POST_FX_LINE, SPLIT_SCREEN, text_layer_id_of
from cleave.placement import Placement
from cleave.preset_list_entry import PresetListEntry
from cleave.song_markers import SongMarker
from cleave.text_layers import TextClips
from cleave.timeline import TimelineLane, copy_lane, lane_clips, whole_song_lane
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.row_lanes import follow_again, give_own_clips, row_lane
from cleave.viz.session import (
    BrowseSnapshot,
    LayerRuntime,
    LayoutRuntime,
    TuningSession,
)
from cleave.viz.strip_rows import keeping_focus_row
from cleave.viz.take_waits import CHANGE_PRESETS, wait_text

_MAX_ENTRIES = 100
_MERGE_WINDOW_SEC = 1.0

EditScope = tuple[str, ...]
TIMELINE_SCOPE: EditScope = ("timeline",)
# Where the Post-FX line is among the layers.
POST_FX_LINE_SCOPE: EditScope = ("post_fx_line",)
# Whether split screen is on, and where the group is among the layers.
SPLIT_SCREEN_SCOPE: EditScope = ("split_screen",)
TAKE_KEEPS_PRESETS_TEXT = wait_text(CHANGE_PRESETS)


def preset_list_scope(slot: str) -> EditScope:
    """Scope of an edit to *slot*'s preset list."""
    return ("preset_list", slot)


def placement_scope(slot: str) -> EditScope:
    """Scope of an edit to where *slot* sits on the frame."""
    return ("placement", slot)


def clips_scope(slot: str) -> EditScope:
    """Scope of an edit to the clips on *slot*'s row."""
    return ("clips", slot)


def layer_order_scope(key: str) -> EditScope:
    """Scope of an edit to where the layer *key* names, the Post-FX line, or the
    split screen is in the order. A visualizer's covers whether it is in the split
    screen too."""
    if key == POST_FX_LINE:
        return POST_FX_LINE_SCOPE
    if key == SPLIT_SCREEN:
        return SPLIT_SCREEN_SCOPE
    layer_id = text_layer_id_of(key)
    return ("layer_order", key) if layer_id is None else text_layer_scope(layer_id)


def text_layer_scope(layer_id: str) -> EditScope:
    """Scope of an edit to a text layer: its clips, its place in the order, or
    whether it is there."""
    return ("text_layer", layer_id)


def scope_text_layer(scope: EditScope) -> str | None:
    """The id of the text layer *scope* names, or None for any other scope."""
    return scope[1] if len(scope) == 2 and scope[0] == "text_layer" else None


def layer_scope_slot(scope: EditScope) -> str | None:
    """The visualizer a preset list, placement, clips, or order scope names, or
    None for any other."""
    if len(scope) == 2 and scope[0] in (
        "preset_list",
        "placement",
        "clips",
        "layer_order",
    ):
        return scope[1]
    return None


@dataclass(frozen=True)
class EditSnapshot:
    """What undo restores: the state on one side of an edit."""

    lanes: dict[str, TimelineLane]
    # Whether each layer follows its stem. One that does has no entry in ``lanes``.
    follow_stem: dict[str, bool]
    # Where Cleave had placed the clips of each layer that follows its stem.
    # Worked out from the rest, so never restored and never a change.
    stem_lanes: dict[str, TimelineLane]
    bar_phase_offset: int
    song_markers: list[SongMarker]
    preset_lists: dict[str, list[PresetListEntry]]
    # Each layer's switching trigger: entering or leaving "timeline clip" moves
    # presets between the list and the clips in the same step.
    triggers: dict[str, str]
    # Each layer's placed switch, box, and edge softness.
    placements: dict[str, tuple[bool, Placement, int]]
    # Whether each visualizer is in the split screen. It goes with the order.
    in_split: dict[str, bool]
    # Every text layer. Its clips count as a change; its name, switch, and
    # lock do not.
    text_layers: tuple[TextLayerConfig, ...]
    # Every layer and the Post-FX line, front to back.
    layer_order: tuple[str, ...]
    layout: tuple[str, str, float, int, float]
    # Each layer's opacity, which Generate timeline may set. Restored with the
    # rest, but a later opacity change does not stop undo.
    opacities: dict[str, int]
    # Each layer's switch timing, which Generate timeline may set: preset
    # duration, soft cut length, and projectM hard cuts. Restored like opacity.
    switch_timing: dict[str, tuple[float, float, bool]]
    # Timeline > Visualizer Cuts hard and soft switches, which Generate timeline and
    # Set visualizer cuts turn on for the cuts they give clip edges, and the
    # soft cuts' shift for crossfade, which Generate timeline turns on.
    cut_fades: tuple[bool, bool, bool]
    # Restored with the rest, but never counts as a change.
    clip_selection: ClipSelection
    text_clip_selection: tuple[str, float] | None
    # Restored when the markers are, but never counts as a change.
    selected_marker: int | None
    # Each layer's own preset and browse position. Restored for a layer whose
    # switching the step turns on or off, but never count as a change.
    browse: dict[str, tuple[Path | None, BrowseSnapshot]]

    def row_lane(self, slot: str) -> TimelineLane:
        """*slot*'s clips on this side of the edit, whoever placed them."""
        if self.follow_stem.get(slot, True):
            return self.stem_lanes.get(slot) or whole_song_lane()
        return self.lanes[slot]

    def same_content(self, other: EditSnapshot) -> bool:
        return (
            self.lanes == other.lanes
            and self.follow_stem == other.follow_stem
            and self.bar_phase_offset == other.bar_phase_offset
            and self.song_markers == other.song_markers
            and self.preset_lists == other.preset_lists
            and self.triggers == other.triggers
            and self.placements == other.placements
            and self.in_split == other.in_split
            and _text_layer_state(self.text_layers)
            == _text_layer_state(other.text_layers)
            and self.layer_order == other.layer_order
            and self.layout == other.layout
            and self.opacities == other.opacities
            and self.switch_timing == other.switch_timing
            and self.cut_fades == other.cut_fades
        )


@dataclass
class EditOutcome:
    """How a recorded edit ended, filled in as its block finishes.

    ``refused`` says which lock forbade it, when one did: the edit has been
    put back. ``before`` is the state from before the edit. ``taken`` names the
    layers that followed their stems and now have their own clips.
    """

    before: EditSnapshot
    refused: str | None = None
    taken: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Entry:
    label: str
    before: EditSnapshot
    after: EditSnapshot
    merge_key: Hashable | None
    committed_at: float
    scope: EditScope
    scopes: frozenset[EditScope]
    restores_browse: bool = False


@dataclass(frozen=True)
class _Pending:
    label: str
    before: EditSnapshot
    merge_key: Hashable | None
    scope: EditScope
    restores_browse: bool = False
    keeps_list_order: bool = False
    is_take: bool = False


def _layout_state(layout: LayoutRuntime) -> tuple[str, str, float, int, float]:
    """The Layout settings Generate timeline may set, as snapshots hold them."""
    return (
        layout.mode,
        layout.pattern,
        layout.density,
        layout.feather_pct,
        layout.transition,
    )


def _placement_state(layer: LayerRuntime) -> tuple[bool, Placement, int]:
    return layer.placed, layer.placement, layer.edge_softness_pct


def _text_layer_state(
    layers: Sequence[TextLayerConfig],
) -> list[tuple[str, TextClips]]:
    """What undo covers of each text layer, in order."""
    return [(layer.id, layer.clips) for layer in layers]


def recording_layer_edit(
    history: EditHistory | None,
    label: str,
    scope: EditScope,
    merge_key: Hashable | None = None,
) -> AbstractContextManager[object]:
    """One undo step for an edit to a layer or the order. A run on one
    *merge_key* folds into one, and an edit made during a take joins the
    take's."""
    if history is None or history.pending:
        return nullcontext()
    return history.recording(label, merge_key=merge_key, scope=scope)


class EditHistory:
    """Bounded undo and redo stacks of edit snapshots."""

    def __init__(
        self,
        session: TuningSession,
        *,
        on_preset_list_change: Callable[[str], None] | None = None,
        on_trigger_restored: Callable[[str], None] | None = None,
        on_browse_restored: Callable[[str], None] | None = None,
        on_song_markers_restored: Callable[[], None] | None = None,
        on_layer_order_restored: Callable[[], None] | None = None,
        scope_locked: Callable[[EditScope], bool] | None = None,
        before_commit: Callable[[EditSnapshot, bool], None] | None = None,
        refuse: Callable[[EditSnapshot], str | None] | None = None,
        on_refused: Callable[[str], None] | None = None,
        on_rows_taken: Callable[[tuple[str, ...]], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """``before_commit`` runs as each edit finishes, before it is recorded,
        with the state from before the edit. Changes it makes join the
        same undo step (each-clip layers keep their clips and list in step).
        It also hears whether the edit was begun with ``keeps_list_order``.
        ``refuse`` then says why a lock forbids the edit, if one does: the
        edit is put back and ``on_refused`` told. Undo and redo call
        ``on_trigger_restored`` for a layer whose switching trigger they
        change, else ``on_preset_list_change`` for one whose list they do,
        and ``on_browse_restored`` for one whose own preset or browse folder
        a ``restores_browse`` edit puts back. ``on_song_markers_restored`` runs
        when they change the song markers, and ``on_layer_order_restored`` when
        they change the order of the layers. ``on_rows_taken`` hears which layers
        an edit gave their own clips, once it is recorded.
        """
        self.session = session
        self._on_preset_list_change = on_preset_list_change
        self._on_trigger_restored = on_trigger_restored
        self._on_browse_restored = on_browse_restored
        self._on_song_markers_restored = on_song_markers_restored
        self._on_layer_order_restored = on_layer_order_restored
        self._before_commit = before_commit
        self._refuse = refuse
        self._on_refused = on_refused
        self._on_rows_taken = on_rows_taken
        self._scope_locked = scope_locked
        self._clock = clock
        self._undo: list[_Entry] = []
        self._redo: list[_Entry] = []
        self._pending: _Pending | None = None
        # The rows the pending edit took over from their stems, then the ones
        # the last recorded edit kept.
        self._taking: list[str] = []
        self._taken: tuple[str, ...] = ()
        # Text layers an undo or redo took away, as they last were. Their name,
        # switch, and lock are not part of a step, so are kept for their return.
        self._removed_text_layers: dict[str, TextLayerConfig] = {}

    @contextmanager
    def recording(
        self,
        label: str,
        *,
        merge_key: Hashable | None = None,
        scope: EditScope = TIMELINE_SCOPE,
        restores_browse: bool = False,
        rows: Iterable[str] = (),
        keeps_list_order: bool = False,
    ) -> Iterator[EditOutcome]:
        """Record the edit in this block. One that changes nothing is skipped.

        *rows* are the layers whose clips it edits: see ``take_over_rows``.
        *keeps_list_order* is for one that fills whole rows, so the presets of
        the clips it replaces keep their places in the preset lists.

        The outcome it gives says, after the block, whether a lock refused it.

        During a take the edit joins the take's step instead of its own.
        """
        if self._pending is not None and self._pending.is_take:
            outcome = EditOutcome(self._capture())
            self.take_over_rows(rows)
            try:
                yield outcome
            finally:
                outcome.refused = self._refuse_in_take(
                    outcome.before, restores_browse=restores_browse
                )
            return
        outcome = EditOutcome(
            self.begin(
                label,
                merge_key=merge_key,
                scope=scope,
                restores_browse=restores_browse,
                rows=rows,
                keeps_list_order=keeps_list_order,
            )
        )
        try:
            yield outcome
        finally:
            outcome.refused = self.commit()
            outcome.taken = self._taken

    def _refuse_in_take(
        self, before: EditSnapshot, *, restores_browse: bool
    ) -> str | None:
        """Put back an edit made during a take when it changed a preset list, or
        moved presets between a list and its layer's clips. Says why, or None."""
        after = self._capture()
        moved_presets = any(
            trigger != before.triggers.get(slot)
            and "timeline" in (trigger, before.triggers.get(slot))
            for slot, trigger in after.triggers.items()
        )
        if not (
            moved_presets
            or after.preset_lists != before.preset_lists
            or (restores_browse and after.browse != before.browse)
        ):
            return None
        self._restore(before, restores_browse=restores_browse)
        self.report_refused(TAKE_KEEPS_PRESETS_TEXT)
        return TAKE_KEEPS_PRESETS_TEXT

    @property
    def pending(self) -> bool:
        """True between ``begin`` and ``commit`` or ``cancel``, and during a take."""
        return self._pending is not None

    def holds(self, before: EditSnapshot) -> bool:
        """True while the edit whose ``begin`` returned *before* is still pending.

        False once another edit has begun, which committed this one.
        """
        return self._pending is not None and self._pending.before is before

    def begin(
        self,
        label: str,
        *,
        merge_key: Hashable | None = None,
        scope: EditScope = TIMELINE_SCOPE,
        restores_browse: bool = False,
        rows: Iterable[str] = (),
        keeps_list_order: bool = False,
    ) -> EditSnapshot:
        """Start an edit that may span frames, such as a drag.

        *rows* are the layers whose clips it edits: see ``take_over_rows``.

        A ``begin`` while another edit is pending commits that one first.
        Returns the state the edit starts from.
        """
        self._finish_pending()
        before = self._capture()
        self._pending = _Pending(
            label, before, merge_key, scope, restores_browse, keeps_list_order
        )
        self._taking = []
        self.take_over_rows(rows)
        return before

    def begin_take(self, label: str, *, rows: Iterable[str]) -> None:
        """Start the step a take records as, up to ``end_take``.

        Edits recorded meanwhile join it, and a ``commit`` or ``cancel`` from a
        drag the take cut short leaves it running.
        """
        self.begin(label, rows=rows)
        assert self._pending is not None
        self._pending = replace(self._pending, is_take=True)

    def end_take(self) -> bool:
        """Record the take as one step. Does nothing when none is running.

        False when the take changed nothing, so there is no step and nothing
        has been said.
        """
        if self._pending is None or not self._pending.is_take:
            return True
        last = self._undo[-1] if self._undo else None
        if self._finish_pending() is not None:
            return True
        return bool(self._undo) and self._undo[-1] is not last

    def take_over_rows(self, slots: Iterable[str]) -> None:
        """Give each of *slots* that follows its stem the stem's clips as its
        own: the same edges, cuts, and presets. For the pending edit, before it
        writes to those rows. A row it then leaves unchanged goes back to
        following as the edit finishes."""
        for slot in slots:
            if self.session.layers[slot].follow_stem:
                give_own_clips(self.session, slot, row_lane(self.session, slot))
                self._taking.append(slot)

    def _release_unchanged_rows(self, before: EditSnapshot) -> None:
        """Let the rows taken over follow again where the edit changed no clip."""
        for slot in self._taking:
            now = lane_clips(row_lane(self.session, slot), duration_sec=math.inf)
            if now == lane_clips(before.row_lane(slot), duration_sec=math.inf):
                follow_again(self.session, slot)

    def commit(self) -> str | None:
        """Record the pending edit, folding it into the last one when it merges.

        Returns why a lock refused the edit, which is then put back, or None.
        """
        if self._pending is not None and self._pending.is_take:
            return None
        return self._finish_pending()

    def _finish_pending(self) -> str | None:
        pending = self._pending
        if pending is None:
            return None
        self._pending = None
        self._taken = ()
        self._release_unchanged_rows(pending.before)
        if self._before_commit is not None:
            self._before_commit(pending.before, pending.keeps_list_order)
        after = self._capture()
        browse_changed = pending.restores_browse and after.browse != pending.before.browse
        if after.same_content(pending.before) and not browse_changed:
            return None
        refused = None if self._refuse is None else self._refuse(pending.before)
        if refused is not None:
            self._restore(pending.before, restores_browse=pending.restores_browse)
            self.report_refused(refused)
            return refused
        scopes = _changed_scopes(pending.before, after, pending.scope) | {pending.scope}
        if pending.restores_browse:
            scopes |= _browse_scopes(pending.before, after)
        now = self._clock()
        top = self._undo[-1] if self._undo else None
        if (
            top is not None
            and pending.merge_key is not None
            and top.merge_key == pending.merge_key
            and top.scope == pending.scope
            and now - top.committed_at <= _MERGE_WINDOW_SEC
            and top.after.same_content(pending.before)
        ):
            if after.same_content(top.before):
                # The run of edits ended where it began.
                self._undo.pop()
            else:
                self._undo[-1] = replace(
                    top,
                    label=pending.label,
                    after=after,
                    committed_at=now,
                    scopes=top.scopes | scopes,
                )
        else:
            self._undo.append(
                _Entry(
                    pending.label,
                    pending.before,
                    after,
                    pending.merge_key,
                    now,
                    pending.scope,
                    scopes,
                    pending.restores_browse,
                )
            )
            del self._undo[:-_MAX_ENTRIES]
        self._redo.clear()
        self._taken = tuple(
            slot for slot in self._taking if not self.session.layers[slot].follow_stem
        )
        if self._taken and self._on_rows_taken is not None:
            self._on_rows_taken(self._taken)
        return None

    def report_refused(self, reason: str) -> None:
        """Say which lock forbids an edit, as a refused ``commit`` does."""
        if self._on_refused is not None:
            self._on_refused(reason)

    def cancel(self) -> None:
        """Drop the pending edit without recording it. The caller restores
        state, except that the rows taken over follow their stems again."""
        if self._pending is None or self._pending.is_take:
            return
        self._pending = None
        for slot in self._taking:
            follow_again(self.session, slot)

    def rollback(self, before: EditSnapshot) -> None:
        """Put a failed edit back to *before*, its ``begin`` state, unrecorded."""
        restores_browse = self._pending is not None and self._pending.restores_browse
        self._pending = None
        self._restore(before, restores_browse=restores_browse)

    @property
    def can_undo(self) -> bool:
        """False while an edit is pending, such as a drag or a take."""
        return (
            self._pending is None
            and bool(self._undo)
            and self._matches(self._undo[-1].after)
        )

    @property
    def can_redo(self) -> bool:
        return (
            self._pending is None
            and bool(self._redo)
            and self._matches(self._redo[-1].before)
        )

    @property
    def undo_scopes(self) -> frozenset[EditScope]:
        """Scopes of the command Undo would reverse; empty when it cannot."""
        return self._undo[-1].scopes if self.can_undo else frozenset()

    @property
    def redo_scopes(self) -> frozenset[EditScope]:
        """Scopes of the command Redo would repeat; empty when it cannot."""
        return self._redo[-1].scopes if self.can_redo else frozenset()

    @property
    def undo_locked(self) -> bool:
        """True when a section the next Undo would change is locked."""
        return bool(self.undo_locks)

    @property
    def redo_locked(self) -> bool:
        """True when a section the next Redo would change is locked."""
        return bool(self.redo_locks)

    @property
    def undo_locks(self) -> frozenset[EditScope]:
        """The locked scopes the next Undo waits on."""
        return frozenset(s for s in self.undo_scopes if self._is_locked(s))

    @property
    def redo_locks(self) -> frozenset[EditScope]:
        """The locked scopes the next Redo waits on."""
        return frozenset(s for s in self.redo_scopes if self._is_locked(s))

    def _is_locked(self, scope: EditScope) -> bool:
        if self._scope_locked is not None:
            return self._scope_locked(scope)
        if scope == TIMELINE_SCOPE:
            return bool(self.session.timeline.locked)
        return False

    @property
    def undo_label(self) -> str | None:
        """Label of the command Undo would reverse, or None when it cannot."""
        return self._undo[-1].label if self.can_undo else None

    @property
    def redo_label(self) -> str | None:
        """Label of the command Redo would repeat, or None when it cannot."""
        return self._redo[-1].label if self.can_redo else None

    def undo(self) -> str | None:
        """Restore the state before the last command. Returns its label."""
        if not self.can_undo:
            return None
        entry = self._undo.pop()
        self._restore(entry.before, restores_browse=entry.restores_browse)
        self._redo.append(entry)
        return entry.label

    def redo(self) -> str | None:
        """Restore the state after the last undone command. Returns its label."""
        if not self.can_redo:
            return None
        entry = self._redo.pop()
        self._restore(entry.after, restores_browse=entry.restores_browse)
        self._undo.append(entry)
        return entry.label

    def _matches(self, snapshot: EditSnapshot) -> bool:
        """Compare in place. Menus read this every frame, so nothing is copied."""
        session = self.session
        layout = session.layout
        return (
            session.timeline.lanes == snapshot.lanes
            and session.timeline.bar_phase_offset == snapshot.bar_phase_offset
            and session.song_markers.markers == snapshot.song_markers
            and _text_layer_state(session.text.text_layers)
            == _text_layer_state(snapshot.text_layers)
            and tuple(session.layer_order) == snapshot.layer_order
            and _layout_state(layout)
            == snapshot.layout
            and len(session.layers) == len(snapshot.preset_lists)
            and all(
                layer.follow_stem == snapshot.follow_stem.get(slot)
                and layer.preset_list == snapshot.preset_lists.get(slot)
                and layer.preset_switching_trigger == snapshot.triggers.get(slot)
                and _placement_state(layer) == snapshot.placements.get(slot)
                and layer.in_split == snapshot.in_split.get(slot)
                for slot, layer in session.layers.items()
            )
        )

    def _capture(self) -> EditSnapshot:
        session = self.session
        layout = session.layout
        return EditSnapshot(
            lanes={slot: copy_lane(lane) for slot, lane in session.timeline.lanes.items()},
            follow_stem={
                slot: layer.follow_stem for slot, layer in session.layers.items()
            },
            stem_lanes={
                slot: row_lane(session, slot)
                for slot, layer in session.layers.items()
                if layer.follow_stem
            },
            bar_phase_offset=session.timeline.bar_phase_offset,
            song_markers=list(session.song_markers.markers),
            preset_lists={
                slot: list(layer.preset_list)
                for slot, layer in session.layers.items()
            },
            triggers={
                slot: layer.preset_switching_trigger
                for slot, layer in session.layers.items()
            },
            placements={
                slot: _placement_state(layer) for slot, layer in session.layers.items()
            },
            in_split={slot: layer.in_split for slot, layer in session.layers.items()},
            text_layers=tuple(session.text.text_layers),
            layer_order=tuple(session.layer_order),
            layout=_layout_state(layout),
            opacities={slot: layer.opacity_pct for slot, layer in session.layers.items()},
            switch_timing={
                slot: (
                    layer.preset_duration,
                    layer.soft_cut_duration,
                    layer.hard_cut_enabled,
                )
                for slot, layer in session.layers.items()
            },
            cut_fades=(
                bool(session.timeline.hard_cut_fades.enabled),
                bool(session.timeline.soft_cut_fades.enabled),
                bool(session.timeline.soft_cut_fades.crossfade),
            ),
            clip_selection=session.timeline.clip_selection,
            text_clip_selection=session.text.selected_text_clip,
            selected_marker=session.song_markers.selected_index,
            browse={
                slot: (layer.layer_preset, layer.browse_snapshot())
                for slot, layer in session.layers.items()
            },
        )

    def _restore(self, snapshot: EditSnapshot, *, restores_browse: bool = False) -> None:
        with keeping_focus_row(self.session):
            self._restore_state(snapshot, restores_browse=restores_browse)

    def _restore_state(self, snapshot: EditSnapshot, *, restores_browse: bool) -> None:
        session = self.session
        session.timeline.lanes = {
            slot: copy_lane(lane) for slot, lane in snapshot.lanes.items()
        }
        for slot, follows in snapshot.follow_stem.items():
            if slot in session.layers:
                session.layers[slot].follow_stem = follows
        session.timeline.bar_phase_offset = snapshot.bar_phase_offset
        session.timeline.clip_selection = snapshot.clip_selection
        self._restore_song_markers(snapshot)
        layout = session.layout
        (
            layout.mode,
            layout.pattern,
            layout.density,
            layout.feather_pct,
            layout.transition,
        ) = snapshot.layout
        for slot, opacity in snapshot.opacities.items():
            if slot in session.layers:
                session.layers[slot].opacity_pct = opacity
        for slot, placement in snapshot.placements.items():
            if slot in session.layers:
                layer = session.layers[slot]
                (
                    layer.placed,
                    layer.placement,
                    layer.edge_softness_pct,
                ) = placement
        for slot, in_split in snapshot.in_split.items():
            if slot in session.layers:
                session.layers[slot].in_split = in_split
        self._restore_text_layers(snapshot)
        retimed: set[str] = set()
        for slot, timing in snapshot.switch_timing.items():
            layer = session.layers.get(slot)
            if layer is None:
                continue
            if (
                layer.preset_duration,
                layer.soft_cut_duration,
                layer.hard_cut_enabled,
            ) != timing:
                (
                    layer.preset_duration,
                    layer.soft_cut_duration,
                    layer.hard_cut_enabled,
                ) = timing
                retimed.add(slot)
        (
            session.timeline.hard_cut_fades.enabled,
            session.timeline.soft_cut_fades.enabled,
            session.timeline.soft_cut_fades.crossfade,
        ) = snapshot.cut_fades
        for slot, preset_list in snapshot.preset_lists.items():
            layer = session.layers[slot]
            trigger = snapshot.triggers.get(slot, layer.preset_switching_trigger)
            if (
                layer.preset_list == preset_list
                and layer.preset_switching_trigger == trigger
            ):
                if slot in retimed and self._on_preset_list_change is not None:
                    # Same list and trigger: the live layer still needs its timing.
                    self._on_preset_list_change(slot)
                continue
            previous = layer.preset_switching_trigger
            layer.preset_list[:] = preset_list
            layer.preset_switching_trigger = trigger  # type: ignore[assignment]
            layer.preset_switching = preset_switching_mode_for_trigger(
                layer.preset_switching_trigger
            )
            if trigger != previous:
                if "off" in (trigger, previous):
                    layer.layer_preset, browse = snapshot.browse[slot]
                    layer.restore_browse(browse)
                if self._on_trigger_restored is not None:
                    self._on_trigger_restored(slot)
            elif self._on_preset_list_change is not None:
                self._on_preset_list_change(slot)
        if restores_browse:
            self._restore_browse(snapshot)

    def _restore_text_layers(self, snapshot: EditSnapshot) -> None:
        """Put back the text layers and their clips, and the order of every
        layer. A text layer keeps the name, switch, and lock it has now, or had
        when a step took it away."""
        texts = self.session.text
        live = {layer.id: layer for layer in texts.text_layers}
        restored: list[TextLayerConfig] = []
        for layer in snapshot.text_layers:
            removed = self._removed_text_layers.pop(layer.id, layer)
            restored.append(
                replace(live.pop(layer.id, removed), clips=layer.clips)
            )
        self._removed_text_layers.update(live)
        texts.text_layers = restored
        if self.session.layer_order != list(snapshot.layer_order):
            self.session.layer_order = list(snapshot.layer_order)
            if self._on_layer_order_restored is not None:
                self._on_layer_order_restored()
        texts.selected_text_clip = snapshot.text_clip_selection

    def _restore_song_markers(self, snapshot: EditSnapshot) -> None:
        markers = self.session.song_markers
        if markers.markers == snapshot.song_markers:
            return
        markers.markers = list(snapshot.song_markers)
        markers.selected_index = snapshot.selected_marker
        markers.selected_flash_start_ms = None
        if self._on_song_markers_restored is not None:
            self._on_song_markers_restored()

    def _restore_browse(self, snapshot: EditSnapshot) -> None:
        for slot, (layer_preset, browse) in snapshot.browse.items():
            layer = self.session.layers.get(slot)
            if layer is None:
                continue
            if layer.layer_preset == layer_preset and layer.browse_snapshot() == browse:
                continue
            layer.layer_preset = layer_preset
            layer.restore_browse(browse)
            if self._on_browse_restored is not None:
                self._on_browse_restored(slot)


def _browse_scopes(
    before: EditSnapshot, after: EditSnapshot
) -> frozenset[EditScope]:
    """Layers whose own preset or browse folder changed."""
    return frozenset(
        preset_list_scope(slot)
        for slot, browse in after.browse.items()
        if browse != before.browse.get(slot)
    )


def _moved_keys(before: list[str], after: list[str]) -> set[str]:
    """Which of the same layers, or the Post-FX line, moved between two orders:
    the one whose move explains it, both of two that swapped, or else every one
    now elsewhere."""
    alone = {
        key
        for key in before
        if [other for other in before if other != key]
        == [other for other in after if other != key]
    }
    return alone or {old for old, new in zip(before, after, strict=True) if old != new}


def _order_scopes(
    before: EditSnapshot, after: EditSnapshot, scope: EditScope
) -> set[EditScope]:
    """Each layer the edit moved, into or out of the split screen included, and
    the Post-FX line if it did. *scope*, which the edit was begun with, settles
    which of two that swapped moved. Turning split screen on or off, and moving
    it, takes its visualizers along, whatever their locks."""
    if scope == SPLIT_SCREEN_SCOPE:
        return {scope}
    if before.layout[0] != after.layout[0]:
        return set()
    joined = {
        layer_order_scope(slot)
        for slot, in_split in after.in_split.items()
        if in_split != before.in_split.get(slot, in_split)
    }
    old = [key for key in before.layer_order if key in after.layer_order]
    new = [key for key in after.layer_order if key in before.layer_order]
    if old == new:
        return joined
    moved = {layer_order_scope(key) for key in _moved_keys(old, new)}
    if len(scope) == 2 and scope[0] == "placement":
        # Placing a visualizer takes it out of the split screen, or puts it back.
        scope = layer_order_scope(scope[1])
    return joined | ({scope} if scope in moved else moved)


def _text_scopes(before: EditSnapshot, after: EditSnapshot) -> set[EditScope]:
    """Each text layer the edit added, removed, or changed the clips of, and the
    timeline when it changed those of one that was there before and after."""
    old = {layer.id: layer for layer in before.text_layers}
    new = {layer.id: layer for layer in after.text_layers}
    scopes: set[EditScope] = set()
    changed = old.keys() ^ new.keys()
    for layer_id in old.keys() & new.keys():
        if old[layer_id].clips != new[layer_id].clips:
            scopes.add(TIMELINE_SCOPE)
            changed.add(layer_id)
    return scopes | {text_layer_scope(layer_id) for layer_id in changed}


def _changed_scopes(
    before: EditSnapshot, after: EditSnapshot, scope: EditScope
) -> frozenset[EditScope]:
    scopes: set[EditScope] = set()
    if (
        before.lanes != after.lanes
        or before.follow_stem != after.follow_stem
        or before.bar_phase_offset != after.bar_phase_offset
        or before.song_markers != after.song_markers
        or before.cut_fades != after.cut_fades
    ):
        scopes.add(TIMELINE_SCOPE)
    for slot in after.follow_stem:
        if before.lanes.get(slot) != after.lanes.get(slot):
            scopes.add(clips_scope(slot))
    for slot, preset_list in after.preset_lists.items():
        if preset_list != before.preset_lists.get(slot) or after.triggers.get(
            slot
        ) != before.triggers.get(slot):
            scopes.add(preset_list_scope(slot))
    for slot, placement in after.placements.items():
        if placement != before.placements.get(slot):
            scopes.add(placement_scope(slot))
    return frozenset(
        scopes | _text_scopes(before, after) | _order_scopes(before, after, scope)
    )
