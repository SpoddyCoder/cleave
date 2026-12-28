"""Text rows on the timeline strip: which row is which, and every gesture,
key, lock, and menu that acts on their clips, against the composed strip."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock

import pygame
import pytest

from cleave.config_schema.render.overlays import (
    NEW_TEXT_CLIP_SEC,
    NEW_TEXT_CLIP_TEXT,
    NEW_TEXT_CLIP_TITLE,
)
from cleave.text_layers import TextClip
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.commands import command_by_id, command_context
from cleave.viz.context_menu import ContextMenuItem, ContextSubmenu
from cleave.viz.edit_history import OVERLAY_SCOPE
from cleave.viz.layer_visibility import build_timeline_view_state
from cleave.viz.navigator import overlay_node_id, timeline_row_node_id
from cleave.viz.overlay_items import clip_words
from cleave.viz.placement_snap import marker_snap_start
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_strip import StripPointerRouter
from cleave.viz.strip_rows import strip_row_key, strip_row_keys, strip_row_layer
from cleave.viz.timeline_overlay import TimelineOverlay
from cleave.viz.timeline_pointer import MARKER_SNAP_PX, TimelinePointer
from cleave.viz.timeline_strip_layout import timeline_band_height_px
from cleave.viz.wiring import make_timeline_controls
from tests.support.confirm import confirm
from tests.support.overlay_cards import text_layer
from tests.support.viz import keydown, make_controls

TOP = "text_layer:text_1"
LOW = "text_layer:text_2"
A = TextClip(10.0, 20.0, "Hello\nthere")
B = TextClip(20.0, 30.0, "bee")  # touches A
C = TextClip(60.0, 70.0, "sea")
D = TextClip(40.0, 50.0, "dee")
LANE = TimelineLane(baseline=0.0, cues=[SlotCue(10.0, 1.0), SlotCue(20.0, 0.0)])


class _Strip:
    """The editor's controls and pointer over a real composed strip."""

    def __init__(self, *, texts: bool = True, **kwargs) -> None:
        self.controls = make_controls(("layer_1", "layer_2", "layer_3"), **kwargs)
        self.session = self.controls.session
        layers = self.session.overlays.text_layers
        if texts:
            layers.append(text_layer(A, B, C, layer_id="text_1"))
            layers.append(text_layer(D, layer_id="text_2"))
        timeline = self.session.timeline
        timeline.panel_open = True
        timeline.enabled = True
        timeline.lanes["layer_1"] = LANE
        self.duration = self.controls.duration_sec
        self.strip = make_timeline_controls(
            session=self.session,
            playback=self.controls.playback,
            duration_sec=self.duration,
            layers_by_slot={},
            layers=[],
            signals=None,
            effect_runtime=MagicMock(),
            on_notification=self.controls.show_notification,
            tuning_controls=self.controls,
        )
        self.overlay = TimelineOverlay()
        self.now = 0.0
        self.free = False
        self.pointer = TimelinePointer(
            self.overlay,
            self.strip,
            self.session,
            clock=lambda: self.now,
            snap_bypassed=lambda: self.free,
        )
        self.controls.set_shell_region(ShellRegion.TIMELINE)
        self.compose()

    def compose(self) -> None:
        state = build_timeline_view_state(
            self.session,
            self.controls.playhead_sec(),
            self.duration,
            focus_cursor=self.controls.focus_cursor,
            strip_focused=True,
        )
        height = timeline_band_height_px(len(state.row_keys))
        assert self.overlay.compose_panel(
            state,
            viewport_width=1300,
            viewport_height=height,
            timeline_rect=(0, 0, 1300, height),
        )

    def at(self, key: str, t_sec: float) -> tuple[float, float]:
        """The screen point at *t_sec* on the row *key*."""
        row = strip_row_keys(self.session).index(key)
        left, width = self.overlay.bar_layout
        return left + (t_sec / self.duration) * width, self.row_y(row)

    def row_y(self, row: int) -> float:
        _x, y, _w, h = self.overlay.row_label_rect(row)
        return y + h / 2

    def click(self, key: str, t_sec: float, **mods: bool) -> None:
        self.now += 10.0
        self.pointer.press(*self.at(key, t_sec), **mods)
        self.pointer.release()
        self.compose()

    def double_click(self, key: str, t_sec: float) -> None:
        self.click(key, t_sec)
        self.now += 0.05
        self.pointer.press(*self.at(key, t_sec))
        self.pointer.release()
        self.compose()

    def drag(self, key: str, start: float, end: float, *, drop: bool = True) -> None:
        self.now += 10.0
        self.pointer.press(*self.at(key, start))
        self.pointer.motion(*self.at(key, end))
        if drop:
            self.pointer.release()
            self.compose()

    def key(self, key: int, mod: int = 0) -> None:
        self.strip.handle_keydown(keydown(key, mod=mod))

    def delete(self) -> None:
        self.key(pygame.K_DELETE)
        confirm(self.controls.modal_host)

    def clips(self, key: str = TOP) -> tuple[TextClip, ...]:
        return self.strip.text_clip_editor.clips(key)

    @property
    def selection(self) -> set[tuple[str, float]]:
        return set(self.session.timeline.clip_selection.clips)

    def seek(self, t_sec: float) -> None:
        self.controls.playback.player.seek(t_sec)


