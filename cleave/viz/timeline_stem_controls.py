"""The stem settings on the Timeline page: where the clips fall on every row
that follows its stem."""

from __future__ import annotations

from cleave.choice import step_choice
from cleave.config_schema.timeline import (
    STEM_HOLD_BARS_CHOICES,
    STEM_HOLD_SEC_CHOICES,
    clamp_stem_sensitivity,
)
from cleave.stem_presence import STEM_SNAPS
from cleave.viz.row_lanes import any_row_follows
from cleave.viz.session import TimelineRuntime, TuningSession


def _editable(session: TuningSession) -> TimelineRuntime | None:
    """The timeline, or None while no row follows its stem."""
    return session.timeline if any_row_follows(session) else None


def set_stem_sensitivity(session: TuningSession, sensitivity: int) -> None:
    timeline = _editable(session)
    if timeline is not None:
        timeline.stem_sensitivity = clamp_stem_sensitivity(sensitivity)


def step_stem_hold_bars(session: TuningSession, delta: int) -> None:
    timeline = _editable(session)
    if timeline is not None:
        timeline.stem_hold_bars = step_choice(
            STEM_HOLD_BARS_CHOICES, timeline.stem_hold_bars, delta
        )


def step_stem_hold_sec(session: TuningSession, delta: int) -> None:
    timeline = _editable(session)
    if timeline is not None:
        timeline.stem_hold_sec = step_choice(
            STEM_HOLD_SEC_CHOICES, timeline.stem_hold_sec, delta
        )


def step_stem_snap(session: TuningSession, delta: int) -> None:
    timeline = _editable(session)
    if timeline is not None:
        timeline.stem_snap = step_choice(STEM_SNAPS, timeline.stem_snap, delta)
