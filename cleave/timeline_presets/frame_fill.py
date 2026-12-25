"""How much of the frame Generate's new presets may cover together."""

from __future__ import annotations

from typing import Literal

FrameFill = Literal["airy", "balanced", "full", "anything"]

DEFAULT_TIMELINE_PRESET_FRAME_FILL: FrameFill = "balanced"

TIMELINE_PRESET_FRAME_FILL_OPTIONS: tuple[FrameFill, ...] = (
    "airy",
    "balanced",
    "full",
    "anything",
)


def timeline_preset_frame_fill_display(frame_fill: FrameFill) -> str:
    """The dialog label for *frame_fill*; an unknown one shows the default's."""
    if frame_fill in TIMELINE_PRESET_FRAME_FILL_OPTIONS:
        return frame_fill
    return DEFAULT_TIMELINE_PRESET_FRAME_FILL
