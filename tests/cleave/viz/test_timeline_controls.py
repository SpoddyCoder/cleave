"""Unit tests for timeline panel keyboard controls."""

from __future__ import annotations

from pathlib import Path

import pygame
import pytest

from cleave.viz.clip_selection import ClipSelection
from cleave.config_schema.layers import DEFAULT_LAYER_SLOTS
from tests.support.confirm import confirm
from tests.support.config import TEST_LAYER_STEMS
from cleave.stems import FOUR_STEM_NAMES
from cleave.timeline import (
    SlotCue,
    TimelineFadeGroup,
    TimelineLane,
    canonicalize,
    copy_lane,
    empty_lane,
    lane_level_at,
    lane_level_breakpoints,
)
from cleave.viz.controls import SEEK_SHORT, TuningControls
from cleave.viz.session import LayerRuntime, TuningSession
from cleave.viz.layer_visibility import armed_recording_level, effective_layer_enabled
from cleave.viz.key_repeat import INITIAL_DELAY_SEC, SLOW_INTERVAL_SEC
from cleave.viz.timeline_controls import TimelineControls
from tests.support.viz import keydown, make_playlist, stub_playback_state
from tests.support.timeline import (
    make_lane,
    make_timeline_controls,
)


def _preset_lanes() -> dict[str, TimelineLane]:
    return {
        "layer_1": make_lane(True, (8.0, False)),
        "layer_2": make_lane(False, (8.0, True)),
        "layer_3": make_lane(True, (16.0, False)),
        "layer_4": make_lane(False, (16.0, True), (24.0, False)),
    }


def test_a_toggles_arm_on_focused_stem() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(focus_row=1)
    assert session.timeline.armed_slots == set()

    before = pygame.time.get_ticks()
    controls.handle_keydown(keydown(pygame.K_a))
    assert session.timeline.armed_slots == {"layer_2"}
    assert session.timeline.arm_flash_start_ms["layer_2"] >= before

    controls.handle_keydown(keydown(pygame.K_a))
    assert session.timeline.armed_slots == set()
    assert session.timeline.arm_flash_start_ms["layer_2"] >= before


def test_toggle_arm_row_focuses_and_arms_that_row() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(focus_row=0)
    controls.toggle_arm_row(1)
    assert session.timeline.focus_row == 1
    assert session.timeline.armed_slots == {"layer_2"}
    controls.toggle_arm_row(1)
    assert session.timeline.armed_slots == set()


def test_mouse_record_and_arm_blocked_when_locked() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
    )
    session.timeline.locked = True
    controls.toggle_record()
    controls.toggle_arm_row(1)
    assert session.timeline.recording is False
    assert session.timeline.armed_slots == {"layer_1"}
    assert session.timeline.focus_row == 1


def test_toggle_record_starts_and_stops_like_r() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
    )
    controls.toggle_record()
    assert session.timeline.recording is True
    controls.toggle_record()
    assert session.timeline.recording is False


def test_left_right_step_clips_when_not_recording() -> None:
    lanes = {
        "layer_1": make_lane(False, (4.0, True), (10.0, False), (16.0, True), (20.0, False)),
    }
    controls, session, _, _, seeks, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=2.0,
    )

    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 4.0
    assert seeks == []

    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 16.0

    controls.handle_keydown(keydown(pygame.K_LEFT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 4.0


def test_esc_exits_submenu_and_keeps_strip_open() -> None:
    controls, session, _, exit_calls, _, _ = make_timeline_controls()

    controls.handle_keydown(keydown(pygame.K_ESCAPE))
    assert exit_calls == [True]
    assert session.timeline.panel_open is True


def test_esc_while_recording_does_not_exit_submenu() -> None:
    controls, session, _, exit_calls, _, _ = make_timeline_controls(
        recording=True,
    )
    session.timeline.armed_slots = {"layer_1"}
    session.timeline.record_start_sec = 0.0

    controls.handle_keydown(keydown(pygame.K_ESCAPE))
    assert exit_calls == []
    assert session.timeline.panel_open is True


def test_space_toggles_pause() -> None:
    controls, _, _, _, _, _ = make_timeline_controls()
    playback = controls.playback

    assert playback.paused is False
    controls.handle_keydown(keydown(pygame.K_SPACE))
    assert playback.paused is True
    controls.handle_keydown(keydown(pygame.K_SPACE))
    assert playback.paused is False


def test_space_toggles_pause_when_locked() -> None:
    controls, session, _, _, _, _ = make_timeline_controls()
    session.timeline.locked = True
    playback = controls.playback

    assert playback.paused is False
    controls.handle_keydown(keydown(pygame.K_SPACE))
    assert playback.paused is True
    controls.handle_keydown(keydown(pygame.K_SPACE))
    assert playback.paused is False


def test_ctrl_space_blocked_when_locked() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
    )
    session.timeline.locked = True

    controls.handle_keydown(keydown(pygame.K_SPACE, mod=pygame.KMOD_CTRL))
    assert session.timeline.recording is False
    assert controls.playback.paused is False


def test_pause_leaves_visibility_to_the_timeline() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        position_sec=5.0,
        lanes={"layer_1": make_lane(False)},
    )

    controls.handle_keydown(keydown(pygame.K_SPACE))
    assert controls.playback.paused is True
    assert effective_layer_enabled(session, "layer_1", 5.0) is False
    assert session.timeline.override_slots == set()


def test_eye_on_a_timeline_row_takes_an_override_and_flips_it() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        lanes={"layer_2": make_lane(True)},
        position_sec=3.0,
    )
    controls.playback.paused = True

    controls.toggle_row_visibility(1)
    assert session.timeline.focus_row == 1
    assert session.timeline.override_slots == {"layer_2"}
    assert session.timeline.override_visible == {"layer_2": False}
    assert visibility_calls

    controls.toggle_row_visibility(1)
    assert session.timeline.override_visible == {"layer_2": True}
    assert session.timeline.lanes["layer_2"] == make_lane(True)


def test_toggle_row_visibility_flips_override_when_paused() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        position_sec=3.0, focus_row=0
    )
    controls.playback.paused = True
    session.timeline.override_slots = {"layer_2"}
    session.timeline.override_visible = {"layer_2": True}

    controls.toggle_row_visibility(1)
    assert session.timeline.focus_row == 1
    assert session.timeline.override_visible["layer_2"] is False
    controls.toggle_row_visibility(1)
    assert session.timeline.override_visible["layer_2"] is True
    assert visibility_calls == [True, True]


def test_num_key_5_toggles_fifth_layer_override() -> None:
    slots = tuple(f"layer_{i}" for i in range(1, 6))
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        slots=slots,
        position_sec=3.0,
    )
    session.timeline.override_slots = {"layer_4", "layer_5"}
    session.timeline.override_visible = {"layer_4": True, "layer_5": True}

    controls.handle_keydown(keydown(pygame.K_5))
    assert session.timeline.override_visible == {"layer_4": True, "layer_5": False}
    assert visibility_calls == [True]


def test_num_keys_beyond_layer_count_are_noop() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls()
    session.timeline.override_slots = set(DEFAULT_LAYER_SLOTS)
    session.timeline.override_visible = {slot: True for slot in DEFAULT_LAYER_SLOTS}

    controls.handle_keydown(keydown(pygame.K_5))
    assert session.timeline.override_visible == {
        slot: True for slot in DEFAULT_LAYER_SLOTS
    }
    assert visibility_calls == []


def test_row_visibility_toggleable_outside_a_take() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(armed_slots={"layer_1"})
    controls.playback.paused = True
    assert controls.row_visibility_toggleable(0) is False
    assert controls.row_visibility_toggleable(2) is True
    session.timeline.override_slots = {"layer_2"}
    assert controls.row_visibility_toggleable(1) is True
    assert controls.row_visibility_toggleable(7) is False

    controls.handle_keydown(keydown(pygame.K_r))
    assert controls.row_visibility_toggleable(0) is True
    assert controls.row_visibility_toggleable(1) is False


def test_toggle_override_holds_current_visibility_and_releases() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        lanes={"layer_2": make_lane(False)},
    )
    session.timeline.override_slots = {"layer_1"}
    session.timeline.override_visible = {"layer_1": False}

    controls.toggle_override("layer_2")
    assert session.timeline.override_slots == {"layer_1", "layer_2"}
    assert session.timeline.override_visible == {"layer_1": False, "layer_2": False}
    controls.toggle_override("layer_2")
    assert session.timeline.override_slots == {"layer_1"}
    assert session.timeline.override_visible == {"layer_1": False}
    assert visibility_calls == [True, True]


