"""Compositor blend mode names (no OpenGL / pygame dependency)."""

from __future__ import annotations

from typing import Literal

BlendMode = Literal[
    "black-key",
    "add",
    "multiply",
    "screen",
    "subtract",
    "difference",
    "exclusion",
    "max",
    "pure-add",
    "colour",
    "lighter-colour",
]

BLEND_MODES: tuple[BlendMode, ...] = (
    "black-key",
    "add",
    "multiply",
    "screen",
    "subtract",
    "difference",
    "exclusion",
    "max",
    "pure-add",
    "colour",
    "lighter-colour",
)

# Drawn by a shader pass on the stack, since they work in Oklab rather than
# per channel. The split compositor draws them as black-key.
SHADER_BLEND_MODES: frozenset[BlendMode] = frozenset({"colour", "lighter-colour"})

BLEND_MODE_HELP_ENTRIES: tuple[tuple[BlendMode, str], ...] = (
    ("black-key", "black is transparent; brighter areas show more."),
    ("add", "adds brightness; good for drums."),
    ("multiply", "darkens; multiplies the colours below."),
    ("screen", "lightens; the opposite of multiply."),
    ("subtract", "subtracts this layer from the layers below."),
    ("difference", "shows the difference between the layers."),
    ("exclusion", "a softer, lower-contrast difference."),
    ("max", "keeps the brighter value of each colour channel."),
    ("pure-add", "adds this layer at full strength; ignores transparency."),
    ("colour", "keeps each pixel's colour from the strongest layer; overlaps still brighten."),
    ("lighter-colour", "takes the colour of the lighter layer; overlaps still brighten."),
)


def is_shader_blend(mode: BlendMode | str) -> bool:
    """True when *mode* is drawn by the colour blend shader, not GL blending."""
    return mode in SHADER_BLEND_MODES