@pytest.fixture
def strip() -> _Strip:
    return _Strip()


def _spans(clips) -> list[tuple[float, float]]:
    return [(round(clip.start, 1), round(clip.end, 1)) for clip in clips]


# --- rows


def test_text_rows_come_before_the_layers(strip: _Strip) -> None:
    layers = ("layer_1", "layer_2", "layer_3")
    assert strip_row_keys(strip.session) == (TOP, LOW, *layers)
    assert strip_row_layer(strip.session, 0) is None
    assert strip_row_layer(strip.session, 2) == "layer_1"
    assert strip_row_key(strip.session, 5) is None
    assert strip_row_key(strip.session, -1) is None
    assert strip_row_keys(_Strip(texts=False).session) == layers


def test_preset_curation_has_no_text_rows(strip: _Strip) -> None:
    strip.session.settings.editor_mode = "preset_curation"
    assert strip_row_keys(strip.session) == tuple(strip.session.layer_z_order)


def test_number_keys_name_layers_whatever_is_above_them(strip: _Strip) -> None:
    strip.key(pygame.K_1)
    assert strip.session.timeline.override_slots == {"layer_1"}


def test_row_buttons_act_on_the_layer_drawn_there(strip: _Strip) -> None:
    layout = strip.overlay.layout
    for target in ("arm", "solo", "eye"):
        x = layout.header_button_x(target) + 2
        strip.pointer.press(x, strip.row_y(3))
    timeline = strip.session.timeline
    assert timeline.armed_slots == {"layer_2"}
    assert strip.session.solo_slot == "layer_2"


def test_a_text_row_has_a_label_and_an_eye_and_no_other_button(strip: _Strip) -> None:
    layout = strip.overlay.layout
    hits = {
        strip.overlay.hit_at(x, strip.row_y(0)).target
        for x in range(layout.padding, layout.bar_left)
    }
    assert hits == {"label", "eye", None}
    assert strip.overlay.hit_at(
        layout.header_button_x("arm") + 2, strip.row_y(0)
    ).target == "label"


def test_the_eye_turns_the_text_off_unless_the_overlay_is_locked(strip: _Strip) -> None:
    x = strip.overlay.layout.header_button_x("eye") + 2
    strip.session.timeline.locked = True
    strip.pointer.press(x, strip.row_y(1))
    assert [t.enabled for t in strip.session.overlays.text_layers] == [True, False]
    strip.session.overlays.locked = True
    assert not strip.strip.strip_target_pressable("eye", 1)
    strip.pointer.press(x, strip.row_y(1))
    assert not strip.session.overlays.text_layers[1].enabled


def test_focusing_a_row_shows_its_page(strip: _Strip) -> None:
    strip.click(LOW, 5.0)
    focus = strip.controls.shell_focus
    assert focus.selected_id == overlay_node_id(LOW)
    assert focus.region is ShellRegion.TIMELINE
    strip.controls.navigator.reconcile()
    assert focus.selected_id == overlay_node_id(LOW)
    strip.key(pygame.K_DOWN)
    assert focus.selected_id == timeline_row_node_id("layer_1")
    strip.key(pygame.K_UP)
    strip.key(pygame.K_UP)
    strip.key(pygame.K_UP)
    assert focus.selected_id == overlay_node_id(TOP)


