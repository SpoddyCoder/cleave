"""The strip with the timeline off: layer rows are read-only and say why, while
text clips, song markers, and each layer's own switch still work."""

from __future__ import annotations

import pygame
import pytest

from cleave.song_markers import SongMarker
from cleave.timeline import SlotCue, TimelineLane, copy_lane
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.commands import command_by_id, command_context
from cleave.viz.context_menu import ContextMenuEntry, ContextMenuItem, ContextSubmenu
from cleave.viz.layer_visibility import build_timeline_view_state
from cleave.viz.navigator import timeline_row_node_id
from cleave.viz.timeline_clip_edits import (
    TIMELINE_OFF_CLIPS_REASON,
    TIMELINE_OFF_OVERRIDE_REASON,
    TIMELINE_OFF_RECORD_REASON,
)
from cleave.viz.timeline_pointer import TimelinePointer
from cleave.viz.timeline_time_menu import TimelineTimeMenu
from tests.support.confirm import confirm
from tests.support.timeline_strip import A, B, C, LANE, TOP, ComposedStrip

LAYERS = ("layer_1", "layer_2", "layer_3")
CTRL = pygame.KMOD_CTRL
SHIFT = pygame.KMOD_SHIFT


class _OffStrip(ComposedStrip):
    """A strip whose timeline is off over stored clips on every layer."""

    def __init__(self, *, locked: bool = False) -> None:
        super().__init__()
        timeline = self.session.timeline
        timeline.lanes["layer_1"] = copy_lane(LANE)
        timeline.lanes["layer_2"] = TimelineLane(
            baseline=0.0, cues=[SlotCue(20.0, 1.0), SlotCue(60.0, 0.0)]
        )
        timeline.lanes["layer_3"] = TimelineLane(baseline=1.0, cues=[])
        self.session.song_markers.markers = [
            SongMarker(t) for t in (0.0, 20.0, 80.0)
        ]
        timeline.placement_snap = "off"
        timeline.marker_snap = False
        timeline.enabled = False
        timeline.locked = locked
        self.pointer = TimelinePointer(
            self.overlay,
            self.strip,
            self.session,
            markers=self.controls.song_markers,
            time_menu=TimelineTimeMenu(self.controls, self.strip),
            clock=lambda: self.now,
        )
        self.compose()
        self.stored = self.lanes()

    def lanes(self) -> dict[str, TimelineLane]:
        return {
            slot: copy_lane(lane)
            for slot, lane in self.session.timeline.lanes.items()
        }

    def focus(self, key: str) -> None:
        self.strip.focus_row(self.row(key))

    def row(self, key: str) -> int:
        return next(i for i in range(9) if self.strip.row_key(i) == key)

    def said(self) -> str | None:
        """The toast now showing, cleared."""
        message = self.controls.notification_active().message
        self.controls.dismiss_notification()
        return message or None

    def menu(self, key: str, t_sec: float) -> dict[str, ContextMenuEntry]:
        provider = self.pointer.context_menu_at(*self.at(key, t_sec))
        assert provider is not None
        return _flat(provider())


def _flat(entries) -> dict[str, ContextMenuEntry]:
    found: dict[str, ContextMenuEntry] = {}
    for entry in entries:
        if isinstance(entry, (ContextMenuItem, ContextSubmenu)):
            found[entry.id] = entry
        if isinstance(entry, ContextSubmenu):
            found |= _flat(entry.items)
    return found


@pytest.fixture(params=(False, True), ids=("unlocked", "locked"))
def strip(request: pytest.FixtureRequest) -> _OffStrip:
    return _OffStrip(locked=request.param)


# --- layer rows


_EDIT_KEYS = (
    (pygame.K_COMMA, 0),
    (pygame.K_PERIOD, CTRL),
    (pygame.K_b, 0),
    (pygame.K_c, 0),
    (pygame.K_c, SHIFT),
    (pygame.K_k, CTRL),
    (pygame.K_DELETE, 0),
)


