"""OpenGL integration: the per-channel layer blend modes on real stack pixels."""

from __future__ import annotations

import numpy as np
import pytest

pygame = pytest.importorskip("pygame")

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