def test_toggle_override_blocked_while_recording() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(armed_slots={"layer_1"})
    controls.handle_keydown(keydown(pygame.K_r))

    controls.toggle_override("layer_2")
    assert session.timeline.override_slots == set()


def test_release_all_overrides() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls()
    controls.release_all_overrides()
    assert visibility_calls == []

    session.timeline.override_slots = {"layer_1", "layer_3"}
    session.timeline.override_visible = {"layer_1": False, "layer_3": True}
    controls.release_all_overrides()
    assert session.timeline.override_slots == set()
    assert session.timeline.override_visible == {}
    assert visibility_calls == [True]


def test_row_arm_available_follows_lock() -> None:
    controls, session, _, _, _, _ = make_timeline_controls()
    assert controls.row_arm_available(0) is True
    assert controls.row_arm_available(7) is False
    session.timeline.locked = True
    assert controls.row_arm_available(0) is False


def test_num_keys_take_an_override_without_writing_the_lane() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls()
    session.layers["layer_1"].enabled = True

    controls.handle_keydown(keydown(pygame.K_1))
    assert session.timeline.lanes == {slot: empty_lane() for slot in session.layer_z_order}
    assert session.timeline.override_slots == {"layer_1"}
    assert visibility_calls


def test_num_keys_toggle_override_visible_when_playing() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        lanes={"layer_1": make_lane(True)},
    )
    session.timeline.override_slots = {"layer_1"}
    session.timeline.override_visible = {"layer_1": True}

    controls.handle_keydown(keydown(pygame.K_1))
    assert session.timeline.override_visible["layer_1"] is False
    assert visibility_calls == [True]


def test_number_key_on_an_armed_row_waits_for_the_take() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=7.0,
    )
    controls.playback.paused = True

    controls.handle_keydown(keydown(pygame.K_1))
    assert session.timeline.override_slots == set()
    controls.handle_keydown(keydown(pygame.K_r))

    assert session.timeline.recording is True
    assert session.timeline.record_buffer == {}
    assert session.timeline.record_baseline == {"layer_1": 1.0}


def test_record_preserves_override() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
    )
    session.timeline.override_slots = {"layer_2", "layer_3"}
    session.timeline.override_visible = {"layer_2": False, "layer_3": False}
    session.solo_slot = "layer_2"

    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.override_slots == {"layer_2", "layer_3"}
    assert session.timeline.override_visible == {"layer_2": False, "layer_3": False}
    assert session.solo_slot == "layer_2"
    assert visibility_calls == [True]


def test_shift_enter_override_when_playing() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        focus_row=1,
        lanes={"layer_2": make_lane(False)},
    )

    controls.handle_keydown(keydown(pygame.K_RETURN, mod=pygame.KMOD_SHIFT))
    assert session.solo_slot is None
    assert session.timeline.override_slots == {"layer_2"}
    assert session.timeline.override_visible == {"layer_2": False}
    assert visibility_calls == [True]


def test_shift_enter_clears_override_on_same_focused_row() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(focus_row=1)
    session.timeline.override_slots = {"layer_2"}
    session.timeline.override_visible = {"layer_2": True}

    controls.handle_keydown(keydown(pygame.K_RETURN, mod=pygame.KMOD_SHIFT))
    assert session.timeline.override_slots == set()
    assert session.timeline.override_visible == {}
    assert visibility_calls == [True]


def test_shift_enter_override_when_paused() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        focus_row=1,
        lanes={"layer_2": make_lane(False)},
    )
    controls.playback.paused = True

    controls.handle_keydown(keydown(pygame.K_RETURN, mod=pygame.KMOD_SHIFT))
    assert session.timeline.override_slots == {"layer_2"}
    assert session.timeline.override_visible == {"layer_2": False}
    assert visibility_calls == [True]


def test_num_keys_toggle_override_when_paused() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        lanes={"layer_1": make_lane(True)},
    )
    controls.playback.paused = True
    session.timeline.override_slots = {"layer_1"}
    session.timeline.override_visible = {"layer_1": True}

    controls.handle_keydown(keydown(pygame.K_1))
    assert session.timeline.override_visible["layer_1"] is False
    assert visibility_calls == [True]


def test_shift_enter_ignored_when_recording() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        focus_row=1,
        armed_slots={"layer_1"},
    )
    session.timeline.override_slots = {"layer_2"}
    session.timeline.override_visible = {"layer_2": False}

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_RETURN, mod=pygame.KMOD_SHIFT))
    assert session.timeline.override_slots == {"layer_2"}
    assert session.timeline.override_visible == {"layer_2": False}
    assert visibility_calls == [True]


def test_shift_enter_does_not_set_session_solo_stem() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(focus_row=1)

    controls.handle_keydown(keydown(pygame.K_RETURN, mod=pygame.KMOD_SHIFT))
    assert session.solo_slot is None
    assert session.timeline.override_slots == {"layer_2"}


def test_multiple_override_stems() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        focus_row=0,
        lanes={"layer_1": make_lane(False), "layer_2": make_lane(False)},
    )

    controls.handle_keydown(keydown(pygame.K_RETURN, mod=pygame.KMOD_SHIFT))
    session.timeline.focus_row = 1
    controls.handle_keydown(keydown(pygame.K_RETURN, mod=pygame.KMOD_SHIFT))

    assert session.timeline.override_slots == {"layer_1", "layer_2"}
    assert session.timeline.override_visible == {"layer_1": False, "layer_2": False}
    assert visibility_calls == [True, True]


def test_shift_enter_does_not_arm_focused_row() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(focus_row=1)

    controls.handle_keydown(keydown(pygame.K_RETURN, mod=pygame.KMOD_SHIFT))
    assert session.timeline.override_slots == {"layer_2"}
    assert session.timeline.armed_slots == set()


def test_arrow_first_press_picks_by_direction_from_playhead() -> None:
    lanes = {
        "layer_1": make_lane(False, (4.0, True), (10.0, False), (16.0, True)),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=9.0,
    )
    controls.handle_keydown(keydown(pygame.K_LEFT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 4.0

    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=9.0,
    )
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 16.0


def test_arrows_step_clips_when_locked() -> None:
    lanes = {
        "layer_1": make_lane(False, (4.0, True), (10.0, False), (16.0, True)),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=2.0,
    )
    session.timeline.locked = True
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 4.0
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 16.0


def test_enter_seeks_to_selected_clip_start() -> None:
    lanes = {
        "layer_1": make_lane(False, (4.0, True), (10.0, False), (16.0, True)),
    }
    controls, session, _, _, seeks, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=9.0,
    )
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 16.0
    controls.handle_keydown(keydown(pygame.K_RETURN))
    assert seeks == [7.0]


def test_enter_does_not_seek_while_recording() -> None:
    lanes = {
        "layer_1": make_lane(False, (4.0, True), (10.0, False)),
    }
    controls, session, _, _, seeks, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=4.0,
        armed_slots={"layer_1"},
        recording=True,
    )
    session.timeline.clip_selection = ClipSelection.only("layer_1", 10.0)
    controls.handle_keydown(keydown(pygame.K_RETURN))
    assert seeks == []


def test_ctrl_enter_noop_while_recording() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        focus_row=0,
        armed_slots={"layer_1"},
        position_sec=5.0,
    )
    session.layers["layer_1"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.armed_slots == {"layer_1"}
    assert session.timeline.record_buffer == {}

    controls.handle_keydown(keydown(pygame.K_RETURN, mod=pygame.KMOD_CTRL))

    assert session.timeline.armed_slots == {"layer_1"}
    assert session.timeline.record_buffer == {}


def test_r_without_armed_layers_shows_notification() -> None:
    controls, session, _, _, _, notifications = make_timeline_controls()

    controls.handle_keydown(keydown(pygame.K_r))
    assert notifications == ["Arm at least one layer to record"]
    assert session.timeline.recording is False


def test_r_starts_recording_and_unpauses() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=3.0,
    )
    controls.playback.paused = True

    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.recording is True
    assert session.timeline.record_start_sec == 3.0
    assert controls.playback.paused is False
    assert visibility_calls == [True]


def test_record_start_stores_baseline_not_buffer() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1", "layer_2"},
        position_sec=7.5,
    )
    session.layers["layer_1"].enabled = True
    session.layers["layer_2"].enabled = False

    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.record_buffer == {}
    assert session.timeline.record_baseline == {"layer_1": 1.0, "layer_2": 0.0}


