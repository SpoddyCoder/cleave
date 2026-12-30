"""Where a layer or a card sits on the frame, and the box geometry that goes with it.

Boxes are shares of the frame, not pixels, so a preview, a 1080p render, and a
4K render agree. No OpenGL or viz imports.
"""

from __future__ import annotations

import math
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
    "top-left",
    "top",
    "top-right",
    "left",
    "centre",
    "right",
    "bottom-left",
    "bottom",
    "bottom-right",
]

# Each spot's point on the frame, or on a card anchored by it: 0 at the left or
# top edge, 1 at the far one. In reading order, three to a row.
_SPOT_POINTS: dict[PlacementSpot, tuple[float, float]] = {
    "top-left": (0.0, 0.0),
    "top": (0.5, 0.0),
    "top-right": (1.0, 0.0),
    "left": (0.0, 0.5),
    "centre": (0.5, 0.5),
    "right": (1.0, 0.5),
    "bottom-left": (0.0, 1.0),
    "bottom": (0.5, 1.0),
    "bottom-right": (1.0, 1.0),
}
PLACEMENT_SPOTS: tuple[PlacementSpot, ...] = tuple(_SPOT_POINTS)


@dataclass(frozen=True)
class Placement:
    """A box on the frame."""

    x: float  # centre, 0 to 1 across the frame
    y: float  # centre, 0 to 1 down the frame
    width: float  # share of the frame width
    height: float  # share of the frame height


FULL_FRAME = Placement(0.5, 0.5, 1.0, 1.0)


class SizeLimits(NamedTuple):
    """Smallest and largest width and height a box may have."""

    width: tuple[float, float]
    height: tuple[float, float]


LAYER_SIZES = SizeLimits(
    (PLACEMENT_SIZE_MIN, PLACEMENT_SIZE_MAX), (PLACEMENT_SIZE_MIN, PLACEMENT_SIZE_MAX)
)
# For a box whose size is not its own to choose, such as a card's.
ANY_SIZE = SizeLimits((0.0, math.inf), (0.0, math.inf))


class PixelBox(NamedTuple):
    """A box in frame pixels from the top left. It may hang off the frame."""

    x: int
    y: int
    width: int
    height: int


def _clamp(value: float, low: float, high: float) -> float:
    return round(max(low, min(high, float(value))), _DECIMALS)


