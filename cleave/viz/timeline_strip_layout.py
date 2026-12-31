"""Timeline strip geometry: time mapping, row headers, and the per-compose layout."""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Literal, Protocol

import pygame

from cleave.layer_names import LAYER_NAME_MAX, STRIP_TEXT_TAG, STRIP_VISUALIZER_TAG
from cleave.viz.icon_button import icon_gap, icon_row, transport_button_gap
from cleave.viz.material_icons import visibility_icon_slot_width
from cleave.viz.row_paint import row_bar_px
from cleave.viz.theme import (
    line_margin_px,
    palette,
    strip_line_gap_px,
    timeline_panel_height_px,
    timeline_ui_metrics,
    tuning_ui_metrics,
)
from cleave.viz.timeline_panel_cache import timeline_badge_reserve_px, timeline_bar_lane_px
from cleave.viz.timeline_ruler import ruler_tick_top
from cleave.viz.timeline_view import RowsExtent

# Rows the strip's top edge can be dragged down to.
MIN_VISIBLE_ROWS: int = 2


def timeline_band_min_height_px(
    row_count: int, *, line: bool = False, bar_lane: bool = False
) -> int:
    """The shortest shell band: ``MIN_VISIBLE_ROWS`` rows, or all of fewer."""
    return timeline_band_height_px(
        min(row_count, MIN_VISIBLE_ROWS), line=line, bar_lane=bar_lane
    )


def timeline_band_height_px(
    row_count: int, *, line: bool = False, bar_lane: bool = False
) -> int:
    """Shell band under the columns: the strip, and the badge row and bar lane above."""
    if row_count <= 0:
        return 0
    metrics = timeline_ui_metrics()
    return timeline_panel_height_px(
        row_count, line=line
    ) + timeline_badge_reserve_px(
        font_size=metrics.font_size, bar_lane=bar_lane
    )


def time_to_x(
    t_sec: float,
    bar_left: int,
    bar_width: int,
    view_start_sec: float,
    view_end_sec: float,
) -> int:
    """X of *t_sec* with the visible window mapped onto the bar, clamped to it."""
    span = view_end_sec - view_start_sec
    if span <= 0:
        return bar_left
    ratio = max(0.0, min(1.0, (t_sec - view_start_sec) / span))
    return bar_left + int(ratio * bar_width)


def x_to_time(
    x: float,
    bar_left: int,
    bar_width: int,
    view_start_sec: float,
    view_end_sec: float,
) -> float:
    """Inverse of ``time_to_x``, clamped to the visible window."""
    span = view_end_sec - view_start_sec
    if span <= 0 or bar_width <= 0:
        return view_start_sec
    ratio = max(0.0, min(1.0, (x - bar_left) / bar_width))
    return view_start_sec + ratio * span


def time_in_view(t_sec: float, view_start_sec: float, view_end_sec: float) -> bool:
    return view_start_sec <= t_sec <= view_end_sec


def scrollbar_thumb_span(
    track_len: int,
    view_start: float,
    view_end: float,
    total: float,
    *,
    min_thumb: int,
) -> tuple[int, int]:
    """Thumb ``(offset, length)`` along a track *track_len* pixels long.

    The view is a window on *total*: song seconds for the scrollbar under the
    rows, row pixels for the one beside them. The length is the visible
    share, never under *min_thumb*. The offset runs the thumb's free travel
    as the window runs the total.
    """
    track_len = max(0, track_len)
    span = view_end - view_start
    if total <= 0 or span <= 0 or span >= total:
        return (0, track_len)
    thumb = max(min(min_thumb, track_len), int(round(track_len * span / total)))
    thumb = min(thumb, track_len)
    travel = track_len - thumb
    offset = int(round(travel * view_start / (total - span)))
    return (max(0, min(travel, offset)), thumb)


StripTarget = Literal[
    "play",
    "record",
    "grid",
    "label",
    "number",
    "arm",
    "follow",
    "solo",
    "power",
    "scroll_thumb",
    "scroll_track",
    "rows_thumb",
    "rows_track",
    "post_fx_line",
]