def test_the_strip_stays_on_its_row_as_texts_come_and_go(strip: _Strip) -> None:
    timeline = strip.session.timeline
    layers = strip.controls.overlays.text_layers

    def focused() -> str | None:
        return strip_row_key(strip.session, timeline.focus_row)

    strip.click("layer_2", 5.0)
    layers.delete("text_1")
    assert focused() == "layer_2"
    strip.controls.undo()
    assert focused() == "layer_2"
    assert strip.controls.shell_focus.selected_id == timeline_row_node_id("layer_2")
    strip.click(TOP, 5.0)
    layers.move_to("text_1", 1)
    assert focused() == TOP


def test_undoing_an_added_text_leaves_the_strip_on_a_row_that_exists() -> None:
    strip = _Strip(texts=False)
    strip.controls.overlays.text_layers.add()
    strip.controls.modal_host.dismiss()
    strip.controls.set_timeline_focus_row(0)
    strip.controls.set_shell_region(ShellRegion.TIMELINE)
    strip.controls.undo()
    assert strip.controls.shell_focus.selected_id == timeline_row_node_id("layer_1")


# --- selecting


def test_a_click_selects_a_clip_and_makes_it_the_one_on_show(strip: _Strip) -> None:
    strip.click(TOP, 65.0)
    assert strip.selection == {(TOP, 60.0)}
    assert strip.session.overlays.selected_text_clip == ("text_1", 60.0)
    strip.click(TOP, 55.0)
    assert strip.selection == set()
    assert strip.session.overlays.selected_text_clip is None


def test_a_selection_never_holds_both_kinds(strip: _Strip) -> None:
    strip.click("layer_1", 15.0)
    strip.click(TOP, 15.0, ctrl=True)
    assert strip.selection == {(TOP, 10.0)}
    strip.click(LOW, 45.0, ctrl=True)
    assert strip.selection == {(TOP, 10.0), (LOW, 40.0)}
    strip.click("layer_1", 15.0, shift=True)
    assert strip.selection == {("layer_1", 10.0)}
    assert strip.session.overlays.selected_text_clip is None


def test_shift_click_extends_over_the_text_rows_between(strip: _Strip) -> None:
    strip.click(TOP, 25.0)
    strip.click(LOW, 45.0, shift=True)
    assert strip.selection == {(TOP, 20.0), (LOW, 40.0)}


def test_select_all_takes_the_focused_kind(strip: _Strip) -> None:
    run = command_by_id("edit.select_all").run
    strip.click(LOW, 5.0)
    run(strip.controls)
    assert strip.selection == {(TOP, 10.0), (TOP, 20.0), (TOP, 60.0), (LOW, 40.0)}
    strip.click("layer_2", 5.0)
    run(strip.controls)
    assert ("layer_1", 10.0) in strip.selection
    assert {key for key, _start in strip.selection} <= set(strip.session.layer_z_order)


def test_arrows_step_between_the_clips(strip: _Strip) -> None:
    strip.click(TOP, 15.0)
    strip.key(pygame.K_RIGHT)
    strip.key(pygame.K_RIGHT)
    assert strip.selection == {(TOP, 60.0)}
    strip.key(pygame.K_LEFT)
    assert strip.selection == {(TOP, 20.0)}
    strip.key(pygame.K_RETURN)
    assert strip.controls.playhead_sec() == pytest.approx(20.0)


def test_a_clip_can_be_picked_while_another_plays(strip: _Strip) -> None:
    layers = strip.controls.overlays.text_layers
    strip.seek(12.0)
    layers.tick()
    strip.click(TOP, 65.0)
    strip.seek(12.5)
    layers.tick()
    assert strip.selection == {(TOP, 60.0)}
    # The next clip along takes over.
    strip.seek(20.5)
    layers.tick()
    assert strip.selection == set()
    assert strip.session.overlays.selected_text_clip is None


# --- gestures