def clamp_placement(box: Placement, sizes: SizeLimits = LAYER_SIZES) -> Placement:
    """*box* with its centre on the frame and its size in range.

    The box may hang off an edge, but part of it always shows.
    """
    return Placement(
        x=_clamp(box.x, 0.0, 1.0),
        y=_clamp(box.y, 0.0, 1.0),
        width=_clamp(box.width, *sizes.width),
        height=_clamp(box.height, *sizes.height),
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
    """*box* moved to a spot, just in from the edges it is near, at its own size."""

    def along(point: float, size: float) -> float:
        # A box too big for the margin on both sides sits in the middle.
        near = min(PLACEMENT_SAFE_MARGIN, (1.0 - size) / 2) + size / 2
        return near + point * (1.0 - 2 * near)

    x, y = _SPOT_POINTS[spot]
    return clamp_placement(
        replace(box, x=along(x, box.width), y=along(y, box.height))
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
    box: Placement,
    dx: float,
    dy: float,
    snap: SnapLines | None = None,
    sizes: SizeLimits = LAYER_SIZES,
) -> SnappedBox:
    """*box* moved by a share of the frame, caught on *snap*'s lines."""
    moved = clamp_placement(replace(box, x=box.x + dx, y=box.y + dy), sizes)
    if snap is None:
        return SnappedBox(moved)
    moved = clamp_placement(
        replace(
            moved,
            x=_snap_centre(moved.x, moved.width, snap.xs, snap.near_x),
            y=_snap_centre(moved.y, moved.height, snap.ys, snap.near_y),
        ),
        sizes,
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
    sizes: tuple[float, float]

    @property
    def limits(self) -> tuple[float, float]:
        """Smallest and largest size that keep the centre on the frame."""
        if self.side > 0:
            low, high = -2 * self.fixed, 2 * (1.0 - self.fixed)
        else:
            low, high = 2 * (self.fixed - 1.0), 2 * self.fixed
        # The size the drag began with always fits, whatever rounding says.
        return (
            min(self.size, max(self.sizes[0], low)),
            max(self.size, min(self.sizes[1], high)),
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
    sizes: SizeLimits = LAYER_SIZES,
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
        sizes.width,
    )
    y_axis = _ResizeAxis(
        handle.y,
        box.height,
        box.y - handle.y * box.height / 2,
        snap.ys if snap else (),
        snap.near_y if snap else 0.0,
        sizes.height,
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
        ),
        sizes,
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


# A card is held by one of the nine points the spots use.
CardAnchor = PlacementSpot
CARD_ANCHORS: tuple[CardAnchor, ...] = PLACEMENT_SPOTS

CARD_SCALE_MIN = 0.25
CARD_SCALE_MAX = 4.0
CARD_WRAP_WIDTH_MIN = 0.05
CARD_WRAP_WIDTH_MAX = 1.0
# The widest a card starts when wrap is first turned on.
CARD_WRAP_WIDTH_FIRST = 0.4

# A card's top and bottom follow from its text, so only these can be dragged.
CARD_HANDLES: tuple[Handle, ...] = tuple(h for h in HANDLES if h.x)


@dataclass(frozen=True)
class CardPlacement:
    """Where a card sits and how big it is. The card grows away from its anchor.

    The rest of its size comes from its text, so a box takes the card's
    measured width and height as well, as shares of the frame.
    """

    anchor: CardAnchor
    x: float  # the anchor, 0 to 1 across the frame
    y: float  # the anchor, 0 to 1 down the frame
    scale: float = 1.0
    # On holds the card to ``wrap_width``. Off fits its longest line.
    wrap: bool = False
    # The card's width as a share of the frame's, kept while wrap is off.
    # None until wrap is first turned on.
    wrap_width: float | None = None

    @property
    def held_width(self) -> float | None:
        """The width the card's text wraps to now, or None when it does not."""
        if not self.wrap:
            return None
        return CARD_WRAP_WIDTH_FIRST if self.wrap_width is None else self.wrap_width


def clamp_card_scale(value: float) -> float:
    return _clamp(value, CARD_SCALE_MIN, CARD_SCALE_MAX)


def clamp_card_wrap_width(value: float) -> float:
    return _clamp(value, CARD_WRAP_WIDTH_MIN, CARD_WRAP_WIDTH_MAX)


def card_wrap_width(card: CardPlacement, width: float) -> float:
    """The width wrap uses, or would once on, for a card now *width* wide.

    Until one is set, a wide card starts narrow enough to show it wrapping, and
    a short one keeps its width, so its lines stay whole.
    """
    if card.wrap_width is not None:
        return card.wrap_width
    return card.held_width or clamp_card_wrap_width(min(width, CARD_WRAP_WIDTH_FIRST))


def card_box(card: CardPlacement, width: float, height: float) -> Placement:
    """The box of a card this size. Its centre is kept on the frame, whatever
    its text has grown to, so the card is never lost."""
    ax, ay = _SPOT_POINTS[card.anchor]
    return Placement(
        max(0.0, min(1.0, card.x + (0.5 - ax) * width)),
        max(0.0, min(1.0, card.y + (0.5 - ay) * height)),
        width,
        height,
    )


def card_in_box(card: CardPlacement, box: Placement) -> CardPlacement:
    """*card* with its anchor on *box*, which is the card's size."""
    ax, ay = _SPOT_POINTS[card.anchor]
    return replace(
        card,
        x=round(box.x + (ax - 0.5) * box.width, _DECIMALS),
        y=round(box.y + (ay - 0.5) * box.height, _DECIMALS),
    )


def nearest_anchor(box: Placement) -> CardAnchor:
    """The point to hold a card in *box* by, so that it grows away from the
    frame edges it sits near.

    Each way, the gaps either side decide: an edge with less than a third of
    the free space takes the anchor, and otherwise the middle does.
    """

    def along(centre: float, size: float) -> int:
        free = 1.0 - size
        gap = centre - size / 2
        if free <= 0:
            return 1
        return 0 if gap < free / 3 else 2 if gap > free * 2 / 3 else 1

    return CARD_ANCHORS[along(box.y, box.height) * 3 + along(box.x, box.width)]


def card_moved_to(card: CardPlacement, box: Placement) -> CardPlacement:
    """*card* in *box*, which is the card's size, anchored to suit where that is."""
    return card_in_box(replace(card, anchor=nearest_anchor(box)), box)


def card_at_spot(card: CardPlacement, spot: CardAnchor) -> CardPlacement:
    """*card* anchored at a spot, just in from the edges it is near."""
    near, far = PLACEMENT_SAFE_MARGIN, 1.0 - PLACEMENT_SAFE_MARGIN
    lines = {0.0: near, 0.5: 0.5, 1.0: far}
    ax, ay = _SPOT_POINTS[spot]
    return replace(card, anchor=spot, x=lines[ax], y=lines[ay])


def _card_scale_limits(card: CardPlacement) -> tuple[float, float]:
    """The least and most *card* can be scaled by, with the width it wraps to."""
    low, high = CARD_SCALE_MIN / card.scale, CARD_SCALE_MAX / card.scale
    held = card.held_width
    if held is not None:
        low = max(low, CARD_WRAP_WIDTH_MIN / held)
        high = min(high, CARD_WRAP_WIDTH_MAX / held)
    return low, high


def scale_card(card: CardPlacement, factor: float) -> CardPlacement:
    """*card* scaled by *factor*, line breaks and all, as far as it can go. A
    width kept while wrap is off scales too."""
    factor = _clamp(factor, *_card_scale_limits(card))
    width = card.held_width or card.wrap_width
    return replace(
        card,
        scale=clamp_card_scale(card.scale * factor),
        wrap_width=None if width is None else clamp_card_wrap_width(width * factor),
    )


def resize_card(
    card: CardPlacement,
    box: Placement,
    handle: Handle,
    dx: float,
    dy: float,
    *,
    frame_aspect: float,
    snap: SnapLines | None = None,
) -> tuple[CardPlacement, SnappedBox]:
    """*card*, drawn in *box*, with *handle* dragged by a share of the frame.

    A corner scales the card, line breaks and all; a side sets its wrap width
    and turns wrap on.
    The card's new size is for the caller to measure: see ``hold_card``.
    """
    if handle.corner:
        low, high = _card_scale_limits(card)
        sizes = SizeLimits(
            (box.width * low, box.width * high), (box.height * low, box.height * high)
        )
    else:
        sizes = SizeLimits((CARD_WRAP_WIDTH_MIN, CARD_WRAP_WIDTH_MAX), ANY_SIZE.height)
    resized = resize_box(
        box, handle, dx, dy, frame_aspect=frame_aspect, snap=snap, sizes=sizes
    )
    if resized.box.width == round(box.width, _DECIMALS):
        return card, resized
    if not handle.corner:
        return (
            replace(
                card, wrap=True, wrap_width=clamp_card_wrap_width(resized.box.width)
            ),
            resized,
        )
    return scale_card(card, resized.box.width / box.width), resized


def hold_card(
    card: CardPlacement, box: Placement, handle: Handle, width: float, height: float
) -> CardPlacement:
    """*card* at its new size, with what is opposite *handle* where *box* had it.

    A side leaves the card's anchor where it is down the frame, so the text
    still grows away from it.
    """
    held = card_box(card, width, height)
    x = box.x + handle.x * (width - box.width) / 2
    y = box.y + handle.y * (height - box.height) / 2 if handle.y else held.y
    return card_in_box(card, clamp_placement(replace(held, x=x, y=y), ANY_SIZE))
