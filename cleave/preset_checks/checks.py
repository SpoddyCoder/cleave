"""Which checks exist, their labels, versions, and verdict cache keys."""

from __future__ import annotations

from cleave.preset_library import CHECK_REASONS, CheckReason, CheckVerdict

CheckId = CheckReason
"""A check that blacklists what it finds; the same values as blacklist reasons."""

CHECK_IDS: tuple[CheckId, ...] = CHECK_REASONS

CHECK_LABEL: dict[CheckId, str] = {
    "load_error": "Load errors",
}

CHECK_VERSION: dict[CheckId, int] = {
    "load_error": 1,
}
"""Bump a check's version when its algorithm changes, to re-check presets."""

CHECK_FPS = 30
"""Frames per second of preset time. Feedback builds up per frame, so this
stays fixed; checks stop early instead of skipping frames."""

CHECK_WIDTH = 320
CHECK_HEIGHT = 180

LOAD_ERROR_FRAMES = 3
"""Frames rendered after a load, so shader compile errors are logged."""

PRESET_TIMEOUT_SEC = 15.0
"""A preset still running after this long fails as timed out."""

DETAIL_CRASHED = "crashed projectM"
DETAIL_TIMED_OUT = "timed out"


def cache_key(check_id: CheckId, projectm_version: str) -> str:
    """What a stored verdict must match to count: check version and libprojectM."""
    return f"{check_id}:v{CHECK_VERSION[check_id]}:pm{projectm_version}"


def failed(digest: str, check_id: CheckId, key: str, detail: str) -> CheckVerdict:
    return CheckVerdict(digest, check_id, key, False, detail)


CHECK_NOUN: dict[CheckId, tuple[str, str]] = {
    "load_error": ("load error", "load errors"),
}
"""Singular and plural for counts, as in ``120 load errors``."""


def count_phrase(check_id: CheckId, count: int) -> str:
    one, many = CHECK_NOUN[check_id]
    return f"{count:,} {one if count == 1 else many}"
