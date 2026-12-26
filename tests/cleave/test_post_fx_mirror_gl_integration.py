"""OpenGL integration: Post-FX mirror reflects the frame into symmetry."""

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


def _fill_quadrants(comp: GlCompositor) -> None:
    """Red top-left, green top-right, blue bottom-left, black bottom-right.

    GL rows count from the bottom, so the top half is y 32-63.
    """
    glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
    glClearColor(0.0, 0.0, 0.0, 1.0)
    glClear(GL_COLOR_BUFFER_BIT)
    glEnable(GL_SCISSOR_TEST)
    for (x, y), rgb in (
        ((0, 32), (1.0, 0.0, 0.0)),
        ((32, 32), (0.0, 1.0, 0.0)),
        ((0, 0), (0.0, 0.0, 1.0)),
    ):
        glScissor(x, y, 32, 32)
        glClearColor(*rgb, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)
    glDisable(GL_SCISSOR_TEST)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)


def _mirror(pp: GlPostProcess, comp: GlCompositor, mode: int, *, flip: bool = False) -> None:
    pp.apply_post_fx_mirror(
        comp.content_texture_id,
        SIZE,
        SIZE,
        mode=mode,
        flip=flip,
        segments=6,
        angle_rad=0.0,
        zoom=1.0,
    )


RED = (255, 0, 0, 255)
GREEN = (0, 255, 0, 255)
BLUE = (0, 0, 255, 255)
BLACK = (0, 0, 0, 255)


def test_horizontal_keeps_the_left_half(gl_context) -> None:
    comp, pp = gl_context
    _fill_quadrants(comp)
    _mirror(pp, comp, 0)
    assert _pixel(comp, 56, 56) == RED
    assert _pixel(comp, 56, 8) == BLUE


def test_horizontal_flip_keeps_the_right_half(gl_context) -> None:
    comp, pp = gl_context
    _fill_quadrants(comp)
    _mirror(pp, comp, 0, flip=True)
    assert _pixel(comp, 8, 56) == GREEN
    assert _pixel(comp, 8, 8) == BLACK


def test_vertical_keeps_the_top_half(gl_context) -> None:
    comp, pp = gl_context
    _fill_quadrants(comp)
    _mirror(pp, comp, 1)
    assert _pixel(comp, 8, 8) == RED
    assert _pixel(comp, 56, 8) == GREEN


def test_quad_repeats_the_top_left_corner(gl_context) -> None:
    comp, pp = gl_context
    _fill_quadrants(comp)
    _mirror(pp, comp, 2)
    for x, y in ((8, 8), (56, 8), (56, 56), (8, 56)):
        assert _pixel(comp, x, y) == RED


def test_kaleidoscope_is_symmetric_across_its_wedges(gl_context) -> None:
    comp, pp = gl_context
    _fill_quadrants(comp)
    _mirror(pp, comp, 3)
    # Six wedges are symmetric about the horizontal axis through the centre
    # and repeat every 60 degrees; sample points mirrored top to bottom.
    for x, y in ((50, 40), (44, 52), (20, 36)):
        assert _pixel(comp, x, y) == _pixel(comp, x, SIZE - 1 - y)
