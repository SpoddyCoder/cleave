"""First-run preview quality from the OpenGL renderer.

A graphics card runs the preview at full quality. A software renderer (no
graphics card, or no driver for it) draws every layer on the CPU, so the
editor offers a lighter preview quality on the first run.
"""

from __future__ import annotations

from cleave.config_schema.editor import (
    DEFAULT_EDITOR_PREVIEW_QUALITY,
    EditorPreviewQuality,
)

# Lowercase pieces of GL_RENDERER strings that name a CPU rasterizer:
# Mesa (llvmpipe, softpipe, swrast), Windows' fallbacks, and SwiftShader.
SOFTWARE_RENDERER_MARKERS: tuple[str, ...] = (
    "llvmpipe",
    "softpipe",
    "swrast",
    "software rasterizer",
    "microsoft basic render",
    "gdi generic",
    "swiftshader",
)


def is_software_renderer(renderer: str) -> bool:
    """True when *renderer* (GL_RENDERER) draws on the CPU."""
    name = renderer.lower()
    return any(marker in name for marker in SOFTWARE_RENDERER_MARKERS)


def current_gl_renderer() -> str:
    """GL_RENDERER of the current context, or "" when it cannot be read."""
    from OpenGL import GL

    try:
        raw = GL.glGetString(GL.GL_RENDERER)
    except GL.GLError:
        return ""
    if raw is None:
        return ""
    return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)


def offer_software_preview_quality(
    current: EditorPreviewQuality, renderer: str
) -> bool:
    """True when the editor should offer a lighter preview quality.

    Only on a software renderer, and only while the preview quality is still
    the default, so a quality the user chose is never questioned.
    """
    return current == DEFAULT_EDITOR_PREVIEW_QUALITY and is_software_renderer(renderer)
