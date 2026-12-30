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
from cleave.viz.take_waits import EDIT_CLIPS, take_hint
from cleave.viz.text_items import text_layer_id_of
from cleave.viz.text_layer_controls import TextLayersControls


def text_layer_items(
    layers: TextLayersControls,
    key: str | None,
    id_prefix: str,
    *,
    on_off: bool = False,
    above_delete: tuple[ContextMenuEntry, ...] = (),
) -> tuple[ContextMenuEntry, ...]:
    """Name, copy, select the clips of, order, and remove the text *key* names,
    led by its switch with *on_off*. *above_delete* goes just over Delete. Empty
    for a text that is gone. A locked one can still be copied, and its clips
    selected."""
    layer_id = text_layer_id_of(key)
    if layer_id is None or layers.index_of(layer_id) is None:
        return ()

    def hint(what: str) -> str | None:
        return row_lock_reason(layers.session, key or "", what)

    switch_hint = hint("turn it on or off")
    rename_hint = hint("rename it")
    delete_hint = hint("delete it")
    layer = layers.layer(layer_id)
    enabled = layer.enabled
    select_hint = take_hint(layers.session, EDIT_CLIPS)
    if not layer.clips():
        select_hint = "No clips to select"
    switch = (
        ContextMenuItem(
            id=f"{id_prefix}.enabled",
            label="Show text",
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
            label="Duplicate text" if on_off else "Duplicate",
            run=lambda: layers.duplicate(layer_id),
        ),
        ContextMenuItem(
            id=f"{id_prefix}.select_clips",
            label="Select all clips",
            run=lambda: layers.select_all_clips(layer_id),
            enabled=select_hint is None,
            hint=select_hint,
        ),
        *move_items(
            layers.session, layer.key, lambda delta: layers.step(layer_id, delta), id_prefix
        ),
        CONTEXT_SEPARATOR,
        *above_delete,
        ContextMenuItem(
            id=f"{id_prefix}.delete",
            label="Delete text layer\u2026" if on_off else "Delete\u2026",
            run=lambda: layers.prompt_delete(layer_id),
            enabled=delete_hint is None,
            shortcut=None if on_off else "Delete",
            hint=delete_hint,
        ),
    )
