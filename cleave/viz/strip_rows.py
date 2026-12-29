"""The timeline strip's rows, top to bottom: text layers, then layers.

Text draws in front of the layers and the top row is the front, so the text
rows come first. A row is named by a key: a layer's slot, or
``text_layer:<id>`` (``overlay_items.text_layer_key``). A row number counts
from the top of the strip, so it is a layer's index only while there is no
text. Everything that turns a row number into a layer or a text goes through
here.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.overlay_items import find_text_layer, text_layer_id_of, text_layer_key
from cleave.viz.session import TuningSession


def is_text_key(key: str | None) -> bool:
    """True when a row key names a text layer rather than a layer."""
    return text_layer_id_of(key) is not None


def row_locked(session: TuningSession, key: str | None) -> bool:
    """Whether the layer or text a row key names has its own lock on."""
    layer_id = text_layer_id_of(key)
    if layer_id is not None:
        text_layer = find_text_layer(session.overlays, layer_id)
        return text_layer is not None and text_layer.locked
    layer = session.layers.get(key or "")
    return layer is not None and layer.locked


def text_row_keys(session: TuningSession) -> tuple[str, ...]:
    """The text rows. Preset curation has no overlay, so it has none."""
    if is_preset_curation_mode(session.settings.editor_mode):
        return ()
    return tuple(text_layer_key(text_layer.id) for text_layer in session.overlays.text_layers)


def strip_row_keys(session: TuningSession) -> tuple[str, ...]:
    return (*text_row_keys(session), *session.layer_z_order)


def rows_like(session: TuningSession, key: str) -> tuple[str, ...]:
    """The rows of *key*'s kind: every text, or every layer. A selection, a
    paste, and Select all stay within one kind."""
    return text_row_keys(session) if is_text_key(key) else tuple(session.layer_z_order)


def strip_row_count(session: TuningSession) -> int:
    return len(strip_row_keys(session))


def strip_row_key(session: TuningSession, row: int) -> str | None:
    """The key of strip row *row*, or None when there is no such row."""
    keys = strip_row_keys(session)
    return keys[row] if 0 <= row < len(keys) else None


def strip_row_layer(session: TuningSession, row: int) -> str | None:
    """The layer slot on strip row *row*, or None for a text row or no row."""
    key = strip_row_key(session, row)
    return None if is_text_key(key) else key


def strip_row_of(session: TuningSession, key: str) -> int | None:
    """The strip row *key* is on, or None when it has none."""
    keys = strip_row_keys(session)
    return keys.index(key) if key in keys else None


@contextmanager
def keeping_focus_row(session: TuningSession) -> Iterator[None]:
    """Hold the strip lane on its row while a block adds, removes, or reorders
    text layers, which moves the rows under it. A row that goes leaves the lane
    where it was, on the row that took its place."""
    timeline = session.timeline
    key = strip_row_key(session, timeline.focus_row)
    try:
        yield
    finally:
        row = None if key is None else strip_row_of(session, key)
        if row is None:
            row = max(0, min(timeline.focus_row, strip_row_count(session) - 1))
        timeline.focus_row = row
