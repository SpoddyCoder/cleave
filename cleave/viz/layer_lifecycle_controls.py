"""Layer add/delete, z-order move mode, and preview resolution for live tuning."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from cleave.viz.clip_presets import row_lock_reason
from cleave.viz.live_layer_bindings import LiveLayerBindings
from cleave.stems import stem_control_label
from cleave.viz.modal import ModalHost
from cleave.viz.session import TuningSession
from cleave.viz.take_waits import (
    ADD_LAYERS,
    DELETE_LAYERS,
    REORDER_LAYERS,
    waits_for_take,
)
from cleave.viz.visualiser_resolution import CanvasSizes

if TYPE_CHECKING:
    from cleave.viz.wiring import LayerManager


class LayerLifecycleController:
    """Mutations for adding, removing, and reordering layers."""

    def __init__(
        self,
        session: TuningSession,
        layer_manager: LayerManager | None,
        modal_host: ModalHost,
        layer_bindings: LiveLayerBindings | None,
        *,
        on_rebuild_view: Callable[[], None] | None = None,
        on_notification: Callable[[str], None] | None = None,
        on_focus_after_add: Callable[[], None] | None = None,
        on_focus_after_delete: Callable[[str, int | None], None] | None = None,
    ) -> None:
        self.session = session
        self._layer_manager = layer_manager
        self._modal = modal_host
        self._layer_bindings = layer_bindings
        self._on_rebuild_view = on_rebuild_view
        self._on_notification = on_notification
        self._on_focus_after_add = on_focus_after_add
        self._on_focus_after_delete = on_focus_after_delete
        self.move_mode_slot: str | None = None
        self._move_mode_original_z_order: list[str] | None = None
        self.removed_layer_index: int | None = None

    def apply_preview_resolutions(self) -> None:
        if self._layer_manager is not None:
            self._layer_manager.apply_preview_resolutions()

    def pending_canvas_sizes(self) -> CanvasSizes:
        """Layers whose canvas is not the size it should be, with that size."""
        if self._layer_manager is None:
            return {}
        return self._layer_manager.pending_canvas_sizes()

    def apply_visualiser_resolution(self, size: tuple[int, int]) -> None:
        if self._layer_manager is not None:
            self._layer_manager.apply_visualiser_resolution(size)

    def order_before_move(self) -> list[str] | None:
        """The order from before the move under way, which is not an edit until
        it is confirmed. None while nothing is being moved."""
        if (
            self.move_mode_slot is not None
            and self._move_mode_original_z_order is not None
        ):
            return list(self._move_mode_original_z_order)
        return None

    def _waits(self, verb: str) -> bool:
        """A take is played by the layers' numbers, so they stay as they are."""
        return waits_for_take(self.session, verb, self._on_notification)

    def enter_move_mode(self, slot: str) -> None:
        if self._waits(REORDER_LAYERS):
            return
        self._move_mode_original_z_order = list(self.session.layer_z_order)
        self.move_mode_slot = slot

    def swap_stem_in_z_order(self, stem: str, direction: int) -> None:
        order = self.session.layer_z_order
        if stem not in order:
            return
        self.move_slot_to(stem, order.index(stem) + direction)

    def move_slot_to(self, slot: str, target: int) -> None:
        """Move *slot* to z-order *target*; out-of-range is ignored."""
        order = self.session.layer_z_order
        if slot not in order:
            return
        index = order.index(slot)
        if target == index or target < 0 or target >= len(order):
            return
        if self._waits(REORDER_LAYERS):
            return
        order.insert(target, order.pop(index))
        self.apply_preview_resolutions()

    def confirm_move_mode(self) -> None:
        self.move_mode_slot = None
        self._move_mode_original_z_order = None

    def cancel_move_mode(self) -> None:
        if self._move_mode_original_z_order is not None:
            self.session.layer_z_order[:] = self._move_mode_original_z_order
            self.apply_preview_resolutions()
        self.move_mode_slot = None
        self._move_mode_original_z_order = None

    def can_add(self) -> bool:
        if self._layer_manager is None:
            return False
        return bool(self._layer_manager.can_add())

    def can_remove(self) -> bool:
        if self._layer_manager is None:
            return False
        return bool(self._layer_manager.can_remove())

    def add(self) -> None:
        if self._layer_manager is None or not self.can_add():
            return
        if self._waits(ADD_LAYERS):
            return
        self._layer_manager.add_layer()
        if self._on_rebuild_view is not None:
            self._on_rebuild_view()
        if self._on_focus_after_add is not None:
            self._on_focus_after_add()
        if self._on_notification is not None:
            self._on_notification(f"Added layer {len(self.session.layer_z_order)}")

    def prompt_delete(self, slot: str) -> None:
        """Ask, then delete the layer. A locked one, or the last, says why not."""
        if self._layer_manager is None or self._waits(DELETE_LAYERS):
            return
        locked = row_lock_reason(self.session, slot, "delete it")
        if locked is not None:
            if self._on_notification is not None:
                self._on_notification(locked)
            return
        if not self.can_remove():
            if self._on_notification is not None:
                self._on_notification("Must have at least 1 layer")
            return
        number = self.session.layer_z_order.index(slot) + 1
        stem = stem_control_label(self.session.layers[slot].stem)
        self._modal.prompt_confirm(
            f"Delete layer {number} ({stem})?",
            "Delete layer",
            lambda: self.confirm_delete(slot),
            body="The layer and its preset list are removed.",
            destructive=True,
        )

    def confirm_delete(self, slot: str) -> None:
        if self._layer_manager is None:
            return
        try:
            prior_index = self.session.layer_z_order.index(slot)
        except ValueError:
            prior_index = None
        self.removed_layer_index = prior_index
        self._layer_manager.remove_layer(slot)
        if self._on_rebuild_view is not None:
            self._on_rebuild_view()
        if self._on_focus_after_delete is not None:
            self._on_focus_after_delete(slot, prior_index)