# A row's header buttons after its label, left to right, each a square icon
# box (``icon_button``) one nominal row tall: arm for recording, follow the stem, solo, and the
# layer's on/off switch. During a take a layer row's number is a button too.
ROW_HEADER_BUTTONS: tuple[StripTarget, ...] = ("arm", "follow", "solo", "power")
ROW_HEADER_TARGETS: frozenset[str] = frozenset(("label", "number", *ROW_HEADER_BUTTONS))


def header_buttons_width(slot_w: int) -> int:
    """Width of a row's header buttons, with the icon gap between them."""
    count = len(ROW_HEADER_BUTTONS)
    return count * slot_w + (count - 1) * int(icon_gap())


def header_button_x(
    target: StripTarget,
    *,
    padding: int,
    label_width: int,
    slot_w: int,
) -> int:
    """Left edge of header button *target* in panel coordinates."""
    xs = icon_row(padding + label_width, len(ROW_HEADER_BUTTONS), slot_w, int(icon_gap()))
    return int(xs[ROW_HEADER_BUTTONS.index(target)])


def row_header_target_at(
    local_x: float,
    *,
    padding: int,
    label_width: int,
    slot_w: int,
    buttons: tuple[StripTarget, ...] = ROW_HEADER_BUTTONS,
    label_hit_width: int | None = None,
    handle_width: int = 0,
    number_width: int = 0,
) -> StripTarget | None:
    """The label or one of *buttons* under panel *local_x*, or None past them.

    The gap between two buttons hits neither. *label_hit_width* is how far a
    label that runs over the first columns takes the pointer. *number_width*
    is how much of the label, after the drag handle's *handle_width*, is the
    row's number button.
    """
    if 0 <= local_x - padding - handle_width < number_width:
        return "number"
    if padding <= local_x < padding + (label_hit_width or label_width):
        return "label"
    for target in buttons:
        left = header_button_x(
            target, padding=padding, label_width=label_width, slot_w=slot_w
        )
        if left <= local_x < left + slot_w:
            return target
    return None



class TimeSpan(Protocol):
    """A layer or text clip, or a part of one."""

    @property
    def start(self) -> float: ...

    @property
    def end(self) -> float: ...


def clip_bar_span(
    clip: TimeSpan,
    *,
    bar_left: int,
    bar_width: int,
    view_start_sec: float,
    view_end_sec: float,
) -> tuple[int, int] | None:
    """Pixel ``(left, right)`` of the clip's visible part, or None out of view."""
    if clip.end <= view_start_sec or clip.start >= view_end_sec:
        return None
    left = time_to_x(
        max(clip.start, view_start_sec), bar_left, bar_width, view_start_sec, view_end_sec
    )
    right = time_to_x(
        min(clip.end, view_end_sec), bar_left, bar_width, view_start_sec, view_end_sec
    )
    return (left, max(left + 1, right))


# The corner buttons above the row headers, left to right.
CORNER_BUTTONS: tuple[StripTarget, ...] = ("play", "record", "grid")
_Rect = tuple[int, int, int, int]
CornerRects = tuple[_Rect, _Rect, _Rect]

# Corner buttons sit this far below the top of the badge row.
TRANSPORT_BUTTON_DROP_PX: int = 2


def transport_button_rects(
    *,
    padding: int,
    label_width: int,
    slot_w: int,
    bar_left: int,
    corner_h: int,
    gap: int,
) -> CornerRects:
    """Rects of ``CORNER_BUTTONS`` in the corner above the row headers.

    Play sits over the row labels (layer number and name), record over the
    arm buttons, and grid over the other row buttons, stopping *padding*
    short of the ruler like the row buttons stop short of the bars. The
    transport's button gap separates them. Rects are in upload coordinates (top of the
    badge row is y=0).
    """
    y = TRANSPORT_BUTTON_DROP_PX
    h = max(1, corner_h - gap)
    button_gap = int(transport_button_gap())
    play = (padding, y, max(1, label_width - button_gap), h)
    record = (padding + label_width, y, slot_w, h)
    grid_x = record[0] + slot_w + button_gap
    grid = (grid_x, y, max(1, bar_left - padding - grid_x), h)
    return play, record, grid