@pytest.mark.parametrize(
    ("start", "end", "after", "label"),
    [
        (65.0, 75.0, [(10, 20), (20, 30), (70, 80)], "Move text clip"),
        (65.0, 1.0, [(10, 20), (20, 30), (30, 40)], "Move text clip"),
        (10.0, 5.0, [(5, 20), (20, 30), (60, 70)], "Trim text clip"),
        (70.0, 80.0, [(10, 20), (20, 30), (60, 80)], "Trim text clip"),
        (20.0, 25.0, [(10, 25), (25, 30), (60, 70)], "Roll text clips"),
    ],
)
def test_dragging_moves_trims_and_rolls_as_one_undo_step(
    strip: _Strip, start: float, end: float, after: list, label: str
) -> None:
    strip.drag(TOP, start, end)
    assert _spans(strip.clips()) == [(a, b) for a, b in after]
    history = strip.controls.edit_history
    assert history.undo_scopes == {OVERLAY_SCOPE}
    assert history.undo_label == label
    strip.controls.undo()
    assert strip.clips() == (A, B, C)
    strip.controls.redo()
    assert _spans(strip.clips()) == [(a, b) for a, b in after]


def test_a_drag_carries_every_selected_clip_and_its_selection(strip: _Strip) -> None:
    strip.click(TOP, 65.0)
    strip.click(LOW, 45.0, ctrl=True)
    strip.drag(TOP, 65.0, 70.0)
    assert _spans(strip.clips()) == [(10, 20), (20, 30), (65, 75)]
    assert _spans(strip.clips(LOW)) == [(45, 55)]
    moved = {(TOP, strip.clips()[2].start), (LOW, strip.clips(LOW)[0].start)}
    assert strip.selection == moved
    # Both stop where the first of them runs out of room.
    strip.drag(TOP, 70.0, 0.0)
    assert _spans(strip.clips()) == [(10, 20), (20, 30), (30, 40)]
    assert _spans(strip.clips(LOW)) == [(10, 20)]


def test_esc_puts_a_dragged_clip_back(strip: _Strip) -> None:
    strip.drag(TOP, 65.0, 80.0, drop=False)
    assert strip.clips() != (A, B, C)
    assert strip.pointer.clip_gesture == "move"
    strip.key(pygame.K_ESCAPE)
    strip.pointer.release()
    assert strip.clips() == (A, B, C)
    assert strip.selection == {(TOP, 60.0)}
    assert not strip.controls.edit_history.can_undo


def test_a_drag_does_not_restart_the_selection_flash(strip: _Strip) -> None:
    strip.click(TOP, 65.0)
    serial = strip.session.timeline.selected_clip_serial
    strip.drag(TOP, 65.0, 80.0)
    assert strip.session.timeline.selected_clip_serial == serial


def test_a_drag_catches_on_a_song_marker_unless_alt_is_held(strip: _Strip) -> None:
    strip.session.timeline.marker_snap = True
    strip.controls.song_markers.drop_at(75.0)
    slack = MARKER_SNAP_PX * strip.overlay.view_sec_per_px() * 0.6
    assert marker_snap_start(75.0 + slack, (0.0,), (75.0,), slack * 2) == 75.0
    strip.drag(TOP, 65.0, 80.0 + slack)
    assert strip.clips()[2].start == 75.0
    strip.controls.undo()
    strip.free = True
    strip.drag(TOP, 65.0, 80.0 + slack)
    assert strip.clips()[2].start != 75.0


def test_hover_offers_the_gesture_only_where_text_can_be_edited(strip: _Strip) -> None:
    strip.pointer.motion(*strip.at(TOP, 65.0))
    assert strip.pointer.clip_gesture == "move"
    strip.session.timeline.locked = True
    assert strip.pointer.clip_gesture == "move"
    strip.session.overlays.locked = True
    assert strip.pointer.clip_gesture is None


def test_split_copies_the_words_to_both_halves(strip: _Strip) -> None:
    strip.click(TOP, 5.0)
    strip.seek(14.0)
    strip.key(pygame.K_k, pygame.KMOD_CTRL)
    first, second = strip.clips()[:2]
    assert (first, second) == (
        TextClip(10.0, 14.0, A.text),
        TextClip(14.0, 20.0, A.text),
    )
    assert strip.selection == {(TOP, 14.0)}


