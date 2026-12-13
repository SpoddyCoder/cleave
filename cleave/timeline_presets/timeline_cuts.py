"""Cut-type staging for timeline presets (persisted under timeline.preset)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from cleave.cut_types import CutType

TimelinePresetTimelineCuts = Literal[
    "none", "all soft", "by song marker", "mostly soft", "all hard"
]

DEFAULT_TIMELINE_PRESET_TIMELINE_CUTS: TimelinePresetTimelineCuts = "all soft"

# Low to high: how many clip edges are hard.
TIMELINE_PRESET_TIMELINE_CUTS_OPTIONS: tuple[TimelinePresetTimelineCuts, ...] = (
    "none",
    "all soft",
    "by song marker",
    "mostly soft",
    "all hard",
)

# What a song with no song markers offers in place of by song marker.
_WITHOUT_MARKERS: TimelinePresetTimelineCuts = "mostly soft"


def timeline_preset_timeline_cuts_display(
    cuts: TimelinePresetTimelineCuts,
) -> str:
    if cuts in TIMELINE_PRESET_TIMELINE_CUTS_OPTIONS:
        return cuts
    return DEFAULT_TIMELINE_PRESET_TIMELINE_CUTS


def timeline_cuts_offered(
    has_song_markers: bool,
) -> tuple[TimelinePresetTimelineCuts, ...]:
    """The cut types Generate offers: by song marker only when there are markers."""
    if has_song_markers:
        return TIMELINE_PRESET_TIMELINE_CUTS_OPTIONS
    return tuple(c for c in TIMELINE_PRESET_TIMELINE_CUTS_OPTIONS if c != "by song marker")


def timeline_cuts_current(
    cuts: TimelinePresetTimelineCuts,
    offered: Sequence[TimelinePresetTimelineCuts],
) -> TimelinePresetTimelineCuts:
    """The dialog's starting cut type: *cuts*, or its stand-in when not offered."""
    if cuts in offered:
        return cuts
    return _WITHOUT_MARKERS if _WITHOUT_MARKERS in offered else offered[0]


def timeline_cuts_given(cuts: TimelinePresetTimelineCuts) -> tuple[CutType, ...]:
    """The fading cut types this choice gives generated clip edges."""
    if cuts == "all soft":
        return ("soft",)
    if cuts == "all hard":
        return ("hard",)
    if cuts in ("by song marker", "mostly soft"):
        return ("hard", "soft")
    return ()
