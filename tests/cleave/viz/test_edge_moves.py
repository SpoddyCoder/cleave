"""Clip edges moved on visualizer and text rows, through the same code."""

from __future__ import annotations

import random
from dataclasses import replace

import pytest

from cleave.preset_list_entry import PresetListEntry
from cleave.text_layers import TextClip
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.edge_moves import (
    EdgeCount,
    edges_at,
    move_row_edges,
    plan_row_moves,
    row_edges,
)
from cleave.viz.row_lanes import row_lane
from cleave.viz.text_items import text_layer_key
from cleave.viz.timeline_clip_edits import row_clips, strip_clips
from tests.support.text_cards import text_layer
from tests.support.timeline import make_lane, make_timeline_controls

_DURATION = 120.0
_LAYER = "layer_1"
_TEXT = text_layer_key("text_1")


def _session(spans, **kwargs):
    """A visualizer row and a text row with clips at the same *spans*."""
    levels: dict[float, float] = {}
    for index, (start, end) in enumerate(spans):
        # Touching clips differ in level, or they would be one.
        levels[start] = 0.5 if index % 2 else 1.0
        levels.setdefault(end, 0.0)
    for start, _ in spans:
        assert levels[start] > 0.0
    lane = make_lane(0, *sorted(levels.items()))
    _, session, *_ = make_timeline_controls(
        slots=(_LAYER, "layer_2"), lanes={_LAYER: lane}, **kwargs
    )
    session.text.text_layers = [
        text_layer(*(TextClip(s, e, f"words {i}") for i, (s, e) in enumerate(spans)))
    ]
    return session


def _spans(session, key):
    return [(clip.start, clip.end) for clip in strip_clips(session, key, _DURATION)]


def _move_both(session, targets, **kwargs) -> EdgeCount:
    """Move the same edges on each row. Both must give the same answer."""
    counts = [
        move_row_edges(session, {key: targets}, _DURATION, **kwargs)
        for key in (_LAYER, _TEXT)
    ]
    assert counts[0] == counts[1]
    assert _spans(session, _LAYER) == _spans(session, _TEXT)
    return counts[0]


@pytest.mark.parametrize(
    ("spans", "targets", "expected", "count"),
    [
        # Touching clips stay touching.
        (
            [(10.0, 20.0), (20.0, 30.0)],
            {20.0: 22.0},
            [(10.0, 22.0), (22.0, 30.0)],
            EdgeCount(1, 0),
        ),
        # A gap closes, and both clips are still there.
        (
            [(10.0, 20.0), (21.0, 30.0)],
            {20.0: 20.5, 21.0: 20.5},
            [(10.0, 20.5), (20.5, 30.0)],
            EdgeCount(2, 0),
        ),
        # A clip that would shrink to nothing keeps an edge.
        ([(10.1, 10.9)], {10.1: 10.0, 10.9: 10.0}, [(10.0, 10.9)], EdgeCount(1, 1)),
        # Neighbours moving the same way do not block each other.
        (
            [(10.0, 12.0), (12.0, 14.0), (14.5, 16.0)],
            {10.0: 15.0, 12.0: 17.0, 14.0: 19.0, 14.5: 19.5, 16.0: 21.0},
            [(15.0, 17.0), (17.0, 19.0), (19.5, 21.0)],
            EdgeCount(5, 0),
        ),
        # A clip at either end of the song keeps that end.
        (
            [(0.0, 10.0), (90.0, _DURATION)],
            {0.0: 1.0, 10.0: 11.0, 90.0: 91.0, _DURATION: 100.0},
            [(0.0, 11.0), (91.0, _DURATION)],
            EdgeCount(2, 0),
        ),
    ],
)
def test_both_types_of_row_give_the_same_answer(
    spans, targets, expected, count
) -> None:
    session = _session(spans)
    assert row_edges(session, _LAYER, _DURATION) == row_edges(session, _TEXT, _DURATION)
    assert _move_both(session, targets) == count
    assert _spans(session, _TEXT) == expected


@pytest.mark.parametrize("stop_short", [False, True])
def test_any_move_gives_both_rows_the_same_clips(stop_short: bool) -> None:
    rng = random.Random(8)
    for _ in range(100):
        times = sorted(rng.uniform(0.0, _DURATION) for _ in range(10))
        spans = [(times[i], times[i + 1]) for i in range(9) if rng.random() < 0.7]
        session = _session(spans)
        targets = {
            t: float(round(t + rng.uniform(-15.0, 15.0)))
            for t in row_edges(session, _TEXT, _DURATION)
        }
        _move_both(session, targets, stop_short=stop_short)
        assert len(_spans(session, _LAYER)) == len(spans)


