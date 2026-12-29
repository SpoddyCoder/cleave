"""Moving clip edges, on a row of any type.

A row is spans in time order that may touch but not overlap. An edge is a time
where a span starts or ends, and a time two touching spans share is one edge.
The start of the song, and the end of a span that runs to the end of the song,
are not edges and never move.

Nothing here knows what a clip holds. ``cleave.viz.edge_moves`` reads the rows
and writes them back.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from cleave.timeline import MIN_CLIP_SEC

Span = tuple[float, float]

# Times closer than this are the same time.
_TOUCH_SEC = 1e-6
# Distances closer than this are the same distance.
_SAME_DISTANCE_SEC = 1e-9


@dataclass(frozen=True)
class EdgeMoves:
    """Where a row's edges went.

    ``times`` has the new time of every start and end on the row, by its old
    one, whether or not it moved. ``moved`` and ``stayed`` name edges by their
    old times. ``stayed`` holds the ones that were to move and had no room.
    """

    times: dict[float, float]
    moved: tuple[float, ...]
    stayed: tuple[float, ...]


def span_edges(spans: Sequence[Span], duration_sec: float) -> tuple[float, ...]:
    """The times of the row's edges, in order."""
    return tuple(
        t for t in sorted({t for span in spans for t in span}) if 0.0 < t < duration_sec
    )


def move_edges(
    spans: Sequence[Span],
    targets: Mapping[float, float],
    duration_sec: float,
    *,
    stop_short: bool = False,
) -> EdgeMoves:
    """Move the edges *targets* names to their new times, all at once.

    No span is removed, crosses another, or ends up shorter than
    ``MIN_CLIP_SEC``, though one that was shorter already may keep its length.
    Two spans may close the gap between them and touch.

    An edge without room for its move stays where it was. With *stop_short* it
    goes as far along as it can instead.
    """
    old = sorted({t for span in spans for t in span})
    lengths = {start: end - start for start, end in spans}
    # The least time from each of ``old`` to the next: a span's, or a gap's.
    room = [min(MIN_CLIP_SEC, lengths.get(t, 0.0)) for t in old[:-1]]
    movable = set(span_edges(spans, duration_sec))
    wanted = [targets.get(t, t) if t in movable else t for t in old]
    if stop_short:
        new = _as_far_as_possible(old, wanted, room, duration_sec)
    else:
        new = _all_or_nothing(old, wanted, room, duration_sec)
    _close_tiny_gaps(old, new, room)
    return EdgeMoves(
        times=dict(zip(old, new)),
        moved=tuple(t for t, now in zip(old, new) if now != t),
        stayed=tuple(
            t for t, want, now in zip(old, wanted, new) if want != t and now == t
        ),
    )


def _all_or_nothing(
    old: Sequence[float],
    wanted: Sequence[float],
    room: Sequence[float],
    duration_sec: float,
) -> list[float]:
    """Give every edge its new time, then put back the ones without room.

    Of two edges too close together, the one that moved furthest goes back, or
    the later one if they moved the same. This ends, since each step puts back
    an edge that had moved, and the row as it was is allowed.
    """
    new = [
        want if 0.0 <= want <= duration_sec else t for t, want in zip(old, wanted)
    ]
    index = 0
    while index < len(room):
        if _has_room(new[index], new[index + 1], room[index]):
            index += 1
            continue
        earlier = abs(new[index] - old[index])
        later = abs(new[index + 1] - old[index + 1])
        back = (
            index + 1
            if later > 0.0 and later >= earlier - _SAME_DISTANCE_SEC
            else index
        )
        new[back] = old[back]
        # Only the edge before it can now be in the way of one already checked.
        index = max(0, back - 1)
    return new


def _has_room(earlier: float, later: float, room: float) -> bool:
    if room == 0.0:
        return later - earlier > -_TOUCH_SEC
    # Adding the same time to both ends can change a length by a rounding error.
    return later - earlier >= room * (1.0 - 1e-6)


def _as_far_as_possible(
    old: Sequence[float],
    wanted: Sequence[float],
    room: Sequence[float],
    duration_sec: float,
) -> list[float]:
    """Move each edge until it meets the next one.

    The edges in front go first, so that those behind have the room they leave.
    """
    new = list(old)
    later = [i for i, t in enumerate(old) if wanted[i] > t]
    earlier = [i for i, t in enumerate(old) if wanted[i] < t]
    for i in (*reversed(later), *earlier):
        low = new[i - 1] + room[i - 1] if i > 0 else 0.0
        high = new[i + 1] - room[i] if i < len(room) else duration_sec
        new[i] = max(min(low, old[i]), min(max(high, old[i]), wanted[i]))
    return new


def _close_tiny_gaps(
    old: Sequence[float], new: list[float], room: Sequence[float]
) -> None:
    """Make spans that a move brought together touch exactly."""
    for i, least in enumerate(room):
        if least > 0.0 or abs(new[i + 1] - new[i]) >= _TOUCH_SEC:
            continue
        if new[i] != old[i]:
            new[i] = new[i + 1]
        elif new[i + 1] != old[i + 1]:
            new[i + 1] = new[i]
