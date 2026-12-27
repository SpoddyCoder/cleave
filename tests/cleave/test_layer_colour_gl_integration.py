"""OpenGL integration: a layer's colour on its own texture."""

from __future__ import annotations

import pytest

pygame = pytest.importorskip("pygame")
from OpenGL.GL import (  # noqa: E402
    GL_COLOR_BUFFER_BIT,
    GL_RGBA,
    GL_UNSIGNED_BYTE,
    glClear,
    glClearColor,
    glReadPixels,
)

from cleave.gl_compositor import GlCompositor  # noqa: E402
from cleave.gl_post_process import GlPostProcess  # noqa: E402
from cleave.layer_colour import LayerColour  # noqa: E402

SIZE = 64
GREEN = (0.0, 1.0, 0.0)
PINK = (255, 79, 216)


@pytest.fixture
def gl_context():
    pygame.init()
    pygame.display.set_mode((128, 128), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    comp = GlCompositor(
        content_width=SIZE, content_height=SIZE, display_width=128, display_height=128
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


def _coloured(gl_context, rgb: tuple[float, float, float], colour: LayerColour):
    comp, pp = gl_context
    layer = comp.create_layer_fbo("layer_1", SIZE, SIZE)
    with layer:
        glClearColor(*rgb, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)
    comp.copy_layer_to_colour_source(pp, layer)
    pp.apply_layer_colour(
        layer.texture_id,
        SIZE,
        SIZE,
        colour,
        source_texture_id=comp.colour_source_texture_id("layer_1"),
    )
    return _pixel(layer), layer


def _pixel(layer) -> tuple[int, ...]:
    with layer:
        return tuple(glReadPixels(8, 8, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE))[:3]


@pytest.mark.parametrize(
    ("rgb", "colour", "expected"),
    [
        (GREEN, LayerColour(), (0, 255, 0)),
        (GREEN, LayerColour(hue_deg=120), (0, 0, 255)),
        (GREEN, LayerColour(hue_deg=-120), (255, 0, 0)),
        ((0.5, 0.5, 0.5), LayerColour(hue_deg=90), (128, 128, 128)),
        (GREEN, LayerColour(saturation_pct=0), (182, 182, 182)),
        (GREEN, LayerColour(tint=PINK), PINK),
        ((0.0, 0.5, 0.0), LayerColour(tint=PINK), (128, 40, 108)),
        (GREEN, LayerColour(tint=PINK, tint_amount_pct=50), (128, 167, 108)),
        ((0.0, 0.0, 0.0), LayerColour(tint=PINK), (0, 0, 0)),
    ],
)
def test_colour(gl_context, rgb, colour, expected) -> None:
    pixel, _layer = _coloured(gl_context, rgb, colour)
    assert all(abs(a - e) <= 2 for a, e in zip(pixel, expected, strict=True)), pixel


def test_the_uncoloured_picture_survives_a_resize(gl_context) -> None:
    comp, pp = gl_context
    _pixel_before, layer = _coloured(gl_context, GREEN, LayerColour(hue_deg=120))
    comp.resize_layer_fbo("layer_1", 32, 32)
    pp.apply_layer_colour(
        layer.texture_id,
        32,
        32,
        LayerColour(),
        source_texture_id=comp.colour_source_texture_id("layer_1"),
    )
    assert _pixel(layer) == (0, 255, 0)
