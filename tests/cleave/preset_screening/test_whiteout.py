"""Tests for the whiteout analyser on synthetic frames."""

from __future__ import annotations

import numpy as np

from cleave.config_schema.preset_screening import ScreeningSettings
from cleave.preset_screening.checks import CHECK_FPS, CHECK_HEIGHT, CHECK_WIDTH, white_share
from cleave.preset_screening.whiteout import WhiteoutAnalyser

NORMAL = white_share(ScreeningSettings())
RUN = float(ScreeningSettings().whiteout_duration)


def _frame(white_share: float) -> np.ndarray:
    """A frame with *white_share* of its pixels at full white, the rest mid grey."""
    frame = np.full(CHECK_HEIGHT * CHECK_WIDTH, 0.5, dtype=np.float32)
    frame[: round(white_share * frame.size)] = 1.0
    return frame.reshape(CHECK_HEIGHT, CHECK_WIDTH)


def _run(analyser: WhiteoutAnalyser, share_at) -> int:
    """Feed sampled frames until it decides; returns the frame it decided on."""
    for frame in range(analyser.end_frame):
        if analyser.wants(frame):
            analyser.feed(_frame(share_at(frame / CHECK_FPS)))
            if analyser.decided:
                return frame
    return analyser.end_frame


def test_samples_every_third_frame_from_5_s_to_15_s() -> None:
    analyser = WhiteoutAnalyser(NORMAL, RUN)
    assert [f for f in range(600) if analyser.wants(f)] == list(range(150, 450, 3))


def test_washes_out_at_7_s_and_stops_after_5_s_of_white() -> None:
    analyser = WhiteoutAnalyser(NORMAL, RUN)
    decided = _run(analyser, lambda t: 1.0 if t >= 7 else 0.2)
    assert not analyser.passed
    assert decided == round(11.9 * CHECK_FPS)
    assert analyser.outcome().detail == "white from 7 s, 100%"


def test_white_flashes_that_recover_pass() -> None:
    analyser = WhiteoutAnalyser(NORMAL, RUN)
    _run(analyser, lambda t: 1.0 if (t % 2) < 1.5 else 0.3)
    assert analyser.decided and analyser.passed


def test_bright_but_detailed_passes_at_90_and_fails_at_85() -> None:
    normal = WhiteoutAnalyser(NORMAL, RUN)
    _run(normal, lambda _t: 0.87)
    assert normal.passed
    strict = WhiteoutAnalyser(white_share(ScreeningSettings(whiteout_threshold=85)), RUN)
    _run(strict, lambda _t: 0.87)
    assert not strict.passed


def test_a_healthy_preset_passes_once_no_run_can_fit() -> None:
    analyser = WhiteoutAnalyser(NORMAL, RUN)
    decided = _run(analyser, lambda _t: 0.1)
    assert analyser.passed
    # 51 samples in, the 49 left cannot hold a 5 s run.
    assert decided == 150 + 50 * 3
    assert analyser.outcome().detail == "most white 10%"


def test_washing_out_after_the_window_passes() -> None:
    analyser = WhiteoutAnalyser(NORMAL, RUN)
    _run(analyser, lambda t: 1.0 if t >= 12 else 0.2)
    assert analyser.decided and analyser.passed


def test_the_run_setting_sets_how_long_white_must_last() -> None:
    three_seconds_white = lambda t: 1.0 if 6.0 <= t < 9.0 else 0.3  # noqa: E731
    default = WhiteoutAnalyser(NORMAL, RUN)
    _run(default, three_seconds_white)
    assert default.passed
    short = WhiteoutAnalyser(NORMAL, 2.0)
    _run(short, three_seconds_white)
    assert not short.passed


def test_a_run_of_ten_seconds_still_fits_the_window() -> None:
    analyser = WhiteoutAnalyser(NORMAL, 10.0)
    _run(analyser, lambda _t: 1.0)
    assert analyser.decided and not analyser.passed
