"""Keeps the numbers of **Text 1**, **Text 2**, ... running without a gap, and
those of **Card 1**, **Card 2**, ... on their own.

A name is only a label. Pages, undo, and the project file go by a layer's id,
which never changes. Names the user typed are left alone.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace

from cleave.config import RenderTextLayerConfig
from cleave.config_schema.render.overlays import (
    DEFAULT_RENDER_CARD_NAME,
    DEFAULT_RENDER_TEXT_LAYER_NAME,
)

_STEMS = (DEFAULT_RENDER_TEXT_LAYER_NAME, DEFAULT_RENDER_CARD_NAME)
_NUMBERED = re.compile(rf"({'|'.join(map(re.escape, _STEMS))}) (\d+)")


def _numbered(name: str) -> tuple[str, int] | None:
    """The word and number of a name Cleave gave, or None for a typed one."""
    match = _NUMBERED.fullmatch(name)
    return (match[1], int(match[2])) if match else None


def close_name_gap(
    layers: Sequence[RenderTextLayerConfig], removed: RenderTextLayerConfig
) -> list[RenderTextLayerConfig]:
    """*layers* with the numbers after that of *removed* moved down by one."""
    gap = _numbered(removed.name)
    numbers = [_numbered(layer.name) for layer in layers]
    if gap is None or gap in numbers:
        return list(layers)
    stem, gone = gap
    return [
        replace(layer, name=f"{stem} {number[1] - 1}")
        if number is not None and number[0] == stem and number[1] > gone
        else layer
        for layer, number in zip(layers, numbers)
    ]


def restored_name(current: str, before: str) -> str:
    """The name undo gives a layer that was called *before*: that one when both
    are numbered, else *current*, since undo does not cover typed names."""
    if _numbered(current) is None or _numbered(before) is None:
        return current
    return before
