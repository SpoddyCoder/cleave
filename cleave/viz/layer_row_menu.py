"""Context menu items for every type of layer: what Add layer offers, Rename,
Move up and Move down, and the move across the Post-FX line."""

from __future__ import annotations

from collections.abc import Callable

from cleave.viz.clip_presets import row_lock_reason
from cleave.viz.context_menu import ContextMenuItem, ContextSubmenu
from cleave.viz.layer_row_controls import LayerRowControls
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import LayerType, row_place

# Each opens a dialog first, so they end in an ellipsis.
_ADD_LABELS: tuple[tuple[LayerType, str], ...] = (
    ("visualizer", "Visualizer…"),
    ("text", "Text…"),
)


def add_items(layers: LayerRowControls, id_prefix: str) -> tuple[ContextMenuItem, ...]:
    """One item for each type of layer. One that cannot be added says why."""

    def item(layer_type: LayerType, label: str) -> ContextMenuItem:
        hint = layers.add_refusal(layer_type)
        return ContextMenuItem(
            id=f"{id_prefix}.{layer_type}",
            label=label,
            run=lambda: layers.add(layer_type),
            enabled=hint is None,
            hint=hint,
        )

    return tuple(item(layer_type, label) for layer_type, label in _ADD_LABELS)


def add_submenu(layers: LayerRowControls, item_id: str) -> ContextSubmenu:
    """Add layer, which opens ``add_items`` beside it."""
    return ContextSubmenu(
        id=item_id,
        label="Add layer",
        items=add_items(layers, item_id),
        shortcut="Ctrl+L",
    )


def rename_item(
    session: TuningSession, key: str, run: Callable[[], None], id_prefix: str
) -> ContextMenuItem:
    """Rename the layer *key* names, through *run*. Its lock holds its name."""
    hint = row_lock_reason(session, key, "rename it")
    return ContextMenuItem(
        id=f"{id_prefix}.rename",
        label="Rename\u2026",
        run=run,
        enabled=hint is None,
        hint=hint,
    )


def move_items(
    layers: LayerRowControls, key: str, id_prefix: str
) -> tuple[ContextMenuItem, ...]:
    """Move the layer *key* names one place, or to the other side of the Post-FX
    line. Empty for a layer that is gone. A take holds the visualizers' order,
    since their numbers play it."""
    session = layers.session
    place = row_place(session, key)
    if place is None:
        return ()
    held = layers.move_refusal(key)
    last = place == len(session.layer_order) - 1

    def item(
        label: str, run: Callable[[], None], at_end: str | None = None
    ) -> ContextMenuItem:
        hint = held or at_end
        return ContextMenuItem(
            id=f"{id_prefix}.{label.lower().replace(' ', '_').replace('-', '_')}",
            label=label,
            run=run,
            enabled=hint is None,
            hint=hint,
        )

    other_side = "below" if session.above_post_fx(key) else "above"
    return (
        item(
            "Move up",
            lambda: layers.step(key, -1),
            None if place else "Already at the front",
        ),
        item(
            "Move down",
            lambda: layers.step(key, 1),
            "Already at the back" if last else None,
        ),
        item(f"Move {other_side} Post-FX", lambda: layers.cross_line(key)),
    )
