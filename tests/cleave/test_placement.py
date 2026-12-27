"""Placement box geometry, config parsing, and saving."""

from __future__ import annotations

import pytest

from cleave.config_schema.layers import (
    DEFAULT_LAYER_PLACEMENT,
    _parse_placement,
    _persist_placement,
)
from cleave.placement import (
    FULL_FRAME,
    PLACEMENT_SAFE_MARGIN,
    PLACEMENT_SPOTS,
    Placement,
    PlacementSpot,
    box_pixels,
    clamp_placement,
    edge_softness_pixels,
    nearest_anchor,
    placement_at_spot,
)

QUARTER = Placement(0.5, 0.5, 0.25, 0.25)


def test_full_frame_covers_every_pixel() -> None:
    for size in ((1920, 1080), (1081, 607), (1, 1)):
        assert box_pixels(FULL_FRAME, *size) == (0, 0, *size)


def test_box_pixels_agree_between_frame_sizes() -> None:
    box = Placement(0.2, 0.8, 0.25, 0.25)
    small = box_pixels(box, 1920, 1080)
    assert small == (144, 729, 480, 270)
    assert box_pixels(box, 3840, 2160) == tuple(2 * v for v in small)


def test_a_box_may_hang_off_the_frame() -> None:
    assert box_pixels(Placement(0.0, 1.0, 0.5, 0.5), 100, 100) == (-25, 75, 50, 50)


def test_clamp_keeps_the_centre_on_the_frame_and_the_size_in_range() -> None:
    assert clamp_placement(Placement(-1.0, 2.0, 0.0, 9.0)) == Placement(0.0, 1.0, 0.05, 1.0)


@pytest.mark.parametrize(
    ("spot", "x", "y"),
    [
        ("top-left", 0.175, 0.175),
        ("top", 0.5, 0.175),
        ("top-right", 0.825, 0.175),
        ("left", 0.175, 0.5),
        ("bottom-left", 0.175, 0.825),
        ("bottom-right", 0.825, 0.825),
        ("centre", 0.5, 0.5),
    ],
)
def test_spots_move_the_box_and_keep_its_size(
    spot: PlacementSpot, x: float, y: float
) -> None:
    assert PLACEMENT_SAFE_MARGIN == 0.05
    start = Placement(0.3, 0.9, 0.25, 0.25)
    assert placement_at_spot(start, spot) == Placement(x, y, 0.25, 0.25)


def test_a_box_too_big_for_the_margin_stays_on_the_frame_at_a_corner() -> None:
    assert placement_at_spot(FULL_FRAME, "top-left") == FULL_FRAME
    wide = placement_at_spot(Placement(0.5, 0.5, 0.96, 0.25), "bottom-right")
    assert wide == Placement(0.5, 0.825, 0.96, 0.25)


def test_edge_softness_reaches_the_middle_of_the_shorter_side() -> None:
    assert edge_softness_pixels(0.0, 200, 100) == 0.0
    assert edge_softness_pixels(0.5, 200, 100) == 25.0
    assert edge_softness_pixels(1.0, 200, 100) == 50.0


def test_config_defaults_to_the_full_frame() -> None:
    assert _parse_placement("layer_1", {}) == (False, DEFAULT_LAYER_PLACEMENT, 0)
    assert _persist_placement(False, DEFAULT_LAYER_PLACEMENT, 0) is None


@pytest.mark.parametrize("placed", [True, False])
def test_config_round_trip_keeps_the_box(placed: bool) -> None:
    state = (placed, Placement(0.825, 0.175, 0.25, 0.3), 12)
    saved = _persist_placement(*state)
    assert _parse_placement("layer_1", {"placement": saved}) == state


def test_config_clamps_and_rejects() -> None:
    raw = {"placement": {"placed": True, "x": 3, "width": 0.001, "edge_softness": 400}}
    assert _parse_placement("layer_1", raw) == (True, Placement(1.0, 0.5, 0.05, 0.5), 100)
    with pytest.raises(ValueError, match="layers.layer_1.placement.x"):
        _parse_placement("layer_1", {"placement": {"x": "left"}})


@pytest.mark.parametrize("spot", PLACEMENT_SPOTS)
def test_a_box_on_a_spot_is_nearest_that_anchor(spot: PlacementSpot) -> None:
    assert nearest_anchor(placement_at_spot(QUARTER, spot)) == spot


def test_a_box_over_an_edge_or_across_the_frame_has_an_anchor() -> None:
    assert nearest_anchor(Placement(0.0, 1.0, 0.4, 0.4)) == "bottom-left"
    assert nearest_anchor(Placement(0.5, 0.1, 1.2, 0.1)) == "top"
