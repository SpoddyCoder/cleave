"""Tests for shared GL color attachment formats."""

from __future__ import annotations

import pytest

pygame = pytest.importorskip("pygame")

from OpenGL.GL import (  # noqa: E402
    GL_HALF_FLOAT,
    GL_RGBA16F,
    GL_RGBA8,
    GL_UNSIGNED_BYTE,
)

import cleave.gl_color_format as gl_color_format  # noqa: E402
from cleave.gl_color_format import (  # noqa: E402
    NO_RGBA16F_REASON,
    RGBA16F,
    RGBA8,
    SOFTWARE_RENDERER_REASON,
    HighPrecisionSupport,
    detect_high_precision_support,
    probe_rgba16f_framebuffer,
    require_supported_color_format,
    resolve_color_format,
)

SUPPORTED = HighPrecisionSupport(True)
UNSUPPORTED = HighPrecisionSupport(False, NO_RGBA16F_REASON)


def test_resolve_color_format_auto_is_16bit_on_capable_hardware() -> None:
    assert resolve_color_format("auto", SUPPORTED) is RGBA16F


def test_resolve_color_format_off_is_8bit_on_capable_hardware() -> None:
    assert resolve_color_format("off", SUPPORTED) is RGBA8


def test_resolve_color_format_falls_back_to_8bit_without_support() -> None:
    assert resolve_color_format("auto", UNSUPPORTED) is RGBA8
    assert resolve_color_format("off", UNSUPPORTED) is RGBA8


@pytest.mark.parametrize(
    "renderer",
    ["llvmpipe (LLVM 15.0.7, 256 bits)", "Microsoft Basic Render Driver"],
)
def test_detect_high_precision_support_rejects_software_renderer(
    renderer: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    probed: list[bool] = []
    monkeypatch.setattr(
        gl_color_format,
        "probe_rgba16f_framebuffer",
        lambda *_a: probed.append(True) or True,
    )
    support = detect_high_precision_support(renderer)
    assert support == HighPrecisionSupport(False, SOFTWARE_RENDERER_REASON)
    assert probed == []


def test_detect_high_precision_support_rejects_failed_probe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(gl_color_format, "probe_rgba16f_framebuffer", lambda *_a: False)
    support = detect_high_precision_support("NVIDIA GeForce RTX 4070/PCIe/SSE2")
    assert support == HighPrecisionSupport(False, NO_RGBA16F_REASON)


def test_detect_high_precision_support_accepts_hardware_with_rgba16f(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(gl_color_format, "probe_rgba16f_framebuffer", lambda *_a: True)
    support = detect_high_precision_support("D3D12 (NVIDIA GeForce RTX 4070)")
    assert support == HighPrecisionSupport(True)


def test_high_precision_support_probes_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(gl_color_format, "_support", None)
    monkeypatch.setattr(
        "cleave.preview_quality_default.current_gl_renderer",
        lambda: calls.append("renderer") or "llvmpipe",
    )
    assert gl_color_format.probed_high_precision_support() is None
    first = gl_color_format.high_precision_support()
    assert gl_color_format.high_precision_support() is first
    assert gl_color_format.probed_high_precision_support() is first
    assert calls == ["renderer"]


def test_require_supported_color_format_accepts_rgba8_without_gl() -> None:
    require_supported_color_format(RGBA8, 64, 64)


def test_rgba8_constants() -> None:
    assert RGBA8.internal_format == GL_RGBA8
    assert RGBA8.pixel_type == GL_UNSIGNED_BYTE
    assert RGBA8.moderngl_external_dtype == "u1"
    assert RGBA8.moderngl_internal_dtype == "f1"


def test_rgba16f_constants() -> None:
    assert RGBA16F.internal_format == GL_RGBA16F
    assert RGBA16F.pixel_type == GL_HALF_FLOAT
    assert RGBA16F.moderngl_external_dtype == "f2"
    assert RGBA16F.moderngl_internal_dtype == "f2"


@pytest.fixture(scope="module")
def pygame_gl() -> None:
    pygame.init()
    pygame.display.set_mode((64, 64), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    yield
    pygame.quit()


def test_probe_rgba16f_framebuffer_complete(pygame_gl: None) -> None:
    assert probe_rgba16f_framebuffer(64, 64) is True


def test_eight_bit_reason_names_the_setting_or_the_machine() -> None:
    from cleave.gl_color_format import (
        HIGH_PRECISION_OFF_REASON,
        SOFTWARE_RENDERER_REASON,
        eight_bit_reason,
    )

    supported = HighPrecisionSupport(True)
    software = HighPrecisionSupport(False, SOFTWARE_RENDERER_REASON)
    assert eight_bit_reason("auto", supported) is None
    assert eight_bit_reason("auto", None) is None
    assert eight_bit_reason("off", supported) == HIGH_PRECISION_OFF_REASON
    assert eight_bit_reason("auto", software) == SOFTWARE_RENDERER_REASON


def test_applied_eight_bit_reason_follows_the_resolved_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(gl_color_format, "_applied_setting", None)
    monkeypatch.setattr(gl_color_format, "_support", HighPrecisionSupport(True))
    assert gl_color_format.applied_eight_bit_reason() is None
    gl_color_format.render_color_format("off")
    assert (
        gl_color_format.applied_eight_bit_reason()
        == gl_color_format.HIGH_PRECISION_OFF_REASON
    )
    gl_color_format.render_color_format("auto")
    assert gl_color_format.applied_eight_bit_reason() is None
