"""Shell column geometry for the live editor window.

Rects are ``(x, y, w, h)`` in top-left origin pixels. One layout is computed
per frame and shared by the shell host, overlay placement, and the compositor.

One row across the top holds the menus and the transport. The columns start
right under it.

The navigator and the inspector share one side column. The navigator is the
top of that column. It fits its rows until the user drags the boundary, then
keeps that height. The inspector is the remainder.
The timeline band spans the window bottom. It fits its rows, up to a share of
the window, until the user drags its top edge, then keeps that height. Rows
that do not fit scroll inside it.
Help is its own full-height column. Each column chooses left or right. When
they share a side, help sits at the window edge and the navigator column
stays against the visualiser.
"""

from __future__ import annotations

from dataclasses import dataclass

from cleave.config_schema.editor import (
    DEFAULT_HELP_SIDE,
    DEFAULT_INSPECTOR_WIDTH,
    DEFAULT_NAVIGATOR_SIDE,
    MIN_COLUMN_WIDTH,
    MIN_VISUALISER_WIDTH,
    TIMELINE_MAX_SCREEN_FRACTION,
    ColumnSide,
    min_help_width,
    min_inspector_width,
    min_pane_height,
)
from cleave.viz.theme import tuning_ui_metrics, ui_chrome_px, ui_scale_percent

Rect = tuple[int, int, int, int]

INSPECTOR_WIDTH = DEFAULT_INSPECTOR_WIDTH
# Same extra frame padding as the menu bar, so an unmeasured navigator is one
# text row tall and can be measured on the next frame.
_NAV_ROW_FRAME_PAD_Y = 8.0
# Hit-rects ``splitter`` role. Centered on each boundary.
SPLITTER_HIT_PX = 6
# Capsule grip drawn at the middle of each splitter, at factor 1.0.
SPLITTER_GRIP_LENGTH_PX = 44.0
SPLITTER_GRIP_THICKNESS_PX = 6.0
# Notches across each grip: how many, their spacing, and their width.
SPLITTER_GRIP_MARKS = 3
SPLITTER_GRIP_MARK_GAP_PX = 4.0
SPLITTER_GRIP_MARK_WIDTH_PX = 1.0

# (x0, y0, x1, y1) in display pixels.
GripRect = tuple[float, float, float, float]


def navigator_row_px() -> int:
    """One navigator row when the list height is not yet measured."""
    font_size = float(tuning_ui_metrics().font_size)
    return max(1, int(round(font_size + ui_chrome_px(_NAV_ROW_FRAME_PAD_Y) * 2.0)))


def clamp_column_widths(
    display_w: int,
    stack: int,
    *,
    min_column: int,
    min_visualiser: int = 1,
    help_width: int = 0,
) -> tuple[int, int, int]:
    """Stack, visualiser, and help widths that sum to *display_w*.

    *stack* and *help_width* are requested side widths. Help is closed at 0
    and does not take a column floor. The visualiser stays at least
    *min_visualiser* when the display is that wide. Each open side stays at
    least *min_column* when every open side's minimum and the visualiser fit.
    A narrower display keeps every width non-negative and shrinks the requested
    sides in proportion.
    """
    display_w = max(0, int(display_w))
    if display_w <= 0:
        return (0, 0, 0)
    stack_w = max(0, int(stack))
    help_w = max(0, int(help_width))
    min_column = max(0, int(min_column))
    min_visualiser = max(0, int(min_visualiser))
    if display_w <= min_visualiser:
        return (0, display_w, 0)

    requested = [stack_w]
    if help_w > 0:
        requested.append(help_w)
    if display_w < min_column * len(requested) + min_visualiser:
        sides = _proportional_sides(display_w, requested, min_visualiser)
    else:
        sides = _floored_sides(
            display_w, requested, min_column, min_visualiser
        )
    if help_w <= 0:
        stack_out = sides[0]
        help_out = 0
    else:
        stack_out, help_out = sides
    viz_w = display_w - stack_out - help_out
    return (stack_out, viz_w, help_out)


