from __future__ import annotations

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
    offered_render_formats,
    render_format_unavailable_reason,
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
    assert offered_render_formats(lambda: frozenset()) == ("sdr",)


def test_missing_encoder_names_the_encoder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "cleave.render_formats.PIPELINE_RENDER_FORMATS",
        frozenset(PROJECT_RENDER_FORMATS),
    )
    reason = render_format_unavailable_reason("hdr10", frozenset({"libx264"}))
    assert reason == "HDR10 (HEVC) needs the HEVC encoder, and this FFmpeg has none."
    assert offered_render_formats(lambda: frozenset({"libx264", "prores_ks"})) == (
        "sdr",
        "prores",
    )
    assert offered_render_formats(lambda: parse_encoder_names(_LISTING)) == (
        PROJECT_RENDER_FORMATS
    )


def test_formats_the_pipeline_cannot_write_are_refused() -> None:
    encoders = parse_encoder_names(_LISTING)
    for render_format in PROJECT_RENDER_FORMATS:
        reason = render_format_unavailable_reason(render_format, encoders)
        assert (reason is None) == (render_format in PIPELINE_RENDER_FORMATS)
