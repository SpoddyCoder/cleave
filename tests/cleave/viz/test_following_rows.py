"""The strip while its rows follow their stems: selecting, locks, text clips,
song markers, and each layer's own switch. ``test_row_takeover`` has the edits."""

from __future__ import annotations

import pygame
import pytest

from cleave.song_markers import SongMarker
from cleave.viz.commands import command_by_id
from cleave.viz.context_menu import ContextMenuEntry, ContextMenuItem, ContextSubmenu
from cleave.viz.navigator import timeline_row_node_id
from cleave.viz.timeline_pointer import TimelinePointer
from cleave.viz.timeline_time_menu import TimelineTimeMenu
from tests.support.confirm import confirm
from tests.support.timeline_strip import A, B, C, TOP, ComposedStrip

LAYERS = ("layer_1", "layer_2", "layer_3")
CTRL = pygame.KMOD_CTRL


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


def test_a_click_selects_and_changes_nothing(strip: _FollowingStrip) -> None:
    """These rows have one clip each, for the whole song."""
    strip.click("layer_1", 15.0)
    assert strip.selection == {("layer_1", 0.0)}
    strip.click("layer_2", 15.0, ctrl=True)
    assert strip.selection == {("layer_1", 0.0), ("layer_2", 0.0)}
    # From the anchor, the clip pressed last.
    strip.click("layer_3", 15.0, shift=True)
    assert strip.selection == {("layer_2", 0.0), ("layer_3", 0.0)}
    strip.double_click("layer_1", 15.0)
    strip.focus("layer_1")
    command_by_id("edit.select_all").run(strip.controls)
    assert strip.selection == {(key, 0.0) for key in LAYERS}
    assert strip.untouched()
    assert not strip.controls.edit_history.can_undo


def test_the_pointer_offers_what_the_lock_allows() -> None:
    for locked, layer_locked, gesture in (
        (False, False, "move"),
        (True, False, None),
        (False, True, None),
    ):
        strip = _FollowingStrip(locked=locked)
        strip.session.layers["layer_1"].locked = layer_locked
        strip.pointer.motion(*strip.at("layer_1", 15.0))
        assert strip.pointer.clip_gesture == gesture


def test_a_locked_timeline_refuses_every_edit() -> None:
    strip = _FollowingStrip(locked=True)
    strip.click("layer_1", 15.0)
    strip.seek(15.0)
    for key, mod in (
        (pygame.K_COMMA, 0),
        (pygame.K_b, 0),
        (pygame.K_c, 0),
        (pygame.K_k, CTRL),
        (pygame.K_DELETE, 0),
        (pygame.K_a, 0),
    ):
        strip.key(key, mod)
    strip.drag("layer_1", 119.9, 60.0)
    for command in ("edit.cut", "edit.duplicate"):
        command_by_id(command).run(strip.controls)
    menu = strip.menu("layer_1", 15.0)
    assert menu["timeline.clip.delete"].hint == "Unlock the timeline to edit clips"
    assert menu["timeline.row.arm"].hint == "Unlock the timeline to arm"
    assert strip.untouched()
    assert not strip.controls.modal_host.active


def test_the_row_page_shows_the_selected_clip(strip: _FollowingStrip) -> None:
    strip.click("layer_1", 15.0)
    strip.controls.shell_focus.selected_id = timeline_row_node_id("layer_1")
    view = strip.controls.build_view_state(paused=True)
    assert view.timeline.selected_clips["layer_1"].start == 0.0


def test_the_ruler_menu_keeps_generate_and_reset() -> None:
    strip = _FollowingStrip()
    entries = _flat(
        TimelineTimeMenu(strip.controls, strip.strip).entries(5.0, 0.1, commands=True)
    )
    assert entries["timeline.generate"].enabled and entries["timeline.fill_all_rows"].enabled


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
    assert strip.said() == "Unlock visualizer 2 to turn it on or off"


def test_what_a_press_would_do_agrees_with_the_press(strip: _FollowingStrip) -> None:
    timeline = strip.session.timeline
    pressable = strip.strip.strip_target_pressable
    assert not pressable("record", None)
    for key in LAYERS:
        row = strip.row(key)
        assert pressable("arm", row) is not timeline.locked
        assert not pressable("number", row)
        assert pressable("power", row) and pressable("solo", row)

    _press_header(strip, "arm", "layer_3")
    assert timeline.armed_slots == (set() if timeline.locked else {"layer_3"})
    # Arming is not an edit.
    assert strip.untouched()


# --- text rows


def _spans(strip: _FollowingStrip) -> list[tuple[float, float]]:
    return [(round(c.start), round(c.end)) for c in strip.clips()]


def test_every_text_edit_works() -> None:
    strip = _FollowingStrip()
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


def test_text_menu_items_follow_the_timeline_lock(strip: _FollowingStrip) -> None:
    menu = strip.menu(TOP, 65.0)
    locked = strip.session.timeline.locked
    for item_id in ("edit_text", "split_here", "cut", "duplicate", "delete"):
        item = menu[f"timeline.clip.{item_id}"]
        assert item.enabled is not locked, item_id
        if locked:
            assert item.hint.startswith("Unlock the timeline to "), item_id
    if locked:
        return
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


def test_a_marker_drag_leaves_the_rows_following() -> None:
    strip = _FollowingStrip()
    x, y = strip.at("layer_3", 20.0)[0], _ruler_y(strip)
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
    # The one edge is a text clip's, which sat on the marker.
    assert message.endswith(", with 1 clip edge")
    assert strip.untouched()
    strip.controls.undo()
    assert strip.session.song_markers.times[1] == 20.0


def test_a_locked_timeline_holds_its_markers() -> None:
    strip = _FollowingStrip(locked=True)
    assert not strip.controls.song_markers.can_drag(1)