def test_arm_during_recording_joins_take_and_accepts_toggle() -> None:
    """Regression: mid-take arm must join record_baseline before number-key toggle."""
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        focus_row=1,
        position_sec=4.0,
    )
    session.layers["layer_1"].enabled = True
    session.layers["layer_2"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.record_baseline == {"layer_1": 1.0}
    assert session.timeline.record_slot_start_sec == {"layer_1": 4.0}

    controls.playback.player.seek(8.0)
    controls.handle_keydown(keydown(pygame.K_a))
    assert session.timeline.armed_slots == {"layer_1", "layer_2"}
    assert session.timeline.record_baseline == {"layer_1": 1.0, "layer_2": 1.0}
    assert session.timeline.record_slot_start_sec == {
        "layer_1": 4.0,
        "layer_2": 8.0,
    }

    controls.handle_keydown(keydown(pygame.K_2))
    assert "layer_2" in session.timeline.record_buffer
    assert session.timeline.record_buffer["layer_2"][0].level == 0.0
    assert session.timeline.record_buffer["layer_2"][0].t == 8.0


def test_layer_keys_only_affect_armed_stems() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=2.0,
    )
    session.layers["layer_1"].enabled = True
    session.layers["layer_2"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.record_buffer == {}

    controls.handle_keydown(keydown(pygame.K_2))
    assert session.timeline.record_buffer == {}

    controls.handle_keydown(keydown(pygame.K_1))
    assert len(session.timeline.record_buffer) == 1  # slot buffer
    assert session.timeline.record_buffer == {"layer_1": [SlotCue(t=2.0, level=0.0)]}


def test_ctrl_layer_key_drops_anchored_hold_cue() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=5.0,
        lanes={"layer_1": make_lane(True)},
    )
    session.layers["layer_1"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1, mod=pygame.KMOD_CTRL))

    assert session.timeline.record_buffer == {
        "layer_1": [SlotCue(t=5.0, level=1.0, anchor=True)]
    }


def test_ctrl_layer_key_ignored_when_unarmed() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=5.0,
    )
    session.layers["layer_1"].enabled = True
    session.layers["layer_2"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_2, mod=pygame.KMOD_CTRL))

    assert session.timeline.record_buffer == {}


def test_ctrl_layer_key_noop_when_not_recording() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=5.0,
    )
    session.layers["layer_1"].enabled = True

    controls.handle_keydown(keydown(pygame.K_1, mod=pygame.KMOD_CTRL))

    assert session.timeline.record_buffer == {}
    assert visibility_calls == []


def test_stop_record_preserves_anchored_hold_cue() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=5.0,
        lanes={"layer_1": make_lane(True)},
    )
    session.layers["layer_1"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1, mod=pygame.KMOD_CTRL))
    controls.handle_keydown(keydown(pygame.K_r))

    lane = session.timeline.lanes["layer_1"]
    assert any(cue.anchor and cue.t == 5.0 and cue.level == 1.0 for cue in lane.cues)


def test_numpad_layer_keys_work_while_recording() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=6.0,
    )
    session.layers["layer_1"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_KP1))

    assert len(session.timeline.record_buffer) == 1  # slot buffer
    assert session.timeline.record_buffer == {"layer_1": [SlotCue(t=6.0, level=0.0)]}


def test_layer_key_debounce_ignores_rapid_press() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=4.0,
    )

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1))
    controls.handle_keydown(keydown(pygame.K_1))
    assert len(session.timeline.record_buffer) == 1  # slot buffer


def test_disarm_during_recording_commits_slot_and_exits_recording() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=5.0,
        lanes={"layer_1": make_lane(False)},
    )
    session.layers["layer_1"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1))
    controls.handle_keydown(keydown(pygame.K_a))
    assert session.timeline.armed_slots == set()
    assert session.timeline.recording is False
    assert session.timeline.record_baseline == {}
    assert session.timeline.record_buffer == {}
    from cleave.viz.layer_visibility import timeline_committed_level

    lane = session.timeline.lanes["layer_1"]
    assert timeline_committed_level(session, "layer_1", 5.0) == 0.0
    assert visibility_calls


def test_disarm_one_slot_keeps_recording_on_remaining_armed() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1", "layer_2"},
        focus_row=0,
        position_sec=8.0,
        lanes={"layer_1": make_lane(False), "layer_2": make_lane(False)},
    )
    session.layers["layer_1"].enabled = True
    session.layers["layer_2"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1))
    controls.handle_keydown(keydown(pygame.K_a))
    assert session.timeline.armed_slots == {"layer_2"}
    assert session.timeline.recording is True
    assert session.timeline.record_baseline == {"layer_2": 0.0}
    assert "layer_1" not in session.timeline.record_baseline
    assert "layer_1" not in session.timeline.record_buffer
    assert visibility_calls


def test_seek_allowed_while_recording() -> None:
    controls, session, _, _, seeks, _ = make_timeline_controls(
        armed_slots={"layer_1"},
    )

    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.recording is True

    controls.handle_keydown(keydown(pygame.K_RIGHT))
    controls.handle_keydown(keydown(pygame.K_LEFT))
    assert seeks == [
        SEEK_SHORT,
        -SEEK_SHORT,
    ]


def test_forward_seek_during_record_fills_with_active_state() -> None:
    controls, session, visibility_calls, _, seeks, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=10.0,
    )
    session.layers["layer_1"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.record_baseline == {"layer_1": 1.0}
    active_at_start = armed_recording_level(session, "layer_1", 10.0)

    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert seeks == [SEEK_SHORT]

    assert armed_recording_level(session, "layer_1", 15.0) == active_at_start
    assert visibility_calls


def test_backward_seek_during_record_fills_and_expands_punch_start() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=20.0,
    )
    session.layers["layer_1"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    active_before_seek = armed_recording_level(session, "layer_1", 20.0)
    assert session.timeline.record_start_sec == 20.0

    controls.handle_keydown(keydown(pygame.K_LEFT))

    assert session.timeline.record_start_sec == 10.0
    assert armed_recording_level(session, "layer_1", 15.0) == active_before_seek
    assert visibility_calls


def test_seek_during_record_active_state_not_overwritten_by_committed_cues() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=10.0,
        lanes={"layer_1": make_lane(False)},
    )
    session.layers["layer_1"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1))
    assert effective_layer_enabled(session, "layer_1", 10.0) is True

    controls.handle_keydown(keydown(pygame.K_RIGHT))

    assert effective_layer_enabled(session, "layer_1", 15.0) is True
    assert visibility_calls


def test_r_stop_punches_cues_and_clears_record_state() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=10.0,
        lanes={"layer_2": make_lane(True, (5.0, False))},
    )
    session.layers["layer_1"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(15.0)
    controls.handle_keydown(keydown(pygame.K_r))

    assert session.timeline.recording is False
    assert session.timeline.record_buffer == {}
    assert session.timeline.record_start_sec is None
    assert session.timeline.lanes["layer_2"] == make_lane(True, (5.0, False))
    lane = session.timeline.lanes["layer_1"]
    assert SlotCue(t=10.0, level=0.0) in lane.cues
    assert visibility_calls[-1] is True


def test_record_start_snaps_to_beat() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=0.6,
        beat_times=(0.0, 1.0, 2.0),
    )
    assert session.timeline.placement_snap == "beat"
    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.record_start_sec == 1.0
    assert session.timeline.record_slot_start_sec == {"layer_1": 1.0}


def test_record_toggle_snaps_cue_time() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=0.0,
        beat_times=(0.0, 1.0, 2.0),
    )
    session.layers["layer_1"].enabled = True
    controls.handle_keydown(keydown(pygame.K_r))
    controls.playback.player.seek(0.6)
    controls.handle_keydown(keydown(pygame.K_1))
    assert session.timeline.record_buffer["layer_1"] == [
        SlotCue(t=1.0, level=0.0)
    ]


def test_record_stop_snaps_punch_end() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=0.0,
        beat_times=(0.0, 1.0, 2.0, 3.0),
    )
    session.layers["layer_1"].enabled = True
    controls.handle_keydown(keydown(pygame.K_r))
    controls.playback.player.seek(0.6)
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(2.4)
    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=1.0, level=0.0),
        SlotCue(t=2.0, level=1.0),
    ]


