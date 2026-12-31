"""Context menu items for every type of layer: what Add layer offers, Rename,
Move up and Move down, the move across the Post-FX line, and into or out of the
split screen. The split screen's own row has the first two."""

from __future__ import annotations

from collections.abc import Callable

from cleave.layer_order import SPLIT_SCREEN

from cleave.viz.clip_presets import row_lock_reason
from cleave.viz.context_menu import ContextMenuItem, ContextSubmenu
from cleave.viz.layer_row_controls import LayerRowControls
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import LayerType, is_text_key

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
    """Move the layer *key* names, or the split screen, one place. A layer can
    also go to the other side of the Post-FX line, and a visualizer into or out
    of the split screen while it is on. Empty for a layer that is gone, and for
    an empty split screen. A take holds the visualizers' order, since their
    numbers play it."""
    session = layers.session
    if key != SPLIT_SCREEN and key not in session.layer_order:
        return ()
    if key == SPLIT_SCREEN and not session.split_group:
        return ()
    held = layers.move_refusal(key)

    def item(
        label: str, run: Callable[[], None], refused: str | None = None
    ) -> ContextMenuItem:
        hint = held or refused
        return ContextMenuItem(
            id=f"{id_prefix}.{label.lower().replace(' ', '_').replace('-', '_')}",
            label=label,
            run=run,
            enabled=hint is None,
            hint=hint,
        )

    items = [
        item("Move up", lambda: layers.step(key, -1), layers.step_refusal(key, -1)),
        item("Move down", lambda: layers.step(key, 1), layers.step_refusal(key, 1)),
    ]
    if key == SPLIT_SCREEN:
        return tuple(items)
    other_side = "below" if session.above_post_fx(key) else "above"
    items.append(item(f"Move {other_side} Post-FX", lambda: layers.cross_line(key)))
    if session.layout.split and not is_text_key(key):
        inside = session.layer_in_split(key)
        items.append(
            item(
                f"Move {'out of' if inside else 'into'} split screen",
                lambda: layers.set_in_split(key, not inside),
                layers.in_split_refusal(key),
            )
        )
    return tuple(items)
