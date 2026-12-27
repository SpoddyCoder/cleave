"""Where a layer sits on the frame, and the box geometry that goes with it.

Boxes are shares of the frame, not pixels, so a preview, a 1080p render, and a
4K render agree. No OpenGL or viz imports.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, NamedTuple

PLACEMENT_SIZE_MIN = 0.05
PLACEMENT_SIZE_MAX = 1.0
EDGE_SOFTNESS_PCT_MIN = 0
EDGE_SOFTNESS_PCT_MAX = 100

# Gap a corner spot leaves to the frame edges, as a share of each side.
PLACEMENT_SAFE_MARGIN = 0.05

# Kept to this many places, so repeated steps do not drift and saves stay short.
_DECIMALS = 4

PlacementSpot = Literal[
    "top_left", "top_right", "bottom_left", "bottom_right", "centre", "full_frame"
]


@dataclass(frozen=True)
class Placement:
    """A box on the frame."""

    x: float  # centre, 0 to 1 across the frame
    y: float  # centre, 0 to 1 down the frame
    width: float  # share of the frame width
    height: float  # share of the frame height


FULL_FRAME = Placement(0.5, 0.5, 1.0, 1.0)


class PixelBox(NamedTuple):
    """A box in frame pixels from the top left. It may hang off the frame."""

    x: int
    y: int
    width: int
    height: int


def _clamp(value: float, low: float, high: float) -> float:
    return round(max(low, min(high, float(value))), _DECIMALS)


def clamp_placement(box: Placement) -> Placement:
    """*box* with its centre on the frame and its size in range.

    The box may hang off an edge, but part of it always shows.
    """
    return Placement(
        x=_clamp(box.x, 0.0, 1.0),
        y=_clamp(box.y, 0.0, 1.0),
        width=_clamp(box.width, PLACEMENT_SIZE_MIN, PLACEMENT_SIZE_MAX),
        height=_clamp(box.height, PLACEMENT_SIZE_MIN, PLACEMENT_SIZE_MAX),
    )


def clamp_edge_softness_pct(value: float) -> int:
    return max(EDGE_SOFTNESS_PCT_MIN, min(EDGE_SOFTNESS_PCT_MAX, int(round(value))))


def box_pixels(box: Placement, frame_width: int, frame_height: int) -> PixelBox:
    """*box* on a frame of this size, on whole pixels."""
    width = max(1, round(box.width * frame_width))
    height = max(1, round(box.height * frame_height))
    return PixelBox(
        x=round(box.x * frame_width - width / 2),
        y=round(box.y * frame_height - height / 2),
        width=width,
        height=height,
    )


def edge_softness_pixels(softness: float, width: float, height: float) -> float:
    """How far in from the edge a box fades. *softness* 1 reaches its middle."""
    return max(0.0, min(1.0, softness)) * min(width, height) / 2


def placement_at_spot(box: Placement, spot: PlacementSpot) -> Placement:
    """*box* moved to a usual spot. Only ``full_frame`` changes its size."""
    if spot == "full_frame":
        return FULL_FRAME
    if spot == "centre":
        return clamp_placement(Placement(0.5, 0.5, box.width, box.height))

    def near(size: float) -> float:
        # A box too big for the margin on both sides sits in the middle.
        return min(PLACEMENT_SAFE_MARGIN, (1.0 - size) / 2) + size / 2

    x, y = near(box.width), near(box.height)
    return clamp_placement(
        Placement(
            x=1.0 - x if spot.endswith("right") else x,
            y=1.0 - y if spot.startswith("bottom") else y,
            width=box.width,
            height=box.height,
        )
    )