def test_what_a_visualizer_clip_holds_stays_with_it() -> None:
    first, second = PresetListEntry("a.milk"), PresetListEntry("b.milk")
    session = _session([(10.0, 20.0)])
    session.timeline.lanes[_LAYER] = TimelineLane(
        baseline=0.0,
        cues=[
            SlotCue(10.0, 0.6, blend="screen", role="lead", cut="hard", preset=first),
            SlotCue(20.0, 0.0, cut="soft"),
            SlotCue(21.0, 0.6, blend="screen", cut="soft", preset=second),
            SlotCue(30.0, 0.0, cut="hard"),
        ],
    )
    before = row_clips(session, _LAYER, _DURATION)
    move_row_edges(session, {_LAYER: {10.0: 11.0, 30.0: 32.0}}, _DURATION)
    assert row_clips(session, _LAYER, _DURATION) == [
        replace(before[0], start=11.0),
        replace(before[1], end=32.0),
    ]
    # Closing the gap leaves two clips, each starting its own preset.
    move_row_edges(session, {_LAYER: {20.0: 20.5, 21.0: 20.5}}, _DURATION)
    clips = row_clips(session, _LAYER, _DURATION)
    assert [(c.start, c.end, c.preset, c.cut_in) for c in clips] == [
        (11.0, 20.5, first, "hard"),
        (20.5, 32.0, second, "soft"),
    ]
    assert clips[1].recast


def test_words_and_titles_stay_with_their_clips() -> None:
    session = _session([(10.0, 20.0)])
    clips = (TextClip(10.0, 20.0, "one", "First"), TextClip(21.0, 30.0, "two", "Second"))
    session.text.text_layers = [text_layer(*clips, title=True)]
    move_row_edges(session, {_TEXT: {20.0: 21.0, 30.0: 28.0}}, _DURATION)
    assert session.text.text_layers[0].clips == (
        replace(clips[0], end=21.0),
        replace(clips[1], end=28.0),
    )


@pytest.mark.parametrize("key", [_LAYER, _TEXT])
def test_the_same_clips_stay_selected(key: str) -> None:
    session = _session([(10.0, 20.0), (20.0, 30.0), (40.0, 50.0)])
    session.timeline.clip_selection = ClipSelection.of(
        [(key, 10.0), (key, 20.0)], (key, 20.0)
    )
    session.text.selected_text_clip = ("text_1", 20.0)
    # The first clip lands where the second was.
    targets = {10.0: 20.0, 20.0: 25.0}
    move_row_edges(session, {key: targets}, _DURATION)
    assert session.timeline.clip_selection == ClipSelection.of(
        [(key, 20.0), (key, 25.0)], (key, 25.0)
    )
    assert session.text.selected_text_clip == (
        "text_1",
        25.0 if key == _TEXT else 20.0,
    )


def test_locked_rows_and_rows_that_follow_their_stems_are_left_out() -> None:
    session = _session([(10.0, 20.0)], following=("layer_2",))
    keys = (_TEXT, _LAYER, "layer_2")
    found = {_TEXT: (20.0,), _LAYER: (20.0,)}
    assert edges_at(session, keys, 20.0005, _DURATION) == found
    assert edges_at(session, keys, 20.1, _DURATION) == {}
    session.layers[_LAYER].locked = True
    session.text.text_layers[0] = replace(session.text.text_layers[0], locked=True)
    assert edges_at(session, keys, 20.0, _DURATION) == {}
    targets = {key: {20.0: 25.0} for key in keys}
    assert move_row_edges(session, targets, _DURATION) == EdgeCount()
    assert _spans(session, _LAYER) == _spans(session, _TEXT) == [(10.0, 20.0)]
    assert "layer_2" not in session.timeline.lanes


def test_a_plan_changes_nothing() -> None:
    session = _session([(10.0, 20.0)])
    lane = row_lane(session, _LAYER)
    plan = plan_row_moves(session, _LAYER, {20.0: 25.0}, _DURATION)
    assert (plan.moved, plan.stayed) == ((20.0,), ())
    assert row_lane(session, _LAYER) == lane
