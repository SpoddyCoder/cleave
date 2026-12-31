"""TRIAL, not to be released: blend the split screen over the layers behind it.

For step 2 of docs/dev/plans/split-group.md. F4 steps through the looks in the
editor, and ``CLEAVE_SPLIT_TRIAL`` (off, cover, screen, or solid) picks the first
one, and the one a render uses. Nothing here is saved.

Known gaps, which step 2 proper would close: with solid, a part of the frame no
visualizer holds darkens what is behind it, and the Washout Guards take no
account of a visualizer behind the split.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from cleave.blend_modes import BlendMode
from cleave.gl_compositor import GlCompositor, LayerFbo

ENV_VAR = "CLEAVE_SPLIT_TRIAL"
_BUFFER_NAME = "split_trial"


@dataclass(frozen=True)
class TrialLook:
    name: str
    label: str
    blend_mode: BlendMode
    opacity: float


# None is step 1: the split hides what is behind it.
LOOKS: tuple[TrialLook | None, ...] = (
    None,
    TrialLook("cover", "cover", "cover", 1.0),
    TrialLook("screen", "screen", "screen", 1.0),
    TrialLook("solid", "solid at 70%", "solid", 0.7),
)


def _look_from_env() -> TrialLook | None:
    name = os.environ.get(ENV_VAR, "").strip().lower()
    if name in ("", "off"):
        return None
    for look in LOOKS:
        if look is not None and look.name == name:
            return look
    raise ValueError(f"{ENV_VAR} must be off, cover, screen, or solid, not {name!r}")


_look: TrialLook | None = _look_from_env()


def current_look() -> TrialLook | None:
    return _look


def next_look() -> str:
    """Go to the next look, and say which it is."""
    global _look
    _look = LOOKS[(LOOKS.index(_look) + 1) % len(LOOKS)]
    return "off, hides what is behind" if _look is None else _look.label


def split_buffer(compositor: GlCompositor, look: TrialLook) -> LayerFbo:
    """The buffer the split draws into, the size and format of the content frame,
    set to go onto the frame as *look* says."""
    width, height = compositor.content_width, compositor.content_height
    buffer = next(
        (layer for layer in compositor._layers if layer.name == _BUFFER_NAME), None
    )
    if buffer is None:
        buffer = compositor.create_layer_fbo(_BUFFER_NAME, width, height)
    compositor.resize_layer_fbo(_BUFFER_NAME, width, height)
    buffer.blend_mode = look.blend_mode
    buffer.opacity = look.opacity
    return buffer
