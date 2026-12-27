"""Compositor blend mode names (no OpenGL / pygame dependency)."""

from __future__ import annotations

from typing import Literal

BlendMode = Literal[
    "colour",
    "screen",
    "add",
    "lighten",
    "multiply",
    "difference",
    "solid",
]

BLEND_MODES: tuple[BlendMode, ...] = (
    "colour",
    "screen",
    "add",
    "lighten",
    "multiply",
    "difference",
    "solid",
)

# Drawn by a shader pass on the stack, since they work in Oklab rather than
# per channel. The split compositor draws them as screen.
SHADER_BLEND_MODES: frozenset[BlendMode] = frozenset({"colour"})

BLEND_MODE_HELP_ENTRIES: tuple[tuple[BlendMode, str], ...] = (
    ("colour", "keeps each layer's colours; overlaps brighten."),
    ("screen", "plain overlay; black is see-through and overlaps brighten."),
    ("add", "hotter overlaps that burn out to white; good for drums."),
    ("lighten", "the brighter layer wins; overlaps do not brighten."),
    ("multiply", "darkens the layers below; black blacks them out."),
    ("difference", "inverts colours where bright layers overlap."),
    ("solid", "covers the layers below, black included."),
)


def is_shader_blend(mode: BlendMode | str) -> bool:
    """True when *mode* is drawn by a shader pass, not GL blending."""
    return mode in SHADER_BLEND_MODES
