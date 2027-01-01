"""Unit tests for split mask generators and layout config round-trip."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from cleave.config import (
    CleaveConfig,
    EditorConfig,
    PathsConfig,
    RenderConfig,
    RenderLayoutConfig,
)
from cleave.config_schema.descriptors import (
    PersistCtx,
)
from cleave.config_schema.render import (
    DEFAULT_RENDER_LAYOUT_DENSITY,
    DEFAULT_RENDER_LAYOUT_MODE,
    DEFAULT_RENDER_LAYOUT_INVERT,
    DEFAULT_RENDER_LAYOUT_FEATHER_PCT,
    DEFAULT_RENDER_LAYOUT_SEED,
    DEFAULT_RENDER_LAYOUT_TRANSITION,
    DEFAULT_RENDER_LAYOUT_PATTERN,
    SPLIT_PATTERNS,
    parse_render_section,
    persist_render,
)
from cleave.split_mask import (
    generate_bars_mask,
    generate_bars_weights,
    checker_grid_dims,
    generate_checker_mask,
    generate_checker_weights,
    generate_hard_mask,
    generate_plasma_mask,
    generate_plasma_weights,
    generate_radial_mask,
    generate_radial_weights,
    generate_soft_weight_fields,
    generate_soft_weights,
    generate_strips_mask,
    generate_strips_weights,
    hard_layout_1d,
    lerp_hard_layout_1d,
    rasterize_hard_layout_1d,
    rasterize_soft_layout_1d,
)
from cleave.viz.session import (
    TuningSession,
    default_layout_runtime,
    layout_runtime_from_cfg,
)
from cleave.user_config import user_config_path


def _assert_valid_hard_mask(
    mask: np.ndarray, *, height: int, width: int, layer_count: int
) -> None:
    assert mask.shape == (height, width)
    assert mask.dtype == np.uint8
    assert int(mask.min()) >= 0
    assert int(mask.max()) < layer_count


_1D_MASK_FNS = {
    "strips": generate_strips_mask,
    "bars": generate_bars_mask,
}
_1D_WEIGHT_FNS = {
    "strips": generate_strips_weights,
    "bars": generate_bars_weights,
}


def _1d_axis(mask_type: str) -> str:
    return "x" if mask_type == "strips" else "y"


def _assert_1d_invariant(arr: np.ndarray, mask_type: str) -> None:
    if _1d_axis(mask_type) == "x":
        assert np.array_equal(arr, np.broadcast_to(arr[0], arr.shape))
        return
    if arr.ndim == 2:
        assert np.array_equal(arr, np.broadcast_to(arr[:, :1], arr.shape))
        return
    assert np.array_equal(arr, np.broadcast_to(arr[:, :1, :], arr.shape))


def _1d_line(arr: np.ndarray, mask_type: str) -> np.ndarray:
    if _1d_axis(mask_type) == "x":
        return arr[0]
    return arr[:, 0]


@pytest.mark.parametrize("mask_type", ("strips", "bars"))
def test_generate_1d_layout_mask_shape_and_dtype(mask_type: str) -> None:
    generate = _1D_MASK_FNS[mask_type]
    mask = generate(128, 72, layer_count=4, density=2.0, invert=False)
    _assert_valid_hard_mask(mask, height=72, width=128, layer_count=4)
    _assert_1d_invariant(mask, mask_type)
    if mask_type == "strips":
        assert not np.array_equal(mask, np.broadcast_to(mask[:, :1], mask.shape))
    else:
        assert not np.array_equal(mask, np.broadcast_to(mask[0], mask.shape))


@pytest.mark.parametrize(
    "mask_type,width,height",
    (("strips", 100, 40), ("bars", 40, 100)),
)
def test_generate_1d_layout_mask_density_controls_segment_count(
    mask_type: str, width: int, height: int
) -> None:
    generate = _1D_MASK_FNS[mask_type]
    low = generate(width, height, layer_count=4, density=1.0)
    high = generate(width, height, layer_count=4, density=10.0)
    assert len(np.unique(low)) == 4
    assert len(np.unique(high)) == 4
    low_line = _1d_line(low, mask_type)
    high_line = _1d_line(high, mask_type)
    low_transitions = int(np.sum(low_line[1:] != low_line[:-1]))
    high_transitions = int(np.sum(high_line[1:] != high_line[:-1]))
    assert high_transitions > low_transitions
    # 1.0x = one segment per layer; 10.0x = ten segments per layer.
    assert low_transitions == 3  # 4 segments -> 3 boundaries
    assert high_transitions == 39  # 40 segments -> 39 boundaries


@pytest.mark.parametrize("mask_type", ("strips", "bars"))
def test_generate_1d_layout_mask_invert_reverses_assignment(mask_type: str) -> None:
    generate = _1D_MASK_FNS[mask_type]
    base = generate(64, 32, layer_count=4, density=2.0, invert=False)
    inverted = generate(64, 32, layer_count=4, density=2.0, invert=True)
    assert np.array_equal(inverted, (3 - base.astype(np.int64)).astype(np.uint8))


@pytest.mark.parametrize("mask_type", ("strips", "bars"))
def test_generate_1d_layout_mask_rejects_invalid_args(mask_type: str) -> None:
    generate = _1D_MASK_FNS[mask_type]
    with pytest.raises(ValueError, match="width"):
        generate(0, 16, layer_count=2)
    with pytest.raises(ValueError, match="height"):
        generate(16, 0, layer_count=2)
    with pytest.raises(ValueError, match="layer_count"):
        generate(16, 16, layer_count=0)


@pytest.mark.parametrize(
    "mask_type,width,height,lo,hi",
    (("strips", 90, 20, (0, 15), (0, 75)), ("bars", 20, 90, (15, 0), (75, 0))),
)
def test_1d_layout_active_flags_omit_inactive_slot(
    mask_type: str,
    width: int,
    height: int,
    lo: tuple[int, int],
    hi: tuple[int, int],
) -> None:
    """Inactive channels stay unused; neighbors widen to fill the frame."""
    flags = (True, False, True)
    mask = _1D_MASK_FNS[mask_type](
        width, height, layer_count=3, density=1.0, active_flags=flags
    )
    used = set(int(v) for v in np.unique(mask))
    assert used == {0, 2}
    assert 1 not in used
    assert int(mask[lo]) == 0
    assert int(mask[hi]) == 2


@pytest.mark.parametrize(
    "mask_type,width,height",
    (("strips", 64, 16), ("bars", 16, 64)),
)
def test_1d_layout_soft_weights_zero_inactive_channel(
    mask_type: str, width: int, height: int
) -> None:
    flags = (True, False, True)
    weights = _1D_WEIGHT_FNS[mask_type](
        width, height, layer_count=3, density=1.0, active_flags=flags
    )
    assert weights.shape == (height, width, 3)
    assert int(weights[:, :, 1].max()) == 0
    assert int(weights[:, :, 0].max()) > 0
    assert int(weights[:, :, 2].max()) > 0


def test_radial_active_flags_omit_inactive_wedge() -> None:
    flags = (True, False, True, True)
    mask = generate_radial_mask(
        64, 64, layer_count=4, density=1.0, active_flags=flags
    )
    used = set(int(v) for v in np.unique(mask))
    assert 1 not in used
    assert used.issubset({0, 2, 3})


def test_plasma_active_flags_zero_inactive_before_argmax() -> None:
    flags = (True, False, True)
    fields = generate_soft_weight_fields(
        "plasma", 32, 24, 3, density=2.0, seed=7, active_flags=flags
    )
    assert fields.shape == (3, 24, 32)
    assert float(fields[1].max()) == 0.0
    mask = np.argmax(fields, axis=0)
    assert set(int(v) for v in np.unique(mask)).issubset({0, 2})


def test_checker_soft_weights_renormalize_inactive() -> None:
    flags = (True, False, True, True)
    weights = generate_checker_weights(
        48, 48, layer_count=4, density=2.0, active_flags=flags
    )
    assert int(weights[:, :, 1].max()) == 0
    # Remaining channels still cover the frame.
    assert int(weights.sum(axis=2).min()) > 0


def test_generate_radial_mask_shape_and_bounds() -> None:
    mask = generate_radial_mask(64, 48, layer_count=4, density=2.0, invert=False)
    _assert_valid_hard_mask(mask, height=48, width=64, layer_count=4)
    assert len(np.unique(mask)) == 4


def test_generate_radial_mask_invert() -> None:
    base = generate_radial_mask(32, 32, layer_count=3, density=1.5, invert=False)
    inverted = generate_radial_mask(32, 32, layer_count=3, density=1.5, invert=True)
    assert np.array_equal(inverted, (2 - base.astype(np.int64)).astype(np.uint8))


def _radial_sample(mask: np.ndarray, *, dx: float, dy: float) -> int:
    """Sample mask at pixel-space offset from center (dy up, row 0 = bottom)."""
    height, width = mask.shape
    col = int(round(width * 0.5 + dx - 0.5))
    row = int(round(height * 0.5 + dy - 0.5))
    return int(mask[row, col])


def test_generate_radial_two_wedges_are_diagonal() -> None:
    """Two wedges split on a diagonal (not a flat top/bottom split)."""
    mask = generate_radial_mask(128, 128, layer_count=2, density=1.0)
    r = 40.0
    up = _radial_sample(mask, dx=0.0, dy=r)
    down = _radial_sample(mask, dx=0.0, dy=-r)
    left = _radial_sample(mask, dx=-r, dy=0.0)
    right = _radial_sample(mask, dx=r, dy=0.0)
    assert up == right
    assert down == left
    assert up != down


def test_generate_radial_four_wedges_are_diagonal() -> None:
    """Four wedges split on the diagonals (diamond, not axis-aligned plus)."""
    mask = generate_radial_mask(128, 128, layer_count=4, density=1.0)
    r = 40.0
    up = _radial_sample(mask, dx=0.0, dy=r)
    down = _radial_sample(mask, dx=0.0, dy=-r)
    left = _radial_sample(mask, dx=-r, dy=0.0)
    right = _radial_sample(mask, dx=r, dy=0.0)
    # Cardinals are wedge centers after the default rotation; each owns a distinct layer.
    assert len({up, down, left, right}) == 4
    # Near-45 deg sample sits on the boundary between up and right.
    ne = _radial_sample(
        mask, dx=r * math.cos(math.pi / 4), dy=r * math.sin(math.pi / 4)
    )
    assert ne in (up, right)


_FRAME_SIZES = ((960, 540), (1260, 540), (720, 720), (540, 960))


@pytest.mark.parametrize("size", _FRAME_SIZES)
@pytest.mark.parametrize("wedge_count", range(2, 9))
def test_generate_radial_wedges_cover_equal_areas(
    size: tuple[int, int], wedge_count: int
) -> None:
    """Every layer gets the same share of the frame at any aspect ratio."""
    width, height = size
    mask = generate_radial_mask(width, height, layer_count=wedge_count, density=1.0)
    shares = np.bincount(mask.ravel(), minlength=wedge_count) / mask.size
    assert shares == pytest.approx([1.0 / wedge_count] * wedge_count, abs=0.005)


@pytest.mark.parametrize("size", _FRAME_SIZES)
def test_generate_radial_four_wedges_meet_the_corners(size: tuple[int, int]) -> None:
    """Four wedges cut corner to corner, so each owns one whole side."""
    width, height = size
    mask = generate_radial_mask(width, height, layer_count=4, density=1.0)
    sides = [mask[0, 2:-2], mask[-1, 2:-2], mask[2:-2, 0], mask[2:-2, -1]]
    owners = [set(int(v) for v in np.unique(side)) for side in sides]
    assert all(len(owner) == 1 for owner in owners)
    assert len(set.union(*owners)) == 4


def test_generate_radial_odd_frame_centre_is_covered() -> None:
    weights = generate_radial_weights(33, 17, layer_count=3, density=1.0)
    assert int(weights[8, 16].sum()) == 255


def test_generate_checker_mask_shape_and_bounds() -> None:
    mask = generate_checker_mask(80, 60, layer_count=4, density=2.0, invert=False)
    _assert_valid_hard_mask(mask, height=60, width=80, layer_count=4)
    assert len(np.unique(mask)) == 4


@pytest.mark.parametrize("size", _FRAME_SIZES)
@pytest.mark.parametrize("layer_count", range(2, 9))
def test_checker_shares_tiles_evenly(size: tuple[int, int], layer_count: int) -> None:
    """Every layer gets the same number of tiles, and never touches itself."""
    width, height = size
    tile_counts = []
    for density in (1.0, 1.5, 2.0, 3.0, 5.0, 10.0):
        cols, rows = checker_grid_dims(width, height, layer_count, density)
        tile_counts.append(cols * rows)
        # One pixel per tile reads the assignment without rounding at edges.
        mask = generate_checker_mask(
            width, height, layer_count=layer_count, density=density
        )
        xs = ((np.arange(cols) + 0.5) * width / cols).astype(int)
        ys = ((np.arange(rows) + 0.5) * height / rows).astype(int)
        tiles = mask[np.ix_(ys, xs)]
        counts = np.bincount(tiles.ravel(), minlength=layer_count)
        assert set(counts.tolist()) == {cols * rows // layer_count}
        assert np.all(tiles[:, 1:] != tiles[:, :-1])
        assert np.all(tiles[1:] != tiles[:-1])
        if layer_count > 2:
            assert min(cols, rows) >= 2
        tile_aspect = (width / cols) / (height / rows)
        assert 0.35 < tile_aspect < 2.9
    assert tile_counts == sorted(tile_counts)
    assert tile_counts[-1] > tile_counts[0]


def test_checker_grid_ignores_preview_rounding() -> None:
    """A preview a pixel off the project's shape draws the rendered grid."""
    for layer_count in range(2, 9):
        square = checker_grid_dims(1080, 1080, layer_count, 1.0)
        assert checker_grid_dims(719, 720, layer_count, 1.0) == square
        assert checker_grid_dims(720, 719, layer_count, 1.0) == square


