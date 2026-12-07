"""Project render output defaults, clamps, job knobs, and output path.

Fps, quality, format, and the HDR brightness levels persist in
``project.yaml`` under ``render:``; the Render dialog starts from them and
can change them for one render. Width and height
are in ``project_resolution``. Start/end are session-only job knobs.
Offline ``cleave render`` reads the same output-path rule so the panel path
matches the CLI default.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Literal

DEFAULT_RENDER_FPS = 60
RENDER_FPS_MIN = 1
RENDER_FPS_MAX = 120
RENDER_FPS_STEP = 1
RENDER_FPS_STEP_LARGE = 5

ProjectRenderQuality = Literal["normal", "high"]

PROJECT_RENDER_QUALITIES: tuple[ProjectRenderQuality, ...] = ("normal", "high")

PROJECT_RENDER_QUALITY_HELP_ENTRIES: tuple[tuple[str, str], ...] = (
    ("normal", "full resolution, standard encode."),
    ("high", "full resolution, slower encode, best quality; ProRes is the same either way."),
)

DEFAULT_PROJECT_RENDER_QUALITY: ProjectRenderQuality = "normal"

ProjectRenderFormat = Literal["sdr", "sdr10", "hdr10", "hlg", "prores"]

PROJECT_RENDER_FORMATS: tuple[ProjectRenderFormat, ...] = (
    "sdr",
    "sdr10",
    "hdr10",
    "hlg",
    "prores",
)

PROJECT_RENDER_FORMAT_LABELS: dict[ProjectRenderFormat, str] = {
    "sdr": "SDR (H.264)",
    "sdr10": "SDR 10-bit (HEVC)",
    "hdr10": "HDR10 (HEVC)",
    "hlg": "HLG (HEVC)",
    "prores": "ProRes 422 HQ",
}

PROJECT_RENDER_FORMAT_HELP: dict[ProjectRenderFormat, str] = {
    "sdr": "plays everywhere; 8 bits per channel.",
    "sdr10": "10-bit, so smooth gradients do not band; most modern players.",
    "hdr10": "real highlights on HDR screens and YouTube HDR; looks washed out in players that cannot show HDR.",
    "hlg": "HDR that still looks right on SDR screens; the safest HDR choice to share.",
    "prores": "10-bit master for editing software; large files.",
}

HDR_RENDER_FORMATS: frozenset[ProjectRenderFormat] = frozenset({"hdr10", "hlg"})

DEFAULT_PROJECT_RENDER_FORMAT: ProjectRenderFormat = "sdr"

DEFAULT_HDR_PEAK_NITS = 1000
HDR_PEAK_NITS_MIN = 400
HDR_PEAK_NITS_MAX = 4000
HDR_PEAK_NITS_STEP = 100
HDR_PEAK_NITS_STEP_LARGE = 500

DEFAULT_SDR_WHITE_NITS = 203
SDR_WHITE_NITS_MIN = 100
SDR_WHITE_NITS_MAX = 300
SDR_WHITE_NITS_STEP = 1
SDR_WHITE_NITS_STEP_LARGE = 10

DEFAULT_PROJECT_RENDER_START_SEC = 0
DEFAULT_PROJECT_RENDER_OUTPUT_LABEL = "renders/render.mp4"


def clamp_render_fps(value: int | float) -> int:
    return max(RENDER_FPS_MIN, min(RENDER_FPS_MAX, int(round(value))))


def parse_project_render_quality(raw: object) -> ProjectRenderQuality:
    """Quality from ``project.yaml``; raises ``ValueError`` on an unknown mode."""
    for quality in PROJECT_RENDER_QUALITIES:
        if raw == quality:
            return quality
    raise ValueError(
        "render.quality must be one of: " + ", ".join(PROJECT_RENDER_QUALITIES)
    )


def parse_project_render_format(raw: object) -> ProjectRenderFormat:
    """Format from ``project.yaml``; raises ``ValueError`` on an unknown one."""
    for render_format in PROJECT_RENDER_FORMATS:
        if raw == render_format:
            return render_format
    raise ValueError(
        "render.format must be one of: " + ", ".join(PROJECT_RENDER_FORMATS)
    )


def render_format_is_hdr(render_format: ProjectRenderFormat) -> bool:
    return render_format in HDR_RENDER_FORMATS


def render_format_extension(render_format: ProjectRenderFormat) -> str:
    """Container suffix for *render_format*, with its dot."""
    return ".mov" if render_format == "prores" else ".mp4"


def render_format_bit_depth(render_format: ProjectRenderFormat) -> int:
    """Bits per channel the video carries: 8 for SDR (H.264), else 10."""
    return 8 if render_format == "sdr" else 10


def clamp_hdr_peak_nits(value: int | float) -> int:
    return max(HDR_PEAK_NITS_MIN, min(HDR_PEAK_NITS_MAX, int(round(value))))


def clamp_sdr_white_nits(value: int | float) -> int:
    return max(SDR_WHITE_NITS_MIN, min(SDR_WHITE_NITS_MAX, int(round(value))))


def project_render_duration_ceil_sec(duration_sec: float) -> int:
    return max(1, math.ceil(duration_sec))


def resolved_project_render_end_sec(
    end_sec: int | None, duration_sec: float
) -> int:
    if end_sec is None:
        return project_render_duration_ceil_sec(duration_sec)
    return end_sec


def default_project_render_path(
    project_dir: Path,
    name: str,
    *,
    start_sec: int,
    end_sec: int,
    duration_sec: float,
    render_format: ProjectRenderFormat,
) -> Path:
    """Default video path under ``<project>/renders/``.

    Full-song jobs use ``<name>`` plus the format's extension. A trimmed
    start or end adds ``_<start>-<end>s`` before the extension.
    """
    duration_ceil = project_render_duration_ceil_sec(duration_sec)
    suffix = render_format_extension(render_format)
    if start_sec > 0 or end_sec < duration_ceil:
        filename = f"{name}_{start_sec}-{end_sec}s{suffix}"
    else:
        filename = f"{name}{suffix}"
    return project_dir / "renders" / filename
