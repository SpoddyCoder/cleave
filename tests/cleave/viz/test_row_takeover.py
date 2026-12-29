"""An edit to a row that follows its stem makes the row the user's own, and
changes nothing else: not the picture at any other moment, nor any other row."""

from __future__ import annotations

from collections.abc import Callable
from unittest.mock import MagicMock

import pygame
import pytest

from cleave.timeline import clip_shown_preset, lane_clips, whole_song_lane
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.commands import command_by_id
from cleave.viz.layer import StemLayer
from cleave.viz.layer_problems import layer_problems
from cleave.viz.layer_visibility import apply_layer_visibility
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_lanes import row_lane
from cleave.viz.row_spec import section_locked
from cleave.viz.timeline_clip_edits import drop_moved_selection
from tests.support.confirm import confirm
from tests.support.preset_list import entries
from tests.support.stem_signals import BAR_SEC, bar_signals
from tests.support.timeline_strip import ComposedStrip
from tests.support.viz import choose_modal_option

A, B, C, D = entries("/p/a.milk", "/p/b.milk", "/p/c.milk", "/p/d.milk")
BARS = [1.0, 1.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0]
DURATION = len(BARS) * BAR_SEC
SLOTS = ("layer_1", "layer_2", "layer_3")
SLOT = "layer_3"
# The vocals' clips: bars 0 to 2, 3 to 4, and 5 to 7.
FIRST, MIDDLE, LAST = 0.0, 3 * BAR_SEC, 5 * BAR_SEC
CTRL = pygame.KMOD_CTRL
OWN_CLIPS = "3 Vocals now has its own clips"


class _Strip(ComposedStrip):
    """Every layer follows its stem, and the vocals come and go."""

    def __init__(self, *presets, mode: str = "stack") -> None:
        super().__init__(
            texts=False,
            follow_stem=True,
            duration_sec=DURATION,
            bar_times=tuple(i * BAR_SEC for i in range(len(BARS))),
        )
        session = self.session
        on = [1.0] * len(BARS)
        session.signals = bar_signals({"drums": on, "bass": on, "vocals": BARS})
        session.layout.mode = mode
        timeline = session.timeline
        timeline.stem_hold_bars = 1
        timeline.placement_snap = "off"
        timeline.marker_snap = False
        layer = session.layers[SLOT]
        layer.preset_switching = "on"
        layer.preset_switching_trigger = "timeline"
        layer.preset_list = list(presets or (A, B, C))
        self.strip.focus_row(SLOTS.index(SLOT))
        self.said()
        self.compose()

    @property
    def editor(self):
        return self.controls.clip_editor

    @property
    def layer(self):
        return self.session.layers[SLOT]

    def select(self, *starts: float) -> None:
        self.session.timeline.clip_selection = ClipSelection.of(
            (SLOT, start) for start in starts
        )

    def said(self) -> str | None:
        message = self.controls.notification_active().message
        self.controls.dismiss_notification()
        return message or None

    def lane_clips(self, slot: str = SLOT):
        return lane_clips(row_lane(self.session, slot), duration_sec=DURATION)

    def spans(self) -> list[tuple[float, float]]:
        return [(clip.start, clip.end) for clip in self.lane_clips()]

    def state(self) -> tuple:
        """What Undo has to bring back."""
        session = self.session
        return (
            dict(session.timeline.lanes),
            {slot: layer.follow_stem for slot, layer in session.layers.items()},
            {slot: list(layer.preset_list) for slot, layer in session.layers.items()},
            {slot: self.lane_clips(slot) for slot in SLOTS},
        )

    def picture(self, t_sec: float) -> dict[str, tuple]:
        layers = {
            slot: StemLayer(
                slot=slot, pm=MagicMock(), fbo=MagicMock(), playlist=MagicMock()
            )
            for slot in SLOTS
        }
        apply_layer_visibility(self.session, layers, t_sec)
        found = {}
        for slot, layer in layers.items():
            clips = self.lane_clips(slot)
            clip = next((c for c in clips if c.start <= t_sec < c.end), None)
            preset = None if clip is None else clip_shown_preset(clips, clip)
            found[slot] = (
                layer.fbo.enabled,
                layer.visibility_level,
                layer.fbo.blend_mode,
                preset,
            )
        return found

    def pictures(self) -> dict[float, dict[str, tuple]]:
        steps = int(DURATION * 5)
        return {
            t: self.picture(t) for t in (0.05 + i / 5 for i in range(steps))
        }


