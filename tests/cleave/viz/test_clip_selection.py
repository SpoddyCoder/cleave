"""The shared clip selection and edits that act on several clips."""

from __future__ import annotations

import pygame

from cleave.timeline import lane_clips
from cleave.viz.clip_context_menu import clip_menu_entries
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.context_menu import ContextMenuItem
from cleave.viz.navigator import timeline_row_title
from cleave.viz.timeline_clip_edits import clip_edits_allowed
from cleave.viz.tuning_view_state import clip_group_view
from tests.support.confirm import confirm
from tests.support.timeline import make_lane, make_timeline_controls
from tests.support.viz import keydown

_SLOTS = ("layer_1", "layer_2", "layer_3")


def _controls(**kwargs):
    lanes = {
        "layer_1": make_lane(False, (4.0, True), (10.0, False), (16.0, True), (20.0, False)),
        "layer_2": make_lane(False, (8.0, True), (14.0, False), (30.0, True), (36.0, False)),
        "layer_3": make_lane(False, (50.0, True), (60.0, False)),
    }
    controls, session, *_ = make_timeline_controls(slots=_SLOTS, lanes=lanes, **kwargs)
    return controls, session


def _starts(session, slot: str) -> list[float]:
    return [
        clip.start
        for clip in lane_clips(
            session.timeline.lanes[slot], inherit=0.0, duration_sec=100.0
        )
    ]


def _levels(session, slot: str) -> list[float]:
    return [
        clip.level
        for clip in lane_clips(
            session.timeline.lanes[slot], inherit=0.0, duration_sec=100.0
        )
    ]


# ClipSelection


def test_toggle_adds_as_anchor_and_removes() -> None:
    selection = ClipSelection.only("a", 1.0).toggled("b", 2.0)
    assert selection.count == 2
    assert selection.anchor == ("b", 2.0)
    back = selection.toggled("b", 2.0)
    assert back == ClipSelection.only("a", 1.0)
    assert back.toggled("a", 1.0).empty


def test_sole_start_only_for_one_clip_on_that_slot() -> None:
    assert ClipSelection.only("a", 1.0).sole_start("a") == 1.0
    assert ClipSelection.only("a", 1.0).sole_start("b") is None
    both = ClipSelection.of((("a", 1.0), ("a", 3.0)))
    assert both.sole_start("a") is None
    assert both.on_slot("a") == (1.0, 3.0)


def test_remapped_and_without_slot_keep_the_anchor_in_step() -> None:
    selection = ClipSelection.of((("a", 1.0), ("b", 2.0)), ("a", 1.0))
    moved = selection.remapped("a", {1.0: 5.0})
    assert moved.contains("a", 5.0) and moved.anchor == ("a", 5.0)
    dropped = moved.without_slot("a")
    assert dropped == ClipSelection(frozenset({("b", 2.0)}), ("b", 2.0))


# Clicks


def test_ctrl_click_builds_a_selection_across_rows() -> None:
    controls, session = _controls()
    assert controls.select_clip_at("layer_1", 5.0)
    assert controls.toggle_clip_at("layer_2", 31.0)
    selection = session.timeline.clip_selection
    assert selection.clips == {("layer_1", 4.0), ("layer_2", 30.0)}
    assert selection.anchor == ("layer_2", 30.0)
    assert controls.toggle_clip_at("layer_1", 5.0)
    assert session.timeline.clip_selection.clips == {("layer_2", 30.0)}


def test_shift_click_selects_the_span_over_the_rows_between() -> None:
    controls, session = _controls()
    controls.select_clip_at("layer_1", 5.0)
    assert controls.extend_clip_selection_at("layer_2", 31.0)
    # 4 to 36 on layers 1 and 2; layer 3's clip starts after it.
    assert session.timeline.clip_selection.clips == {
        ("layer_1", 4.0),
        ("layer_1", 16.0),
        ("layer_2", 8.0),
        ("layer_2", 30.0),
    }
    assert session.timeline.clip_selection.anchor == ("layer_1", 4.0)


def test_plain_click_on_a_member_keeps_the_selection() -> None:
    controls, session = _controls()
    controls.select_clip_at("layer_1", 5.0)
    controls.toggle_clip_at("layer_2", 9.0)
    controls.select_clip_at("layer_1", 5.0)
    assert session.timeline.clip_selection.count == 2
    assert session.timeline.clip_selection.anchor == ("layer_1", 4.0)
    controls.select_only_clip_at("layer_1", 5.0)
    assert session.timeline.clip_selection == ClipSelection.only("layer_1", 4.0)


def test_select_all_and_clear() -> None:
    controls, session = _controls()
    controls.clip_editor.select_all()
    assert session.timeline.clip_selection.count == 5
    controls.clear_clip_selection()
    assert session.timeline.clip_selection.empty


# Edits on the selection


def _select_two(session) -> None:
    session.timeline.clip_selection = ClipSelection.of(
        (("layer_1", 4.0), ("layer_2", 8.0)), ("layer_1", 4.0)
    )


def test_opacity_keys_step_every_selected_clip_as_one_undo_step() -> None:
    controls, session = _controls()
    _select_two(session)
    controls.handle_keydown(keydown(pygame.K_COMMA))
    controls.handle_keyup(pygame.event.Event(pygame.KEYUP, key=pygame.K_COMMA))
    controls.handle_keydown(keydown(pygame.K_COMMA))
    controls.handle_keyup(pygame.event.Event(pygame.KEYUP, key=pygame.K_COMMA))
    assert _levels(session, "layer_1") == [0.98, 1.0]
    assert _levels(session, "layer_2") == [0.98, 1.0]
    assert controls.clip_editor.history.undo() == "Clip level"
    assert _levels(session, "layer_1") == [1.0, 1.0]
    assert _levels(session, "layer_2") == [1.0, 1.0]