def test_generate_checker_mask_density_adds_tiles() -> None:
    low = generate_checker_mask(64, 64, layer_count=4, density=1.0)
    high = generate_checker_mask(64, 64, layer_count=4, density=10.0)
    # Higher density should create more spatial transitions.
    low_h = int(np.sum(low[0, 1:] != low[0, :-1]))
    high_h = int(np.sum(high[0, 1:] != high[0, :-1]))
    low_v = int(np.sum(low[1:, 0] != low[:-1, 0]))
    high_v = int(np.sum(high[1:, 0] != high[:-1, 0]))
    assert high_h + high_v > low_h + low_v


def test_generate_checker_mask_has_2d_variation() -> None:
    """Checker must vary in both axes (not vertical strips)."""
    w, h = 1280, 720
    mask = generate_checker_mask(w, h, layer_count=4, density=2.0)
    rows_identical = all(np.array_equal(mask[i], mask[0]) for i in range(h))
    cols_identical = all(np.array_equal(mask[:, i], mask[:, 0]) for i in range(w))
    assert not rows_identical
    assert not cols_identical


def test_generate_checker_mask_density_changes_grid() -> None:
    w, h = 1280, 720
    low = generate_checker_mask(w, h, layer_count=4, density=1.0)
    high = generate_checker_mask(w, h, layer_count=4, density=10.0)
    low_trans = int(np.sum(low[:, 1:] != low[:, :-1])) + int(
        np.sum(low[1:, :] != low[:-1, :])
    )
    high_trans = int(np.sum(high[:, 1:] != high[:, :-1])) + int(
        np.sum(high[1:, :] != high[:-1, :])
    )
    assert high_trans > low_trans


