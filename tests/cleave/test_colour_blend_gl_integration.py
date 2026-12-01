"""OpenGL integration: the colour blend modes on real stack pixels."""

from __future__ import annotations

import numpy as np
import pytest

pygame = pytest.importorskip("pygame")
from OpenGL.GL import (  # noqa: E402
    GL_COLOR_BUFFER_BIT,
    GL_FLOAT,
    GL_FRAMEBUFFER,
    GL_RGBA,
    GL_UNSIGNED_BYTE,
    glBindFramebuffer,
    glClear,
    glClearColor,
    glReadPixels,
)

from cleave.gl_color_format import RGBA16F  # noqa: E402
from cleave.gl_compositor import GlCompositor, LayerFbo  # noqa: E402
from cleave.gl_post_process import GlPostProcess  # noqa: E402
from cleave.layer_composite import LayerCompositeRequest  # noqa: E402
from tests.support.colour_blend import colour_blend, hsv_saturation, screen  # noqa: E402

RED = (1.0, 0.1, 0.1)
TEAL = (0.05, 0.55, 0.55)
SIZE = 32


@pytest.fixture
def gl_context():
    pygame.init()
    pygame.display.set_mode((64, 64), pygame.OPENGL | pygame.DOUBLEBUF)
    comp = GlCompositor(
        content_width=SIZE,
        content_height=SIZE,
        display_width=64,
        display_height=64,
    )
    comp.init()
    pp = GlPostProcess()
    pp.init()
    try:
        yield comp, pp
    finally:
        pp.destroy()
        comp.destroy()
        pygame.quit()


def _solid_layer(
    comp: GlCompositor,
    name: str,
    rgb: tuple[float, float, float],
    blend_mode: str,
    *,
    size: int = SIZE,
) -> LayerFbo:
    layer = comp.create_layer_fbo(name, size, size, blend_mode=blend_mode)  # type: ignore[arg-type]
    glBindFramebuffer(GL_FRAMEBUFFER, layer.fbo_id)
    glClearColor(*rgb, 1.0)
    glClear(GL_COLOR_BUFFER_BIT)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    return layer


def _composite(comp: GlCompositor, pp: GlPostProcess, layers: list[LayerFbo]) -> None:
    """Stack *layers*, given bottom first."""
    comp.composite(
        LayerCompositeRequest(
            target_fbo_id=comp.content_fbo_id,
            layers=list(reversed(layers)),
            color_format=comp.color_format,
            shader_blend=pp,
        )
    )


def _pixel(comp: GlCompositor) -> np.ndarray:
    glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
    if comp.color_format is RGBA16F:
        raw = glReadPixels(SIZE // 2, SIZE // 2, 1, 1, GL_RGBA, GL_FLOAT)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        return np.frombuffer(raw, dtype=np.float32)[:3].astype(np.float64)
    raw = glReadPixels(SIZE // 2, SIZE // 2, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    return np.frombuffer(raw, dtype=np.uint8)[:3].astype(np.float64) / 255.0


TWO_STEPS = 2.0 / 255.0 + 1e-6


@pytest.mark.parametrize("mode", ["colour", "lighter-colour"])
def test_lone_layer_keeps_its_colour(gl_context, mode: str) -> None:
    comp, pp = gl_context
    _composite(comp, pp, [_solid_layer(comp, "a", RED, mode)])
    assert _pixel(comp) == pytest.approx(RED, abs=TWO_STEPS)


@pytest.mark.parametrize(("mode", "variant"), [("colour", 0), ("lighter-colour", 1)])
def test_overlap_matches_cpu_reference(gl_context, mode: str, variant: int) -> None:
    comp, pp = gl_context
    _composite(
        comp,
        pp,
        [_solid_layer(comp, "a", RED, "black-key"), _solid_layer(comp, "b", TEAL, mode)],
    )
    expected = colour_blend(RED, TEAL, variant=variant)
    assert _pixel(comp) == pytest.approx(expected, abs=TWO_STEPS)


def test_overlap_keeps_more_saturation_than_black_key(gl_context) -> None:
    comp, pp = gl_context
    _composite(
        comp,
        pp,
        [_solid_layer(comp, "a", RED, "black-key"), _solid_layer(comp, "b", TEAL, "colour")],
    )
    blended = _pixel(comp)
    assert hsv_saturation(blended) > hsv_saturation(screen(RED, TEAL)) + 0.1


def test_opacity_and_tint_act_before_the_blend(gl_context) -> None:
    comp, pp = gl_context
    layer = _solid_layer(comp, "a", (0.8, 0.8, 0.8), "colour")
    layer.opacity = 0.5
    layer.hue_rgb = (1.0, 0.25, 0.25)
    layer.hue_mix = 1.0
    _composite(comp, pp, [layer])
    assert _pixel(comp) == pytest.approx((0.4, 0.1, 0.1), abs=TWO_STEPS)


def test_mixed_stack_runs_in_z_order(gl_context) -> None:
    comp, pp = gl_context
    bottom = _solid_layer(comp, "a", RED, "black-key")
    middle = _solid_layer(comp, "b", TEAL, "colour")
    top = _solid_layer(comp, "c", (0.1, 0.1, 0.1), "pure-add")
    _composite(comp, pp, [bottom, middle, top])
    expected = np.clip(colour_blend(RED, TEAL) + 0.1, 0.0, 1.0)
    assert _pixel(comp) == pytest.approx(expected, abs=TWO_STEPS * 1.5)


def test_small_layer_texture_fills_the_content(gl_context) -> None:
    comp, pp = gl_context
    _composite(comp, pp, [_solid_layer(comp, "a", TEAL, "colour", size=SIZE // 4)])
    assert _pixel(comp) == pytest.approx(TEAL, abs=TWO_STEPS)


def test_without_shader_blend_draws_as_black_key(gl_context) -> None:
    comp, _pp = gl_context
    comp.composite(
        LayerCompositeRequest(
            target_fbo_id=comp.content_fbo_id,
            layers=[_solid_layer(comp, "b", TEAL, "colour"), _solid_layer(comp, "a", RED, "black-key")],
            color_format=comp.color_format,
        )
    )
    assert _pixel(comp) == pytest.approx(screen(RED, TEAL), abs=TWO_STEPS)


def test_hdr_lone_layer_keeps_its_colour(gl_context) -> None:
    comp, pp = gl_context
    comp.set_color_format(RGBA16F)
    pp.set_color_format(RGBA16F)
    _composite(comp, pp, [_solid_layer(comp, "a", TEAL, "colour")])
    assert _pixel(comp) == pytest.approx(TEAL, abs=1e-2)