def grid_button_width() -> int:
    """Width of the corner's grid button, for the inspector's placement grid
    button to match."""
    slot_w = visibility_icon_slot_width(timeline_ui_metrics().row_height)
    buttons = header_buttons_width(slot_w)
    return max(1, buttons - slot_w - int(transport_button_gap()))


def playhead_x(
    position_sec: float,
    bar_left: int,
    bar_width: int,
    view_start_sec: float,
    view_end_sec: float,
) -> int:
    return time_to_x(position_sec, bar_left, bar_width, view_start_sec, view_end_sec)


# Characters of a visualizer's name the row headers always have room for, those
# of the longest stem's, so stepping through the stems does not move the bars.
_LAYER_NAME_MIN = 6


def layer_num_label(layer_num: int, *, button: bool = False) -> str:
    """The start of a layer row's label, as in ``V1: Drums``. As a take's
    *button* it has no colon, and is as wide."""
    return f" {STRIP_VISUALIZER_TAG}{layer_num}{' ' if button else ':'}"


def text_num_label(number: int) -> str:
    """The start of a text row's label, as in ``T1: Chorus``."""
    return f" {STRIP_TEXT_TAG}{number}:"


def layer_name_label(name: str) -> str:
    return f" {name} "


def layer_name_width(font: pygame.font.Font, names: Iterable[str]) -> int:
    """Width the row headers give layer names: enough for the longest, up to
    the most a name takes."""
    widest = max(
        (font.size(name[:LAYER_NAME_MAX])[0] for name in names), default=0
    )
    return max(widest, font.size("M" * _LAYER_NAME_MIN)[0]) + font.size("  ")[0]


def drag_dots_left() -> int:
    """Room left of a drag handle's dots, for the focused row's bar."""
    return int(row_bar_px()) + 2


def drag_handle_width() -> int:
    """Width of the drag handle's column at the left of a row. The dots are
    half as wide as the navigator's text is tall, the size they are drawn at."""
    return drag_dots_left() + tuning_ui_metrics().font_size // 2 + 1


def row_prefix_width(
    layer_num_width: int,
    name_width: int,
    row_height: int,
    *,
    padding: int,
) -> int:
    """Width of a row's header: drag handle, number, name, buttons, and a
    *padding* margin before the bar, matching the margin left of the handle."""
    slot_w = visibility_icon_slot_width(row_height)
    return (
        drag_handle_width()
        + layer_num_width
        + name_width
        + header_buttons_width(slot_w)
        + padding
    )