def test_record_toggle_snapped_ahead_flips_pending_state() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=0.0,
        bar_times=(0.0, 4.0, 8.0),
    )
    session.timeline.placement_snap = "bar"
    session.layers["layer_1"].enabled = True
    controls.handle_keydown(keydown(pygame.K_r))
    controls.playback.player.seek(2.5)
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(3.0)
    controls.handle_keydown(keydown(pygame.K_1))
    assert session.timeline.record_buffer["layer_1"] == [
        SlotCue(t=4.0, level=0.0),
        SlotCue(t=4.0, level=1.0),
    ]


def test_record_toggle_in_intro_before_grid_places_freely() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=1.0,
        bar_times=(20.0, 24.0, 28.0),
    )
    session.timeline.placement_snap = "bar"
    session.layers["layer_1"].enabled = True
    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.record_start_sec == 1.0
    controls.playback.player.seek(3.0)
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(6.0)
    controls.handle_keydown(keydown(pygame.K_1))
    assert session.timeline.record_buffer["layer_1"] == [
        SlotCue(t=3.0, level=0.0),
        SlotCue(t=6.0, level=1.0),
    ]


def test_record_past_last_bar_places_and_punches_freely() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=30.0,
        bar_times=(0.0, 4.0, 8.0),
    )
    session.timeline.placement_snap = "bar"
    session.layers["layer_1"].enabled = True
    controls.handle_keydown(keydown(pygame.K_r))
    controls.playback.player.seek(32.0)
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(35.0)
    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.lanes["layer_1"].cues[0] == SlotCue(t=32.0, level=0.0)


def test_record_placement_snap_off_keeps_audible_times() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=0.6,
        beat_times=(0.0, 1.0, 2.0),
    )
    session.timeline.placement_snap = "off"
    session.layers["layer_1"].enabled = True
    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.record_start_sec == 0.6
    controls.handle_keydown(keydown(pygame.K_1))
    assert session.timeline.record_buffer["layer_1"] == [
        SlotCue(t=0.6, level=0.0)
    ]


def _lane_visible(session, slot: str, t: float) -> bool:
    from cleave.timeline import LEVEL_EPS
    from cleave.viz.layer_visibility import timeline_defaults

    lane = session.timeline.lanes.get(slot) or empty_lane()
    return lane_level_at(lane, t, inherit=timeline_defaults(session)[slot]) > LEVEL_EPS


def test_stop_record_restores_committed_after_punch_range() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=10.0,
        lanes={"layer_1": make_lane(False, (30.0, True))},
    )

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(20.0)
    controls.handle_keydown(keydown(pygame.K_r))

    assert _lane_visible(session, "layer_1", 14.9) is True
    assert _lane_visible(session, "layer_1", 15.0) is True
    assert _lane_visible(session, "layer_1", 19.9) is True
    assert _lane_visible(session, "layer_1", 20.0) is False
    assert _lane_visible(session, "layer_1", 29.9) is False
    assert _lane_visible(session, "layer_1", 30.0) is True
    assert SlotCue(t=20.0, level=0.0) in session.timeline.lanes["layer_1"].cues


def test_stop_record_restores_disabled_tail_when_disable_inside_punch() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=10.0,
        lanes={"layer_1": make_lane(True, (15.0, False), (25.0, True))},
    )
    session.layers["layer_1"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(12.0)
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(22.0)
    controls.handle_keydown(keydown(pygame.K_r))

    assert _lane_visible(session, "layer_1", 11.9) is False
    assert _lane_visible(session, "layer_1", 12.0) is True
    assert _lane_visible(session, "layer_1", 21.9) is True
    assert _lane_visible(session, "layer_1", 22.0) is False
    assert _lane_visible(session, "layer_1", 24.9) is False
    assert _lane_visible(session, "layer_1", 25.0) is True


def test_stop_record_restores_enabled_tail_when_injecting_disabled_section() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=10.0,
        lanes={"layer_1": make_lane(True, (5.0, True))},
    )
    session.layers["layer_1"].enabled = False

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(22.0)
    controls.handle_keydown(keydown(pygame.K_r))

    assert _lane_visible(session, "layer_1", 9.9) is True
    assert _lane_visible(session, "layer_1", 10.0) is False
    assert _lane_visible(session, "layer_1", 21.9) is False
    assert _lane_visible(session, "layer_1", 22.0) is True
    assert _lane_visible(session, "layer_1", 40.0) is True


def test_stop_record_preserves_unarmed_cues_in_punch_range() -> None:
    bass_lane = make_lane(True, (12.0, False))
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=10.0,
        lanes={
            "layer_2": bass_lane,
            "layer_1": make_lane(True, (11.0, True)),
        },
    )

    controls.handle_keydown(keydown(pygame.K_r))
    controls.playback.player.seek(14.0)
    controls.handle_keydown(keydown(pygame.K_r))

    assert session.timeline.lanes["layer_2"] == bass_lane
    assert SlotCue(t=11.0, level=1.0) not in session.timeline.lanes["layer_1"].cues


def test_stop_record_preserves_unarmed_slots_in_preset_style_cues() -> None:
    """Recording one armed layer must not rewrite unarmed lanes."""
    from cleave.viz.layer_visibility import timeline_committed_level

    slots = tuple(DEFAULT_LAYER_SLOTS)
    lanes = _preset_lanes()
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=5.0,
        lanes=lanes,
    )
    for slot in slots:
        session.layers[slot].enabled = lanes[slot].baseline == 1.0

    unarmed = ("layer_2", "layer_3", "layer_4")
    sample = (0.0, 4.0, 8.0, 12.0, 16.0, 20.0, 24.0, 30.0)
    before = {
        slot: [timeline_committed_level(session, slot, t) for t in sample]
        for slot in unarmed
    }

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(12.0)
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(18.0)
    controls.handle_keydown(keydown(pygame.K_r))

    after = {
        slot: [timeline_committed_level(session, slot, t) for t in sample]
        for slot in unarmed
    }
    assert after == before
    assert session.timeline.lanes["layer_2"] == lanes["layer_2"]
    assert session.timeline.lanes["layer_3"] == lanes["layer_3"]
    assert session.timeline.lanes["layer_4"] == lanes["layer_4"]


def test_stop_record_preserves_unarmed_after_a_generated_timeline() -> None:
    """End-to-end: punch through a real preset must leave unarmed tracks alone."""
    import random

    from cleave.timeline_presets.lanes import compose_stack_timeline
    from cleave.viz.layer_visibility import timeline_committed_level

    slots = list(DEFAULT_LAYER_SLOTS)
    lanes = compose_stack_timeline(slots, 60.0, random.Random(42))
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=5.0,
        lanes=lanes,
    )
    for slot in slots:
        session.layers[slot].enabled = bool(lanes[slot].baseline)

    unarmed = ("layer_2", "layer_3", "layer_4")
    sample = tuple(i * 2.5 for i in range(25))
    before = {
        slot: [timeline_committed_level(session, slot, t) for t in sample]
        for slot in unarmed
    }

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(25.0)
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(35.0)
    controls.handle_keydown(keydown(pygame.K_r))

    after = {
        slot: [timeline_committed_level(session, slot, t) for t in sample]
        for slot in unarmed
    }
    assert after == before


def test_stop_record_does_not_flip_unarmed_leading_section() -> None:
    """Regression: recording an armed layer must not change an unarmed lane."""
    from cleave.viz.layer_visibility import timeline_committed_level

    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=5.0,
        lanes={
            "layer_2": make_lane(None, (12.0, True)),
            "layer_1": make_lane(False, (30.0, True)),
        },
    )
    session.layers["layer_2"].enabled = False

    sample = (0.0, 6.0, 11.9, 12.0, 20.0)
    before = [timeline_committed_level(session, "layer_2", t) for t in sample]
    assert before == [False, False, False, True, True]

    controls.handle_keydown(keydown(pygame.K_r))
    controls.playback.player.seek(8.0)
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(12.0)
    controls.handle_keydown(keydown(pygame.K_r))

    assert session.timeline.lanes["layer_2"] == make_lane(None, (12.0, True))

    after = [timeline_committed_level(session, "layer_2", t) for t in sample]
    assert after == before


def test_ctrl_space_starts_record_when_paused() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=3.0,
    )
    controls.playback.paused = True

    controls.handle_keydown(keydown(pygame.K_SPACE, mod=pygame.KMOD_CTRL))
    assert session.timeline.recording is True
    assert controls.playback.paused is False
    assert visibility_calls == [True]


def test_ctrl_space_starts_record_when_playing() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        armed_slots={"layer_2"},
        position_sec=2.0,
    )

    controls.handle_keydown(keydown(pygame.K_SPACE, mod=pygame.KMOD_CTRL))
    assert session.timeline.recording is True
    assert controls.playback.paused is False
    assert visibility_calls == [True]


