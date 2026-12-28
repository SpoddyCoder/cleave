"""Keeps the numbers of **Text 1**, **Text 2**, ... running without a gap.

A name is only a label. Pages, undo, and the project file go by a track's id,
which never changes. Names the user typed are left alone.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace

from cleave.config import RenderTextTrackConfig
from cleave.config_schema.render.overlays import DEFAULT_RENDER_TEXT_TRACK_NAME

_NUMBERED = re.compile(rf"{re.escape(DEFAULT_RENDER_TEXT_TRACK_NAME)} (\d+)")


def _number(name: str) -> int | None:
    match = _NUMBERED.fullmatch(name)
    return int(match[1]) if match else None


def close_name_gap(
    tracks: Sequence[RenderTextTrackConfig], removed: RenderTextTrackConfig
) -> list[RenderTextTrackConfig]:
    """*tracks* with the numbers after that of *removed* moved down by one."""
    gap = _number(removed.name)
    numbers = [_number(track.name) for track in tracks]
    if gap is None or gap in numbers:
        return list(tracks)
    return [
        replace(track, name=f"{DEFAULT_RENDER_TEXT_TRACK_NAME} {number - 1}")
        if number is not None and number > gap
        else track
        for track, number in zip(tracks, numbers)
    ]


def restored_name(current: str, before: str) -> str:
    """The name undo gives a track that was called *before*: that one when both
    are numbered, else *current*, since undo does not cover typed names."""
    if _number(current) is None or _number(before) is None:
        return current
    return before
