"""Visualizer add, delete, rename, and preview resolution for live tuning."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from cleave.layer_names import (
    LAYER_NAME_MAX,
    own_visualizer_name,
    visualizer_name,
)
from cleave.config_schema.layers import DEFAULT_NEW_LAYER_STEM
from cleave.stems import StemSource, stem_control_label, unseparated_stems
from cleave.viz.clip_presets import row_lock_reason
from cleave.viz.live_layer_bindings import LiveLayerBindings
from cleave.viz.modal import ModalHost, TextAnswer, TextField
from cleave.viz.session import TuningSession
from cleave.viz.stem_count_prompt import unseparated_stem_label
from cleave.viz.strip_rows import row_name
from cleave.viz.take_waits import (
    ADD_VISUALIZER,
    DELETE_LAYERS,
    waits_for_take,
)
from cleave.viz.visualiser_resolution import CanvasSizes

if TYPE_CHECKING:
    from cleave.viz.wiring import LayerManager


class LayerLifecycleController:
    """Adds, removes, and names visualizers. ``LayerRowControls`` moves them."""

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
        before_change: Callable[[], None] = lambda: None,
        on_separate_for: (
            Callable[[StemSource, Callable[[], str | None]], None] | None
        ) = None,
    ) -> None:
        """``before_change`` runs before a visualizer comes or goes, so a move
        under way is confirmed first. ``on_separate_for`` offers to separate
        the song for a stem it does not have yet, then calls back for the slot
        to drive from it."""
        self.session = session
        self._layer_manager = layer_manager
        self._modal = modal_host
        self._layer_bindings = layer_bindings
        self._on_rebuild_view = on_rebuild_view
        self._on_notification = on_notification
        self._on_focus_after_add = on_focus_after_add
        self._on_focus_after_delete = on_focus_after_delete
        self._before_change = before_change
        self._on_separate_for = on_separate_for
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

    def _waits(self, verb: str) -> bool:
        """A take is played by the layers' numbers, so they stay as they are."""
        return waits_for_take(self.session, verb, self._on_notification)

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
        sources = self.session.stem_sources
        stems = {stem_control_label(stem): stem for stem in sources}
        if self._on_separate_for is not None:
            stems |= {
                unseparated_stem_label(stem): stem for stem in unseparated_stems(sources)
            }

        def add(answer: TextAnswer) -> None:
            name, label = answer
            stem = stems[label]
            if stem in sources:
                self.add(stem, name)
                return
            assert self._on_separate_for is not None
            # It waits on the full mix, which every project has.
            self._on_separate_for(
                stem,
                lambda: self.add(
                    DEFAULT_NEW_LAYER_STEM, own_visualizer_name(name, stem)
                ),
            )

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

    def add(self, stem: StemSource = DEFAULT_NEW_LAYER_STEM, name: str = "") -> str | None:
        """Add a visualizer behind the others, or to the front of the split screen,
        driven by *stem*. Returns its slot, or None when it cannot be added."""
        if self._layer_manager is None or not self.can_add():
            return None
        if self._waits(ADD_VISUALIZER):
            return None
        self._before_change()
        slot = self._layer_manager.add_layer(stem, own_visualizer_name(name, stem))
        if self._on_rebuild_view is not None:
            self._on_rebuild_view()
        if self._on_focus_after_add is not None:
            self._on_focus_after_add()
        if self._on_notification is not None:
            self._on_notification(f"Added {row_name(self.session, slot)}")
        return slot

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
        self._before_change()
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