def test_split_and_delete_act_on_every_selected_clip(strip: _Strip) -> None:
    strip.session.overlays.text_layers[1] = text_layer(
        TextClip(12.0, 18.0, "low"), layer_id="text_2"
    )
    strip.click(TOP, 15.0)
    strip.click(LOW, 15.0, ctrl=True)
    strip.seek(15.0)
    strip.key(pygame.K_k, pygame.KMOD_CTRL)
    assert strip.selection == {(TOP, 15.0), (LOW, 15.0)}
    strip.delete()
    assert _spans(strip.clips()) == [(10, 15), (20, 30), (60, 70)]
    assert _spans(strip.clips(LOW)) == [(12, 15)]
    assert strip.selection == set()


def test_delete_moves_on_to_the_next_clip(strip: _Strip) -> None:
    strip.click(TOP, 25.0)
    strip.delete()
    assert strip.clips() == (A, C)
    assert strip.selection == {(TOP, 60.0)}
    strip.delete()
    strip.delete()
    assert strip.clips() == ()


def test_double_click_edits_the_words(strip: _Strip) -> None:
    strip.double_click(TOP, 65.0)
    modal = strip.controls.modal_host
    assert modal.active
    assert modal._text_state.draft == "sea"
    assert strip.controls.playhead_sec() == 0.0


def test_double_click_in_a_gap_adds_a_clip_up_to_the_next(strip: _Strip) -> None:
    strip.double_click(LOW, 60.0)
    added = strip.clips(LOW)[1]
    assert added.end - added.start == pytest.approx(NEW_TEXT_CLIP_SEC)
    assert added.text == NEW_TEXT_CLIP_TEXT
    assert strip.selection == {(LOW, added.start)}
    assert strip.controls.modal_host.active
    strip.controls.modal_host.dismiss()
    strip.double_click(LOW, 38.0)
    assert strip.clips(LOW)[0].end == 40.0


@pytest.mark.parametrize("lock", [True, False])
def test_double_click_seeks_where_text_cannot_be_edited(
    strip: _Strip, lock: bool
) -> None:
    strip.session.overlays.locked = lock
    strip.double_click(TOP if lock else "layer_1", 15.0)
    assert not strip.controls.modal_host.active
    assert strip.controls.playhead_sec() == pytest.approx(15.0, abs=0.2)


# --- locks


def _edit_everything(strip: _Strip, key: str) -> None:
    strip.click(key, 15.0)
    strip.seek(14.0)
    strip.key(pygame.K_k, pygame.KMOD_CTRL)
    strip.key(pygame.K_DELETE)
    # Only a row that can be edited asks.
    if strip.controls.modal_host.active:
        confirm(strip.controls.modal_host)
    strip.drag(key, 15.0, 45.0)
    for command in ("edit.copy", "edit.cut", "edit.duplicate", "edit.paste"):
        command_by_id(command).run(strip.controls)


def test_the_overlay_lock_holds_text_rows_and_not_layer_rows(strip: _Strip) -> None:
    strip.session.overlays.locked = True
    strip.click(TOP, 15.0)
    strip.key(pygame.K_DELETE)
    assert not strip.controls.modal_host.active
    _edit_everything(strip, TOP)
    assert strip.clips() == (A, B, C)
    _edit_everything(strip, "layer_1")
    assert strip.session.timeline.lanes["layer_1"] != LANE


def test_the_timeline_lock_holds_layer_rows_and_not_text_rows(strip: _Strip) -> None:
    strip.session.timeline.locked = True
    _edit_everything(strip, "layer_1")
    assert strip.session.timeline.lanes["layer_1"] == LANE
    _edit_everything(strip, TOP)
    assert strip.clips() != (A, B, C)


def test_text_rows_can_be_edited_while_the_timeline_is_off(strip: _Strip) -> None:
    strip.session.timeline.enabled = False
    strip.drag(TOP, 65.0, 75.0)
    assert _spans(strip.clips())[2] == (70, 80)