def _drag(strip: _Strip) -> None:
    strip.drag(SLOT, MIDDLE + 1.0, MIDDLE + 1.5)


def _trim(strip: _Strip) -> None:
    strip.select(MIDDLE)
    strip.editor.trim_to(SLOT, "end", 4 * BAR_SEC - 0.5)


def _add(strip: _Strip) -> None:
    strip.strip.add_clip_at(SLOT, 2 * BAR_SEC + 0.5)


def _paste(strip: _Strip) -> None:
    strip.select(MIDDLE)
    command_by_id("edit.copy").run(strip.controls)
    strip.seek(MIDDLE + 0.5)
    command_by_id("edit.paste").run(strip.controls)


def _delete(strip: _Strip) -> None:
    strip.select(MIDDLE)
    strip.delete()


def _cut(strip: _Strip) -> None:
    strip.select(MIDDLE)
    command_by_id("edit.cut").run(strip.controls)


def _split(strip: _Strip) -> None:
    strip.seek(MIDDLE + 1.0)
    strip.key(pygame.K_k, CTRL)


def _key(key: int) -> Callable[[_Strip], None]:
    def press(strip: _Strip) -> None:
        strip.select(MIDDLE)
        strip.key(key)

    return press


def _preset(strip: _Strip) -> None:
    strip.select(MIDDLE)
    strip.editor.set_preset(SLOT, D)


def _record(strip: _Strip) -> None:
    timeline = strip.session.timeline
    timeline.armed_slots.add(SLOT)
    strip.seek(MIDDLE + 0.5)
    strip.key(pygame.K_r)
    assert timeline.recording and not strip.layer.follow_stem
    strip.seek(MIDDLE + 1.0)
    strip.key(pygame.K_3)
    strip.seek(MIDDLE + 1.5)
    strip.key(pygame.K_r)
    assert not timeline.recording


_MID = (MIDDLE, 4 * BAR_SEC)
# Each edit, and the span of the song it may change, before fades.
_EDITS: dict[str, tuple[Callable[[_Strip], None], tuple[float, float]]] = {
    "drag": (_drag, (MIDDLE, 4 * BAR_SEC + 1.0)),
    "trim": (_trim, _MID),
    "add": (_add, (2 * BAR_SEC, MIDDLE)),
    "paste": (_paste, (MIDDLE, 4 * BAR_SEC + 1.0)),
    "delete": (_delete, _MID),
    "cut clips": (_cut, _MID),
    "split": (_split, _MID),
    "opacity": (_key(pygame.K_COMMA), _MID),
    "blend": (_key(pygame.K_b), _MID),
    "cut in": (_key(pygame.K_c), _MID),
    "preset": (_preset, _MID),
    "record": (_record, _MID),
}
_each_edit = pytest.mark.parametrize("name", _EDITS)


@_each_edit
@pytest.mark.parametrize("mode", ("stack", "split"))
def test_an_edit_changes_nothing_at_any_other_moment(name: str, mode: str) -> None:
    edit, (low, high) = _EDITS[name]
    strip = _Strip(mode=mode)
    before = strip.pictures()
    edit(strip)
    assert not strip.layer.follow_stem
    assert strip.said() == OWN_CLIPS
    # The fades at the edges of what changed.
    pad = 1.1
    for t, was in before.items():
        now = strip.picture(t)
        for slot in SLOTS:
            if slot != SLOT or not low - pad < t < high + pad:
                assert now[slot] == was[slot], (slot, t)
    assert all(strip.session.layers[slot].follow_stem for slot in SLOTS[:2])


@_each_edit
def test_one_undo_puts_the_row_back_and_redo_repeats_it(name: str) -> None:
    strip = _Strip()
    before = strip.state()
    _EDITS[name][0](strip)
    after = strip.state()
    assert after != before
    strip.controls.undo()
    assert strip.state() == before
    assert not strip.controls.edit_history.can_undo
    strip.controls.redo()
    assert strip.state() == after


@pytest.mark.parametrize("name", [name for name in _EDITS if name != "record"])
def test_a_locked_layer_refuses_the_edit(name: str) -> None:
    strip = _Strip()
    before = strip.state()
    strip.layer.locked = True
    if name == "delete":
        strip.select(MIDDLE)
        strip.key(pygame.K_DELETE)
        assert not strip.controls.modal_host.active
    else:
        _EDITS[name][0](strip)
    assert strip.state() == before
    assert not strip.controls.edit_history.can_undo
    if name != "drag":
        # The pointer shows that a drag there cannot start.
        assert strip.said() == "Unlock layer 3 to change its clips"


