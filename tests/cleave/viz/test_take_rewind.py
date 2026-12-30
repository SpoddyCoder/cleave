"""Seeking during a take: back means "redo from here", forward fills.

One Undo then restores every row, with the edits made along the way.
"""

from __future__ import annotations

from collections.abc import Callable

import pygame
import pytest

from cleave.preset_list_entry import PresetListEntry
from cleave.song_markers import SongMarker
from cleave.timeline import SlotCue, TimelineLane, lane_level_at
from cleave.viz.edit_history import TAKE_KEEPS_PRESETS_TEXT
from cleave.viz.layer_visibility import effective_layer_enabled
from cleave.viz.strip_rows import strip_row_keys
from tests.support.timeline_strip import ComposedStrip

ONE, TWO = "layer_1", "layer_2"
KEYS = {ONE: pygame.K_1, TWO: pygame.K_2}
# On from 10 to 20 and from 60 to 100 seconds.
CLIPS = TimelineLane(
    0.0,
    [SlotCue(10.0, 1.0), SlotCue(20.0, 0.0), SlotCue(60.0, 1.0), SlotCue(100.0, 0.0)],
)


class Take(ComposedStrip):
    """Two rows with the same clips, and a take started on the armed ones."""

    def __init__(self, *armed: str, at: float) -> None:
        super().__init__()
        self.timeline = self.session.timeline
        self.timeline.placement_snap = "off"
        self.timeline.marker_snap = False
        for slot in (ONE, TWO):
            self.timeline.lanes[slot] = CLIPS
        self.timeline.armed_slots = set(armed)
        self.play_to(at)
        self.key(pygame.K_r)
        assert self.timeline.recording

    def play_to(self, t_sec: float) -> None:
        self.controls.playback.player.seek(t_sec)

    def press(self, slot: str, t_sec: float) -> None:
        self.play_to(t_sec)
        self.key(KEYS[slot])

    def arm(self, slot: str) -> None:
        """Arm or disarm *slot*."""
        self.strip.toggle_arm_row(strip_row_keys(self.session).index(slot))

    def stop(self, t_sec: float | None = None) -> None:
        if t_sec is not None:
            self.play_to(t_sec)
        self.key(pygame.K_r)
        assert not self.timeline.recording

    def said(self) -> str | None:
        message = self.controls.notification_active().message
        self.controls.dismiss_notification()
        return message or None

    def on(self, slot: str) -> list[tuple[float, bool]]:
        """When *slot*'s clips start and end."""
        return [(cue.t, cue.level > 0.0) for cue in self.timeline.lanes[slot].cues]


def _same_after(lane: TimelineLane, stop: float) -> bool:
    return all(
        lane_level_at(lane, t) == lane_level_at(CLIPS, t)
        for t in (stop + 0.01, *(s for s in range(120) if s > stop))
    )


def test_rewinding_drops_the_presses_from_there_on() -> None:
    take = Take(ONE, at=25.0)
    take.press(ONE, 30.0)
    take.press(ONE, 35.0)
    take.press(ONE, 40.0)
    take.play_to(45.0)
    take.strip.seek_to(33.0)
    # It goes on from the level the take had there.
    assert effective_layer_enabled(take.session, ONE, 33.0)
    take.press(ONE, 38.0)
    take.stop(50.0)
    assert take.on(ONE) == [
        (10.0, True),
        (20.0, False),
        (30.0, True),
        (38.0, False),
        (60.0, True),
        (100.0, False),
    ]


def test_stopping_after_a_rewind_leaves_the_old_clips_beyond_it() -> None:
    take = Take(ONE, at=55.0)
    take.press(ONE, 56.0)
    take.press(ONE, 70.0)
    take.play_to(110.0)
    take.strip.seek_to(58.0)
    take.stop()
    assert take.on(ONE) == [
        (10.0, True),
        (20.0, False),
        (56.0, True),
        (58.0, False),
        (60.0, True),
        (100.0, False),
    ]


