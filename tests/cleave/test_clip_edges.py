"""The rules for moving clip edges, over plain times."""

from __future__ import annotations

import random

import pytest

from cleave.clip_edges import closest_to_markers, move_edges, span_edges
from cleave.timeline import MIN_CLIP_SEC

_DURATION = 100.0


def _after(spans, moves):
    return [(moves.times[start], moves.times[end]) for start, end in spans]


def _move(spans, targets, **kwargs):
    moves = move_edges(spans, targets, _DURATION, **kwargs)
    return _after(spans, moves), moves.moved, moves.stayed


def test_the_ends_of_the_song_are_not_edges_and_a_shared_time_is_one() -> None:
    spans = [(0.0, 10.0), (10.0, 20.0), (30.0, _DURATION)]
    assert span_edges(spans, _DURATION) == (10.0, 20.0, 30.0)
    after, moved, stayed = _move(spans, {0.0: 1.0, _DURATION: 90.0, 10.0: 12.0})
    assert after == [(0.0, 12.0), (12.0, 20.0), (30.0, _DURATION)]
    assert (moved, stayed) == ((10.0,), ())


@pytest.mark.parametrize("stop_short", [False, True])
def test_neighbours_moving_the_same_way_do_not_block_each_other(stop_short) -> None:
    spans = [(10.0, 12.0), (12.0, 14.0), (14.5, 16.0)]
    targets = {t: t + 5.0 for t in span_edges(spans, _DURATION)}
    after, _, stayed = _move(spans, targets, stop_short=stop_short)
    assert after == [(15.0, 17.0), (17.0, 19.0), (19.5, 21.0)]
    assert stayed == ()


def test_a_gap_can_close() -> None:
    after, moved, stayed = _move([(10.0, 14.0), (15.0, 20.0)], {14.0: 16.0, 15.0: 16.0})
    assert after == [(10.0, 16.0), (16.0, 20.0)]
    assert (moved, stayed) == ((14.0, 15.0), ())


def test_ends_a_rounding_error_apart_touch_exactly() -> None:
    after, _, stayed = _move([(10.0, 14.0), (15.0, 20.0)], {14.0: 15.0 + 1e-9})
    assert after == [(10.0, 15.0), (15.0, 20.0)]
    assert stayed == ()


@pytest.mark.parametrize(
    ("targets", "expected", "stayed"),
    [
        # The end moved furthest, then the start did, then both the same.
        ({10.2: 10.0, 11.0: 10.0}, (10.0, 11.0), (11.0,)),
        ({10.2: 12.0, 11.0: 12.0}, (10.2, 12.0), (10.2,)),
        ({10.2: 10.6, 11.0: 10.6}, (10.6, 11.0), (11.0,)),
    ],
)
def test_a_clip_that_would_vanish_keeps_an_edge(targets, expected, stayed) -> None:
    after, _, stay = _move([(10.2, 11.0)], targets)
    assert (after, stay) == ([expected], stayed)


def test_an_edge_put_back_can_put_back_the_one_that_followed_it() -> None:
    # The middle clip cannot reach 30, so the first one's end cannot pass it.
    spans = [(10.0, 14.0), (15.0, 20.0)]
    after, _, stayed = _move(spans, {14.0: 17.0, 15.0: 30.0})
    assert after == spans
    assert stayed == (14.0, 15.0)


def test_an_edge_cannot_leave_the_song() -> None:
    spans = [(10.0, 20.0)]
    targets = {10.0: -5.0, 20.0: _DURATION + 5.0}
    assert _move(spans, targets) == (spans, (), (10.0, 20.0))
    after, moved, stayed = _move(spans, targets, stop_short=True)
    assert after == [(0.0, _DURATION)]
    assert (moved, stayed) == ((10.0, 20.0), ())


def test_stopping_short_goes_as_far_as_there_is_room() -> None:
    after, moved, stayed = _move(
        [(10.0, 20.0), (25.0, 40.0)], {20.0: 30.0, 25.0: 50.0}, stop_short=True
    )
    assert after == [(10.0, 30.0), (40.0 - MIN_CLIP_SEC, 40.0)]
    assert (moved, stayed) == ((20.0, 25.0), ())
    # One already against its neighbour does not move at all.
    spans = [(10.0, 20.0), (20.0, 20.0 + MIN_CLIP_SEC)]
    assert _move(spans, {20.0: 25.0}, stop_short=True) == (spans, (), (20.0,))


