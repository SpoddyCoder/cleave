"""Rows that follow their stems are read-only and say why, while text clips,
song markers, and each layer's own switch still work."""

from __future__ import annotations

import pygame
import pytest

from cleave.song_markers import SongMarker
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.commands import command_by_id, command_context
from cleave.viz.context_menu import ContextMenuEntry, ContextMenuItem, ContextSubmenu
from cleave.viz.row_lanes import give_own_clips
from cleave.viz.navigator import timeline_row_node_id
from cleave.viz.timeline_clip_edits import FOLLOWS_STEM_REASON
from cleave.viz.timeline_pointer import TimelinePointer
from cleave.viz.timeline_time_menu import TimelineTimeMenu
from tests.support.confirm import confirm
from tests.support.timeline_strip import A, B, C, LANE, TOP, ComposedStrip

LAYERS = ("layer_1", "layer_2", "layer_3")
CTRL = pygame.KMOD_CTRL
SHIFT = pygame.KMOD_SHIFT


class _FollowingStrip(ComposedStrip):
    """A strip where every layer follows its stem."""

    def __init__(self, *, locked: bool = False) -> None:
        super().__init__(follow_stem=True)
        timeline = self.session.timeline
        self.session.song_markers.markers = [
            SongMarker(t) for t in (0.0, 20.0, 80.0)
        ]
        timeline.placement_snap = "off"
        timeline.marker_snap = False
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

    def untouched(self) -> bool:
        """No row was given clips of its own."""
        layers = self.session.layers.values()
        return not self.session.timeline.lanes and all(
            layer.follow_stem for layer in layers
        )

    def take_over(self, slot: str) -> None:
        give_own_clips(self.session, slot, LANE)
        self.compose()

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
def strip(request: pytest.FixtureRequest) -> _FollowingStrip:
    return _FollowingStrip(locked=request.param)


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
_RECORD_KEYS = ((pygame.K_a, 0),)


def test_keys_on_a_layer_row_say_why_and_change_nothing(
    strip: _FollowingStrip,
) -> None:
    timeline = strip.session.timeline
    timeline.clip_selection = ClipSelection.only("layer_1", 10.0)
    strip.focus("layer_1")
    strip.seek(15.0)
    for key, mod in (*_EDIT_KEYS, *_RECORD_KEYS):
        strip.said()
        strip.key(key, mod)
        assert strip.said() == FOLLOWS_STEM_REASON, pygame.key.name(key)
    assert strip.untouched()
    assert not strip.controls.modal_host.active
    assert not timeline.recording
    assert not timeline.armed_slots
    assert not strip.controls.edit_history.can_undo


@pytest.mark.parametrize("command", ("edit.cut", "edit.paste", "edit.duplicate"))
def test_clipboard_keys_on_a_layer_row_say_why(strip: _FollowingStrip, command: str) -> None:
    timeline = strip.session.timeline
    locked, timeline.locked = timeline.locked, False
    strip.take_over("layer_2")
    timeline.clip_selection = ClipSelection.only("layer_2", 10.0)
    strip.focus("layer_2")
    command_by_id("edit.copy").run(strip.controls)
    del timeline.lanes["layer_2"]
    strip.session.layers["layer_2"].follow_stem = True
    timeline.locked = locked
    timeline.clip_selection = ClipSelection.only("layer_1", 0.0)
    strip.focus("layer_1")
    strip.said()

    entry = command_by_id(command)
    assert not entry.enabled(command_context(strip.controls))
    entry.run(strip.controls)
    assert strip.said() == FOLLOWS_STEM_REASON
    assert strip.untouched()


def test_pointer_gestures_leave_the_stored_clips_alone(strip: _FollowingStrip) -> None:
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
    assert strip.untouched()
    assert not strip.controls.edit_history.can_undo


def test_select_all_and_arrows_find_no_layer_clips(strip: _FollowingStrip) -> None:
    strip.focus("layer_1")
    command_by_id("edit.select_all").run(strip.controls)
    strip.key(pygame.K_RIGHT)
    strip.key(pygame.K_LEFT)
    strip.key(pygame.K_RETURN)
    assert strip.selection == set()
    assert strip.controls.playhead_sec() == 0.0


def test_a_row_that_follows_shows_no_selected_clip(strip: _FollowingStrip) -> None:
    timeline = strip.session.timeline
    timeline.clip_selection = ClipSelection.only("layer_1", 0.0)
    strip.controls.shell_focus.selected_id = timeline_row_node_id("layer_1")
    editor = strip.strip.clip_editor
    view = strip.controls.build_view_state(paused=True)
    assert "layer_1" not in view.timeline.selected_clips
    assert editor.selected("layer_1") is None and editor.targets("layer_1") == []


def test_the_row_menu_disables_what_needs_own_clips(strip: _FollowingStrip) -> None:
    menu = strip.menu("layer_1", 15.0)
    for item_id, reason in (
        ("timeline.clip.add", FOLLOWS_STEM_REASON),
        ("timeline.clip.paste_here", FOLLOWS_STEM_REASON),
        ("timeline.row.arm", FOLLOWS_STEM_REASON),
    ):
        assert (menu[item_id].enabled, menu[item_id].hint) == (False, reason)
    assert not menu["timeline.row.arm"].checked
    assert "timeline.clip.delete" not in menu
    # What a disabled item would run changes nothing either.
    for entry in menu.values():
        if isinstance(entry, ContextMenuItem) and entry.id.startswith("timeline.clip"):
            entry.run()
    assert strip.untouched()
    assert menu["timeline.row.solo"].enabled


