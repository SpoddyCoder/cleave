"""Compositor blend mode names (no OpenGL / pygame dependency)."""

from __future__ import annotations

from typing import Literal

BlendMode = Literal[
    "colour",
    "black-key",
    "add",
    "multiply",
    "screen",
    "subtract",
    "difference",
    "exclusion",
    "max",
    "pure-add",
]

BLEND_MODES: tuple[BlendMode, ...] = (
    "colour",
    "black-key",
    "add",
    "multiply",
    "screen",
    "subtract",
    "difference",
    "exclusion",
    "max",
    "pure-add",
)

# Drawn by a shader pass on the stack, since they work in Oklab rather than
# per channel. The split compositor draws them as black-key.
SHADER_BLEND_MODES: frozenset[BlendMode] = frozenset({"colour"})

BLEND_MODE_HELP_ENTRIES: tuple[tuple[BlendMode, str], ...] = (
    ("colour", "keeps each pixel's colour from the strongest layer; overlaps still brighten."),
    ("black-key", "black is transparent; brighter areas show more."),
    ("add", "adds brightness; good for drums."),
    ("multiply", "darkens; multiplies the colours below."),
    ("screen", "lightens; the opposite of multiply."),
    ("subtract", "subtracts this layer from the layers below."),
    ("difference", "shows the difference between the layers."),
    ("exclusion", "a softer, lower-contrast difference."),
    ("max", "keeps the brighter value of each colour channel."),
    ("pure-add", "adds this layer at full strength; ignores transparency."),
)


def is_shader_blend(mode: BlendMode | str) -> bool:
    """True when *mode* is drawn by a shader pass, not GL blending."""
    return mode in SHADER_BLEND_MODES
