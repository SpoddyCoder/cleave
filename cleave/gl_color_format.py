"""Shared OpenGL color attachment formats for compositor and post-process."""

from __future__ import annotations

from dataclasses import dataclass

from OpenGL.GL import (
    GL_COLOR_ATTACHMENT0,
    GL_FRAMEBUFFER,
    GL_FRAMEBUFFER_COMPLETE,
    GL_HALF_FLOAT,
    GL_RGBA,
    GL_RGBA16F,
    GL_RGBA8,
    GL_TEXTURE_2D,
    GL_UNSIGNED_BYTE,
    glBindFramebuffer,
    glBindTexture,
    glCheckFramebufferStatus,
    glDeleteFramebuffers,
    glDeleteTextures,
    glFramebufferTexture2D,
    glGenFramebuffers,
    glGenTextures,
    glTexImage2D,
)


def _gl_name(gen_fn, count: int = 1) -> int:
    names = gen_fn(count)
    try:
        return int(names[0])
    except (TypeError, IndexError):
        return int(names)


@dataclass(frozen=True)
class GlColorFormat:
    internal_format: int
    pixel_type: int
    moderngl_external_dtype: str
    moderngl_internal_dtype: str


RGBA8 = GlColorFormat(
    internal_format=GL_RGBA8,
    pixel_type=GL_UNSIGNED_BYTE,
    # PyOpenGL layer FBOs use GL_RGBA8; moderngl ping-pong buffers stay f1
    # (normalized uint8), the ctx.texture() default. u1 internal buffers break copy.
    moderngl_external_dtype="u1",
    moderngl_internal_dtype="f1",
)

RGBA16F = GlColorFormat(
    internal_format=GL_RGBA16F,
    pixel_type=GL_HALF_FLOAT,
    moderngl_external_dtype="f2",
    moderngl_internal_dtype="f2",
)


@dataclass(frozen=True)
class HighPrecisionSupport:
    """Whether this machine's GL renders 16-bit float buffers well.

    *reason* says why not, for the fallback notice; empty when supported.
    """

    supported: bool
    reason: str = ""


SOFTWARE_RENDERER_REASON = "the graphics renderer is software"
NO_RGBA16F_REASON = "the graphics driver has no 16-bit float buffers"

_support: HighPrecisionSupport | None = None
_applied_setting: str | None = None


def detect_high_precision_support(renderer: str) -> HighPrecisionSupport:
    """Probe the current GL context. *renderer* is its GL_RENDERER string.

    A software rasteriser (llvmpipe, Microsoft Basic Render) can allocate
    RGBA16F but draws it far too slowly, so it falls back like a driver that
    cannot.
    """
    from cleave.preview_quality_default import is_software_renderer

    if is_software_renderer(renderer):
        return HighPrecisionSupport(False, SOFTWARE_RENDERER_REASON)
    if not probe_rgba16f_framebuffer():
        return HighPrecisionSupport(False, NO_RGBA16F_REASON)
    return HighPrecisionSupport(True)


def probed_high_precision_support() -> HighPrecisionSupport | None:
    """The support already probed this process, or None; never touches GL."""
    return _support


def high_precision_support() -> HighPrecisionSupport:
    """The machine's support, probed once per process. Needs a GL context."""
    global _support
    if _support is None:
        from cleave.preview_quality_default import current_gl_renderer

        _support = detect_high_precision_support(current_gl_renderer())
    return _support


def resolve_color_format(
    setting: str, support: HighPrecisionSupport
) -> GlColorFormat:
    """The one buffer format for every layer, compositor, and post pass.

    *setting* is the editor's High precision rendering (``auto`` / ``off``).
    """
    if setting == "off" or not support.supported:
        return RGBA8
    return RGBA16F


def render_color_format(setting: str) -> GlColorFormat:
    """``resolve_color_format`` for this machine. Needs a GL context.

    Records *setting* as the one this process renders with, for
    ``applied_eight_bit_reason``.
    """
    global _applied_setting
    _applied_setting = setting
    return resolve_color_format(setting, high_precision_support())


HIGH_PRECISION_OFF_REASON = (
    "high precision rendering is off in Settings > Dev Tools"
)


def eight_bit_reason(
    setting: str, support: HighPrecisionSupport | None
) -> str | None:
    """Why rendering is 8-bit, or None when it is 16-bit or not yet known."""
    if setting == "off":
        return HIGH_PRECISION_OFF_REASON
    if support is not None and not support.supported:
        return support.reason
    return None


def applied_eight_bit_reason() -> str | None:
    """``eight_bit_reason`` for the setting and support this process uses.

    None before ``render_color_format`` has run; never touches GL.
    """
    if _applied_setting is None:
        return None
    return eight_bit_reason(_applied_setting, _support)


HIGH_PRECISION_UNSUPPORTED_MESSAGE = (
    "16-bit rendering needs RGBA16F framebuffer support; "
    "set Settings > Dev Tools > high precision rendering to off"
)


def require_supported_color_format(
    color_format: GlColorFormat,
    width: int,
    height: int,
) -> None:
    """Raise if *color_format* cannot be allocated at *width* x *height*."""
    if color_format is RGBA16F and not probe_rgba16f_framebuffer(width, height):
        raise RuntimeError(HIGH_PRECISION_UNSUPPORTED_MESSAGE)


def probe_rgba16f_framebuffer(width: int = 1, height: int = 1) -> bool:
    """Return True when a throwaway RGBA16F color attachment is framebuffer-complete."""
    texture_id = _gl_name(glGenTextures)
    fbo_id = _gl_name(glGenFramebuffers)
    try:
        glBindTexture(GL_TEXTURE_2D, texture_id)
        glTexImage2D(
            GL_TEXTURE_2D,
            0,
            GL_RGBA16F,
            width,
            height,
            0,
            GL_RGBA,
            GL_HALF_FLOAT,
            None,
        )
        glBindFramebuffer(GL_FRAMEBUFFER, fbo_id)
        glFramebufferTexture2D(
            GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, texture_id, 0
        )
        status = glCheckFramebufferStatus(GL_FRAMEBUFFER)
        return status == GL_FRAMEBUFFER_COMPLETE
    finally:
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        glBindTexture(GL_TEXTURE_2D, 0)
        glDeleteTextures(1, [texture_id])
        glDeleteFramebuffers(1, [fbo_id])
