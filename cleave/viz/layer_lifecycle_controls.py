"""Layer add/delete, z-order move mode, and preview resolution for live tuning."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

from cleave.layer_names import (
    LAYER_NAME_MAX,
    own_visualizer_name,
    visualizer_name,
)
from cleave.config_schema.layers import DEFAULT_NEW_LAYER_STEM
from cleave.stems import StemSource, stem_control_label
from cleave.viz.clip_presets import row_lock_reason
from cleave.viz.edit_history import (
    EditHistory,
    layer_order_scope,
    recording_layer_edit,
)
from cleave.viz.live_layer_bindings import LiveLayerBindings
from cleave.viz.modal import ModalHost, TextAnswer, TextField
from cleave.viz.session import TuningSession, order_before, set_layer_order
from cleave.viz.strip_rows import keeping_focus_row, order_with_place, row_name
from cleave.viz.take_waits import (
    ADD_VISUALIZER,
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
        history: Callable[[], EditHistory | None] = lambda: None,
    ) -> None:
        """``history`` gives the undo history, which a reorder is a step of."""
        self.session = session
        self._layer_manager = layer_manager
        self._modal = modal_host
        self._layer_bindings = layer_bindings
        self._on_rebuild_view = on_rebuild_view
        self._on_notification = on_notification
        self._on_focus_after_add = on_focus_after_add
        self._on_focus_after_delete = on_focus_after_delete
        self._history = history
        self.move_mode_slot: str | None = None
        # Every layer's order from before the move.
        self._move_mode_order: list[str] = []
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
        """Every layer's order from before the move under way, which is not an
        edit until it is confirmed. None while no visualizer is being moved."""
        if self.move_mode_slot is None:
            return None
        return order_before(self.session, self._move_mode_order)

    def _waits(self, verb: str) -> bool:
        """A take is played by the layers' numbers, so they stay as they are."""
        return waits_for_take(self.session, verb, self._on_notification)

    def enter_move_mode(self, slot: str) -> None:
        if self._waits(REORDER_LAYERS):
            return
        self._move_mode_order = list(self.session.layer_order)
        self.move_mode_slot = slot

    def move_slot_to(self, slot: str, target: int) -> None:
        """Move *slot* to *target* among the visualizers, from the front, as one
        undo step unless a drag or move mode holds it. Out of range is ignored."""
        order = self.session.layer_z_order
        if slot not in order:
            return
        index = order.index(slot)
        if target == index or target < 0 or target >= len(order):
            return
        if self._waits(REORDER_LAYERS):
            return
        moved = order_with_place(self.session, slot, target)
        if self.move_mode_slot == slot:
            self._reorder(moved)
        else:
            self._record_reorder(slot, moved)
        self.apply_preview_resolutions()

    def _reorder(self, order: Sequence[str]) -> None:
        with keeping_focus_row(self.session):
            set_layer_order(self.session, order)

    def _record_reorder(self, slot: str, order: Sequence[str]) -> None:
        with recording_layer_edit(
            self._history(), "Reorder visualizers", layer_order_scope(slot)
        ):
            self._reorder(order)

    def confirm_move_mode(self) -> None:
        """Keep the new order, as one undo step."""
        slot = self.move_mode_slot
        if slot is None:
            return
        self.move_mode_slot = None
        moved = list(self.session.layer_order)
        # The step starts from the order the move began with.
        self._reorder(order_before(self.session, self._move_mode_order))
        self._record_reorder(slot, moved)

    def cancel_move_mode(self) -> None:
        if self.move_mode_slot is None:
            return
        self.move_mode_slot = None
        self._reorder(order_before(self.session, self._move_mode_order))
        self.apply_preview_resolutions()

    def can_add(self) -> bool:
        if self._layer_manager is None:
            return False
        return bool(self._layer_manager.can_add())

    def can_remove(self) -> bool:
        if self._layer_manager is None:
            return False
        return bool(self._layer_manager.can_remove())

    def prompt_add(self) -> None:
        """Ask for a new visualizer's name and stem, then add it. The name is
        the stem's until the user types one. Nothing is added until it is
        confirmed."""
        if not self.can_add() or self._waits(ADD_VISUALIZER):
            return
        stems = {stem_control_label(stem): stem for stem in self.session.stem_sources}

        def add(answer: TextAnswer) -> None:
            name, stem = answer
            self.add(stems[stem], name)

        self._modal.prompt_text_fields(
            "Add visualizer",
            (
                TextField(
                    "layer name",
                    visualizer_name("", DEFAULT_NEW_LAYER_STEM),
                    single_line=True,
                    max_length=LAYER_NAME_MAX,
                    follow=lambda answer: visualizer_name("", stems[answer[1]]),
                ),
                TextField(
                    "driving stem",
                    stem_control_label(DEFAULT_NEW_LAYER_STEM),
                    single_line=True,
                    tip="the visualizer shows only while it plays",
                    options=tuple(stems),
                ),
            ),
            add,
            select_all=True,
        )

    def add(self, stem: StemSource = DEFAULT_NEW_LAYER_STEM, name: str = "") -> None:
        """Add a visualizer behind the others, driven by *stem*."""
        if self._layer_manager is None or not self.can_add():
            return
        if self._waits(ADD_VISUALIZER):
            return
        self.confirm_move_mode()
        slot = self._layer_manager.add_layer(stem, own_visualizer_name(name, stem))
        if self._on_rebuild_view is not None:
            self._on_rebuild_view()
        if self._on_focus_after_add is not None:
            self._on_focus_after_add()
        if self._on_notification is not None:
            self._on_notification(f"Added {row_name(self.session, slot)}")

    def _rename_refused(self, slot: str) -> bool:
        """Whether the visualizer's lock keeps its name. Says so."""
        reason = row_lock_reason(self.session, slot, "rename it")
        if reason is not None and self._on_notification is not None:
            self._on_notification(reason)
        return reason is not None

    def rename(self, slot: str, name: str) -> None:
        """Name the visualizer. A blank name, or its stem's, lets it go by its
        stem again."""
        layer = self.session.layers.get(slot)
        if layer is None:
            return
        name = own_visualizer_name(name, layer.stem)
        if name != layer.name and not self._rename_refused(slot):
            layer.name = name

    def prompt_rename(self, slot: str) -> None:
        layer = self.session.layers.get(slot)
        if layer is None or self._rename_refused(slot):
            return
        self._modal.prompt_text(
            cta="Rename visualizer",
            initial=visualizer_name(layer.name, layer.stem),
            on_confirm=lambda name: self.rename(slot, name),
            single_line=True,
            select_all=True,
            max_length=LAYER_NAME_MAX,
        )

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
                self._on_notification("Must have at least 1 visualizer")
            return
        self._modal.prompt_confirm(
            f"Delete {row_name(self.session, slot)}?",
            "Delete visualizer",
            lambda: self.confirm_delete(slot),
            body="The visualizer and its preset list are removed.",
            destructive=True,
        )

    def confirm_delete(self, slot: str) -> None:
        if self._layer_manager is None:
            return
        self.confirm_move_mode()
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
