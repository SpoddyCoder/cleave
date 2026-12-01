"""The colour blend maths, on its NumPy reference."""

from __future__ import annotations

import numpy as np
import pytest

from tests.support.colour_blend import (
    colour_blend,
    hsv_saturation,
    oklab_hue,
    screen,
)

RED = (1.0, 0.1, 0.1)
TEAL = (0.05, 0.55, 0.55)
BLACK = (0.0, 0.0, 0.0)


@pytest.mark.parametrize("variant", [0, 1])
@pytest.mark.parametrize("rgb", [RED, TEAL, (0.4, 0.2, 0.7), (0.5, 0.5, 0.5)])
def test_lone_layer_over_black_keeps_its_colour(variant: int, rgb) -> None:
    assert colour_blend(BLACK, rgb, variant=variant) == pytest.approx(rgb, abs=1e-6)


@pytest.mark.parametrize("variant", [0, 1])
def test_black_layer_leaves_content(variant: int) -> None:
    assert colour_blend(RED, BLACK, variant=variant) == pytest.approx(RED, abs=1e-6)


def test_overlap_keeps_more_saturation_than_black_key() -> None:
    blended = colour_blend(RED, TEAL)
    keyed = screen(RED, TEAL)
    assert hsv_saturation(blended) > hsv_saturation(keyed) + 0.1


LUMA = np.array([0.2126, 0.7152, 0.0722])


def test_overlap_still_brightens() -> None:
    blended = colour_blend(RED, TEAL)
    assert float(blended @ LUMA) > max(float(np.array(RED) @ LUMA), float(np.array(TEAL) @ LUMA))


def test_overlap_is_no_brighter_than_black_key() -> None:
    assert float(colour_blend(RED, TEAL) @ LUMA) <= float(screen(RED, TEAL) @ LUMA)


def test_vivid_layer_leads_a_pale_one() -> None:
    pale = (0.6, 0.55, 0.6)
    blended = colour_blend(pale, RED)
    assert oklab_hue(blended) == pytest.approx(oklab_hue(RED), abs=0.05)


def test_equal_complementary_layers_keep_chroma() -> None:
    blue = (0.1, 0.1, 1.0)
    yellow = (0.9, 0.9, 0.1)
    blended = colour_blend(blue, yellow)
    assert hsv_saturation(blended) > 0.3


def test_lighter_colour_takes_lighter_layers_hue() -> None:
    dim_red = (0.5, 0.05, 0.05)
    blended = colour_blend(dim_red, TEAL, variant=1)
    assert oklab_hue(blended) == pytest.approx(oklab_hue(TEAL), abs=0.05)
