"""The faded check: presets that are pale, dull, or a plain field of colour.

Whiteout counts near-white pixels, so it misses a pale grey field with fine
linework or a plain bright colour. A frame is faded when it is at least the
brightness setting and its detail is at most the contrast setting. Detail is
the spread of 16 px block brightness, relative to the frame's mean
brightness: averaging blocks keeps fine lines on a pale field from counting
as contrast, and dividing by the mean judges a pale grey field and a plain
mid-tone field alike. A preset fails when at least the threshold setting of
its sampled frames are faded.

Pure numpy, so tests feed it synthetic frames; the runner feeds it readbacks.
"""

from __future__ import annotations

import math

import numpy as np

from cleave.preset_screening.checks import CHECK_FPS, RENDER_WINDOW_SEC
from cleave.preset_screening.protocol import CheckOutcome

FADED_SKIP_SEC = 5.0
"""Not judged: a preset may start from a plain field and build up."""

FADED_END_SEC = RENDER_WINDOW_SEC["faded"]

SAMPLE_FPS = 10

BLOCK = 16
"""Side of the square blocks averaged before measuring detail, in pixels."""


def block_means(frame_luma: np.ndarray, block: int = BLOCK) -> np.ndarray:
    """Each *block* x *block* tile's mean; trailing rows and columns that do
    not fill a tile are dropped."""
    h = frame_luma.shape[0] // block
    w = frame_luma.shape[1] // block
    tiles = frame_luma[: h * block, : w * block].reshape(h, block, w, block)
    return tiles.mean(axis=(1, 3))


def frame_contrast(frame_luma: np.ndarray, mean: float) -> float:
    """Detail relative to brightness: block-mean spread over the mean luma."""
    return float(np.std(block_means(frame_luma))) / max(mean, 1e-3)


class FadedAnalyser:
    """Samples frames from 5 s to the window's end at 10 fps.

    It fails once at least *faded_share* of the samples are faded, and passes
    once enough are not that it no longer can.
    """

    check = "faded"

    def __init__(self, brightness: float, contrast: float, faded_share: float) -> None:
        self.brightness = brightness
        self.contrast = contrast
        self._step = CHECK_FPS // SAMPLE_FPS
        self._first = round(FADED_SKIP_SEC * CHECK_FPS)
        self.end_frame = round(FADED_END_SEC * CHECK_FPS)
        samples = len(range(self._first, self.end_frame, self._step))
        self._fail_at = max(1, math.ceil(round(faded_share * samples, 6)))
        self._pass_at = samples - self._fail_at + 1
        self._faded = 0
        self._detailed = 0
        self._means: list[float] = []
        self._contrasts: list[float] = []

    def wants(self, frame: int) -> bool:
        """True for a frame (0-based, at :data:`CHECK_FPS`) this check samples."""
        return (
            self._first <= frame < self.end_frame and (frame - self._first) % self._step == 0
        )

    def feed(self, frame_luma: np.ndarray) -> None:
        mean = float(np.mean(frame_luma))
        contrast = frame_contrast(frame_luma, mean)
        self._means.append(mean)
        self._contrasts.append(contrast)
        if mean >= self.brightness and contrast <= self.contrast:
            self._faded += 1
        else:
            self._detailed += 1

    @property
    def decided(self) -> bool:
        return self._detailed >= self._pass_at or self._faded >= self._fail_at

    @property
    def passed(self) -> bool:
        return self._faded < self._fail_at

    def outcome(self) -> CheckOutcome:
        if not self._means:
            return CheckOutcome("faded", True, "")
        bright = round(100 * float(np.median(self._means)))
        contrast = round(100 * float(np.median(self._contrasts)))
        text = f"brightness {bright}%, contrast {contrast}%"
        if self.passed:
            return CheckOutcome("faded", True, text)
        return CheckOutcome("faded", False, f"faded: {text}")
