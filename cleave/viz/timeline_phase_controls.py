"""The bar phase: which beat the bars start on, and the clip edges that move with it."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from cleave.config_schema.timeline import TIMELINE_BAR_PHASE_BEATS
from cleave.timeline import matches_song_marker, shift_times_on_grid
from cleave.viz.edge_moves import (
    RowClips,
    edge_count_text,
    move_row_edges,
    own_row_clips,
    plan_row_moves,
    restore_row_clips,
    row_edges,
)
from cleave.viz.edit_history import EditHistory
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import strip_row_keys
from cleave.viz.take_waits import waits_for_take

# The new time of every start and end on each row, by its old one.
_RowTimes = Mapping[str, Mapping[float, float]]


@dataclass(frozen=True)
class _State:
    """What decides where the edges go. ``held`` are the song markers that keep
    the edges on them. ``rows`` has only the rows the bar phase moves."""

    phase: int
    off_grid: bool
    held: tuple[float, ...]
    rows: dict[str, RowClips]


@dataclass(frozen=True)
class _Run:
    """Changes to the bar phase with nothing else changed between them."""

    start: _State
    beats: int = 0
    times: _RowTimes = field(default_factory=dict)
    end: _State | None = None


class TimelinePhaseController:
    """Moves the bars by whole beats, and the clip edges on the grid with them.

    ``bar_phase_moves`` chooses the layers. An edge off the grid stays where it
    is, unless ``bar_phase_moves_off_grid`` is on. One on a song marker stays
    while markers carry their clips. Rows
    that follow their stems move by themselves, and a locked layer's own clips
    stay put.

    Each change is worked out from the clips as the run of changes found them.
    An edge that passes a song marker, or has no room part of the way, then ends
    up where one change of the same size puts it, and going back returns it.
    """

    def __init__(
        self,
        session: TuningSession,
        beat_times: Sequence[float],
        bar_times: Sequence[float] = (),
        *,
        duration_sec: float,
        on_notification: Callable[[str], None] | None = None,
        history: EditHistory | None = None,
    ) -> None:
        self.session = session
        self._beat_times = tuple(beat_times)
        self._bar_times = tuple(bar_times)
        self._duration_sec = duration_sec
        self._on_notification = on_notification
        self._history = history if history is not None else EditHistory(session)
        self._run: _Run | None = None

    def nudge(self, *, forward: bool) -> None:
        self.shift(1 if forward else -1)

    def shift(self, beats: int) -> None:
        """Move the bars *beats* beats later, or earlier when it is negative."""
        tl = self.session.timeline
        if tl.locked or not beats:
            return
        if waits_for_take(self.session, "change the bar phase", self._notify):
            return
        if not self._beat_times:
            self._notify("No beats available; re-run separate")
            return
        now = self._state()
        run = self._run if self._run is not None and self._run.end == now else _Run(now)
        total = run.beats + beats
        on_markers = 0
        with self._history.recording("Bar phase", merge_key="bar_phase") as edit:
            self._back_to_start(run)
            targets: dict[str, dict[float, float]] = {}
            for key in run.start.rows:
                shifted = shift_times_on_grid(
                    row_edges(self.session, key, self._duration_sec),
                    self._beat_times,
                    self._bar_times,
                    run.start.phase,
                    total,
                    off_grid=run.start.off_grid,
                )
                held = [t for t in shifted if matches_song_marker(t, run.start.held)]
                on_markers += len(held)
                targets[key] = {t: to for t, to in shifted.items() if t not in held}
            plans = {
                key: plan_row_moves(self.session, key, moves, self._duration_sec)
                for key, moves in targets.items()
            }
            move_row_edges(self.session, targets, self._duration_sec)
            tl.bar_phase_offset = (
                tl.bar_phase_offset + beats
            ) % TIMELINE_BAR_PHASE_BEATS
        if edit.refused is not None:
            return
        moved = sum(
            plan.times[t] != run.times.get(key, {}).get(t, t)
            for key, plan in plans.items()
            for t in targets[key]
        )
        no_room = sum(len(plan.stayed) for plan in plans.values())
        self._run = _Run(
            run.start,
            total,
            {key: plan.times for key, plan in plans.items()},
            self._state(),
        )
        self._notify(_message(tl.bar_phase_offset, moved, on_markers, no_room))

    def _state(self) -> _State:
        session, tl = self.session, self.session.timeline
        keys = {
            "nothing": (),
            "visualizers": tuple(session.layer_z_order),
            "all_layers": strip_row_keys(session),
        }[tl.bar_phase_moves]
        return _State(
            tl.bar_phase_offset,
            tl.bar_phase_moves_off_grid,
            tuple(session.song_markers.times) if tl.markers_move_clips else (),
            own_row_clips(session, keys),
        )

    def _back_to_start(self, run: _Run) -> None:
        """Put the clips back as the run found them."""
        for key, times in run.times.items():
            # Where an end and the next start met, the later of the two wins,
            # and that is the start.
            starts = {now: was for was, now in times.items()}
            restore_row_clips(self.session, key, run.start.rows[key], starts)

    def _notify(self, message: str) -> None:
        if self._on_notification is not None:
            self._on_notification(message)


def _message(phase: int, moved: int, on_markers: int, no_room: int) -> str:
    parts = [f"Bar phase +{phase}"]
    if moved:
        parts.append(f"moved {edge_count_text(moved)}")
    if on_markers:
        parts.append(f"{on_markers} stayed on song markers")
    if no_room:
        parts.append(f"{no_room} had no room to move")
    return ", ".join(parts)
