"""OpenGL integration: the HDR display transform and the HDR encode pass."""

from __future__ import annotations

import struct

import numpy as np
import pytest

pygame = pytest.importorskip("pygame")
from OpenGL.GL import (  # noqa: E402
    GL_COLOR_BUFFER_BIT,
    GL_FLOAT,
    GL_FRAMEBUFFER,
    GL_RGBA,
    glBindFramebuffer,
    glClear,
    glClearColor,
    glReadPixels,
)

from cleave.gl_color_format import RGBA16F  # noqa: E402
from cleave.gl_compositor import GlCompositor  # noqa: E402
from cleave.gl_post_process import GlPostProcess  # noqa: E402
from cleave.output_encoding import (  # noqa: E402
    BT709_TO_BT2020,
    OutputEncoding,
    pq_encode,
)
from cleave.viz.post_fx import apply_display_transform  # noqa: E402

W, H = 32, 32
# Half-float resolution near 0.5 to 1.0 is about 0.0005.
HALF = 1e-3

PQ_OUTPUT = OutputEncoding(bits=10, transfer="pq", peak_nits=1000, sdr_white_nits=203)
HLG_OUTPUT = OutputEncoding(bits=10, transfer="hlg", peak_nits=1000, sdr_white_nits=203)


@pytest.fixture
def gl_float():
    pygame.init()
    pygame.display.set_mode((W, H), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    comp = GlCompositor(
        content_width=W,
        content_height=H,
        display_width=W,
        display_height=H,
        color_format=RGBA16F,
    )
    comp.init()
    pp = GlPostProcess(color_format=RGBA16F)
    pp.init()
    try:
        yield comp, pp
    finally:
        pp.destroy()
        comp.destroy()
        pygame.quit()


def _fill(comp: GlCompositor, rgb: tuple[float, float, float]) -> None:
    glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
    glClearColor(*rgb, 1.0)
    glClear(GL_COLOR_BUFFER_BIT)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)


def _block(comp: GlCompositor) -> np.ndarray:
    glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
    raw = glReadPixels(0, 0, W, H, GL_RGBA, GL_FLOAT)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    values = struct.unpack(f"{W * H * 4}f", bytes(raw))
    return np.array(values, dtype=np.float64).reshape(H * W, 4)[:, :3]


def _pixel(comp: GlCompositor) -> np.ndarray:
    return _block(comp)[0]


def _encode(comp: GlCompositor, pp: GlPostProcess, output: OutputEncoding) -> None:
    pp.apply_hdr_encode(comp.content_texture_id, W, H, output)


def test_sdr_white_encodes_to_its_pq_code(gl_float) -> None:
    comp, pp = gl_float
    _fill(comp, (1.0, 1.0, 1.0))
    _encode(comp, pp, PQ_OUTPUT)
    assert _pixel(comp) == pytest.approx([0.5806] * 3, abs=HALF)


def test_hdr_peak_encodes_to_the_peak_pq_code(gl_float) -> None:
    comp, pp = gl_float
    white = PQ_OUTPUT.display_white
    _fill(comp, (white, white, white))
    _encode(comp, pp, PQ_OUTPUT)
    peak_code = float(pq_encode(1000.0))
    assert _pixel(comp) == pytest.approx([peak_code] * 3, abs=HALF)
    # Past the peak clamps there.
    _fill(comp, (white * 1.5,) * 3)
    _encode(comp, pp, PQ_OUTPUT)
    assert _pixel(comp) == pytest.approx([peak_code] * 3, abs=HALF)


def test_sdr_white_lands_at_the_hlg_reference_level(gl_float) -> None:
    """BT.2408: HLG reference white, 203 nits on a 1000-nit display, is 75%."""
    comp, pp = gl_float
    _fill(comp, (1.0, 1.0, 1.0))
    _encode(comp, pp, HLG_OUTPUT)
    assert _pixel(comp) == pytest.approx([0.75] * 3, abs=2e-3)
    white = HLG_OUTPUT.display_white
    _fill(comp, (white, white, white))
    _encode(comp, pp, HLG_OUTPUT)
    assert _pixel(comp) == pytest.approx([1.0] * 3, abs=HALF)


@pytest.mark.parametrize(
    "primary", [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)]
)
def test_bt709_primaries_land_inside_bt2020(gl_float, primary) -> None:
    comp, pp = gl_float
    _fill(comp, primary)
    _encode(comp, pp, PQ_OUTPUT)
    code = _pixel(comp)
    # Inside BT.2020: every channel carries some light, the primary's most.
    assert np.all(code > 0.1)
    assert int(np.argmax(code)) == primary.index(1.0)
    nits = np.array(BT709_TO_BT2020) @ (np.array(primary) * 203.0)
    assert code == pytest.approx(pq_encode(nits), abs=HALF)


def test_10bit_dither_after_the_encode_works_on_code_values(gl_float) -> None:
    comp, pp = gl_float
    _fill(comp, (1.0, 1.0, 1.0))
    _encode(comp, pp, PQ_OUTPUT)
    pp.apply_output_dither(comp.content_texture_id, W, H, bits=10)
    reds = _block(comp)[:, 0]
    step = 1.0 / 1023.0
    assert reds.max() - reds.min() > step * 0.5
    assert np.all(np.abs(reds - 0.5806) <= step + HALF)


def test_hdr_display_transform_passes_highlights_up_to_the_peak(gl_float) -> None:
    comp, pp = gl_float
    white = PQ_OUTPUT.display_white
    # 1.4 is past SDR white, which the SDR transform rolls off...
    _fill(comp, (1.4, 1.4, 1.4))
    apply_display_transform(pp, comp.content_texture_id, W, H)
    assert _pixel(comp)[0] < 1.4 - 0.05
    # ...and well under the HDR knee, which leaves it alone.
    _fill(comp, (1.4, 1.4, 1.4))
    apply_display_transform(pp, comp.content_texture_id, W, H, white=white)
    assert _pixel(comp) == pytest.approx([1.4] * 3, abs=HALF * 2)
    # Past the HDR peak it rolls off, as SDR does past 1.0.
    over = white * 1.5
    _fill(comp, (over, over, over))
    apply_display_transform(pp, comp.content_texture_id, W, H, white=white)
    assert _pixel(comp)[0] < over - 0.1


def test_hdr_display_transform_matches_sdr_scaled(gl_float) -> None:
    """The HDR curve is the SDR curve with every value scaled by the peak."""
    comp, pp = gl_float
    white = PQ_OUTPUT.display_white
    colour = (1.3, 0.9, 0.4)
    _fill(comp, colour)
    apply_display_transform(pp, comp.content_texture_id, W, H)
    sdr = _pixel(comp)
    _fill(comp, tuple(c * white for c in colour))
    apply_display_transform(pp, comp.content_texture_id, W, H, white=white)
    assert _pixel(comp) / white == pytest.approx(sdr, abs=2e-3)
