"""Shared layer blend and opacity mapping for both compositors."""

from __future__ import annotations

from cleave.blend_modes import BlendMode
from OpenGL.GL import (
    GL_DST_COLOR,
    GL_FUNC_ADD,
    GL_MAX,
    GL_ONE,
    GL_ONE_MINUS_DST_COLOR,
    GL_ONE_MINUS_SRC_ALPHA,
    GL_ONE_MINUS_SRC_COLOR,
    GL_SRC_ALPHA,
    glBlendEquation,
    glBlendFunc,
)

LAYER_FLASH_RGB: tuple[float, float, float] = (
    240 / 255.0,
    235 / 255.0,
    230 / 255.0,
)
LAYER_FLASH_MIN_ALPHA = 0.01


def apply_layer_blend_mode(mode: BlendMode) -> None:
    """Configure GL blend for stacking layer FBOs onto the output framebuffer.

    The layer fragment is ``(rgb * opacity, opacity)``: every mode reads
    opacity from RGB, and ``multiply`` also reads it from alpha so opacity 0
    leaves the layers below untouched instead of turning them black.

    The shader blend mode ``colour`` has no GL blend equation. The stack draws
    it with a shader pass; anywhere else, such as the split compositor, it
    draws as screen.
    """
    if mode == "add":
        glBlendEquation(GL_FUNC_ADD)
        glBlendFunc(GL_ONE, GL_ONE)
    elif mode == "lighten":
        glBlendEquation(GL_MAX)
        glBlendFunc(GL_ONE, GL_ONE)
    elif mode == "multiply":
        # dst * (src * opacity) + dst * (1 - opacity)
        glBlendEquation(GL_FUNC_ADD)
        glBlendFunc(GL_DST_COLOR, GL_ONE_MINUS_SRC_ALPHA)
    elif mode == "difference":
        # Exclusion: src + dst - 2 * src * dst.
        glBlendEquation(GL_FUNC_ADD)
        glBlendFunc(GL_ONE_MINUS_DST_COLOR, GL_ONE_MINUS_SRC_COLOR)
    else:
        # screen, and colour outside the stack: src + dst * (1 - src).
        glBlendEquation(GL_FUNC_ADD)
        glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_COLOR)


def apply_flash_blend() -> None:
    """Additive blend for a beat flash quad that carries strength in alpha."""
    glBlendEquation(GL_FUNC_ADD)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE)
