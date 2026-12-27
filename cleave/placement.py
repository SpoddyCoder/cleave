"""Where a layer sits on the frame, and the box geometry that goes with it.

Boxes are shares of the frame, not pixels, so a preview, a 1080p render, and a
4K render agree. No OpenGL or viz imports.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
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


class Handle(NamedTuple):
    """Which edge or corner of a box is held: -1 left or top, 1 right or bottom."""

    x: int
    y: int

    @property
    def corner(self) -> bool:
        return self.x != 0 and self.y != 0


# Corners first, so one wins over the sides that meet at it.
HANDLES: tuple[Handle, ...] = (
    Handle(-1, -1),
    Handle(1, -1),
    Handle(-1, 1),
    Handle(1, 1),
    Handle(0, -1),
    Handle(0, 1),
    Handle(-1, 0),
    Handle(1, 0),
)


@dataclass(frozen=True)
class SnapLines:
    """Lines a dragged box catches on, and how near, as shares of the frame."""

    xs: tuple[float, ...]
    ys: tuple[float, ...]
    near_x: float
    near_y: float


@dataclass(frozen=True)
class SnappedBox:
    """A dragged box and the lines it sits on, for drawing guides."""

    box: Placement
    guide_xs: tuple[float, ...] = ()
    guide_ys: tuple[float, ...] = ()


_CENTRE_LINE = 0.5
_FRAME_LINES = (
    0.0,
    PLACEMENT_SAFE_MARGIN,
    _CENTRE_LINE,
    1.0 - PLACEMENT_SAFE_MARGIN,
    1.0,
)
# Rounding a centre and a size moves an edge by less than this.
_ON_LINE = 2 * 10**-_DECIMALS


def snap_lines(
    others: Iterable[Placement], near_x: float, near_y: float
) -> SnapLines:
    """The frame's edges, centre and safe margin, and the edges of *others*."""
    xs, ys = set(_FRAME_LINES), set(_FRAME_LINES)
    for box in others:
        xs.update((box.x - box.width / 2, box.x + box.width / 2))
        ys.update((box.y - box.height / 2, box.y + box.height / 2))
    return SnapLines(
        tuple(sorted(x for x in xs if 0.0 <= x <= 1.0)),
        tuple(sorted(y for y in ys if 0.0 <= y <= 1.0)),
        near_x,
        near_y,
    )


def _snap_centre(
    centre: float, size: float, lines: tuple[float, ...], near: float
) -> float:
    """*centre* moved so an edge, or the middle on the centre line, meets a line."""
    offsets = [_CENTRE_LINE - centre]
    for line in lines:
        offsets += (line - (centre - size / 2), line - (centre + size / 2))
    fits = [o for o in offsets if abs(o) <= near and 0.0 <= centre + o <= 1.0]
    return centre + min(fits, key=abs, default=0.0)


def _guides(
    edges: tuple[float, ...], centre: float | None, lines: tuple[float, ...]
) -> tuple[float, ...]:
    return tuple(
        line
        for line in lines
        if any(abs(edge - line) <= _ON_LINE for edge in edges)
        or (
            centre is not None
            and line == _CENTRE_LINE
            and abs(centre - line) <= _ON_LINE
        )
    )


def move_box(
    box: Placement, dx: float, dy: float, snap: SnapLines | None = None
) -> SnappedBox:
    """*box* moved by a share of the frame, caught on *snap*'s lines."""
    moved = clamp_placement(replace(box, x=box.x + dx, y=box.y + dy))
    if snap is None:
        return SnappedBox(moved)
    moved = clamp_placement(
        replace(
            moved,
            x=_snap_centre(moved.x, moved.width, snap.xs, snap.near_x),
            y=_snap_centre(moved.y, moved.height, snap.ys, snap.near_y),
        )
    )
    half_w, half_h = moved.width / 2, moved.height / 2
    return SnappedBox(
        moved,
        _guides((moved.x - half_w, moved.x + half_w), moved.x, snap.xs),
        _guides((moved.y - half_h, moved.y + half_h), moved.y, snap.ys),
    )


@dataclass(frozen=True)
class _ResizeAxis:
    """One axis of a resize. The edge opposite the held one stays at *fixed*."""

    side: int
    size: float
    fixed: float
    lines: tuple[float, ...]
    near: float

    @property
    def limits(self) -> tuple[float, float]:
        """Smallest and largest size that keep the centre on the frame."""
        if self.side > 0:
            low, high = -2 * self.fixed, 2 * (1.0 - self.fixed)
        else:
            low, high = 2 * (self.fixed - 1.0), 2 * self.fixed
        # The size the drag began with always fits, whatever rounding says.
        return (
            min(self.size, max(PLACEMENT_SIZE_MIN, low)),
            max(self.size, min(PLACEMENT_SIZE_MAX, high)),
        )

    def scale_limits(self) -> tuple[float, float]:
        low, high = self.limits
        return low / self.size, high / self.size

    def snaps(self, scale: float) -> list[tuple[float, float]]:
        """(how near, scale) for each line the held edge could catch on."""
        if self.near <= 0.0:
            return []
        found: list[tuple[float, float]] = []
        for line in self.lines:
            size = (line - self.fixed) * self.side
            gap = abs(size - self.size * scale) / self.near
            if gap <= 1.0:
                found.append((gap, size / self.size))
        return found


def resize_box(
    box: Placement,
    handle: Handle,
    dx: float,
    dy: float,
    *,
    frame_aspect: float,
    snap: SnapLines | None = None,
) -> SnappedBox:
    """*box* with *handle* dragged by a share of the frame.

    The opposite edge or corner stays put. A corner keeps the box's shape,
    following the pointer along the box's diagonal; a side stretches it.
    *frame_aspect* is the frame's width over its height.
    """
    x_axis = _ResizeAxis(
        handle.x,
        box.width,
        box.x - handle.x * box.width / 2,
        snap.xs if snap else (),
        snap.near_x if snap else 0.0,
    )
    y_axis = _ResizeAxis(
        handle.y,
        box.height,
        box.y - handle.y * box.height / 2,
        snap.ys if snap else (),
        snap.near_y if snap else 0.0,
    )
    held = [axis for axis in (x_axis, y_axis) if axis.side]
    if handle.corner:
        across, down = box.width * frame_aspect, box.height
        along = handle.x * dx * frame_aspect * across + handle.y * dy * down
        scale = 1.0 + along / (across * across + down * down)
    elif handle.x:
        scale = 1.0 + handle.x * dx / box.width
    else:
        scale = 1.0 + handle.y * dy / box.height
    low = max(axis.scale_limits()[0] for axis in held)
    high = min(axis.scale_limits()[1] for axis in held)
    scale = max(low, min(high, scale))
    near = [s for axis in held for s in axis.snaps(scale) if low <= s[1] <= high]
    if near:
        scale = min(near)[1]
    width = box.width * (scale if handle.x else 1.0)
    height = box.height * (scale if handle.y else 1.0)
    resized = clamp_placement(
        Placement(
            x=x_axis.fixed + handle.x * width / 2,
            y=y_axis.fixed + handle.y * height / 2,
            width=width,
            height=height,
        )
    )
    if snap is None:
        return SnappedBox(resized)
    edge_x = resized.x + handle.x * resized.width / 2
    edge_y = resized.y + handle.y * resized.height / 2
    return SnappedBox(
        resized,
        _guides((edge_x,), None, snap.xs) if handle.x else (),
        _guides((edge_y,), None, snap.ys) if handle.y else (),
    )
