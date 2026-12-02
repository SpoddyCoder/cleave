"""OpenGL integration: texture save and restore, and the state projectM gets."""

from __future__ import annotations

import pytest

pygame = pytest.importorskip("pygame")
from OpenGL.GL import (  # noqa: E402
    GL_BLEND,
    GL_BLEND_DST_RGB,
    GL_BLEND_EQUATION_RGB,
    GL_BLEND_SRC_RGB,
    GL_FUNC_ADD,
    GL_FUNC_REVERSE_SUBTRACT,
    GL_ONE,
    GL_ONE_MINUS_SRC_ALPHA,
    GL_SRC_ALPHA,
    GL_TEXTURE0,
    GL_TEXTURE_2D,
    GL_TEXTURE_BINDING_2D,
    glActiveTexture,
    glBindTexture,
    glBlendEquation,
    glBlendFunc,
    glDeleteTextures,
    glEnable,
    glGenTextures,
    glGetIntegerv,
    glIsEnabled,
)

from cleave.gl_state import (  # noqa: E402
    reset_gl_for_projectm,
    restore_gl_state,
    save_gl_state,
)


@pytest.fixture
def gl_context():
    pygame.init()
    pygame.display.set_mode((32, 32), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    try:
        yield
    finally:
        pygame.quit()


def _gl_int(param: int) -> int:
    value = glGetIntegerv(param)
    try:
        return int(value[0])
    except (TypeError, IndexError):
        return int(value)


def test_restore_rebinds_the_saved_texture(gl_context) -> None:
    textures = [int(t) for t in glGenTextures(3)]
    try:
        # Skip names 0 and 1 so the old enabled-flag query could not pass by luck.
        kept, other = textures[-1], textures[-2]
        assert kept > 1
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, kept)

        state = save_gl_state()
        glBindTexture(GL_TEXTURE_2D, other)
        restore_gl_state(state)

        assert state.texture_binding == kept
        assert _gl_int(GL_TEXTURE_BINDING_2D) == kept
    finally:
        glBindTexture(GL_TEXTURE_2D, 0)
        glDeleteTextures(textures)


def test_projectm_gets_blending_off(gl_context) -> None:
    """A blend left on changes projectM's feedback, so the reset clears it."""
    glEnable(GL_BLEND)
    glBlendEquation(GL_FUNC_REVERSE_SUBTRACT)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    reset_gl_for_projectm()

    assert not glIsEnabled(GL_BLEND)
    assert _gl_int(GL_BLEND_EQUATION_RGB) == GL_FUNC_ADD
    assert _gl_int(GL_BLEND_SRC_RGB) == GL_ONE
    assert _gl_int(GL_BLEND_DST_RGB) == 0
