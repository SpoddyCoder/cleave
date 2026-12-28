"""Move and resize the selected item's box from the preview.

The gesture works on a :class:`PlacementTarget`, not on a layer, so anything
else with a box can plug in. ``shell_placement.py`` draws the handles and turns
the pointer into shares of the frame.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Protocol

from cleave.config import RenderOverlayCardConfig, RenderTextLayerConfig
from cleave.config_schema.render.overlays import OverlayCardName
from cleave.placement import (
    ANY_SIZE,
    CARD_HANDLES,
    HANDLES,
    CardPlacement,
    FULL_FRAME,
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
    snap_lines,
)
from cleave.text_layers import TextClip, text_clip_at
from cleave.viz.card_look_controls import card_placement_key
from cleave.viz.card_placement import config_box_at_rest, config_size
from cleave.viz.edit_history import (
    OVERLAY_SCOPE,
    EditHistory,
    EditScope,
    EditSnapshot,
    placement_scope,
)
from cleave.viz.layer_placement import placement_at
from cleave.viz.navigator import layer_slot_of, overlay_item_of
from cleave.viz.overlay_cards import build_live_overlay_config, card_in_window
from cleave.viz.overlay_items import (
    current_text_clip,
    item_card_config,
    item_drawn,
    overlay_item_keys,
    swap_text_layer,
    text_layer_card_config,
    text_layer_id_of,
    text_layer_key,
    text_layer_or_blank,
)
from cleave.viz.session import TuningSession

# One arrow key press moves the box by this share of the frame.
NUDGE_STEP = 0.001
NUDGE_STEP_LARGE = 0.01


PlacementState = Placement | CardPlacement


class PlacementTarget(Protocol):
    """An item whose box can be dragged on the preview.

    ``state`` is what a drag changes and Esc puts back: the box itself for a
    layer, and the fields the box follows from for a card.
    """

    @property
    def key(self) -> tuple[str, str]:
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
    def handles(self) -> tuple[Handle, ...]:
        """The handles it has. Any other edge moves it."""
        ...

    def box(self) -> Placement: ...

    @property
    def can_fill_frame(self) -> bool:
        """True when its size is free, so it can be made to fill the frame."""
        ...

    def box_of(self, state: PlacementState) -> Placement:
        """The box it would have in *state*."""
        ...

    def at_spot(self, spot: PlacementSpot) -> PlacementState:
        """Its state moved to one of the nine spots, at its own size."""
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
        return "layer"

    @property
    def scope(self) -> EditScope:
        return placement_scope(self.slot)

    @property
    def locked(self) -> bool:
        return self.scope_locked(self.scope)

    @property
    def handles(self) -> tuple[Handle, ...]:
        return HANDLES

    def box(self) -> Placement:
        return self.state

    @property
    def can_fill_frame(self) -> bool:
        return True

    def box_of(self, state: Placement) -> Placement:
        return state

    def at_spot(self, spot: PlacementSpot) -> Placement:
        return placement_at_spot(self.state, spot)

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


class _AnchoredTarget(ABC):
    """An overlay item at rest. Corners scale it and sides set its wrap width.

    Its height, and its width while it does not wrap, come from its text.
    """

    session: TuningSession
    scope_locked: Callable[[EditScope], bool]

    @property
    @abstractmethod
    def item_key(self) -> str: ...

    @property
    @abstractmethod
    def noun(self) -> str: ...

    @property
    @abstractmethod
    def state(self) -> CardPlacement: ...

    @abstractmethod
    def set_state(self, state: CardPlacement) -> None: ...

    @abstractmethod
    def _config(self) -> RenderOverlayCardConfig:
        """How the item draws now, to measure it."""

    @property
    def key(self) -> tuple[str, str]:
        return card_placement_key(self.item_key)

    @property
    def scope(self) -> EditScope:
        return OVERLAY_SCOPE

    @property
    def locked(self) -> bool:
        return self.scope_locked(self.scope)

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
        size = config_size(self.session, self._config(), resized)
        held = hold_card(resized, box, handle, *size)
        return card_moved_to(held, card_box(held, *size)), placed


@dataclass(frozen=True)
class CardPlacementTarget(_AnchoredTarget):
    """The opening or closing card."""

    session: TuningSession
    card: OverlayCardName
    scope_locked: Callable[[EditScope], bool]

    @property
    def item_key(self) -> str:
        return self.card

    @property
    def noun(self) -> str:
        return "card"

    @property
    def state(self) -> CardPlacement:
        return getattr(self.session.overlays, self.card).placement

    def set_state(self, state: CardPlacement) -> None:
        getattr(self.session.overlays, self.card).placement = state

    def _config(self) -> RenderOverlayCardConfig:
        return build_live_overlay_config(getattr(self.session.overlays, self.card))


@dataclass(frozen=True)
class TextLayerPlacementTarget(_AnchoredTarget):
    """A text layer, measured by *clip*, the one on show when it was taken hold of.

    The text layer's anchor is what moves, so its other clips keep their edge or
    centre in line with this one.
    """

    session: TuningSession
    layer_id: str
    clip: TextClip
    duration_sec: float
    scope_locked: Callable[[EditScope], bool]

    def _text_layer(self) -> RenderTextLayerConfig:
        return text_layer_or_blank(self.session.overlays, self.layer_id)

    @property
    def item_key(self) -> str:
        return text_layer_key(self.layer_id)

    @property
    def noun(self) -> str:
        return "text layer"

    @property
    def state(self) -> CardPlacement:
        return self._text_layer().placement

    def set_state(self, state: CardPlacement) -> None:
        swap_text_layer(
            self.session.overlays, replace(self._text_layer(), placement=state)
        )

    def _config(self) -> RenderOverlayCardConfig:
        return text_layer_card_config(self._text_layer(), self.clip, self.duration_sec)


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
    ) -> None:
        self._session = session
        self._history = history
        self._selected_id = selected_id
        self._now = now
        self._duration_sec = duration_sec
        self._scope_locked = scope_locked
        self._drag: _Drag | None = None
        # A held press on the placement grid, which moves the box as it goes.
        self._pick: _Drag | None = None

    def target(self) -> PlacementTarget | None:
        """The selected layer while it is drawn in a box, from any of its pages,
        or the selected card or text layer while it is on.

        None in preset curation, and for a layer while the preset browser
        auditions one, when every preset shows full frame.
        """
        item = overlay_item_of(self._selected_id())
        if item is not None:
            return self._overlay_target(item)
        slot = layer_slot_of(self._selected_id())
        if slot is None or slot not in self._session.layers:
            return None
        if placement_at(self._session, slot, self._now()) is None:
            return None
        return LayerPlacementTarget(self._session, slot, self._scope_locked)

    def _overlay_target(self, item: str) -> PlacementTarget | None:
        """A card, or a text layer with words to show, while it is on."""
        if not item_drawn(self._session, item):
            return None
        layer_id = text_layer_id_of(item)
        if layer_id is None:
            return CardPlacementTarget(self._session, item, self._scope_locked)
        overlays = self._session.overlays
        text_layer = text_layer_or_blank(overlays, layer_id)
        clip = current_text_clip(overlays, text_layer, self._now())
        if clip is None:
            return None
        return TextLayerPlacementTarget(
            self._session, layer_id, clip, self._duration_sec, self._scope_locked
        )

    def held_item(self, *, paused: bool) -> str | None:
        """The overlay item to keep on screen at rest because its page is open.

        While the song plays through the item's own time it is let go, so its
        animation can be watched, unless it is being dragged.
        """
        item = overlay_item_of(self._selected_id())
        if item is None or not item_drawn(self._session, item):
            return None
        if paused or self.dragging:
            return item
        now = self._now()
        layer_id = text_layer_id_of(item)
        if layer_id is None:
            cfg = build_live_overlay_config(getattr(self._session.overlays, item))
            playing = card_in_window(now, cfg, self._duration_sec)
        else:
            text_layer = text_layer_or_blank(self._session.overlays, layer_id)
            playing = text_clip_at(text_layer.clips, now) is not None
        return None if playing else item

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
        """Take hold of the box, by *handle* or to move it. False when it cannot change."""
        self.end_drag()
        target = self.target()
        if target is None or target.locked:
            return False
        self._drag = _Drag(target, handle, target.state, target.box())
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
        target = self.target()
        if target is None:
            return False
        if target.locked or self.dragging:
            return True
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

        Cards and text count while they are off screen too, so two can match.
        """
        now = self._now()
        items = tuple(
            config_box_at_rest(self._session, cfg)
            for item in overlay_item_keys(self._session.overlays)
            if item_drawn(self._session, item)
            and card_placement_key(item) != target.key
            and (
                cfg := item_card_config(self._session, item, now, self._duration_sec)
            )
            is not None
        )
        boxes = (
            placement_at(self._session, slot, now)
            for slot in self._session.layer_z_order
            if ("placement", slot) != target.key
        )
        return items + tuple(box for box in boxes if box is not None)
