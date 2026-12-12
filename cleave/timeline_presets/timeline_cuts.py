"""Cut-type staging for timeline presets (persisted under timeline.preset)."""

from __future__ import annotations

from typing import Literal

from cleave.cut_types import CutType

TimelinePresetTimelineCuts = Literal["none", "all soft", "all hard", "by song marker"]

DEFAULT_TIMELINE_PRESET_TIMELINE_CUTS: TimelinePresetTimelineCuts = "all soft"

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


def timeline_cuts_given(
    cuts: TimelinePresetTimelineCuts,
    *,
    has_song_markers: bool,
) -> tuple[CutType, ...]:
    """The fading cut types this choice gives generated clip edges."""
    if cuts == "all soft":
        return ("soft",)
    if cuts == "all hard":
        return ("hard",)
    if cuts == "by song marker":
        return ("hard", "soft") if has_song_markers else ("soft",)
    return ()
