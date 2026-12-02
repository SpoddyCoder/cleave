"""The whiteout check: presets that wash out to white and stay there.

A frame is washed out when nearly all of it (:data:`WHITE_SHARE`) is
brighter than :data:`WHITE_LUMA`. Washing out "after a short time" means
judging late frames, so the first seconds are skipped. A preset fails once
it stays washed out for :data:`WHITE_RUN_SEC` in a row; a preset that flashes
white on beats and recovers passes.

Pure numpy, so tests feed it synthetic frames; the runner feeds it readbacks.
"""

from __future__ import annotations

import numpy as np

from cleave.preset_checks.checks import CHECK_FPS, RENDER_WINDOW_SEC
from cleave.preset_checks.protocol import CheckOutcome

WHITE_SKIP_SEC = 5.0
"""Not judged: a preset may flash white as it starts."""

WHITE_END_SEC = RENDER_WINDOW_SEC["whiteout"]

SAMPLE_FPS = 10

WHITE_RUN_SEC = 5.0
"""How long a preset must stay washed out to fail."""

WHITE_LUMA = 0.92
"""Pixels brighter than this count as white."""


class WhiteoutAnalyser:
    """Samples frames from 5 s to the window's end at 10 fps.

    It fails as soon as a washed-out run reaches :data:`WHITE_RUN_SEC`, and
    passes as soon as no such run can fit in the samples that are left.
    """

    check = "whiteout"

    def __init__(self, white_share: float) -> None:
        self.white_share = white_share
        self._step = CHECK_FPS // SAMPLE_FPS
        self._first = round(WHITE_SKIP_SEC * CHECK_FPS)
        self.end_frame = round(WHITE_END_SEC * CHECK_FPS)
        self._samples = len(range(self._first, self.end_frame, self._step))
        self._need = round(WHITE_RUN_SEC * SAMPLE_FPS)
        self._fed = 0
        self._run: list[float] = []
        self._failed_at: int | None = None
        self._most = 0.0

    def wants(self, frame: int) -> bool:
        """True for a frame (0-based, at :data:`CHECK_FPS`) this check samples."""
        return (
            self._first <= frame < self.end_frame and (frame - self._first) % self._step == 0
        )

    def feed(self, frame_luma: np.ndarray) -> None:
        share = float(np.mean(frame_luma > WHITE_LUMA))
        self._most = max(self._most, share)
        self._fed += 1
        if share >= self.white_share:
            self._run.append(share)
            if len(self._run) >= self._need and self._failed_at is None:
                self._failed_at = self._fed - len(self._run)
        else:
            self._run = []

    @property
    def decided(self) -> bool:
        if self._failed_at is not None:
            return True
        return len(self._run) + (self._samples - self._fed) < self._need

    @property
    def passed(self) -> bool:
        return self._failed_at is None

    def outcome(self) -> CheckOutcome:
        if self._failed_at is None:
            if not self._fed:
                return CheckOutcome("whiteout", True, "")
            return CheckOutcome("whiteout", True, f"most white {round(100 * self._most)}%")
        start = WHITE_SKIP_SEC + self._failed_at / SAMPLE_FPS
        median = round(100 * float(np.median(self._run)))
        return CheckOutcome("whiteout", False, f"white from {start:g} s, {median}%")
