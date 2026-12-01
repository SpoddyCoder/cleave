"""Washout share: bright and grey samples of a tone grid."""

from __future__ import annotations

import numpy as np
import pytest

from cleave.washout import WASHOUT_LUMA, WASHOUT_SATURATION, washout_fraction


def test_washout_fraction_counts_bright_grey_samples() -> None:
    grid = np.array(
        [
            [WASHOUT_LUMA, WASHOUT_SATURATION],  # bright, grey: counts
            [0.9, 0.9],  # bright, colourful
            [0.3, 0.0],  # dark grey
            [1.0, 0.0],  # white: counts
        ],
        dtype=np.float32,
    )
    assert washout_fraction(grid) == pytest.approx(0.5)
    assert washout_fraction(np.zeros((0, 2), dtype=np.float32)) == 0.0


def test_luma_scale_asks_how_washed_out_an_undimmed_frame_would_be() -> None:
    grid = np.array([[WASHOUT_LUMA / 2, 0.0], [0.1, 0.0]], dtype=np.float32)
    assert washout_fraction(grid) == 0.0
    assert washout_fraction(grid, luma_scale=2.0) == pytest.approx(0.5)
