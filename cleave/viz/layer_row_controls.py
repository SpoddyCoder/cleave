"""What can be done to any layer in the Layers list, whatever its type.

A layer is named by its row key (``strip_rows``). Visualizers go to
``LayerLifecycleController``, and text layers to
``TextLayersControls``. Each is moved past others of its own kind, along with
whatever lies between them.
"""

from __future__ import annotations

from collections.abc import Callable

from cleave.config_schema.layers import MAX_LAYER_COUNT
from cleave.layer_order import text_layer_id_of, text_layer_key
from cleave.viz.clip_presets import row_lock_reason
from cleave.viz.layer_lifecycle_controls import LayerLifecycleController
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import LayerType, is_text_key, row_locked, row_place
from cleave.viz.take_waits import ADD_VISUALIZER, REORDER_LAYERS, take_hint
from cleave.viz.text_layer_controls import TextLayersControls


class LayerRowControls:
    """Adds a layer, and reorders and deletes one by its row key."""

    def __init__(
        self,
        session: TuningSession,
        visualizers: LayerLifecycleController,
        text_layers: TextLayersControls,
        *,
        on_notification: Callable[[str], None],
    ) -> None:
        self.session = session
        self._visualizers = visualizers
        self._text = text_layers
        self._notify = on_notification

    @property
    def moving(self) -> str | None:
        """The key of the layer in move mode or being dragged, or None."""
        if self._text.move_mode_layer is not None:
            return text_layer_key(self._text.move_mode_layer)
        return self._visualizers.move_mode_slot

    def order_before_move(self) -> list[str] | None:
        """Every layer's order from before the move under way, which is not an
        edit until it is confirmed. None while nothing is being moved."""
        text = self._text.order_before_move()
        return self._visualizers.order_before_move() if text is None else text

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

    def _locked(self, slot: str) -> bool:
        """Whether a visualizer's lock keeps it in place. Says so."""
        reason = row_lock_reason(self.session, slot, "move it")
        if reason is not None:
            self._notify(reason)
        return reason is not None

    def move_refusal(self, key: str) -> str | None:
        """Why a drag cannot move the layer now, for a tooltip, or None."""
        if row_locked(self.session, key):
            return "Locked: unlock to reorder"
        return None if is_text_key(key) else take_hint(self.session, REORDER_LAYERS)

    def enter_move_mode(self, key: str) -> None:
        layer_id = text_layer_id_of(key)
        if layer_id is not None:
            self._text.enter_move_mode(layer_id)
        elif not self._locked(key):
            self._visualizers.enter_move_mode(key)

    def move_to(self, key: str, target: int) -> None:
        """Move the layer to *target* among its own kind, from the front. Out
        of range is ignored."""
        layer_id = text_layer_id_of(key)
        if layer_id is not None:
            self._text.move_to(layer_id, target)
        elif not self._locked(key):
            self._visualizers.move_slot_to(key, target)

    def step(self, key: str, delta: int) -> None:
        """Move the layer back or forward by *delta*, stopping at the ends of
        its own kind."""
        place = row_place(self.session, key)
        if place is not None:
            self.move_to(key, place + delta)

    def confirm_move_mode(self) -> None:
        self._visualizers.confirm_move_mode()
        self._text.confirm_move_mode()

    def cancel_move_mode(self) -> None:
        self._visualizers.cancel_move_mode()
        self._text.cancel_move_mode()

    def prompt_delete(self, key: str) -> None:
        """Ask, then delete the layer. A locked one says why not."""
        layer_id = text_layer_id_of(key)
        if layer_id is not None:
            self._text.prompt_delete(layer_id)
        else:
            self._visualizers.prompt_delete(key)