@pytest.mark.parametrize(
    ("keys", "reason"),
    (
        (_EDIT_KEYS, TIMELINE_OFF_CLIPS_REASON),
        (
            ((pygame.K_a, 0), (pygame.K_r, 0), (pygame.K_SPACE, CTRL)),
            TIMELINE_OFF_RECORD_REASON,
        ),
        (((pygame.K_RETURN, SHIFT),), TIMELINE_OFF_OVERRIDE_REASON),
    ),
)
def test_keys_on_a_layer_row_say_why_and_change_nothing(
    strip: _OffStrip, keys, reason: str
) -> None:
    timeline = strip.session.timeline
    # Selected while the timeline was on, and out of sight now.
    timeline.clip_selection = ClipSelection.only("layer_1", 10.0)
    strip.focus("layer_1")
    strip.seek(15.0)
    for key, mod in keys:
        strip.said()
        strip.key(key, mod)
        assert strip.said() == reason, pygame.key.name(key)
    assert strip.lanes() == strip.stored
    assert not strip.controls.modal_host.active
    assert not timeline.recording
    assert not timeline.armed_slots and not timeline.override_slots
    assert not strip.controls.edit_history.can_undo


@pytest.mark.parametrize("command", ("edit.cut", "edit.paste", "edit.duplicate"))
def test_clipboard_keys_on_a_layer_row_say_why(strip: _OffStrip, command: str) -> None:
    timeline = strip.session.timeline
    timeline.enabled, locked, timeline.locked = True, timeline.locked, False
    timeline.clip_selection = ClipSelection.only("layer_1", 10.0)
    strip.focus("layer_1")
    command_by_id("edit.copy").run(strip.controls)
    timeline.enabled, timeline.locked = False, locked
    strip.said()

    entry = command_by_id(command)
    assert not entry.enabled(command_context(strip.controls))
    entry.run(strip.controls)
    assert strip.said() == TIMELINE_OFF_CLIPS_REASON
    assert strip.lanes() == strip.stored


def test_pointer_gestures_leave_the_stored_clips_alone(strip: _OffStrip) -> None:
    for key in LAYERS:
        for t_sec in (10.0, 15.0, 20.0, 40.0, 60.0):
            strip.pointer.motion(*strip.at(key, t_sec))
            assert strip.pointer.clip_gesture is None
            strip.click(key, t_sec)
            strip.click(key, t_sec, ctrl=True)
            strip.click(key, t_sec, shift=True)
            strip.double_click(key, t_sec)
            assert strip.selection == set()
    # Clear of the markers, which do move.
    strip.drag("layer_1", 15.0, 35.0)
    strip.drag("layer_2", 60.0, 50.0)
    assert strip.lanes() == strip.stored
    assert not strip.controls.edit_history.can_undo


def test_select_all_and_arrows_find_no_layer_clips(strip: _OffStrip) -> None:
    strip.focus("layer_1")
    command_by_id("edit.select_all").run(strip.controls)
    strip.key(pygame.K_RIGHT)
    strip.key(pygame.K_LEFT)
    strip.key(pygame.K_RETURN)
    assert strip.selection == set()
    assert strip.controls.playhead_sec() == 0.0


def test_a_stored_selection_is_out_of_sight_until_the_timeline_is_on(
    strip: _OffStrip,
) -> None:
    timeline = strip.session.timeline
    timeline.clip_selection = ClipSelection.only("layer_1", 10.0)
    strip.controls.shell_focus.selected_id = timeline_row_node_id("layer_1")
    editor = strip.strip.clip_editor

    def shown() -> bool:
        view = strip.controls.build_view_state(paused=True)
        return "layer_1" in view.timeline.selected_clips

    assert not shown()
    assert editor.selected("layer_1") is None and editor.targets("layer_1") == []
    timeline.enabled = True
    assert shown()


def test_the_row_menu_disables_what_needs_the_timeline(strip: _OffStrip) -> None:
    timeline = strip.session.timeline
    timeline.armed_slots, timeline.override_slots = {"layer_1"}, {"layer_1"}
    menu = strip.menu("layer_1", 15.0)
    for item_id, reason in (
        ("timeline.clip.add", TIMELINE_OFF_CLIPS_REASON),
        ("timeline.clip.paste_here", TIMELINE_OFF_CLIPS_REASON),
        ("timeline.row.override", TIMELINE_OFF_OVERRIDE_REASON),
        ("timeline.row.release_overrides", TIMELINE_OFF_OVERRIDE_REASON),
        ("timeline.row.arm", TIMELINE_OFF_RECORD_REASON),
    ):
        assert (menu[item_id].enabled, menu[item_id].hint) == (False, reason)
    assert not menu["timeline.row.arm"].checked
    assert not menu["timeline.row.override"].checked
    assert "timeline.clip.delete" not in menu
    # What a disabled item would run changes nothing either.
    for entry in menu.values():
        if isinstance(entry, ContextMenuItem) and entry.id.startswith("timeline.clip"):
            entry.run()
    assert strip.lanes() == strip.stored
    assert menu["timeline.row.solo"].enabled