def test_ctrl_space_stops_record_and_pauses() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=10.0,
    )
    session.layers["layer_1"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(15.0)
    controls.handle_keydown(keydown(pygame.K_SPACE, mod=pygame.KMOD_CTRL))

    assert session.timeline.recording is False
    assert controls.playback.paused is True
    assert visibility_calls == [True, True, True]


def test_ctrl_space_stop_stays_paused_if_already_paused() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=8.0,
    )

    controls.handle_keydown(keydown(pygame.K_r))
    controls.playback.paused = True

    controls.handle_keydown(keydown(pygame.K_SPACE, mod=pygame.KMOD_CTRL))
    assert session.timeline.recording is False
    assert controls.playback.paused is True


def test_space_resumes_when_recording_and_paused() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=8.0,
    )

    controls.handle_keydown(keydown(pygame.K_r))
    controls.playback.paused = True

    controls.handle_keydown(keydown(pygame.K_SPACE))
    assert session.timeline.recording is True
    assert controls.playback.paused is False
    assert visibility_calls == [True, True]


def test_space_stops_record_and_pauses_while_playing() -> None:
    controls, session, visibility_calls, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=10.0,
    )
    session.layers["layer_1"].enabled = True

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(15.0)
    controls.handle_keydown(keydown(pygame.K_SPACE))

    assert session.timeline.recording is False
    assert controls.playback.paused is True
    assert visibility_calls == [True, True, True]


def test_ctrl_space_without_armed_stems_notifies() -> None:
    controls, session, visibility_calls, _, _, notifications = make_timeline_controls()

    controls.handle_keydown(keydown(pygame.K_SPACE, mod=pygame.KMOD_CTRL))
    assert session.timeline.recording is False
    assert notifications == ["Arm at least one layer to record"]
    assert visibility_calls == []


def test_recorded_timeline_bar_unchanged_after_disable_layer_toggle_reenable() -> None:
    from cleave.viz.layer_visibility import build_timeline_view_state
    from cleave.viz.timeline_strip_state import bar_level_breakpoints_for_row

    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=0.0,
    )
    session.layers["layer_1"].enabled = False

    controls.handle_keydown(keydown(pygame.K_r))
    for t_sec in (3.0, 6.0, 9.0, 12.0, 15.0):
        controls.playback.player.seek(t_sec)
        controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(18.0)
    controls.handle_keydown(keydown(pygame.K_r))

    def segments() -> list[tuple[float, float]]:
        state = build_timeline_view_state(session, position_sec=0.0, duration_sec=60.0)
        return bar_level_breakpoints_for_row(state, "layer_1")

    expected = segments()

    session.timeline.enabled = False
    session.layers["layer_1"].enabled = True
    session.timeline.enabled = True
    assert segments() == expected
    assert expected[0][0] == 0.0


def test_arrows_select_opening_baseline_clip() -> None:
    lanes = {
        "layer_1": TimelineLane(
            baseline=0.5,
            cues=canonicalize(
                0.5,
                [
                    SlotCue(t=10.0, level=0.0),
                    SlotCue(t=20.0, level=1.0),
                ],
            ),
        ),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=0.0,
    )
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 0.0
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 20.0
    controls.handle_keydown(keydown(pygame.K_LEFT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 0.0


def test_arrows_select_the_clip_of_an_inherited_lane() -> None:
    # No baseline: the lane inherits the layer's enabled switch.
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes={"layer_1": TimelineLane(baseline=None, cues=[])},
    )
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 0.0
    session.layers["layer_1"].enabled = False
    assert controls.clip_editor.selected("layer_1") is None


def test_b_on_opening_baseline_materializes_cue_at_zero() -> None:
    from cleave.blend_modes import BLEND_MODES

    lanes = {
        "layer_1": TimelineLane(
            baseline=0.5,
            cues=canonicalize(
                0.5,
                [
                    SlotCue(t=10.0, level=0.0),
                    SlotCue(t=20.0, level=1.0),
                ],
            ),
        ),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=0.0,
    )
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 0.0
    controls.handle_keydown(keydown(pygame.K_b))
    lane = session.timeline.lanes["layer_1"]
    assert lane.baseline == 0.0
    assert lane.cues[0] == SlotCue(t=0.0, level=0.5, blend=BLEND_MODES[0])
    assert session.timeline.clip_selection.sole_start("layer_1") == 0.0


def test_arrows_select_then_step_clips() -> None:
    # The off cue at 10 ends the first clip; it is not a stop of its own.
    lanes = {
        "layer_1": make_lane(False, (4.0, True), (10.0, False), (16.0, True)),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=2.0,
    )
    assert session.timeline.clip_selection.empty
    assert session.timeline.selected_clip_flash_start_ms is None

    before = pygame.time.get_ticks()
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 4.0
    first_flash = session.timeline.selected_clip_flash_start_ms
    assert first_flash is not None and first_flash >= before

    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 16.0
    second_flash = session.timeline.selected_clip_flash_start_ms
    assert second_flash is not None and second_flash >= first_flash

    controls.handle_keydown(keydown(pygame.K_LEFT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 4.0
    at_start_flash = session.timeline.selected_clip_flash_start_ms
    controls.handle_keydown(keydown(pygame.K_LEFT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 4.0
    assert session.timeline.selected_clip_flash_start_ms == at_start_flash


def test_new_clip_selection_bumps_title_swipe_serial() -> None:
    lanes = {
        "layer_1": make_lane(False, (4.0, True), (10.0, False), (16.0, True)),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=2.0,
    )
    tl = session.timeline
    assert tl.selected_clip_serial == 0
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert tl.selected_clip_serial == 2
    # Stepping past the last clip keeps the selection, so no new swipe.
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert tl.selected_clip_serial == 2


def test_arrows_keep_mid_on_level_changes() -> None:
    lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=canonicalize(
                0.0,
                [
                    SlotCue(t=4.0, level=0.5),
                    SlotCue(t=10.0, level=1.0),
                    SlotCue(t=16.0, level=0.0),
                ],
            ),
        ),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=5.0,
    )
    controls.handle_keydown(keydown(pygame.K_LEFT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 4.0
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 10.0


def test_arrows_step_from_a_selection_that_names_no_clip() -> None:
    lanes = {
        "layer_1": make_lane(False, (4.0, True), (10.0, False), (16.0, True)),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=9.0,
    )
    # 10 is the first clip's end, so the step starts again from the playhead.
    session.timeline.clip_selection = ClipSelection.only("layer_1", 10.0)
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 16.0
    controls.handle_keydown(keydown(pygame.K_LEFT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 4.0


def test_clip_selection_is_shared_across_rows() -> None:
    lanes = {
        "layer_1": make_lane(False, (4.0, True), (10.0, False), (16.0, True)),
        "layer_2": make_lane(False, (8.0, True), (16.0, False)),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        focus_row=0,
        position_sec=5.0,
    )
    controls.handle_keydown(keydown(pygame.K_LEFT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 4.0

    # Stepping on another row selects only that row's clip.
    session.timeline.focus_row = 1
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_2") == 8.0
    assert not session.timeline.clip_selection.on_slot("layer_1")

    # Back on the first row there is no anchor there, so Right steps from
    # the playhead.
    session.timeline.focus_row = 0
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 16.0
    assert session.timeline.clip_selection.count == 1


def test_b_cycles_selected_clip_blend_including_none() -> None:
    from cleave.blend_modes import BLEND_MODES

    lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=canonicalize(
                0.0,
                [SlotCue(t=5.0, level=1.0)],
            ),
        ),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=5.0,
    )
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    cue = session.timeline.lanes["layer_1"].cues[0]
    assert cue.blend is None

    controls.handle_keydown(keydown(pygame.K_b))
    cue = session.timeline.lanes["layer_1"].cues[0]
    assert cue.blend == BLEND_MODES[0]

    for _ in range(len(BLEND_MODES)):
        controls.handle_keydown(keydown(pygame.K_b))
    cue = session.timeline.lanes["layer_1"].cues[0]
    assert cue.blend is None


def test_c_and_shift_c_cycle_cut_in_and_cut_out() -> None:
    from cleave.cut_types import CUT_TYPES

    lanes = {
        "layer_1": make_lane(False, (5.0, True), (10.0, False)),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=10.0,
    )
    session.timeline.clip_selection = ClipSelection.only("layer_1", 5.0)
    controls.handle_keydown(keydown(pygame.K_c, mod=pygame.KMOD_SHIFT))
    start, end = session.timeline.lanes["layer_1"].cues
    assert (start.cut, end.cut) == (None, CUT_TYPES[1])  # cut out: none -> hard
    controls.handle_keydown(keydown(pygame.K_c))
    controls.handle_keydown(keydown(pygame.K_c))
    start, end = session.timeline.lanes["layer_1"].cues
    assert (start.cut, end.cut) == (CUT_TYPES[2], CUT_TYPES[1])
    assert session.timeline.clip_selection.sole_start("layer_1") == 5.0


def test_shift_c_does_nothing_on_a_clip_with_no_end_cue() -> None:
    lanes = {"layer_1": make_lane(False, (5.0, 1.0), (10.0, 0.5))}
    controls, session, _, _, _, _ = make_timeline_controls(lanes=lanes)
    before = copy_lane(session.timeline.lanes["layer_1"])
    for start in (5.0, 10.0):  # butts the next clip; runs to the song end
        session.timeline.clip_selection = ClipSelection.only("layer_1", start)
        controls.handle_keydown(keydown(pygame.K_c, mod=pygame.KMOD_SHIFT))
    assert session.timeline.lanes["layer_1"] == before


def test_cycling_cut_out_changes_fall_triangle() -> None:
    """Cut out owns the fall edge; cycling Shift+C reshapes the envelope."""
    hard = TimelineFadeGroup(enabled=True, fade_in=2.0, fade_out=2.0)
    soft = TimelineFadeGroup(enabled=True, fade_in=4.0, fade_out=4.0)
    lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=canonicalize(
                0.0,
                [
                    SlotCue(t=5.0, level=1.0, cut="soft"),
                    SlotCue(t=10.0, level=0.0, cut="none"),
                ],
            ),
        ),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=10.0,
    )
    session.timeline.clip_selection = ClipSelection.only("layer_1", 5.0)

    def _fall_end(lane: TimelineLane) -> float | None:
        bps = lane_level_breakpoints(
            lane,
            inherit=0.0,
            hard_cut_fades=hard,
            soft_cut_fades=soft,
            duration_sec=60.0,
        )
        for t, level in bps:
            if t >= 10.0 and level == 0.0:
                return t
        return None

    assert _fall_end(session.timeline.lanes["layer_1"]) == 10.0  # hard step
    controls.handle_keydown(keydown(pygame.K_c, mod=pygame.KMOD_SHIFT))  # none -> hard
    assert session.timeline.lanes["layer_1"].cues[1].cut == "hard"
    assert _fall_end(session.timeline.lanes["layer_1"]) == 12.0
    controls.handle_keydown(keydown(pygame.K_c, mod=pygame.KMOD_SHIFT))  # hard -> soft
    assert session.timeline.lanes["layer_1"].cues[1].cut == "soft"
    assert _fall_end(session.timeline.lanes["layer_1"]) == 14.0


def test_c_cycles_selected_clip_cut_in() -> None:
    from cleave.cut_types import CUT_TYPES

    lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=canonicalize(
                0.0,
                [SlotCue(t=5.0, level=1.0)],
            ),
        ),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=5.0,
    )
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.lanes["layer_1"].cues[0].cut is None

    controls.handle_keydown(keydown(pygame.K_c))
    assert session.timeline.lanes["layer_1"].cues[0].cut == "hard"
    controls.handle_keydown(keydown(pygame.K_c))
    assert session.timeline.lanes["layer_1"].cues[0].cut == "soft"
    controls.handle_keydown(keydown(pygame.K_c))
    assert session.timeline.lanes["layer_1"].cues[0].cut == "none"
    assert CUT_TYPES == ("none", "hard", "soft")


def test_comma_period_nudge_selected_clip_opacity() -> None:
    lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=canonicalize(
                0.0,
                [SlotCue(t=5.0, level=1.0)],
            ),
        ),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=5.0,
    )
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 5.0

    controls.handle_keydown(keydown(pygame.K_COMMA))
    assert session.timeline.lanes["layer_1"].cues[0].level == 0.99

    controls.handle_keydown(keydown(pygame.K_COMMA, mod=pygame.KMOD_CTRL))
    assert session.timeline.lanes["layer_1"].cues[0].level == 0.89

    controls.handle_keydown(keydown(pygame.K_PERIOD))
    assert session.timeline.lanes["layer_1"].cues[0].level == 0.90

    controls.handle_keydown(
        keydown(pygame.K_PERIOD, mod=pygame.KMOD_CTRL)
    )
    assert session.timeline.lanes["layer_1"].cues[0].level == 1.0


def test_opacity_nudge_key_repeat_after_delay() -> None:
    lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=canonicalize(
                0.0,
                [SlotCue(t=5.0, level=1.0)],
            ),
        ),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=5.0,
    )
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    controls.handle_keydown(keydown(pygame.K_COMMA))
    assert session.timeline.lanes["layer_1"].cues[0].level == 0.99
    assert controls.key_repeat_armed

    controls.tick(INITIAL_DELAY_SEC - 0.01)
    assert session.timeline.lanes["layer_1"].cues[0].level == 0.99

    controls.tick(0.01)
    assert session.timeline.lanes["layer_1"].cues[0].level == 0.98

    controls.tick(SLOW_INTERVAL_SEC)
    assert session.timeline.lanes["layer_1"].cues[0].level == 0.97

    controls.handle_keyup(
        pygame.event.Event(pygame.KEYUP, key=pygame.K_COMMA, mod=0)
    )
    assert not controls.key_repeat_armed
    controls.tick(INITIAL_DELAY_SEC + 1.0)
    assert session.timeline.lanes["layer_1"].cues[0].level == 0.97


