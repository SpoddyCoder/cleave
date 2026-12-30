"""The one order of a project's layers, front to back, with the Post-FX line in it.

Each entry is a row key: a visualizer's slot, or ``text_layer:<id>``. One more,
:data:`POST_FX_LINE`, parts the layers above it, which Post-FX and the Washout
Guards leave alone, from those below, which are the picture they work on.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

# The line's key, and its id and type in the project file.
POST_FX_LINE = "post_fx"

_TEXT_LAYER_PREFIX = "text_layer:"


def text_layer_key(layer_id: str) -> str:
    return f"{_TEXT_LAYER_PREFIX}{layer_id}"


def text_layer_id_of(key: str | None) -> str | None:
    """The id of the text layer *key* names, or None for any other key."""
    if key is None or not key.startswith(_TEXT_LAYER_PREFIX):
        return None
    return key[len(_TEXT_LAYER_PREFIX) :]


def is_visualizer_key(key: str) -> bool:
    return key != POST_FX_LINE and text_layer_id_of(key) is None


def visualizer_slots(order: Iterable[str]) -> tuple[str, ...]:
    """The visualizers in *order*, front to back."""
    return tuple(key for key in order if is_visualizer_key(key))


def complete_layer_order(order: Iterable[str], text_ids: Iterable[str]) -> list[str]:
    """*order* with what it leaves out: text layers go in front of everything,
    and the line in front of the first visualizer."""
    full = list(order)
    missing = [key for key in map(text_layer_key, text_ids) if key not in full]
    full[:0] = missing
    if POST_FX_LINE not in full:
        first = next(
            (index for index, key in enumerate(full) if is_visualizer_key(key)),
            len(full),
        )
        full.insert(first, POST_FX_LINE)
    return full


def moved_among(order: Sequence[str], like: Sequence[str], key: str, target: int) -> list[str]:
    """*order* with *key* at *target* among *like*, the part of the order that
    counts as places: all of it, or the visualizers alone. It lands next to the
    entry now there, on the far side, and every other one keeps its place."""
    index = like.index(key)
    if target == index:
        return list(order)
    passed = like[target]
    moved = [other for other in order if other != key]
    at = moved.index(passed)
    moved.insert(at + 1 if target > index else at, key)
    return moved
