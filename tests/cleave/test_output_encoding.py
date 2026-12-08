from __future__ import annotations

import numpy as np
import pytest

from cleave.output_encoding import (
    SDR_OUTPUT,
    OutputEncoding,
    frame_average_light_nits,
    hlg_oetf,
    pq_decode,
    pq_encode,
    render_output_encoding,
)


def test_render_output_encoding_per_format() -> None:
    assert render_output_encoding("sdr") == SDR_OUTPUT
    assert render_output_encoding("sdr10") == OutputEncoding(bits=10)
    assert render_output_encoding("prores") == OutputEncoding(bits=10)
    hdr10 = render_output_encoding("hdr10", peak_nits=1500, sdr_white_nits=180)
    assert (hdr10.bits, hdr10.transfer, hdr10.peak_nits, hdr10.sdr_white_nits) == (
        10,
        "pq",
        1500,
        180,
    )
    assert render_output_encoding("hlg").transfer == "hlg"


def test_display_white_is_one_for_sdr_and_the_peak_in_display_values() -> None:
    assert SDR_OUTPUT.display_white == 1.0
    assert OutputEncoding(bits=10).display_white == 1.0
    hdr = OutputEncoding(bits=10, transfer="pq", peak_nits=1000, sdr_white_nits=203)
    # Display value d is light d ** 2.2 times SDR white.
    assert hdr.display_white**2.2 * 203 == pytest.approx(1000)


def test_pq_reference_points() -> None:
    assert float(pq_encode(203.0)) == pytest.approx(0.5806, abs=1e-3)
    assert float(pq_encode(1000.0)) == pytest.approx(0.7518, abs=1e-3)
    assert float(pq_encode(10000.0)) == pytest.approx(1.0)
    assert float(pq_decode(pq_encode(437.0))) == pytest.approx(437.0)


def test_hlg_oetf_reference_points() -> None:
    assert float(hlg_oetf(1.0 / 12.0)) == pytest.approx(0.5)
    assert float(hlg_oetf(1.0)) == pytest.approx(1.0, abs=1e-6)


def test_hlg_system_gamma() -> None:
    assert OutputEncoding(transfer="hlg", peak_nits=1000).hlg_system_gamma == 1.2
    assert OutputEncoding(
        transfer="hlg", peak_nits=2000
    ).hlg_system_gamma == pytest.approx(1.2 + 0.42 * np.log10(2.0))


def test_frame_average_light_uses_each_pixels_brightest_channel() -> None:
    width, height = 32, 16
    pixels = np.zeros((height, width, 4), dtype="<u2")
    pixels[..., 1] = int(round(float(pq_encode(400.0)) * 65535))
    pixels[: height // 2, ..., 1] = 0
    nits = frame_average_light_nits(pixels.tobytes(), width, height)
    assert nits == pytest.approx(200.0, rel=0.01)