def test_generate_checker_weights_has_2d_variation() -> None:
    w, h = 1280, 720
    weights = generate_checker_weights(w, h, layer_count=4, density=2.0)
    dominant = np.argmax(weights, axis=2)
    rows_identical = all(np.array_equal(dominant[i], dominant[0]) for i in range(h))
    cols_identical = all(
        np.array_equal(dominant[:, i], dominant[:, 0]) for i in range(w)
    )
    assert not rows_identical
    assert not cols_identical


def _checker_owner_set(mask: np.ndarray) -> set[int]:
    return {int(value) for value in np.unique(mask)}


def test_checker_subdivision_follows_n_active_not_layer_count() -> None:
    """Density 1.0x: tile owners equal active count; 2 -> 3 -> 2 is not sticky."""
    width, height = 128, 72
    two_flags = (True, True, False, False)
    three_flags = (True, True, True, False)
    two = generate_checker_mask(
        width, height, layer_count=4, density=1.0, active_flags=two_flags
    )
    three = generate_checker_mask(
        width, height, layer_count=4, density=1.0, active_flags=three_flags
    )
    two_again = generate_checker_mask(
        width, height, layer_count=4, density=1.0, active_flags=two_flags
    )
    all_four = generate_checker_mask(width, height, layer_count=4, density=1.0)
    assert _checker_owner_set(two) == {0, 1}
    assert _checker_owner_set(three) == {0, 1, 2}
    assert _checker_owner_set(all_four) == {0, 1, 2, 3}
    assert np.array_equal(two, two_again)
    assert not np.array_equal(three, all_four)
    fields_two = generate_soft_weight_fields(
        "checker",
        width,
        height,
        4,
        density=1.0,
        active_flags=two_flags,
        feather_pct=0,
    )
    fields_three = generate_soft_weight_fields(
        "checker",
        width,
        height,
        4,
        density=1.0,
        active_flags=three_flags,
        feather_pct=0,
    )
    fields_two_again = generate_soft_weight_fields(
        "checker",
        width,
        height,
        4,
        density=1.0,
        active_flags=two_flags,
        feather_pct=0,
    )
    assert np.array_equal(np.argmax(fields_two, axis=0), two)
    assert np.array_equal(np.argmax(fields_three, axis=0), three)
    assert np.array_equal(np.argmax(fields_two_again, axis=0), two)
    assert _checker_owner_set(np.argmax(fields_three, axis=0)) == {0, 1, 2}


