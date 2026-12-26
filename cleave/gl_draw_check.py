"""Check that the GPU is still carrying out draws.

A driver can drop work without raising a GL error or losing the context: Mesa's
D3D12 driver skips a batch it cannot close. Reads then keep returning the last
frame drawn. This clears a private one-pixel target to a new value and reads it
back, so dropped work shows as a stale value. It never touches the picture.
"""

from __future__ import annotations

from OpenGL.GL import (
    GL_COLOR,
    GL_COLOR_ATTACHMENT0,
    GL_FRAMEBUFFER,
    GL_RGBA,
    GL_RGBA8,
    GL_SCISSOR_TEST,
    GL_TEXTURE_2D,
    GL_UNSIGNED_BYTE,
    glBindFramebuffer,
    glBindTexture,
    glClearBufferfv,
    glColorMask,
    glDeleteFramebuffers,
    glDeleteTextures,
    glDisable,
    glFramebufferTexture2D,
    glGenFramebuffers,
    glGenTextures,
    glReadPixels,
    glTexImage2D,
)

from cleave.gl_state import restore_gl_state, save_gl_state

STOPPED_DRAWING_MESSAGE = (
    "the graphics driver stopped drawing, so the picture froze. "
    "The video is incomplete: render it again"
)


class GpuDrawCheck:
    """One-pixel draw and read back. Needs a current GL context."""

    def __init__(self) -> None:
        self._value = 0
        saved = save_gl_state()
        try:
            self._texture_id = int(glGenTextures(1))
            glBindTexture(GL_TEXTURE_2D, self._texture_id)
            glTexImage2D(
                GL_TEXTURE_2D, 0, GL_RGBA8, 1, 1, 0, GL_RGBA, GL_UNSIGNED_BYTE, None
            )
            self._fbo_id = int(glGenFramebuffers(1))
            glBindFramebuffer(GL_FRAMEBUFFER, self._fbo_id)
            glFramebufferTexture2D(
                GL_FRAMEBUFFER,
                GL_COLOR_ATTACHMENT0,
                GL_TEXTURE_2D,
                self._texture_id,
                0,
            )
        finally:
            restore_gl_state(saved)

    def verify(self) -> None:
        """Raise ``RuntimeError`` when a draw does not reach the target."""
        # 1..255, never the same twice running, so a stale read cannot match.
        self._value = self._value % 255 + 1
        saved = save_gl_state()
        try:
            glBindFramebuffer(GL_FRAMEBUFFER, self._fbo_id)
            glDisable(GL_SCISSOR_TEST)
            glColorMask(True, True, True, True)
            glClearBufferfv(GL_COLOR, 0, (self._value / 255.0, 0.0, 0.0, 1.0))
            pixel = bytes(glReadPixels(0, 0, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE))
        finally:
            restore_gl_state(saved)
        if pixel[0] != self._value:
            raise RuntimeError(STOPPED_DRAWING_MESSAGE)

    def destroy(self) -> None:
        glDeleteFramebuffers(1, [self._fbo_id])
        glDeleteTextures(1, [self._texture_id])
