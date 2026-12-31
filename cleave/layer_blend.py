"""Shared layer blend and opacity mapping for both compositors."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from cleave.blend_modes import BlendMode
from OpenGL.GL import (
    GL_COMBINE,
    GL_COMBINE_ALPHA,
    GL_COMBINE_RGB,
    GL_DST_COLOR,
    GL_FUNC_ADD,
    GL_MAX,
    GL_MODULATE,
    GL_ONE,
    GL_ONE_MINUS_DST_COLOR,
    GL_ONE_MINUS_SRC_ALPHA,
    GL_ONE_MINUS_SRC_COLOR,
    GL_PRIMARY_COLOR,
    GL_REPLACE,
    GL_SRC0_ALPHA,
    GL_SRC_ALPHA,
    GL_TEXTURE_ENV,
    GL_TEXTURE_ENV_MODE,
    GL_ZERO,
    glBlendEquation,
    glBlendFunc,
    glBlendFuncSeparate,
    glTexEnvi,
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
    leaves the layers below untouched instead of turning them black. ``solid``
    covers by that alpha; draw it inside :func:`opacity_as_alpha`.

    The shader blend modes, ``colour`` and ``cover``, need more than a GL blend
    of that fragment. The stack draws them with a shader pass; anywhere else,
    such as the split compositor, they draw as screen.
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
    elif mode == "solid":
        # src * opacity + dst * (1 - opacity)
        glBlendEquation(GL_FUNC_ADD)
        glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
    else:
        # screen, and the shader blends outside the stack: src + dst * (1 - src).
        glBlendEquation(GL_FUNC_ADD)
        glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_COLOR)


@contextmanager
def opacity_as_alpha(active: bool) -> Iterator[None]:
    """While *active*, a textured quad's alpha is its vertex alpha alone.

    projectM leaves arbitrary alpha in a layer's texture, which would punch
    holes in a ``solid`` layer. RGB still multiplies texture by vertex colour.
    """
    if not active:
        yield
        return
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_COMBINE)
    # The other combine sources and operands keep their defaults: RGB is
    # texture times the vertex colour.
    glTexEnvi(GL_TEXTURE_ENV, GL_COMBINE_RGB, GL_MODULATE)
    glTexEnvi(GL_TEXTURE_ENV, GL_COMBINE_ALPHA, GL_REPLACE)
    glTexEnvi(GL_TEXTURE_ENV, GL_SRC0_ALPHA, GL_PRIMARY_COLOR)
    try:
        yield
    finally:
        glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_MODULATE)


def apply_flash_blend() -> None:
    """Additive blend for a beat flash quad that carries strength in alpha."""
    glBlendEquation(GL_FUNC_ADD)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE)


def apply_region_blend(*, flash: bool = False) -> None:
    """Blend for a split screen region, or its beat flash, onto a buffer whose
    alpha adds up how much of each pixel the regions hold. A region draws as
    screen; its flash holds no more of the pixel than it does."""
    glBlendEquation(GL_FUNC_ADD)
    if flash:
        glBlendFuncSeparate(GL_SRC_ALPHA, GL_ONE, GL_ZERO, GL_ONE)
    else:
        glBlendFuncSeparate(GL_ONE, GL_ONE_MINUS_SRC_COLOR, GL_ONE, GL_ONE)