@pytest.mark.parametrize("follow", (True, False))
def test_a_locked_layer_refuses_arming_and_recording(follow: bool) -> None:
    strip = _Strip()
    if not follow:
        _trim(strip)
    before = strip.state()
    strip.layer.locked = True
    row = SLOTS.index(SLOT)
    assert not strip.strip.strip_target_pressable("arm", row)
    strip.key(pygame.K_a)
    assert strip.said() == "Unlock layer 3 to record it"
    assert not strip.session.timeline.armed_slots
    # Armed first, locked after.
    strip.session.timeline.armed_slots.add(SLOT)
    strip.key(pygame.K_r)
    assert not strip.session.timeline.recording
    assert strip.state() == before


def test_a_locked_layer_in_a_selection_holds_all_of_it() -> None:
    strip = _Strip()
    before = strip.state()
    strip.layer.locked = True
    strip.strip.focus_row(0)
    strip.session.timeline.clip_selection = ClipSelection.of(
        (("layer_1", 0.0), (SLOT, MIDDLE))
    )
    for key, mod in ((pygame.K_COMMA, 0), (pygame.K_b, 0), (pygame.K_k, CTRL)):
        strip.said()
        strip.seek(MIDDLE + 1.0)
        strip.key(key, mod)
        assert strip.said() == "Unlock layer 3 to change its clips"
    assert strip.state() == before


# --- drags


@pytest.mark.parametrize("own", (False, True))
def test_esc_during_a_drag_changes_nothing_and_says_nothing(own: bool) -> None:
    strip = _Strip()
    if own:
        _trim(strip)
        strip.said()
        strip.compose()
    before = strip.state()
    steps = strip.controls.edit_history.undo_label
    strip.drag(SLOT, MIDDLE + 1.0, MIDDLE + 1.8, drop=False)
    assert not strip.layer.follow_stem
    assert strip.spans()[1][0] > MIDDLE
    assert strip.said() is None
    strip.key(pygame.K_ESCAPE)
    strip.pointer.release()
    assert strip.state() == before
    assert strip.said() is None
    assert strip.controls.edit_history.undo_label == steps


def test_a_drag_put_back_where_it_began_leaves_the_row_following() -> None:
    strip = _Strip()
    before = strip.state()
    strip.drag(SLOT, MIDDLE + 1.0, MIDDLE + 1.8, drop=False)
    strip.pointer.motion(*strip.at(SLOT, MIDDLE + 1.0))
    strip.pointer.release()
    assert strip.state() == before
    assert strip.said() is None
    assert not strip.controls.edit_history.can_undo


def test_a_trim_handle_works_on_a_stems_clip() -> None:
    strip = _Strip()
    end = 4 * BAR_SEC
    strip.pointer.motion(*strip.at(SLOT, end - 0.01))
    assert strip.pointer.clip_gesture == "trim_end"
    strip.drag(SLOT, end - 0.01, end - 0.5)
    assert strip.spans()[1] == (MIDDLE, pytest.approx(end - 0.5, abs=0.05))
    assert strip.said() == OWN_CLIPS


def test_another_edit_during_a_drag_keeps_the_drag_and_says_so() -> None:
    strip = _Strip()
    strip.drag(SLOT, MIDDLE + 1.0, MIDDLE + 1.8, drop=False)
    with strip.controls.edit_history.recording("Other"):
        pass
    assert strip.said() == OWN_CLIPS
    strip.pointer.release()
    strip.controls.undo()
    assert strip.layer.follow_stem


# --- the message


def test_the_message_comes_once_and_names_the_rows() -> None:
    strip = _Strip()
    strip.select(MIDDLE)
    strip.key(pygame.K_COMMA)
    assert strip.said() == OWN_CLIPS
    strip.key(pygame.K_COMMA)
    assert strip.said() is None

    strip = _Strip()
    strip.strip.focus_row(0)
    timeline = strip.session.timeline
    timeline.clip_selection = ClipSelection.of(((s, 0.0) for s in SLOTS[:2]))
    strip.key(pygame.K_COMMA)
    assert strip.said() == "1 Drums and 2 Bass now have their own clips"

    strip = _Strip()
    strip.session.timeline.clip_selection = ClipSelection.of(((s, 0.0) for s in SLOTS))
    strip.key(pygame.K_COMMA)
    assert strip.said() == "Layers 1, 2 and 3 now have their own clips"


