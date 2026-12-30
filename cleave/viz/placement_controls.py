"""Move and resize the selected item's box from the preview.

The gesture works on a :class:`PlacementTarget`, not on a layer, so anything
else with a box can plug in. ``shell_placement.py`` draws the handles and turns
the pointer into shares of the frame.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass, replace
from typing import Protocol

from cleave.config import TextCardConfig, TextLayerConfig
from cleave.layer_order import text_layer_id_of, text_layer_key
from cleave.placement import (
    ANY_SIZE,
    CARD_HANDLES,
    FULL_FRAME,
    HANDLES,
    CardPlacement,
    Handle,
    Placement,
    PlacementSpot,
    SnapLines,
    SnappedBox,
    card_at_spot,
    card_box,
    card_in_box,
    card_moved_to,
    hold_card,
    move_box,
    placement_at_spot,
    resize_box,
    resize_card,
    scale_card,
    snap_lines,
)
from cleave.text_layers import TextClip, TextClips, text_clip_at
from cleave.viz.card_placement import config_box_at_rest, config_size
from cleave.viz.clip_presets import row_lock_reason, text_clips_lock_reason
from cleave.viz.clip_selection import ClipKey
from cleave.viz.edit_history import (
    TIMELINE_SCOPE,
    EditHistory,
    EditScope,
    EditSnapshot,
    placement_scope,
)
from cleave.viz.layer_placement import placement_at
from cleave.viz.navigator import layer_slot_of, text_key_of
from cleave.viz.session import TuningSession
from cleave.viz.text_items import (
    blank_text_clip,
    current_text_clip,
    find_text_layer,
    swap_text_clips,
    text_clip_group,
    text_layer_card_config,
    text_layer_drawn,
    text_layer_or_blank,
)
from cleave.viz.text_layer_controls import text_clip_placement_key
from cleave.viz.timeline_clip_edits import show_text_clip

# One arrow key press moves the box by this share of the frame.
NUDGE_STEP = 0.001
NUDGE_STEP_LARGE = 0.01


# One card's fields, or those of each of several clips that move together.
PlacementState = Placement | CardPlacement | tuple[CardPlacement, ...]


class PlacementTarget(Protocol):
    """An item whose box can be dragged on the preview.

    ``state`` is what a drag changes and Esc puts back: the box itself for a
    layer, and the fields the box follows from for a card.
    """

    @property
    def key(self) -> tuple[Hashable, ...]:
        """Names the item. Its undo steps merge under this and what changed."""
        ...

    @property
    def noun(self) -> str:
        """What the item is called in an undo label."""
        ...

    @property
    def scope(self) -> EditScope: ...

    @property
    def locked(self) -> bool: ...

    @property
    def lock_reason(self) -> str | None:
        """What to unlock to move it. None when no lock holds it."""
        ...

    @property
    def row_key(self) -> str:
        """The layer or text it is, as ``strip_rows`` keys them."""
        ...

    def show(self) -> None:
        """Keep it the item with the box while it is changed."""
        ...

    @property
    def handles(self) -> tuple[Handle, ...]:
        """The handles it has. Any other edge moves it."""
        ...

    def box(self) -> Placement: ...

    @property
    def can_fill_frame(self) -> bool:
        """True when its size is free, so it can be made to fill the frame."""
        ...

    def at_spot(self, spot: PlacementSpot) -> PlacementState:
        """Its state moved to one of the nine spots, at its own size."""
        ...

    def spot_box(self, spot: PlacementSpot) -> Placement:
        """The box it would have at *spot*."""
        ...

    @property
    def state(self) -> PlacementState: ...

    def set_state(self, state: PlacementState) -> None: ...

    def moved(
        self, start: PlacementState, box: Placement, dx: float, dy: float, snap: SnapLines | None
    ) -> tuple[PlacementState, SnappedBox]:
        """*start*, whose box is *box*, moved by a share of the frame."""
        ...

    def resized(
        self,
        start: PlacementState,
        box: Placement,
        handle: Handle,
        dx: float,
        dy: float,
        *,
        frame_aspect: float,
        snap: SnapLines | None,
    ) -> tuple[PlacementState, SnappedBox]:
        """*start* with *handle* dragged, by this item's own rule."""
        ...