def test_nudge_cue_opacity_floors_at_ten_percent() -> None:
    lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=canonicalize(
                0.0,
                [SlotCue(t=5.0, level=0.12)],
            ),
        ),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=5.0,
    )
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 5.0
    controls.handle_keydown(keydown(pygame.K_COMMA, mod=pygame.KMOD_CTRL))
    assert session.timeline.lanes["layer_1"].cues[0].level == 0.10
    assert session.timeline.clip_selection.sole_start("layer_1") == 5.0
    controls.handle_keydown(keydown(pygame.K_COMMA))
    assert session.timeline.lanes["layer_1"].cues[0].level == 0.10


def test_nudge_opening_baseline_opacity() -> None:
    lanes = {
        "layer_1": TimelineLane(
            baseline=0.5,
            cues=canonicalize(
                0.5,
                [
                    SlotCue(t=10.0, level=0.0),
                    SlotCue(t=20.0, level=1.0),
                ],
            ),
        ),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=0.0,
    )
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 0.0
    controls.handle_keydown(keydown(pygame.K_PERIOD))
    assert session.timeline.lanes["layer_1"].baseline == 0.51
    assert session.timeline.clip_selection.sole_start("layer_1") == 0.0
    assert not any(cue.t == 0.0 for cue in session.timeline.lanes["layer_1"].cues)


def test_cue_edit_keys_refused_when_locked() -> None:
    lanes = {
        "layer_1": make_lane(False, (5.0, True)),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=5.0,
    )
    session.timeline.locked = True
    controls.handle_keydown(keydown(pygame.K_RIGHT))
    assert session.timeline.clip_selection.sole_start("layer_1") == 5.0
    controls.handle_keydown(keydown(pygame.K_b))
    controls.handle_keydown(keydown(pygame.K_c))
    controls.handle_keydown(keydown(pygame.K_COMMA))
    assert session.timeline.lanes["layer_1"].cues[0].blend is None
    assert session.timeline.lanes["layer_1"].cues[0].cut is None
    assert session.timeline.lanes["layer_1"].cues[0].level == 1.0


def test_cue_edit_keys_refused_when_recording() -> None:
    lanes = {
        "layer_1": make_lane(False, (5.0, True)),
    }
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes,
        position_sec=5.0,
        armed_slots={"layer_1"},
        recording=True,
    )
    controls.handle_keydown(keydown(pygame.K_PERIOD))
    assert session.timeline.clip_selection.empty
    controls.handle_keydown(keydown(pygame.K_b))
    controls.handle_keydown(keydown(pygame.K_c))
    controls.handle_keydown(keydown(pygame.K_PERIOD, mod=pygame.KMOD_CTRL))
    assert session.timeline.lanes["layer_1"].cues[0].blend is None
    assert session.timeline.lanes["layer_1"].cues[0].cut is None
    assert session.timeline.lanes["layer_1"].cues[0].level == 1.0

