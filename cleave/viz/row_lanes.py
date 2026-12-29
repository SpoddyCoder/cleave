"""Every layer row's clips, whoever placed them.

A layer that follows its stem has clips where the stem plays, worked out here
and never stored. Any other layer has its own, in ``timeline.lanes``. Ask here
to read a row; write ``timeline.lanes`` only for a row that has its own.

When a layer that follows its stem changes preset on each clip, its preset list
is dealt onto the stem's clips here too, in order, and never stored on them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from cleave.timeline import (
    SlotCue,
    TimelineLane,
    copy_lane,
    deal_lane_presets,
    lane_blend_at,
    lane_role_at,
    phased_bar_times,
    whole_song_lane,
)

if TYPE_CHECKING:
    from cleave.viz.session import TuningSession


@dataclass(frozen=True)
class RowLane:
    """A row's clips. ``derived`` marks ones Cleave placed, from the stem or
    for the whole song, rather than the row's own."""

    lane: TimelineLane
    derived: bool


def _stem_lanes(session: TuningSession, *, enabled: bool) -> dict[str, TimelineLane]:
    """The stem lanes of every layer that is on, or of every one that is off.

    Layers that are on keep the frame from going dark between them, and one
    with its own clips still counts, so taking a row over never moves another
    row's clips. One that is off cannot, so its lane is where its own stem
    plays.
    """
    signals = session.signals
    if signals is None:
        return {}
    timeline = session.timeline
    cache = session.stem_presence if enabled else session.off_stem_presence
    return cache.lanes(
        signals,
        {
            name: session.layers[name].stem
            for name in session.layer_z_order
            if session.layers[name].enabled == enabled
        },
        bar_times=phased_bar_times(
            signals.downbeat_times,
            signals.beat_times,
            timeline.bar_phase_offset,
        ),
        marker_times=tuple(session.song_markers.times),
        silent_stems=session.silent_stems,
        sensitivity=timeline.stem_sensitivity,
        hold_bars=timeline.stem_hold_bars,
        hold_sec=timeline.stem_hold_sec,
        snap=timeline.stem_snap,
        never_dark=enabled,
    )


def row_lane(session: TuningSession, slot: str) -> TimelineLane:
    """*slot*'s clips: its own, or where its stem plays while it follows it."""
    if session.layers[slot].follow_stem:
        return stem_lane(session, slot)
    return session.timeline.lanes[slot]


def stem_lane(session: TuningSession, slot: str) -> TimelineLane:
    """The clips Cleave places on *slot* while it follows its stem.

    One clip for the whole song when there is no analysis, or when the full
    mix drives the layer. Its switch, solo, and an audition change what is
    drawn, not this. A layer whose presets change on each clip has its list on
    the stem's clips, in order; clips past the end of the list hold none, and
    play on with the last preset.
    """
    layer = session.layers[slot]
    lane = _stem_lanes(session, enabled=layer.enabled).get(slot) or whole_song_lane()
    if layer.preset_switching != "on" or layer.preset_switching_trigger != "timeline":
        return lane
    return _dealt_lane(session, slot, lane)


def _dealt_lane(session: TuningSession, slot: str, lane: TimelineLane) -> TimelineLane:
    """*lane* with the layer's preset list on its clips, kept until either changes."""
    entries = session.layers[slot].preset_list
    cached = session.dealt_lanes.get(slot)
    if cached is not None and cached[0] == lane and cached[1] == entries:
        return cached[2]
    dealt = deal_lane_presets(lane, entries)
    session.dealt_lanes[slot] = (lane, list(entries), dealt)
    return dealt


def row_lanes(session: TuningSession) -> dict[str, RowLane]:
    """Every layer's clips, and whether Cleave placed them."""
    return {
        slot: RowLane(row_lane(session, slot), session.layers[slot].follow_stem)
        for slot in session.layer_z_order
    }


def take_lane(session: TuningSession, slot: str) -> TimelineLane:
    """*slot*'s take so far, for a slot in ``record_baseline``.

    It opens at the level the layer had when the take reached it, with the
    blend and role its clips hold there. Presses carry neither, as in the clips
    the take leaves behind.
    """
    timeline = session.timeline
    start = timeline.record_slot_start_sec.get(slot, timeline.record_start_sec) or 0.0
    clips = row_lane(session, slot)
    opening = SlotCue(
        t=0.0,
        level=timeline.record_baseline[slot],
        blend=lane_blend_at(clips, start),
        role=lane_role_at(clips, start),
    )
    return TimelineLane(
        baseline=opening.level,
        cues=[opening, *timeline.record_buffer.get(slot, [])],
    )


def playing_lane(session: TuningSession, slot: str) -> TimelineLane:
    """The lane that drives the picture: the take while one records over the
    row, else the row's clips."""
    if session.timeline.in_take(slot):
        return take_lane(session, slot)
    return row_lane(session, slot)


def give_own_clips(session: TuningSession, slot: str, lane: TimelineLane) -> None:
    """Make *lane* the row's own clips, so it no longer follows its stem."""
    session.timeline.lanes[slot] = copy_lane(lane)
    session.layers[slot].follow_stem = False


def follow_again(session: TuningSession, slot: str) -> None:
    """Drop the row's own clips, so it follows its stem."""
    session.timeline.lanes.pop(slot, None)
    session.layers[slot].follow_stem = True


def any_row_follows(session: TuningSession) -> bool:
    """Whether the stem settings place any row's clips."""
    return any(layer.follow_stem for layer in session.layers.values())
