"""How a finished frame is encoded for its output: SDR, or HDR in PQ or HLG.

The pipeline's values are display values treated as gamma 2.2, with SDR
white at 1.0. An SDR output quantises them as they are. An HDR render puts
1.0 at *sdr_white_nits*, lets highlights reach *peak_nits*, and encodes the
result as BT.2020 PQ (HDR10) or HLG code values (``GlPostProcess.apply_hdr_encode``).
Live play, stills, and the editor window are always SDR.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

from cleave.config_schema.project_render import (
    DEFAULT_HDR_PEAK_NITS,
    DEFAULT_SDR_WHITE_NITS,
    ProjectRenderFormat,
    render_format_bit_depth,
)

# Display values are treated as gamma 2.2 by every colour pass.
DISPLAY_GAMMA = 2.2

OutputTransfer = Literal["sdr", "pq", "hlg"]

PQ_MAX_NITS = 10000.0
_PQ_M1 = 2610.0 / 16384.0
_PQ_M2 = 2523.0 / 4096.0 * 128.0
_PQ_C1 = 3424.0 / 4096.0
_PQ_C2 = 2413.0 / 4096.0 * 32.0
_PQ_C3 = 2392.0 / 4096.0 * 32.0

HLG_A = 0.17883277
HLG_B = 1.0 - 4.0 * HLG_A
HLG_C = 0.5 - HLG_A * float(np.log(4.0 * HLG_A))

# BT.2020 luminance weights, for the HLG inverse OOTF.
BT2020_LUMA = (0.2627, 0.6780, 0.0593)

# Linear BT.709 RGB to linear BT.2020 RGB (BT.2087), row-major.
BT709_TO_BT2020 = (
    (0.6274039, 0.3292830, 0.0433131),
    (0.0690973, 0.9195404, 0.0113623),
    (0.0163914, 0.0880133, 0.8955953),
)


@dataclass(frozen=True)
class OutputEncoding:
    """Bits per channel and transfer the finished frame is written in."""

    bits: int = 8
    transfer: OutputTransfer = "sdr"
    peak_nits: int = DEFAULT_HDR_PEAK_NITS
    sdr_white_nits: int = DEFAULT_SDR_WHITE_NITS

    @property
    def hdr(self) -> bool:
        return self.transfer != "sdr"

    @property
    def display_white(self) -> float:
        """The display value the HDR peak sits at, with SDR white at 1.0.

        The display transform rolls highlights off towards this instead of
        towards 1.0. 1.0 for SDR.
        """
        if not self.hdr:
            return 1.0
        return (self.peak_nits / self.sdr_white_nits) ** (1.0 / DISPLAY_GAMMA)

    @property
    def hlg_system_gamma(self) -> float:
        """BT.2100 HLG system gamma for a display of *peak_nits*."""
        return 1.2 + 0.42 * float(np.log10(self.peak_nits / 1000.0))


SDR_OUTPUT = OutputEncoding()


def render_output_encoding(
    render_format: ProjectRenderFormat,
    *,
    peak_nits: int = DEFAULT_HDR_PEAK_NITS,
    sdr_white_nits: int = DEFAULT_SDR_WHITE_NITS,
) -> OutputEncoding:
    """The encoding an offline render in *render_format* writes."""
    transfer: OutputTransfer = "sdr"
    if render_format == "hdr10":
        transfer = "pq"
    elif render_format == "hlg":
        transfer = "hlg"
    return OutputEncoding(
        bits=render_format_bit_depth(render_format),
        transfer=transfer,
        peak_nits=peak_nits,
        sdr_white_nits=sdr_white_nits,
    )


def pq_encode(nits: np.ndarray | float) -> np.ndarray:
    """SMPTE ST 2084 code value (0..1) for absolute luminance in nits."""
    y = np.clip(np.asarray(nits, dtype=np.float64) / PQ_MAX_NITS, 0.0, 1.0) ** _PQ_M1
    return ((_PQ_C1 + _PQ_C2 * y) / (1.0 + _PQ_C3 * y)) ** _PQ_M2


def pq_decode(code: np.ndarray | float) -> np.ndarray:
    """Absolute luminance in nits for a SMPTE ST 2084 code value (0..1)."""
    e = np.clip(np.asarray(code, dtype=np.float64), 0.0, 1.0) ** (1.0 / _PQ_M2)
    y = np.maximum(e - _PQ_C1, 0.0) / (_PQ_C2 - _PQ_C3 * e)
    return PQ_MAX_NITS * y ** (1.0 / _PQ_M1)


def hlg_oetf(scene: np.ndarray | float) -> np.ndarray:
    """BT.2100 HLG OETF: normalised scene light (0..1) to code value (0..1)."""
    e = np.clip(np.asarray(scene, dtype=np.float64), 0.0, 1.0)
    low = np.sqrt(3.0 * e)
    high = HLG_A * np.log(np.maximum(12.0 * e - HLG_B, 1e-12)) + HLG_C
    return np.where(e <= 1.0 / 12.0, low, high)


def frame_average_light_nits(rgba64: bytes, width: int, height: int) -> float:
    """Average of each pixel's brightest channel, in nits, for a PQ frame.

    *rgba64* is the ``rgba64le`` readback piped to FFmpeg. Samples every
    eighth pixel each way, which is plenty for an average and cheap enough
    to run on every frame. The HDR10 MaxFALL is the largest of these.
    """
    pixels = np.frombuffer(rgba64, dtype="<u2").reshape(height, width, 4)
    sample = pixels[::8, ::8, :3].max(axis=-1)
    return float(pq_decode(sample / 65535.0).mean())