@pytest.mark.parametrize("armed_during", [False, True])
def test_rewinding_past_a_rows_start_opens_it_at_its_old_clips(armed_during) -> None:
    take = Take(TWO if armed_during else ONE, at=25.0)
    if armed_during:
        take.play_to(30.0)
        take.arm(ONE)
    take.press(ONE, 35.0)
    take.play_to(40.0)
    take.strip.seek_to(15.0)
    assert take.timeline.record_slot_start_sec[ONE] == 15.0
    assert take.timeline.record_buffer[ONE] == []
    assert effective_layer_enabled(take.session, ONE, 15.0)
    # The old clip is recorded over: the row holds until it is pressed.
    take.press(ONE, 24.0)
    take.stop(30.0)
    assert take.on(ONE) == [
        (10.0, True),
        (24.0, False),
        (60.0, True),
        (100.0, False),
    ]


def test_a_rewind_to_between_two_starts_moves_only_the_later_one() -> None:
    take = Take(ONE, at=25.0)
    take.play_to(40.0)
    take.arm(TWO)
    take.play_to(50.0)
    take.strip.seek_to(30.0)
    assert take.timeline.record_slot_start_sec == {ONE: 25.0, TWO: 30.0}


def test_a_row_disarmed_before_the_rewind_keeps_its_recording() -> None:
    take = Take(ONE, TWO, at=25.0)
    take.press(ONE, 30.0)
    take.press(TWO, 30.5)
    take.play_to(40.0)
    take.arm(ONE)
    recorded = take.timeline.lanes[ONE]
    assert (30.0, True) in take.on(ONE) and (40.0, False) in take.on(ONE)
    take.strip.seek_to(22.0)
    take.stop(26.0)
    assert take.timeline.lanes[ONE] == recorded
    assert take.timeline.lanes[TWO] == CLIPS


def test_a_row_armed_after_a_rewind_changes_nothing_past_the_stop() -> None:
    take = Take(ONE, at=25.0)
    take.play_to(110.0)
    take.strip.seek_to(30.0)
    take.arm(TWO)
    take.press(TWO, 35.0)
    take.stop(40.0)
    assert take.on(TWO)[2:4] == [(35.0, True), (40.0, False)]
    for slot in (ONE, TWO):
        assert _same_after(take.timeline.lanes[slot], 40.0)


def test_skipping_forward_holds_what_each_row_shows() -> None:
    take = Take(ONE, TWO, at=25.0)
    take.press(ONE, 30.0)
    take.strip.seek_to(110.0)
    take.stop()
    # One is held on across the gap at 100, and Two off across its clip.
    assert take.on(ONE) == [(10.0, True), (20.0, False), (30.0, True), (110.0, False)]
    assert take.on(TWO) == [(10.0, True), (20.0, False)]


def test_skipping_forward_fills_again_after_a_rewind() -> None:
    take = Take(ONE, at=25.0)
    take.press(ONE, 30.0)
    take.strip.seek_to(90.0)
    take.press(ONE, 91.0)
    take.strip.seek_to(40.0)
    take.press(ONE, 45.0)
    take.strip.seek_to(80.0)
    take.stop()
    assert take.on(ONE) == [
        (10.0, True),
        (20.0, False),
        (30.0, True),
        (45.0, False),
        (80.0, True),
        (100.0, False),
    ]


def test_a_press_snapped_ahead_survives_skipping_forward() -> None:
    take = Take(ONE, at=24.0)
    take.timeline.placement_snap = "bar"
    take.strip._bar_times = tuple(float(t) for t in range(0, 120, 4))
    take.press(ONE, 31.0)
    take.strip.seek_to(50.0)
    take.stop(52.0)
    assert (32.0, True) in take.on(ONE)


def _marker(take: Take, t_sec: float) -> None:
    take.session.song_markers.markers = [SongMarker(time=0.0), SongMarker(time=t_sec)]
    marker = take.session.song_markers.times.index(t_sec)
    take.controls.seek_to(take.session.song_markers.times[marker])


