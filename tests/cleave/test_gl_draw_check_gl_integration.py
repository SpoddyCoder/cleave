"""OpenGL integration: the GPU draw check passes, catches stale reads, and is invisible."""

from __future__ import annotations

from unittest.mock import patch

import pytest

pygame = pytest.importorskip("pygame")
from OpenGL.GL import (  # noqa: E402
    GL_COLOR_BUFFER_BIT,
    GL_FRAMEBUFFER_BINDING,
    GL_RGBA,
    GL_SCISSOR_TEST,
    GL_UNSIGNED_BYTE,
    glClear,
    glClearColor,
    glEnable,
    glGetIntegerv,
    glIsEnabled,
    glReadPixels,
    glScissor,
)

from cleave import gl_draw_check  # noqa: E402
from cleave.gl_draw_check import GpuDrawCheck  # noqa: E402


@pytest.fixture
def check():
    pygame.init()
    pygame.display.set_mode((32, 32), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    try:
        draw_check = GpuDrawCheck()
        yield draw_check
        draw_check.destroy()
    finally:
        pygame.quit()


def test_passes_while_draws_land(check: GpuDrawCheck) -> None:
    for _ in range(300):
        check.verify()


def test_raises_when_draws_are_dropped(check: GpuDrawCheck) -> None:
    check.verify()
    with patch.object(gl_draw_check, "glClearBufferfv"):
        with pytest.raises(RuntimeError, match="stopped drawing"):
            check.verify()


def test_leaves_the_picture_and_state_alone(check: GpuDrawCheck) -> None:
    glClearColor(0.2, 0.4, 0.6, 1.0)
    glClear(GL_COLOR_BUFFER_BIT)
    before = bytes(glReadPixels(0, 0, 32, 32, GL_RGBA, GL_UNSIGNED_BYTE))
    glEnable(GL_SCISSOR_TEST)
    glScissor(8, 8, 4, 4)

    check.verify()

    assert glIsEnabled(GL_SCISSOR_TEST)
    assert int(glGetIntegerv(GL_FRAMEBUFFER_BINDING)) == 0
    after = bytes(glReadPixels(0, 0, 32, 32, GL_RGBA, GL_UNSIGNED_BYTE))
    assert after == before