def test_generate_plasma_mask_shape_bounds_and_seed() -> None:
    a = generate_plasma_mask(48, 36, layer_count=4, density=2.0, seed=7, invert=False)
    b = generate_plasma_mask(48, 36, layer_count=4, density=2.0, seed=7, invert=False)
    c = generate_plasma_mask(48, 36, layer_count=4, density=2.0, seed=8, invert=False)
    _assert_valid_hard_mask(a, height=36, width=48, layer_count=4)
    assert np.array_equal(a, b)
    assert not np.array_equal(a, c)
    assert len(np.unique(a)) >= 2


def test_generate_hard_mask_dispatches_types() -> None:
    for mask_type in SPLIT_PATTERNS:
        mask = generate_hard_mask(
            mask_type, 32, 24, 3, density=1.5, invert=False, seed=1
        )
        _assert_valid_hard_mask(mask, height=24, width=32, layer_count=3)
    assert np.array_equal(
        generate_hard_mask("bars", 24, 32, 3, density=1.5),
        generate_bars_mask(24, 32, 3, density=1.5),
    )


def test_generate_hard_mask_rejects_unknown_type() -> None:
    with pytest.raises(ValueError, match="unknown split pattern"):
        generate_hard_mask("spiral", 16, 16, 2)


def _assert_valid_soft_weights(
    weights: np.ndarray, *, height: int, width: int, layer_count: int
) -> None:
    assert weights.shape == (height, width, layer_count)
    assert weights.dtype == np.uint8
    sums = weights.astype(np.int64).sum(axis=2)
    assert int(sums.min()) >= 254
    assert int(sums.max()) <= 256
    assert float(np.mean(np.abs(sums - 255))) < 1.0


@pytest.mark.parametrize(
    "mask_type,width,height",
    (("strips", 64, 32), ("bars", 32, 64)),
)
def test_generate_1d_layout_weights_shape_and_sum(
    mask_type: str, width: int, height: int
) -> None:
    weights = _1D_WEIGHT_FNS[mask_type](width, height, layer_count=4, density=2.0)
    _assert_valid_soft_weights(weights, height=height, width=width, layer_count=4)
    _assert_1d_invariant(weights, mask_type)


def test_generate_radial_weights_shape_and_sum() -> None:
    weights = generate_radial_weights(48, 36, layer_count=3, density=1.5)
    _assert_valid_soft_weights(weights, height=36, width=48, layer_count=3)


def test_generate_checker_weights_shape_and_sum() -> None:
    weights = generate_checker_weights(40, 40, layer_count=4, density=2.5)
    _assert_valid_soft_weights(weights, height=40, width=40, layer_count=4)


def test_generate_plasma_weights_shape_sum_and_seed() -> None:
    a = generate_plasma_weights(32, 24, layer_count=4, density=2.0, seed=3)
    b = generate_plasma_weights(32, 24, layer_count=4, density=2.0, seed=3)
    c = generate_plasma_weights(32, 24, layer_count=4, density=2.0, seed=4)
    _assert_valid_soft_weights(a, height=24, width=32, layer_count=4)
    assert np.array_equal(a, b)
    assert not np.array_equal(a, c)


def test_generate_soft_weights_dispatches_types() -> None:
    for mask_type in SPLIT_PATTERNS:
        weights = generate_soft_weights(
            mask_type, 24, 16, 3, density=1.5, invert=False, seed=2
        )
        _assert_valid_soft_weights(weights, height=16, width=24, layer_count=3)
    assert np.array_equal(
        generate_soft_weights("bars", 16, 24, 3, density=1.5, feather_pct=50),
        generate_bars_weights(16, 24, 3, density=1.5, feather_pct=50),
    )
    fields = generate_soft_weight_fields(
        "bars", 16, 24, 3, density=1.5, feather_pct=50
    )
    assert fields.shape == (3, 24, 16)
    assert np.array_equal(fields, np.broadcast_to(fields[:, :, :1], fields.shape))


def test_generate_soft_weights_invert_reverses_layers() -> None:
    base = generate_strips_weights(32, 16, layer_count=4, density=2.0, invert=False)
    inverted = generate_strips_weights(32, 16, layer_count=4, density=2.0, invert=True)
    assert np.array_equal(inverted, base[:, :, ::-1])


