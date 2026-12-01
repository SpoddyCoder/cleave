"""NumPy reference for the colour blend shader (``_COLOUR_BLEND_FRAG``).

8-bit only: ``fit_gamut`` keeps colours inside 0 to 1.
"""

from __future__ import annotations

import numpy as np

from cleave.viz.post_fx import fit_gamut, linear_to_oklab

DISPLAY_GAMMA = 2.2
LEAD_POWER = 4.0
WEIGHT_FLOOR = 1e-12
CHROMA_FLOOR = 1e-6


def _signed_pow(c: np.ndarray, exponent: float) -> np.ndarray:
    return np.sign(c) * np.abs(c) ** exponent


def _to_oklab(rgb: np.ndarray) -> np.ndarray:
    return linear_to_oklab(_signed_pow(np.asarray(rgb, dtype=np.float64), DISPLAY_GAMMA))


def _hue_dir(lab: np.ndarray, chroma: float) -> np.ndarray:
    return lab[1:] / max(chroma, CHROMA_FLOOR)


def _weighted_ab(dst: np.ndarray, src: np.ndarray) -> np.ndarray:
    c_dst = float(np.linalg.norm(dst[1:]))
    c_src = float(np.linalg.norm(src[1:]))
    w_dst = (max(dst[0], 0.0) * c_dst) ** LEAD_POWER
    w_src = (max(src[0], 0.0) * c_src) ** LEAD_POWER
    total = w_dst + w_src
    if total <= WEIGHT_FLOOR:
        return src[1:] if src[0] > dst[0] else dst[1:]
    chroma = (w_dst * c_dst + w_src * c_src) / total
    hue = w_dst * _hue_dir(dst, c_dst) + w_src * _hue_dir(src, c_src)
    hue_len = float(np.linalg.norm(hue))
    if hue_len <= CHROMA_FLOOR * total:
        hue = _hue_dir(src, c_src) if w_src >= w_dst else _hue_dir(dst, c_dst)
        hue_len = float(np.linalg.norm(hue))
    return hue / max(hue_len, CHROMA_FLOOR) * chroma


def colour_blend(dst_rgb, src_rgb, *, variant: int = 0) -> np.ndarray:
    """Display RGB of *src_rgb* blended onto *dst_rgb* (both display RGB, 0..1).

    *variant* 0 is ``colour``, 1 is ``lighter-colour``.
    """
    d = _to_oklab(dst_rgb)
    s = _to_oklab(src_rgb)
    l_dst = max(d[0], 0.0)
    l_src = max(s[0], 0.0)
    y_dst = l_dst**3
    y_src = l_src**3
    lightness = float(np.cbrt(y_dst + y_src - min(y_dst, 1.0) * min(y_src, 1.0)))
    if variant == 0:
        ab = _weighted_ab(d, s)
    else:
        ab = s[1:] if s[0] > d[0] else d[1:]
    lab = np.array([lightness, ab[0], ab[1]])
    return np.clip(_signed_pow(fit_gamut(lab[np.newaxis])[0], 1.0 / DISPLAY_GAMMA), 0.0, 1.0)


def screen(dst_rgb, src_rgb) -> np.ndarray:
    """Black-key (screen) per channel, for comparison."""
    dst = np.asarray(dst_rgb, dtype=np.float64)
    src = np.asarray(src_rgb, dtype=np.float64)
    return 1.0 - (1.0 - dst) * (1.0 - src)


def hsv_saturation(rgb) -> float:
    rgb = np.asarray(rgb, dtype=np.float64)
    hi = float(rgb.max())
    return 0.0 if hi <= 0.0 else (hi - float(rgb.min())) / hi


def oklab_hue(rgb) -> float:
    lab = _to_oklab(rgb)
    return float(np.arctan2(lab[2], lab[1]))
