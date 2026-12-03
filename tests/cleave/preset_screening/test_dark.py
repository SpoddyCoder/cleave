"""Tests for the too-dark analyser on synthetic frames."""

from __future__ import annotations

import numpy as np
import pytest

from cleave.config_schema.preset_screening import ScreeningSettings
from cleave.preset_screening.checks import (
    CHECK_HEIGHT,
    CHECK_WIDTH,
    VISIBLE_LEVELS,
    dark_share,
    visible_level,
)
from cleave.preset_screening.dark import DarkAnalyser, block_max, luma

NORMAL = VISIBLE_LEVELS["very-dim"]
SHARE = dark_share(ScreeningSettings())


def _frame(level: float) -> np.ndarray:
    return np.full((CHECK_HEIGHT, CHECK_WIDTH), level, dtype=np.float32)


def _run(analyser: DarkAnalyser, frame_at) -> int:
    """Feed every sampled frame until it decides; returns samples fed."""
    fed = 0
    for frame in range(analyser.end_frame):
        if analyser.decided:
            break
        if analyser.wants(frame):
            analyser.feed(frame_at(frame))
            fed += 1
    return fed


def test_samples_every_third_frame_from_3_s_to_10_s() -> None:
    analyser = DarkAnalyser(NORMAL, SHARE)
    sampled = [frame for frame in range(400) if analyser.wants(frame)]
    assert sampled == list(range(90, 300, 3))
    assert analyser.end_frame == 300


def test_steady_black_fails_at_the_63rd_dark_sample() -> None:
    analyser = DarkAnalyser(NORMAL, SHARE)
    assert _run(analyser, lambda _f: _frame(0.0)) == 63
    outcome = analyser.outcome()
    assert not outcome.passed
    assert outcome.check == "too_dark"
    assert outcome.detail == "nothing visible: 100% black, brightest 0%"


def test_bright_preset_passes_after_8_samples() -> None:
    analyser = DarkAnalyser(NORMAL, SHARE)
    assert _run(analyser, lambda _f: _frame(0.6)) == 8
    assert analyser.outcome().passed


def test_fade_in_after_3_s_passes() -> None:
    analyser = DarkAnalyser(NORMAL, SHARE)
    _run(analyser, lambda f: _frame(min(1.0, max(0.0, (f - 90) / 60))))
    assert analyser.decided and analyser.passed


def test_beat_pulsed_dark_passes() -> None:
    analyser = DarkAnalyser(NORMAL, SHARE)
    _run(analyser, lambda f: _frame(0.7 if (f // 3) % 5 == 0 else 0.0))
    assert analyser.decided and analyser.passed


def test_a_one_pixel_line_on_black_passes_through_the_readback() -> None:
    rgba = np.zeros((CHECK_HEIGHT, CHECK_WIDTH, 4), dtype=np.uint8)
    rgba[CHECK_HEIGHT // 2, :, :3] = 255
    frame_luma = luma(rgba)
    for level in VISIBLE_LEVELS.values():
        analyser = DarkAnalyser(level, SHARE)
        _run(analyser, lambda _f: frame_luma)
        assert analyser.passed, level


def test_luma_is_rec709() -> None:
    rgba = np.array([[[255, 0, 0, 255], [0, 255, 0, 255], [0, 0, 255, 255]]], np.uint8)
    assert luma(rgba)[0] == pytest.approx([0.2126, 0.7152, 0.0722], abs=1e-4)


@pytest.mark.parametrize(
    ("dark_level", "passes"),
    [("near-black", True), ("very-dim", False), ("dim", False), ("murky", False)],
)
def test_dim_murky_frames_depend_on_the_dark_level(dark_level: str, passes: bool) -> None:
    level = visible_level(ScreeningSettings(dark_level=dark_level))
    analyser = DarkAnalyser(level, SHARE)
    _run(analyser, lambda _f: _frame(0.12))
    assert analyser.decided and analyser.passed is passes


def test_a_quarter_width_line_on_black_passes() -> None:
    rgba = np.zeros((CHECK_HEIGHT, CHECK_WIDTH, 4), dtype=np.uint8)
    rgba[CHECK_HEIGHT // 2, : CHECK_WIDTH // 4, :3] = 255
    frame_luma = luma(rgba)
    analyser = DarkAnalyser(VISIBLE_LEVELS["murky"], SHARE)
    _run(analyser, lambda _f: frame_luma)
    assert analyser.passed


def test_block_max_keeps_each_tiles_brightest_pixel() -> None:
    frame = np.zeros((9, 10), dtype=np.float32)
    frame[1, 5] = 0.5
    frame[6, 3] = 0.25
    frame[8, 9] = 1.0
    assert block_max(frame, 4).tolist() == [[0.0, 0.5], [0.25, 0.0]]


@pytest.mark.parametrize(("share", "dark_samples"), [(0.5, 35), (0.9, 63), (1.0, 70)])
def test_the_time_share_sets_how_many_dark_samples_fail(share: float, dark_samples: int) -> None:
    analyser = DarkAnalyser(NORMAL, share)
    assert _run(analyser, lambda _f: _frame(0.0)) == dark_samples
    assert not analyser.passed


def test_dark_half_the_time_fails_only_at_a_low_time_share() -> None:
    half = lambda f: _frame(0.0 if f < 195 else 0.6)  # noqa: E731
    lenient = DarkAnalyser(NORMAL, SHARE)
    _run(lenient, half)
    assert lenient.passed
    strict = DarkAnalyser(NORMAL, 0.5)
    _run(strict, half)
    assert not strict.passed