def test_blend_cycles_from_the_anchor_onto_every_clip() -> None:
    controls, session = _controls()
    _select_two(session)
    controls.handle_keydown(keydown(pygame.K_b))
    blends = {
        slot: lane_clips(
            session.timeline.lanes[slot], inherit=0.0, duration_sec=100.0
        )[0].blend
        for slot in ("layer_1", "layer_2")
    }
    assert blends["layer_1"] is not None
    assert blends["layer_1"] == blends["layer_2"]


def test_keys_leave_a_selection_on_other_rows_alone() -> None:
    controls, session = _controls(focus_row=2)
    _select_two(session)
    controls.handle_keydown(keydown(pygame.K_COMMA))
    assert _levels(session, "layer_1") == [1.0, 1.0]


def test_delete_removes_every_selected_clip_and_clears() -> None:
    controls, session = _controls()
    _select_two(session)
    controls.handle_keydown(keydown(pygame.K_DELETE))
    modal = controls.clip_editor.modal
    view = modal.view_state()
    assert (view.message, view.options) == (
        "Delete 2 clips?",
        ("Delete clips", "Cancel"),
    )
    assert _starts(session, "layer_1") == [4.0, 16.0]
    confirm(modal)
    assert _starts(session, "layer_1") == [16.0]
    assert _starts(session, "layer_2") == [30.0]
    assert session.timeline.clip_selection.empty
    assert controls.clip_editor.history.undo() == "Delete clips"
    assert _starts(session, "layer_1") == [4.0, 16.0]


def test_split_at_playhead_splits_each_selected_clip_it_crosses() -> None:
    controls, session = _controls(position_sec=9.0)
    _select_two(session)
    controls.handle_keydown(keydown(pygame.K_k, mod=pygame.KMOD_CTRL))
    assert _starts(session, "layer_1") == [4.0, 9.0, 16.0]
    assert _starts(session, "layer_2") == [8.0, 9.0, 30.0]
    assert session.timeline.clip_selection.clips == {
        ("layer_1", 9.0),
        ("layer_2", 9.0),
    }


def test_dragging_a_selected_clip_moves_the_group() -> None:
    controls, session = _controls()
    _select_two(session)
    editor = controls.clip_editor
    assert editor.begin_drag("layer_1", 4.0, None, 5.0)
    editor.update_drag(8.0)
    editor.end_drag()
    assert _starts(session, "layer_1") == [7.0, 16.0]
    assert _starts(session, "layer_2") == [11.0, 30.0]
    assert session.timeline.clip_selection.clips == {
        ("layer_1", 7.0),
        ("layer_2", 11.0),
    }
    assert editor.history.undo() == "Move clips"
    assert _starts(session, "layer_2") == [8.0, 30.0]


def test_a_group_drag_stops_when_any_clip_meets_a_neighbour() -> None:
    controls, session = _controls()
    _select_two(session)
    editor = controls.clip_editor
    editor.begin_drag("layer_1", 4.0, None, 5.0)
    # Layer 1's clip ends at 10 and its neighbour starts at 16.
    editor.update_drag(50.0)
    assert _starts(session, "layer_1") == [10.0, 16.0]
    assert _starts(session, "layer_2") == [14.0, 30.0]
    editor.cancel_drag()
    assert _starts(session, "layer_1") == [4.0, 16.0]
    assert session.timeline.clip_selection.count == 2


def test_dragging_an_unselected_clip_moves_only_it() -> None:
    controls, session = _controls()
    _select_two(session)
    editor = controls.clip_editor
    assert editor.begin_drag("layer_2", 30.0, None, 31.0)
    editor.update_drag(41.0)
    editor.end_drag()
    assert _starts(session, "layer_2") == [8.0, 40.0]
    assert _starts(session, "layer_1") == [4.0, 16.0]
    assert session.timeline.clip_selection == ClipSelection.only("layer_2", 40.0)


# Page and menu


def test_group_view_marks_differing_values_mixed() -> None:
    controls, session = _controls()
    _select_two(session)
    controls.clip_editor.set_level_pct("layer_1", 50)
    session.timeline.clip_selection = ClipSelection.of(
        (("layer_1", 4.0), ("layer_1", 16.0), ("layer_2", 8.0)), ("layer_1", 4.0)
    )
    group = clip_group_view(session, 100.0)
    assert group is not None
    assert group.count == 3
    assert group.slots == {"layer_1", "layer_2"}
    assert (group.start, group.end) == (4.0, 20.0)
    assert "level" in group.mixed
    assert "blend" not in group.mixed


def test_row_title_names_several_clips() -> None:
    controls, session = _controls()
    session.timeline.clip_selection = ClipSelection.of(
        (("layer_1", 4.0), ("layer_1", 16.0))
    )
    assert timeline_row_title(session, "layer_1").endswith("> 2 clips")
    _select_two(session)
    assert timeline_row_title(session, "layer_1") == "Timeline > 2 clips on 2 layers"
    assert timeline_row_title(session, "layer_3").endswith("> Clip")


def test_group_menu_lists_only_items_for_every_clip() -> None:
    controls, session = _controls()
    _select_two(session)
    entries = clip_menu_entries(
        controls.clip_editor,
        "layer_1",
        seek_to=lambda _t: None,
        playhead_sec=lambda: 9.0,
        split_at_playhead=lambda: None,
    )
    labels = [entry.label for entry in entries]
    assert labels == ["Split at playhead", "Cut in", "Cut out", "Delete clips…"]
    delete = entries[-1]
    assert isinstance(delete, ContextMenuItem)
    assert clip_edits_allowed(session)
    delete.run()
    confirm(controls.clip_editor.modal)
    assert session.timeline.clip_selection.empty