@dataclass(frozen=True)
class LayerPlacementTarget:
    """A placed layer. Corners keep its shape and sides stretch it."""

    session: TuningSession
    slot: str
    scope_locked: Callable[[EditScope], bool]

    @property
    def key(self) -> tuple[str, str]:
        return ("placement", self.slot)

    @property
    def noun(self) -> str:
        return "visualizer"

    @property
    def row_key(self) -> str:
        return self.slot

    @property
    def scope(self) -> EditScope:
        return placement_scope(self.slot)

    @property
    def locked(self) -> bool:
        return self.scope_locked(self.scope)

    @property
    def lock_reason(self) -> str | None:
        return row_lock_reason(self.session, self.slot, "move it")

    def show(self) -> None:
        """Its page is open, so it is."""

    @property
    def handles(self) -> tuple[Handle, ...]:
        return HANDLES

    def box(self) -> Placement:
        return self.state

    @property
    def can_fill_frame(self) -> bool:
        return True

    def at_spot(self, spot: PlacementSpot) -> Placement:
        return placement_at_spot(self.state, spot)

    def spot_box(self, spot: PlacementSpot) -> Placement:
        return self.at_spot(spot)

    @property
    def state(self) -> Placement:
        return self.session.layers[self.slot].placement

    def set_state(self, state: Placement) -> None:
        self.session.layers[self.slot].placement = state

    def moved(
        self, start: Placement, box: Placement, dx: float, dy: float, snap: SnapLines | None
    ) -> tuple[Placement, SnappedBox]:
        placed = move_box(start, dx, dy, snap)
        return placed.box, placed

    def resized(
        self,
        start: Placement,
        box: Placement,
        handle: Handle,
        dx: float,
        dy: float,
        *,
        frame_aspect: float,
        snap: SnapLines | None,
    ) -> tuple[Placement, SnappedBox]:
        placed = resize_box(start, handle, dx, dy, frame_aspect=frame_aspect, snap=snap)
        return placed.box, placed


