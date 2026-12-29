"""The bar phase: which clip edges move with it, and what it says."""

from __future__ import annotations

import pytest

from cleave.song_markers import SongMarker
from cleave.text_layers import TextClip
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_specs.timeline import SPECS
from cleave.viz.text_items import text_layer_key
from cleave.viz.timeline_clip_edits import strip_clips
from tests.support.following_strip import SLOT, FollowingStrip
from tests.support.stem_signals import BAR_SEC
from tests.support.text_cards import text_layer
from tests.support.viz import make_controls

_BEATS = tuple(float(i) for i in range(4, 101))
_BARS = _BEATS[::4]
_LAYER, _OTHER = "layer_1", "layer_2"
_TEXT = text_layer_key("text_1")
_SPANS = [(8.0, 12.0), (12.0, 20.0)]


def _lane(*spans: tuple[float, float]) -> TimelineLane:
    # Touching clips differ in level, or they would be one.
    levels: dict[float, float] = {}
    for index, (start, end) in enumerate(spans):
        levels[start] = 0.5 if index % 2 else 1.0
        levels.setdefault(end, 0.0)
    return TimelineLane(0.0, [SlotCue(t, v) for t, v in sorted(levels.items())])


def _controls(spans=(), words=(), *, markers=(), moves="visualizers", **kwargs):
    kwargs = {"beat_times": _BEATS, "bar_times": _BARS} | kwargs
    clips = [TextClip(s, e, f"word {i}") for i, (s, e) in enumerate(words)]
    controls = make_controls(text_layers=[text_layer(*clips)], **kwargs)
    timeline = controls.session.timeline
    timeline.lanes = {_LAYER: _lane(*spans), _OTHER: _lane()}
    timeline.bar_phase_moves = moves
    controls.session.song_markers.markers = [SongMarker(t) for t in markers]
    return controls


def _spans(controls, key=_LAYER):
    clips = strip_clips(controls.session, key, controls.duration_sec)
    return [(clip.start, clip.end) for clip in clips]


def _press(controls, *beats: int) -> str | None:
    for beat in beats:
        controls.timeline_phase.nudge(forward=beat > 0)
    return controls.notification_active().message


def _type(controls, value: int) -> None:
    entry = SPECS[RowKind.TIMELINE_BAR_PHASE].numeric
    entry.write(controls, RowDescriptor(RowKind.TIMELINE_BAR_PHASE), value)


def test_an_edge_off_the_grid_does_not_move_at_all() -> None:
    controls = _controls([(8.0, 13.37), (20.002, 30.0)])
    assert _press(controls, 1) == "Bar phase +1, moved 2 clip edges"
    assert _spans(controls) == [(9.0, 13.37), (20.002, 31.0)]


def test_off_grid_edges_move_too_when_asked_and_come_back() -> None:
    spans = [(8.0, 9.5), (13.25, 20.75)]
    controls = _controls(spans, spans, markers=(0.0, 13.25))
    controls.session.timeline.bar_phase_moves_off_grid = True
    message = _press(controls, 1)
    assert message == "Bar phase +1, moved 3 clip edges, 1 stayed on song markers"
    assert _spans(controls) == [(9.0, 10.5), (13.25, 21.75)]
    # The layers are still the ones bar phase moves chooses.
    assert _spans(controls, _TEXT) == spans
    _press(controls, -1)
    assert _spans(controls) == spans


def test_turning_off_grid_on_between_presses_carries_on_from_there() -> None:
    controls = _controls([(8.0, 13.5)])
    _press(controls, 1)
    controls.session.timeline.bar_phase_moves_off_grid = True
    _press(controls, 1)
    assert _spans(controls) == [(10.0, 14.5)]


def test_edges_before_the_first_beat_move() -> None:
    controls = _controls([(2.0, 3.0)])
    _press(controls, 1)
    assert _spans(controls) == [(3.0, 4.0)]


def test_bars_that_are_not_on_their_beats() -> None:
    bars = tuple(bar + 0.02 for bar in _BARS)
    controls = _controls([(8.02, 13.0)], bar_times=bars)
    _press(controls, 1)
    assert _spans(controls) == [(9.0, 14.0)]
    _press(controls, -1)
    assert _spans(controls) == [(8.02, 13.0)]


@pytest.mark.parametrize(
    ("moves", "moved"),
    [
        ("nothing", ()),
        ("visualizers", (_LAYER,)),
        ("all_layers", (_LAYER, _TEXT)),
    ],
)
def test_each_choice_of_layers(moves, moved) -> None:
    controls = _controls(_SPANS, _SPANS, moves=moves)
    message = _press(controls, 1)
    for key in (_LAYER, _TEXT):
        expected = [(9.0, 13.0), (13.0, 21.0)] if key in moved else _SPANS
        assert _spans(controls, key) == expected
    assert controls.session.timeline.bar_phase_offset == 1
    count = 3 * len(moved)
    assert message == "Bar phase +1" + (f", moved {count} clip edges" if count else "")


