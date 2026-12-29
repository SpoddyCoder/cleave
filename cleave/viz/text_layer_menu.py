"""Context menu items for one text layer: its row in the navigator, and its
row on the timeline strip."""

from __future__ import annotations

from cleave.viz.context_menu import (
    CONTEXT_SEPARATOR,
    ContextMenuEntry,
    ContextMenuItem,
)
from cleave.viz.clip_presets import row_lock_reason
from cleave.viz.layer_row_menu import move_items
from cleave.viz.text_items import text_layer_id_of, text_type_name
from cleave.viz.text_layer_controls import TextLayersControls


def text_layer_items(
    layers: TextLayersControls,
    key: str | None,
    id_prefix: str,
    *,
    on_off: bool = False,
    above_delete: tuple[ContextMenuEntry, ...] = (),
) -> tuple[ContextMenuEntry, ...]:
    """Name, copy, order, and remove the text *key* names, led by its switch
    with *on_off*. *above_delete* goes just over Delete. Empty for a text that is gone. A locked one can still be
    copied."""
    layer_id = text_layer_id_of(key)
    if layer_id is None or layers.index_of(layer_id) is None:
        return ()

    def hint(what: str) -> str | None:
        return row_lock_reason(layers.session, key or "", what)

    switch_hint = hint("turn it on or off")
    rename_hint = hint("rename it")
    delete_hint = hint("delete it")
    layer = layers.layer(layer_id)
    enabled = layer.look().enabled
    noun = text_type_name(layer.look())
    switch = (
        ContextMenuItem(
            id=f"{id_prefix}.enabled",
            label=f"Show {noun}",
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
            label=f"Duplicate {noun}" if on_off else "Duplicate",
            run=lambda: layers.duplicate(layer_id),
        ),
        *move_items(
            layers.session, layer.key, lambda delta: layers.step(layer_id, delta), id_prefix
        ),
        CONTEXT_SEPARATOR,
        *above_delete,
        ContextMenuItem(
            id=f"{id_prefix}.delete",
            label=f"Delete {noun}\u2026" if on_off else "Delete\u2026",
            run=lambda: layers.prompt_delete(layer_id),
            enabled=delete_hint is None,
            shortcut=None if on_off else "Delete",
            hint=delete_hint,
        ),
    )
