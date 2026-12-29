"""Clip edges that move with a song marker, dragged, retimed, or snapped."""

from __future__ import annotations

from dataclasses import replace

import pytest

from cleave.song_markers import SongMarker
from cleave.text_layers import TextClip
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.edit_history import EditHistory
from cleave.viz.modal import ModalHost
from cleave.viz.song_marker_controls import SongMarkerController
from cleave.viz.text_items import text_layer_key
from cleave.viz.timeline_clip_edits import row_clips, strip_clips
from tests.support.text_cards import text_layer
from tests.support.timeline import make_lane, make_timeline_controls
from tests.support.viz import stub_playback_state

_DURATION = 120.0


def _setup(*, following=(), beats=(), bars=(), **lanes):
    """Markers at 0:00, 0:30, and 1:30 over *lanes*, with snap off."""
    _, session, *_ = make_timeline_controls(
        slots=("layer_1", "layer_2", "layer_3"), lanes=lanes, following=following
    )
    session.timeline.placement_snap = "off"
    session.song_markers.markers = [SongMarker(t) for t in (0.0, 30.0, 90.0)]
    notes: list[str] = []
    history = EditHistory(session)
    markers = SongMarkerController(
        session,
        ModalHost(),
        beats,
        bars,
        stub_playback_state(),
        _DURATION,
        history=history,
        on_notification=notes.append,
    )
    return markers, session, history, notes


def _spans(session, slot: str) -> list[tuple[float, float]]:
    return [(c.start, c.end) for c in row_clips(session, slot, _DURATION)]


def _drag(markers: SongMarkerController, *times: float) -> None:
    assert markers.begin_drag(1, 30.0)
    for t in times:
        markers.update_drag(t)


_LANES = {
    # Starts on the marker; two clips meet on it; ends on it.
    "layer_1": make_lane(0, (30.0, 1), (50.0, 0)),
    "layer_2": make_lane(0, (10.0, 1), (30.0, 0.5), (60.0, 0)),
    "layer_3": make_lane(0, (10.0, 1), (30.0, 0)),
}


def _all(session):
    return [_spans(session, slot) for slot in _LANES]


_BEFORE = [[(30.0, 50.0)], [(10.0, 30.0), (30.0, 60.0)], [(10.0, 30.0)]]
_AFTER = [[(35.0, 50.0)], [(10.0, 35.0), (35.0, 60.0)], [(10.0, 35.0)]]


@pytest.mark.parametrize("typed", [False, True])
def test_edges_on_the_marker_move_with_it_as_one_step(typed: bool) -> None:
    markers, session, history, notes = _setup(**_LANES)
    session.timeline.clip_selection = ClipSelection.only("layer_1", 30.0)
    if typed:
        markers.set_time(1, 35.0)
    else:
        _drag(markers, 25.0, 45.0, 35.0)
        markers.end_drag()
    assert session.song_markers.times == [0.0, 35.0, 90.0]
    assert _all(session) == _AFTER
    assert session.timeline.clip_selection.sole_start("layer_1") == 35.0
    assert notes == ["Song marker moved 00:30.00 -> 00:35.00, with 3 clip edges"]
    assert history.undo() == "Move song marker"
    assert session.song_markers.times == [0.0, 30.0, 90.0]
    assert _all(session) == _BEFORE
    assert session.timeline.clip_selection.sole_start("layer_1") == 30.0
    assert history.can_undo is False
    history.redo()
    assert _all(session) == _AFTER


def test_with_the_setting_off_only_the_marker_moves() -> None:
    markers, session, _, notes = _setup(**_LANES)
    session.timeline.markers_move_clips = False
    _drag(markers, 35.0)
    markers.end_drag()
    markers.set_time(1, 40.0)
    assert session.song_markers.times == [0.0, 40.0, 90.0]
    assert _all(session) == _BEFORE
    assert notes == ["Song marker moved 00:30.00 -> 00:35.00"]


def test_cancelling_the_drag_puts_the_clips_back() -> None:
    markers, session, history, _ = _setup(**_LANES)
    _drag(markers, 35.0)
    assert _all(session) == _AFTER
    markers.cancel_drag()
    assert _all(session) == _BEFORE
    assert history.can_undo is False