@pytest.mark.parametrize("mask_type", SPLIT_PATTERNS)
@pytest.mark.parametrize(
    "flags",
    [(False, True, True), (True, True, False), (False, False, True, True)],
)
def test_invert_gives_no_region_to_an_inactive_layer(
    mask_type: str, flags: tuple[bool, ...]
) -> None:
    count = len(flags)
    active = {index for index, flag in enumerate(flags) if flag}
    kwargs = {"density": 2.0, "invert": True, "active_flags": flags}
    hard = generate_hard_mask(mask_type, 96, 54, count, **kwargs)
    assert set(np.unique(hard).tolist()) == active
    weights = generate_soft_weights(mask_type, 96, 54, count, **kwargs)
    assert set(np.flatnonzero(weights.any(axis=(0, 1))).tolist()) == active
    fields = generate_soft_weight_fields(mask_type, 96, 54, count, **kwargs)
    assert set(np.flatnonzero(fields.any(axis=(1, 2))).tolist()) == active
    if mask_type in ("strips", "bars", "radial"):
        layout = hard_layout_1d(mask_type, flags, 2.0, True)
        assert layout.occupied_slots() == active


@pytest.mark.parametrize("mask_type", ("strips", "bars", "radial", "checker"))
def test_invert_reverses_the_active_layers(mask_type: str) -> None:
    flags = (False, True, True)
    base = generate_hard_mask(mask_type, 96, 54, 3, active_flags=flags)
    inverted = generate_hard_mask(
        mask_type, 96, 54, 3, active_flags=flags, invert=True
    )
    assert np.array_equal(inverted, 3 - base)


def test_generate_soft_weights_rejects_unknown_type() -> None:
    with pytest.raises(ValueError, match="unknown split pattern"):
        generate_soft_weights("spiral", 16, 16, 2)


def test_parse_split_defaults() -> None:
    render = parse_render_section({"render": {"layout": {}}})
    assert render is not None
    assert render.layout is not None
    assert render.layout.mode == DEFAULT_RENDER_LAYOUT_MODE
    assert render.layout.pattern == DEFAULT_RENDER_LAYOUT_PATTERN
    assert render.layout.feather_pct == DEFAULT_RENDER_LAYOUT_FEATHER_PCT
    assert render.layout.density == DEFAULT_RENDER_LAYOUT_DENSITY
    assert render.layout.invert is DEFAULT_RENDER_LAYOUT_INVERT
    assert render.layout.transition == DEFAULT_RENDER_LAYOUT_TRANSITION
    assert render.layout.seed == DEFAULT_RENDER_LAYOUT_SEED
    assert render.layout.locked is False


def test_parse_split_explicit() -> None:
    render = parse_render_section(
        {
            "render": {
                "layout": {
                    "mode": "split",
                    "pattern": "plasma",
                    "feather_pct": 100,
                    "density": 2.5,
                    "invert": True,
                    "transition_unit": "seconds",
                    "transition": 1.5,
                    "seed": 42,
                    "locked": True,
                }
            }
        }
    )
    assert render is not None
    assert render.layout is not None
    assert render.layout.mode == "split"
    assert render.layout.pattern == "plasma"
    assert render.layout.feather_pct == 100
    assert render.layout.density == 2.5
    assert render.layout.invert is True
    assert render.layout.transition == 1.5
    assert render.layout.transition_unit == "seconds"
    assert render.layout.seed == 42
    assert render.layout.locked is True


def test_parse_split_clamps_density() -> None:
    high = parse_render_section(
        {"render": {"layout": {"density": 12.0}}}
    )
    assert high is not None
    assert high.layout is not None
    assert high.layout.density == 10.0
    low = parse_render_section(
        {"render": {"layout": {"density": 0.5}}}
    )
    assert low is not None
    assert low.layout is not None
    assert low.layout.density == 1.0


def test_parse_split_clamps_transition() -> None:
    high = parse_render_section(
        {"render": {"layout": {"transition_unit": "seconds", "transition": 9.0}}}
    )
    assert high is not None
    assert high.layout is not None
    assert high.layout.transition == 5.0
    # In beats or bars the transition takes the nearest step.
    beats = parse_render_section(
        {"render": {"layout": {"transition_unit": "beats", "transition": 0.3}}}
    )
    assert beats is not None and beats.layout is not None
    assert beats.layout.transition == 0.25
    bars = parse_render_section(
        {"render": {"layout": {"transition_unit": "bars", "transition": 9.0}}}
    )
    assert bars is not None and bars.layout is not None
    assert bars.layout.transition == 4.0
    with pytest.raises(ValueError, match="transition_unit"):
        parse_render_section(
            {"render": {"layout": {"transition_unit": "minutes"}}}
        )
    with pytest.raises(ValueError, match="non-negative"):
        parse_render_section(
            {"render": {"layout": {"transition": -1.0}}}
        )


def test_parse_split_accepts_all_types() -> None:
    for mask_type in SPLIT_PATTERNS:
        render = parse_render_section(
            {"render": {"layout": {"pattern": mask_type}}}
        )
        assert render is not None
        assert render.layout is not None
        assert render.layout.pattern == mask_type


def test_parse_split_density_defaults_by_pattern() -> None:
    def density(layout: dict[str, object]) -> float:
        render = parse_render_section({"render": {"layout": layout}})
        assert render is not None
        assert render.layout is not None
        return render.layout.density

    assert density({"pattern": "plasma"}) == 5.0
    assert density({"pattern": "checker"}) == 1.0
    assert density({"pattern": "plasma", "density": 1.0}) == 1.0


def test_parse_split_rejects_unknown_type() -> None:
    with pytest.raises(ValueError, match="layout.pattern"):
        parse_render_section({"render": {"layout": {"pattern": "spiral"}}})


def test_parse_layout_rejects_unknown_mode() -> None:
    with pytest.raises(ValueError, match="layout.mode"):
        parse_render_section({"render": {"layout": {"mode": "soft"}}})


def test_parse_render_ignores_a_pattern_mask_block() -> None:
    render = parse_render_section(
        {"render": {"pattern_mask": {"enabled": True, "type": "plasma"}}}
    )
    assert render is not None
    assert render.layout is None