@dataclass(frozen=True)
class TextLayerPlacementTarget:
    """The clip of a text layer that starts at *start*, at rest. Corners scale
    it and sides set its wrap width.

    Its height, and its width while it does not wrap, come from its words.
    """

    session: TuningSession
    layer_id: str
    start: float
    duration_sec: float

    def _clip(self) -> TextClip:
        """The clip as it is now, or a blank one once it is gone."""
        clips = self._text_layer().clips
        return next(
            (clip for clip in clips if clip.start == self.start), blank_text_clip()
        )

    def _text_layer(self) -> TextLayerConfig:
        return text_layer_or_blank(self.session.text, self.layer_id)

    @property
    def noun(self) -> str:
        return "text"

    @property
    def row_key(self) -> str:
        return text_layer_key(self.layer_id)

    @property
    def state(self) -> CardPlacement:
        return self._clip().look.placement

    def set_state(self, state: CardPlacement) -> None:
        swap_text_clips(self.session.text, self.placed_at(state))

    def placed_at(self, state: CardPlacement) -> dict[ClipKey, TextClip]:
        """The clip in *state*, by its key. Empty once it is gone."""
        clip = self._clip()
        if clip.start != self.start:
            return {}
        return {self.clip_key: replace(clip, look=replace(clip.look, placement=state))}

    @property
    def clip_key(self) -> ClipKey:
        """The clip by row and start, as the selection names it."""
        return (self.row_key, self.start)

    def _config(self) -> TextCardConfig:
        """How the clip draws now, to measure it."""
        return text_layer_card_config(
            self._text_layer(), self._clip(), self.duration_sec
        )

    @property
    def key(self) -> tuple[Hashable, ...]:
        return text_clip_placement_key(frozenset((self.clip_key,)))

    @property
    def scope(self) -> EditScope:
        return TIMELINE_SCOPE

    @property
    def locked(self) -> bool:
        return self.lock_reason is not None

    @property
    def lock_reason(self) -> str | None:
        return text_clips_lock_reason(self.session, (self.row_key,))

    def show(self) -> None:
        show_text_clip(self.session, self.row_key, self.start)

    @property
    def handles(self) -> tuple[Handle, ...]:
        return CARD_HANDLES

    def box(self) -> Placement:
        return config_box_at_rest(self.session, self._config())

    @property
    def can_fill_frame(self) -> bool:
        return False

    def box_of(self, state: CardPlacement) -> Placement:
        return card_box(state, *config_size(self.session, self._config(), state))

    def at_spot(self, spot: PlacementSpot) -> CardPlacement:
        """Anchored there too, moved back if its centre would leave the frame."""
        placed = card_at_spot(self.state, spot)
        return card_in_box(placed, self.box_of(placed))

    def spot_box(self, spot: PlacementSpot) -> Placement:
        return self.box_of(self.at_spot(spot))

    def moved(
        self,
        start: CardPlacement,
        box: Placement,
        dx: float,
        dy: float,
        snap: SnapLines | None,
    ) -> tuple[CardPlacement, SnappedBox]:
        placed = move_box(box, dx, dy, snap, ANY_SIZE)
        return card_moved_to(start, placed.box), placed

    def resized(
        self,
        start: CardPlacement,
        box: Placement,
        handle: Handle,
        dx: float,
        dy: float,
        *,
        frame_aspect: float,
        snap: SnapLines | None,
    ) -> tuple[CardPlacement, SnappedBox]:
        resized, placed = resize_card(
            start, box, handle, dx, dy, frame_aspect=frame_aspect, snap=snap
        )
        if resized == start:
            return start, placed
        return self._held(resized, box, handle), placed

    def scaled(
        self, start: CardPlacement, handle: Handle, factor: float
    ) -> CardPlacement:
        """*start* scaled by *factor*, as dragging the corner *handle* does."""
        return self._held(scale_card(start, factor), self.box_of(start), handle)

    def _held(
        self, resized: CardPlacement, box: Placement, handle: Handle
    ) -> CardPlacement:
        """*resized* with what is opposite *handle* where *box* had it."""
        size = config_size(self.session, self._config(), resized)
        held = hold_card(resized, box, handle, *size)
        return card_moved_to(held, card_box(held, *size))


@dataclass(frozen=True)
class TextGroupPlacementTarget:
    """Several selected clips, moved and resized together by the box of *lead*,
    the one on show. The state is the place of each, the lead's first."""

    lead: TextLayerPlacementTarget
    others: tuple[TextLayerPlacementTarget, ...]

    @property
    def _all(self) -> tuple[TextLayerPlacementTarget, ...]:
        return (self.lead, *self.others)

    @property
    def clip_keys(self) -> frozenset[ClipKey]:
        return frozenset(target.clip_key for target in self._all)

    @property
    def key(self) -> tuple[Hashable, ...]:
        return text_clip_placement_key(self.clip_keys)

    @property
    def noun(self) -> str:
        return self.lead.noun

    @property
    def scope(self) -> EditScope:
        return self.lead.scope

    @property
    def locked(self) -> bool:
        return self.lock_reason is not None

    @property
    def lock_reason(self) -> str | None:
        return text_clips_lock_reason(
            self.lead.session, {target.row_key for target in self._all}
        )

    @property
    def row_key(self) -> str:
        return self.lead.row_key

    def show(self) -> None:
        self.lead.show()

    @property
    def handles(self) -> tuple[Handle, ...]:
        return self.lead.handles

    def box(self) -> Placement:
        return self.lead.box()

    @property
    def can_fill_frame(self) -> bool:
        return self.lead.can_fill_frame

    def at_spot(self, spot: PlacementSpot) -> tuple[CardPlacement, ...]:
        return tuple(target.at_spot(spot) for target in self._all)

    def spot_box(self, spot: PlacementSpot) -> Placement:
        return self.lead.spot_box(spot)

    @property
    def state(self) -> tuple[CardPlacement, ...]:
        return tuple(target.state for target in self._all)

    def set_state(self, state: tuple[CardPlacement, ...]) -> None:
        changed: dict[ClipKey, TextClip] = {}
        for target, placement in zip(self._all, state, strict=True):
            changed.update(target.placed_at(placement))
        swap_text_clips(self.lead.session.text, changed)

    def moved(
        self,
        start: tuple[CardPlacement, ...],
        box: Placement,
        dx: float,
        dy: float,
        snap: SnapLines | None,
    ) -> tuple[tuple[CardPlacement, ...], SnappedBox]:
        """Each clip by as far as the lead went, once snapped and held on the
        frame."""
        lead, placed = self.lead.moved(start[0], box, dx, dy, snap)
        dx, dy = placed.box.x - box.x, placed.box.y - box.y
        others = (
            target.moved(began, target.box_of(began), dx, dy, None)[0]
            for target, began in zip(self.others, start[1:], strict=True)
        )
        return (lead, *others), placed

    def resized(
        self,
        start: tuple[CardPlacement, ...],
        box: Placement,
        handle: Handle,
        dx: float,
        dy: float,
        *,
        frame_aspect: float,
        snap: SnapLines | None,
    ) -> tuple[tuple[CardPlacement, ...], SnappedBox]:
        """A corner scales each clip by the lead's factor. A side moves by the
        same distance on each."""
        lead, placed = self.lead.resized(
            start[0], box, handle, dx, dy, frame_aspect=frame_aspect, snap=snap
        )
        if lead == start[0]:
            return start, placed
        if handle.corner:
            factor = lead.scale / start[0].scale
            others = (
                target.scaled(began, handle, factor)
                for target, began in zip(self.others, start[1:], strict=True)
            )
        else:
            wider = handle.x * (placed.box.width - box.width)
            others = (
                target.resized(
                    began,
                    target.box_of(began),
                    handle,
                    wider,
                    0.0,
                    frame_aspect=frame_aspect,
                    snap=None,
                )[0]
                for target, began in zip(self.others, start[1:], strict=True)
            )
        return (lead, *others), placed


