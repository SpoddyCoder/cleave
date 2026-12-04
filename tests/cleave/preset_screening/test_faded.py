"""Tests for the faded analyser on synthetic frames."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from cleave.config_schema.preset_screening import ScreeningSettings
from cleave.preset_screening.checks import (
    CHECK_FPS,
    CHECK_HEIGHT,
    CHECK_WIDTH,
    faded_brightness,
    faded_contrast,
    faded_share,
)
from cleave.preset_screening.faded import FadedAnalyser, frame_contrast


def _analyser(settings: ScreeningSettings | None = None) -> FadedAnalyser:
    settings = settings or ScreeningSettings()
    return FadedAnalyser(
        faded_brightness(settings), faded_contrast(settings), faded_share(settings)
    )


def _field(level: float) -> np.ndarray:
    return np.full((CHECK_HEIGHT, CHECK_WIDTH), level, dtype=np.float32)


def _pale_with_lines() -> np.ndarray:
    """A near-white field with 1 px grey lines every 8 px."""
    frame = _field(0.92)
    frame[:, ::8] = 0.5
    return frame


def _detailed() -> np.ndarray:
    """Bright on the left, dim on the right."""
    frame = _field(1.0)
    frame[:, CHECK_WIDTH // 2 :] = 0.4
    return frame


def _haze(contrast: float, mean: float = 0.55) -> np.ndarray:
    """A soft horizontal wave whose relative contrast is about *contrast*."""
    x = np.arange(CHECK_WIDTH, dtype=np.float32)
    amplitude = contrast * mean * np.sqrt(2.0)
    row = mean + amplitude * np.sin(2 * np.pi * x / 320.0)
    return np.broadcast_to(row, (CHECK_HEIGHT, CHECK_WIDTH)).astype(np.float32)


def _run(analyser: FadedAnalyser, frame_at: Callable[[float], np.ndarray]) -> int:
    """Feed sampled frames until it decides; returns the frame it decided on."""
    for frame in range(analyser.end_frame):
        if analyser.wants(frame):
            analyser.feed(frame_at(frame / CHECK_FPS))
            if analyser.decided:
                return frame
    return analyser.end_frame


def test_samples_every_third_frame_from_5_s_to_15_s() -> None:
    analyser = _analyser()
    assert [f for f in range(600) if analyser.wants(f)] == list(range(150, 450, 3))


def test_fine_lines_do_not_count_as_contrast() -> None:
    frame = _pale_with_lines()
    assert float(np.std(frame)) > 0.1
    assert frame_contrast(frame, float(np.mean(frame))) < 0.01


def test_pale_field_with_fine_lines_fails_and_stops_early() -> None:
    analyser = _analyser()
    decided = _run(analyser, lambda _t: _pale_with_lines())
    assert not analyser.passed
    assert decided == 150 + 69 * 3
    assert analyser.outcome().detail.startswith("faded: brightness 87%, contrast 0%")


def test_faded_bright_colour_fails() -> None:
    analyser = _analyser()
    _run(analyser, lambda _t: _field(0.7))
    assert not analyser.passed


def test_bright_detailed_passes_early() -> None:
    analyser = _analyser()
    decided = _run(analyser, lambda _t: _detailed())
    assert analyser.decided and analyser.passed
    assert decided == 150 + 30 * 3


def test_dark_faded_field_is_left_to_too_dark() -> None:
    analyser = _analyser()
    _run(analyser, lambda _t: _field(0.1))
    assert analyser.passed


def test_soft_haze_passes_by_default_and_fails_with_more_contrast_allowed() -> None:
    normal = _analyser()
    _run(normal, lambda _t: _haze(0.09))
    assert normal.passed
    loose = _analyser(ScreeningSettings(faded_contrast=10))
    _run(loose, lambda _t: _haze(0.09))
    assert not loose.passed


def test_brightness_floor_gates_mid_tone_haze() -> None:
    settings = ScreeningSettings(faded_contrast=10)
    low = _analyser(settings)
    _run(low, lambda _t: _haze(0.05, mean=0.55))
    assert not low.passed
    high = _analyser(ScreeningSettings(faded_contrast=10, faded_brightness=60))
    _run(high, lambda _t: _haze(0.05, mean=0.55))
    assert high.passed


def test_flickering_preset_passes_at_70_and_fails_at_50() -> None:
    def flicker(t: float) -> np.ndarray:
        return _field(0.7) if (t % 1.0) < 0.55 else _detailed()

    normal = _analyser()
    _run(normal, flicker)
    assert normal.passed
    loose = _analyser(ScreeningSettings(faded_threshold=50))
    _run(loose, flicker)
    assert not loose.passed


def test_no_samples_passes_with_no_detail() -> None:
    outcome = _analyser().outcome()
    assert outcome.passed and outcome.detail == ""
