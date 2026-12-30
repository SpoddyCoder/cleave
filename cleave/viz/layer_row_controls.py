"""What can be done to any layer in the Layers list, whatever its type.

A layer is named by its row key (``strip_rows``), and the Post-FX line moves as
one does, by ``POST_FX_LINE``. Every move is made here: a drag, move mode, and
one step up or down. Adding and deleting go to ``LayerLifecycleController`` for a
visualizer, and ``TextLayersControls`` for a text layer.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from cleave.config_schema.layers import MAX_LAYER_COUNT
from cleave.layer_order import POST_FX_LINE, moved_among, text_layer_id_of
from cleave.viz.clip_presets import row_lock_reason
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.edit_history import (
    EditHistory,
    layer_order_scope,
    recording_layer_edit,
)
from cleave.viz.layer_lifecycle_controls import LayerLifecycleController
from cleave.viz.session import TuningSession, order_before, set_layer_order
from cleave.viz.strip_rows import (
    LayerType,
    is_text_key,
    keeping_focus_row,
    row_locked,
    row_place,
)
from cleave.viz.take_waits import (
    ADD_VISUALIZER,
    MOVE_POST_FX_LINE,
    REORDER_LAYERS,
    take_hint,
)
from cleave.viz.text_layer_controls import TextLayersControls


class LayerRowControls:
    """Adds a layer, moves one or the Post-FX line, and deletes a layer."""

    def __init__(
        self,
        session: TuningSession,
        visualizers: LayerLifecycleController,
        text_layers: TextLayersControls,
        history: EditHistory | None = None,
        *,
        on_notification: Callable[[str], None],
    ) -> None:
        self.session = session
        self._visualizers = visualizers
        self._text = text_layers
        self._history = history
        self._notify = on_notification
        self._moving: str | None = None
        # The whole order from before the move.
        self._order_before: list[str] = []

    @property
    def moving(self) -> str | None:
        """The key in move mode or being dragged, a layer's or the Post-FX
        line's, or None."""
        return self._moving

    def order_before_move(self) -> list[str] | None:
        """The order from before the move under way, which is not an
        edit until it is confirmed. None while nothing is being moved."""
        if self._moving is None:
            return None
        return order_before(self.session, self._order_before)

    def add_refusal(self, layer_type: LayerType) -> str | None:
        """Why a layer of this type cannot be added now, or None."""
        if layer_type != "visualizer":
            return None
        if not self._visualizers.can_add():
            return f"A project has at most {MAX_LAYER_COUNT} visualizers"
        return take_hint(self.session, ADD_VISUALIZER)

    def add(self, layer_type: LayerType) -> None:
        """Ask for a visualizer's name and stem, or a text layer's words, then
        add it."""
        if layer_type == "visualizer":
            self._visualizers.prompt_add()
        else:
            self._text.prompt_add()

    def _held_by_take(self, key: str) -> str | None:
        """A take is played by the visualizers' numbers, and the line decides the
        split, so both stay put. Text can still move past either."""
        if is_text_key(key):
            return None
        verb = MOVE_POST_FX_LINE if key == POST_FX_LINE else REORDER_LAYERS
        return take_hint(self.session, verb)

    def move_refusal(self, key: str) -> str | None:
        """Why the layer, or the Post-FX line, cannot move now, or None. It
        names the lock, as a message or a menu hint."""
        if key == POST_FX_LINE:
            locked = self.session.post_fx.locked
            reason = "Unlock Post-FX to move the line" if locked else None
        else:
            reason = row_lock_reason(self.session, key, "move it")
        return reason or self._held_by_take(key)

    def drag_refusal(self, key: str) -> str | None:
        """As ``move_refusal``, for the tooltip of a handle that says itself
        what it would move."""
        if key == POST_FX_LINE:
            locked = self.session.post_fx.locked
            return "Locked: unlock Post-FX to move" if locked else self._held_by_take(key)
        if row_locked(self.session, key):
            return "Locked: unlock to reorder"
        return self._held_by_take(key)

    def _refused(self, key: str) -> bool:
        reason = self.move_refusal(key)
        if reason is not None:
            self._notify(reason)
        return reason is not None

    def enter_move_mode(self, key: str) -> None:
        if is_preset_curation_mode(self.session.settings.editor_mode):
            return  # It lists one visualizer, and neither text nor the line.
        if row_place(self.session, key) is None or self._refused(key):
            return
        self._order_before = list(self.session.layer_order)
        self._moving = key

    def move_to(self, key: str, target: int) -> None:
        """Move the layer, or the Post-FX line, to *target* in the whole order,
        from the front, where the line has a place of its own. One undo step,
        unless a drag or move mode holds it. Out of range is ignored. It can
        pass a locked layer, but not be one."""
        self._move(key, self.session.layer_order, target)

    def move_among_visualizers(self, slot: str, target: int) -> None:
        """Move the visualizer to *target* among the visualizers. It lands next
        to the one it passed, on the far side, so other layers keep their
        places."""
        self._move(slot, self.session.layer_z_order, target)

    def step(self, key: str, delta: int) -> None:
        """Move by *delta* places, stopping at the ends. Past the Post-FX line is
        one place."""
        place = row_place(self.session, key)
        if place is not None:
            self.move_to(key, place + delta)

    def cross_line(self, key: str) -> None:
        """Move the layer next to the Post-FX line, on its other side."""
        line = row_place(self.session, POST_FX_LINE)
        if line is not None:
            self.move_to(key, line)

    def _move(self, key: str, among: Sequence[str], target: int) -> None:
        if (
            key not in among
            or not 0 <= target < len(among)
            or among.index(key) == target
            or self._refused(key)
        ):
            return
        order = moved_among(self.session.layer_order, among, key, target)
        if self._moving == key:
            self._reorder(order)
        else:
            self._record(key, order)
        self._resize_canvases(key)

    def _reorder(self, order: Sequence[str]) -> None:
        with keeping_focus_row(self.session):
            set_layer_order(self.session, order)

    def _record(self, key: str, order: Sequence[str]) -> None:
        label = "Move Post-FX line" if key == POST_FX_LINE else "Reorder layers"
        with recording_layer_edit(self._history, label, layer_order_scope(key)):
            self._reorder(order)

    def _resize_canvases(self, key: str) -> None:
        """A visualizer's canvas follows its place. A text layer moves none."""
        if not is_text_key(key):
            self._visualizers.apply_preview_resolutions()

    def confirm_move_mode(self) -> None:
        """Keep the new order, as one undo step."""
        key = self._moving
        if key is None:
            return
        self._moving = None
        moved = list(self.session.layer_order)
        # The step starts from the order the move began with.
        self._reorder(order_before(self.session, self._order_before))
        self._record(key, moved)

    def cancel_move_mode(self) -> None:
        key = self._moving
        if key is None:
            return
        self._moving = None
        self._reorder(order_before(self.session, self._order_before))
        self._resize_canvases(key)

    def prompt_delete(self, key: str) -> None:
        """Ask, then delete the layer. A locked one says why not."""
        layer_id = text_layer_id_of(key)
        if layer_id is not None:
            self._text.prompt_delete(layer_id)
        else:
            self._visualizers.prompt_delete(key)
