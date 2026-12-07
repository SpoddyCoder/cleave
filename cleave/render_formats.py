"""Which render formats this machine can write, and why not when it cannot.

A format needs its FFmpeg encoder, and the render pipeline must be able to
produce it. The editor's format row and the Render dialog list only the
formats offered here; ``cleave render`` refuses the rest with the reason.
"""

from __future__ import annotations

from collections.abc import Callable

from cleave.config_schema.project_render import (
    PROJECT_RENDER_FORMAT_LABELS,
    PROJECT_RENDER_FORMATS,
    ProjectRenderFormat,
)
from cleave.ffmpeg import available_encoders

RENDER_FORMAT_ENCODERS: dict[ProjectRenderFormat, str] = {
    "sdr": "libx264",
    "sdr10": "libx265",
    "hdr10": "libx265",
    "hlg": "libx265",
    "prores": "prores_ks",
}

_ENCODER_NAMES = {
    "libx264": "H.264",
    "libx265": "HEVC",
    "prores_ks": "ProRes",
}

# Formats the render pipeline can write so far. The rest join as the
# 16-bit readback and the HDR encode pass land.
PIPELINE_RENDER_FORMATS: frozenset[ProjectRenderFormat] = frozenset({"sdr"})


def render_format_unavailable_reason(
    render_format: ProjectRenderFormat,
    encoders: frozenset[str],
) -> str | None:
    """Why *render_format* cannot be rendered here, or None when it can.

    SDR (H.264) is always offered: it is the baseline every render needs,
    and an FFmpeg that cannot list its encoders still gets to try it.
    """
    label = PROJECT_RENDER_FORMAT_LABELS[render_format]
    if render_format not in PIPELINE_RENDER_FORMATS:
        return f"{label} renders are not available in this build of Cleave."
    if render_format == "sdr":
        return None
    encoder = RENDER_FORMAT_ENCODERS[render_format]
    if encoder not in encoders:
        name = _ENCODER_NAMES[encoder]
        return f"{label} needs the {name} encoder, and this FFmpeg has none."
    return None


def offered_render_formats(
    encoders: Callable[[], frozenset[str]] = available_encoders,
) -> tuple[ProjectRenderFormat, ...]:
    """Formats to list, in ``PROJECT_RENDER_FORMATS`` order."""
    found = encoders()
    return tuple(
        render_format
        for render_format in PROJECT_RENDER_FORMATS
        if render_format_unavailable_reason(render_format, found) is None
    )
