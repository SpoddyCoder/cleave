"""The fades timeline clip edges use under the current Layout."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cleave.timeline import TimelineFadeGroup

if TYPE_CHECKING:
    from cleave.viz.session import TimelineFadeGroupRuntime, TuningSession


def _fade_group(group: TimelineFadeGroupRuntime, *, split: bool) -> TimelineFadeGroup:
    return TimelineFadeGroup(
        enabled=group.enabled and not split,
        fade_in=group.fade_in,
        fade_out=group.fade_out,
        crossfade=group.crossfade,
    )


def clip_fade_groups(
    session: TuningSession,
) -> tuple[TimelineFadeGroup, TimelineFadeGroup]:
    """The hard and soft cut fades, both off while the Layout is split.

    Split steps on the cut, and the Regions wipe does the animating: a fade
    would leave the wipe moving a region that is close to black.
    """
    tl = session.timeline
    split = session.layout.split
    return (
        _fade_group(tl.hard_cut_fades, split=split),
        _fade_group(tl.soft_cut_fades, split=split),
    )