def test_an_edge_on_a_song_marker_stays_while_markers_carry_clips() -> None:
    controls = _controls(_SPANS, markers=(0.0, 12.0))
    message = _press(controls, 1)
    assert message == "Bar phase +1, moved 2 clip edges, 1 stayed on song markers"
    assert _spans(controls) == [(9.0, 12.0), (12.0, 21.0)]

    controls = _controls(_SPANS, markers=(0.0, 12.0))
    controls.session.timeline.markers_move_clips = False
    assert _press(controls, 1) == "Bar phase +1, moved 3 clip edges"
    assert _spans(controls) == [(9.0, 13.0), (13.0, 21.0)]


def test_an_edge_that_passes_a_song_marker_does_not_catch_on_it() -> None:
    controls = _controls([(8.0, 20.0)], markers=(0.0, 9.0))
    _press(controls, 1, 1)
    assert _spans(controls) == [(10.0, 22.0)]
    _press(controls, -1, -1)
    assert _spans(controls) == [(8.0, 20.0)]


def test_a_clip_at_the_start_of_the_song_keeps_its_start() -> None:
    controls = _controls([(0.0, 8.0)])
    _press(controls, 1)
    assert _spans(controls) == [(0.0, 9.0)]


def test_an_edge_with_no_room_stays_and_the_message_says_so() -> None:
    # The first clip would shrink to nothing against its end, off the grid.
    controls = _controls([(8.0, 9.01)], [(8.0, 9.01)], moves="all_layers")
    assert _press(controls, 1) == "Bar phase +1, 2 had no room to move"
    assert _spans(controls) == [(8.0, 9.01)]
    assert _spans(controls, _TEXT) == [(8.0, 9.01)]


@pytest.mark.parametrize("words", (False, True))
def test_typing_a_phase_gives_the_same_as_the_presses(words: bool) -> None:
    spans = [(1.0, 2.0), (8.0, 9.5), (10.0, 14.0), (14.0, 15.0), (118.0, 119.0)]
    setup = dict(markers=(0.0, 10.0, 16.0), moves="all_layers")
    args = ((), spans) if words else (spans, ())
    key = _TEXT if words else _LAYER
    typed, pressed = _controls(*args, **setup), _controls(*args, **setup)
    _type(typed, 3)
    _press(pressed, 1, 1, 1)
    assert typed.session.timeline.bar_phase_offset == 3
    assert _spans(typed, key) == _spans(pressed, key) != spans
    typed.undo()
    assert _spans(typed, key) == spans
    assert not typed.edit_history.can_undo


@pytest.mark.parametrize("first", (1, -1))
def test_there_and_back_returns_every_edge_and_the_selection(first: int) -> None:
    # Touching, close together, near the start, and beside a marker.
    spans = [(1.0, 2.0), (8.0, 12.0), (12.0, 13.0), (13.3, 15.0), (118.0, 119.0)]
    controls = _controls(spans, spans, markers=(0.0, 9.0), moves="all_layers")
    session = controls.session
    session.timeline.clip_selection = ClipSelection.only(_LAYER, 8.0)
    session.text.selected_text_clip = ("text_1", 8.0)
    _press(controls, first, first)
    moved = 8.0 + 2 * first
    assert session.timeline.clip_selection.sole_start(_LAYER) == moved
    assert session.text.selected_text_clip == ("text_1", moved)
    _press(controls, -first, -first)
    assert _spans(controls) == _spans(controls, _TEXT) == spans
    assert session.timeline.clip_selection.sole_start(_LAYER) == 8.0
    assert session.text.selected_text_clip == ("text_1", 8.0)
    assert session.timeline.bar_phase_offset == 0


def test_an_edit_between_presses_is_kept() -> None:
    controls = _controls([(8.0, 12.0)])
    _press(controls, 1)
    controls.session.timeline.lanes[_LAYER] = _lane((9.0, 13.0), (16.0, 20.0))
    _press(controls, 1)
    assert _spans(controls) == [(10.0, 14.0), (17.0, 21.0)]
    controls.undo()
    assert _spans(controls) == [(9.0, 13.0), (16.0, 20.0)]


def test_locked_layers_stay_and_the_timeline_lock_refuses() -> None:
    controls = _controls(_SPANS, _SPANS, moves="all_layers")
    controls.session.layers[_LAYER].locked = True
    _press(controls, 1)
    assert _spans(controls) == _SPANS
    assert _spans(controls, _TEXT) == [(9.0, 13.0), (13.0, 21.0)]
    controls.session.timeline.locked = True
    _press(controls, 1)
    _type(controls, 3)
    assert controls.session.timeline.bar_phase_offset == 1


@pytest.mark.parametrize("moves", ("nothing", "visualizers", "all_layers"))
def test_a_stems_row_moves_under_every_choice(moves: str) -> None:
    strip = FollowingStrip()
    signals = strip.session.signals
    phase = strip.controls.timeline_phase
    phase._beat_times = tuple(signals.beat_times) or tuple(
        i * BAR_SEC / 4 for i in range(32)
    )
    before = strip.spans()
    strip.session.timeline.bar_phase_moves = moves
    phase.nudge(forward=True)
    assert strip.session.layers[SLOT].follow_stem
    assert strip.spans() != before
