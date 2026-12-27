"""Move and resize the selected item's box from the preview.

The gesture works on a :class:`PlacementTarget`, not on a layer, so anything
else with a box can plug in. ``shell_placement.py`` draws the handles and turns
the pointer into shares of the frame.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from cleave.placement import Handle, Placement, SnappedBox, move_box, resize_box, snap_lines
from cleave.viz.edit_history import (
    EditHistory,
    EditScope,
    EditSnapshot,
    placement_scope,
)
from cleave.viz.layer_placement import placement_at
from cleave.viz.navigator import layer_slot_of
from cleave.viz.session import TuningSession

# One arrow key press moves the box by this share of the frame.
NUDGE_STEP = 0.001
NUDGE_STEP_LARGE = 0.01


class PlacementTarget(Protocol):
    """An item whose box can be dragged on the preview."""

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

    def read(self) -> Placement: ...

    def write(self, box: Placement) -> None: ...

    def resize(
        self,
        box: Placement,
        handle: Handle,
        dx: float,
        dy: float,
        *,
        frame_aspect: float,
        near: tuple[float, float] | None,
        others: tuple[Placement, ...],
    ) -> SnappedBox:
        """*box* with *handle* dragged, by this item's own rule."""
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

    def read(self) -> Placement:
        return self.session.layers[self.slot].placement

    def write(self, box: Placement) -> None:
        self.session.layers[self.slot].placement = box

    def resize(
        self,
        box: Placement,
        handle: Handle,
        dx: float,
        dy: float,
        *,
        frame_aspect: float,
        near: tuple[float, float] | None,
        others: tuple[Placement, ...],
    ) -> SnappedBox:
        snap = None if near is None else snap_lines(others, *near)
        return resize_box(box, handle, dx, dy, frame_aspect=frame_aspect, snap=snap)


@dataclass
class _Drag:
    target: PlacementTarget
    # None moves the box.
    handle: Handle | None
    start: Placement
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
        scope_locked: Callable[[EditScope], bool],
    ) -> None:
        self._session = session
        self._history = history
        self._selected_id = selected_id
        self._now = now
        self._scope_locked = scope_locked
        self._drag: _Drag | None = None

    def target(self) -> PlacementTarget | None:
        """The selected layer while it is drawn in a box, from any of its pages.

        None in preset curation and while the preset browser auditions a
        layer, when every preset shows full frame.
        """
        slot = layer_slot_of(self._selected_id())
        if slot is None or slot not in self._session.layers:
            return None
        if placement_at(self._session, slot, self._now()) is None:
            return None
        return LayerPlacementTarget(self._session, slot, self._scope_locked)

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
        self._drag = _Drag(target, handle, target.read())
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
        others = self._other_boxes(drag.target)
        if drag.handle is None:
            snap = None if near is None else snap_lines(others, *near)
            placed = move_box(drag.start, dx, dy, snap)
        else:
            placed = drag.target.resize(
                drag.start,
                drag.handle,
                dx,
                dy,
                frame_aspect=frame_aspect,
                near=near,
                others=others,
            )
        drag.guides = placed
        self._write(drag, placed.box)

    def end_drag(self) -> None:
        """Keep the box where it is, as one undo step."""
        drag, self._drag = self._drag, None
        if drag is not None and self._owns_step(drag):
            self._history.commit()

    def cancel_drag(self) -> None:
        """Put the box back where the drag began."""
        drag = self._live_drag()
        if drag is None:
            return
        self._drag = None
        drag.target.write(drag.start)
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
        box = move_box(target.read(), dx, dy).box
        if self._history.pending:
            # A recorded take is running: the move joins its step.
            target.write(box)
            return True
        with self._history.recording(
            f"Move {target.noun}",
            merge_key=(*target.key, "position"),
            scope=target.scope,
        ):
            target.write(box)
        return True

    def _write(self, drag: _Drag, box: Placement) -> None:
        if box == drag.target.read():
            return
        if drag.step is None and not self._history.pending:
            verb = "Move" if drag.handle is None else "Resize"
            drag.step = self._history.begin(
                f"{verb} {drag.target.noun}", scope=drag.target.scope
            )
        drag.target.write(box)

    def _owns_step(self, drag: _Drag) -> bool:
        return drag.step is not None and self._history.holds(drag.step)

    def _live_drag(self) -> _Drag | None:
        """The drag, unless its box is no longer the one shown or can no longer
        change, or another edit began and so recorded it. It ends there."""
        drag = self._drag
        if drag is None:
            return None
        target = self.target()
        if (
            target is None
            or target.key != drag.target.key
            or target.locked
            or (drag.step is not None and not self._owns_step(drag))
        ):
            self.end_drag()
            return None
        return drag

    def _other_boxes(self, target: PlacementTarget) -> tuple[Placement, ...]:
        """Every other box on the frame, for a drag to line up with."""
        now = self._now()
        boxes = (
            placement_at(self._session, slot, now)
            for slot in self._session.layer_z_order
            if ("placement", slot) != target.key
        )
        return tuple(box for box in boxes if box is not None)