@dataclass(frozen=True)
class StripLayout:
    """Where everything sits in one compose of the strip, in panel coordinates.

    The panel's top is y=0; the badge row, ruler and bar lane sit above it, so upload
    coordinates are panel coordinates plus ``badge_reserve``.
    """

    panel_w: int
    panel_h: int
    panel_x: int
    panel_y: int
    padding: int
    row_gap: int
    row_count: int
    # Which of the rows are text rows.
    text_rows: frozenset[int]
    # The Post-FX line is just above this row, or one past the last. None with no line.
    line_row: int | None
    row_h: int
    # Header button and transport glyph line height: the nominal row, centred
    # in a taller row when the band is dragged taller.
    icon_h: int
    bar_left: int
    bar_width: int
    # Width of each of a row's ROW_HEADER_BUTTONS.
    slot_w: int
    # A take is running, so each layer row's number is a button.
    number_buttons: bool
    layer_num_width: int
    name_width: int
    badge_reserve: int
    # Bar numbers between the time ruler and the rows; part of badge_reserve.
    bar_lane_h: int
    # The rows area: rows show through it, and scroll when they do not fit.
    bar_top: int
    bar_bottom: int
    rows: RowsExtent
    # Pixels of rows scrolled off the top of the rows area.
    row_offset: int
    # Scrollbar track under the rows, in panel coordinates.
    scrollbar_rect: tuple[int, int, int, int]
    # Scrollbar track beside the rows, or None while every row is in view.
    rows_scrollbar_rect: tuple[int, int, int, int] | None

    @property
    def band_h(self) -> int:
        """Height above the rows: the time ruler and the bar lane."""
        return self.badge_reserve + self.bar_top

    @property
    def ruler_h(self) -> int:
        return self.band_h - self.bar_lane_h

    @property
    def label_width(self) -> int:
        """Width of a row's label: drag handle, layer number, and name."""
        return self.handle_width + self.layer_num_width + self.name_width

    @property
    def handle_width(self) -> int:
        return drag_handle_width()

    @property
    def number_x(self) -> int:
        """Left edge of the rows' numbers, after the drag handles."""
        return self.padding + self.handle_width

    @property
    def name_x(self) -> int:
        return self.number_x + self.layer_num_width

    def row_y(self, display_i: int) -> int:
        """Top of a row, which is outside the rows area when scrolled out of view."""
        return self.padding + self.rows.row_top(display_i) - self.row_offset

    def row_in_view(self, display_i: int) -> bool:
        """True when any of the row shows."""
        row_y = self.row_y(display_i)
        return row_y < self.bar_bottom and row_y + self.row_h > self.bar_top

    @property
    def rows_right(self) -> int:
        """Right edge of the rows, short of a scrollbar beside them."""
        return self.bar_left + self.bar_width

    def rows_rect(self) -> pygame.Rect:
        """The rows area: everything drawn for a row is clipped to it."""
        return pygame.Rect(
            0, self.bar_top, self.rows_right, self.bar_bottom - self.bar_top
        )

    def rows_thumb_span(self) -> tuple[int, int]:
        """Thumb ``(offset, height)`` along the scrollbar beside the rows."""
        return scrollbar_thumb_span(
            self.rows.viewport_h,
            self.row_offset,
            self.row_offset + self.rows.viewport_h,
            self.rows.content_h,
            min_thumb=timeline_ui_metrics().scrollbar_min_thumb,
        )

    def icon_y(self, row_y: int) -> int:
        """Top of the nominal-height icon line centred in the row at *row_y*."""
        return row_y + (self.row_h - self.icon_h) // 2

    def row_rect(self, row_y: int) -> pygame.Rect:
        return pygame.Rect(
            self.padding, row_y, self.rows_right - self.padding, self.row_h
        )

    def split_bar_rect(self, first: int, last: int) -> pygame.Rect:
        """The bar beside rows *first* to *last*, in the room left of the rows."""
        width = max(2, self.padding // 4)
        top = self.row_y(first)
        bottom = self.row_y(last) + self.row_h
        return pygame.Rect((self.padding - width) // 2, top, width, bottom - top)

    def bar_rect(self, row_y: int) -> pygame.Rect:
        """The level bar of the row at *row_y*, inset from the row's top and bottom."""
        inset = timeline_ui_metrics().bar_vertical_inset
        return pygame.Rect(
            self.bar_left,
            row_y + inset,
            self.bar_width,
            max(1, self.row_h - inset * 2),
        )

    def header_button_x(self, target: StripTarget) -> int:
        return header_button_x(
            target,
            padding=self.padding,
            label_width=self.label_width,
            slot_w=self.slot_w,
        )

    def number_button_rect(self, row_y: int) -> tuple[int, int, int, int]:
        """Panel rect of a layer row's number, a button during a take."""
        return (self.number_x, self.icon_y(row_y), self.layer_num_width, self.slot_w)

    def header_button_rect(
        self, target: StripTarget, row_y: int
    ) -> tuple[int, int, int, int]:
        """Panel rect of a row's header button *target*: its square icon box,
        centred in the row, so the hover wash matches a lit button."""
        return (self.header_button_x(target), self.icon_y(row_y), self.slot_w, self.slot_w)

    @property
    def text_label_width(self) -> int:
        """Width of a text row's label, which runs up to its power
        button: it has no other button."""
        return self.header_button_x("power") - int(icon_gap()) - self.padding

    def row_label_width(self, row: int) -> int:
        return self.text_label_width if row in self.text_rows else self.label_width

    def label_hover_rect(self, row: int) -> tuple[int, int, int, int]:
        """Panel rect of the wash behind a row's label, which is its drag
        handle. As tall as a header button's."""
        row_y = self.row_y(row)
        left = self.row_rect(row_y).x
        right = self.padding + self.row_label_width(row)
        return (left, self.icon_y(row_y), right - left, self.slot_w)

    def line_y(self) -> int | None:
        """The Post-FX line, a margin clear of the rows either side of it. None
        with no line."""
        if self.line_row is None:
            return None
        if self.line_row < self.row_count:
            return self.row_y(self.line_row) - line_margin_px() - 1
        return self.row_y(self.row_count - 1) + self.row_h + line_margin_px()

    def line_span(self) -> tuple[int, int] | None:
        """Top and bottom of the line and the margins either side of it."""
        y = self.line_y()
        if y is None:
            return None
        margin = line_margin_px()
        return (y - margin, y + margin + 1)

    def header_target_at(self, row: int, local_x: float) -> StripTarget | None:
        """The label or header button of *row* under panel *local_x*, or None."""
        text = row in self.text_rows
        return row_header_target_at(
            local_x,
            padding=self.padding,
            label_width=self.label_width,
            label_hit_width=self.row_label_width(row),
            slot_w=self.slot_w,
            buttons=("power",) if text else ROW_HEADER_BUTTONS,
            handle_width=self.handle_width,
            number_width=(
                self.layer_num_width if self.number_buttons and not text else 0
            ),
        )

    def transport_rects(self) -> CornerRects:
        """``CORNER_BUTTONS`` rects, in upload coordinates."""
        return transport_button_rects(
            padding=self.padding,
            label_width=self.label_width,
            slot_w=self.slot_w,
            bar_left=self.bar_left,
            corner_h=self.ruler_h,
            gap=timeline_ui_metrics().rec_badge_gap,
        )

    def transport_icon_size(self) -> int:
        """Transport glyph size: as tall as a row's level bar."""
        return max(1, self.icon_h - 2 * timeline_ui_metrics().bar_vertical_inset)

    def playhead_top_y(self, *, y_offset: int) -> int:
        """The playhead rises through the ruler to the top of its major ticks."""
        ruler_top = y_offset - self.badge_reserve
        return ruler_top + ruler_tick_top(self.ruler_h)

    def playhead_strip_rect(
        self, playhead_px: int, *, y_offset: int
    ) -> tuple[int, int, int, int]:
        """The column a playhead at *playhead_px* covers, with a pixel each side."""
        playhead_left = max(
            self.bar_left,
            min(self.bar_left + self.bar_width - 1, playhead_px),
        )
        width = max(1, timeline_ui_metrics().playhead_width)
        y = self.playhead_top_y(y_offset=y_offset)
        return (playhead_left - width, y, width * 2 + 1, y_offset + self.bar_bottom - y)


def strip_rows_extent(
    row_count: int,
    band_h: int | None,
    *,
    font_size: int,
    padding: int,
    row_gap: int,
    line_row: int | None = None,
    bar_lane: bool = False,
) -> RowsExtent:
    """Row height and rows area for *row_count* rows in a band *band_h* tall.

    Rows share any band height past the nominal fit. A shorter band shows as
    much of the rows as it has room for. None is a band that fits the rows.
    """
    if row_count <= 0:
        return RowsExtent()
    row_h = timeline_ui_metrics().row_height
    spare = 0
    if band_h is not None:
        spare = (
            band_h
            - timeline_badge_reserve_px(
                font_size=font_size, padding=padding, bar_lane=bar_lane
            )
            - timeline_panel_height_px(row_count, line=line_row is not None)
        )
    row_h += max(0, spare) // row_count
    line_gap = 0 if line_row is None else strip_line_gap_px(row_gap)
    content_h = row_count * row_h + (row_count - 1) * row_gap + line_gap
    return RowsExtent(
        viewport_h=max(1, content_h + min(0, spare)),
        content_h=content_h,
        row_h=row_h,
        row_gap=row_gap,
        line_row=line_row or 0,
        line_gap=line_gap,
    )


def compute_strip_layout(
    row_count: int,
    *,
    font: pygame.font.Font,
    font_size: int,
    padding: int,
    row_gap: int,
    viewport_width: int,
    viewport_height: int,
    timeline_rect: tuple[int, int, int, int] | None = None,
    recording: bool = False,
    bar_lane: bool = False,
    row_offset: int = 0,
    text_rows: Collection[int] = (),
    line_row: int | None = None,
    layer_names: Iterable[str] = (),
) -> StripLayout | None:
    """Lay the strip out for *row_count* rows, or None when there is no room.

    The rows *text_rows* names are text rows, and the rest visualizers, with
    the Post-FX line above *line_row*. Rows that do not fit the band scroll by *row_offset*, and a scrollbar
    takes the right end of the bars.

    *layer_names* are what the labels call the layers.

    While *recording*, a layer row's number is a button.

    The shell's timeline band is the container and the strip fills its width.
    With no band the strip sits at the viewport bottom at its fit height.
    """
    if row_count == 0:
        return None

    metrics = timeline_ui_metrics()
    icon_h = metrics.row_height
    fills_band = timeline_rect is not None
    if timeline_rect is None:
        timeline_rect = (0, 0, viewport_width, viewport_height)
    band_x, band_y, band_w, band_h = timeline_rect
    if band_w <= 0 or band_h <= 0:
        return None
    badge_reserve = timeline_badge_reserve_px(
        font_size=font_size, padding=padding, bar_lane=bar_lane
    )
    rows = strip_rows_extent(
        row_count,
        band_h if fills_band else None,
        font_size=font_size,
        padding=padding,
        row_gap=row_gap,
        line_row=line_row,
        bar_lane=bar_lane,
    )
    row_h = rows.row_h
    panel_h = (
        timeline_panel_height_px(row_count, line=line_row is not None)
        + (row_h - icon_h) * row_count
        - rows.max_offset
    )
    panel_w = band_w

    # One column for the numbers of both kinds, so that their names line up.
    layer_num_width = max(
        font.render(prefix, True, palette().label).get_width()
        for prefix in (
            layer_num_label(max(row_count - len(text_rows), 1)),
            text_num_label(max(len(text_rows), 1)),
        )
    )
    name_width = layer_name_width(font, layer_names)
    prefix_width = row_prefix_width(
        layer_num_width, name_width, icon_h, padding=padding
    )
    bar_left = padding + prefix_width
    rows_bar_w = metrics.scrollbar_height + metrics.scrollbar_gap if rows.max_offset else 0
    bar_width = max(1, panel_w - padding * 2 - prefix_width - rows_bar_w)
    bar_bottom = padding + rows.viewport_h
    return StripLayout(
        panel_w=panel_w,
        panel_h=panel_h,
        panel_x=band_x,
        panel_y=band_y + band_h - panel_h,
        padding=padding,
        row_gap=row_gap,
        row_count=row_count,
        text_rows=frozenset(text_rows),
        line_row=line_row,
        row_h=row_h,
        icon_h=icon_h,
        bar_left=bar_left,
        bar_width=bar_width,
        slot_w=visibility_icon_slot_width(icon_h),
        number_buttons=recording,
        layer_num_width=layer_num_width,
        name_width=name_width,
        badge_reserve=badge_reserve,
        bar_lane_h=timeline_bar_lane_px(font_size) if bar_lane else 0,
        bar_top=padding,
        bar_bottom=bar_bottom,
        rows=rows,
        row_offset=rows.clamp(row_offset),
        scrollbar_rect=(
            bar_left,
            bar_bottom + metrics.scrollbar_gap,
            bar_width,
            metrics.scrollbar_height,
        ),
        rows_scrollbar_rect=(
            (
                bar_left + bar_width + metrics.scrollbar_gap,
                padding,
                metrics.scrollbar_height,
                rows.viewport_h,
            )
            if rows.max_offset
            else None
        ),
    )