def test_seek_to_passes_delta_from_playhead() -> None:
    controls, _, _, _, seeks, _ = make_timeline_controls(position_sec=10.0)
    controls.seek_to(25.0)
    controls.seek_to(10.0)
    controls.seek_to(500.0)
    assert seeks == [15.0, 110.0]


def test_seek_to_during_record_fills_like_seek_step() -> None:
    controls, session, visibility_calls, _, seeks, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=20.0,
    )
    session.layers["layer_1"].enabled = True
    controls.handle_keydown(keydown(pygame.K_r))
    active_before_seek = armed_recording_level(session, "layer_1", 20.0)

    controls.seek_to(10.0)

    assert seeks == [-10.0]
    assert session.timeline.record_start_sec == 10.0
    assert armed_recording_level(session, "layer_1", 15.0) == active_before_seek
    assert visibility_calls


def test_select_clip_at_picks_the_clip_under_the_time() -> None:
    lanes = {"layer_1": make_lane(False, (4.0, True), (10.0, False))}
    controls, session, _, _, _, _ = make_timeline_controls(lanes=lanes)

    assert controls.select_clip_at("layer_1", 9.8) is True
    assert session.timeline.clip_selection.sole_start("layer_1") == 4.0
    assert controls.select_clip_at("layer_1", 10.0) is False
    assert controls.select_clip_at("layer_1", 2.0) is False
    assert session.timeline.clip_selection.sole_start("layer_1") == 4.0


def test_select_clip_at_allowed_when_locked_blocked_when_recording() -> None:
    lanes = {"layer_1": make_lane(False, (4.0, True))}
    controls, session, _, _, _, _ = make_timeline_controls(lanes=lanes)
    session.timeline.locked = True
    assert controls.select_clip_at("layer_1", 4.1) is True

    controls, session, _, _, _, _ = make_timeline_controls(
        lanes=lanes, armed_slots={"layer_1"}, recording=True
    )
    assert controls.select_clip_at("layer_1", 4.0) is False


def test_focus_row_clamps_to_layer_count() -> None:
    controls, session, _, _, _, _ = make_timeline_controls()
    controls.focus_row(99)
    assert session.timeline.focus_row == len(session.layer_z_order) - 1
    controls.focus_row(-3)
    assert session.timeline.focus_row == 0


def test_row_visibility_toggleable_only_when_the_eye_would_act() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes={"layer_1": make_lane(True)},
    )
    assert controls.row_visibility_toggleable(0) is True
    assert controls.row_visibility_toggleable(99) is False
    session.timeline.recording = True
    assert controls.row_visibility_toggleable(0) is False


def test_release_row_override_hands_the_row_back() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes={"layer_1": make_lane(True)},
    )
    assert controls.row_override_releasable(0) is False
    controls.toggle_row_visibility(0)
    assert controls.row_override_releasable(0) is True
    controls.release_row_override(0)
    assert session.timeline.override_slots == set()
    assert session.timeline.override_visible == {}
    controls.release_row_override(0)
    assert session.timeline.override_slots == set()


def test_arming_releases_an_override_and_an_armed_row_cannot_take_one() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes={"layer_1": make_lane(True)},
    )
    tl = session.timeline
    controls.toggle_row_visibility(0)
    assert tl.override_slots == {"layer_1"}

    controls.toggle_arm_row(0)
    assert tl.armed_slots == {"layer_1"}
    assert tl.override_slots == set()
    assert tl.override_visible == {}

    assert controls.row_visibility_toggleable(0) is False
    assert controls.strip_target_pressable("eye", 0) is False
    controls.toggle_row_visibility(0)
    controls.handle_keydown(keydown(pygame.K_1))
    controls.toggle_override("layer_1")
    assert tl.override_slots == set()
    assert tl.override_visible == {}


def test_toggle_row_solo_enters_and_exits_solo() -> None:
    controls, session, _, _, _, _ = make_timeline_controls()
    controls.toggle_row_solo(1)
    assert session.solo_slot == "layer_2"
    assert controls.row_solo(1) is True
    assert controls.row_solo(0) is False
    controls.toggle_row_solo(0)
    assert session.solo_slot == "layer_1"
    controls.toggle_row_solo(0)
    assert session.solo_slot is None
    controls.toggle_row_solo(99)
    assert session.solo_slot is None


def test_strip_target_pressable_follows_lock_and_armed_rows() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes={"layer_1": make_lane(True)},
    )
    tl = session.timeline
    assert controls.strip_target_pressable("play", None) is True
    assert controls.strip_target_pressable("record", None) is False
    assert controls.strip_target_pressable("label", 0) is False
    assert controls.strip_target_pressable("arm", 0) is True
    assert controls.strip_target_pressable("arm", 99) is False
    assert controls.strip_target_pressable("solo", 0) is True
    assert controls.strip_target_pressable("eye", 0) is True
    assert controls.strip_target_pressable("release", 0) is False
    tl.override_slots = {"layer_1"}
    assert controls.strip_target_pressable("release", 0) is True
    tl.armed_slots = {"layer_1"}
    assert controls.strip_target_pressable("record", None) is True
    tl.locked = True
    assert controls.strip_target_pressable("record", None) is False
    assert controls.strip_target_pressable("arm", 0) is False
    assert controls.strip_target_pressable("solo", 0) is True
    assert controls.strip_target_pressable("play", None) is True
    tl.locked = False
    tl.recording = True
    assert controls.strip_target_pressable("release", 0) is False
    assert controls.strip_target_pressable("eye", 1) is False


def test_a_clip_level_nudge_can_be_undone() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes={
            "layer_1": TimelineLane(
                baseline=0.0, cues=[SlotCue(t=2.0, level=0.5)]
            )
        },
    )
    session.timeline.clip_selection = ClipSelection.only("layer_1", 2.0)
    controls.handle_keydown(keydown(pygame.K_PERIOD))
    controls.handle_keydown(keydown(pygame.K_PERIOD))
    assert session.timeline.lanes["layer_1"].cues[0].level == 0.52

    history = controls.clip_editor.history
    assert history.undo() == "Clip level"
    assert session.timeline.lanes["layer_1"].cues[0].level == 0.5
    assert history.can_undo is False


def test_a_recorded_take_undoes_as_one_step() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=5.0,
        lanes={"layer_1": make_lane(True)},
    )
    session.layers["layer_1"].enabled = True
    before = copy_lane(session.timeline.lanes["layer_1"])

    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1, mod=pygame.KMOD_CTRL))
    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.lanes["layer_1"] != before

    assert controls.clip_editor.history.undo() == "Record take"
    assert session.timeline.lanes["layer_1"] == before


def test_add_clip_fills_a_gap_and_selects_the_new_clip() -> None:
    controls, session, _, _, _, notifications = make_timeline_controls(
        lanes={
            "layer_1": TimelineLane(
                baseline=0.0,
                cues=[SlotCue(t=2.0, level=0.6), SlotCue(t=4.0, level=0.0)],
            )
        },
    )
    controls.add_clip_at("layer_1", 6.0)
    # The lane's last on level, and two seconds long with no bar grid.
    assert session.timeline.lanes["layer_1"].cues[2:] == [
        SlotCue(t=6.0, level=0.6),
        SlotCue(t=8.0, level=0.0),
    ]
    assert session.timeline.clip_selection.sole_start("layer_1") == 6.0

    controls.add_clip_at("layer_1", 3.0)
    assert notifications == ["No room for a clip there"]
    assert len(session.timeline.lanes["layer_1"].cues) == 4


def test_add_clip_stops_at_the_next_clip() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes={"layer_1": make_lane(False, (5.0, 0.5), (9.0, False))},
    )
    controls.add_clip_at("layer_1", 4.0)
    clips = controls.clip_editor.clips("layer_1")
    assert [(clip.start, clip.end) for clip in clips] == [(4.0, 5.0), (5.0, 9.0)]
    assert clips[0].butts_next


def test_add_clip_snaps_to_bars_and_can_be_undone() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes={"layer_1": make_lane(False)},
        beat_times=(0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0),
        bar_times=(0.0, 4.0, 8.0),
    )
    session.timeline.placement_snap = "bar"
    controls.add_clip_at("layer_1", 3.7)
    # One bar long.
    assert [cue.t for cue in session.timeline.lanes["layer_1"].cues] == [4.0, 8.0]

    # A snap back into the clip before starts the new clip where that one ends.
    controls.add_clip_at("layer_1", 9.0)
    assert [cue.t for cue in session.timeline.lanes["layer_1"].cues] == [
        4.0,
        8.0,
        12.0,
    ]
    assert session.timeline.clip_selection.sole_start("layer_1") == 8.0

    history = controls.clip_editor.history
    assert history.undo() == "Add clip"
    assert history.undo() == "Add clip"
    assert session.timeline.lanes["layer_1"].cues == []