def test_a_drag_back_to_the_start_changes_nothing() -> None:
    markers, session, history, notes = _setup(**_LANES)
    _drag(markers, 35.0, 30.0)
    markers.end_drag()
    assert _all(session) == _BEFORE
    assert (history.can_undo, notes) == (False, [])


def test_an_edge_near_the_marker_stays_put() -> None:
    markers, session, _, _ = _setup(layer_1=make_lane(0, (30.5, 1), (50.0, 0)))
    _drag(markers, 35.0)
    markers.end_drag()
    assert _spans(session, "layer_1") == [(30.5, 50.0)]


def test_an_edge_stops_at_its_neighbours_while_the_marker_goes_on() -> None:
    markers, session, _, _ = _setup(
        # The end meets the next clip at 40; the start keeps its clip open.
        layer_1=make_lane(0, (10.0, 1), (30.0, 0), (40.0, 0.5), (60.0, 0)),
        layer_2=make_lane(0, (30.0, 1), (50.0, 0)),
    )
    _drag(markers, 70.0)
    assert session.song_markers.times == [0.0, 70.0, 90.0]
    assert _spans(session, "layer_1") == [(10.0, 40.0), (40.0, 60.0)]
    ((start, end),) = _spans(session, "layer_2")
    assert 49.0 < start < end == 50.0
    # Coming back, both edges are free again.
    markers.update_drag(35.0)
    markers.end_drag()
    assert _spans(session, "layer_1") == [(10.0, 35.0), (40.0, 60.0)]
    assert _spans(session, "layer_2") == [(35.0, 50.0)]


def test_retiming_during_a_take_leaves_the_clips() -> None:
    markers, session, history, _ = _setup(**_LANES)
    history.begin("Record take")
    session.timeline.recording = True
    markers.set_time(1, 35.0)
    assert session.song_markers.times == [0.0, 35.0, 90.0]
    assert _all(session) == _BEFORE


_TEXT = text_layer_key("text_1")
_CARD = text_layer_key("card_1")


def _setup_text(**kwargs):
    """The same clip on a visualizer, a text, and a card, starting on 0:30."""
    setup = _setup(layer_1=make_lane(0, (30.0, 1), (50.0, 0)), **kwargs)
    setup[1].text.text_layers = [
        text_layer(TextClip(30.0, 50.0, "words")),
        text_layer(TextClip(30.0, 50.0, "names", "Title"), layer_id="card_1", title=True),
    ]
    return setup


def _starts(session) -> list[float]:
    """Where the clip starts on the visualizer, the text, and the card."""
    return [
        strip_clips(session, key, _DURATION)[0].start
        for key in ("layer_1", _TEXT, _CARD)
    ]


def _move(markers: SongMarkerController, way: str) -> None:
    """Move the marker at 0:30 to 0:32."""
    if way == "drag":
        _drag(markers, 40.0, 32.0)
        markers.end_drag()
    elif way == "type":
        markers.set_time(1, 32.0)
    else:
        markers._snap("bars")


_GRID = {
    "beats": tuple(float(t) for t in range(0, 121, 2)),
    "bars": tuple(float(t) for t in range(0, 121, 8)),
}
_WAYS = pytest.mark.parametrize("way", ["drag", "type", "snap"])


@_WAYS
def test_a_marker_carries_every_type_of_layer(way: str) -> None:
    markers, session, history, notes = _setup_text(**_GRID)
    words = [layer.clips[0] for layer in session.text.text_layers]
    session.timeline.clip_selection = ClipSelection.only(_TEXT, 30.0)
    session.text.selected_text_clip = ("text_1", 30.0)
    _move(markers, way)
    assert session.song_markers.times[1] == 32.0
    assert _starts(session) == [32.0] * 3
    assert [layer.clips[0] for layer in session.text.text_layers] == [
        replace(clip, start=32.0) for clip in words
    ]
    assert session.timeline.clip_selection.sole_start(_TEXT) == 32.0
    assert session.text.selected_text_clip == ("text_1", 32.0)
    assert notes[-1].endswith(", with 3 clip edges")
    history.undo()
    assert session.song_markers.times == [0.0, 30.0, 90.0]
    assert _starts(session) == [30.0] * 3
    assert session.text.selected_text_clip == ("text_1", 30.0)
    assert history.can_undo is False
    history.redo()
    assert _starts(session) == [32.0] * 3


