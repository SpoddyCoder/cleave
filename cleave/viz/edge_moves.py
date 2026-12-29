"""Clip edges on strip rows, moved together by the tools that change time.

Rows are named by key (``strip_rows``), and every type of layer works the same.
A tool chooses which edges move and where to. The rules for room are in
``cleave.clip_edges``. This reads the rows, leaves out locked ones, writes the
clips back, and keeps the same clips selected.

The caller records the edit. A row that follows its stem has no clips of its
own to write, so one the edit should change is taken over first
(``EditHistory.take_over_rows``), and any other is left alone.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace

from cleave.clip_edges import EdgeMoves, Span, move_edges, span_edges
from cleave.timeline import matches_song_marker, retime_lane
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import row_locked
from cleave.viz.text_items import find_text_layer, swap_text_layer, text_layer_id_of
from cleave.viz.timeline_clip_edits import follows_stem, strip_clips

# The new time of each edge that moves, by its old one, on each row.
RowTargets = Mapping[str, Mapping[float, float]]


@dataclass(frozen=True)
class EdgeCount:
    """How many edges moved, and how many stayed for want of room."""

    moved: int = 0
    stayed: int = 0


def edge_count_text(count: int) -> str:
    return f"{count} clip edge{'' if count == 1 else 's'}"


def row_edges(
    session: TuningSession, key: str, duration_sec: float
) -> tuple[float, ...]:
    """The times of the edges on the row *key*, whoever placed its clips."""
    return span_edges(row_spans(session, key, duration_sec), duration_sec)


def edges_at(
    session: TuningSession, keys: Iterable[str], t_sec: float, duration_sec: float
) -> dict[str, tuple[float, ...]]:
    """The edges on *t_sec*, for each of the rows *keys* that has one and can
    be changed: not locked, and with its own clips."""
    found: dict[str, tuple[float, ...]] = {}
    for key in keys:
        if not _writable(session, key):
            continue
        edges = tuple(
            edge
            for edge in row_edges(session, key, duration_sec)
            if matches_song_marker(edge, (t_sec,))
        )
        if edges:
            found[key] = edges
    return found


def plan_row_moves(
    session: TuningSession,
    key: str,
    targets: Mapping[float, float],
    duration_sec: float,
    *,
    stop_short: bool = False,
) -> EdgeMoves:
    """What moving the edges *targets* names would do to the row *key*."""
    return move_edges(
        row_spans(session, key, duration_sec),
        targets,
        duration_sec,
        stop_short=stop_short,
    )


def count_row_moves(
    session: TuningSession, rows: RowTargets, duration_sec: float
) -> EdgeCount:
    """What ``move_row_edges`` would answer for *rows*, changing nothing."""
    plans = [plan for _, plan in _plans(session, rows, duration_sec)]
    return EdgeCount(
        sum(len(plan.moved) for plan in plans),
        sum(len(plan.stayed) for plan in plans),
    )


def move_row_edges(
    session: TuningSession,
    rows: RowTargets,
    duration_sec: float,
    *,
    stop_short: bool = False,
) -> EdgeCount:
    """Move the edges *rows* names, all of a row's at once.

    An edge without room stays, or with *stop_short* goes as far as it can.
    """
    moved = stayed = 0
    for key, plan in _plans(session, rows, duration_sec, stop_short=stop_short):
        moved += len(plan.moved)
        stayed += len(plan.stayed)
        if plan.moved:
            _write(session, key, plan.times, duration_sec)
    return EdgeCount(moved, stayed)


def _plans(
    session: TuningSession,
    rows: RowTargets,
    duration_sec: float,
    *,
    stop_short: bool = False,
) -> Iterator[tuple[str, EdgeMoves]]:
    """The move on each of *rows* that can be changed."""
    for key, targets in rows.items():
        if _writable(session, key):
            yield key, plan_row_moves(
                session, key, targets, duration_sec, stop_short=stop_short
            )


def row_spans(session: TuningSession, key: str, duration_sec: float) -> list[Span]:
    """When each clip on the row *key* starts and ends, whoever placed them."""
    return [(clip.start, clip.end) for clip in strip_clips(session, key, duration_sec)]


def _writable(session: TuningSession, key: str) -> bool:
    return not row_locked(session, key) and not follows_stem(session, key)


def _write(
    session: TuningSession,
    key: str,
    times: Mapping[float, float],
    duration_sec: float,
) -> None:
    timeline = session.timeline
    layer_id = text_layer_id_of(key)
    if layer_id is None:
        timeline.lanes[key] = retime_lane(
            timeline.lanes[key], times, duration_sec=duration_sec
        )
    else:
        texts = session.text
        layer = find_text_layer(texts, layer_id)
        if layer is None:
            return
        clips = tuple(
            replace(clip, start=times[clip.start], end=times[clip.end])
            for clip in layer.clips
        )
        swap_text_layer(texts, replace(layer, clips=clips))
        selected = texts.selected_text_clip
        if selected is not None and selected[0] == layer_id:
            texts.selected_text_clip = (
                layer_id,
                times.get(selected[1], selected[1]),
            )
    timeline.clip_selection = timeline.clip_selection.remapped(key, times)