def test_the_ruler_menu_keeps_what_turns_the_timeline_on() -> None:
    strip = _OffStrip()
    entries = _flat(
        TimelineTimeMenu(strip.controls, strip.strip).entries(5.0, 0.1, commands=True)
    )
    for command in ("snap_clips", "snap_to_markers", "set_cut_type"):
        item = entries[f"timeline.{command}"]
        assert (item.enabled, item.hint) == (False, TIMELINE_OFF_CLIPS_REASON)
    assert entries["timeline.generate"].enabled and entries["timeline.reset"].enabled
    strip.session.timeline.enabled = True
    entries = _flat(
        TimelineTimeMenu(strip.controls, strip.strip).entries(5.0, 0.1, commands=True)
    )
    assert entries["timeline.snap_clips"].enabled


# --- the layer's own switch


def _press_header(strip: _OffStrip, target: str, key: str) -> None:
    x = strip.overlay.layout.header_button_x(target) + 2
    strip.pointer.press(x, strip.row_y(strip.row(key)))
    strip.pointer.release()


def test_the_eye_and_number_keys_switch_the_layer(strip: _OffStrip) -> None:
    layer = strip.session.layers["layer_2"]
    _press_header(strip, "eye", "layer_2")
    assert not layer.enabled
    strip.key(pygame.K_2)
    assert layer.enabled
    # From a text row too, and Ctrl is for takes.
    strip.focus(TOP)
    strip.key(pygame.K_2, CTRL)
    assert layer.enabled
    strip.key(pygame.K_2)
    assert not layer.enabled
    assert strip.session.timeline.override_slots == set()
    assert strip.lanes() == strip.stored


def test_a_locked_layer_refuses_its_switch(strip: _OffStrip) -> None:
    layer = strip.session.layers["layer_2"]
    row = strip.row("layer_2")
    assert strip.strip.strip_target_pressable("eye", row)
    layer.locked = True
    assert not strip.strip.strip_target_pressable("eye", row)
    strip.said()
    _press_header(strip, "eye", "layer_2")
    assert layer.enabled
    assert strip.said() == "Unlock layer 2 to turn it on or off"


def test_what_a_press_would_do_agrees_with_the_press(strip: _OffStrip) -> None:
    timeline = strip.session.timeline
    timeline.armed_slots, timeline.override_slots = {"layer_1"}, {"layer_2"}
    pressable = strip.strip.strip_target_pressable
    assert not pressable("record", None)
    for key in LAYERS:
        row = strip.row(key)
        assert not pressable("arm", row) and not pressable("release", row)
        assert pressable("eye", row) and pressable("solo", row)

    strip.strip.toggle_record()
    assert strip.said() == TIMELINE_OFF_RECORD_REASON
    _press_header(strip, "arm", "layer_3")
    assert strip.said() == TIMELINE_OFF_RECORD_REASON
    strip.strip.release_row_override(strip.row("layer_2"))
    assert not timeline.recording
    # Kept for when the timeline is back on.
    assert timeline.armed_slots == {"layer_1"}
    assert timeline.override_slots == {"layer_2"}


def test_a_take_left_running_can_still_be_stopped() -> None:
    strip = _OffStrip()
    timeline = strip.session.timeline
    timeline.enabled = True
    timeline.armed_slots = {"layer_1"}
    strip.key(pygame.K_r)
    assert timeline.recording
    timeline.enabled = False
    strip.key(pygame.K_r)
    assert not timeline.recording


# --- text rows


def _spans(strip: _OffStrip) -> list[tuple[float, float]]:
    return [(round(c.start), round(c.end)) for c in strip.clips()]


