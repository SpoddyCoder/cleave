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
    "cover",
    "solid",
]

BLEND_MODES: tuple[BlendMode, ...] = (
    "colour",
    "screen",
    "add",
    "lighten",
    "multiply",
    "difference",
    "cover",
    "solid",
)

# Drawn by a shader pass on the stack: colour works in Oklab rather than per
# channel, and cover works out its own alpha from the picture. The split
# compositor draws them as screen.
SHADER_BLEND_MODES: frozenset[BlendMode] = frozenset({"colour", "cover"})

BLEND_MODE_HELP_ENTRIES: tuple[tuple[BlendMode, str], ...] = (
    ("colour", "keeps each visualizer's colours; overlaps brighten."),
    ("screen", "plain overlay; black is see-through and overlaps brighten."),
    ("add", "hotter overlaps that burn out to white; good for drums."),
    ("lighten", "the brighter visualizer wins; overlaps do not brighten."),
    ("multiply", "darkens the visualizers below; black blacks them out."),
    ("difference", "inverts colours where bright visualizers overlap."),
    ("cover", "bright parts cover what is behind; black is see-through."),
    ("solid", "covers the visualizers below, black included."),
)


def is_shader_blend(mode: BlendMode | str) -> bool:
    """True when *mode* is drawn by a shader pass, not GL blending."""
    return mode in SHADER_BLEND_MODES
