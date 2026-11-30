"""Split region shares: how much of the frame each layer holds."""

from __future__ import annotations

import numpy as np
import pytest

from cleave.gl_masked_compositor import (
    GlMaskedCompositor,
    hard_layout_shares,
    normalised_shares,
)
from cleave.split_mask import HardLayout1D


def test_normalised_shares_sum_to_one_and_keep_zero() -> None:
    assert normalised_shares(np.array([1.0, 3.0])) == pytest.approx((0.25, 0.75))
    assert normalised_shares(np.zeros(3)) == (0.0, 0.0, 0.0)


def test_hard_layout_shares_add_up_each_layers_intervals() -> None:
    layout = HardLayout1D(
        cuts=(0.0, 0.25, 0.5, 1.0),
        layers=(0, 1, 0),
        rotation=0.0,
        mask_type="strips",
    )
    assert hard_layout_shares(layout) == pytest.approx((0.75, 0.25))


def test_region_shares_read_the_current_weight_fields() -> None:
    compositor = GlMaskedCompositor(64, 36)
    assert compositor.region_shares(0.0) is None
    fields = np.zeros((3, 2, 4), dtype=np.float32)
    fields[0, :, :1] = 1.0
    fields[1, :, 1:] = 1.0
    compositor._current_weight_fields = fields
    assert compositor.region_shares(0.0) == pytest.approx((0.25, 0.75, 0.0))


def test_region_shares_follow_a_weight_field_morph() -> None:
    compositor = GlMaskedCompositor(64, 36)
    old = np.zeros((2, 1, 2))
    old[0] = 1.0
    target = np.zeros((2, 1, 2))
    target[1] = 1.0
    compositor._transition_old_weights = old
    compositor._transition_target_weights = target
    compositor._transition_start = 0.0
    compositor._transition_duration = 2.0
    assert compositor.region_shares(0.5) == pytest.approx((0.75, 0.25))
