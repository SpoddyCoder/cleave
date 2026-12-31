"""Undo and redo of timeline, song marker, and preset list edits."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

from cleave.layer_order import POST_FX_LINE
from cleave.placement import FULL_FRAME, CardPlacement, Placement
from cleave.song_markers import SongMarker
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.edit_history import (
    POST_FX_LINE_SCOPE,
    TIMELINE_SCOPE,
    EditHistory,
    clips_scope,
    layer_order_scope,
    placement_scope,
    preset_list_scope,
    text_layer_scope,
)
from cleave.viz.session import SongMarkerRuntime, set_layer_order
from tests.support.preset_list import entries
from tests.support.text_cards import card, card_layers, put_text_layers, text_layer
from tests.support.viz import make_controls


CARD = CardPlacement("bottom-left", 0.05, 0.95)


def _lane(*times: float) -> TimelineLane:
    return TimelineLane(
        baseline=0.0, cues=[SlotCue(t=t, level=1.0) for t in times]
    )


def _session() -> SimpleNamespace:
    return SimpleNamespace(
        settings=SimpleNamespace(editor_mode="visualizer"),
        signals=None,
        layer_order=["text_layer:card_1", "text_layer:card_2", POST_FX_LINE, "layer_1"],
        timeline=SimpleNamespace(
            focus_row=0,
            lanes={"layer_1": _lane(1.0)},
            bar_phase_offset=0,
            clip_selection=ClipSelection(),
            hard_cut_fades=SimpleNamespace(enabled=False),
            soft_cut_fades=SimpleNamespace(enabled=False, crossfade=False),
        ),
        song_markers=SongMarkerRuntime(),
        layers={
            "layer_1": SimpleNamespace(
                enabled=True,
                stem="drums",
                follow_stem=False,
                preset_list=entries("a.milk"),
                preset_switching="off",
                preset_switching_trigger="off",
                opacity_pct=50,
                preset_duration=30.0,
                soft_cut_duration=0.0,
                hard_cut_enabled=True,
                placed=False,
                placement=FULL_FRAME,
                edge_softness_pct=0,
                in_split=True,
                layer_preset=None,
                browse_snapshot=lambda: None,
            )
        },
        text=SimpleNamespace(
            text_layers=list(card_layers()),
            selected_text_clip=None,
        ),
        layout=SimpleNamespace(
            mode="stack", pattern="stripes", density=3.0, feather_pct=5, transition=2.0
        ),
    )


def test_undo_and_redo_restore_lanes() -> None:
    session = _session()
    history = EditHistory(session)
    with history.recording("Snap clips"):
        session.timeline.lanes["layer_1"] = _lane(2.0)
    assert history.can_undo is True
    assert history.undo() == "Snap clips"
    assert session.timeline.lanes["layer_1"].cues[0].t == 1.0
    assert history.can_undo is False
    assert history.redo() == "Snap clips"
    assert session.timeline.lanes["layer_1"].cues[0].t == 2.0


def test_a_command_that_changes_nothing_is_not_recorded() -> None:
    session = _session()
    history = EditHistory(session)
    with history.recording("Snap clips"):
        pass
    assert history.can_undo is False


def test_a_hand_edit_after_the_command_blocks_undo() -> None:
    session = _session()
    history = EditHistory(session)
    with history.recording("Generate timeline"):
        session.timeline.lanes["layer_1"] = _lane(2.0)
    session.timeline.lanes["layer_1"] = _lane(3.0)
    assert history.can_undo is False
    assert history.undo() is None
    assert session.timeline.lanes["layer_1"].cues[0].t == 3.0


def test_adding_a_layer_blocks_undo() -> None:
    session = _session()
    history = EditHistory(session)
    with history.recording("Clear rows"):
        session.timeline.lanes["layer_1"] = _lane()
    session.timeline.lanes["layer_2"] = _lane()
    assert history.can_undo is False


def test_undo_restores_everything_generate_touches() -> None:
    session = _session()
    changed: list[str] = []
    history = EditHistory(session, on_preset_list_change=changed.append)
    with history.recording("Generate timeline"):
        del session.timeline.lanes["layer_1"]
        session.layers["layer_1"].follow_stem = True
        session.layers["layer_1"].preset_list[:] = entries("b.milk")
        session.layout.mode = "split"
        session.layout.pattern = "strips"
        session.layout.density = 1.0
        session.layout.feather_pct = 0
        session.layout.transition = 1.0
        session.layers["layer_1"].opacity_pct = 100
    history.undo()
    assert session.layers["layer_1"].follow_stem is False
    assert session.timeline.lanes["layer_1"] == _lane(1.0)
    assert session.layers["layer_1"].opacity_pct == 50
    assert session.layers["layer_1"].preset_list == entries("a.milk")
    assert changed == ["layer_1"]
    mask = session.layout
    assert (
        mask.mode,
        mask.pattern,
        mask.density,
        mask.feather_pct,
        mask.transition,
    ) == (
        "stack",
        "stripes",
        3.0,
        5,
        2.0,
    )


def test_a_new_command_clears_redo() -> None:
    session = _session()
    history = EditHistory(session)
    with history.recording("Snap clips"):
        session.timeline.lanes["layer_1"] = _lane(2.0)
    history.undo()
    with history.recording("Set visualizer cuts"):
        session.timeline.lanes["layer_1"] = _lane(4.0)
    assert history.can_redo is False


def test_history_is_bounded() -> None:
    session = _session()
    history = EditHistory(session)
    for index in range(110):
        with history.recording("Snap clips"):
            session.timeline.lanes["layer_1"] = _lane(float(index + 2))
    undone = 0
    while history.undo() is not None:
        undone += 1
    assert undone == 100


def test_undo_and_redo_labels_name_the_command() -> None:
    session = _session()
    history = EditHistory(session)
    assert history.undo_label is None
    assert history.redo_label is None
    with history.recording("Generate timeline"):
        session.timeline.lanes["layer_1"] = _lane(2.0)
    assert history.undo_label == "Generate timeline"
    assert history.redo_label is None
    history.undo()
    assert history.undo_label is None
    assert history.redo_label == "Generate timeline"


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_edits_with_one_merge_key_fold_into_one_entry() -> None:
    session = _session()
    clock = _Clock()
    history = EditHistory(session, clock=clock)
    for t in (2.0, 3.0, 4.0):
        clock.now += 0.2
        with history.recording("Cue level", merge_key=("level", "layer_1", 1.0)):
            session.timeline.lanes["layer_1"] = _lane(t)
    assert history.undo() == "Cue level"
    assert session.timeline.lanes["layer_1"].cues[0].t == 1.0
    assert history.can_undo is False


def test_edits_past_the_merge_window_stay_separate() -> None:
    session = _session()
    clock = _Clock()
    history = EditHistory(session, clock=clock)
    key = ("level", "layer_1", 1.0)
    with history.recording("Cue level", merge_key=key):
        session.timeline.lanes["layer_1"] = _lane(2.0)
    clock.now += 5.0
    with history.recording("Cue level", merge_key=key):
        session.timeline.lanes["layer_1"] = _lane(3.0)
    history.undo()
    assert session.timeline.lanes["layer_1"].cues[0].t == 2.0


def test_a_different_merge_key_starts_a_new_entry() -> None:
    session = _session()
    history = EditHistory(session, clock=_Clock())
    with history.recording("Cue level", merge_key=("level", "layer_1", 1.0)):
        session.timeline.lanes["layer_1"] = _lane(2.0)
    with history.recording("Cue cut", merge_key=("cut", "layer_1", 1.0)):
        session.timeline.lanes["layer_1"] = _lane(3.0)
    assert history.undo() == "Cue cut"
    assert history.undo() == "Cue level"


def test_an_edit_outside_the_history_breaks_a_merge() -> None:
    session = _session()
    history = EditHistory(session, clock=_Clock())
    key = ("level", "layer_1", 1.0)
    with history.recording("Cue level", merge_key=key):
        session.timeline.lanes["layer_1"] = _lane(2.0)
    session.timeline.lanes["layer_1"] = _lane(5.0)
    with history.recording("Cue level", merge_key=key):
        session.timeline.lanes["layer_1"] = _lane(6.0)
    assert history.undo() == "Cue level"
    assert session.timeline.lanes["layer_1"].cues[0].t == 5.0
    assert history.can_undo is False


def test_begin_and_commit_span_frames_and_block_undo_meanwhile() -> None:
    session = _session()
    history = EditHistory(session)
    with history.recording("Snap clips"):
        session.timeline.lanes["layer_1"] = _lane(2.0)
    history.begin("Record take")
    session.timeline.lanes["layer_1"] = _lane(3.0)
    assert history.pending is True
    assert history.can_undo is False
    history.commit()
    assert history.undo() == "Record take"
    assert session.timeline.lanes["layer_1"].cues[0].t == 2.0


def test_cancel_drops_the_pending_edit() -> None:
    session = _session()
    history = EditHistory(session)
    history.begin("Move cue")
    history.cancel()
    assert history.pending is False
    assert history.can_undo is False


def test_undo_restores_the_selection_but_selection_alone_is_no_edit() -> None:
    session = _session()
    history = EditHistory(session)
    first = ClipSelection.only("layer_1", 1.0)
    moved = ClipSelection.of((("layer_1", 2.0), ("layer_2", 5.0)))
    session.timeline.clip_selection = first
    with history.recording("Move cue"):
        session.timeline.lanes["layer_1"] = _lane(2.0)
        session.timeline.clip_selection = moved
    with history.recording("Select"):
        session.timeline.clip_selection = ClipSelection()
    assert history.undo() == "Move cue"
    assert session.timeline.clip_selection == first
    assert history.redo() == "Move cue"
    assert session.timeline.clip_selection == moved


def test_preset_list_edits_carry_their_layer_scope() -> None:
    session = _session()
    history = EditHistory(session)
    with history.recording("Remove preset", scope=preset_list_scope("layer_1")):
        session.layers["layer_1"].preset_list = []
    assert history.undo_scopes == {preset_list_scope("layer_1")}
    assert history.undo() == "Remove preset"
    assert session.layers["layer_1"].preset_list == entries("a.milk")
    assert history.redo_scopes == {preset_list_scope("layer_1")}


def test_a_locked_scope_blocks_only_its_own_entries() -> None:
    session = _session()
    locked: set[tuple[str, ...]] = {preset_list_scope("layer_1")}
    history = EditHistory(session, scope_locked=lambda scope: scope in locked)
    with history.recording("Remove preset", scope=preset_list_scope("layer_1")):
        session.layers["layer_1"].preset_list = []
    assert history.undo_locked is True
    with history.recording("Snap clips"):
        session.timeline.lanes["layer_1"] = _lane(2.0)
    assert history.undo_scopes == {TIMELINE_SCOPE, clips_scope("layer_1")}
    assert history.undo_locked is False


def test_edits_in_different_scopes_do_not_merge() -> None:
    session = _session()
    history = EditHistory(session, clock=lambda: 0.0)
    with history.recording("Move", merge_key="k", scope=preset_list_scope("layer_1")):
        session.layers["layer_1"].preset_list = entries("b.milk")
    with history.recording("Move", merge_key="k"):
        session.timeline.lanes["layer_1"] = _lane(2.0)
    history.undo()
    assert session.layers["layer_1"].preset_list == entries("b.milk")


def test_an_edit_in_two_sections_waits_on_either_lock() -> None:
    session = _session()
    locked: set[tuple[str, ...]] = set()
    history = EditHistory(session, scope_locked=lambda scope: scope in locked)
    with history.recording("Delete clip"):
        session.timeline.lanes["layer_1"] = _lane(2.0)
        session.layers["layer_1"].preset_list = entries("b.milk")
    assert not history.undo_locked
    for scope in (TIMELINE_SCOPE, preset_list_scope("layer_1")):
        locked.clear()
        locked.add(scope)
        assert history.undo_locks == {scope}


def test_a_refused_edit_is_put_back_and_not_recorded() -> None:
    session = _session()
    said: list[str] = []
    history = EditHistory(
        session, refuse=lambda _before: "Unlock it", on_refused=said.append
    )
    with history.recording("Move cue") as edit:
        session.timeline.lanes["layer_1"] = _lane(2.0)
    assert edit.refused == "Unlock it" and said == ["Unlock it"]
    assert session.timeline.lanes["layer_1"] == _lane(1.0)
    assert not history.can_undo


def test_a_merged_run_that_ends_where_it_began_is_dropped() -> None:
    session = _session()
    history = EditHistory(session, clock=lambda: 0.0)
    for t in (2.0, 1.0):
        with history.recording("Trim clip", merge_key="k"):
            session.timeline.lanes["layer_1"] = _lane(t)
    assert not history.can_undo


def test_undo_and_redo_restore_song_markers_and_their_selection() -> None:
    session = _session()
    restored: list[bool] = []
    history = EditHistory(
        session, on_song_markers_restored=lambda: restored.append(True)
    )
    markers = session.song_markers
    with history.recording("Drop song marker"):
        markers.markers = [SongMarker(0.0), SongMarker(5.0)]
        markers.selected_index = 1
    assert history.undo_scopes == {TIMELINE_SCOPE}
    assert history.undo() == "Drop song marker"
    assert (markers.times, markers.selected_index) == ([], None)
    assert history.redo() == "Drop song marker"
    assert (markers.times, markers.selected_index) == ([0.0, 5.0], 1)
    assert len(restored) == 2


def test_an_unrecorded_marker_change_blocks_undo() -> None:
    session = _session()
    history = EditHistory(session)
    with history.recording("Snap clips"):
        session.timeline.lanes["layer_1"] = _lane(2.0)
    session.song_markers.times = [5.0]
    assert history.can_undo is False


def test_marker_selection_is_no_edit_and_survives_undoing_a_clip_edit() -> None:
    session = _session()
    history = EditHistory(session)
    session.song_markers.times = [0.0, 5.0]
    with history.recording("Snap clips"):
        session.timeline.lanes["layer_1"] = _lane(2.0)
    with history.recording("Select"):
        session.song_markers.selected_index = 1
    assert history.undo() == "Snap clips"
    assert session.song_markers.selected_index == 1


def test_holds_until_another_edit_begins() -> None:
    session = _session()
    history = EditHistory(session)
    before = history.begin("Move clip")
    assert history.holds(before)
    history.begin("Delete clip")
    assert not history.holds(before)
    history.cancel()
    assert not history.holds(before)


def test_a_placement_edit_carries_its_own_scope_and_undoes() -> None:
    session = _session()
    layer = session.layers["layer_1"]
    history = EditHistory(session)
    box = Placement(0.2, 0.2, 0.25, 0.25)
    with history.recording("Move layer", scope=placement_scope("layer_1")):
        layer.placed, layer.placement, layer.edge_softness_pct = True, box, 10
    assert history.undo_scopes == {placement_scope("layer_1")}
    history.undo()
    assert (layer.placed, layer.placement, layer.edge_softness_pct) == (
        False,
        FULL_FRAME,
        0,
    )
    history.redo()
    assert (layer.placed, layer.placement, layer.edge_softness_pct) == (True, box, 10)


def test_an_edit_to_a_clips_look_carries_both_scopes_and_undoes() -> None:
    session = _session()
    locked: set[tuple[str, ...]] = set()
    history = EditHistory(session, scope_locked=lambda scope: scope in locked)
    moved = CardPlacement("bottom-left", 0.2, 0.95, 1.5, True, 0.3)
    with history.recording("Move text"):
        card(session, "card_2").placement = moved
    scope = text_layer_scope("card_2")
    assert history.undo_scopes == {TIMELINE_SCOPE, scope}
    locked.add(scope)
    assert history.undo_locks == {scope}
    history.undo()
    assert card(session, "card_2").placement == CARD
    history.redo()
    assert card(session, "card_2").placement == moved
    card(session).body_font_size = 99
    assert not history.can_undo


@pytest.mark.parametrize(
    ("before", "after", "begun", "moved"),
    [
        ("abc", "bca", None, "a"),
        ("abc", "cab", None, "c"),
        # Either of two that swapped may have moved, unless the edit says.
        ("abc", "bac", None, "ab"),
        ("abc", "bac", "b", "b"),
        ("abcd", "dcba", None, "abcd"),
    ],
)
def test_a_new_order_carries_the_scope_of_the_text_that_moved(
    before: str, after: str, begun: str | None, moved: str
) -> None:
    session = _session()
    layers = {name: text_layer(layer_id=name) for name in before}
    put_text_layers(session, [layers[name] for name in before])
    history = EditHistory(session)
    scope = TIMELINE_SCOPE if begun is None else text_layer_scope(begun)
    with history.recording("Reorder", scope=scope):
        put_text_layers(session, [layers[name] for name in after])
    assert history.undo_scopes - {TIMELINE_SCOPE} == {
        text_layer_scope(name) for name in moved
    }


@pytest.mark.parametrize(
    ("moved", "scope"),
    [
        ("layer_2", ("layer_order", "layer_2")),
        ("text_layer:a", text_layer_scope("a")),
        (POST_FX_LINE, POST_FX_LINE_SCOPE),
    ],
)
def test_a_reorder_of_anything_in_the_list_undoes(moved: str, scope: object) -> None:
    session = make_controls(
        ("layer_1", "layer_2"), text_layers=[text_layer(layer_id="a")]
    ).session
    heard: list[list[str]] = []
    history = EditHistory(
        session,
        on_layer_order_restored=lambda: heard.append(list(session.layer_order)),
    )
    before = list(session.layer_order)
    after = [key for key in before if key != moved]
    after.insert(0 if moved != "text_layer:a" else len(after), moved)
    with history.recording("Reorder", scope=layer_order_scope(moved)):
        set_layer_order(session, after)
    assert history.undo_scopes == {scope}
    history.undo()
    assert session.layer_order == before
    history.redo()
    assert session.layer_order == after
    assert heard == [before, after]


def test_an_order_changed_outside_the_history_blocks_undo() -> None:
    session = make_controls(("layer_1", "layer_2")).session
    history = EditHistory(session)
    with history.recording("Reorder"):
        set_layer_order(session, ["layer_1", POST_FX_LINE, "layer_2"])
    set_layer_order(session, ["layer_1", "layer_2", POST_FX_LINE])
    assert not history.can_undo


def test_a_change_to_follow_stem_alone_is_a_change() -> None:
    session = _session()
    history = EditHistory(session)
    layer = session.layers["layer_1"]
    with history.recording("Follow stem"):
        layer.follow_stem = True
    history.undo()
    assert layer.follow_stem is False
    history.redo()
    assert layer.follow_stem is True
    layer.follow_stem = False
    assert history.can_undo is False