def _proportional_sides(
    display_w: int,
    requested: list[int],
    min_visualiser: int,
) -> list[int]:
    remaining = display_w - min_visualiser
    total = sum(requested)
    if not requested or total <= 0:
        return [0] * len(requested)
    widths = [remaining * width // total for width in requested[:-1]]
    widths.append(remaining - sum(widths))
    return widths


def _floored_sides(
    display_w: int,
    requested: list[int],
    min_column: int,
    min_visualiser: int,
) -> list[int]:
    floored = [max(width, min_column) for width in requested]
    if sum(floored) + min_visualiser <= display_w:
        return floored
    budget = display_w - min_visualiser
    extra = budget - min_column * len(floored)
    extras = [width - min_column for width in floored]
    extra_total = sum(extras)
    if extra_total <= 0:
        return [0] * len(requested)
    widths = [
        min_column + extra * extra_i // extra_total for extra_i in extras[:-1]
    ]
    widths.append(budget - sum(widths))
    return widths


def _column_widths(
    display_w: int,
    insp: int | None = None,
    help_width: int | None = None,
) -> tuple[int, int, int]:
    """Resolve nominal or requested widths, then clamp them into *display_w*.

    A missing inspector request uses the nominal stack width and no column
    floor, so callers that omit overrides keep the proportional narrow-window
    widths. Help stays closed unless a positive width is requested.
    """
    help_request = 0 if help_width is None else help_width
    overridden = insp is not None or help_request > 0
    stack_w = DEFAULT_INSPECTOR_WIDTH if insp is None else insp
    floor = MIN_COLUMN_WIDTH if overridden else 0
    return clamp_column_widths(
        display_w,
        stack_w,
        min_column=floor,
        min_visualiser=MIN_VISUALISER_WIDTH,
        help_width=help_request,
    )


def _stack_heights(
    columns_h: int,
    nav_content_h: int | None,
    navigator_height: int | None = None,
) -> tuple[int, int]:
    """Navigator and inspector heights that sum to the column band.

    A positive *navigator_height* is the user's split. It is clamped so each
    side keeps the minimum pane height, or one row in a band too short for
    two minimum panes. Otherwise the navigator fits its rows: a
    missing or non-positive content height is one row, so the first frame can
    be measured, and the inspector keeps at least half the band. A band
    shorter than two rows gives the navigator one row and the inspector the
    rest. A taller tree scrolls inside the navigator window.
    """
    columns_h = max(0, int(columns_h))
    if columns_h <= 0:
        return (0, 0)
    row = navigator_row_px()
    if columns_h >= row * 2 and navigator_height is not None and navigator_height > 0:
        nav_h = clamp_navigator_split(navigator_height, columns_h)
        return (nav_h, columns_h - nav_h)
    if nav_content_h is None or int(nav_content_h) <= 0:
        requested = row
    else:
        requested = int(nav_content_h)
    if columns_h < row * 2:
        nav_h = min(row, columns_h)
        return (nav_h, columns_h - nav_h)
    nav_h = min(requested, columns_h // 2)
    return (nav_h, columns_h - nav_h)


def clamp_navigator_split(requested: int, columns_h: int) -> int:
    """Navigator height for a dragged split of a *columns_h* tall stack.

    Navigator and inspector each keep the minimum pane height at the live UI
    scale. A stack too short for two of them keeps one row each instead.
    """
    columns_h = max(0, int(columns_h))
    floor = min_pane_height(ui_scale_percent())
    if columns_h < floor * 2:
        floor = min(navigator_row_px(), columns_h // 2)
    return max(floor, min(int(requested), columns_h - floor))


def splitter_width_bounds(layout: ShellLayout, which: str) -> tuple[int, int]:
    """Narrowest and widest *which* (``insp`` or ``help``) column a drag can ask for.

    The floor is the column's minimum at the live UI scale. The ceiling
    leaves the other open column its current width and the preview at
    least MIN_VISUALISER_WIDTH, so the two column edges never meet. When
    the window is too narrow for both, the floor wins.
    """
    scale = ui_scale_percent()
    display_w = layout.navigator[2] + layout.visualiser[2] + layout.help[2]
    if which == "help":
        floor = min_help_width(scale)
        other = layout.navigator[2]
    else:
        floor = min_inspector_width(scale)
        other = layout.help[2]
    ceiling = display_w - other - MIN_VISUALISER_WIDTH
    return (floor, max(floor, ceiling))


def clamp_timeline_band_height(
    requested: int,
    fit_h: int,
    min_h: int,
    *,
    display_h: int,
    top_h: int,
) -> int:
    """Timeline band height for a *requested* drag or saved height.

    A *requested* of 0 or less asks for *fit_h*, every row at its nominal
    height. The band goes up to TIMELINE_MAX_SCREEN_FRACTION of *display_h*,
    while the columns above keep two minimum-height panes (at least two
    navigator rows) under the *top_h* of menu and transport. It is never
    shorter than *min_h*, which wins in a small window.
    """
    fit_h = max(0, int(fit_h))
    if fit_h <= 0:
        return 0
    requested = int(requested)
    if requested <= 0:
        requested = fit_h
    panes = max(min_pane_height(ui_scale_percent()), navigator_row_px()) * 2
    max_h = min(
        int(int(display_h) * TIMELINE_MAX_SCREEN_FRACTION),
        int(display_h) - int(top_h) - panes,
    )
    return max(int(min_h), min(requested, max_h))


def splitter_hit(
    layout: ShellLayout,
    x: float,
    y: float,
    *,
    hit_px: float = SPLITTER_HIT_PX,
    stack_split: bool = True,
) -> str | None:
    """``insp``, ``help``, ``nav``, or ``timeline`` at (*x*, *y*).

    Each zone is *hit_px* across, centered on its boundary. ``insp`` and
    ``help`` are vertical boundaries only as tall as the column band. ``insp``
    resizes the shared stack. Help's zone exists only when that column has
    positive width. The stack zone exists only when the stack has positive
    width. ``nav`` is the horizontal navigator/inspector boundary, only as
    wide as the stack, and exists only when the inspector has positive
    height and *stack_split* holds (False while the preset browser fills
    the column). ``timeline`` is the top edge of the timeline band, as wide as
    the window, and exists only when the band is open. The band's border
    rule sits on the pixel above its top edge, inside the zone. The nearest
    boundary wins. The hit-rects role is
    ``splitter``.
    """
    if hit_px <= 0:
        return None
    half = hit_px / 2.0
    zones: list[tuple[str, float, float, float, float]] = []
    tl_x, tl_y, tl_w, tl_h = layout.timeline
    if tl_h > 0 and tl_x <= x < tl_x + tl_w:
        zones.append(("timeline", float(tl_y), y, -half, half))
    top = layout.visualiser[1]
    height = layout.visualiser[3]
    if height <= 0 or y < top or y >= top + height:
        return _nearest_zone(zones)
    stack_x, _stack_y, stack_w, _nav_h = layout.navigator
    if stack_w > 0:
        zones.append(
            (
                "insp",
                _inner_edge(layout.navigator, layout.navigator_side),
                x,
                -half,
                half,
            )
        )
        if (
            stack_split
            and layout.inspector[3] > 0
            and stack_x <= x < stack_x + stack_w
        ):
            zones.append(("nav", float(layout.inspector[1]), y, -half, half))
    if layout.help[2] > 0:
        zones.append(
            ("help", _inner_edge(layout.help, layout.help_side), x, -half, half)
        )
    return _nearest_zone(zones)


def splitter_grips(
    layout: ShellLayout,
    length: float,
    thickness: float,
    border: float = 0.0,
    *,
    stack_split: bool = True,
) -> list[tuple[str, GripRect]]:
    """Capsule grip rect centered on the drawn rule of each splitter.

    Splitters are those ``splitter_hit`` can find. A grip runs along its
    boundary and sits at the boundary's middle, shortened to fit a boundary
    shorter than *length*. A panel fills its *border* inside its own rect,
    so a column's rule sits half a border into the column. The navigator /
    inspector and timeline rules sit half a border above the boundary, where
    the lower panel is pulled up to share the upper one's rule.
    """
    half_t = thickness / 2.0
    half_b = border / 2.0
    grips: list[tuple[str, GripRect]] = []

    def along_y(name: str, x: float, top: float, height: float) -> None:
        span = min(length, height) / 2.0
        mid = top + height / 2.0
        grips.append((name, (x - half_t, mid - span, x + half_t, mid + span)))

    def along_x(name: str, y: float, left: float, width: float) -> None:
        span = min(length, width) / 2.0
        mid = left + width / 2.0
        grips.append((name, (mid - span, y - half_t, mid + span, y + half_t)))

    _vx, band_y, _vw, band_h = layout.visualiser
    if band_h > 0:
        stack_x, _sy, stack_w, _nh = layout.navigator
        if stack_w > 0:
            along_y(
                "insp",
                _inner_edge(layout.navigator, layout.navigator_side)
                + _into(layout.navigator_side, half_b),
                float(band_y),
                float(band_h),
            )
            if stack_split and layout.inspector[3] > 0:
                along_x(
                    "nav",
                    float(layout.inspector[1]) - half_b,
                    float(stack_x),
                    float(stack_w),
                )
        if layout.help[2] > 0:
            along_y(
                "help",
                _inner_edge(layout.help, layout.help_side)
                + _into(layout.help_side, half_b),
                float(band_y),
                float(band_h),
            )
    tl_x, tl_y, tl_w, tl_h = layout.timeline
    if tl_h > 0 and tl_w > 0:
        along_x("timeline", float(tl_y) - half_b, float(tl_x), float(tl_w))
    return grips


def grip_marks(
    rect: GripRect, count: int, gap: float, width: float
) -> list[GripRect]:
    """*count* notches across *rect*, *gap* apart, centered along its long side.

    Each notch is *width* wide and runs across the grip, a quarter of its
    thickness in from each long edge.
    """
    x0, y0, x1, y1 = rect
    horizontal = (x1 - x0) >= (y1 - y0)
    thickness = (y1 - y0) if horizontal else (x1 - x0)
    inset = thickness / 4.0
    half_w = width / 2.0
    mid = (x0 + x1) / 2.0 if horizontal else (y0 + y1) / 2.0
    first = mid - gap * (count - 1) / 2.0
    marks: list[GripRect] = []
    for i in range(count):
        at = first + gap * i
        if horizontal:
            marks.append((at - half_w, y0 + inset, at + half_w, y1 - inset))
        else:
            marks.append((x0 + inset, at - half_w, x1 - inset, at + half_w))
    return marks


def _into(side: ColumnSide, distance: float) -> float:
    """Offset from a column's inner edge *distance* back into the column."""
    return -distance if side == "left" else distance


def _nearest_zone(
    zones: list[tuple[str, float, float, float, float]],
) -> str | None:
    """Nearest zone whose coord is in ``[edge + lo, edge + hi)``."""
    best: str | None = None
    best_dist: float | None = None
    for name, edge, coord, lo, hi in zones:
        if (edge + lo) <= coord < (edge + hi):
            dist = abs(coord - edge)
            if best_dist is None or dist < best_dist:
                best = name
                best_dist = dist
    return best


def _inner_edge(rect: Rect, side: ColumnSide) -> float:
    """Edge of *rect* that faces the visualiser."""
    if side == "left":
        return float(rect[0] + rect[2])
    return float(rect[0])


def splitter_request_width(layout: ShellLayout, which: str, pointer_x: float) -> int:
    """Unclamped column width *pointer_x* is asking for.

    A column on the left grows as the pointer moves right. A column on the
    right grows as the pointer moves left. ``insp`` is the navigator column.
    ``help`` changes only the help column.
    """
    if which == "help":
        rect = layout.help
        side = layout.help_side
    elif which == "insp":
        rect = layout.inspector
        side = layout.navigator_side
    else:
        return 0
    if side == "left":
        width = pointer_x - float(rect[0])
    else:
        right = rect[0] + rect[2]
        width = float(right) - pointer_x
    return max(0, int(round(width)))


def splitter_request_height(layout: ShellLayout, pointer_y: float) -> int:
    """Unclamped navigator height *pointer_y* is asking for (``nav`` splitter)."""
    return max(0, int(round(pointer_y - float(layout.navigator[1]))))


def splitter_request_timeline_height(layout: ShellLayout, pointer_y: float) -> int:
    """Unclamped timeline band height *pointer_y* is asking for (``timeline``)."""
    bottom = layout.timeline[1] + layout.timeline[3]
    return max(0, int(round(float(bottom) - pointer_y)))


@dataclass(frozen=True)
class ShellLayout:
    menu: Rect
    navigator: Rect
    visualiser: Rect
    inspector: Rect
    help: Rect
    timeline: Rect
    navigator_side: ColumnSide = DEFAULT_NAVIGATOR_SIDE
    help_side: ColumnSide = DEFAULT_HELP_SIDE

    @property
    def beside_help(self) -> tuple[int, int]:
        """``(x, width)`` of the window the help column leaves free: all of it
        while help is closed."""
        help_w = self.help[2]
        x = help_w if self.help_side == "left" else 0
        return (x, self.menu[2] - help_w)

    @staticmethod
    def compute(
        display_w: int,
        display_h: int,
        menu_h: int,
        timeline_h: int,
        insp_width: int | None = None,
        help_width: int | None = None,
        nav_content_h: int | None = None,
        navigator_height: int | None = None,
        *,
        navigator_side: ColumnSide = DEFAULT_NAVIGATOR_SIDE,
        help_side: ColumnSide = DEFAULT_HELP_SIDE,
    ) -> ShellLayout:
        """Column rects for one frame.

        The navigator column is *insp_width* wide (nominal DEFAULT_INSPECTOR_WIDTH when omitted).
        The navigator is the top of that column. A positive
        *navigator_height* sets it, clamped so each side keeps one row.
        Otherwise it is *nav_content_h* tall after the half-band clamp, and
        None or a non-positive height is one row. The inspector is the rest
        of the column. *help_width* None or 0 leaves
        the help column closed. Requests are clamped into this layout and
        are not written back.

        *navigator_side* and *help_side* place those columns. Both default
        to the right; when they share a side, help is at the window edge.
        """
        display_w = max(0, int(display_w))
        display_h = max(0, int(display_h))
        menu_h = max(0, int(menu_h))
        timeline_h = max(0, int(timeline_h))
        if timeline_h > display_h:
            timeline_h = display_h

        columns_y = menu_h
        columns_h = max(0, display_h - columns_y - timeline_h)
        stack_w, viz_w, help_w = _column_widths(
            display_w, insp_width, help_width
        )
        nav_h, insp_h = _stack_heights(
            columns_h, nav_content_h, navigator_height
        )

        if timeline_h > 0:
            timeline = (0, display_h - timeline_h, display_w, timeline_h)
        else:
            timeline = (0, display_h, display_w, 0)

        left: list[tuple[str, int]] = []
        right: list[tuple[str, int]] = []
        if help_side == "left":
            left.append(("help", help_w))
        if navigator_side == "left":
            left.append(("stack", stack_w))
        else:
            right.append(("stack", stack_w))
        if help_side == "right":
            right.append(("help", help_w))

        placed: dict[str, tuple[int, int]] = {}
        x = 0
        for name, width in (*left, ("viz", viz_w), *right):
            placed[name] = (x, width)
            x += width
        stack_x, _stack_placed = placed["stack"]
        viz_x, _viz_placed = placed["viz"]
        help_x, _help_placed = placed["help"]
        navigator = (stack_x, columns_y, stack_w, nav_h)
        inspector = (stack_x, columns_y + nav_h, stack_w, insp_h)
        visualiser = (viz_x, columns_y, viz_w, columns_h)
        help_rect = (help_x, columns_y, help_w, columns_h)

        return ShellLayout(
            menu=(0, 0, display_w, menu_h),
            navigator=navigator,
            visualiser=visualiser,
            inspector=inspector,
            help=help_rect,
            timeline=timeline,
            navigator_side=navigator_side,
            help_side=help_side,
        )
