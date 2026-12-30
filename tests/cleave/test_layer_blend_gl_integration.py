"""OpenGL integration: the per-channel layer blend modes on real stack pixels."""

from __future__ import annotations

import numpy as np
import pytest

from cleave.gl_color_format import RGBA16F

pygame = pytest.importorskip("pygame")

from cleave.layer_composite import LayerCompositeRequest  # noqa: E402
from tests.cleave.test_colour_blend_gl_integration import (  # noqa: E402
    TWO_STEPS,
    _composite,
    _pixel,
    _solid_layer,
    gl_context,  # noqa: F401
)

GREY = (0.6, 0.4, 0.2)
TOP = (0.5, 0.5, 0.5)


def _stack(gl_context, mode: str, *, opacity: float = 1.0) -> np.ndarray:
    comp, pp = gl_context
    bottom = _solid_layer(comp, "a", GREY, "screen")
    top = _solid_layer(comp, "b", TOP, mode)
    top.opacity = opacity
    _composite(comp, pp, [bottom, top])
    return _pixel(comp)


def test_screen(gl_context) -> None:
    expected = [s + d * (1.0 - s) for s, d in zip(TOP, GREY)]
    assert _stack(gl_context, "screen") == pytest.approx(expected, abs=TWO_STEPS)


def test_screen_keeps_bright_below_under_black(gl_context) -> None:
    comp, pp = gl_context
    bottom = _solid_layer(comp, "a", (1.0, 1.0, 1.0), "screen")
    top = _solid_layer(comp, "b", (0.0, 0.0, 0.0), "screen")
    _composite(comp, pp, [bottom, top])
    assert _pixel(comp) == pytest.approx((1.0, 1.0, 1.0), abs=TWO_STEPS)


def test_add(gl_context) -> None:
    expected = np.clip(np.add(TOP, GREY) * 1.0, 0.0, 1.0)
    assert _stack(gl_context, "add") == pytest.approx(expected, abs=TWO_STEPS)


def test_add_scales_by_opacity(gl_context) -> None:
    expected = np.clip(np.multiply(TOP, 0.5) + GREY, 0.0, 1.0)
    assert _stack(gl_context, "add", opacity=0.5) == pytest.approx(expected, abs=TWO_STEPS)


def test_lighten(gl_context) -> None:
    expected = np.maximum(TOP, GREY)
    assert _stack(gl_context, "lighten") == pytest.approx(expected, abs=TWO_STEPS)


def test_multiply(gl_context) -> None:
    expected = np.multiply(TOP, GREY)
    assert _stack(gl_context, "multiply") == pytest.approx(expected, abs=TWO_STEPS)


def test_multiply_at_zero_opacity_leaves_below_untouched(gl_context) -> None:
    comp, pp = gl_context
    bottom = _solid_layer(comp, "a", GREY, "screen")
    top = _solid_layer(comp, "b", (0.0, 0.0, 0.0), "multiply")
    top.opacity = 0.001
    _composite(comp, pp, [bottom, top])
    assert _pixel(comp) == pytest.approx(GREY, abs=TWO_STEPS)


def test_multiply_at_half_opacity_fades_toward_below(gl_context) -> None:
    expected = [d * (1.0 - 0.5 + 0.5 * s) for s, d in zip(TOP, GREY)]
    assert _stack(gl_context, "multiply", opacity=0.5) == pytest.approx(
        expected, abs=TWO_STEPS
    )


def test_difference(gl_context) -> None:
    expected = [s + d - 2.0 * s * d for s, d in zip(TOP, GREY)]
    assert _stack(gl_context, "difference") == pytest.approx(expected, abs=TWO_STEPS)


WHITE = (1.0, 1.0, 1.0)


def _cover(gl_context, rgb, below, *, opacity: float = 1.0) -> np.ndarray:
    comp, pp = gl_context
    bottom = _solid_layer(comp, "a", below, "screen")
    top = _solid_layer(comp, "b", rgb, "cover")
    top.opacity = opacity
    _composite(comp, pp, [bottom, top])
    return _pixel(comp)


@pytest.mark.parametrize("below", [WHITE, GREY])
def test_cover_shows_what_is_behind_its_black(gl_context, below) -> None:
    assert _cover(gl_context, (0.0, 0.0, 0.0), below) == pytest.approx(below, abs=TWO_STEPS)


@pytest.mark.parametrize("rgb", [TOP, (0.8, 0.8, 0.8), (0.0, 0.1, 0.6)])
def test_cover_hides_white_behind_mid_grey_and_brighter(gl_context, rgb) -> None:
    assert _cover(gl_context, rgb, WHITE) == pytest.approx(rgb, abs=TWO_STEPS)


def test_cover_rises_smoothly_between(gl_context) -> None:
    # Halfway to full cover, smoothstep gives a half.
    assert _cover(gl_context, (0.25, 0.1, 0.0), WHITE) == pytest.approx(
        (0.75, 0.6, 0.5), abs=TWO_STEPS
    )


def test_cover_over_black_keeps_its_own_colour(gl_context) -> None:
    assert _cover(gl_context, GREY, (0.0, 0.0, 0.0)) == pytest.approx(GREY, abs=TWO_STEPS)


def test_cover_at_zero_opacity_leaves_below_untouched(gl_context) -> None:
    for opacity in (0.0, 0.001):
        assert _cover(gl_context, WHITE, GREY, opacity=opacity) == pytest.approx(
            GREY, abs=TWO_STEPS
        )


def test_cover_applies_the_tint(gl_context) -> None:
    comp, pp = gl_context
    bottom = _solid_layer(comp, "a", WHITE, "screen")
    top = _solid_layer(comp, "b", (0.8, 0.8, 0.8), "cover")
    top.hue_rgb = (1.0, 0.25, 0.25)
    top.hue_mix = 1.0
    _composite(comp, pp, [bottom, top])
    assert _pixel(comp) == pytest.approx((0.8, 0.2, 0.2), abs=TWO_STEPS)


def test_cover_stops_at_full_past_white(gl_context) -> None:
    comp, pp = gl_context
    comp.set_color_format(RGBA16F)
    pp.set_color_format(RGBA16F)
    assert _cover(gl_context, (3.0, 1.0, 0.0), WHITE) == pytest.approx(
        (3.0, 1.0, 0.0), abs=1e-2
    )


def test_layers_over_cover_draw_as_usual(gl_context) -> None:
    comp, pp = gl_context
    bottom = _solid_layer(comp, "a", WHITE, "screen")
    middle = _solid_layer(comp, "b", GREY, "cover")
    top = _solid_layer(comp, "c", TOP, "multiply")
    _composite(comp, pp, [bottom, middle, top])
    assert _pixel(comp) == pytest.approx(np.multiply(GREY, TOP), abs=TWO_STEPS)


def test_cover_draws_as_screen_without_a_shader_blend(gl_context) -> None:
    comp, _ = gl_context
    bottom = _solid_layer(comp, "a", GREY, "screen")
    top = _solid_layer(comp, "b", TOP, "cover")
    comp.composite(
        LayerCompositeRequest(
            target_fbo_id=comp.content_fbo_id,
            layers=[top, bottom],
            color_format=comp.color_format,
        )
    )
    expected = [s + d * (1.0 - s) for s, d in zip(TOP, GREY)]
    assert _pixel(comp) == pytest.approx(expected, abs=TWO_STEPS)