def test_a_take_holds_text_rows(strip: _Strip) -> None:
    strip.session.timeline.recording = True
    assert not strip.strip.text_clip_editor.allowed
    assert not strip.strip.text_clip_editor.begin_drag(TOP, 15.0, None, 15.0)


def test_layer_only_keys_do_nothing_on_a_text_row(strip: _Strip) -> None:
    strip.click(TOP, 15.0)
    for key in (pygame.K_a, pygame.K_b, pygame.K_c, pygame.K_COMMA, pygame.K_PERIOD):
        strip.key(key)
    strip.key(pygame.K_RETURN, pygame.KMOD_SHIFT)
    timeline = strip.session.timeline
    assert not timeline.armed_slots and not timeline.override_slots
    assert strip.clips() == (A, B, C)
    assert timeline.lanes["layer_1"] == LANE


# --- clipboard


def test_copied_text_pastes_over_the_clips_on_another_text_row(strip: _Strip) -> None:
    strip.click(TOP, 15.0)
    command_by_id("edit.copy").run(strip.controls)
    strip.click(LOW, 5.0)
    strip.seek(45.0)
    command_by_id("edit.paste").run(strip.controls)
    assert strip.clips(LOW) == (
        TextClip(40.0, 45.0, "dee"),
        TextClip(45.0, 55.0, A.text),
    )
    assert strip.selection == {(LOW, 45.0)}
    assert strip.controls.playhead_sec() == pytest.approx(55.0)
    assert strip.controls.edit_history.undo_scopes == {OVERLAY_SCOPE}


def test_cut_and_duplicate(strip: _Strip) -> None:
    strip.click(TOP, 65.0)
    command_by_id("edit.duplicate").run(strip.controls)
    assert _spans(strip.clips())[2:] == [(60, 70), (70, 80)]
    command_by_id("edit.cut").run(strip.controls)
    assert strip.clips() == (A, B, C)
    assert strip.strip.clip_clipboard.has_clips


@pytest.mark.parametrize(("source", "other"), [(TOP, "layer_2"), ("layer_1", LOW)])
def test_clips_paste_only_onto_their_own_kind_of_row(
    strip: _Strip, source: str, other: str
) -> None:
    clipboard = strip.strip.clip_clipboard
    before = (strip.clips(LOW), strip.session.timeline.lanes.get("layer_2"))
    strip.click(source, 15.0)
    assert clipboard.copy(source)
    assert clipboard.paste_hint(source) is None
    assert clipboard.paste_hint(other) is not None
    assert not clipboard.paste(other, 5.0)
    assert (strip.clips(LOW), strip.session.timeline.lanes.get("layer_2")) == before


def _show_titles(strip: _Strip) -> None:
    layers = strip.session.overlays.text_layers
    titled = replace(layers[0].clips[0], title="Name")
    layers[0] = replace(
        layers[0],
        title=replace(layers[0].title, enabled=True),
        clips=(titled, *layers[0].clips[1:]),
    )


def test_a_cards_menu_edits_its_title_too(strip: _Strip) -> None:
    assert "Edit title…" not in _menu(strip, TOP, 15.0)
    _show_titles(strip)
    items = _menu(strip, TOP, 15.0)
    items["Edit title…"].run()
    modal = strip.controls.modal_host
    assert (modal.view_state().cta, modal.view_state().draft) == ("Edit title", "Name")


def test_a_clip_added_to_a_card_asks_for_its_title_and_words(strip: _Strip) -> None:
    _show_titles(strip)
    end = strip.clips()[-1].end
    strip.double_click(TOP, end + 10.0)
    added = strip.clips()[-1]
    assert (added.title, added.text) == (NEW_TEXT_CLIP_TITLE, NEW_TEXT_CLIP_TEXT)
    view = strip.controls.modal_host.view_state()
    assert [field.label for field in view.text_fields] == ["title", "text"]
    for words in ("Verse", "La la"):
        strip.controls.modal_host.handle_text_input(words)
        strip.controls.modal_host.handle_keydown(keydown(pygame.K_RETURN))
    strip.controls.modal_host.activate_text_button(0)
    assert (strip.clips()[-1].title, strip.clips()[-1].text) == ("Verse", "La la")


