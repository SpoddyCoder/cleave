"""Arrangement-mode staging for timeline presets (persisted under timeline.preset)."""

from __future__ import annotations

from typing import Literal

# Matches the layout mode Generate sets: "stack" with split screen off, "split"
# with it on.
TimelinePresetMode = Literal["stack", "split"]

DEFAULT_TIMELINE_PRESET_MODE: TimelinePresetMode = "stack"

TIMELINE_PRESET_MODE_OPTIONS: tuple[TimelinePresetMode, ...] = (
    "stack",
    "split",
)


def timeline_preset_mode_display(mode: TimelinePresetMode) -> str:
    """What the dialog calls *mode*, under **arrange as**."""
    return "split screen" if mode == "split" else "layered"
