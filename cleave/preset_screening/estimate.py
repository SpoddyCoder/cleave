"""How long a scan will take, from a per-preset cost model.

Costs are seconds per preset, measured as the average over a whole scan
(early stopping makes most presets cheap). Defaults come from a reference
machine; after each scan the measured rate is kept in the user config, so
later estimates match this machine. The rate is wall time per preset, so it
already includes the speed-up from running several checkers at once.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from cleave.preset_screening.checks import CheckId
from cleave.preset_screening.scan import CheckJob, ScanWork

DEFAULT_SECONDS_PER_PRESET: dict[CheckId, float] = {
    "load_error": 0.02,
    "too_dark": 0.45,
    "whiteout": 0.45,
    "faded": 0.5,
}
"""Wall time per preset on the dev machine (WSL2, libprojectM 4.2.0, default
checker count), keyed by cost: see :func:`cost_key`. The Windows build is
still to measure. Render checks share one run per preset, so each figure
includes the load."""

LOG_CHECKS: tuple[CheckId, ...] = (
    "load_error",
    "compile_error",
    "shader_error",
    "missing_texture",
)
"""Checks that read the load's log: one load answers them all, so they share
the load error rate."""

STARTUP_SEC = 2.0
"""Starting the checker process and its OpenGL window."""


def cost_key(check: CheckId) -> CheckId:
    """The rate a check is costed and learned under."""
    return "load_error" if check in LOG_CHECKS else check


def rate_for(check: CheckId, rates: Mapping[str, float]) -> float:
    key = cost_key(check)
    rate = rates.get(key)
    if rate is None or rate <= 0:
        return DEFAULT_SECONDS_PER_PRESET[key]
    return float(rate)


def _job_rate(job: CheckJob, rates: Mapping[str, float]) -> float:
    return max(rate_for(check, rates) for check in job.checks)


@dataclass(frozen=True)
class ScanEstimate:
    per_check: dict[CheckId, float]
    """Seconds for each check alone over its unchecked presets."""
    total: float
    """Seconds for the whole scan; checks that share a run count once."""


def estimate_scan(work: ScanWork, rates: Mapping[str, float]) -> ScanEstimate:
    """Render checks share one run per preset, so a preset costs its dearest check."""
    per_check = {
        check: (count * rate_for(check, rates) + STARTUP_SEC if count else 0.0)
        for check, count in work.pending.items()
    }
    total = sum(_job_rate(job, rates) for job in work.jobs)
    return ScanEstimate(per_check=per_check, total=total + STARTUP_SEC if work.jobs else 0.0)


def learned_rates(
    rates: Mapping[str, float], work: ScanWork, checked: int, elapsed: float
) -> dict[str, float]:
    """*rates* scaled so the estimate for the presets checked matches *elapsed*.

    Only the rates that set some preset's cost (its dearest check) are scaled,
    each by the same factor: a cheaper check that rode along taught nothing.
    A scan of fewer than 20 presets is too short to learn from.
    """
    out = {key: value for key, value in rates.items() if key == cost_key(key)}
    jobs = work.jobs[:checked]
    if checked < 20 or elapsed <= 0 or not jobs:
        return out
    predicted = sum(_job_rate(job, rates) for job in jobs)
    measured = max(elapsed - STARTUP_SEC, 0.0)
    if predicted <= 0 or measured <= 0:
        return out
    factor = measured / predicted
    binding = {
        cost_key(check)
        for job in jobs
        for check in job.checks
        if rate_for(check, rates) == _job_rate(job, rates)
    }
    for key in binding:
        out[key] = round(rate_for(key, rates) * factor, 5) or rate_for(key, rates)
    return out


def remaining_seconds(done: int, total: int, elapsed: float, fallback: float) -> float:
    """Time left from the live rate, or *fallback* per preset before any finish."""
    left = max(total - done, 0)
    rate = elapsed / done if done else fallback
    return left * rate


def format_duration(seconds: float) -> str:
    """``under a minute``, ``about 6 min``, or ``about 1 h 20 min``."""
    minutes = round(seconds / 60.0)
    if minutes < 1:
        return "under a minute"
    if minutes < 60:
        return f"about {minutes} min"
    hours, rest = divmod(minutes, 60)
    return f"about {hours} h {rest} min" if rest else f"about {hours} h"


def format_elapsed(seconds: float) -> str:
    """``under a minute``, ``41 min``, or ``1 h 5 min``, for time already spent."""
    text = format_duration(seconds)
    return text.removeprefix("about ")
