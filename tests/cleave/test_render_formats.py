from __future__ import annotations

from pathlib import Path

import pytest

from cleave.config_schema.project_render import (
    PROJECT_RENDER_FORMATS,
    clamp_hdr_peak_nits,
    clamp_sdr_white_nits,
    parse_project_render_format,
    render_format_extension,
    render_format_is_hdr,
)
from cleave.ffmpeg import parse_encoder_names
from cleave.render_formats import (
    PIPELINE_RENDER_FORMATS,
    ffmpeg_render_args,
    offered_render_formats,
    render_format_unavailable_reason,
    render_input_pix_fmt,
)

_LISTING = """Encoders:
 V..... = Video
 ------
 V....D libx264              libx264 H.264 / AVC (codec h264)
 V....D libx265              libx265 H.265 / HEVC (codec hevc)
 VFS... prores_ks            Apple ProRes (iCodec Pro) (codec prores)
 A....D aac                  AAC (Advanced Audio Coding)
"""


def test_parse_encoder_names_reads_rows_after_rule() -> None:
    assert parse_encoder_names(_LISTING) == frozenset(
        {"libx264", "libx265", "prores_ks", "aac"}
    )


def test_parse_encoder_names_empty_without_rule() -> None:
    assert parse_encoder_names("Encoders:\n V..... = Video\n") == frozenset()


def test_parse_project_render_format() -> None:
    for render_format in PROJECT_RENDER_FORMATS:
        assert parse_project_render_format(render_format) == render_format
    with pytest.raises(ValueError, match="render.format"):
        parse_project_render_format("hdr12")


def test_render_format_extension_and_hdr() -> None:
    assert render_format_extension("prores") == ".mov"
    assert {render_format_extension(f) for f in ("sdr", "sdr10", "hdr10", "hlg")} == {
        ".mp4"
    }
    assert [f for f in PROJECT_RENDER_FORMATS if render_format_is_hdr(f)] == [
        "hdr10",
        "hlg",
    ]


def test_nits_clamp() -> None:
    assert clamp_hdr_peak_nits(50) == 400
    assert clamp_hdr_peak_nits(99999) == 4000
    assert clamp_sdr_white_nits(1.4) == 100
    assert clamp_sdr_white_nits(250.6) == 251


def test_sdr_offered_even_when_encoders_unknown() -> None:
    assert render_format_unavailable_reason("sdr", frozenset()) is None
    assert offered_render_formats(lambda: frozenset(), lambda: None) == ("sdr",)


def test_missing_encoder_names_the_encoder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "cleave.render_formats.PIPELINE_RENDER_FORMATS",
        frozenset(PROJECT_RENDER_FORMATS),
    )
    reason = render_format_unavailable_reason("hdr10", frozenset({"libx264"}))
    assert reason == "HDR10 (HEVC) needs the HEVC encoder, and this FFmpeg has none."
    assert offered_render_formats(
        lambda: frozenset({"libx264", "prores_ks"}), lambda: None
    ) == (
        "sdr",
        "prores",
    )
    assert offered_render_formats(
        lambda: parse_encoder_names(_LISTING), lambda: None
    ) == (
        PROJECT_RENDER_FORMATS
    )


def test_formats_the_pipeline_cannot_write_are_refused() -> None:
    encoders = parse_encoder_names(_LISTING)
    for render_format in PROJECT_RENDER_FORMATS:
        reason = render_format_unavailable_reason(render_format, encoders)
        assert (reason is None) == (render_format in PIPELINE_RENDER_FORMATS)


def test_pipeline_writes_every_format() -> None:
    assert PIPELINE_RENDER_FORMATS == frozenset(PROJECT_RENDER_FORMATS)


def test_10bit_formats_are_refused_on_8bit_rendering() -> None:
    encoders = parse_encoder_names(_LISTING)
    reason = "high precision rendering is off in Settings > Dev Tools"
    assert render_format_unavailable_reason(
        "sdr", encoders, eight_bit_reason=reason
    ) is None
    assert render_format_unavailable_reason(
        "sdr10", encoders, eight_bit_reason=reason
    ) == (
        "SDR 10-bit (HEVC) needs 16-bit rendering, and high precision "
        "rendering is off in Settings > Dev Tools."
    )
    assert offered_render_formats(lambda: encoders, lambda: reason) == ("sdr",)
    assert offered_render_formats(lambda: encoders, lambda: None) == (
        PROJECT_RENDER_FORMATS
    )
    assert render_format_unavailable_reason(
        "hdr10", encoders, eight_bit_reason=reason
    ) == (
        "HDR10 (HEVC) needs 16-bit rendering, and high precision "
        "rendering is off in Settings > Dev Tools."
    )


