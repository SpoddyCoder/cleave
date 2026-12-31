"""The project's layers as one list, front to back, whatever their type.

It is ``session.layer_order`` without the Post-FX line, which
``strip_line_row`` places. A layer is named by a key: a visualizer's slot, or ``text_layer:<id>``
(``text_items.text_layer_key``), and ``layer_row`` reads what every type
has. Its clips are read through ``row_lanes`` or the text layer, and edited
through ``TimelineControls.editor_for``. What every type can do is in
``layer_row_controls.py``.

A strip row number counts from the top of the strip, so it is not a
visualizer's index. Everything that turns a row number into a
layer goes through here.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Literal

from cleave.layer_names import visualizer_label
from cleave.layer_order import (
    POST_FX_LINE,
    arrangement,
    text_layer_id_of,
    text_layer_key,
)
from cleave.viz.session import TuningSession, is_preset_curation_mode
from cleave.viz.text_items import find_text_layer, text_layer_label

LayerType = Literal["visualizer", "text"]
# After the split screen's row in a list while no visualizer is in it.
EMPTY_SPLIT_HINT = "drag a visualizer in"


def split_count(count: int) -> str:
    """After the split screen's row while it is folded: what it holds."""
    return "1 visualizer" if count == 1 else f"{count} visualizers"



# Why the Washout Guards are off limits while TuningSession.guards_act is false.
GUARDS_IDLE_REASON = (
    "Not needed: split screen regions sit side by side, so bright visualizers "
    "cannot pile up"
)


@dataclass(frozen=True)
class LayerRow:
    """What every type of layer has. ``name`` is its label: ``VIZ 1: Drums``, or
    ``TXT 1: Credits``."""

    key: str
    type: LayerType
    name: str
    enabled: bool
    locked: bool


def layer_row(session: TuningSession, key: str | None) -> LayerRow | None:
    """The layer *key* names, or None when there is none."""
    layer_id = text_layer_id_of(key)
    if layer_id is not None:
        text = find_text_layer(session.text, layer_id)
        if text is None:
            return None
        return LayerRow(
            text_layer_key(layer_id),
            "text",
            text_layer_label(session.text.text_layers.index(text) + 1, text),
            text.enabled,
            text.locked,
        )
    if key is None or key not in session.layers or key not in session.layer_z_order:
        return None
    layer = session.layers[key]
    number = session.layer_z_order.index(key) + 1
    return LayerRow(
        key,
        "visualizer",
        visualizer_label(number, layer.name, layer.stem),
        layer.enabled,
        layer.locked,
    )


def layer_rows(session: TuningSession) -> tuple[LayerRow, ...]:
    """Every layer, front to back."""
    rows = (layer_row(session, key) for key in strip_row_keys(session))
    return tuple(row for row in rows if row is not None)


def row_name(session: TuningSession, key: str) -> str:
    """The layer's name, as ``LayerRow`` has it. Empty when it is gone."""
    row = layer_row(session, key)
    return "" if row is None else row.name


def is_text_key(key: str | None) -> bool:
    """True when a row key names a text layer rather than a layer."""
    return text_layer_id_of(key) is not None


def row_locked(session: TuningSession, key: str | None) -> bool:
    """Whether the layer or text a row key names has its own lock on."""
    row = layer_row(session, key)
    return row is not None and row.locked


def text_row_keys(session: TuningSession) -> tuple[str, ...]:
    """The text rows. Preset curation has none."""
    if is_preset_curation_mode(session.settings.editor_mode):
        return ()
    return tuple(text_layer_key(text_layer.id) for text_layer in session.text.text_layers)


def strip_row_keys(session: TuningSession) -> tuple[str, ...]:
    """Every layer, front to back. Preset curation has no text rows."""
    if is_preset_curation_mode(session.settings.editor_mode):
        return session.layer_z_order
    return tuple(key for key in session.layer_order if key != POST_FX_LINE)


def rows_like(session: TuningSession, key: str) -> tuple[str, ...]:
    """The rows of *key*'s type, which may have others between them. A selection,
    a paste, and Select all stay within one type."""
    return text_row_keys(session) if is_text_key(key) else session.layer_z_order


def listed_keys(session: TuningSession) -> tuple[str, ...]:
    """Every row of a list of the layers, front to back: the layers, the Post-FX
    line, and while split screen is on ``SPLIT_SCREEN``, just in front of the
    visualizers in it."""
    if is_preset_curation_mode(session.settings.editor_mode):
        return session.layer_z_order
    return arrangement(session.layer_order, session.split_group).listed()


def strip_line_row(session: TuningSession) -> int | None:
    """The strip row the Post-FX line is just above, which is one past the last
    when the line is at the bottom. None in preset curation, which has no line."""
    if is_preset_curation_mode(session.settings.editor_mode):
        return None
    return session.layer_order.index(POST_FX_LINE)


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
    layers, which moves the rows under it. A row that goes leaves the lane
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
