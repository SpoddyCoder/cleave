"""Starting and stopping a take, what stops one first, and what waits for it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from unittest.mock import patch

import pygame
import pytest
import yaml

from cleave.config_schema.descriptors import ParseCtx
from cleave.config_schema.timeline import parse_timeline_section
from cleave.config_snapshot import write_session_snapshot
from cleave.timeline import lane_level_at
from cleave.viz.commands import (
    CommandContext,
    build_menus,
    command_by_id,
    command_context,
    command_menu_item,
)
from cleave.viz.inspector_controls import run_inspector_command
from cleave.viz.layer_mutations import SWITCH_DURING_TAKE_REASON
from cleave.viz.menu_bar import MenuBarState
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.strip_rows import strip_row_keys
from cleave.viz.take_waits import wait_text
from tests.cleave.viz.test_take_keys import CTRL, ONE, TWO, Editor
from tests.cleave.viz.test_take_rewind import CLIPS, Take
from tests.support.timeline_strip import ComposedStrip

KEYS_HINT = "Press a layer's number to take it out or bring it in"
END = 120.0


def _stopped(*armed: str, at: float = 0.0) -> ComposedStrip:
    """Two rows with the same clips, *armed* ready, and no take running."""
    strip = ComposedStrip()
    timeline = strip.session.timeline
    timeline.placement_snap = "off"
    timeline.marker_snap = False
    for slot in (ONE, TWO):
        timeline.lanes[slot] = CLIPS
    timeline.armed_slots = set(armed)
    strip.seek(at)
    return strip


def _row(strip: ComposedStrip, slot: str) -> int:
    return strip_row_keys(strip.session).index(slot)


def _said(strip: ComposedStrip) -> str | None:
    message = strip.controls.notification_active().message
    strip.controls.dismiss_notification()
    return message or None


# --- the messages


def test_starting_names_the_one_layer_in_the_take() -> None:
    assert Take(ONE, at=25.0).said() == f"Recording 1 Drums. {KEYS_HINT}"


def test_starting_counts_several_layers_and_says_solo_ended() -> None:
    strip = _stopped(ONE, TWO)
    strip.session.solo_slot = "layer_3"
    strip.key(pygame.K_r)
    assert strip.session.solo_slot is None
    assert _said(strip) == f"Solo ended. Recording 2 layers. {KEYS_HINT}"


@pytest.mark.parametrize("disarm", (False, True))
def test_a_take_that_changes_nothing_says_so(disarm: bool) -> None:
    take = Take(ONE, at=25.0)
    take.said()
    take.play_to(30.0)
    if disarm:
        take.arm(ONE)
        assert not take.timeline.recording
    else:
        take.stop()
    assert take.said() == "Nothing recorded"
    assert not take.controls.edit_history.can_undo


def test_a_take_with_a_change_says_nothing_of_it() -> None:
    take = Take(ONE, at=25.0)
    take.press(ONE, 30.0)
    take.said()
    take.stop(40.0)
    assert take.said() is None
    assert take.controls.edit_history.can_undo


@pytest.mark.parametrize("key,mod", ((pygame.K_r, 0), (pygame.K_SPACE, CTRL)))
def test_a_locked_timeline_says_to_unlock_it(key: int, mod: int) -> None:
    strip = _stopped(ONE)
    strip.session.timeline.locked = True
    strip.key(key, mod)
    assert not strip.session.timeline.recording
    assert _said(strip) == "Unlock the timeline to record"


def test_arming_on_a_locked_timeline_says_to_unlock_it() -> None:
    strip = _stopped()
    strip.session.timeline.locked = True
    strip.strip.focus_row(_row(strip, ONE))
    strip.key(pygame.K_a)
    assert _said(strip) == "Unlock the timeline to arm"
    strip.strip.toggle_arm_row(_row(strip, ONE))
    assert _said(strip) == "Unlock the timeline to arm"
    assert strip.session.timeline.armed_slots == set()


def test_starting_finishes_a_reorder() -> None:
    strip = _stopped(ONE)
    strip.controls.layer_lifecycle.enter_move_mode(TWO)
    strip.key(pygame.K_r)
    assert strip.session.timeline.recording
    assert strip.controls.layer_lifecycle.move_mode_slot is None


# --- the end of the song


@pytest.mark.parametrize("tap,audio", ((0.0, 0.0), (0.3, 0.0), (0.2, 0.15)))
def test_the_end_of_the_song_stops_the_take_and_records_to_it(
    tap: float, audio: float
) -> None:
    take = Take(ONE, at=105.0)
    player = take.controls.playback.player
    player.set_tap_latency_sec(tap)
    player.set_audio_latency_sec(audio)
    take.press(ONE, 110.0)
    take.play_to(END - 0.1)
    take.strip.tick(0.02)
    assert take.timeline.recording
    take.play_to(END)
    take.strip.tick(0.02)
    assert not take.timeline.recording
    lane = take.timeline.lanes[ONE]
    assert lane_level_at(lane, END - 0.001) > 0.0
    assert all(cue.t < END for cue in lane.cues)
    # One clip comes in at the press, and nothing ends it.
    assert [on for t, on in take.on(ONE) if t > 100.0] == [True]


def test_a_scrub_held_at_the_end_does_not_stop_the_take() -> None:
    take = Take(ONE, at=25.0)
    view = take.timeline.strip_view
    view.held = True
    take.strip.seek_to(END)
    take.strip.tick(0.02)
    assert take.timeline.recording
    take.strip.seek_to(50.0)
    view.held = False
    take.strip.tick(0.02)
    assert take.timeline.recording
    take.strip.seek_to(END)
    take.strip.tick(0.02)
    assert not take.timeline.recording


@pytest.mark.parametrize("latency", (0.0, 0.2))
def test_starting_at_the_end_starts_from_the_beginning(latency: float) -> None:
    strip = _stopped(ONE, at=END)
    player = strip.controls.playback.player
    player.set_audio_latency_sec(latency)
    player.set_tap_latency_sec(latency)
    strip.controls.playback.paused = True
    strip.key(pygame.K_r)
    timeline = strip.session.timeline
    assert timeline.recording
    assert timeline.record_start_sec == 0.0
    assert strip.controls.playhead_sec() == pytest.approx(0.0)
    strip.strip.tick(0.02)
    assert timeline.recording


# --- what stops a take first


def _take_with_a_press() -> Take:
    take = Take(ONE, at=25.0)
    take.press(ONE, 30.0)
    take.play_to(40.0)
    return take


def _assert_kept(take: Take) -> None:
    assert not take.timeline.recording
    assert lane_level_at(take.timeline.lanes[ONE], 35.0) > 0.0
    assert take.controls.edit_history.can_undo


def test_a_save_writes_the_take() -> None:
    take = _take_with_a_press()
    written: list[object] = []
    take.controls._config_save.save = lambda: written.append(
        (take.timeline.recording, take.timeline.lanes[ONE])
    )
    command_by_id("file.save").run(take.controls)
    _assert_kept(take)
    assert written == [(False, take.timeline.lanes[ONE])]


def test_a_saved_take_opens_again(tmp_path) -> None:
    take = _take_with_a_press()
    launch, path = tmp_path / "launch.yaml", tmp_path / "saved.yaml"
    launch.write_text("{}\n")
    cfg = replace(take.controls.cfg, config_path=launch)
    take.controls._config_save._on_save_config = lambda _target: write_session_snapshot(
        path, cfg=cfg, session=take.session
    )
    command_by_id("file.save").run(take.controls)
    _assert_kept(take)
    timeline = parse_timeline_section(
        yaml.safe_load(path.read_text()),
        ParseCtx(layer_slots=tuple(take.session.layers)),
    )
    assert timeline is not None
    lane = timeline.lanes[ONE]
    assert [(cue.t, cue.level) for cue in lane.cues] == [
        (cue.t, cue.level) for cue in take.timeline.lanes[ONE].cues
    ]


@pytest.mark.parametrize(
    "command_id,owner,method",
    (
        ("file.new", "project_switch", "prompt_new"),
        ("file.open", "project_switch", "prompt_open"),
        ("project.render", "project_render", "prompt"),
        ("project.backup", "project_backup", "prompt_back_up"),
        ("project.restore", "project_backup", "prompt_restore"),
    ),
)
def test_leaving_the_edit_stops_the_take_first(
    command_id: str, owner: str, method: str
) -> None:
    take = _take_with_a_press()
    ran: list[bool] = []
    with patch.object(
        getattr(take.controls, owner),
        method,
        lambda *_a: ran.append(take.timeline.recording),
    ):
        command_by_id(command_id).run(take.controls)
    assert ran == [False]
    _assert_kept(take)


def test_quitting_counts_the_take_as_unsaved() -> None:
    take = Take(ONE, at=25.0)
    take.controls._config_save.clear_config_dirty()
    take.press(ONE, 30.0)
    take.play_to(40.0)
    assert take.controls.try_quit() is False
    _assert_kept(take)
    assert take.controls.modal_host.active


def test_curation_stops_the_take_first() -> None:
    take = _take_with_a_press()
    take.controls.editor_mode.request_enter_curation()
    _assert_kept(take)


@pytest.mark.parametrize("clicks", ("tap_sync", "av_sync"))
def test_a_calibration_stops_the_take_first(clicks: str) -> None:
    take = _take_with_a_press()
    getattr(take.controls, clicks)._clicks.pause_transport()
    _assert_kept(take)


def test_the_transport_play_button_stops_the_take_and_pauses() -> None:
    take = _take_with_a_press()
    take.controls.transport.toggle_transport()
    _assert_kept(take)
    assert take.controls.playback.paused
    take.controls.transport.toggle_transport()
    assert not take.controls.playback.paused


def test_stopping_with_no_take_does_and_says_nothing() -> None:
    strip = _stopped(ONE)
    strip.controls.stop_take()
    assert _said(strip) is None


# --- what waits


def _state(take: Take) -> tuple[object, ...]:
    session, timeline = take.session, take.timeline
    return (
        dict(timeline.lanes),
        list(session.layer_z_order),
        session.solo_slot,
        timeline.locked,
        {
            slot: (layer.enabled, layer.locked, list(layer.preset_list))
            for slot, layer in session.layers.items()
        },
        list(session.overlays.text_layers),
        [marker.time for marker in session.song_markers.markers],
        timeline.bar_phase_offset,
        timeline.recording,
    )


def _assert_waits(act: Callable[[Take], object], reason: str) -> None:
    take = Take(ONE, at=25.0)
    take.said()
    before = _state(take)
    act(take)
    assert take.said() == reason
    assert _state(take) == before
    assert not take.controls.modal_host.active


@pytest.mark.parametrize(
    "command_id,verb",
    (
        ("edit.undo", "undo"),
        ("edit.redo", "redo"),
        ("edit.cut", "edit clips"),
        ("edit.paste", "edit clips"),
        ("edit.duplicate", "edit clips"),
        ("edit.select_all", "select clips"),
        ("layers.add", "add layers"),
        ("layers.delete", "delete layers"),
        ("timeline.generate", "generate a timeline"),
        ("timeline.fill_all_rows", "fill or clear rows"),
        ("timeline.snap_clips", "edit clips"),
        ("timeline.snap_song_markers", "edit clips"),
        ("timeline.set_cut_type", "edit clips"),
    ),
)
def test_a_command_waits_and_says_why(command_id: str, verb: str) -> None:
    _assert_waits(
        lambda take: command_by_id(command_id).run(take.controls), wait_text(verb)
    )


def test_a_waiting_command_is_grey_and_its_tooltip_says_why() -> None:
    undo = command_by_id("edit.undo")
    recording = CommandContext(can_undo=True, timeline_recording=True)
    assert not undo.enabled(recording)
    assert undo.wait_reason(recording) == "Stop recording to undo"
    assert undo.wait_reason(CommandContext(can_undo=True)) is None
    take = Take(ONE, at=25.0)
    item = command_menu_item(
        undo, take.controls, disabled_hint="Other"
    )
    assert not item.enabled
    assert item.hint == "Stop recording to undo"


@pytest.mark.parametrize(
    "key,mod",
    (
        (pygame.K_DELETE, 0),
        (pygame.K_k, CTRL),
        (pygame.K_COMMA, 0),
        (pygame.K_PERIOD, 0),
        (pygame.K_b, 0),
        (pygame.K_c, 0),
    ),
)
def test_a_clip_key_waits(key: int, mod: int) -> None:
    def press(take: Take) -> None:
        take.strip.focus_row(_row(take, TWO))
        take.key(key, mod)

    _assert_waits(press, wait_text("edit clips"))


def test_a_clip_drag_waits_and_says_so_once() -> None:
    take = Take(ONE, at=25.0)
    take.compose()
    take.said()
    before = _state(take)
    take.pointer.press(*take.at(TWO, 80.0))
    assert take.said() is None
    take.pointer.motion(*take.at(TWO, 85.0))
    assert take.said() == "Stop recording to edit clips"
    take.pointer.motion(*take.at(TWO, 90.0))
    assert take.said() is None
    take.pointer.release()
    assert _state(take) == before


def test_a_click_on_a_clip_in_a_take_says_nothing() -> None:
    take = Take(ONE, at=25.0)
    take.compose()
    take.said()
    take.click(TWO, 80.0)
    take.pointer.motion(*take.at(TWO, 90.0))
    assert take.said() is None


@pytest.mark.parametrize(
    "act,reason",
    (
        (lambda t: t.strip.toggle_row_solo(_row(t, ONE)), wait_text("solo a layer")),
        (lambda t: t.controls.layer_mutations.enter_solo(TWO), wait_text("solo a layer")),
        (lambda t: t.controls.toggle_timeline_locked(), wait_text("lock the timeline")),
        (lambda t: t.controls.toggle_layer_locked(ONE), wait_text("lock layer 1")),
        (lambda t: t.strip.toggle_row_enabled(_row(t, ONE)), SWITCH_DURING_TAKE_REASON),
        (
            lambda t: t.controls.layer_lifecycle.enter_move_mode(ONE),
            wait_text("reorder layers"),
        ),
        (
            lambda t: t.controls.layer_lifecycle.move_slot_to(ONE, 1),
            wait_text("reorder layers"),
        ),
        (lambda t: t.controls.song_markers.drop(), wait_text("drop markers")),
        (
            lambda t: t.controls.layer_mutations.set_preset_switching_trigger(
                ONE, "timeline"
            ),
            wait_text("change presets"),
        ),
    ),
)
def test_a_button_waits(act: Callable[[Take], object], reason: str) -> None:
    _assert_waits(act, reason)


def test_the_menu_bar_says_why_on_enter() -> None:
    take = Take(ONE, at=25.0)
    take.said()
    controls = take.controls
    menus = build_menus(tuple(take.session.layer_z_order))
    bar = MenuBarState()
    bar.open_menu([menu.label for menu in menus].index("Edit"), menus)
    bar.item_index = [
        getattr(item, "id", None) for item in menus[bar.menu_index].items
    ].index("edit.undo")
    bar.handle_keydown(pygame.K_RETURN, menus, command_context(controls), controls)
    assert take.said() == "Stop recording to undo"


@pytest.mark.parametrize(
    "command_id",
    ("timeline.generate", "timeline.fill_all_rows", "timeline.snap_clips"),
)
def test_a_button_on_a_page_says_why(command_id: str) -> None:
    take = Take(ONE, at=25.0)
    take.said()
    run_inspector_command(take.controls, command_id)
    assert take.said() == command_by_id(command_id).wait_reason(
        command_context(take.controls)
    )
    assert not take.controls.modal_host.active


def test_a_layer_outside_the_take_can_be_locked() -> None:
    take = Take(ONE, at=25.0)
    take.controls.toggle_layer_locked(TWO)
    assert take.session.layers[TWO].locked


@pytest.mark.parametrize(
    "key,verb",
    (
        (pygame.K_z, "undo"),
        (pygame.K_y, "redo"),
        (pygame.K_l, "add layers"),
        (pygame.K_RETURN, "drop markers"),
    ),
)
@pytest.mark.parametrize("region", (ShellRegion.NAVIGATOR, ShellRegion.TIMELINE))
def test_a_shortcut_waits_from_any_panel(
    region: ShellRegion, key: int, verb: str
) -> None:
    editor = Editor(region)
    editor.press(key, CTRL)
    assert editor.said() == wait_text(verb)
    assert editor.timeline.recording


def test_text_layers_can_still_be_switched() -> None:
    take = Take(ONE, at=25.0)
    take.said()
    was = take.session.overlays.text_layers[0].enabled
    take.controls.overlays.text_layers.layer("text_1").set_enabled(not was)
    assert take.session.overlays.text_layers[0].enabled is not was
    assert take.said() is None
