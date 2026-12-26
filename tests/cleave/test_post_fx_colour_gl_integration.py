"""OpenGL integration: Post-FX colour grades the finished frame."""

from __future__ import annotations

import pytest

pygame = pytest.importorskip("pygame")
from OpenGL.GL import (  # noqa: E402
    GL_COLOR_BUFFER_BIT,
    GL_FRAMEBUFFER,
    GL_RGBA,
    GL_UNSIGNED_BYTE,
    glBindFramebuffer,
    glClear,
    glClearColor,
    glReadPixels,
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


NEUTRAL = {
    "white_balance": (1.0, 1.0, 1.0),
    "lift": 0.0,
    "gamma_exp": 1.0,
    "gain": 1.0,
    "exposure": 1.0,
    "contrast": 1.0,
    "hue_rad": 0.0,
    "saturation": 1.0,
}


def _pixel(comp: GlCompositor) -> tuple[int, ...]:
    glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
    raw = glReadPixels(8, 8, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    return tuple(raw)


def _fill(comp: GlCompositor, rgb: tuple[float, float, float]) -> None:
    glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
    glClearColor(*rgb, 1.0)
    glClear(GL_COLOR_BUFFER_BIT)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)


def _grade(pp: GlPostProcess, comp: GlCompositor, **changes: object) -> None:
    pp.apply_post_fx_colour(
        comp.content_texture_id, SIZE, SIZE, **{**NEUTRAL, **changes}
    )


def _close(actual: tuple[int, ...], expected: tuple[int, ...]) -> bool:
    return all(abs(a - e) <= 2 for a, e in zip(actual, expected, strict=True))


def test_neutral_grade_leaves_the_frame(gl_context) -> None:
    comp, pp = gl_context
    _fill(comp, (0.8, 0.4, 0.2))
    before = _pixel(comp)
    _grade(pp, comp)
    assert _close(_pixel(comp), before)


def test_zero_saturation_turns_grey(gl_context) -> None:
    comp, pp = gl_context
    _fill(comp, (1.0, 0.0, 0.0))
    _grade(pp, comp, saturation=0.0)
    r, g, b, a = _pixel(comp)
    assert r == g == b
    assert 40 <= r <= 70  # Rec. 709 luma of red, about 0.21
    assert a == 255


def test_exposure_keeps_black_black(gl_context) -> None:
    comp, pp = gl_context
    _fill(comp, (0.0, 0.0, 0.0))
    _grade(pp, comp, exposure=2.0)
    assert _pixel(comp) == (0, 0, 0, 255)


def test_exposure_doubles_and_clamps(gl_context) -> None:
    comp, pp = gl_context
    _fill(comp, (0.2, 0.4, 0.8))
    _grade(pp, comp, exposure=2.0)
    assert _close(_pixel(comp), (102, 204, 255, 255))


def test_hue_turns_red_toward_green(gl_context) -> None:
    import math

    comp, pp = gl_context
    _fill(comp, (1.0, 0.0, 0.0))
    _grade(pp, comp, hue_rad=math.radians(120))
    r, g, b, _a = _pixel(comp)
    assert g > 200 and r < 30 and b < 30
