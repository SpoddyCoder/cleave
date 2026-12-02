"""The too-dark check: presets that show nothing.

"Mostly black" is not the test. A thin bright waveform on black is one of the
most useful presets in a layer stack, so a frame counts as dark only when
nothing in it is visible: its brightest pixels stay below the *visible*
level. The brightest level is taken over 4x4 blocks (each block counts as its
brightest pixel), then the 99.9th percentile: about 58 blocks of the 320x180
grid, so a 1-pixel line a quarter of the frame wide counts. A preset fails
when nearly every sampled frame is dark.

Pure numpy, so tests feed it synthetic frames; the runner feeds it readbacks.
"""

from __future__ import annotations

import math

import numpy as np

from cleave.preset_checks.checks import CHECK_FPS, RENDER_WINDOW_SEC
from cleave.preset_checks.protocol import CheckOutcome

DARK_SKIP_SEC = 3.0
"""Fade-in and feedback warm-up, not judged."""

DARK_END_SEC = RENDER_WINDOW_SEC["too_dark"]

SAMPLE_FPS = 10

DARK_FAIL_SHARE = 0.9
"""The preset fails when at least this share of samples are dark."""

BRIGHT_PERCENTILE = 99.9
"""A frame's brightest level: high enough that a 1-pixel line counts."""

BLOCK = 4
"""Side of the square blocks the brightest level is taken over, in pixels."""

BLACK_LUMA = 0.08
"""Pixels below this count as black, for the detail text only."""

_REC709 = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


def luma(rgba: np.ndarray) -> np.ndarray:
    """Rec. 709 luma (0-1) of an ``(h, w, 4)`` or ``(h, w, 3)`` uint8 image."""
    rgb = rgba[..., :3].astype(np.float32) * (1.0 / 255.0)
    return rgb @ _REC709


def block_max(frame_luma: np.ndarray, block: int = BLOCK) -> np.ndarray:
    """Each *block* x *block* tile's brightest pixel; trailing rows and columns
    that do not fill a tile are dropped."""
    h = frame_luma.shape[0] // block
    w = frame_luma.shape[1] // block
    rows = np.maximum.reduce([frame_luma[i : h * block : block] for i in range(block)])
    return np.maximum.reduce([rows[:, i : w * block : block] for i in range(block)])


class DarkAnalyser:
    """Samples frames from 3 s to 10 s at 10 fps and decides as soon as it can.

    It passes once more than 10% of the window's samples are not dark, and
    fails once at least 90% are dark; either way the answer can no longer change.
    """

    check = "too_dark"

    def __init__(self, visible_level: float) -> None:
        self.visible_level = visible_level
        self._step = CHECK_FPS // SAMPLE_FPS
        self._first = round(DARK_SKIP_SEC * CHECK_FPS)
        self.end_frame = round(DARK_END_SEC * CHECK_FPS)
        samples = len(range(self._first, self.end_frame, self._step))
        self._fail_at = math.ceil(round(DARK_FAIL_SHARE * samples, 6))
        self._pass_at = samples - self._fail_at + 1
        self._dark = 0
        self._lit = 0
        self._black_shares: list[float] = []
        self._brightest: list[float] = []

    def wants(self, frame: int) -> bool:
        """True for a frame (0-based, at :data:`CHECK_FPS`) this check samples."""
        return (
            self._first <= frame < self.end_frame and (frame - self._first) % self._step == 0
        )

    def feed(self, frame_luma: np.ndarray) -> None:
        brightest = float(np.percentile(block_max(frame_luma), BRIGHT_PERCENTILE))
        self._brightest.append(brightest)
        self._black_shares.append(float(np.mean(frame_luma < BLACK_LUMA)))
        if brightest < self.visible_level:
            self._dark += 1
        else:
            self._lit += 1

    @property
    def decided(self) -> bool:
        return self._lit >= self._pass_at or self._dark >= self._fail_at

    @property
    def passed(self) -> bool:
        return self._dark < self._fail_at

    def outcome(self) -> CheckOutcome:
        if not self._brightest:
            return CheckOutcome("too_dark", True, "")
        black = round(100 * float(np.median(self._black_shares)))
        bright = round(100 * float(np.median(self._brightest)))
        if self.passed:
            return CheckOutcome("too_dark", True, f"{black}% black, brightest {bright}%")
        return CheckOutcome(
            "too_dark", False, f"nothing visible: {black}% black, brightest {bright}%"
        )