def test_the_ruler_menu_keeps_generate_and_reset() -> None:
    strip = _FollowingStrip()
    entries = _flat(
        TimelineTimeMenu(strip.controls, strip.strip).entries(5.0, 0.1, commands=True)
    )
    assert entries["timeline.generate"].enabled and entries["timeline.reset"].enabled


@pytest.mark.parametrize("command", ("snap_clips", "set_cut_type"))
def test_whole_strip_edits_find_no_clips(command: str) -> None:
    strip = _FollowingStrip()
    strip.said()
    command_by_id(f"timeline.{command}").run(strip.controls)
    assert not strip.controls.modal_host.active
    message = strip.said()
    assert message is not None and message.startswith("No timeline clips")


def test_a_row_with_its_own_clips_beside_them_is_edited_as_usual() -> None:
    strip = _FollowingStrip()
    strip.take_over("layer_2")
    strip.click("layer_2", 15.0)
    assert strip.selection == {("layer_2", 10.0)}
    strip.drag("layer_2", 15.0, 45.0)
    moved = strip.session.timeline.lanes["layer_2"]
    assert moved.cues[0].t == pytest.approx(40.0, abs=0.2)
    assert set(strip.session.timeline.lanes) == {"layer_2"}
    # A click there and on a row that follows its stem says which can be armed.
    strip.focus("layer_1")
    strip.key(pygame.K_a)
    strip.focus("layer_2")
    strip.key(pygame.K_a)
    assert strip.session.timeline.armed_slots == {"layer_2"}


# --- the layer's own switch


def _press_header(strip: _FollowingStrip, target: str, key: str) -> None:
    x = strip.overlay.layout.header_button_x(target) + 2
    strip.pointer.press(x, strip.row_y(strip.row(key)))
    strip.pointer.release()


def test_power_switches_the_layer_and_number_keys_do_not(strip: _FollowingStrip) -> None:
    layer = strip.session.layers["layer_2"]
    _press_header(strip, "power", "layer_2")
    assert not layer.enabled
    for key in ("layer_1", TOP):
        strip.focus(key)
        strip.key(pygame.K_2)
        strip.key(pygame.K_2, CTRL)
        assert not layer.enabled
    _press_header(strip, "power", "layer_2")
    assert layer.enabled
    assert strip.untouched()


def test_a_locked_layer_refuses_its_switch(strip: _FollowingStrip) -> None:
    layer = strip.session.layers["layer_2"]
    row = strip.row("layer_2")
    assert strip.strip.strip_target_pressable("power", row)
    layer.locked = True
    assert not strip.strip.strip_target_pressable("power", row)
    strip.said()
    _press_header(strip, "power", "layer_2")
    assert layer.enabled
    assert strip.said() == "Unlock layer 2 to turn it on or off"


def test_what_a_press_would_do_agrees_with_the_press(strip: _FollowingStrip) -> None:
    timeline = strip.session.timeline
    pressable = strip.strip.strip_target_pressable
    assert not pressable("record", None)
    for key in LAYERS:
        row = strip.row(key)
        assert not pressable("arm", row) and not pressable("number", row)
        assert pressable("power", row) and pressable("solo", row)

    _press_header(strip, "arm", "layer_3")
    assert strip.said() == FOLLOWS_STEM_REASON
    assert not timeline.armed_slots


# --- text rows


def _spans(strip: _FollowingStrip) -> list[tuple[float, float]]:
    return [(round(c.start), round(c.end)) for c in strip.clips()]


def test_every_text_edit_works(strip: _FollowingStrip) -> None:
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
    assert strip.untouched()


def test_text_menu_items_are_enabled(strip: _FollowingStrip) -> None:
    menu = strip.menu(TOP, 65.0)
    for item_id in ("edit_text", "split_here", "cut", "duplicate", "delete"):
        assert menu[f"timeline.clip.{item_id}"].enabled, item_id
    menu["timeline.clip.delete"].run()
    confirm(strip.controls.modal_host)
    assert strip.clips() == (A, B)
    assert C not in strip.clips()


# --- song markers


def _ruler_y(strip: _FollowingStrip) -> float:
    x = strip.at("layer_1", 20.0)[0]
    return next(
        float(y)
        for y in range(200)
        if (hit := strip.overlay.hit_at(x, y)) is not None
        and hit.row is None
        and hit.marker_index == 1
    )


@pytest.mark.parametrize("over_clip", (False, True))
def test_a_marker_drags_over_a_placed_clip(over_clip: bool) -> None:
    strip = _FollowingStrip()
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
    message = strip.said()
    assert message is not None and message.startswith("Song marker moved")
    assert "clip" not in message
    assert strip.untouched()
    strip.controls.undo()
    assert strip.session.song_markers.times[1] == 20.0


def test_a_locked_timeline_holds_its_markers() -> None:
    strip = _FollowingStrip(locked=True)
    assert not strip.controls.song_markers.can_drag(1)
