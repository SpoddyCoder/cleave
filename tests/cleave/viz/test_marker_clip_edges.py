"""Clip edges that move with a song marker, dragged or retimed."""

from __future__ import annotations

import pytest

from cleave.song_markers import SongMarker
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.edit_history import EditHistory
from cleave.viz.modal import ModalHost
from cleave.viz.song_marker_controls import SongMarkerController
from cleave.viz.timeline_clip_edits import row_clips
from tests.support.timeline import make_lane, make_timeline_controls
from tests.support.viz import stub_playback_state

_DURATION = 120.0


def _setup(**lanes):
    """Markers at 0:00, 0:30, and 1:30 over *lanes*, with snap off."""
    _, session, *_ = make_timeline_controls(
        slots=("layer_1", "layer_2", "layer_3"), lanes=lanes
    )
    session.timeline.placement_snap = "off"
    session.song_markers.markers = [SongMarker(t) for t in (0.0, 30.0, 90.0)]
    notes: list[str] = []
    history = EditHistory(session)
    markers = SongMarkerController(
        session,
        ModalHost(),
        (),
        (),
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
