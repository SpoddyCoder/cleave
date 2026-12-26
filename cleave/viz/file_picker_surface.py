"""ImGui file picker. Draw records hit rects and one pointer intent.

Does not mutate :class:`FilePicker`. The host applies :func:`apply_picker_pointer`
after the frame. The directory list is a child window: a scrollbar appears when
the rows do not fit, and the wheel scrolls that window. ImGui and the theme
bridge load on draw, not at import.
"""

from __future__ import annotations

import functools
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any, Literal

from cleave.open_target import OpenTarget
from cleave.viz.breadcrumbs import CRUMB_ELLIPSIS, CRUMB_SEPARATOR, fit_crumbs
from cleave.viz.file_picker import (
    OPEN_LABEL,
    FilePicker,
    PickerFocus,
    PickerRow,
    PickerRowKind,
    PickerViewState,
)
from cleave.viz.material_icons import ARROW_UPWARD_GLYPH
from cleave.viz.modal_layout import (
    form_row_height,
    form_row_pad_y,
    lines_block_height,
    title_bar_bottom,
)
from cleave.viz.scroll_follow import clamp_scroll, scroll_to_reveal
from cleave.viz.text_fit import (
    fit_text_to_width,
    wrap_text_to_width,
)
from cleave.viz.theme import BORDER_WIDTH, palette, tuning_ui_metrics

Rect = tuple[int, int, int, int]
_Role = tuple[int, int, int]
TextWidth = Callable[[str], int]

FILE_PICKER_WINDOW = "##file-picker"
FILE_PICKER_LIST = "##file-picker-list"
_WHEEL_ROWS = 3

_PANEL_WIDTH_FRACTION = 0.6
_PANEL_HEIGHT_FRACTION = 0.7
_PROJECT_SUFFIX = "  [project]"
_DIRECTORY_SUFFIX = "/"
_SHORTCUT_SEPARATOR = "   "
_SHORTCUT_HIGHLIGHT_PAD = 4
# Sideways outset of a row or chip highlight, as on a dialog form row.
_HIGHLIGHT_PAD = 3


class PickerPointerKind(Enum):
    """One pointer result for the frame."""

    SELECT_ROW = "select-row"
    OPEN_ROW = "open-row"
    GOTO_SHORTCUT = "goto-shortcut"
    GOTO_CRUMB = "goto-crumb"
    OPEN_SELECTED = "open-selected"
    CANCEL = "cancel"


@dataclass(frozen=True)
class PickerPointerIntent:
    """``index`` is a listing row, a shortcut, or a path crumb. Hover records no intent."""

    kind: PickerPointerKind
    index: int | None = None