@pytest.mark.parametrize("stop_short", [False, True])
def test_a_clip_already_too_short_keeps_its_length(stop_short) -> None:
    spans = [(10.0, 10.05)]
    after, _, stayed = _move(
        spans, {10.0: 33.3, 10.05: 33.35}, stop_short=stop_short
    )
    assert stayed == ()
    assert after[0] == pytest.approx((33.3, 33.35))
    shrunk, _, stayed = _move(spans, {10.0: 10.03}, stop_short=stop_short)
    assert (shrunk, stayed) == (spans, (10.0,))


@pytest.mark.parametrize("stop_short", [False, True])
def test_any_move_keeps_every_clip_in_order_and_long_enough(stop_short) -> None:
    rng = random.Random(5)
    for _ in range(500):
        times = sorted(rng.uniform(0.0, _DURATION) for _ in range(12))
        spans = [
            (times[i], times[i + 1]) for i in range(11) if rng.random() < 0.7
        ]
        targets = {
            t: float(round(t + rng.uniform(-15.0, 15.0)))
            for t in span_edges(spans, _DURATION)
            if rng.random() < 0.8
        }
        after, moved, stayed = _move(spans, targets, stop_short=stop_short)
        for (start, end), (old_start, old_end) in zip(after, spans):
            least = min(MIN_CLIP_SEC, old_end - old_start)
            assert end - start >= least - 1e-6
        for before, following in zip(after, after[1:]):
            assert before[1] <= following[0]
        assert after == spans or moved
        assert not set(moved) & set(stayed)
        assert all(0.0 <= t <= _DURATION for span in after for t in span)


def test_spans_that_overlap_by_a_rounding_error_still_finish() -> None:
    spans = [(10.0, 20.0 + 1e-15 * 8), (20.0, 30.0)]
    assert spans[0][1] > spans[1][0]
    after, moved, stayed = _move(spans, {10.0: 12.0})
    assert after == [(12.0, spans[0][1]), spans[1]]
    assert (moved, stayed) == ((10.0,), ())


def _closest(rows, markers, proximity=5.0, **kwargs):
    if isinstance(rows, list):
        rows = {"a": rows}
    return closest_to_markers(
        rows, markers, _DURATION, proximity=proximity, **kwargs
    )


@pytest.mark.parametrize(
    ("spans", "markers", "expected"),
    [
        # Too far away, and exactly far enough.
        ([(20.0, 40.0)], (10.0,), {}),
        ([(20.0, 40.0)], (15.0,), {20.0: 15.0}),
        # The closest edge goes, or the earlier of two as close.
        ([(3.0, 8.0)], (5.0,), {3.0: 5.0}),
        ([(4.0, 6.0)], (5.0,), {4.0: 5.0}),
        # An edge goes to one marker, and the next marker takes the next edge.
        ([(5.0, 12.0)], (5.5, 6.0), {5.0: 5.5}),
        ([(5.0, 11.0)], (5.5, 10.0), {5.0: 5.5, 11.0: 10.0}),
        # The marker at 0:00 has the clip that opens the song.
        ([(0.0, 4.0)], (0.0,), {}),
        # An edge on one marker is not pulled onto another.
        ([(4.0, 40.0)], (1.0, 4.0), {}),
        # The ends of the song never move, even for a marker close by.
        ([(0.0, _DURATION)], (2.0, 98.0), {}),
        ([], (5.0,), {}),
        ([(4.0, 6.0)], (), {}),
    ],
)
def test_which_edges_go_to_the_markers(spans, markers, expected) -> None:
    assert _closest(spans, markers) == {"a": expected}


def test_closest_on_each_row_or_of_them_all() -> None:
    rows = {"a": [(4.5, 40.0)], "b": [(4.8, 50.0)]}
    assert _closest(rows, (5.0,)) == {"a": {4.5: 5.0}, "b": {4.8: 5.0}}
    assert _closest(rows, (5.0,), of_all=True) == {"a": {}, "b": {4.8: 5.0}}
    # As close: the earlier time, then the earlier row.
    rows = {"a": [(6.0, 40.0)], "b": [(4.0, 50.0)]}
    assert _closest(rows, (5.0,), of_all=True) == {"a": {}, "b": {4.0: 5.0}}
    rows = {"b": [(4.0, 40.0)], "a": [(4.0, 50.0)]}
    assert _closest(rows, (5.0,), of_all=True) == {"b": {4.0: 5.0}, "a": {}}
    # One on the marker already is the closest of all.
    rows = {"a": [(5.0, 40.0)], "b": [(4.8, 50.0)]}
    assert _closest(rows, (5.0,), of_all=True) == {"a": {}, "b": {}}