def test_a_copied_clip_keeps_its_title(strip: _Strip) -> None:
    _show_titles(strip)
    strip.click(TOP, 15.0)
    command_by_id("edit.copy").run(strip.controls)
    strip.click(LOW, 5.0)
    strip.seek(45.0)
    command_by_id("edit.paste").run(strip.controls)
    assert strip.clips(LOW)[-1].title == "Name"


def test_a_clip_is_named_by_its_title_while_it_shows() -> None:
    clip = TextClip(0.0, 1.0, "one\ntwo", "Name")
    assert clip_words(clip, titled=True) == "Name · one two"
    assert clip_words(clip, titled=False) == "one two"
    assert clip_words(replace(clip, text=""), titled=True) == "Name"


def test_text_does_not_spill_onto_the_layers_below(strip: _Strip) -> None:
    strip.click(TOP, 15.0)
    strip.click(LOW, 45.0, ctrl=True)
    clipboard = strip.strip.clip_clipboard
    assert clipboard.copy(TOP)
    assert clipboard.paste_hint(LOW) is not None
    assert clipboard.paste_hint(TOP) is None


def test_edit_commands_follow_the_lock_of_the_focused_row(strip: _Strip) -> None:
    strip.session.timeline.locked = True
    strip.click(TOP, 15.0)
    cut = command_by_id("edit.cut")
    assert cut.enabled(command_context(strip.controls))
    strip.session.overlays.locked = True
    assert not cut.enabled(command_context(strip.controls))


# --- menus


def _menu(strip: _Strip, key: str, t_sec: float) -> dict[str, ContextMenuItem]:
    provider = strip.pointer.context_menu_at(*strip.at(key, t_sec))
    found: dict[str, ContextMenuItem] = {}
    for entry in provider():
        if isinstance(entry, ContextSubmenu):
            found |= {item.label: item for item in entry.items}
        if isinstance(entry, (ContextMenuItem, ContextSubmenu)):
            found[entry.label] = entry
    return found


def test_the_menu_lists_what_a_text_clip_can_do(strip: _Strip) -> None:
    items = _menu(strip, TOP, 15.0)
    assert {"Edit text…", "Here", "Delete clip…", "Copy", "Paste here"} <= items.keys()
    assert not {"Cut in", "Cut out", "Arm for recording", "Solo layer"} & items.keys()
    items["Here"].run()
    assert _spans(strip.clips())[:2] == [(10, 15), (15, 20)]
    items["Show text layer"].run()
    assert not strip.session.overlays.text_layers[0].enabled
    items["Edit text…"].run()
    assert strip.controls.modal_host.active


def test_the_menu_in_a_gap_adds_a_clip(strip: _Strip) -> None:
    items = _menu(strip, LOW, 80.0)
    assert "Edit text…" not in items
    items["Add clip here…"].run()
    assert len(strip.clips(LOW)) == 2
    assert strip.controls.modal_host.view_state().cta == "Edit text"


def test_the_menu_in_a_cards_gap_asks_for_the_title_and_words(strip: _Strip) -> None:
    _show_titles(strip)
    end = strip.clips()[-1].end
    _menu(strip, TOP, end + 10.0)["Add clip here…"].run()
    assert strip.controls.modal_host.view_state().cta == "Edit title and text"


def test_a_locked_overlay_disables_the_menu_and_says_so(strip: _Strip) -> None:
    strip.session.overlays.locked = True
    items = _menu(strip, TOP, 15.0)
    for label in ("Edit text…", "Delete clip…", "Show text layer", "Rename…"):
        assert not items[label].enabled
        assert "Overlay" in items[label].hint
    assert items["Copy"].enabled


# --- the inspector and the strip


def test_trimming_in_the_inspector_keeps_the_clip_selected(strip: _Strip) -> None:
    strip.click(TOP, 65.0)
    strip.controls.overlays.text_layers.layer("text_1").trim_to("start", 55.0)
    assert strip.selection == {(TOP, 55.0)}


def test_deleting_a_text_lets_go_of_its_clips(strip: _Strip) -> None:
    strip.click(TOP, 65.0)
    strip.controls.overlays.text_layers.delete("text_1")
    assert strip.selection == set()


