"""Cut-type staging for timeline presets (persisted under timeline.preset)."""

from __future__ import annotations

from typing import Literal

TimelinePresetTimelineCuts = Literal["none", "all soft", "all hard", "by song marker"]

DEFAULT_TIMELINE_PRESET_TIMELINE_CUTS: TimelinePresetTimelineCuts = "by song marker"

TIMELINE_PRESET_TIMELINE_CUTS_OPTIONS: tuple[TimelinePresetTimelineCuts, ...] = (
    "none",
    "all soft",
    "all hard",
    "by song marker",
)


def timeline_preset_timeline_cuts_display(
    cuts: TimelinePresetTimelineCuts,
) -> str:
    if cuts in TIMELINE_PRESET_TIMELINE_CUTS_OPTIONS:
        return cuts
    return DEFAULT_TIMELINE_PRESET_TIMELINE_CUTS
