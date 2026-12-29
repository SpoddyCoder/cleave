"""Keeps the numbers of **Text 1**, **Text 2**, ... running without a gap.

A name is only a label. Pages, undo, and the project file go by a layer's id,
which never changes. Names the user typed are left alone.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace

from cleave.config import TextLayerConfig
from cleave.config_schema.text_layers import DEFAULT_TEXT_LAYER_NAME

_NUMBERED = re.compile(rf"{re.escape(DEFAULT_TEXT_LAYER_NAME)} (\d+)")


def _number(name: str) -> int | None:
    """The number of a name Cleave counts, or None for any other."""
    match = _NUMBERED.fullmatch(name)
    return int(match[1]) if match else None


def next_text_name(layers: Sequence[TextLayerConfig]) -> str:
    """One more than the highest number in use, so new texts count up in the
    order they are listed."""
    numbers = [_number(layer.name) or 0 for layer in layers]
    return f"{DEFAULT_TEXT_LAYER_NAME} {max(numbers, default=0) + 1}"


def close_name_gap(
    layers: Sequence[TextLayerConfig], removed: TextLayerConfig
) -> list[TextLayerConfig]:
    """*layers* with the numbers after that of *removed* moved down by one."""
    gap = _number(removed.name)
    numbers = [_number(layer.name) for layer in layers]
    if gap is None or gap in numbers:
        return list(layers)
    return [
        replace(layer, name=f"{DEFAULT_TEXT_LAYER_NAME} {number - 1}")
        if number is not None and number > gap
        else layer
        for layer, number in zip(layers, numbers)
    ]


def restored_name(current: str, before: str) -> str:
    """The name undo gives a layer that was called *before*: that one when both
    are numbered, else *current*, since undo does not cover typed names."""
    if _number(current) is None or _number(before) is None:
        return current
    return before