def visible_row_range(
    scroll_y: float,
    view_height: float,
    row_stride: int,
    row_count: int,
) -> tuple[int, int]:
    """Return the [start, end) rows that intersect the scrolled view."""
    if row_count <= 0 or row_stride <= 0 or view_height <= 0:
        return 0, 0
    start = min(row_count, max(0, int(scroll_y // row_stride)))
    end = min(row_count, int((scroll_y + view_height - 1e-3) // row_stride) + 1)
    return start, max(start, end)


def picker_list_height(row_count: int, row_stride: int, room: int) -> int:
    """Height of the listing: its rows (at least one), capped at *room*."""
    rows_h = max(1, row_count) * row_stride
    return max(1, min(rows_h, room))


def wheel_scroll_px(wheel: float, row_stride: int) -> float:
    """Pixels to add to the scroll offset. A positive *wheel* moves the list up."""
    if wheel == 0.0 or row_stride <= 0:
        return 0.0
    return -wheel * float(row_stride * _WHEEL_ROWS)


def row_text(row: PickerRow) -> str:
    """Return the display text for *row*, including its kind marker."""
    if row.kind is PickerRowKind.PROJECT:
        return f"{row.label}{_DIRECTORY_SUFFIX}{_PROJECT_SUFFIX}"
    if row.kind is PickerRowKind.DIRECTORY:
        return f"{row.label}{_DIRECTORY_SUFFIX}"
    return row.label


def shortcut_is_selected(state: PickerViewState, index: int) -> bool:
    """True when the header has focus and *index* is the highlighted shortcut."""
    return state.focus is PickerFocus.SHORTCUTS and index == state.selected_shortcut


def shortcut_is_current(state: PickerViewState, index: int) -> bool:
    """True when *index* is the shortcut for the directory being listed."""
    return state.active_shortcut == index


def shortcut_chip_layout(
    state: PickerViewState,
    *,
    content_w: int,
    text_width: TextWidth,
) -> tuple[tuple[int, str, int, int], ...]:
    """Return ``(index, text, x, width)`` for each shortcut that fits.

    ``x`` is relative to the content origin. Chips past *content_w* are omitted.
    """
    chips: list[tuple[int, str, int, int]] = []
    cursor = 0
    gap = text_width(_SHORTCUT_SEPARATOR)
    for index, shortcut in enumerate(state.shortcuts):
        text = f"[{shortcut.label}]"
        width = text_width(text)
        if chips:
            cursor += gap
        if cursor + width > content_w:
            break
        chips.append((index, text, cursor, width))
        cursor += width
    return tuple(chips)


def legend_rows(
    entries: tuple[tuple[str, str], ...],
    content_w: int,
    text_width: TextWidth,
) -> tuple[tuple[tuple[str, str], ...], ...]:
    """Pack ``key: label`` items onto as many lines as *content_w* needs."""
    gap = text_width(_SHORTCUT_SEPARATOR)
    rows: list[list[tuple[str, str]]] = []
    current: list[tuple[str, str]] = []
    used = 0
    for entry in entries:
        width = text_width(f"{entry[0]}: {entry[1]}")
        extra = 0 if not current else gap
        if current and used + extra + width > content_w:
            rows.append(current)
            current = [entry]
            used = width
            continue
        used += extra + width
        current.append(entry)
    if current:
        rows.append(current)
    return tuple(tuple(row) for row in rows)


def capital_ink() -> tuple[float, float]:
    """Top and bottom of a capital's ink, from the top of its text line."""
    imgui = _imgui()
    font = imgui.get_io().font_default.get_font_baked(imgui.get_style().font_size_base)
    cap = font.find_glyph(ord("A"))
    return float(cap.y0), float(cap.y1)


def up_tooltip(labels: tuple[str, ...]) -> str:
    """Hover text for the up arrow beside the path *labels*."""
    if len(labels) < 2:
        return "Already at the top"
    return f"Up to {labels[-2]} (Backspace)"


def apply_picker_pointer(
    picker: FilePicker, intent: PickerPointerIntent | None
) -> OpenTarget | None:
    """Map one recorded intent onto ``FilePicker``. ``None`` does nothing.

    Returns an open target when the intent opens an audio file, a project, or
    a backup.
    """
    if intent is None:
        return None
    kind = intent.kind
    if kind is PickerPointerKind.SELECT_ROW:
        if intent.index is not None:
            picker.select_row(intent.index)
        return None
    if kind is PickerPointerKind.OPEN_ROW:
        if intent.index is not None:
            picker.select_row(intent.index)
        return picker.open_row()
    if kind is PickerPointerKind.OPEN_SELECTED:
        return picker.open_row()
    if kind is PickerPointerKind.CANCEL:
        picker.cancel()
        return None
    if kind is PickerPointerKind.GOTO_SHORTCUT:
        if intent.index is not None:
            picker.goto_shortcut(intent.index)
        return None
    if kind is PickerPointerKind.GOTO_CRUMB:
        if intent.index is not None:
            picker.goto_crumb(intent.index)
        return None
    return None


def paint_location(
    draw: Any,
    measure,
    labels: tuple[str, ...],
    missing: tuple[bool, ...],
    x: int,
    y: int,
    content_w: int,
    line_h: int,
) -> tuple[tuple[Rect, ...], tuple[int, ...]]:
    """The up arrow, then the path, shared by the file picker and the preset browser.

    The arrow goes to the last parent. With none it is dimmed and takes no
    press. Returns the links' hit rects, the arrow first, and the crumb index
    each one goes to.
    """
    from cleave.viz.icon_button import icon_box
    from cleave.viz.imgui_icon_button import paint_box
    from cleave.viz.tooltips import show_tooltip

    # As tall as a list row, centred on the path's capitals.
    side = form_row_height(line_h)
    ink_top, ink_bottom = capital_ink()
    top = round(y + (ink_top + ink_bottom - side) / 2.0)
    box = icon_box(x, (float(top), float(top + side)))
    hit = (int(box[0]), top, side, side)
    enabled = len(labels) > 1
    pointer = _imgui().get_io().mouse_pos
    hovered = _contains(hit, pointer.x, pointer.y)
    paint_box(
        box,
        ARROW_UPWARD_GLYPH,
        color=palette().value if enabled else palette().disabled,
        hovered=hovered and enabled,
    )
    if hovered:
        show_tooltip(up_tooltip(labels))
        if enabled:
            request_hand()
    prefix_w = side + tuning_ui_metrics().icon_label_gap
    rects, indices = _paint_crumbs(
        draw,
        measure,
        labels,
        missing,
        x + prefix_w,
        y,
        max(1, content_w - prefix_w),
        line_h,
    )
    if enabled:
        return (hit, *rects), (len(labels) - 2, *indices)
    return rects, indices


def _paint_crumbs(
    draw: Any,
    measure,
    labels: tuple[str, ...],
    missing: tuple[bool, ...],
    x: int,
    y: int,
    content_w: int,
    line_h: int,
) -> tuple[tuple[Rect, ...], tuple[int, ...]]:
    """A folder path as breadcrumbs.

    Parents in the label colour, separators muted, the current folder in the
    value colour, a *missing* one in red. Parents that do not fit fold into an
    ellipsis that goes to the nearest of them. Each parent under the pointer
    takes the text button rollover and the hand. Returns the parents' hit
    rects and the crumb index each one goes to.
    """
    from cleave.viz.icon_button import text_box
    from cleave.viz.imgui_icon_button import paint_hover

    text_width: TextWidth = lambda text: measure.size(text)[0]
    slots = fit_crumbs(
        labels,
        content_w,
        text_width,
        lambda text, px: fit_text_to_width(measure, text, px),
    )
    space_w = text_width(" ")
    separator_w = text_width(CRUMB_SEPARATOR)
    pointer = _imgui().get_io().mouse_pos
    rects: list[Rect] = []
    indices: list[int] = []
    last = len(labels) - 1
    for position, slot in enumerate(slots):
        if position:
            draw_text(draw, x + slot.x - separator_w, y, CRUMB_SEPARATOR, palette().muted)
        current = slot.index == last and slot.text != CRUMB_ELLIPSIS
        if not current:
            box = text_box(
                x + slot.x - space_w / 2, slot.width, space_w, (y, y + line_h)
            )
            hit = (int(box[0]), int(box[1]), int(round(box[2])), int(round(box[3])))
            if _contains(hit, pointer.x, pointer.y):
                paint_hover(box)
                request_hand()
            rects.append(hit)
            indices.append(slot.index)
        if missing[slot.index] and slot.text != CRUMB_ELLIPSIS:
            role = palette().error_notification
        elif current:
            role = palette().value
        else:
            role = palette().label
        draw_text(draw, x + slot.x, y, slot.text, role)
    return tuple(rects), tuple(indices)


def _row_color(row: PickerRow) -> _Role:
    if row.kind is PickerRowKind.NOTE:
        return palette().disabled
    if row.kind in (PickerRowKind.PARENT, PickerRowKind.DRIVE):
        return palette().label
    if row.kind is PickerRowKind.PROJECT:
        return palette().highlight
    return palette().value


@functools.cache
def _imgui():
    from imgui_bundle import imgui as imgui_mod

    return imgui_mod


def request_hand() -> None:
    from cleave.viz.pointer_cursor import PointerShape, request_pointer

    request_pointer(PointerShape.HAND)


@functools.cache
def _window_flags() -> int:
    imgui = _imgui()
    return (
        int(imgui.WindowFlags_.no_title_bar)
        | int(imgui.WindowFlags_.no_resize)
        | int(imgui.WindowFlags_.no_move)
        | int(imgui.WindowFlags_.no_saved_settings)
        | int(imgui.WindowFlags_.no_focus_on_appearing)
        | int(imgui.WindowFlags_.no_nav)
        | int(imgui.WindowFlags_.no_bring_to_front_on_focus)
        | int(imgui.WindowFlags_.no_scrollbar)
        | int(imgui.WindowFlags_.no_scroll_with_mouse)
    )


def _measure():
    from cleave.viz.modal_surface import ImGuiTextMeasure

    return ImGuiTextMeasure()


def _packed(role: _Role, alpha: float = 1.0) -> int:
    imgui = _imgui()
    from cleave.viz.imgui_theme import rgba

    return int(imgui.get_color_u32(rgba(role, alpha)))


def _contains(rect: Rect, x: float, y: float) -> bool:
    rx, ry, rw, rh = rect
    return rw > 0 and rh > 0 and rx <= x < rx + rw and ry <= y < ry + rh


def index_at(rects: tuple[Rect, ...], x: float, y: float) -> int | None:
    for index, rect in enumerate(rects):
        if _contains(rect, x, y):
            return index
    return None


def draw_text(draw: Any, x: int, y: int, text: str, role: _Role) -> None:
    if not text:
        return
    imgui = _imgui()
    draw.add_text(imgui.ImVec2(float(x), float(y)), _packed(role), text)


def paint_list_row(draw: Any, rect: Rect, state: Literal["HOVER", "SELECTED", "FOCUSED"]) -> None:
    """A row or chip in the shell's row look, named by its ``RowState``."""
    from cleave.viz.row_paint import RowState, paint_row

    paint_row(draw, rect, RowState[state])


def push_list_highlight_clip(draw: Any) -> None:
    """Let the row outline draw into the padding around the list.

    The directory list is a child window whose clip starts on the text. The
    highlight sits ``_HIGHLIGHT_PAD`` outside that text, and the outline's
    anti-aliased fringe needs two more pixels so the scissor does not cut it.
    Without this, the left edge is clipped on every row, and the top edge is
    clipped on the first row.
    """
    imgui = _imgui()
    clip_min = draw.get_clip_rect_min()
    clip_max = draw.get_clip_rect_max()
    slack = float(_HIGHLIGHT_PAD + 2)
    draw.push_clip_rect(
        imgui.ImVec2(float(clip_min.x) - slack, float(clip_min.y) - slack),
        imgui.ImVec2(float(clip_max.x) + slack, float(clip_max.y) + slack),
        False,
    )


def outset_list_row(rect: Rect) -> Rect:
    """Grow a line of text into its highlight, padded as a dialog form row."""
    x, y, width, height = rect
    pad_y = form_row_pad_y()
    return (
        x - _HIGHLIGHT_PAD,
        y - pad_y,
        width + 2 * _HIGHLIGHT_PAD,
        height + 2 * pad_y,
    )


def _chip_hits(
    view: PickerViewState,
    content_x: int,
    y: int,
    content_w: int,
    line_h: int,
    text_width: TextWidth,
) -> tuple[tuple[int, str, int, Rect], ...]:
    """``(shortcut index, text, text x, hit rect)`` for each visible chip."""
    hits: list[tuple[int, str, int, Rect]] = []
    for index, text, chip_x, width in shortcut_chip_layout(
        view, content_w=content_w, text_width=text_width
    ):
        screen_x = content_x + chip_x
        hit = outset_list_row(
            (
                screen_x - _SHORTCUT_HIGHLIGHT_PAD,
                y,
                width + _SHORTCUT_HIGHLIGHT_PAD * 2,
                line_h,
            )
        )
        hits.append((index, text, screen_x, hit))
    return tuple(hits)


def _pointer_hover(
    chips: tuple[tuple[int, str, int, Rect], ...],
    rows: tuple[tuple[int, int, Rect], ...],
) -> tuple[int | None, int | None]:
    """Shortcut index and row index under the pointer. A row wins if both match."""
    pos = _imgui().get_io().mouse_pos
    x, y = float(pos.x), float(pos.y)
    row_at = index_at(tuple(row[2] for row in rows), x, y)
    if row_at is not None:
        return None, rows[row_at][0]
    chip_at = index_at(tuple(chip[3] for chip in chips), x, y)
    if chip_at is not None:
        return chips[chip_at][0], None
    return None, None


def _button_row_size(measure, labels: tuple[str, ...]) -> tuple[int, int]:
    from cleave.viz.modal_layout import measure_button_row

    return measure_button_row(measure, labels)


def _paint_buttons(
    draw: Any, measure, labels: tuple[str, ...], *, x: int, y: int
) -> tuple[Rect, ...]:
    """Modal-style buttons, left to right from *x*: the first is primary.

    The pointer's button takes the focus outline. Keys drive the listing, so
    no button holds keyboard focus.
    """
    from cleave.viz.modal import ButtonRole
    from cleave.viz.modal_layout import button_gap, button_height, button_widths
    from cleave.viz.modal_surface import draw_modal_button

    pos = _imgui().get_io().mouse_pos
    height = button_height(measure)
    rects: list[Rect] = []
    for index, width in enumerate(button_widths(measure, labels)):
        rect = (x, y, width, height)
        draw_modal_button(
            draw,
            rect,
            labels[index],
            ButtonRole.PRIMARY if index == 0 else ButtonRole.PLAIN,
            measure,
            focused=_contains(rect, float(pos.x), float(pos.y)),
        )
        rects.append(rect)
        x += width + button_gap()
    return tuple(rects)


def _raise_window() -> None:
    imgui = _imgui()
    imgui.internal.bring_window_to_display_front(
        imgui.internal.find_window_by_name(FILE_PICKER_WINDOW)
    )


def list_child_flags() -> int:
    imgui = _imgui()
    # The wheel is applied by this overlay. NoScrollWithMouse keeps ImGui from
    # scrolling the child again, and leaves the scrollbar in place.
    return (
        int(imgui.WindowFlags_.no_saved_settings)
        | int(imgui.WindowFlags_.no_nav)
        | int(imgui.WindowFlags_.no_focus_on_appearing)
        | int(imgui.WindowFlags_.no_scroll_with_mouse)
    )


class FilePickerSurface:
    """Centred picker window. ``modal`` keeps the top-layer scrim up.

    ``intent`` is the pointer result of the last draw.

    ``panel_rect``, ``row_rects``, ``chip_rects``, ``crumb_rects``, and
    ``button_rects`` (Open, then Quit or Cancel) are that frame's hit targets,
    in screen pixels. ``row_indices``, ``chip_indices``, and ``crumb_indices``
    match them. The first crumb is the up arrow, unless the path has no parent.
    """

    modal = True

    def __init__(self, view: PickerViewState) -> None:
        self.view = view
        self.intent: PickerPointerIntent | None = None
        self.panel_rect: Rect | None = None
        self.row_rects: tuple[Rect, ...] = ()
        self.row_indices: tuple[int, ...] = ()
        self.chip_rects: tuple[Rect, ...] = ()
        self.chip_indices: tuple[int, ...] = ()
        self.crumb_rects: tuple[Rect, ...] = ()
        self.crumb_indices: tuple[int, ...] = ()
        self.button_rects: tuple[Rect, ...] = ()

    def draw(self) -> Rect:
        self.intent = None
        self.panel_rect = None
        self.row_rects = ()
        self.row_indices = ()
        self.chip_rects = ()
        self.chip_indices = ()
        self.crumb_rects = ()
        self.crumb_indices = ()
        self.button_rects = ()

        imgui = _imgui()
        display = imgui.get_io().display_size
        screen_w = max(1, int(display.x))
        screen_h = max(1, int(display.y))
        panel_w = max(1, int(screen_w * _PANEL_WIDTH_FRACTION))
        panel_h = max(1, int(screen_h * _PANEL_HEIGHT_FRACTION))
        imgui.set_next_window_pos(
            imgui.ImVec2(display.x * 0.5, display.y * 0.5),
            imgui.Cond_.always,
            imgui.ImVec2(0.5, 0.5),
        )
        imgui.set_next_window_size(
            imgui.ImVec2(float(panel_w), float(panel_h)),
            imgui.Cond_.always,
        )
        pushed = 0
        begun = False
        try:
            imgui.push_style_var(
                imgui.StyleVar_.window_padding, imgui.ImVec2(0.0, 0.0)
            )
            pushed += 1
            imgui.push_style_var(
                imgui.StyleVar_.window_border_size, float(BORDER_WIDTH)
            )
            pushed += 1
            from cleave.viz.imgui_theme import floating_surface

            with floating_surface():
                imgui.begin(FILE_PICKER_WINDOW, None, _window_flags())
            begun = True
            _raise_window()
            pos = imgui.get_window_pos()
            size = imgui.get_window_size()
            ox, oy = int(pos.x), int(pos.y)
            width = max(1, int(size.x))
            height = max(1, int(size.y))
            self._paint(ox, oy, width, height, _measure())
            panel = (ox, oy, width, height)
            self.panel_rect = panel
            self._record_pointer()
            return panel
        finally:
            try:
                if begun:
                    imgui.end()
            finally:
                if pushed:
                    imgui.pop_style_var(pushed)

    def _paint(self, ox: int, oy: int, panel_w: int, panel_h: int, measure) -> None:
        view = self.view
        metrics = tuning_ui_metrics()
        pad_x = metrics.modal_panel_pad_x
        pad_y = metrics.modal_panel_pad_y
        line_gap = metrics.line_gap
        line_h = measure.get_linesize()
        step = line_h + line_gap
        content_x = ox + pad_x
        content_w = max(1, panel_w - pad_x * 2)
        text_width: TextWidth = lambda text: measure.size(text)[0]
        draw = _imgui().get_window_draw_list()

        y = oy + pad_y
        title_lines = wrap_text_to_width(measure, view.title, content_w) or [
            view.title
        ]
        from cleave.viz.imgui_theme import heading_font
        from cleave.viz.title_bar import paint_title_bar

        bar_bottom = title_bar_bottom(
            y, lines_block_height(len(title_lines), line_h, line_gap)
        )
        paint_title_bar(
            draw,
            float(ox + BORDER_WIDTH),
            float(oy + BORDER_WIDTH),
            float(ox + panel_w - BORDER_WIDTH),
            float(bar_bottom),
        )
        with heading_font():
            for line in title_lines:
                draw_text(draw, content_x, y, fit_text_to_width(measure, line, content_w), palette().on_accent)
                y += step
        y = bar_bottom + line_gap

        # Room for the chip highlight's top padding under the title.
        chip_y = y + form_row_pad_y()
        y = chip_y + step * 2
        location_y = y
        # The up arrow is a row tall, so it needs a row's padding below it.
        y += step + form_row_pad_y()
        list_top = y

        footer = legend_rows(view.legend, content_w, text_width)
        footer_lines = len(footer) + (1 if view.status else 0)
        footer_top = oy + panel_h - pad_y - footer_lines * step
        labels = (OPEN_LABEL, view.cancel_label)
        buttons_w, buttons_h = _button_row_size(measure, labels)
        buttons_gap = step // 2
        # The buttons follow the last row. A long listing scrolls inside the
        # room left above them, so they never leave the panel.
        room = footer_top - step - buttons_h - buttons_gap - list_top
        row_step = form_row_height(line_h)
        list_h = picker_list_height(len(view.rows), row_step, room)
        buttons_y = list_top + list_h + buttons_gap
        chips = _chip_hits(
            view, content_x, chip_y, content_w, line_h, text_width
        )
        self._paint_location(
            draw,
            view,
            measure,
            content_x,
            location_y,
            content_w,
            line_h,
        )
        hover_chip, hover_row = self._paint_list(
            view,
            measure,
            content_x,
            list_top,
            content_w,
            list_h,
            line_h,
            row_step,
            metrics.scrollbar_width,
            chips,
        )
        self._paint_chips(draw, view, chip_y, chips, hover_chip, hover_row)

        footer_y = footer_top
        for row in footer:
            self._paint_legend_row(
                draw, measure, row, content_x, footer_y, text_width
            )
            footer_y += step
        if view.status:
            draw_text(
                draw,
                content_x,
                footer_y,
                fit_text_to_width(measure, view.status, content_w),
                palette().error_notification,
            )
        self.button_rects = _paint_buttons(
            draw,
            measure,
            labels,
            x=content_x + content_w - buttons_w,
            y=buttons_y,
        )

    def _paint_chips(
        self,
        draw: Any,
        view: PickerViewState,
        y: int,
        chips: tuple[tuple[int, str, int, Rect], ...],
        hover_chip: int | None,
        hover_row: int | None,
    ) -> None:
        del hover_row
        rects: list[Rect] = []
        indices: list[int] = []
        for index, text, screen_x, hit in chips:
            selected = shortcut_is_selected(view, index)
            current = shortcut_is_current(view, index)
            if selected:
                paint_list_row(draw, hit, "FOCUSED")
            elif hover_chip == index:
                paint_list_row(draw, hit, "HOVER")
            color = palette().highlight if current and not selected else palette().value
            draw_text(draw, screen_x, y, text, color)
            rects.append(hit)
            indices.append(index)
        self.chip_rects = tuple(rects)
        self.chip_indices = tuple(indices)

    def _paint_location(
        self,
        draw: Any,
        view: PickerViewState,
        measure,
        x: int,
        y: int,
        content_w: int,
        line_h: int,
    ) -> None:
        labels = tuple(crumb.label for crumb in view.crumbs)
        self.crumb_rects, self.crumb_indices = paint_location(
            draw,
            measure,
            labels,
            (False,) * len(labels),
            x,
            y,
            content_w,
            line_h,
        )

    def _paint_list(
        self,
        view: PickerViewState,
        measure,
        content_x: int,
        list_top: int,
        content_w: int,
        list_h: int,
        line_h: int,
        step: int,
        scrollbar_width: int,
        chips: tuple[tuple[int, str, int, Rect], ...],
    ) -> tuple[int | None, int | None]:
        """Scrollable directory list. Returns the shortcut and row under the pointer."""
        imgui = _imgui()
        total = len(view.rows)
        imgui.set_cursor_screen_pos(imgui.ImVec2(float(content_x), float(list_top)))
        imgui.set_next_window_content_size(imgui.ImVec2(0.0, float(total * step)))
        imgui.push_style_var(imgui.StyleVar_.window_padding, imgui.ImVec2(0.0, 0.0))
        imgui.push_style_var(imgui.StyleVar_.item_spacing, imgui.ImVec2(0.0, 0.0))
        imgui.push_style_var(imgui.StyleVar_.scrollbar_size, float(scrollbar_width))
        flags = list_child_flags()
        if total * step > list_h:
            flags |= int(imgui.WindowFlags_.always_vertical_scrollbar)
        begun = False
        hover_chip: int | None = None
        hover_row: int | None = None
        from cleave.viz.imgui_theme import floating_surface

        try:
            # The list shares the panel's ink, not the shell's black.
            with floating_surface():
                imgui.begin_child(
                    FILE_PICKER_LIST,
                    imgui.ImVec2(float(content_w), float(list_h)),
                    0,
                    flags,
                )
            begun = True
            origin = imgui.get_window_pos()
            scroll_y = self._sync_list_scroll(view, step, float(list_h))
            row_w = max(1, int(imgui.get_content_region_avail().x) - _HIGHLIGHT_PAD)
            if total:
                imgui.dummy(imgui.ImVec2(1.0, float(total * step)))
            start, end = visible_row_range(scroll_y, float(list_h), step, total)
            left = int(origin.x)
            rows_list: list[tuple[int, int, Rect]] = []
            for index in range(start, end):
                top = int(round(float(origin.y) + index * step - scroll_y))
                text_y = top + form_row_pad_y()
                rect = outset_list_row((left, text_y, row_w, line_h))
                rows_list.append((index, text_y, rect))
            rows = tuple(rows_list)
            hover_chip, hover_row = _pointer_hover(chips, rows)
            if hover_chip is not None:
                request_hand()
            self._paint_rows(
                imgui.get_window_draw_list(),
                view,
                measure,
                left,
                row_w,
                rows,
                hover_chip,
                hover_row,
            )
        finally:
            if begun:
                imgui.end_child()
            imgui.pop_style_var(3)
        return hover_chip, hover_row

    def _sync_list_scroll(
        self, view: PickerViewState, step: int, view_h: float
    ) -> float:
        """Keep the keyboard selection on screen, and apply the wheel."""
        imgui = _imgui()
        storage = imgui.get_state_storage()
        loc_id = imgui.get_id("##scroll-loc")
        sel_id = imgui.get_id("##scroll-sel")
        loc_key = int(imgui.get_id(view.location)) & 0x7FFFFFFF
        prev_loc = storage.get_int(loc_id, -1)
        prev_sel = storage.get_int(sel_id, -1)
        scroll_y = float(imgui.get_scroll_y())
        max_scroll = max(0.0, len(view.rows) * step - view_h)
        wheel = float(imgui.get_io().mouse_wheel)
        wheeled = (
            bool(imgui.is_window_hovered()) and wheel != 0.0 and max_scroll > 0.0
        )
        moved = prev_loc != loc_key
        if moved:
            scroll_y = 0.0
        if wheeled:
            scroll_y = clamp_scroll(
                scroll_y + wheel_scroll_px(wheel, step),
                row_stride=step,
                view_height=view_h,
                row_count=len(view.rows),
            )
        elif moved or (
            view.focus is PickerFocus.LIST
            and prev_sel != view.selected_index
        ):
            scroll_y = scroll_to_reveal(
                scroll_y,
                view.selected_index,
                row_stride=step,
                view_height=view_h,
                row_count=len(view.rows),
            )
        if abs(scroll_y - float(imgui.get_scroll_y())) > 0.01:
            imgui.set_scroll_y(float(scroll_y))
            # SetScrollY lands next frame. Write the window scroll now so the
            # thumb matches the rows drawn this frame.
            window = imgui.internal.get_current_window()
            window.scroll = imgui.ImVec2(float(window.scroll.x), float(scroll_y))
        storage.set_int(loc_id, loc_key)
        storage.set_int(sel_id, view.selected_index)
        return scroll_y

    def _paint_rows(
        self,
        draw: Any,
        view: PickerViewState,
        measure,
        content_x: int,
        content_w: int,
        rows: tuple[tuple[int, int, Rect], ...],
        hover_chip: int | None,
        hover_row: int | None,
    ) -> None:
        del hover_chip
        rects: list[Rect] = []
        indices: list[int] = []
        for index, y, rect in rows:
            row = view.rows[index]
            selected = index == view.selected_index
            if selected or hover_row == index:
                push_list_highlight_clip(draw)
                try:
                    if not selected:
                        paint_list_row(draw, rect, "HOVER")
                    elif view.focus is PickerFocus.LIST:
                        paint_list_row(draw, rect, "FOCUSED")
                    else:
                        # The shortcuts hold the keys; the row stays chosen.
                        paint_list_row(draw, rect, "SELECTED")
                finally:
                    draw.pop_clip_rect()
            color = palette().value if selected else _row_color(row)
            draw_text(
                draw,
                content_x,
                y,
                fit_text_to_width(measure, row_text(row), content_w),
                color,
            )
            rects.append(rect)
            indices.append(index)
        self.row_rects = tuple(rects)
        self.row_indices = tuple(indices)

    def _paint_legend_row(
        self,
        draw: Any,
        measure,
        entries: tuple[tuple[str, str], ...],
        x: int,
        y: int,
        text_width: TextWidth,
    ) -> None:
        cursor = x
        gap = text_width(_SHORTCUT_SEPARATOR)
        for index, (key, label) in enumerate(entries):
            if index:
                cursor += gap
            prefix = f"{key}: "
            draw_text(draw, cursor, y, prefix, palette().label)
            cursor += measure.size(prefix)[0]
            draw_text(draw, cursor, y, label, palette().value)
            cursor += measure.size(label)[0]

    def _record_pointer(self) -> None:
        imgui = _imgui()
        io = imgui.get_io()
        pos = io.mouse_pos
        x, y = float(pos.x), float(pos.y)
        clicked = bool(io.mouse_clicked[0])
        double = bool(imgui.is_mouse_double_clicked(0))
        row_at = index_at(self.row_rects, x, y)
        chip_at = index_at(self.chip_rects, x, y)
        button_at = index_at(self.button_rects, x, y)
        if button_at is not None:
            request_hand()
            if clicked:
                self.intent = PickerPointerIntent(
                    PickerPointerKind.OPEN_SELECTED
                    if button_at == 0
                    else PickerPointerKind.CANCEL
                )
            return
        if double and row_at is not None:
            self.intent = PickerPointerIntent(
                PickerPointerKind.OPEN_ROW, index=self.row_indices[row_at]
            )
            return
        if clicked and row_at is not None:
            self.intent = PickerPointerIntent(
                PickerPointerKind.SELECT_ROW, index=self.row_indices[row_at]
            )
            return
        if clicked and chip_at is not None:
            self.intent = PickerPointerIntent(
                PickerPointerKind.GOTO_SHORTCUT, index=self.chip_indices[chip_at]
            )
            return
        crumb_at = index_at(self.crumb_rects, x, y)
        if clicked and crumb_at is not None:
            self.intent = PickerPointerIntent(
                PickerPointerKind.GOTO_CRUMB, index=self.crumb_indices[crumb_at]
            )
