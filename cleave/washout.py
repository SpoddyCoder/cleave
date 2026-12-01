"""Washout: the share of a frame that stacked layers have left bright and grey.

Black-key and screen lift every colour channel of what lies beneath, so where
layers overlap the darkest channel climbs towards the brightest and the colour
drains out long before anything reaches white. A sample counts as washed out
when it is bright (luma at or above ``WASHOUT_LUMA``) and grey (HSV saturation
at or below ``WASHOUT_SATURATION``). The Mixer's washout lamp and the visual
limiter both read this, from a tone grid (``GlPostProcess.queue_tone_grid``).
"""

from __future__ import annotations

import numpy as np

WASHOUT_LUMA = 0.7
WASHOUT_SATURATION = 0.25


def washout_fraction(grid: np.ndarray, *, luma_scale: float = 1.0) -> float:
    """The share of a tone *grid*'s (luma, saturation) samples that are bright
    and grey.

    *luma_scale* multiplies each luma first, so a caller that has dimmed the
    frame can ask how washed out it would be without that.
    """
    if grid.size == 0:
        return 0.0
    luma = grid[..., 0] * luma_scale
    saturation = grid[..., 1]
    return float(np.mean((luma >= WASHOUT_LUMA) & (saturation <= WASHOUT_SATURATION)))
