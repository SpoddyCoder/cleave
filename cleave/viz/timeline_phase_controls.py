"""Timeline bar-phase Left/Right nudge (±1 beat, sticky session offset)."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from cleave.config_schema.timeline import TIMELINE_BAR_PHASE_BEATS
from cleave.timeline import shift_lane_cues_by_beats
from cleave.viz.edit_history import EditHistory
from cleave.viz.session import TuningSession
from cleave.viz.take_waits import waits_for_take


class TimelinePhaseController:
    """Nudge the session phase offset by ±1 beat, and the rows' own clips with it.

    Rows that follow their stems move by themselves, and a locked layer's own
    clips stay put.
    """

    def __init__(
        self,
        session: TuningSession,
        beat_times: Sequence[float],
        *,
        on_notification: Callable[[str], None] | None = None,
        history: EditHistory | None = None,
    ) -> None:
        self.session = session
        self._beat_times = tuple(beat_times)
        self._on_notification = on_notification
        self._history = history if history is not None else EditHistory(session)

    def nudge(self, *, forward: bool) -> None:
        tl = self.session.timeline
        if tl.locked:
            return
        if waits_for_take(self.session, "change the bar phase", self._notify):
            return
        if not self._beat_times:
            self._notify("No beats available; re-run separate")
            return
        delta = 1 if forward else -1
        with self._history.recording("Bar phase", merge_key="bar_phase") as edit:
            for slot in list(tl.lanes):
                if self.session.layers[slot].locked:
                    continue
                tl.lanes[slot] = shift_lane_cues_by_beats(
                    tl.lanes[slot],
                    self._beat_times,
                    delta,
                )
            tl.bar_phase_offset = (
                tl.bar_phase_offset + delta
            ) % TIMELINE_BAR_PHASE_BEATS
        if edit.refused is not None:
            return
        self._notify(f"Bar phase +{tl.bar_phase_offset}")

    def _notify(self, message: str) -> None:
        if self._on_notification is not None:
            self._on_notification(message)
