"""Context menu items for one text layer: its row in the navigator, and its
row on the timeline strip."""

from __future__ import annotations

from cleave.viz.context_menu import (
    CONTEXT_SEPARATOR,
    ContextMenuEntry,
    ContextMenuItem,
)
from cleave.viz.clip_presets import row_lock_reason
from cleave.viz.overlay_items import text_layer_id_of
from cleave.viz.text_layer_controls import TextLayersControls


def text_layer_items(
    layers: TextLayersControls,
    key: str | None,
    id_prefix: str,
    *,
    on_off: bool = False,
) -> tuple[ContextMenuEntry, ...]:
    """Name, copy, order, and remove the text *key* names, led by its switch
    with *on_off*. Empty for a text that is gone. A locked one can still be
    copied."""
    layer_id = text_layer_id_of(key)
    index = None if layer_id is None else layers.index_of(layer_id)
    if layer_id is None or index is None:
        return ()
    last = layers.count - 1

    def hint(what: str) -> str | None:
        return row_lock_reason(layers.session, key or "", what)

    switch_hint = hint("turn it on or off")
    rename_hint = hint("rename it")
    move_hint = hint("move it")
    delete_hint = hint("delete it")
    layer = layers.layer(layer_id)
    enabled = layer.look().enabled
    switch = (
        ContextMenuItem(
            id=f"{id_prefix}.enabled",
            label="Show text layer",
            run=lambda: layer.set_enabled(not enabled),
            enabled=switch_hint is None,
            checked=enabled,
            hint=switch_hint,
        ),
    )
    return (
        *(switch if on_off else ()),
        ContextMenuItem(
            id=f"{id_prefix}.rename",
            label="Rename\u2026",
            run=lambda: layers.prompt_rename(layer_id),
            enabled=rename_hint is None,
            hint=rename_hint,
        ),
        ContextMenuItem(
            id=f"{id_prefix}.duplicate",
            label="Duplicate text layer" if on_off else "Duplicate",
            run=lambda: layers.duplicate(layer_id),
        ),
        ContextMenuItem(
            id=f"{id_prefix}.move_up",
            label="Move up",
            run=lambda: layers.step(layer_id, -1),
            enabled=move_hint is None and index > 0,
            hint=move_hint or (None if index > 0 else "Already the first text"),
        ),
        ContextMenuItem(
            id=f"{id_prefix}.move_down",
            label="Move down",
            run=lambda: layers.step(layer_id, 1),
            enabled=move_hint is None and index < last,
            hint=move_hint or (None if index < last else "Already the last text"),
        ),
        CONTEXT_SEPARATOR,
        ContextMenuItem(
            id=f"{id_prefix}.delete",
            label="Delete text layer\u2026" if on_off else "Delete\u2026",
            run=lambda: layers.prompt_delete(layer_id),
            enabled=delete_hint is None,
            shortcut=None if on_off else "Delete",
            hint=delete_hint,
        ),
    )
