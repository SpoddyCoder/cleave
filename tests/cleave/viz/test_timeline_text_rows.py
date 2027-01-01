"""Text rows on the timeline strip: which row is which, and every gesture,
key, lock, and menu that acts on their clips, against the composed strip."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pygame
import pytest

from cleave.config_schema.text_layers import (
    NEW_TEXT_CLIP_SEC,
    NEW_TEXT_CLIP_BODY,
)
from cleave.layer_order import text_layer_key
from cleave.viz.commands import command_by_id, command_context
from cleave.viz.context_menu import ContextMenuItem, ContextSubmenu
from cleave.viz.edit_history import TIMELINE_SCOPE, text_layer_scope
from cleave.viz.navigator import (
    layer_page_node_id,
    row_node_id,
    text_clip_node_id,
    text_page_node_id,
    timeline_row_node_id,
)
from cleave.viz.placement_snap import marker_snap_start
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_strip import StripPointerRouter
from cleave.viz.strip_rows import strip_row_key, strip_row_keys, strip_row_layer
from cleave.viz.text_items import clip_words
from cleave.viz.timeline_clip_edits import select_clip
from cleave.viz.timeline_pointer import MARKER_SNAP_PX
from tests.support.confirm import confirm
from tests.support.text_cards import lock_text, text_clip, text_layer
from tests.support.timeline_strip import A, B, C, D, LANE, LOW, TOP, ComposedStrip
from tests.support.viz import keydown


@pytest.fixture
def strip() -> ComposedStrip:
    return ComposedStrip()


def _spans(clips) -> list[tuple[float, float]]:
    return [(round(clip.start, 1), round(clip.end, 1)) for clip in clips]


# --- rows


def test_text_rows_come_before_the_layers(strip: ComposedStrip) -> None:
    layers = ("layer_1", "layer_2", "layer_3")
    assert strip_row_keys(strip.session) == (TOP, LOW, *layers)
    assert strip_row_layer(strip.session, 0) is None
    assert strip_row_layer(strip.session, 2) == "layer_1"
    assert strip_row_key(strip.session, 5) is None
    assert strip_row_key(strip.session, -1) is None
    assert strip_row_keys(ComposedStrip(texts=False).session) == layers


def test_preset_curation_has_no_text_rows(strip: ComposedStrip) -> None:
    strip.session.settings.editor_mode = "preset_curation"
    assert strip_row_keys(strip.session) == tuple(strip.session.layer_z_order)


def test_number_keys_name_layers_whatever_is_above_them(strip: ComposedStrip) -> None:
    strip.session.timeline.armed_slots = {"layer_1"}
    strip.key(pygame.K_r)
    strip.key(pygame.K_1)
    assert set(strip.session.timeline.record_buffer) == {"layer_1"}


def test_row_buttons_act_on_the_layer_drawn_there(strip: ComposedStrip) -> None:
    layout = strip.overlay.layout
    for target in ("solo", "arm"):
        x = layout.header_button_x(target) + 2
        strip.pointer.press(x, strip.row_y(3))
    timeline = strip.session.timeline
    assert timeline.armed_slots == {"layer_2"}
    assert strip.session.solo_slot == "layer_2"


def test_a_text_row_has_a_label_and_power_and_no_other_button(strip: ComposedStrip) -> None:
    layout = strip.overlay.layout
    hits = {
        strip.overlay.hit_at(x, strip.row_y(0)).target
        for x in range(layout.padding, layout.bar_left)
    }
    assert hits == {"label", "power", None}
    assert strip.overlay.hit_at(
        layout.header_button_x("arm") + 2, strip.row_y(0)
    ).target == "label"


def test_power_turns_the_text_off_unless_it_is_locked(strip: ComposedStrip) -> None:
    x = strip.overlay.layout.header_button_x("power") + 2
    strip.session.timeline.locked = True
    strip.pointer.press(x, strip.row_y(1))
    assert [t.enabled for t in strip.session.text.text_layers] == [True, False]
    lock_text(strip.session, ids=("text_2",))
    assert not strip.strip.strip_target_pressable("power", 1)
    assert strip.strip.strip_target_pressable("power", 0)
    strip.strip.toggle_row_enabled(1)
    assert not strip.session.text.text_layers[1].enabled
    assert _said(strip) == f"Unlock {_name(strip, LOW)} to turn it on or off"


def test_focusing_a_row_shows_its_page(strip: ComposedStrip) -> None:
    strip.click(LOW, 5.0)
    focus = strip.controls.shell_focus
    assert focus.selected_id == row_node_id(LOW)
    assert focus.region is ShellRegion.TIMELINE
    strip.controls.navigator.reconcile()
    assert focus.selected_id == row_node_id(LOW)
    strip.key(pygame.K_DOWN)
    assert focus.selected_id == row_node_id("layer_1")
    strip.key(pygame.K_UP)
    strip.key(pygame.K_UP)
    strip.key(pygame.K_UP)
    assert focus.selected_id == row_node_id(TOP)


def test_the_strip_stays_on_its_row_as_texts_come_and_go(strip: ComposedStrip) -> None:
    timeline = strip.session.timeline
    layers = strip.controls.text_layers

    def focused() -> str | None:
        return strip_row_key(strip.session, timeline.focus_row)

    strip.click("layer_2", 5.0)
    layers.delete("text_1")
    assert focused() == "layer_2"
    strip.controls.undo()
    assert focused() == "layer_2"
    assert strip.controls.shell_focus.selected_id == timeline_row_node_id("layer_2")
    strip.click(TOP, 5.0)
    strip.controls.layer_rows.move_to(TOP, 1)
    assert focused() == TOP


def test_undoing_an_added_text_leaves_the_strip_on_a_row_that_exists() -> None:
    strip = ComposedStrip(texts=False)
    strip.controls.text_layers.add()
    strip.controls.modal_host.dismiss()
    strip.controls.set_timeline_focus_row(0)
    strip.controls.set_shell_region(ShellRegion.TIMELINE)
    strip.controls.undo()
    assert strip.controls.shell_focus.selected_id == row_node_id("layer_1")


# --- selecting


def test_a_click_selects_a_clip_and_makes_it_the_one_on_show(strip: ComposedStrip) -> None:
    strip.click(TOP, 65.0)
    assert strip.selection == {(TOP, 60.0)}
    assert strip.session.text.selected_text_clip == ("text_1", 60.0)
    strip.click(TOP, 55.0)
    assert strip.selection == set()
    assert strip.session.text.selected_text_clip is None


def test_a_selection_never_holds_both_kinds(strip: ComposedStrip) -> None:
    strip.click("layer_1", 15.0)
    strip.click(TOP, 15.0, ctrl=True)
    assert strip.selection == {(TOP, 10.0)}
    strip.click(LOW, 45.0, ctrl=True)
    assert strip.selection == {(TOP, 10.0), (LOW, 40.0)}
    strip.click("layer_1", 15.0, shift=True)
    assert strip.selection == {("layer_1", 10.0)}
    assert strip.session.text.selected_text_clip is None


def test_shift_click_extends_over_the_text_rows_between(strip: ComposedStrip) -> None:
    strip.click(TOP, 25.0)
    strip.click(LOW, 45.0, shift=True)
    assert strip.selection == {(TOP, 20.0), (LOW, 40.0)}


def test_select_all_takes_the_focused_kind(strip: ComposedStrip) -> None:
    run = command_by_id("edit.select_all").run
    strip.click(LOW, 5.0)
    run(strip.controls)
    assert strip.selection == {(TOP, 10.0), (TOP, 20.0), (TOP, 60.0), (LOW, 40.0)}
    strip.click("layer_2", 5.0)
    run(strip.controls)
    assert ("layer_1", 10.0) in strip.selection
    assert {key for key, _start in strip.selection} <= set(strip.session.layer_z_order)


def test_arrows_step_between_the_clips(strip: ComposedStrip) -> None:
    strip.click(TOP, 15.0)
    strip.key(pygame.K_RIGHT)
    strip.key(pygame.K_RIGHT)
    assert strip.selection == {(TOP, 60.0)}
    strip.key(pygame.K_LEFT)
    assert strip.selection == {(TOP, 20.0)}
    strip.key(pygame.K_RETURN)
    assert strip.controls.playhead_sec() == pytest.approx(20.0)


def test_a_clip_stays_picked_as_the_song_plays_until_a_gap_is_clicked(
    strip: ComposedStrip,
) -> None:
    layer = strip.controls.text_layers.layer("text_1")
    strip.click(TOP, 65.0)
    for now in (12.0, 20.5, 35.0):
        strip.seek(now)
        strip.controls.tick(0.1)
        assert layer.clip() == C
    assert strip.selection == {(TOP, 60.0)}
    strip.click(TOP, 50.0)
    strip.seek(12.0)
    assert strip.selection == set()
    assert layer.clip() == A


def test_focusing_a_text_row_keeps_an_open_look_page(strip: ComposedStrip) -> None:
    focus = strip.controls.shell_focus

    def opens(start: str, key: str, t_sec: float) -> str:
        focus.selected_id = start
        strip.controls._select_timeline_row_page(strip_row_keys(strip.session).index(key))
        return focus.selected_id

    style = text_page_node_id(TOP, "style")
    assert opens(style, TOP, 65.0) == style
    assert opens(style, LOW, 45.0) == text_clip_node_id(LOW, "style")
    assert opens(row_node_id(TOP), LOW, 45.0) == row_node_id(LOW)
    assert opens("timeline", TOP, 65.0) == row_node_id(TOP)


def test_a_picked_clip_opens_its_own_pages(strip: ComposedStrip) -> None:
    focus = strip.controls.shell_focus
    strip.click(TOP, 65.0)
    assert focus.selected_id == text_clip_node_id(TOP)
    assert focus.region is ShellRegion.TIMELINE
    # From one clip to the next, on any layer, the tab stays.
    focus.selected_id = text_clip_node_id(TOP, "style")
    strip.click(TOP, 15.0)
    assert focus.selected_id == text_clip_node_id(TOP, "style")
    strip.click(LOW, 45.0)
    assert focus.selected_id == text_clip_node_id(LOW, "style")
    # A gap lets go of the clip, and the page follows the playhead.
    strip.click(LOW, 5.0)
    strip.controls.tick(0.1)
    assert focus.selected_id == text_clip_node_id(LOW, "style")
    assert strip.selection == set()
    # A clip already selected opens again.
    strip.click(TOP, 15.0)
    focus.selected_id = row_node_id(TOP)
    strip.click(TOP, 15.0)
    assert focus.selected_id == text_clip_node_id(TOP)


def _click_name(strip: ComposedStrip, key: str) -> None:
    row = strip_row_keys(strip.session).index(key)
    x, _y, w, _h = strip.overlay.row_label_rect(row)
    strip.pointer.press(x + w / 2, strip.row_y(row))
    strip.pointer.release()


def test_a_visualizers_row_opens_its_page_and_a_clip_opens_the_clips(
    strip: ComposedStrip,
) -> None:
    focus = strip.controls.shell_focus
    own, clip = row_node_id("layer_1"), timeline_row_node_id("layer_1")
    strip.click("layer_1", 15.0)
    assert focus.selected_id == clip
    # A gap lets go of the clip.
    strip.click("layer_1", 50.0)
    assert (focus.selected_id, strip.selection) == (own, set())
    # Taking the only clip out of the selection does too.
    strip.click("layer_1", 15.0)
    strip.click("layer_1", 15.0, ctrl=True)
    assert (focus.selected_id, strip.selection) == (own, set())
    # The arrow keys select one again, and the keys stay on the strip.
    strip.key(pygame.K_LEFT)
    assert focus.selected_id == clip
    assert focus.region is ShellRegion.TIMELINE


def test_a_clip_selected_any_other_way_opens_its_page(strip: ComposedStrip) -> None:
    focus = strip.controls.shell_focus
    strip.click("layer_1", 50.0)
    select_clip(strip.session, "layer_1", 10.0)
    strip.controls.tick(0.1)
    assert focus.selected_id == timeline_row_node_id("layer_1")
    # Not while the navigator has the keys: the page there is the user's choice.
    strip.controls.navigator.select(row_node_id("layer_1"))
    strip.controls.set_shell_region(ShellRegion.NAVIGATOR)
    strip.controls.tick(0.1)
    assert focus.selected_id == row_node_id("layer_1")


@pytest.mark.parametrize("key,t_sec", (("layer_1", 15.0), (TOP, 65.0)))
def test_a_rows_name_lets_go_of_its_clip_and_opens_the_layer(
    strip: ComposedStrip, key: str, t_sec: float
) -> None:
    focus = strip.controls.shell_focus
    strip.click(key, t_sec)
    assert strip.selection and focus.selected_id != row_node_id(key)
    _click_name(strip, key)
    strip.controls.tick(0.1)
    assert strip.selection == set()
    assert focus.selected_id == row_node_id(key)
    # From one of the layer's other pages as well.
    focus.selected_id = f"{row_node_id(key)}:placement"
    _click_name(strip, key)
    assert focus.selected_id == row_node_id(key)


OPEN = ("toggle_arm_row", "toggle_row_follow")
VISIT = ("toggle_row_solo", "toggle_row_enabled")


def _press_button(strip: ComposedStrip, name: str, key: str) -> None:
    """Press a row header button as the shell does, then run a frame."""
    strip.controls.press_strip()
    getattr(strip.strip, name)(strip_row_keys(strip.session).index(key))
    strip.controls.tick(0.1)


@pytest.mark.parametrize("name", OPEN)
def test_arm_and_follow_open_the_layer_and_let_go_of_clips(
    strip: ComposedStrip, name: str
) -> None:
    focus = strip.controls.shell_focus
    strip.click("layer_1", 15.0)
    _press_button(strip, name, "layer_1")
    assert strip.selection == set()
    assert focus.selected_id == row_node_id("layer_1")


@pytest.mark.parametrize("name", VISIT)
def test_solo_and_power_leave_the_clip_you_are_working_on(
    strip: ComposedStrip, name: str
) -> None:
    focus = strip.controls.shell_focus
    strip.click("layer_1", 15.0)
    before = strip.selection
    _press_button(strip, name, "layer_1")
    assert strip.selection == before != set()
    assert focus.selected_id == timeline_row_node_id("layer_1")


@pytest.mark.parametrize("name", VISIT)
@pytest.mark.parametrize("clip", (False, True))
def test_solo_and_power_leave_any_page_of_the_layer(
    strip: ComposedStrip, name: str, clip: bool
) -> None:
    controls = strip.controls
    page = layer_page_node_id("layer_1", "effects")
    strip.click("layer_1", 15.0 if clip else 50.0)
    controls.tick(0.1)
    controls.navigator.select(page)
    controls.set_shell_region(ShellRegion.INSPECTOR)
    _press_button(strip, name, "layer_1")
    assert controls.shell_focus.selected_id == page
    assert controls.shell_focus.region is ShellRegion.TIMELINE
    assert bool(strip.selection) is clip
    controls.undo()
    assert controls.shell_focus.selected_id == page


@pytest.mark.parametrize("name", VISIT)
def test_solo_and_power_on_another_layer_open_it(
    strip: ComposedStrip, name: str
) -> None:
    focus = strip.controls.shell_focus
    strip.click("layer_1", 15.0)
    _press_button(strip, name, "layer_3")
    assert strip.selection == set()
    assert focus.selected_id == row_node_id("layer_3")
    # Clips selected on several rows are all kept from any of them.
    strip.click("layer_1", 15.0)
    strip.click("layer_2", 15.0, ctrl=True)
    before = strip.selection
    assert len(before) == 2
    _press_button(strip, name, "layer_1")
    assert strip.selection == before
    assert focus.selected_id == timeline_row_node_id("layer_1")


def test_power_on_a_text_row_follows_the_same_rule(strip: ComposedStrip) -> None:
    focus = strip.controls.shell_focus
    strip.click(TOP, 65.0)
    focus.selected_id = text_clip_node_id(TOP, "style")
    _press_button(strip, "toggle_row_enabled", TOP)
    assert strip.selection == {(TOP, 60.0)}
    assert focus.selected_id == text_clip_node_id(TOP, "style")
    _press_button(strip, "toggle_row_enabled", LOW)
    assert strip.selection == set()
    assert focus.selected_id == row_node_id(LOW)


def test_a_press_that_picks_no_row_keeps_the_page(strip: ComposedStrip) -> None:
    strip.controls.navigator.select("mixer")
    strip.controls.press_strip()
    assert strip.controls.shell_focus.region is ShellRegion.TIMELINE
    assert strip.controls.shell_focus.selected_id == "mixer"


def test_arrows_open_the_clip_they_step_to(strip: ComposedStrip) -> None:
    strip.click(LOW, 5.0)
    focus = strip.controls.shell_focus
    assert focus.selected_id == row_node_id(LOW)
    strip.key(pygame.K_RIGHT)
    assert strip.selection == {(LOW, 40.0)}
    assert focus.selected_id == text_clip_node_id(LOW)


def test_picking_a_clip_leaves_the_page_for_every_clip(strip: ComposedStrip) -> None:
    controls = strip.controls
    every = {(TOP, 10.0), (TOP, 20.0), (TOP, 60.0)}
    layer_style = text_page_node_id(TOP, "style")
    clip_style = text_clip_node_id(TOP, "style")
    controls.navigator.select(layer_style)
    assert strip.selection == every
    strip.click(TOP, 65.0, ctrl=True)
    assert strip.selection == every - {(TOP, 60.0)}
    assert controls.shell_focus.selected_id == clip_style
    controls.navigator.select(layer_style)
    assert strip.selection == every
    # Off every clip, the page is still for them all.
    strip.click(TOP, 50.0)
    controls.tick(0.1)
    assert controls.shell_focus.selected_id == layer_style
    assert strip.selection == every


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
    strip: ComposedStrip, start: float, end: float, after: list, label: str
) -> None:
    strip.drag(TOP, start, end)
    assert _spans(strip.clips()) == [(a, b) for a, b in after]
    history = strip.controls.edit_history
    assert history.undo_scopes == {TIMELINE_SCOPE, text_layer_scope("text_1")}
    assert history.undo_label == label
    strip.controls.undo()
    assert strip.clips() == (A, B, C)
    strip.controls.redo()
    assert _spans(strip.clips()) == [(a, b) for a, b in after]


def test_a_drag_carries_every_selected_clip_and_its_selection(strip: ComposedStrip) -> None:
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


def test_esc_puts_a_dragged_clip_back(strip: ComposedStrip) -> None:
    strip.drag(TOP, 65.0, 80.0, drop=False)
    assert strip.clips() != (A, B, C)
    assert strip.pointer.clip_gesture == "move"
    strip.key(pygame.K_ESCAPE)
    strip.pointer.release()
    assert strip.clips() == (A, B, C)
    assert strip.selection == {(TOP, 60.0)}
    assert not strip.controls.edit_history.can_undo


def test_a_drag_does_not_restart_the_selection_flash(strip: ComposedStrip) -> None:
    strip.click(TOP, 65.0)
    serial = strip.session.timeline.selected_clip_serial
    strip.drag(TOP, 65.0, 80.0)
    assert strip.session.timeline.selected_clip_serial == serial


def test_a_drag_catches_on_a_song_marker_unless_alt_is_held(strip: ComposedStrip) -> None:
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


def test_hover_offers_the_gesture_only_where_text_can_be_edited(strip: ComposedStrip) -> None:
    strip.pointer.motion(*strip.at(TOP, 65.0))
    assert strip.pointer.clip_gesture == "move"
    strip.session.timeline.locked = True
    assert strip.pointer.clip_gesture is None
    strip.session.timeline.locked = False
    lock_text(strip.session, ids=("text_2",))
    assert strip.pointer.clip_gesture == "move"
    lock_text(strip.session)
    assert strip.pointer.clip_gesture is None


def test_split_copies_the_words_to_both_halves(strip: ComposedStrip) -> None:
    strip.click(TOP, 5.0)
    strip.seek(14.0)
    strip.key(pygame.K_k, pygame.KMOD_CTRL)
    first, second = strip.clips()[:2]
    assert (first, second) == (
        text_clip(10.0, 14.0, A.body),
        text_clip(14.0, 20.0, A.body),
    )
    assert strip.selection == {(TOP, 14.0)}


def test_split_and_delete_act_on_every_selected_clip(strip: ComposedStrip) -> None:
    strip.session.text.text_layers[1] = text_layer(
        text_clip(12.0, 18.0, "low"), layer_id="text_2"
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


def test_delete_moves_on_to_the_next_clip(strip: ComposedStrip) -> None:
    strip.click(TOP, 25.0)
    strip.delete()
    assert strip.clips() == (A, C)
    assert strip.selection == {(TOP, 60.0)}
    strip.delete()
    strip.delete()
    assert strip.clips() == ()


def test_double_click_edits_the_words(strip: ComposedStrip) -> None:
    strip.double_click(TOP, 65.0)
    modal = strip.controls.modal_host
    assert modal.active
    assert modal._text_state.draft == "sea"
    assert strip.controls.playhead_sec() == 0.0


def test_double_click_in_a_gap_adds_a_clip_up_to_the_next(strip: ComposedStrip) -> None:
    strip.double_click(LOW, 60.0)
    added = strip.clips(LOW)[1]
    assert added.end - added.start == pytest.approx(NEW_TEXT_CLIP_SEC)
    assert added.body == NEW_TEXT_CLIP_BODY
    assert strip.selection == {(LOW, added.start)}
    assert strip.controls.modal_host.active
    strip.controls.modal_host.dismiss()
    strip.double_click(LOW, 38.0)
    assert strip.clips(LOW)[0].end == 40.0


@pytest.mark.parametrize("t_sec", (15.0, 40.0))
def test_double_click_says_why_text_cannot_be_edited(
    strip: ComposedStrip, t_sec: float
) -> None:
    lock_text(strip.session)
    before = strip.clips()
    strip.double_click(TOP, t_sec)
    assert not strip.controls.modal_host.active
    assert strip.clips() == before
    assert strip.controls.playhead_sec() == 0.0
    assert _said(strip) == f"Unlock {_name(strip, TOP)} to edit its clips"
    strip.session.timeline.locked = True
    strip.double_click(TOP, t_sec)
    assert _said(strip) == "Unlock the timeline to edit clips"


# --- locks


def _said(strip: ComposedStrip) -> str:
    return strip.controls.notification_active().message


def _name(strip: ComposedStrip, key: str) -> str:
    return next(
        layer.name
        for layer in strip.session.text.text_layers
        if text_layer_key(layer.id) == key
    )


def _edit_everything(strip: ComposedStrip, key: str) -> None:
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


def test_a_texts_lock_holds_its_row_and_no_other(strip: ComposedStrip) -> None:
    lock_text(strip.session, ids=("text_1",))
    strip.click(TOP, 15.0)
    strip.key(pygame.K_DELETE)
    assert not strip.controls.modal_host.active
    reason = f"Unlock {_name(strip, TOP)} to change its clips"
    assert _said(strip) == reason
    for command in ("edit.cut", "edit.paste", "edit.duplicate"):
        strip.controls.dismiss_notification()
        command_by_id(command).run(strip.controls)
        assert _said(strip) == reason
    _edit_everything(strip, TOP)
    assert strip.clips() == (A, B, C)
    strip.click(LOW, 45.0)
    strip.drag(LOW, 45.0, 60.0)
    assert strip.clips(LOW) != (D,)
    strip.controls.undo()
    assert strip.clips(LOW) == (D,)
    _edit_everything(strip, "layer_1")
    assert strip.session.timeline.lanes["layer_1"] != LANE


def test_the_timeline_lock_holds_every_row(strip: ComposedStrip) -> None:
    strip.session.timeline.locked = True
    _edit_everything(strip, "layer_1")
    assert strip.session.timeline.lanes["layer_1"] == LANE
    _edit_everything(strip, TOP)
    assert strip.clips() == (A, B, C)
    strip.key(pygame.K_DELETE)
    assert _said(strip) == "Unlock the timeline to change clips"


def test_an_edit_to_several_rows_minds_every_rows_lock(strip: ComposedStrip) -> None:
    lock_text(strip.session, ids=("text_2",))
    reason = f"Unlock {_name(strip, LOW)} to change its clips"
    strip.click(TOP, 15.0)
    strip.click(LOW, 45.0, ctrl=True)
    editor = strip.strip.text_clip_editor

    def drag() -> None:
        assert not editor.begin_drag(TOP, 15.0, None, 15.0)

    for edit in (
        lambda: editor.prompt_delete_selected(TOP),
        lambda: editor.delete_selected(TOP),
        lambda: editor.split_selected_at(TOP, 45.0),
        drag,
        lambda: strip.strip.clip_clipboard.cut(TOP),
        lambda: strip.strip.clip_clipboard.duplicate(TOP),
    ):
        strip.controls.dismiss_notification()
        edit()
        assert not strip.controls.modal_host.active
        assert (strip.clips(), strip.clips(LOW)) == ((A, B, C), (D,))
        assert _said(strip) == reason
    # A paste that would reach down onto the locked row.
    clipboard = strip.strip.clip_clipboard
    assert clipboard.copy(TOP)
    assert clipboard.paste_hint(TOP) == reason
    assert not clipboard.paste(TOP, 80.0)
    assert (strip.clips(), strip.clips(LOW)) == ((A, B, C), (D,))


def test_a_lock_put_on_during_a_drag_puts_the_clips_back(strip: ComposedStrip) -> None:
    editor = strip.strip.text_clip_editor
    for lock_then in (lambda: editor.update_drag(50.0), editor.end_drag):
        lock_text(strip.session, False)
        assert editor.begin_drag(TOP, 65.0, None, 65.0)
        editor.update_drag(75.0)
        assert strip.clips() != (A, B, C)
        lock_text(strip.session)
        lock_then()
        assert strip.clips() == (A, B, C)
        assert not editor.dragging
        assert not strip.controls.edit_history.can_undo


def test_undo_of_a_text_clip_waits_for_the_timeline_and_its_own_text(
    strip: ComposedStrip,
) -> None:
    strip.drag(TOP, 65.0, 75.0)
    moved = strip.clips()
    lock_text(strip.session, ids=("text_2",))
    strip.session.timeline.locked = True
    strip.controls.undo()
    assert strip.clips() == moved
    assert _said(strip) == "Unlock the timeline to undo this step"
    lock_text(strip.session)
    strip.controls.undo()
    assert _said(strip) == f"Unlock the timeline and {_name(strip, TOP)} to undo this step"
    strip.session.timeline.locked = False
    strip.controls.undo()
    assert strip.clips() == moved
    lock_text(strip.session, False, ids=("text_1",))
    strip.controls.undo()
    assert strip.clips() == (A, B, C)
    assert strip.session.text.text_layers[1].locked


def test_a_take_holds_text_rows(strip: ComposedStrip) -> None:
    strip.session.timeline.recording = True
    assert not strip.strip.text_clip_editor.allowed
    assert not strip.strip.text_clip_editor.begin_drag(TOP, 15.0, None, 15.0)


def test_layer_only_keys_do_nothing_on_a_text_row(strip: ComposedStrip) -> None:
    strip.click(TOP, 15.0)
    for key in (pygame.K_a, pygame.K_b, pygame.K_c, pygame.K_COMMA, pygame.K_PERIOD):
        strip.key(key)
    timeline = strip.session.timeline
    assert not timeline.armed_slots
    assert strip.clips() == (A, B, C)
    assert timeline.lanes["layer_1"] == LANE


# --- clipboard


def test_copied_text_pastes_over_the_clips_on_another_text_row(strip: ComposedStrip) -> None:
    strip.click(TOP, 15.0)
    command_by_id("edit.copy").run(strip.controls)
    strip.click(LOW, 5.0)
    strip.seek(45.0)
    command_by_id("edit.paste").run(strip.controls)
    assert strip.clips(LOW) == (
        text_clip(40.0, 45.0, "dee"),
        text_clip(45.0, 55.0, A.body),
    )
    assert strip.selection == {(LOW, 45.0)}
    assert strip.controls.playhead_sec() == pytest.approx(55.0)
    assert strip.controls.edit_history.undo_scopes == {
        TIMELINE_SCOPE,
        text_layer_scope("text_2"),
    }


def test_cut_and_duplicate(strip: ComposedStrip) -> None:
    strip.click(TOP, 65.0)
    command_by_id("edit.duplicate").run(strip.controls)
    assert _spans(strip.clips())[2:] == [(60, 70), (70, 80)]
    command_by_id("edit.cut").run(strip.controls)
    assert strip.clips() == (A, B, C)
    assert strip.strip.clip_clipboard.has_clips


@pytest.mark.parametrize(("source", "other"), [(TOP, "layer_2"), ("layer_1", LOW)])
def test_clips_paste_only_onto_their_own_kind_of_row(
    strip: ComposedStrip, source: str, other: str
) -> None:
    clipboard = strip.strip.clip_clipboard
    before = (strip.clips(LOW), strip.session.timeline.lanes.get("layer_2"))
    strip.click(source, 15.0)
    assert clipboard.copy(source)
    assert clipboard.paste_hint(source) is None
    assert clipboard.paste_hint(other) is not None
    assert not clipboard.paste(other, 5.0)
    assert (strip.clips(LOW), strip.session.timeline.lanes.get("layer_2")) == before


def _add_title(strip: ComposedStrip) -> None:
    layers = strip.session.text.text_layers
    titled = replace(layers[0].clips[0], title="Name")
    layers[0] = replace(layers[0], clips=(titled, *layers[0].clips[1:]))


def test_a_clips_menu_edits_its_title(strip: ComposedStrip) -> None:
    modal = strip.controls.modal_host
    for title in ("", "Name"):
        items = _menu(strip, TOP, 15.0)
        assert "Edit title…" not in items
        items["Edit text…"].run()
        view = modal.view_state()
        assert (view.cta, view.text_field_index) == ("Edit text", 1)
        assert view.text_fields[0].draft == title
        modal.cancel()
        _add_title(strip)


def test_a_clip_added_beside_a_titled_one_asks_for_its_title_too(strip: ComposedStrip) -> None:
    _add_title(strip)
    end = strip.clips()[-1].end
    strip.double_click(TOP, end + 10.0)
    added = strip.clips()[-1]
    assert (added.title, added.body) == ("", NEW_TEXT_CLIP_BODY)
    view = strip.controls.modal_host.view_state()
    assert [field.label for field in view.text_fields] == [
        "title (optional)",
        "body (optional, Shift+Enter for a new line)",
    ]
    # It opens on the body, with nothing in it.
    assert (view.text_field_index, view.draft) == (1, "")
    strip.controls.modal_host.handle_text_input("La la")
    strip.controls.modal_host.handle_keydown(keydown(pygame.K_TAB, mod=pygame.KMOD_SHIFT))
    strip.controls.modal_host.handle_text_input("Verse")
    strip.controls.modal_host.activate_text_button(0)
    assert (strip.clips()[-1].title, strip.clips()[-1].body) == ("Verse", "La la")


def test_a_copied_clip_keeps_its_title(strip: ComposedStrip) -> None:
    _add_title(strip)
    strip.click(TOP, 15.0)
    command_by_id("edit.copy").run(strip.controls)
    strip.click(LOW, 5.0)
    strip.seek(45.0)
    command_by_id("edit.paste").run(strip.controls)
    assert strip.clips(LOW)[-1].title == "Name"


def test_a_clip_is_named_by_its_title_and_words() -> None:
    clip = text_clip(0.0, 1.0, "one\ntwo", "Name")
    assert clip_words(clip) == "Name · one two"
    assert clip_words(replace(clip, title="")) == "one two"
    assert clip_words(replace(clip, body="")) == "Name"


def test_text_does_not_spill_onto_the_layers_below(strip: ComposedStrip) -> None:
    strip.click(TOP, 15.0)
    strip.click(LOW, 45.0, ctrl=True)
    clipboard = strip.strip.clip_clipboard
    assert clipboard.copy(TOP)
    assert clipboard.paste_hint(LOW) is not None
    assert clipboard.paste_hint(TOP) is None


def test_edit_commands_follow_the_lock_of_the_focused_row(strip: ComposedStrip) -> None:
    strip.click(TOP, 15.0)
    cut = command_by_id("edit.cut")
    lock_text(strip.session, ids=("text_2",))
    assert cut.enabled(command_context(strip.controls))
    lock_text(strip.session)
    assert not cut.enabled(command_context(strip.controls))
    lock_text(strip.session, False)
    strip.session.timeline.locked = True
    assert not cut.enabled(command_context(strip.controls))


# --- menus


def _menu(strip: ComposedStrip, key: str, t_sec: float) -> dict[str, ContextMenuItem]:
    provider = strip.pointer.context_menu_at(*strip.at(key, t_sec))
    found: dict[str, ContextMenuItem] = {}
    for entry in provider():
        if isinstance(entry, ContextSubmenu):
            found |= {item.label: item for item in entry.items}
        if isinstance(entry, (ContextMenuItem, ContextSubmenu)):
            found[entry.label] = entry
    return found


def test_the_menu_lists_what_a_text_clip_can_do(strip: ComposedStrip) -> None:
    items = _menu(strip, TOP, 15.0)
    assert {"Edit text…", "Here", "Delete clip…", "Copy", "Paste here"} <= items.keys()
    assert not {"Cut in", "Cut out", "Arm for recording", "Solo visualizer"} & items.keys()
    items["Here"].run()
    assert _spans(strip.clips())[:2] == [(10, 15), (15, 20)]
    items["Show text"].run()
    assert not strip.session.text.text_layers[0].enabled
    items["Edit text…"].run()
    assert strip.controls.modal_host.active


def test_the_menu_fills_one_clip_with_lyrics(strip: ComposedStrip) -> None:
    items = _menu(strip, TOP, 15.0)
    items["Fill with lyrics…"].run()
    modal = strip.controls.modal_host
    assert modal.view_state().cta == "Fill with lyrics"
    modal.activate_text_button(1)
    strip.controls.text_layers.select_all_clips("text_1")
    fill = _menu(strip, TOP, 15.0)["Fill with lyrics…"]
    assert not fill.enabled
    assert fill.hint == "Select one clip to fill with lyrics"


def test_the_menu_in_a_gap_adds_a_clip(strip: ComposedStrip) -> None:
    items = _menu(strip, LOW, 80.0)
    assert "Edit text…" not in items
    items["Add clip here…"].run()
    assert len(strip.clips(LOW)) == 2
    assert strip.controls.modal_host.view_state().cta == "Edit text"


def test_a_locked_text_disables_its_menu_and_says_so(strip: ComposedStrip) -> None:
    lock_text(strip.session)
    items = _menu(strip, TOP, 15.0)
    for label in ("Edit text…", "Delete clip…", "Show text", "Rename…"):
        assert not items[label].enabled
        assert items[label].hint.startswith(f"Unlock {_name(strip, TOP)} to ")
    assert items["Copy"].enabled
    assert items["Duplicate text"].enabled


# --- the inspector and the strip


def test_trimming_in_the_inspector_keeps_the_clip_selected(strip: ComposedStrip) -> None:
    strip.click(TOP, 65.0)
    strip.controls.text_layers.layer("text_1").trim_to("start", 55.0)
    assert strip.selection == {(TOP, 55.0)}


def test_deleting_a_text_lets_go_of_its_clips(strip: ComposedStrip) -> None:
    strip.click(TOP, 65.0)
    strip.controls.text_layers.delete("text_1")
    assert strip.selection == set()


# --- commands that leave text alone


def _confirm(strip: ComposedStrip, button: str) -> None:
    modal = strip.controls.modal_host
    modal.activate_option(modal.view_state().options.index(button))


@pytest.mark.parametrize(
    ("prompt", "button"),
    [
        ("prompt_generate_timeline", "Generate"),
        ("prompt_fill_all_rows", "Fill all rows"),
        ("prompt_snap_clips", "Snap clips"),
        ("prompt_snap_clips_to_song_markers", "Snap clips"),
        ("prompt_set_visualizer_cuts", "Set visualizer cuts"),
    ],
)
def test_timeline_commands_leave_text_alone(prompt: str, button: str) -> None:
    strip = ComposedStrip(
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


def test_a_moved_song_marker_carries_layer_and_text_edges(strip: ComposedStrip) -> None:
    markers = strip.controls.song_markers
    markers.drop_at(10.0)
    index = strip.session.song_markers.times.index(10.0)
    markers.set_time(index, 12.0)
    assert strip.session.timeline.lanes["layer_1"].cues[0].t == 12.0
    assert strip.clips() == (replace(A, start=12.0), B, C)


def test_a_take_leaves_text_alone(strip: ComposedStrip) -> None:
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


def test_hover_gives_the_words_and_the_name_in_full(strip: ComposedStrip, monkeypatch) -> None:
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
        strip.overlay.layout.header_button_x("power") + 2, strip.row_y(0)
    )
    router.show_button_tooltip()
    assert shown == ["Hello\nthere", "TXT 1: Lyrics\nDrag to reorder", "Turn this text off"]


def test_a_gap_says_how_to_add_a_clip(strip: ComposedStrip, monkeypatch) -> None:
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
    # Not on a layer's row, over a clip, or while the text is locked.
    assert tooltip("layer_2", 40.0) == []
    assert tooltip(TOP, 15.0) == ["Hello\nthere"]
    lock_text(strip.session)
    assert tooltip(TOP, 40.0) == []
