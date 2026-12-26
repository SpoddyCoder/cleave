"""OpenGL integration: Post-FX bloom spreads bright pixels into the dark."""

from __future__ import annotations

import pytest

pygame = pytest.importorskip("pygame")
from OpenGL.GL import (  # noqa: E402
    GL_COLOR_BUFFER_BIT,
    GL_FRAMEBUFFER,
    GL_RGBA,
    GL_SCISSOR_TEST,
    GL_UNSIGNED_BYTE,
    glBindFramebuffer,
    glClear,
    glClearColor,
    glDisable,
    glEnable,
    glReadPixels,
    glScissor,
)

from cleave.gl_compositor import GlCompositor  # noqa: E402
from cleave.gl_post_process import GlPostProcess  # noqa: E402

SIZE = 64


@pytest.fixture
def gl_context():
    pygame.init()
    pygame.display.set_mode((128, 128), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    comp = GlCompositor(
        content_width=SIZE,
        content_height=SIZE,
        display_width=128,
        display_height=128,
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


def _pixel(comp: GlCompositor, x: int, y: int) -> tuple[int, ...]:
    glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
    raw = glReadPixels(x, y, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    return tuple(raw)


def _fill_black_with_white_square(comp: GlCompositor) -> None:
    """Black frame with a 4x4 white square in the middle."""
    glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
    glClearColor(0.0, 0.0, 0.0, 1.0)
    glClear(GL_COLOR_BUFFER_BIT)
    glEnable(GL_SCISSOR_TEST)
    glScissor(30, 30, 4, 4)
    glClearColor(1.0, 1.0, 1.0, 1.0)
    glClear(GL_COLOR_BUFFER_BIT)
    glDisable(GL_SCISSOR_TEST)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)


@pytest.mark.parametrize("blend", [0, 1])
def test_bloom_lights_the_dark_around_a_bright_square(gl_context, blend: int) -> None:
    comp, pp = gl_context
    _fill_black_with_white_square(comp)
    assert _pixel(comp, 37, 32)[0] == 0

    pp.apply_post_fx_bloom(
        comp.content_texture_id,
        SIZE,
        SIZE,
        threshold=0.6,
        radius_px=6.0,
        strength=1.0,
        blend=blend,
    )

    assert _pixel(comp, 37, 32)[0] > 0, "glow should reach past the square"
    assert _pixel(comp, 31, 31)[0] == 255, "the square itself stays white"
    assert _pixel(comp, 2, 2)[0] == 0, "far corners stay black"


def test_bloom_leaves_a_frame_under_the_threshold_alone(gl_context) -> None:
    comp, pp = gl_context
    glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
    glClearColor(0.3, 0.3, 0.3, 1.0)
    glClear(GL_COLOR_BUFFER_BIT)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    before = _pixel(comp, 32, 32)

    pp.apply_post_fx_bloom(
        comp.content_texture_id,
        SIZE,
        SIZE,
        threshold=0.8,
        radius_px=6.0,
        strength=1.0,
        blend=0,
    )

    assert _pixel(comp, 32, 32) == before