def _args(
    render_format, *, high_quality: bool = False, hdr_peak_nits: int = 1000
) -> list[str]:
    return ffmpeg_render_args(
        render_format,
        high_quality=high_quality,
        hdr_peak_nits=hdr_peak_nits,
        width=1920,
        height=1080,
        fps=60,
        audio_path=Path("mix.flac"),
        audio_start_sec=5,
        audio_duration_sec=2.0,
        output_path=Path("out" + (".mov" if render_format == "prores" else ".mp4")),
    )


def _input_args(pix_fmt: str, matrix: str = "bt709") -> list[str]:
    return [
        "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", pix_fmt,
        "-s", "1920x1080", "-r", "60", "-i", "pipe:0",
        "-ss", "5", "-t", "2.0", "-i", "mix.flac",
        "-vf", f"scale=out_color_matrix={matrix}:out_range=tv",
    ]  # fmt: skip


_BT709 = [
    "-color_primaries", "bt709", "-color_trc", "bt709",
    "-colorspace", "bt709", "-color_range", "tv",
]  # fmt: skip


def test_ffmpeg_args_sdr() -> None:
    assert _args("sdr") == [
        *_input_args("rgba"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        *_BT709,
        "-c:a", "aac", "-shortest", "out.mp4",
    ]  # fmt: skip
    high = _args("sdr", high_quality=True)
    assert high[high.index("-c:v") : high.index("-pix_fmt", high.index("-c:v"))] == [
        "-c:v", "libx264", "-preset", "veryslow",
    ]  # fmt: skip


def test_ffmpeg_args_sdr10() -> None:
    assert _args("sdr10") == [
        *_input_args("rgba64le"),
        "-c:v", "libx265", "-profile:v", "main10", "-pix_fmt", "yuv420p10le",
        "-x265-params", "log-level=error", "-tag:v", "hvc1",
        *_BT709,
        "-c:a", "aac", "-shortest", "out.mp4",
    ]  # fmt: skip
    high = _args("sdr10", high_quality=True)
    assert high[high.index("-c:v") : high.index("-profile:v")] == [
        "-c:v", "libx265", "-preset", "slow",
    ]  # fmt: skip


def test_ffmpeg_args_prores_ignores_quality() -> None:
    expected = [
        *_input_args("rgba64le"),
        "-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le",
        *_BT709,
        "-c:a", "pcm_s24le", "-shortest", "out.mov",
    ]  # fmt: skip
    assert _args("prores") == expected
    assert _args("prores", high_quality=True) == expected


def test_ffmpeg_args_hdr10() -> None:
    master = (
        "G(8500,39850)B(6550,2300)R(35400,14600)WP(15635,16450)L(10000000,1)"
    )
    assert _args("hdr10") == [
        *_input_args("rgba64le", "bt2020"),
        "-c:v", "libx265", "-profile:v", "main10", "-pix_fmt", "yuv420p10le",
        "-x265-params",
        f"log-level=error:hdr10=1:master-display={master}:max-cll=1000,250",
        "-tag:v", "hvc1",
        "-color_primaries", "bt2020", "-color_trc", "smpte2084",
        "-colorspace", "bt2020nc", "-color_range", "tv",
        "-c:a", "aac", "-shortest", "out.mp4",
    ]  # fmt: skip


def test_ffmpeg_args_hdr10_metadata_follows_the_peak() -> None:
    args = _args("hdr10", hdr_peak_nits=4000, high_quality=True)
    params = args[args.index("-x265-params") + 1]
    assert "L(40000000,1)" in params
    assert params.endswith(":max-cll=4000,1000")
    assert args[args.index("-c:v") : args.index("-profile:v")] == [
        "-c:v", "libx265", "-preset", "slow",
    ]  # fmt: skip


def test_ffmpeg_args_hlg() -> None:
    assert _args("hlg") == [
        *_input_args("rgba64le", "bt2020"),
        "-c:v", "libx265", "-profile:v", "main10", "-pix_fmt", "yuv420p10le",
        "-x265-params", "log-level=error", "-tag:v", "hvc1",
        "-color_primaries", "bt2020", "-color_trc", "arib-std-b67",
        "-colorspace", "bt2020nc", "-color_range", "tv",
        "-c:a", "aac", "-shortest", "out.mp4",
    ]  # fmt: skip


def test_input_pix_fmt_follows_bit_depth() -> None:
    assert render_input_pix_fmt("sdr") == "rgba"
    assert {render_input_pix_fmt(f) for f in ("sdr10", "hdr10", "hlg", "prores")} == {
        "rgba64le"
    }