@dataclass
class _Drag:
    target: PlacementTarget
    # None moves the box.
    handle: Handle | None
    start: PlacementState
    start_box: Placement
    # The state this drag's own undo step began from. None before the box
    # first changes, and while the drag is part of a recorded take's step.
    step: EditSnapshot | None = None
    guides: SnappedBox | None = None


def _neighbours(clips: Iterable[TextClip], start: float) -> TextClips:
    """The last of *clips* before *start*, and the first after it."""
    clips = tuple(clips)
    before = [clip for clip in clips if clip.start < start]
    after = [clip for clip in clips if clip.start > start]
    return (*before[-1:], *after[:1])


class PlacementControls:
    """The box shown on the preview, and the drag or nudge that changes it."""

    def __init__(
        self,
        session: TuningSession,
        history: EditHistory,
        *,
        selected_id: Callable[[], str],
        now: Callable[[], float],
        duration_sec: float,
        scope_locked: Callable[[EditScope], bool],
        paused: Callable[[], bool] = lambda: True,
    ) -> None:
        self._session = session
        self._history = history
        self._selected_id = selected_id
        self._now = now
        self._duration_sec = duration_sec
        self._scope_locked = scope_locked
        self._paused = paused
        self._drag: _Drag | None = None
        # A held press on the placement grid, which moves the box as it goes.
        self._pick: _Drag | None = None

    def target(self) -> PlacementTarget | None:
        """The selected layer while it is drawn in a box, from any of its pages,
        or the clip a selected text layer's pages show, while the layer is on.

        None in preset curation, and for a layer while the preset browser
        auditions one, when every preset shows full frame.
        """
        text_layer = self._selected_text_layer()
        if text_layer is not None:
            return self._text_target(text_layer)
        slot = layer_slot_of(self._selected_id())
        if slot is None or slot not in self._session.layers:
            return None
        if placement_at(self._session, slot, self._now()) is None:
            return None
        return LayerPlacementTarget(self._session, slot, self._scope_locked)

    def _selected_text_layer(self) -> TextLayerConfig | None:
        """The text layer whose page is open, while it is drawn."""
        layer_id = text_layer_id_of(text_key_of(self._selected_id()))
        if layer_id is None:
            return None
        text_layer = find_text_layer(self._session.text, layer_id)
        if text_layer is None or not text_layer_drawn(self._session, text_layer):
            return None
        return text_layer

    def _text_target(self, text_layer: TextLayerConfig) -> PlacementTarget | None:
        group = text_clip_group(
            self._session, text_layer, self._now(), self._duration_sec
        )
        if group is None:
            return None

        def target(layer: TextLayerConfig, clip: TextClip) -> TextLayerPlacementTarget:
            return TextLayerPlacementTarget(
                self._session, layer.id, clip.start, self._duration_sec
            )

        lead = target(text_layer, group.lead)
        others = tuple(
            other
            for other in (target(layer, clip) for layer, clip in group.clips)
            if other.clip_key != lead.clip_key
        )
        return TextGroupPlacementTarget(lead, others) if others else lead

    def shown_target(self) -> PlacementTarget | None:
        """``target``, or None while the song plays through another clip of its
        layer: the box would sit where that text is not."""
        target = self.target()
        text_layer = self._selected_text_layer()
        if text_layer is None or self._paused() or self.dragging:
            return target
        if self._session.hold_text:
            return target
        playing = text_clip_at(text_layer.clips, self._now())
        shown = current_text_clip(self._session, text_layer, self._now())
        return target if playing is None or playing == shown else None

    def held_text_layer(self) -> str | None:
        """The id of the text layer to keep on screen at rest because its page
        is open.

        While the song plays through one of its clips it is let go, so its
        animation can be watched, unless it is being dragged.
        """
        text_layer = self._selected_text_layer()
        if text_layer is None:
            return None
        if self._paused() or self.dragging:
            return text_layer.id
        playing = text_clip_at(text_layer.clips, self._now()) is not None
        return None if playing else text_layer.id

    @property
    def dragging(self) -> bool:
        """True from the press on the box to its release."""
        return self._drag is not None

    @property
    def drag_handle(self) -> Handle | None:
        """The handle being dragged. None while the box moves or rests."""
        return None if self._drag is None else self._drag.handle

    @property
    def guides(self) -> SnappedBox | None:
        """The lines the dragged box sits on, or None."""
        return None if self._drag is None else self._drag.guides

    def begin_drag(self, handle: Handle | None) -> bool:
        """Take hold of the box, by *handle* or to move it. False when it cannot
        change, saying what to unlock when a lock is why."""
        self.end_drag()
        target = self.shown_target()
        if target is None or self._refused(target):
            return False
        target.show()
        self._drag = _Drag(target, handle, target.state, target.box())
        return True

    def _refused(self, target: PlacementTarget) -> bool:
        """Whether *target* is locked. Says so."""
        if not target.locked:
            return False
        if target.lock_reason is not None:
            self._history.report_refused(target.lock_reason)
        return True

    def drag_by(
        self,
        dx: float,
        dy: float,
        *,
        frame_aspect: float,
        near: tuple[float, float] | None,
    ) -> None:
        """Put the box where a drag of this share of the frame takes it.

        *near* is how close an edge has to be to catch on a line, across and
        down. None places freely. Every call starts from the box the drag
        began with, so snapping and clamping never add up.
        """
        drag = self._live_drag()
        if drag is None:
            return
        snap = None
        if near is not None:
            snap = snap_lines(self._other_boxes(drag.target), *near)
        if drag.handle is None:
            state, drag.guides = drag.target.moved(
                drag.start, drag.start_box, dx, dy, snap
            )
        else:
            state, drag.guides = drag.target.resized(
                drag.start,
                drag.start_box,
                drag.handle,
                dx,
                dy,
                frame_aspect=frame_aspect,
                snap=snap,
            )
        self._write(drag, state)

    def end_drag(self) -> None:
        """Keep the box where it is, as one undo step."""
        drag, self._drag = self._drag, None
        self._keep(drag)

    def cancel_drag(self) -> None:
        """Put the box back where the drag began."""
        drag = self._live_drag()
        if drag is None:
            return
        self._drag = None
        drag.target.set_state(drag.start)
        if self._owns_step(drag):
            # Nothing is recorded, since the box is back. Any other change
            # made while the drag was held keeps its undo step.
            self._history.commit()

    def nudge(self, dx: float, dy: float) -> bool:
        """Move the box by a share of the frame. False when none is shown.

        A run of nudges undoes as one step, joined with the Placement page's
        own. A locked box stays put, and so does one being dragged.
        """
        target = self.shown_target()
        if target is None:
            return False
        if self.dragging or self._refused(target):
            return True
        target.show()
        state, _placed = target.moved(target.state, target.box(), dx, dy, None)
        if self._history.pending:
            # A recorded take is running: the move joins its step.
            target.set_state(state)
            return True
        with self._history.recording(
            f"Move {target.noun}",
            merge_key=(*target.key, "position"),
            scope=target.scope,
        ):
            target.set_state(state)
        return True

    def pick_spot(self, spot: PlacementSpot | None) -> None:
        """Move the box to *spot*, or fill the frame with None.

        Every pick up to ``end_pick`` is one undo step. A locked box stays put.
        """
        if self._pick is not None and not self._is_live(self._pick):
            self.end_pick()
        if self._pick is None:
            target = self.target()
            if target is None or target.locked or self.dragging:
                return
            target.show()
            self._pick = _Drag(target, None, target.state, target.box())
        target = self._pick.target
        if spot is not None:
            self._write(self._pick, target.at_spot(spot))
        elif target.can_fill_frame:
            self._write(self._pick, FULL_FRAME)

    def end_pick(self) -> None:
        """Keep the box where the grid put it, as one undo step."""
        pick, self._pick = self._pick, None
        self._keep(pick)

    def _keep(self, drag: _Drag | None) -> None:
        if drag is not None and self._owns_step(drag):
            self._history.commit()

    def _write(self, drag: _Drag, state: PlacementState) -> None:
        if state == drag.target.state:
            return
        if drag.step is None and not self._history.pending:
            verb = "Move" if drag.handle is None else "Resize"
            drag.step = self._history.begin(
                f"{verb} {drag.target.noun}", scope=drag.target.scope
            )
        drag.target.set_state(state)

    def _owns_step(self, drag: _Drag) -> bool:
        return drag.step is not None and self._history.holds(drag.step)

    def _live_drag(self) -> _Drag | None:
        """The drag, unless its box is no longer the one shown or can no longer
        change, or another edit began and so recorded it. It ends there."""
        drag = self._drag
        if drag is None:
            return None
        if not self._is_live(drag):
            self.end_drag()
            return None
        return drag

    def _is_live(self, drag: _Drag) -> bool:
        target = self.target()
        return (
            target is not None
            and target.key == drag.target.key
            and not target.locked
            and (drag.step is None or self._owns_step(drag))
        )

    def _other_boxes(self, target: PlacementTarget) -> tuple[Placement, ...]:
        """Every other box on the frame, for a drag to line up with.

        Text counts while it is off screen too, so two layers can match, and
        so can a clip and the ones before and after it on its own layer. Clips
        that move with the box do not count.
        """
        now = self._now()
        lead = target.lead if isinstance(target, TextGroupPlacementTarget) else target
        moving: frozenset[ClipKey] = frozenset()
        if isinstance(target, TextGroupPlacementTarget):
            moving = target.clip_keys
        items = tuple(
            config_box_at_rest(
                self._session,
                text_layer_card_config(text_layer, clip, self._duration_sec),
            )
            for text_layer in self._session.text.text_layers
            if text_layer_drawn(self._session, text_layer)
            for clip in (
                _neighbours(
                    (
                        clip
                        for clip in text_layer.clips
                        if (text_layer_key(text_layer.id), clip.start) not in moving
                    ),
                    lead.start,
                )
                if isinstance(lead, TextLayerPlacementTarget)
                and text_layer.id == lead.layer_id
                else (current_text_clip(self._session, text_layer, now),)
            )
            if clip is not None
            and (text_layer_key(text_layer.id), clip.start) not in moving
        )
        boxes = (
            placement_at(self._session, slot, now)
            for slot in self._session.layer_z_order
            if ("placement", slot) != target.key
        )
        return items + tuple(box for box in boxes if box is not None)
