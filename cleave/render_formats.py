"""Which render formats this machine can write, and the FFmpeg encode for each.

A format needs its FFmpeg encoder, the render pipeline must be able to
produce it, and a 10-bit format needs 16-bit rendering. The editor's format
row and the Render dialog list only the formats offered here; ``cleave
render`` refuses the rest with the reason.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from cleave.config_schema.project_render import (
    DEFAULT_HDR_PEAK_NITS,
    PROJECT_RENDER_FORMAT_LABELS,
    PROJECT_RENDER_FORMATS,
    ProjectRenderFormat,
    render_format_bit_depth,
    render_format_is_hdr,
)
from cleave.ffmpeg import available_encoders
from cleave.gl_color_format import applied_eight_bit_reason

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

# Formats the render pipeline can write.
PIPELINE_RENDER_FORMATS: frozenset[ProjectRenderFormat] = frozenset(
    {"sdr", "sdr10", "hdr10", "hlg", "prores"}
)


def render_format_unavailable_reason(
    render_format: ProjectRenderFormat,
    encoders: frozenset[str],
    *,
    eight_bit_reason: str | None = None,
) -> str | None:
    """Why *render_format* cannot be rendered here, or None when it can.

    *eight_bit_reason* says why rendering is 8-bit (``eight_bit_reason`` in
    ``gl_color_format``), or None when it is 16-bit; a 10-bit format then
    has nothing to gain and is refused.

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
    if render_format_bit_depth(render_format) > 8 and eight_bit_reason is not None:
        return f"{label} needs 16-bit rendering, and {eight_bit_reason}."
    return None


def offered_render_formats(
    encoders: Callable[[], frozenset[str]] = available_encoders,
    eight_bit_reason: Callable[[], str | None] = applied_eight_bit_reason,
) -> tuple[ProjectRenderFormat, ...]:
    """Formats to list, in ``PROJECT_RENDER_FORMATS`` order."""
    found = encoders()
    reason = eight_bit_reason()
    return tuple(
        render_format
        for render_format in PROJECT_RENDER_FORMATS
        if render_format_unavailable_reason(
            render_format, found, eight_bit_reason=reason
        )
        is None
    )


def _colour_tags(render_format: ProjectRenderFormat) -> list[str]:
    if render_format == "hdr10":
        primaries, transfer, matrix = "bt2020", "smpte2084", "bt2020nc"
    elif render_format == "hlg":
        primaries, transfer, matrix = "bt2020", "arib-std-b67", "bt2020nc"
    else:
        primaries, transfer, matrix = "bt709", "bt709", "bt709"
    return [
        "-color_primaries",
        primaries,
        "-color_trc",
        transfer,
        "-colorspace",
        matrix,
        "-color_range",
        "tv",
    ]


def _scale_filter(render_format: ProjectRenderFormat) -> str:
    """RGB to limited-range YUV with the matrix the tags name.

    FFmpeg's automatic conversion would otherwise use the BT.601 matrix. The
    piped RGB carries no matrix, so only the output side needs one.
    """
    matrix = "bt2020" if render_format_is_hdr(render_format) else "bt709"
    return f"scale=out_color_matrix={matrix}:out_range=tv"


# BT.2020 primaries and D65 white for the HDR10 mastering display, in the
# 0.00002 units x265 takes.
_BT2020_MASTER_DISPLAY = "G(8500,39850)B(6550,2300)R(35400,14600)WP(15635,16450)"


def hdr10_x265_params(peak_nits: int) -> str:
    """x265 parameters for HDR10 static metadata at *peak_nits*.

    The mastering display is BT.2020 from 0.0001 nits to the peak. MaxCLL is
    the peak; MaxFALL has to be given before the frames exist, so it is
    estimated as a quarter of the peak (the render reports the measured one).
    """
    master = f"{_BT2020_MASTER_DISPLAY}L({peak_nits * 10000},1)"
    max_fall = peak_nits // 4
    return (
        f"log-level=error:hdr10=1:master-display={master}"
        f":max-cll={peak_nits},{max_fall}"
    )


def render_input_pix_fmt(render_format: ProjectRenderFormat) -> str:
    """Rawvideo layout of the frames piped to FFmpeg for *render_format*."""
    return "rgba" if render_format_bit_depth(render_format) == 8 else "rgba64le"


def _video_codec_args(
    render_format: ProjectRenderFormat, *, high_quality: bool, hdr_peak_nits: int
) -> list[str]:
    if render_format == "sdr":
        args = ["-c:v", "libx264"]
        if high_quality:
            args += ["-preset", "veryslow"]
        return args + ["-pix_fmt", "yuv420p"]
    if render_format == "prores":
        return ["-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le"]
    # sdr10, hdr10, hlg: 10-bit HEVC.
    args = ["-c:v", "libx265"]
    if high_quality:
        args += ["-preset", "slow"]
    x265_params = (
        hdr10_x265_params(hdr_peak_nits)
        if render_format == "hdr10"
        else "log-level=error"
    )
    return args + [
        "-profile:v",
        "main10",
        "-pix_fmt",
        "yuv420p10le",
        "-x265-params",
        x265_params,
        # QuickTime and Apple players want the hvc1 tag on HEVC in MP4.
        "-tag:v",
        "hvc1",
    ]


def _audio_codec_args(render_format: ProjectRenderFormat) -> list[str]:
    # A ProRes master is for editing software, which wants uncompressed audio.
    if render_format == "prores":
        return ["-c:a", "pcm_s24le"]
    return ["-c:a", "aac"]


def ffmpeg_render_args(
    render_format: ProjectRenderFormat,
    *,
    high_quality: bool,
    width: int,
    height: int,
    fps: int,
    audio_path: Path,
    audio_start_sec: float,
    audio_duration_sec: float,
    output_path: Path,
    hdr_peak_nits: int = DEFAULT_HDR_PEAK_NITS,
) -> list[str]:
    """FFmpeg arguments (after the executable) for one offline render.

    Raw frames arrive on stdin in ``render_input_pix_fmt``; the mix audio is
    trimmed to the rendered span and muxed in. *hdr_peak_nits* sets the
    HDR10 metadata.
    """
    return [
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        render_input_pix_fmt(render_format),
        "-s",
        f"{width}x{height}",
        "-r",
        str(fps),
        "-i",
        "pipe:0",
        "-ss",
        str(audio_start_sec),
        "-t",
        str(audio_duration_sec),
        "-i",
        str(audio_path),
        "-vf",
        _scale_filter(render_format),
        *_video_codec_args(
            render_format, high_quality=high_quality, hdr_peak_nits=hdr_peak_nits
        ),
        *_colour_tags(render_format),
        *_audio_codec_args(render_format),
        "-shortest",
        str(output_path),
    ]