_SEEKS: dict[str, Callable[[Take, float], None]] = {
    "strip": lambda take, t: take.strip.seek_to(t),
    "time readout": lambda take, t: take.controls.transport._commit_time(f"0:{t:02.0f}"),
    "bar step": lambda take, t: take.controls.do_seek(
        t - take.controls.playhead_sec()
    ),
    "marker": _marker,
}


@pytest.mark.parametrize("seek", _SEEKS.values(), ids=_SEEKS)
def test_every_seek_reaches_the_take(seek) -> None:
    take = Take(ONE, at=25.0)
    take.press(ONE, 30.0)
    take.press(ONE, 35.0)
    take.play_to(45.0)
    seek(take, 33.0)
    assert take.controls.playhead_sec() == 33.0
    assert take.timeline.record_buffer[ONE] == [SlotCue(30.0, 1.0)]
    seek(take, 22.0)
    assert take.timeline.record_buffer[ONE] == []
    assert take.timeline.record_slot_start_sec[ONE] == 22.0


def test_a_press_just_after_a_rewind_is_kept_with_tap_latency_set() -> None:
    take = Take(ONE, at=40.0)
    take.controls.playback.player.set_tap_latency_sec(0.2)
    take.play_to(50.0)
    take.strip.seek_to(30.0)
    take.press(ONE, 30.1)
    take.stop(35.0)
    assert (30.0, True) in take.on(ONE)


def test_a_take_that_stops_before_its_start_changes_nothing() -> None:
    take = Take(ONE, at=25.0)
    take.controls.playback.player.set_tap_latency_sec(0.2)
    take.strip.seek_to(15.0)
    take.stop()
    assert take.timeline.lanes[ONE] == CLIPS
    assert not take.controls.edit_history.can_undo


def test_a_text_layer_moved_mid_take_joins_its_undo_step() -> None:
    take = Take(ONE, at=25.0)
    text = take.controls.text_layers.layer("text_1")
    before = text.look().placement
    take.press(ONE, 30.0)
    text.set_number("x", 0.3)
    assert text.look().placement != before
    take.press(ONE, 35.0)
    take.stop(40.0)
    assert take.on(ONE)[2:4] == [(30.0, True), (35.0, False)]
    history = take.controls.edit_history
    assert history.undo() == "Record take"
    assert take.timeline.lanes[ONE] == CLIPS
    assert text.look().placement == before
    assert not history.can_undo


def test_preset_lists_wait_until_the_take_stops() -> None:
    take = Take(ONE, at=25.0)
    presets = take.session.layers[ONE].preset_list
    entries = [PresetListEntry(path=f"/tmp/{name}.milk") for name in "ab"]
    presets[:] = entries
    take.press(ONE, 30.0)
    take.said()
    lists = take.controls.preset_list
    for edit in (
        lambda: lists.remove(ONE, 0),
        lambda: lists.move_item(ONE, 0, 1),
        lambda: lists.enter_move_mode(ONE, 0),
        lambda: lists.prompt_clear(ONE),
        lambda: take.controls.layer_mutations._apply_preset_switching_trigger(
            ONE, "timeline"
        ),
    ):
        edit()
        assert take.said() == TAKE_KEEPS_PRESETS_TEXT
        assert presets == entries
        assert lists.move_mode_preset is None
        assert take.session.layers[ONE].preset_switching_trigger != "timeline"
    take.press(ONE, 35.0)
    take.stop(40.0)
    assert take.on(ONE)[2:4] == [(30.0, True), (35.0, False)]


def test_a_move_the_take_cut_short_cannot_end_it() -> None:
    take = Take(ONE, at=25.0)
    take.stop(26.0)
    take.session.layers[ONE].preset_list[:] = [
        PresetListEntry(path=f"/tmp/{name}.milk") for name in "ab"
    ]
    for finish in ("confirm_move_mode", "cancel_move_mode"):
        take.controls.preset_list.enter_move_mode(ONE, 0)
        take.play_to(25.0)
        take.key(pygame.K_r)
        getattr(take.controls.preset_list, finish)()
        assert take.controls.edit_history.pending
        take.press(ONE, 30.0)
        take.stop(40.0)
        assert take.controls.edit_history.undo() == "Record take"
