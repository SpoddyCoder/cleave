"""The clip fades and glide with split screen on or off, in seconds of this song."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cleave.song_length import song_length_seconds
from cleave.timeline import TimelineFadeGroup

if TYPE_CHECKING:
    from cleave.song_tempo import SongTempo
    from cleave.viz.session import TimelineFadeGroupRuntime, TuningSession


def _fade_group(
    group: TimelineFadeGroupRuntime, tempo: SongTempo, *, split: bool
) -> TimelineFadeGroup:
    return TimelineFadeGroup(
        enabled=group.enabled and not split,
        fade_in=song_length_seconds(group.fade_in, group.fade_unit, tempo),
        fade_out=song_length_seconds(group.fade_out, group.fade_unit, tempo),
        crossfade=group.crossfade,
    )


def clip_fade_groups(
    session: TuningSession, slot: str
) -> tuple[TimelineFadeGroup, TimelineFadeGroup]:
    """The hard and soft cut fades of *slot*'s clips, both off while it is in the split.

    Split steps on the cut, and the Regions wipe does the animating: a fade
    would leave the wipe moving a region that is close to black.
    """
    tl = session.timeline
    tempo = session.song_tempo
    split = session.layer_in_split(slot)
    return (
        _fade_group(tl.hard_cut_fades, tempo, split=split),
        _fade_group(tl.soft_cut_fades, tempo, split=split),
    )


def clip_glide_seconds(session: TuningSession) -> float:
    """How long an opacity change between two touching clips takes."""
    tl = session.timeline
    return song_length_seconds(tl.glide, tl.glide_unit, session.song_tempo)
