"""Arrangement-mode staging for timeline presets (persisted under timeline.preset)."""

from __future__ import annotations

from typing import Literal

# Matches the Layout mode Generate sets: stacked layers, or split regions.
TimelinePresetMode = Literal["stack", "split"]

DEFAULT_TIMELINE_PRESET_MODE: TimelinePresetMode = "stack"

TIMELINE_PRESET_MODE_OPTIONS: tuple[TimelinePresetMode, ...] = (
    "stack",
    "split",
)


def timeline_preset_mode_display(mode: TimelinePresetMode) -> str:
    return mode if mode in TIMELINE_PRESET_MODE_OPTIONS else DEFAULT_TIMELINE_PRESET_MODE