@_WAYS
def test_the_setting_off_leaves_every_clip(way: str) -> None:
    markers, session, _, notes = _setup_text(**_GRID)
    session.timeline.markers_move_clips = False
    _move(markers, way)
    assert session.song_markers.times[1] == 32.0
    assert _starts(session) == [30.0] * 3
    assert not any("clip edge" in note for note in notes)


@_WAYS
def test_a_locked_card_stays(way: str) -> None:
    markers, session, _, notes = _setup_text(**_GRID)
    texts = session.text.text_layers
    texts[1] = replace(texts[1], locked=True)
    _move(markers, way)
    assert _starts(session) == [32.0, 32.0, 30.0]
    assert notes[-1].endswith(", with 2 clip edges")


@_WAYS
def test_a_row_that_follows_its_stem_is_not_taken_over(way: str) -> None:
    markers, session, _, _ = _setup_text(following=("layer_2",), **_GRID)
    _move(markers, way)
    assert _starts(session) == [32.0] * 3
    assert session.layers["layer_2"].follow_stem
    assert "layer_2" not in session.timeline.lanes


def test_cancelling_the_drag_puts_text_back() -> None:
    markers, session, history, _ = _setup_text()
    before = list(session.text.text_layers)
    session.timeline.clip_selection = ClipSelection.only(_CARD, 30.0)
    session.text.selected_text_clip = ("card_1", 30.0)
    _drag(markers, 60.0, 35.0)
    assert _starts(session) == [35.0] * 3
    assert session.text.selected_text_clip == ("card_1", 35.0)
    markers.cancel_drag()
    assert session.text.text_layers == before
    assert _starts(session) == [30.0] * 3
    assert session.text.selected_text_clip == ("card_1", 30.0)
    assert session.timeline.clip_selection.sole_start(_CARD) == 30.0
    assert history.can_undo is False


def test_the_timeline_lock_and_a_take_leave_text() -> None:
    markers, session, history, _ = _setup_text(**_GRID)
    session.timeline.locked = True
    assert not markers.begin_drag(1, 30.0)
    markers.prompt_snap()
    assert not markers._modal.active
    session.timeline.locked = False
    history.begin("Record take")
    session.timeline.recording = True
    assert not markers.begin_drag(1, 30.0)
    markers.prompt_snap()
    assert not markers._modal.active
    markers.set_time(1, 35.0)
    assert _starts(session) == [30.0] * 3


def test_markers_that_merge_keep_the_clip_between_them() -> None:
    """The dialog counts what then happens, on each type of row."""
    markers, session, history, notes = _setup_text(**_GRID)
    session.song_markers.markers = [SongMarker(t) for t in (0.0, 31.0, 33.5)]
    session.timeline.lanes["layer_1"] = make_lane(0, (31.0, 1), (33.5, 0))
    texts = session.text.text_layers
    for index, layer in enumerate(texts):
        clip = replace(layer.clips[0], start=31.0, end=33.5)
        texts[index] = replace(layer, clips=(clip,))
    words = [(layer.clips[0].text, layer.clips[0].title) for layer in texts]
    markers.prompt_snap()
    assert markers._modal.view_state().form_info == (
        "Moves 2 of 3 song markers, merges 1\n"
        "Moves 3 clip edges with them\n"
        "No room to move 3 clip edges"
    )
    markers._modal.activate_option(0)
    assert session.song_markers.times == [0.0, 32.0]
    for key in ("layer_1", _TEXT, _CARD):
        clips = strip_clips(session, key, _DURATION)
        assert [(clip.start, clip.end) for clip in clips] == [(32.0, 33.5)]
    texts = session.text.text_layers
    assert [(layer.clips[0].text, layer.clips[0].title) for layer in texts] == words
    assert notes == ["Snapped 2 song markers to bars, with 3 clip edges"]
    history.undo()
    assert session.song_markers.times == [0.0, 31.0, 33.5]
    assert _starts(session) == [31.0] * 3