def test_every_text_edit_works(strip: _OffStrip) -> None:
    strip.drag(TOP, 65.0, 85.0)
    assert _spans(strip) == [(10, 20), (20, 30), (80, 90)]
    strip.drag(TOP, 89.9, 95.0)
    assert _spans(strip)[-1] == (80, 95)
    strip.seek(85.0)
    strip.key(pygame.K_k, CTRL)
    assert _spans(strip)[-2:] == [(80, 85), (85, 95)]
    strip.compose()
    strip.click(TOP, 90.0)
    strip.delete()
    assert _spans(strip) == [(10, 20), (20, 30), (80, 85)]

    strip.click(TOP, 15.0)
    command_by_id("edit.copy").run(strip.controls)
    strip.seek(40.0)
    command_by_id("edit.paste").run(strip.controls)
    assert (40, 50) in _spans(strip)
    command_by_id("edit.duplicate").run(strip.controls)
    assert (50, 60) in _spans(strip)
    command_by_id("edit.cut").run(strip.controls)
    assert (50, 60) not in _spans(strip)
    command_by_id("edit.select_all").run(strip.controls)
    assert {start for key, start in strip.selection if key == TOP} == {
        clip.start for clip in strip.clips()
    }

    before = len(strip.clips())
    strip.double_click(TOP, 100.0)
    assert strip.controls.modal_host.active
    assert len(strip.clips()) == before + 1
    assert strip.lanes() == strip.stored


def test_text_menu_items_are_enabled(strip: _OffStrip) -> None:
    menu = strip.menu(TOP, 65.0)
    for item_id in ("edit_text", "split_here", "cut", "duplicate", "delete"):
        assert menu[f"timeline.clip.{item_id}"].enabled, item_id
    menu["timeline.clip.delete"].run()
    confirm(strip.controls.modal_host)
    assert strip.clips() == (A, B)
    assert C not in strip.clips()


# --- song markers


def _ruler_y(strip: _OffStrip) -> float:
    x = strip.at("layer_1", 20.0)[0]
    return next(
        float(y)
        for y in range(200)
        if (hit := strip.overlay.hit_at(x, y)) is not None
        and hit.row is None
        and hit.marker_index == 1
    )


@pytest.mark.parametrize("over_clip", (False, True))
def test_a_marker_drags_and_carries_the_hidden_clips(over_clip: bool) -> None:
    strip = _OffStrip()
    x, row_y = strip.at("layer_3", 20.0)
    # A clip Cleave placed runs through the marker's line; it takes no press.
    y = row_y if over_clip else _ruler_y(strip)
    strip.pointer.motion(x, y)
    assert strip.pointer.marker_grabbable
    strip.said()
    strip.pointer.press(x, y)
    strip.pointer.motion(strip.at("layer_3", 30.0)[0], y)
    strip.pointer.release()

    placed = strip.session.song_markers.times[1]
    assert placed == pytest.approx(30.0, abs=0.2)
    lanes = strip.session.timeline.lanes
    assert [cue.t for cue in lanes["layer_1"].cues] == [10.0, placed]
    assert [cue.t for cue in lanes["layer_2"].cues] == [placed, 60.0]
    # The clips are out of sight, so the message leaves them out.
    message = strip.said()
    assert message is not None and message.startswith("Song marker moved")
    assert "clip" not in message

    strip.controls.undo()
    assert strip.lanes() == strip.stored


def test_typing_a_marker_time_says_nothing_about_hidden_clips() -> None:
    strip = _OffStrip()
    strip.said()
    strip.controls.song_markers.set_time(1, 30.0)
    assert strip.said() is None
    assert strip.session.timeline.lanes["layer_1"].cues[1].t == 30.0


def test_a_locked_timeline_holds_its_markers() -> None:
    strip = _OffStrip(locked=True)
    assert not strip.controls.song_markers.can_drag(1)


# --- and back on


def test_stored_clips_come_back_as_they_were(strip: _OffStrip) -> None:
    strip.focus("layer_1")
    for key, mod in _EDIT_KEYS:
        strip.key(key, mod)
    strip.drag("layer_1", 15.0, 35.0)
    strip.key(pygame.K_1)
    strip.key(pygame.K_1)
    strip.controls.set_timeline_enabled(True)
    strip.session.timeline.panel_open = True
    state = build_timeline_view_state(strip.session, 0.0, strip.duration)
    assert state.lanes == strip.stored
    assert state.derived_slots == frozenset()
    strip.session.timeline.locked = False
    strip.compose()
    strip.click("layer_1", 15.0)
    assert strip.selection == {("layer_1", 10.0)}
