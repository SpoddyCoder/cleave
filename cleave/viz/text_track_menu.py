"""Context menu items for one text track: its row in the navigator, and its
row on the timeline strip."""

from __future__ import annotations

from cleave.viz.context_menu import (
    CONTEXT_SEPARATOR,
    ContextMenuEntry,
    ContextMenuItem,
)
from cleave.viz.overlay_items import text_track_id_of
from cleave.viz.text_track_controls import TextTracksControls

TEXT_LOCKED_HINT = "Unlock the Overlay to change text"


def text_track_items(
    tracks: TextTracksControls,
    key: str | None,
    id_prefix: str,
    *,
    on_off: bool = False,
) -> tuple[ContextMenuEntry, ...]:
    """Name, copy, order, and remove the text *key* names, led by its switch
    with *on_off*. Empty for a card or a text that is gone."""
    track_id = text_track_id_of(key)
    index = None if track_id is None else tracks.index_of(track_id)
    if track_id is None or index is None:
        return ()
    last = tracks.count - 1
    hint = TEXT_LOCKED_HINT if tracks.locked else None
    track = tracks.track(track_id)
    enabled = track.look().enabled
    switch = (
        ContextMenuItem(
            id=f"{id_prefix}.enabled",
            label="Show text",
            run=lambda: track.set_enabled(not enabled),
            enabled=hint is None,
            checked=enabled,
            hint=hint,
        ),
    )
    return (
        *(switch if on_off else ()),
        ContextMenuItem(
            id=f"{id_prefix}.rename",
            label="Rename\u2026",
            run=lambda: tracks.prompt_rename(track_id),
            enabled=hint is None,
            hint=hint,
        ),
        ContextMenuItem(
            id=f"{id_prefix}.duplicate",
            label="Duplicate text" if on_off else "Duplicate",
            run=lambda: tracks.duplicate(track_id),
            enabled=hint is None,
            hint=hint,
        ),
        ContextMenuItem(
            id=f"{id_prefix}.move_up",
            label="Move up",
            run=lambda: tracks.step(track_id, -1),
            enabled=hint is None and index > 0,
            hint=hint or (None if index > 0 else "Already the first text"),
        ),
        ContextMenuItem(
            id=f"{id_prefix}.move_down",
            label="Move down",
            run=lambda: tracks.step(track_id, 1),
            enabled=hint is None and index < last,
            hint=hint or (None if index < last else "Already the last text"),
        ),
        CONTEXT_SEPARATOR,
        ContextMenuItem(
            id=f"{id_prefix}.delete",
            label="Delete text\u2026" if on_off else "Delete\u2026",
            run=lambda: tracks.prompt_delete(track_id),
            enabled=hint is None,
            shortcut=None if on_off else "Delete",
            hint=hint,
        ),
    )