# --- takes


def test_a_take_with_no_change_leaves_the_row_following() -> None:
    strip = _Strip()
    before = strip.state()
    strip.session.timeline.armed_slots.add(SLOT)
    strip.seek(MIDDLE + 0.5)
    strip.key(pygame.K_r)
    strip.seek(MIDDLE + 1.0)
    strip.key(pygame.K_r)
    assert strip.state() == before
    assert strip.said() is None


def test_a_row_armed_during_a_take_joins_its_undo_step() -> None:
    strip = _Strip()
    before = strip.state()
    timeline = strip.session.timeline
    timeline.armed_slots.add("layer_1")
    strip.seek(MIDDLE + 0.2)
    strip.key(pygame.K_r)
    assert strip.layer.follow_stem
    strip.key(pygame.K_a)
    assert timeline.in_take(SLOT) and not strip.layer.follow_stem
    strip.seek(MIDDLE + 0.8)
    strip.key(pygame.K_3)
    strip.seek(MIDDLE + 1.4)
    strip.key(pygame.K_r)
    assert strip.said() == OWN_CLIPS
    assert strip.session.layers["layer_1"].follow_stem
    strip.controls.undo()
    assert strip.state() == before


def test_a_layer_cannot_be_locked_in_a_take() -> None:
    strip = _Strip()
    layer = strip.session.layers["layer_1"]
    strip.session.timeline.armed_slots.add("layer_1")
    strip.key(pygame.K_r)
    strip.controls.toggle_layer_locked("layer_1")
    assert not layer.locked
    assert strip.said() == "Stop recording to lock layer 1"


# --- presets


def test_a_freed_preset_goes_behind_the_spares() -> None:
    strip = _Strip(A, B, C, D)
    _delete(strip)
    assert [clip.preset for clip in strip.lane_clips()] == [A, C]
    assert strip.layer.preset_list == [A, C, D, B]


def test_held_clips_become_empty_and_play_on() -> None:
    strip = _Strip(A, B)
    before = strip.pictures()
    assert not layer_problems(strip.session, SLOT)
    strip.select(FIRST)
    strip.key(pygame.K_c)
    assert [clip.preset for clip in strip.lane_clips()] == [A, B, None]
    for t, was in before.items():
        if t > 2 * BAR_SEC + 1.1:
            assert strip.picture(t) == was, t
    messages = [problem.message for problem in layer_problems(strip.session, SLOT)]
    assert messages == ["1 clip has no preset"]


def test_a_preset_chosen_in_the_browser_makes_the_row_the_users_own() -> None:
    strip = _Strip()
    strip.controls.preset_list.adopt = lambda _path: D
    strip.select(MIDDLE)
    opened = MagicMock()
    strip.controls.preset_browser.open = opened
    strip.controls.browse_clip_preset(SLOT)
    assert opened.call_args.kwargs["replace_index"] == 1
    opened.call_args.kwargs["on_choose"](D.file)
    assert strip.layer.preset_list == [A, D, C]
    assert not strip.layer.follow_stem


def test_a_list_edit_leaves_the_row_following() -> None:
    strip = _Strip()
    strip.controls.preset_list.remove(SLOT, 0)
    assert strip.layer.follow_stem
    assert [clip.preset for clip in strip.lane_clips()] == [B, C, None]


# --- commands across rows


def _markers(strip: _Strip, *times: float) -> None:
    from cleave.song_markers import SongMarker

    strip.session.song_markers.markers = [SongMarker(t) for t in times]


def test_snap_clips_takes_over_only_the_rows_it_moves() -> None:
    strip = _Strip()
    _markers(strip, MIDDLE + 0.4)
    before = strip.state()
    strip.controls._timeline_snap.prompt_song_markers()
    choose_modal_option(strip.controls, "Snap clips")
    assert strip.spans()[1][0] == MIDDLE + 0.4
    assert strip.session.layers["layer_1"].follow_stem
    assert strip.said() == f"Snapped 1 clip edge to song markers. {OWN_CLIPS}"
    strip.controls.undo()
    assert strip.state() == before


