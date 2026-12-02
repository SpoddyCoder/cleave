"""Tests for the too-dark analyser on synthetic frames."""

from __future__ import annotations

import numpy as np
import pytest

from cleave.config_schema.preset_checks import PresetCheckSettings
from cleave.preset_checks.checks import CHECK_HEIGHT, CHECK_WIDTH, DARK_LEVELS, dark_level
from cleave.preset_checks.dark import DarkAnalyser, block_max, luma

NORMAL = DARK_LEVELS["normal"]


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
    analyser = DarkAnalyser(NORMAL)
    sampled = [frame for frame in range(400) if analyser.wants(frame)]
    assert sampled == list(range(90, 300, 3))
    assert analyser.end_frame == 300


def test_steady_black_fails_at_the_63rd_dark_sample() -> None:
    analyser = DarkAnalyser(NORMAL)
    assert _run(analyser, lambda _f: _frame(0.0)) == 63
    outcome = analyser.outcome()
    assert not outcome.passed
    assert outcome.check == "too_dark"
    assert outcome.detail == "nothing visible: 100% black, brightest 0%"


def test_bright_preset_passes_after_8_samples() -> None:
    analyser = DarkAnalyser(NORMAL)
    assert _run(analyser, lambda _f: _frame(0.6)) == 8
    assert analyser.outcome().passed


def test_fade_in_after_3_s_passes() -> None:
    analyser = DarkAnalyser(NORMAL)
    _run(analyser, lambda f: _frame(min(1.0, max(0.0, (f - 90) / 60))))
    assert analyser.decided and analyser.passed


def test_beat_pulsed_dark_passes() -> None:
    analyser = DarkAnalyser(NORMAL)
    _run(analyser, lambda f: _frame(0.7 if (f // 3) % 5 == 0 else 0.0))
    assert analyser.decided and analyser.passed


def test_a_one_pixel_line_on_black_passes_through_the_readback() -> None:
    rgba = np.zeros((CHECK_HEIGHT, CHECK_WIDTH, 4), dtype=np.uint8)
    rgba[CHECK_HEIGHT // 2, :, :3] = 255
    frame_luma = luma(rgba)
    for level in DARK_LEVELS.values():
        analyser = DarkAnalyser(level)
        _run(analyser, lambda _f: frame_luma)
        assert analyser.passed, level


def test_luma_is_rec709() -> None:
    rgba = np.array([[[255, 0, 0, 255], [0, 255, 0, 255], [0, 0, 255, 255]]], np.uint8)
    assert luma(rgba)[0] == pytest.approx([0.2126, 0.7152, 0.0722], abs=1e-4)


@pytest.mark.parametrize(
    ("strictness", "passes"), [("lenient", True), ("normal", False), ("strict", False)]
)
def test_dim_murky_frames_depend_on_strictness(strictness: str, passes: bool) -> None:
    level = dark_level(PresetCheckSettings(dark_strictness=strictness))
    analyser = DarkAnalyser(level)
    _run(analyser, lambda _f: _frame(0.12))
    assert analyser.decided and analyser.passed is passes


def test_a_quarter_width_line_on_black_passes() -> None:
    rgba = np.zeros((CHECK_HEIGHT, CHECK_WIDTH, 4), dtype=np.uint8)
    rgba[CHECK_HEIGHT // 2, : CHECK_WIDTH // 4, :3] = 255
    frame_luma = luma(rgba)
    analyser = DarkAnalyser(DARK_LEVELS["strict"])
    _run(analyser, lambda _f: frame_luma)
    assert analyser.passed


def test_block_max_keeps_each_tiles_brightest_pixel() -> None:
    frame = np.zeros((9, 10), dtype=np.float32)
    frame[1, 5] = 0.5
    frame[6, 3] = 0.25
    frame[8, 9] = 1.0
    assert block_max(frame, 4).tolist() == [[0.0, 0.5], [0.25, 0.0]]