def test_parse_split_clamps_feather() -> None:
    high = parse_render_section(
        {"render": {"layout": {"feather_pct": 140}}}
    )
    assert high is not None
    assert high.layout is not None
    assert high.layout.feather_pct == 100
    low = parse_render_section(
        {"render": {"layout": {"feather_pct": -10}}}
    )
    assert low is not None
    assert low.layout is not None
    assert low.layout.feather_pct == 0


def test_persist_layout_round_trip() -> None:
    render = parse_render_section(
        {
            "render": {
                "fps": 24,
                "layout": {
                    "mode": "split",
                    "pattern": "radial",
                    "feather_pct": 0,
                    "density": 2.5,
                    "invert": True,
                    "transition_unit": "seconds",
                    "transition": 0.8,
                    "seed": 99,
                    "split_blend_mode": "cover",
                    "split_opacity_pct": 70,
                    "locked": True,
                },
            }
        }
    )
    assert render is not None
    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=Path("/tmp"), texture_paths=()),
        layers={},
        editor=EditorConfig(),
        config_path=Path("/tmp/cleave-viz.yaml"),
        user_config_path=user_config_path(),
        render=render,
    )
    session = TuningSession(layer_order=[])
    session.layout = layout_runtime_from_cfg(cfg)
    payload = persist_render(PersistCtx(cfg=cfg, session=session, cfg_dir=None))
    assert {
        k: v for k, v in payload["layout"].items() if k not in ("highlight_rolloff", "chroma_boost", "limiter")
    } == {
        "mode": "split",
        "locked": True,
        "pattern": "radial",
        "density": 2.5,
        "feather_pct": 0,
        "invert": True,
        "transition_unit": "seconds",
        "transition": 0.8,
        "seed": 99,
        "split_blend_mode": "cover",
        "split_opacity_pct": 70,
        "washout_guards": True,
    }
    round_trip = parse_render_section({"render": payload})
    assert round_trip is not None
    assert round_trip.layout == RenderLayoutConfig(
        mode="split",
        pattern="radial",
        density=2.5,
        feather_pct=0,
        invert=True,
        seed=99,
        transition=0.8,
        transition_unit="seconds",
        split_blend_mode="cover",
        split_opacity_pct=70,
        locked=True,
    )


def test_layout_runtime_from_cfg_defaults() -> None:
    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=Path("/tmp"), texture_paths=()),
        layers={},
        editor=EditorConfig(),
        config_path=Path("/tmp/cleave-viz.yaml"),
        user_config_path=user_config_path(),
        render=RenderConfig(),
    )
    runtime = layout_runtime_from_cfg(cfg)
    assert runtime == default_layout_runtime()
    assert runtime.mode == "stack"
    assert runtime.pattern == "strips"
    assert runtime.feather_pct == 40
    assert runtime.density == DEFAULT_RENDER_LAYOUT_DENSITY
    assert runtime.seed == 0


def _overlap_pixel_count(weights: np.ndarray) -> int:
    """Count pixels where more than one layer has a non-zero weight."""
    return int(np.sum(np.count_nonzero(weights, axis=2) > 1))


@pytest.mark.parametrize(
    "mask_type,width,height",
    (("strips", 80, 16), ("bars", 16, 80)),
)
def test_1d_layout_feather_zero_has_no_two_layer_mix(
    mask_type: str, width: int, height: int
) -> None:
    weights = _1D_WEIGHT_FNS[mask_type](
        width, height, layer_count=2, density=1.0, feather_pct=0
    )
    _assert_valid_soft_weights(weights, height=height, width=width, layer_count=2)
    assert _overlap_pixel_count(weights) == 0


@pytest.mark.parametrize(
    "mask_type,width,height",
    (("strips", 64, 16), ("bars", 16, 64)),
)
def test_1d_layout_feather_100_matches_default_soft(
    mask_type: str, width: int, height: int
) -> None:
    generate = _1D_WEIGHT_FNS[mask_type]
    current = generate(width, height, layer_count=2, density=1.0)
    full = generate(width, height, layer_count=2, density=1.0, feather_pct=100)
    assert np.array_equal(current, full)
    assert _overlap_pixel_count(full) > 0


@pytest.mark.parametrize(
    "mask_type,width,height",
    (("strips", 80, 16), ("bars", 16, 80)),
)
def test_1d_layout_feather_mid_narrower_overlap_than_100(
    mask_type: str, width: int, height: int
) -> None:
    generate = _1D_WEIGHT_FNS[mask_type]
    mid = generate(width, height, layer_count=2, density=1.0, feather_pct=50)
    full = generate(width, height, layer_count=2, density=1.0, feather_pct=100)
    mid_overlap = _overlap_pixel_count(mid)
    full_overlap = _overlap_pixel_count(full)
    assert mid_overlap > 0
    assert mid_overlap < full_overlap


def test_radial_feather_zero_has_no_two_layer_mix() -> None:
    weights = generate_radial_weights(
        48, 48, layer_count=2, density=1.0, feather_pct=0
    )
    _assert_valid_soft_weights(weights, height=48, width=48, layer_count=2)
    assert _overlap_pixel_count(weights) == 0


def test_checker_feather_zero_has_no_two_layer_mix() -> None:
    weights = generate_checker_weights(
        40, 40, layer_count=2, density=1.0, feather_pct=0
    )
    _assert_valid_soft_weights(weights, height=40, width=40, layer_count=2)
    assert _overlap_pixel_count(weights) == 0


def test_plasma_feather_100_matches_default_soft() -> None:
    current = generate_plasma_weights(32, 24, layer_count=3, density=2.0, seed=5)
    full = generate_plasma_weights(
        32, 24, layer_count=3, density=2.0, seed=5, feather_pct=100
    )
    assert np.array_equal(current, full)


