"""Open the editor as though the display were another size (Settings > Dev Tools).

The size comes from ``CLEAVE_SIMULATED_SCREEN`` (``play --simulated-screen``)
when set, otherwise from ``editor.simulated_screen``. The loading window reads
it once at start-up and records what it used, so the settings row and the
editor's notice can tell what this run simulates.
"""

from __future__ import annotations

import os
import re

from cleave.config_schema.window import DesktopRect

SIMULATED_SCREEN_ENV = "CLEAVE_SIMULATED_SCREEN"

ScreenSize = tuple[int, int]

_SIZE_RE = re.compile(r"^\s*(\d+)\s*[xX]\s*(\d+)\s*$")
_MIN_SIDE = 320

# The simulated screen this run opened with; None when none was simulated.
_launched: ScreenSize | None = None


def parse_screen_size(text: str) -> ScreenSize:
    """``2560x1440`` as ``(2560, 1440)``. Raises ValueError for anything else."""
    match = _SIZE_RE.match(text)
    if match is None:
        raise ValueError(f"screen size must look like 2560x1440, not {text!r}")
    width, height = int(match.group(1)), int(match.group(2))
    if width < _MIN_SIDE or height < _MIN_SIDE:
        raise ValueError(f"screen size must be at least {_MIN_SIDE}x{_MIN_SIDE}")
    return (width, height)


def format_screen_size(size: ScreenSize) -> str:
    return f"{size[0]}x{size[1]}"


def environment_simulated_screen() -> ScreenSize | None:
    """The size in ``CLEAVE_SIMULATED_SCREEN``, or None when unset, empty, or ``off``.

    A value that does not parse is ignored.
    """
    raw = os.environ.get(SIMULATED_SCREEN_ENV, "").strip()
    if not raw or raw.lower() == "off":
        return None
    try:
        return parse_screen_size(raw)
    except ValueError:
        return None


def requested_simulated_screen(setting: str) -> ScreenSize | None:
    """The screen to simulate: the environment variable, else *setting* (``off`` is none)."""
    from_env = environment_simulated_screen()
    if from_env is not None:
        return from_env
    if setting == "off":
        return None
    try:
        return parse_screen_size(setting)
    except ValueError:
        return None


def note_launched_simulated_screen(size: ScreenSize | None) -> None:
    global _launched
    _launched = size


def launched_simulated_screen() -> ScreenSize | None:
    """The simulated screen this run opened with, or None."""
    return _launched


def simulated_display_area(real: DesktopRect | None, size: ScreenSize) -> DesktopRect:
    """The simulated display, centred in the *real* usable area.

    A simulated display bigger than the real area starts at its top-left
    corner, so the title bar stays on screen. None (headless) puts it at 0, 0.
    """
    width, height = size
    if real is None:
        return (0, 0, width, height)
    rx, ry, rw, rh = real
    return (rx + max(0, (rw - width) // 2), ry + max(0, (rh - height) // 2), width, height)


def simulated_screen_notice(size: ScreenSize, real: DesktopRect | None) -> str:
    """Toast text for a simulated *size*, saying when it does not fit the *real* area."""
    text = f"Simulating a {format_screen_size(size)} screen (Settings > Dev Tools)"
    if real is not None and (size[0] > real[2] or size[1] > real[3]):
        text += ". It is bigger than this one, so the window can run off the edge"
    return text