def test_set_cut_type_takes_over_the_rows_it_changes() -> None:
    strip = _Strip()
    before = strip.state()
    command_by_id("timeline.set_cut_type").run(strip.controls)
    choose_modal_option(strip.controls, "Set cut type")
    assert {clip.cut_in for clip in strip.lane_clips()} <= {"soft", None}
    assert not strip.layer.follow_stem
    said = strip.said()
    assert said is not None and said.startswith("Applied soft cuts to")
    assert said.endswith("own clips")
    strip.controls.undo()
    assert strip.state() == before


@pytest.mark.parametrize("command", ("timeline.snap_clips", "timeline.set_cut_type"))
def test_commands_across_rows_leave_out_locked_layers(command: str) -> None:
    strip = _Strip()
    for slot in SLOTS:
        strip.session.layers[slot].locked = True
    command_by_id(command).run(strip.controls)
    assert not strip.controls.modal_host.active
    assert strip.said() == "Unlock layers 1, 2 and 3 to change their clips"

    strip.session.layers[SLOT].locked = False
    command_by_id(command).run(strip.controls)
    info = strip.controls.modal_host.view_state().form_info
    assert "Leaves out locked layers 1 and 2" in info


@pytest.mark.parametrize("locked", (False, True))
def test_markers_and_bar_phase_leave_a_locked_layers_own_clips(locked: bool) -> None:
    strip = _Strip()
    strip.session.timeline.lanes[SLOT] = row_lane(strip.session, SLOT)
    strip.layer.follow_stem = False
    strip.layer.locked = locked
    _markers(strip, 0.0, MIDDLE)
    before = strip.spans()
    strip.controls.song_markers.set_time(1, MIDDLE + 0.5)
    assert (strip.spans() == before) is locked
    strip.controls.timeline_phase._beat_times = tuple(
        i * BAR_SEC / 4 for i in range(4 * len(BARS))
    )
    before = strip.spans()
    strip.controls.timeline_phase.nudge(forward=True)
    assert strip.session.timeline.bar_phase_offset == 1
    assert (strip.spans() == before) is locked


def test_a_locked_layer_that_follows_still_moves_with_its_stem_settings() -> None:
    strip = _Strip()
    strip.layer.locked = True
    before = strip.spans()
    strip.session.timeline.stem_hold_bars = 4
    assert strip.spans() != before


# --- selection, undo, and the lock's reach


def test_a_selected_clip_that_moves_away_is_deselected() -> None:
    strip = _Strip()
    strip.select(FIRST, MIDDLE)
    strip.strip.tick(0.016)
    assert strip.selection == {(SLOT, FIRST), (SLOT, MIDDLE)}
    strip.session.timeline.stem_hold_bars = 4
    drop_moved_selection(strip.session, DURATION)
    assert strip.selection == {(SLOT, FIRST)}


def test_undo_waits_for_a_locked_layer() -> None:
    strip = _Strip()
    _trim(strip)
    after = strip.state()
    strip.layer.locked = True
    strip.controls.undo()
    assert strip.said() == "Unlock layer 3 to undo this step"
    assert strip.state() == after


def test_clip_rows_are_held_by_the_layers_lock() -> None:
    strip = _Strip()
    desc = RowDescriptor(RowKind.TIMELINE_CLIP_OPACITY, slot=SLOT)
    assert not section_locked(strip.session, desc)
    strip.layer.locked = True
    assert section_locked(strip.session, desc)
    assert not section_locked(
        strip.session, RowDescriptor(RowKind.TIMELINE_STEM_SENSITIVITY)
    )


def test_a_layer_with_no_analysis_is_taken_over_whole() -> None:
    strip = _Strip()
    strip.session.signals = None
    assert row_lane(strip.session, "layer_1") == whole_song_lane()
    strip.strip.focus_row(0)
    strip.seek(MIDDLE)
    strip.key(pygame.K_k, CTRL)
    assert [
        (clip.start, clip.end) for clip in strip.lane_clips("layer_1")
    ] == [(0.0, MIDDLE), (MIDDLE, DURATION)]
    assert not strip.session.layers["layer_1"].follow_stem


def test_delete_asks_before_the_row_changes_hands() -> None:
    strip = _Strip()
    strip.select(MIDDLE)
    strip.key(pygame.K_DELETE)
    assert strip.controls.modal_host.active and strip.layer.follow_stem
    confirm(strip.controls.modal_host)
    assert not strip.layer.follow_stem