def test_plasma_feather_low_approaches_argmax() -> None:
    hard = generate_plasma_mask(32, 24, layer_count=3, density=2.0, seed=5)
    low = generate_plasma_weights(
        32, 24, layer_count=3, density=2.0, seed=5, feather_pct=1
    )
    winner = np.argmax(low, axis=2).astype(np.uint8)
    assert float(np.mean(winner == hard)) > 0.95


def _rasterize_lerp(
    mask_type: str,
    old_flags: tuple[bool, ...],
    new_flags: tuple[bool, ...],
    t: float,
    *,
    width: int,
    height: int,
    density: float = 1.0,
    invert: bool = False,
) -> np.ndarray:
    old = hard_layout_1d(mask_type, old_flags, density, invert)
    new = hard_layout_1d(mask_type, new_flags, density, invert)
    return rasterize_hard_layout_1d(
        lerp_hard_layout_1d(old, new, t), width, height, mask_type
    )


def _strip_run_count(row: np.ndarray, layer: int) -> int:
    on = row == layer
    entered = int(on[0]) + int(np.sum(on[1:] & ~on[:-1]))
    return entered


@pytest.mark.parametrize(
    "mask_type,width,height",
    (("strips", 120, 16), ("bars", 16, 120)),
)
def test_hard_layout_1d_two_to_three_moves_before_half(
    mask_type: str, width: int, height: int
) -> None:
    old_flags = (True, True, False)
    new_flags = (True, True, True)
    at_0 = _rasterize_lerp(
        mask_type, old_flags, new_flags, 0.0, width=width, height=height
    )
    at_25 = _rasterize_lerp(
        mask_type, old_flags, new_flags, 0.25, width=width, height=height
    )
    assert not np.array_equal(at_25, at_0)
    far_0 = _1d_line(at_0, mask_type)[-1]
    far_25 = _1d_line(at_25, mask_type)[-1]
    assert int(far_0) == 1
    assert int(far_25) == 2
    assert 2 in set(int(v) for v in np.unique(at_25))


@pytest.mark.parametrize(
    "mask_type,width,height",
    (("strips", 120, 12), ("bars", 12, 120)),
)
def test_hard_layout_1d_territories_stay_contiguous(
    mask_type: str, width: int, height: int
) -> None:
    old_flags = (True, True, False)
    new_flags = (True, True, True)
    for density in (1.0, 2.0):
        old = hard_layout_1d(mask_type, old_flags, density, False)
        new = hard_layout_1d(mask_type, new_flags, density, False)
        layout = lerp_hard_layout_1d(old, new, 0.25)
        mask = rasterize_hard_layout_1d(layout, width, height, mask_type)
        _assert_1d_invariant(mask, mask_type)
        line = _1d_line(mask, mask_type)
        for layer in (0, 1, 2):
            interval_count = sum(
                1
                for index, owner in enumerate(layout.layers)
                if owner == layer and layout.cuts[index + 1] > layout.cuts[index]
            )
            assert _strip_run_count(line, layer) == interval_count


def test_hard_layout_endpoints_match_generators() -> None:
    cases = (
        ("strips", (True, True, False), (True, True, True), 1.0, False),
        ("strips", (True, True, False), (True, True, True), 1.0, True),
        ("strips", (True, True, False), (True, True, True), 2.0, False),
        ("bars", (True, True, False), (True, True, True), 1.0, False),
        ("bars", (True, True, False), (True, True, True), 1.0, True),
        ("bars", (True, True, False), (True, True, True), 2.0, False),
        ("radial", (True, True, False), (True, True, True), 1.0, False),
        ("radial", (True, True, False), (True, True, True), 1.0, True),
        ("radial", (True, False, True, True), (True, True, True, True), 2.0, False),
    )
    width, height = 64, 48
    generators = {
        "strips": generate_strips_mask,
        "bars": generate_bars_mask,
        "radial": generate_radial_mask,
    }
    for mask_type, old_flags, new_flags, density, invert in cases:
        layer_count = len(old_flags)
        generate = generators[mask_type]
        expected_old = generate(
            width,
            height,
            layer_count,
            density=density,
            invert=invert,
            active_flags=old_flags,
        )
        expected_new = generate(
            width,
            height,
            layer_count,
            density=density,
            invert=invert,
            active_flags=new_flags,
        )
        at_0 = _rasterize_lerp(
            mask_type,
            old_flags,
            new_flags,
            0.0,
            width=width,
            height=height,
            density=density,
            invert=invert,
        )
        at_1 = _rasterize_lerp(
            mask_type,
            old_flags,
            new_flags,
            1.0,
            width=width,
            height=height,
            density=density,
            invert=invert,
        )
        static_old = rasterize_hard_layout_1d(
            hard_layout_1d(mask_type, old_flags, density, invert),
            width,
            height,
            mask_type,
        )
        static_new = rasterize_hard_layout_1d(
            hard_layout_1d(mask_type, new_flags, density, invert),
            width,
            height,
            mask_type,
        )
        assert np.array_equal(static_old, expected_old)
        assert np.array_equal(static_new, expected_new)
        assert np.array_equal(at_0, expected_old)
        assert np.array_equal(at_1, expected_new)


