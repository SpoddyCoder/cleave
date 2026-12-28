"""A take gives back the clips at its edges as they were."""

from __future__ import annotations

import pygame
import pytest

from cleave.preset_list_entry import PresetListEntry
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.layer_visibility import build_record_punch_cues
from tests.support.timeline import make_timeline_controls
from tests.support.viz import keydown

A = PresetListEntry(path="/tmp/a.milk")
B = PresetListEntry(path="/tmp/b.milk")
CLIP = [
    SlotCue(t=10.0, level=0.6, blend="add", role="lead", cut="soft", preset=A),
    SlotCue(t=20.0, level=0.0, cut="hard"),
]
TOUCHING = [
    SlotCue(t=5.0, level=1.0, blend="add", preset=A),
    SlotCue(t=10.0, level=1.0, blend="add", preset=B, recast=True),
    SlotCue(t=20.0, level=0.0),
]


def _punched(cues, baseline, start, stop, *presses, duration=60.0):
    _, session, *_ = make_timeline_controls(
        slots=("layer_1",), lanes={"layer_1": TimelineLane(0.0, list(cues))}
    )
    tl = session.timeline
    tl.record_baseline = {"layer_1": baseline}
    tl.record_slot_start_sec = {"layer_1": start}
    tl.record_buffer = {"layer_1": list(presses)}
    build_record_punch_cues(session, start, stop, duration_sec=duration)
    assert tl.lanes["layer_1"].baseline == 0.0
    return tl.lanes["layer_1"].cues


@pytest.mark.parametrize(
    ("cues", "baseline", "start", "stop"),
    [
        (CLIP, 0.6, 10.0, 15.0),
        # The beat a generated cue sits on differs in the last decimals.
        (CLIP, 0.6, 10.0 - 4e-7, 15.0),
        (CLIP, 0.6, 10.0 + 4e-7, 15.0),
        (CLIP, 0.6, 12.0, 15.0),
        (CLIP, 0.6, 12.0, 20.0),
        (CLIP, 0.0, 20.0, 25.0),
        (CLIP, 0.0, 5.0, 10.0),
        (CLIP, 0.0, 5.0, 10.0 - 4e-7),
        (TOUCHING, 1.0, 10.0, 15.0),
        (TOUCHING, 1.0, 7.0, 10.0),
    ],
)
def test_a_take_with_no_presses_changes_nothing(cues, baseline, start, stop) -> None:
    assert _punched(cues, baseline, start, stop) == cues


def test_a_clip_resumes_with_its_look_after_the_take_turns_it_off() -> None:
    off = SlotCue(t=13.0, level=0.0)
    # Its start is still there, with its preset, so the rest holds none.
    assert _punched(CLIP, 0.6, 10.0, 15.0, off) == [
        CLIP[0],
        off,
        SlotCue(t=15.0, level=0.6, blend="add", role="lead"),
        CLIP[1],
    ]


def test_a_clip_keeps_its_preset_when_the_take_records_over_its_start() -> None:
    cues = _punched(CLIP, 0.0, 5.0, 15.0)
    assert cues == [
        SlotCue(t=15.0, level=0.6, blend="add", role="lead", cut="soft", preset=A),
        CLIP[1],
    ]


def test_a_layer_held_on_into_the_next_clip_still_changes_preset_there() -> None:
    cues = _punched(CLIP, 0.0, 5.0, 10.0, SlotCue(t=7.0, level=0.6))
    assert [(cue.t, cue.preset, cue.recast) for cue in cues] == [
        (7.0, None, False),
        (10.0, A, True),
        (20.0, None, False),
    ]


def test_a_press_at_the_start_replaces_the_clips_start() -> None:
    cues = _punched(CLIP, 0.6, 10.0, 15.0, SlotCue(t=10.0, level=0.0))
    assert [(cue.t, cue.level, cue.preset) for cue in cues] == [
        (15.0, 0.6, A),
        (20.0, 0.0, None),
    ]


def test_a_hold_pressed_as_the_take_stops_stays() -> None:
    hold = SlotCue(t=15.0, level=0.6, anchor=True)
    assert hold in _punched([SlotCue(t=10.0, level=0.6)], 0.6, 12.0, 15.0, hold)


def test_a_take_to_the_song_end_gives_nothing_back() -> None:
    cues = [SlotCue(t=10.0, level=1.0, preset=A)]
    assert _punched(cues, 0.0, 5.0, 60.0) == []


def test_record_and_stop_on_a_clips_start_keeps_the_clip() -> None:
    lane = TimelineLane(0.0, list(CLIP))
    controls, session, *_ = make_timeline_controls(
        slots=("layer_1",),
        lanes={"layer_1": lane},
        armed_slots={"layer_1"},
        position_sec=10.1,
        beat_times=tuple(float(t) for t in range(60)),
    )
    session.timeline.placement_snap = "beat"
    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.record_start_sec == 10.0
    controls.playback.player.seek(15.0)
    controls.handle_keydown(keydown(pygame.K_r))
    assert not session.timeline.recording
    assert session.timeline.lanes["layer_1"] == lane