def test_add_clip_is_blocked_while_locked() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes={"layer_1": make_lane(False)},
    )
    session.timeline.locked = True
    controls.add_clip_at("layer_1", 3.0)
    assert session.timeline.lanes["layer_1"].cues == []


def test_delete_turns_the_selected_clip_off_and_selects_the_next() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes={"layer_1": make_lane(False, (2.0, True), (4.0, False), (6.0, True))},
    )
    session.timeline.clip_selection = ClipSelection.only("layer_1", 2.0)
    controls.handle_keydown(keydown(pygame.K_DELETE))
    confirm(controls.clip_editor.modal)
    assert [cue.t for cue in session.timeline.lanes["layer_1"].cues] == [6.0]
    assert session.timeline.clip_selection.sole_start("layer_1") == 6.0

    controls.handle_keydown(keydown(pygame.K_DELETE))
    confirm(controls.clip_editor.modal)
    assert session.timeline.lanes["layer_1"].cues == []
    assert not session.timeline.clip_selection.on_slot("layer_1")

    history = controls.clip_editor.history
    assert history.undo() == "Delete clip"
    assert session.timeline.clip_selection.sole_start("layer_1") == 6.0
    assert history.undo() == "Delete clip"
    assert [cue.t for cue in session.timeline.lanes["layer_1"].cues] == [
        2.0,
        4.0,
        6.0,
    ]
    assert session.timeline.clip_selection.sole_start("layer_1") == 2.0


def test_delete_of_a_butted_clip_leaves_its_neighbours() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes={"layer_1": make_lane(False, (2.0, 1.0), (4.0, 0.5), (6.0, 1.0), (8.0, 0.0))},
    )
    session.timeline.clip_selection = ClipSelection.only("layer_1", 4.0)
    controls.handle_keydown(keydown(pygame.K_DELETE))
    confirm(controls.clip_editor.modal)
    clips = controls.clip_editor.clips("layer_1")
    assert [(clip.start, clip.end) for clip in clips] == [(2.0, 4.0), (6.0, 8.0)]
    assert session.timeline.clip_selection.sole_start("layer_1") == 6.0


def test_ctrl_k_splits_the_clip_under_the_playhead() -> None:
    controls, session, _, _, _, notifications = make_timeline_controls(
        lanes={
            "layer_1": TimelineLane(
                baseline=0.0,
                cues=[
                    SlotCue(t=2.0, level=0.6, blend="add", role="lead"),
                    SlotCue(t=8.0, level=0.0),
                ],
            )
        },
        position_sec=5.0,
    )
    controls.handle_keydown(keydown(pygame.K_k, mod=pygame.KMOD_CTRL))
    assert session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=2.0, level=0.6, blend="add", role="lead"),
        SlotCue(t=5.0, level=0.6, blend="add", role="lead", anchor=True),
        SlotCue(t=8.0, level=0.0),
    ]
    assert session.timeline.clip_selection.sole_start("layer_1") == 5.0
    assert controls.clip_editor.history.undo() == "Split clip"
    assert len(session.timeline.lanes["layer_1"].cues) == 2

    # A plain K does nothing, and a split needs a clip under the playhead.
    controls.handle_keydown(keydown(pygame.K_k))
    assert len(session.timeline.lanes["layer_1"].cues) == 2
    controls.playback.player.seek(20.0)
    controls.handle_keydown(keydown(pygame.K_k, mod=pygame.KMOD_CTRL))
    assert notifications == ["No clip to split at the playhead"]


def test_ctrl_k_is_blocked_while_locked() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes={"layer_1": make_lane(False, (2.0, True), (8.0, False))},
        position_sec=5.0,
    )
    session.timeline.locked = True
    controls.handle_keydown(keydown(pygame.K_k, mod=pygame.KMOD_CTRL))
    assert len(session.timeline.lanes["layer_1"].cues) == 2


def test_delete_is_blocked_while_locked() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        lanes={"layer_1": make_lane(False, (2.0, True))},
    )
    session.timeline.clip_selection = ClipSelection.only("layer_1", 2.0)
    session.timeline.locked = True
    controls.handle_keydown(keydown(pygame.K_DELETE))
    assert not controls.clip_editor.modal.active
    assert [cue.t for cue in session.timeline.lanes["layer_1"].cues] == [2.0]


def test_record_over_a_partial_lane_keeps_its_level() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=10.0,
        lanes={"layer_1": TimelineLane(baseline=0.6, cues=[])},
    )
    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.record_baseline == {"layer_1": 0.6}

    controls.playback.player.seek(12.0)
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(14.0)
    controls.handle_keydown(keydown(pygame.K_1))
    assert armed_recording_level(session, "layer_1", 14.5) == 0.6
    controls.playback.player.seek(20.0)
    controls.handle_keydown(keydown(pygame.K_r))

    # The rise writes 60%, and the spans around the punches stay as they were.
    assert session.timeline.lanes["layer_1"] == TimelineLane(
        baseline=0.6,
        cues=[SlotCue(t=12.0, level=0.0), SlotCue(t=14.0, level=0.6)],
    )


def test_record_rise_on_an_off_lane_takes_its_last_on_level() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=10.0,
        lanes={"layer_1": make_lane(False, (2.0, 0.6), (5.0, False))},
    )
    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.record_baseline == {"layer_1": 0.0}
    controls.playback.player.seek(12.0)
    controls.handle_keydown(keydown(pygame.K_1))
    controls.playback.player.seek(15.0)
    controls.handle_keydown(keydown(pygame.K_r))

    assert session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=2.0, level=0.6),
        SlotCue(t=5.0, level=0.0),
        SlotCue(t=12.0, level=0.6),
        SlotCue(t=15.0, level=0.0),
    ]


def test_arming_mid_take_starts_from_the_lane_level() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=10.0,
        focus_row=1,
        lanes={"layer_2": TimelineLane(baseline=0.4, cues=[])},
    )
    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_a))
    assert session.timeline.record_baseline["layer_2"] == 0.4


def test_r_while_playing_starts_at_the_tapped_time() -> None:
    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"},
        position_sec=3.2,
    )
    controls.playback.paused = False
    controls.playback.player.set_tap_latency_sec(0.2)

    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.recording is True
    assert session.timeline.record_start_sec == pytest.approx(3.0)


@pytest.mark.parametrize(
    ("prompt", "button"),
    [("prompt_generate_timeline", "Generate"), ("prompt_reset_timeline", "Reset timeline")],
)
def test_generate_and_reset_open_the_strip_when_they_turn_the_timeline_on(
    prompt: str, button: str
) -> None:
    from tests.support.viz import make_controls

    controls = make_controls(
        ("layer_1", "layer_2"),
        duration_sec=60.0,
        beat_times=tuple(index * 0.5 for index in range(120)),
        bar_times=tuple(index * 2.0 for index in range(30)),
    )
    timeline = controls.session.timeline
    assert not timeline.enabled and not timeline.panel_open
    getattr(controls, prompt)()
    view = controls.modal_host.view_state()
    assert view is not None
    controls.modal_host.activate_option(view.options.index(button))
    assert timeline.enabled and timeline.panel_open
    controls.undo()
    assert not timeline.enabled


def test_audition_stays_out_of_takes_and_overrides() -> None:
    from cleave.viz.session import LayerAudition

    controls, session, _, _, _, _ = make_timeline_controls(
        armed_slots={"layer_1"}, focus_row=0, position_sec=4.0
    )
    session.layers["layer_1"].enabled = True
    shown = controls.row_visible(1)
    session.audition = LayerAudition("layer_3")
    assert controls.row_visible(1) is shown
    controls.toggle_override("layer_2")
    assert session.timeline.override_visible["layer_2"] is shown
    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.record_baseline == {"layer_1": 1.0}


def test_up_down_reveal_the_focused_row_and_a_click_does_not() -> None:
    controls, session, *_ = make_timeline_controls()
    view = session.timeline.strip_view
    controls.focus_row(2)
    assert view.pending_row is None
    controls.handle_keydown(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, mod=0))
    assert view.pending_row == 3
    # At the last row there is nowhere to step, but the row still comes back.
    view.pending_row = None
    controls.handle_keydown(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, mod=0))
    assert view.pending_row == 3