@pytest.mark.parametrize(
    "mask_type,width,height",
    (("strips", 120, 8), ("bars", 8, 120)),
)
def test_hard_layout_identity_swap_shrinks_then_grows(
    mask_type: str, width: int, height: int
) -> None:
    """Same-count swap 0,1 -> 0,2: B shrinks and C grows in that band."""
    old_flags = (True, True, False)
    new_flags = (True, False, True)
    generate = _1D_MASK_FNS[mask_type]
    at_0 = _rasterize_lerp(
        mask_type, old_flags, new_flags, 0.0, width=width, height=height
    )
    at_25 = _rasterize_lerp(
        mask_type, old_flags, new_flags, 0.25, width=width, height=height
    )
    at_1 = _rasterize_lerp(
        mask_type, old_flags, new_flags, 1.0, width=width, height=height
    )
    assert np.array_equal(
        at_0,
        generate(width, height, 3, density=1.0, active_flags=old_flags),
    )
    assert np.array_equal(
        at_1,
        generate(width, height, 3, density=1.0, active_flags=new_flags),
    )
    line_25 = _1d_line(at_25, mask_type)
    line_0 = _1d_line(at_0, mask_type)
    assert int(line_25[20]) == 0
    assert int(line_25[70]) == 1
    assert int(line_25[115]) == 2
    assert int(line_0[115]) == 1
    assert _strip_run_count(line_25, 1) == 1
    assert _strip_run_count(line_25, 2) == 1


def _soft_layout_lerp_fields(
    mask_type: str,
    old_flags: tuple[bool, ...],
    new_flags: tuple[bool, ...],
    t: float,
    *,
    width: int,
    height: int,
    density: float = 1.0,
    invert: bool = False,
    feather_pct: int = 50,
) -> np.ndarray:
    old = hard_layout_1d(mask_type, old_flags, density, invert)
    new = hard_layout_1d(mask_type, new_flags, density, invert)
    return rasterize_soft_layout_1d(
        lerp_hard_layout_1d(old, new, t),
        width,
        height,
        len(old_flags),
        feather_pct,
    )


def test_soft_layout_endpoints_match_generators() -> None:
    cases = (
        ("strips", (True, True, False), (True, True, True), 1.0, False, 50),
        ("strips", (True, True, False), (True, True, True), 1.0, True, 100),
        ("strips", (True, True, False), (True, True, True), 2.0, False, 100),
        ("bars", (True, True, False), (True, True, True), 1.0, False, 50),
        ("bars", (True, True, False), (True, True, True), 1.0, True, 100),
        ("bars", (True, True, False), (True, True, True), 2.0, False, 100),
        ("radial", (True, True, False), (True, True, True), 1.0, False, 50),
        ("radial", (True, True, False), (True, True, True), 1.0, True, 100),
        ("radial", (True, False, True, True), (True, True, True, True), 2.0, False, 100),
    )
    width, height = 64, 48
    for mask_type, old_flags, new_flags, density, invert, feather_pct in cases:
        layer_count = len(old_flags)
        expected_old = generate_soft_weight_fields(
            mask_type,
            width,
            height,
            layer_count,
            density=density,
            invert=invert,
            active_flags=old_flags,
            feather_pct=feather_pct,
        )
        expected_new = generate_soft_weight_fields(
            mask_type,
            width,
            height,
            layer_count,
            density=density,
            invert=invert,
            active_flags=new_flags,
            feather_pct=feather_pct,
        )
        at_0 = _soft_layout_lerp_fields(
            mask_type,
            old_flags,
            new_flags,
            0.0,
            width=width,
            height=height,
            density=density,
            invert=invert,
            feather_pct=feather_pct,
        )
        at_1 = _soft_layout_lerp_fields(
            mask_type,
            old_flags,
            new_flags,
            1.0,
            width=width,
            height=height,
            density=density,
            invert=invert,
            feather_pct=feather_pct,
        )
        np.testing.assert_allclose(at_0, expected_old, atol=1e-12, rtol=1e-12)
        np.testing.assert_allclose(at_1, expected_new, atol=1e-12, rtol=1e-12)


@pytest.mark.parametrize(
    "mask_type,width,height",
    (("strips", 120, 16), ("bars", 16, 120)),
)
def test_soft_layout_1d_two_to_three_moves_before_half(
    mask_type: str, width: int, height: int
) -> None:
    old_flags = (True, True, False)
    new_flags = (True, True, True)
    at_0 = _soft_layout_lerp_fields(
        mask_type, old_flags, new_flags, 0.0, width=width, height=height, feather_pct=50
    )
    at_25 = _soft_layout_lerp_fields(
        mask_type, old_flags, new_flags, 0.25, width=width, height=height, feather_pct=50
    )
    if _1d_axis(mask_type) == "x":
        far_new_0 = at_0[2, 0, -1]
        far_new_25 = at_25[2, 0, -1]
        far_old_25 = at_25[1, 0, -1]
        near_keep = at_25[0, 0, 0]
        near_new = at_25[2, 0, 0]
        sixth_new = at_25[2, 0, width // 6]
        sixth_keep = at_25[0, 0, width // 6]
    else:
        far_new_0 = at_0[2, -1, 0]
        far_new_25 = at_25[2, -1, 0]
        far_old_25 = at_25[1, -1, 0]
        near_keep = at_25[0, 0, 0]
        near_new = at_25[2, 0, 0]
        sixth_new = at_25[2, height // 6, 0]
        sixth_keep = at_25[0, height // 6, 0]
    assert far_new_25 > far_new_0
    assert far_new_25 > far_old_25
    assert near_keep > near_new
    assert sixth_new < sixth_keep
    assert not np.allclose(at_25, at_0)


def test_split_blend_and_opacity_are_checked() -> None:
    from cleave.config_schema.render import clamp_split_opacity_pct

    assert [clamp_split_opacity_pct(value) for value in (-5, 40, 250)] == [0, 40, 100]
    layout = parse_render_section({"render": {"fps": 24, "layout": {}}}).layout
    assert (layout.split_blend_mode, layout.split_opacity_pct) == ("solid", 100)
    with pytest.raises((ValueError, SystemExit)):
        parse_render_section({"render": {"layout": {"split_blend_mode": "sparkle"}}})