# --- commands that leave text alone


def _confirm(strip: _Strip, button: str) -> None:
    modal = strip.controls.modal_host
    modal.activate_option(modal.view_state().options.index(button))


@pytest.mark.parametrize(
    ("prompt", "button"),
    [
        ("prompt_generate_timeline", "Generate"),
        ("prompt_reset_timeline", "Reset timeline"),
        ("prompt_snap_clips", "Snap clips"),
        ("prompt_snap_clips_to_song_markers", "Snap clips"),
        ("prompt_set_cut_type", "Set cut type"),
    ],
)
def test_timeline_commands_leave_text_alone(prompt: str, button: str) -> None:
    strip = _Strip(
        beat_times=tuple(index * 0.7 for index in range(140)),
        bar_times=tuple(index * 2.8 for index in range(35)),
    )
    strip.controls.song_markers.drop_at(10.5)
    before = strip.controls.edit_history.undo_label
    lanes = dict(strip.session.timeline.lanes)
    getattr(strip.controls, prompt)()
    _confirm(strip, button)
    assert strip.controls.edit_history.undo_label != before
    assert strip.session.timeline.lanes != lanes
    assert strip.clips() == (A, B, C)
    assert strip.clips(LOW) == (D,)


def test_a_moved_song_marker_carries_clip_edges_and_not_text(strip: _Strip) -> None:
    markers = strip.controls.song_markers
    markers.drop_at(10.0)
    index = strip.session.song_markers.times.index(10.0)
    markers.set_time(index, 12.0)
    assert strip.session.timeline.lanes["layer_1"].cues[0].t == 12.0
    assert strip.clips() == (A, B, C)


def test_a_take_leaves_text_alone(strip: _Strip) -> None:
    timeline = strip.session.timeline
    timeline.armed_slots.add("layer_1")
    strip.seek(5.0)
    strip.strip.toggle_record()
    assert timeline.recording
    strip.key(pygame.K_1)
    strip.seek(25.0)
    strip.strip.toggle_record()
    assert not timeline.recording
    assert timeline.lanes["layer_1"] != LANE
    assert strip.clips() == (A, B, C)


# --- tooltips


def test_hover_gives_the_words_and_the_name_in_full(strip: _Strip, monkeypatch) -> None:
    shown: list[str] = []
    monkeypatch.setattr("cleave.viz.shell_strip.show_tooltip", shown.append)
    monkeypatch.setattr(
        "cleave.viz.shell_strip.imgui.is_any_mouse_down", lambda: False
    )
    router = StripPointerRouter(
        SimpleNamespace(controls=strip.controls), strip.pointer
    )
    strip.pointer.motion(*strip.at(TOP, 15.0))
    router.show_button_tooltip()
    strip.pointer.motion(strip.overlay.layout.padding + 2, strip.row_y(0))
    router.show_button_tooltip()
    strip.pointer.motion(
        strip.overlay.layout.header_button_x("eye") + 2, strip.row_y(0)
    )
    router.show_button_tooltip()
    assert shown == ["Hello\nthere", "Lyrics", "Turn this text layer off"]


def test_a_gap_says_how_to_add_a_clip(strip: _Strip, monkeypatch) -> None:
    shown: list[str] = []
    monkeypatch.setattr("cleave.viz.shell_strip.show_tooltip", shown.append)
    monkeypatch.setattr(
        "cleave.viz.shell_strip.imgui.is_any_mouse_down", lambda: False
    )
    router = StripPointerRouter(
        SimpleNamespace(controls=strip.controls), strip.pointer
    )

    def tooltip(key: str, t_sec: float) -> list[str]:
        shown.clear()
        strip.pointer.motion(*strip.at(key, t_sec))
        router.show_button_tooltip()
        return list(shown)

    assert tooltip(TOP, 40.0) == ["Double-click to add a clip to Lyrics"]
    # Not on a layer's row, over a clip, or while text is locked.
    assert tooltip("layer_2", 40.0) == []
    assert tooltip(TOP, 15.0) == ["Hello\nthere"]
    strip.session.overlays.locked = True
    assert tooltip(TOP, 40.0) == []
