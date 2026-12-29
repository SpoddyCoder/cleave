"""Context menu items for every type of layer: what Add layer offers, and
Move up and Move down."""

from __future__ import annotations

from collections.abc import Callable

from cleave.viz.clip_presets import row_lock_reason
from cleave.viz.context_menu import ContextMenuItem, ContextSubmenu
from cleave.viz.layer_row_controls import LayerChoice, LayerRowControls
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import is_text_key, row_place, rows_like
from cleave.viz.take_waits import REORDER_LAYERS, take_hint

# Text and credits ask for their words first, so they end in an ellipsis.
_ADD_LABELS: tuple[tuple[LayerChoice, str], ...] = (
    ("visualizer", "Visualizer"),
    ("text", "Text…"),
    ("credits", "Credits card…"),
)


def add_items(layers: LayerRowControls, id_prefix: str) -> tuple[ContextMenuItem, ...]:
    """One item for each layer to start from. One that cannot be added says why."""

    def item(choice: LayerChoice, label: str) -> ContextMenuItem:
        hint = layers.add_refusal(choice)
        return ContextMenuItem(
            id=f"{id_prefix}.{choice}",
            label=label,
            run=lambda: layers.add(choice),
            enabled=hint is None,
            hint=hint,
        )

    return tuple(item(choice, label) for choice, label in _ADD_LABELS)


def add_submenu(layers: LayerRowControls, item_id: str) -> ContextSubmenu:
    """Add layer, which opens ``add_items`` beside it."""
    return ContextSubmenu(
        id=item_id,
        label="Add layer",
        items=add_items(layers, item_id),
        shortcut="Ctrl+L",
    )


def move_items(
    session: TuningSession,
    key: str,
    step: Callable[[int], None],
    id_prefix: str,
) -> tuple[ContextMenuItem, ...]:
    """Move the layer *key* names among its own kind, through *step*. Empty
    for a layer that is gone. A take holds the visualizers' order, since their
    numbers play it."""
    place = row_place(session, key)
    if place is None:
        return ()
    text = is_text_key(key)
    held = row_lock_reason(session, key, "move it") or (
        None if text else take_hint(session, REORDER_LAYERS)
    )
    noun = "text layer" if text else "visualizer"
    last = place == len(rows_like(session, key)) - 1

    def item(label: str, delta: int, at_end: str | None) -> ContextMenuItem:
        hint = held or at_end
        return ContextMenuItem(
            id=f"{id_prefix}.{label.lower().replace(' ', '_')}",
            label=label,
            run=lambda: step(delta),
            enabled=hint is None,
            hint=hint,
        )

    return (
        item("Move up", -1, None if place else f"Already the first {noun}"),
        item("Move down", 1, f"Already the last {noun}" if last else None),
    )
