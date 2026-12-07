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

from cleave.preset_screening.checks import CHECK_IDS, CheckId
from cleave.preset_screening.scan import ScanWork

DEFAULT_SECONDS_PER_PRESET: dict[CheckId, float] = {
    "load_error": 0.06,
    "compile_error": 0.06,
    "shader_error": 0.06,
    "missing_texture": 0.06,
    "too_dark": 0.6,
    "whiteout": 2.0,
    "faded": 2.0,
}
"""One checker on the dev machine (WSL2, libprojectM 4.2.0); the Windows
build is still to measure. The too-dark figure includes the load: render
checks share one run per preset. Compile errors, shader errors, and missing
textures read the load's log, so they cost the same as load errors."""

STARTUP_SEC = 2.0
"""Starting the checker process and its OpenGL window."""


def rate_for(check: CheckId, rates: Mapping[str, float]) -> float:
    rate = rates.get(check)
    if rate is None or rate <= 0:
        return DEFAULT_SECONDS_PER_PRESET[check]
    return float(rate)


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
    total = sum(max(rate_for(check, rates) for check in job.checks) for job in work.jobs)
    return ScanEstimate(per_check=per_check, total=total + STARTUP_SEC if work.jobs else 0.0)


def learned_rates(
    rates: Mapping[str, float], work: ScanWork, checked: int, elapsed: float
) -> dict[str, float]:
    """*rates* with the measured average for the scan's dearest check.

    A scan of fewer than 20 presets is too short to learn from.
    """
    out = dict(rates)
    if checked < 20 or elapsed <= 0:
        return out
    checks = [check for check in CHECK_IDS if work.pending.get(check)]
    if not checks:
        return out
    dearest = max(checks, key=lambda check: rate_for(check, rates))
    out[dearest] = round(max(elapsed - STARTUP_SEC, 0.0) / checked, 5) or rate_for(
        dearest, rates
    )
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
