"""ImGui preset browser, drawn in the navigator/inspector column.

Draw records hit rects and one pointer intent; it does not mutate the browser.
The controller applies :class:`BrowserPointerIntent` after the frame. ImGui
loads on draw, not at import, so the controller and tests import this freely.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass
from enum import Enum
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from cleave.viz.file_picker_surface import (
    capital_ink,
    draw_text,
    index_at,
    list_child_flags,
    outset_list_row,
    paint_list_row,
    paint_location,
    push_list_highlight_clip,
    visible_row_range,
    wheel_scroll_px,
)
from cleave.viz.preset_browser import (
    FILTER_PLACEHOLDER,
    BrowserFocus,
    BrowserRow,
    BrowserRowKind,
    BrowserStatus,
    BrowserViewState,
)
from cleave.viz.text_edit import TextPointer
from cleave.viz.text_fit import fit_text_to_width

if TYPE_CHECKING:
    from cleave.viz.shell_widgets import InlineField

Rect = tuple[int, int, int, int]

PRESET_BROWSER_WINDOW = "##preset-browser"
PRESET_BROWSER_LIST = "##preset-browser-list"
FILTER_LABEL = "Filter: "
LOADING_LABEL = "Loading presets…"
BACK_TOOLTIP = "Back to the inspector without keeping changes"
CLOSE_LABEL = "Close"
CANCEL_LABEL = "Cancel"
CLOSE_TOOLTIP = "Close the browser. Nothing has changed (Esc)"
CANCEL_TOOLTIP = "Put back what the visualizer had and close (Esc)"
SOLO_LABEL = "Solo"
SOLO_TOOLTIP = "Show only this visualizer while you try presets (S)"
SOLO_LIT_TOOLTIP = "Show the other visualizers again (S)"
LIBRARY_CLOSE_TOOLTIP = "Close and go back to the mix (Esc)"
CURRENT_LABEL = "Current: "
TRYING_LABEL = "Trying:  "
TRYING_HINT = "select a preset to try it"
NOT_KEPT_LABEL = "not kept yet"
# Tag on the row of the preset the layer has.
CURRENT_TAG = "current"
# Divider between the path and the filter, as a fraction of the text line.
DIVIDER_LINES = 0.5
SPINNER_TURNS_PER_SEC = 1.2
SPINNER_ARC = math.pi * 1.5


class BrowserPointerKind(Enum):
    SELECT_ROW = "select-row"
    OPEN_ROW = "open-row"
    GOTO_CRUMB = "goto-crumb"
    EDIT_FILTER = "edit-filter"
    # A press, drag, or double-click in the filter while it is being edited.
    FILTER_POINTER = "filter-pointer"
    CLOSE = "close"
    # The main button: keep the preset on trial.
    USE = "use"
    # Show the layer on its own, or in the mix again.
    SOLO = "solo"


@dataclass(frozen=True)
class BrowserPointerIntent:
    kind: BrowserPointerKind
    index: int | None = None
    text_pointer: TextPointer | None = None


def marker_token_at(measure, markers: str, x: int, pointer_x: float) -> str | None:
    """The marker token (such as ``[F]`` or ``[B]``) under *pointer_x*.

    *markers* is drawn starting at *x*; the spaces between tokens hit nothing.
    """
    start = 0
    for token in markers.split(" "):
        if token:
            left = x + measure.size(markers[:start])[0]
            right = x + measure.size(markers[: start + len(token)])[0]
            if left <= pointer_x < right:
                return token
        start += len(token) + 1
    return None


def row_label(row: BrowserRow) -> str:
    """Display text for *row*, with the folder slash."""
    if row.kind is BrowserRowKind.FOLDER:
        return f"{row.label}/"
    return row.label


@functools.cache
def _imgui():
    from imgui_bundle import imgui as imgui_mod

    return imgui_mod


def centred_line_y(top: float, bottom: float, ink_top: float, ink_bottom: float) -> int:
    """Line top that puts a glyph's ink (offsets from the line top) midway."""
    return int(round((top + bottom) / 2.0 - (ink_top + ink_bottom) / 2.0))


def _contains(rect: Rect, x: float, y: float) -> bool:
    rx, ry, rw, rh = rect
    return rx <= x < rx + rw and ry <= y < ry + rh


def _row_role(row: BrowserRow):
    from cleave.viz.theme import palette

    if row.kind is BrowserRowKind.NOTE:
        return palette().disabled
    if row.kind in (BrowserRowKind.PARENT, BrowserRowKind.NEW_TAG):
        return palette().label
    if row.kind in (BrowserRowKind.FOLDER, BrowserRowKind.COLLECTION):
        return palette().preset_icon
    return palette().value


class PresetBrowserSurface:
    """One frame of the browser. ``intent`` is that frame's pointer result."""

    def __init__(
        self,
        view: BrowserViewState,
        marker_tooltip: Callable[[Path, str], str | None] | None = None,
        *,
        filter_field: InlineField | None = None,
    ) -> None:
        from cleave.viz.shell_widgets import InlineField

        self.view = view
        # The filter's text field, kept across frames so a drag can select.
        self._filter_field = InlineField() if filter_field is None else filter_field
        self._filter_pointer: TextPointer | None = None
        # Hover text for a preset row's marker token, as in the inspector.
        self._marker_tooltip = marker_tooltip
        self.intent: BrowserPointerIntent | None = None
        self.row_rects: tuple[Rect, ...] = ()
        self.row_indices: tuple[int, ...] = ()
        self.crumb_rects: tuple[Rect, ...] = ()
        self.crumb_indices: tuple[int, ...] = ()
        self.filter_rect: Rect | None = None
        self.list_rect: Rect | None = None
        # The status bar's buttons; ``use_rect`` only while a preset is on trial.
        self.use_rect: Rect | None = None
        self.close_rect: Rect | None = None
        # The Solo button; None in preset curation, which shows one layer.
        self.solo_rect: Rect | None = None

    def row_at(self, x: float, y: float) -> int | None:
        """Row index under (*x*, *y*) in the last draw, if any."""
        if self.list_rect is None or index_at((self.list_rect,), x, y) is None:
            return None
        hit = index_at(self.row_rects, x, y)
        return None if hit is None else self.row_indices[hit]

    def draw(self, rect: Rect, *, active: bool) -> None:
        from cleave.viz.shell_windows import draw_fixed_window
        from cleave.viz.theme import palette

        self.intent = None
        self.row_rects = ()
        self.row_indices = ()
        self.crumb_rects = ()
        self.crumb_indices = ()
        self.filter_rect = None
        self.list_rect = None
        self.use_rect = None
        self.close_rect = None
        self.solo_rect = None
        self._filter_pointer = None
        draw_fixed_window(
            PRESET_BROWSER_WINDOW,
            rect,
            active=active,
            idle_border=palette().panel_edge,
            body=self._body,
        )
        self._record_pointer()

    # -- painting ------------------------------------------------------------

    def _body(self) -> None:
        from cleave.viz.modal_layout import form_row_height, form_row_pad_y
        from cleave.viz.icon_button import icon_gap
        from cleave.viz.modal_surface import ImGuiTextMeasure
        from cleave.viz.shell_widgets import PANEL_BORDER_PX, stroke_h_rule
        from cleave.viz.theme import palette, tuning_ui_metrics
        from cleave.viz.title_bar import paint_title_bar

        imgui = _imgui()
        view = self.view
        measure = ImGuiTextMeasure()
        metrics = tuning_ui_metrics()
        pos = imgui.get_window_pos()
        size = imgui.get_window_size()
        ox, oy = int(pos.x), int(pos.y)
        width, height = int(size.x), int(size.y)
        pad = imgui.get_style().window_padding
        pad_x, pad_y = int(pad.x), int(pad.y)
        line_h = measure.get_linesize()
        step = line_h + metrics.line_gap
        content_x = ox + pad_x
        content_w = max(1, width - 2 * pad_x)
        draw = imgui.get_window_draw_list()

        y = oy + pad_y
        bar_bottom = y + line_h + metrics.line_gap
        # The Back arrow sits off the accent bar, on the panel, as the
        # inspector title's arrows do; a gap keeps the two apart.
        # The panel border is filled over the window's edge after this body,
        # so the button's box starts on the first row below it, level with
        # the visible top of the accent bar.
        back_x = self._paint_back_button(
            content_x + content_w,
            (float(oy + PANEL_BORDER_PX), float(bar_bottom)),
        )
        paint_title_bar(
            draw,
            float(ox + 1),
            float(oy + 1),
            float(back_x - icon_gap()),
            float(bar_bottom),
        )
        from cleave.viz.imgui_theme import heading_font

        title_x = content_x
        if view.status is not None and view.status.layer_index is not None:
            title_x += self._paint_swatch(
                draw, content_x, y, line_h, view.status.layer_index
            )
        with heading_font():
            draw_text(
                draw,
                title_x,
                y,
                fit_text_to_width(
                    measure, view.title, max(1, int(back_x - 2 * icon_gap()) - title_x)
                ),
                palette().on_accent,
            )
        y = bar_bottom + metrics.line_gap + form_row_pad_y()
        divider_h = max(1, int(line_h * DIVIDER_LINES))
        rule_y = y + step + divider_h // 2

        # The up arrow, then the path, as in the file picker, with the
        # path's capitals centred between the title bar and the divider.
        path_y = centred_line_y(bar_bottom, rule_y, *capital_ink())
        self._paint_location(draw, measure, content_x, path_y, content_w, line_h)

        stroke_h_rule(
            float(content_x),
            float(content_x + content_w),
            float(rule_y),
            palette().inspector_divider,
        )
        y += step + divider_h + form_row_pad_y()

        self._paint_filter(draw, measure, content_x, y, content_w, line_h)
        y += step + form_row_pad_y()

        list_bottom = oy + height - pad_y
        if view.status is not None:
            list_bottom = self._paint_status(
                draw, measure, view.status, content_x, list_bottom, content_w, line_h, step
            )
        list_h = max(1, list_bottom - y)
        self._paint_list(
            measure,
            content_x,
            y,
            content_w,
            list_h,
            line_h,
            form_row_height(line_h),
            metrics.scrollbar_width,
        )
        if view.loading:
            self._paint_spinner(draw, measure, content_x, y, content_w, list_h)

    def _paint_swatch(self, draw: Any, x: int, y: int, line_h: int, index: int) -> int:
        """The layer's strip row colour as a small square; returns the room it takes."""
        from cleave.viz.shell_widgets import packed_color
        from cleave.viz.theme import palette

        imgui = _imgui()
        colours = palette().timeline_track_colors
        side = max(4, int(line_h * 0.6))
        top = y + (line_h - side) // 2
        low = imgui.ImVec2(float(x), float(top))
        high = imgui.ImVec2(float(x + side), float(top + side))
        draw.add_rect_filled(low, high, packed_color(colours[index % len(colours)]))
        # An outline, so the square shows on the accent bar whatever its colour.
        draw.add_rect(low, high, packed_color(palette().timeline_clip_text))
        return side + max(4, line_h // 3)

    def _paint_status(
        self,
        draw: Any,
        measure,
        status: BrowserStatus,
        x: int,
        bottom: int,
        width: int,
        line_h: int,
        step: int,
    ) -> int:
        """The bar under the list, ending at *bottom*: layer, current, trying,
        buttons. With no layer, only what is on trial and the buttons. The
        same height while the browser is open, so the list does not jump. Returns
        its top edge."""
        from cleave.viz.modal_layout import button_height, form_row_pad_y
        from cleave.viz.shell_widgets import stroke_h_rule
        from cleave.viz.theme import palette

        gap = max(2, step - line_h)
        buttons_y = bottom - button_height(measure)
        text_y = buttons_y - gap - 2 * step
        # The layer's line is as tall as its Solo button.
        head_h = line_h if status.solo is None else button_height(measure)
        head_y = text_y - gap - head_h
        if status.layer is None:
            text_y = head_y = buttons_y - gap - step
        # The rule sits as clear of the list and the text as the one under the path.
        margin = int(line_h * DIVIDER_LINES) // 2 + form_row_pad_y() + gap
        rule_y = head_y - margin
        top = rule_y - margin
        stroke_h_rule(
            float(x), float(x + width), float(rule_y), palette().inspector_divider
        )
        if (
            status.layer is not None
            and status.layer_index is not None
            and status.current is not None
        ):
            name_y = head_y + (head_h - line_h) // 2
            name_x = x + self._paint_swatch(
                draw, x, name_y, line_h, status.layer_index
            )
            name_right = x + width
            if status.solo is not None:
                name_right = self._paint_solo_button(
                    draw, measure, x + width, head_y, lit=status.solo
                )
            draw_text(
                draw,
                name_x,
                name_y,
                fit_text_to_width(measure, status.layer, max(1, name_right - name_x)),
                palette().subheading,
            )
            self._paint_status_line(
                draw, measure, CURRENT_LABEL, status.current, palette().value,
                x, text_y, width,
            )
            text_y += step
        trying = status.trying
        self._paint_status_line(
            draw,
            measure,
            TRYING_LABEL,
            TRYING_HINT if trying is None else trying,
            palette().muted if trying is None else palette().highlight,
            x,
            text_y,
            width,
            note="" if trying is None or status.layer is None else NOT_KEPT_LABEL,
        )
        self._paint_status_buttons(draw, measure, status, x, buttons_y, width)
        return top

    def _paint_solo_button(
        self, draw: Any, measure, right: int, y: int, *, lit: bool
    ) -> int:
        """The Solo button flush right on the layer's line, filled in the solo
        colour while on; returns where the layer's name must stop."""
        from cleave.viz.button_paint import ButtonState, colour_look, paint_look
        from cleave.viz.modal import ButtonRole
        from cleave.viz.modal_layout import (
            button_gap,
            button_height,
            button_widths,
            option_text,
        )
        from cleave.viz.modal_surface import draw_modal_button
        from cleave.viz.theme import palette
        from cleave.viz.tooltips import show_tooltip

        io = _imgui().get_io()
        width = button_widths(measure, (SOLO_LABEL,))[0]
        rect = (right - width, y, width, button_height(measure))
        self.solo_rect = rect
        hovered = _contains(rect, float(io.mouse_pos.x), float(io.mouse_pos.y))
        if lit:
            state = ButtonState.REST
            if hovered:
                held = bool(io.mouse_down[0])
                state = ButtonState.PRESSED if held else ButtonState.HOVER
            paint_look(draw, rect, colour_look(palette().solo_bg, state))
            text_y = y + (rect[3] - measure.get_linesize()) // 2
            text = option_text(SOLO_LABEL)
            draw_text(draw, rect[0], text_y, text, palette().on_lit_icon)
        else:
            draw_modal_button(
                draw, rect, SOLO_LABEL, ButtonRole.PLAIN, measure, focused=hovered
            )
        if hovered:
            show_tooltip(SOLO_LIT_TOOLTIP if lit else SOLO_TOOLTIP)
        return right - width - button_gap()

    def _paint_status_line(
        self,
        draw: Any,
        measure,
        label: str,
        text: str,
        role: tuple[int, int, int],
        x: int,
        y: int,
        width: int,
        *,
        note: str = "",
    ) -> None:
        """A label and value, the value shortened to fit, *note* flush right."""
        from cleave.viz.theme import palette

        label_w = measure.size(label)[0]
        note_w = measure.size(f"  {note}")[0] if note else 0
        draw_text(draw, x, y, label, palette().label)
        room = max(1, width - label_w - note_w)
        draw_text(draw, x + label_w, y, fit_text_to_width(measure, text, room), role)
        if note:
            draw_text(
                draw, x + width - measure.size(note)[0], y, note, palette().muted
            )

    def _paint_status_buttons(
        self, draw: Any, measure, status: BrowserStatus, x: int, y: int, width: int
    ) -> None:
        """The main button on the left while a preset is on trial; Cancel, or
        Close with nothing to undo, stays put on the right."""
        from cleave.viz.modal import ButtonRole
        from cleave.viz.modal_layout import (
            button_gap,
            button_height,
            button_widths,
            option_text,
        )
        from cleave.viz.modal_surface import draw_modal_button
        from cleave.viz.tooltips import show_tooltip

        pointer = _imgui().get_io().mouse_pos
        height = button_height(measure)
        trying = status.trying is not None
        # With no layer, trying a preset changes nothing to cancel.
        changed = trying and status.layer is not None
        close_tooltip = CANCEL_TOOLTIP if changed else CLOSE_TOOLTIP
        if status.layer is None:
            close_tooltip = LIBRARY_CLOSE_TOOLTIP
        # One width for both labels, so the button does not change size.
        close_w = max(button_widths(measure, (CANCEL_LABEL, CLOSE_LABEL)))

        def button(rect: Rect, label: str, role: ButtonRole, tooltip: str) -> None:
            hovered = _contains(rect, float(pointer.x), float(pointer.y))
            draw_modal_button(draw, rect, label, role, measure, focused=hovered)
            if hovered:
                show_tooltip(tooltip)

        self.close_rect = (x + width - close_w, y, close_w, height)
        button(
            self.close_rect,
            CANCEL_LABEL if changed else CLOSE_LABEL,
            ButtonRole.PLAIN,
            close_tooltip,
        )
        if not trying:
            return
        room = max(1, width - close_w - button_gap())
        use_w = min(room, button_widths(measure, (status.use_label,))[0])
        label = fit_text_to_width(
            measure, status.use_label, max(1, use_w - measure.size(option_text(""))[0])
        )
        self.use_rect = (x, y, use_w, height)
        button(self.use_rect, label, ButtonRole.PRIMARY, status.use_tooltip)

    def _paint_back_button(self, right: int, band: tuple[float, float]) -> float:
        """The Back button flush right on the title bar, drawn like the
        inspector title's; returns its left edge."""
        from cleave.viz.icon_button import history_button_width
        from cleave.viz.imgui_icon_button import history_button
        from cleave.viz.material_icons import ARROW_BACK_GLYPH

        width = history_button_width(band[1] - band[0])
        x = float(round(float(right) - width))
        if history_button(
            "##preset-browser-back",
            ARROW_BACK_GLYPH,
            (x, band[0], width, band[1] - band[0]),
            tooltip=BACK_TOOLTIP,
        ).pressed:
            self.intent = BrowserPointerIntent(BrowserPointerKind.CLOSE)
        return x

    def _paint_location(
        self, draw: Any, measure, x: int, y: int, content_w: int, line_h: int
    ) -> None:
        crumbs = self.view.crumbs
        self.crumb_rects, self.crumb_indices = paint_location(
            draw,
            measure,
            tuple(crumb.label for crumb in crumbs),
            tuple(crumb.missing for crumb in crumbs),
            x,
            y,
            content_w,
            line_h,
        )

    def _paint_filter(
        self, draw: Any, measure, x: int, y: int, content_w: int, line_h: int
    ) -> None:
        from cleave.viz.inline_edit import InlineTextView
        from cleave.viz.pointer_cursor import PointerShape, request_pointer
        from cleave.viz.theme import palette

        imgui = _imgui()
        view = self.view
        row = outset_list_row((x, y, content_w, line_h))
        self.filter_rect = row
        pointer = imgui.get_io().mouse_pos
        hovered = _contains(row, pointer.x, pointer.y)
        if hovered:
            request_pointer(PointerShape.TEXT)
        label_w = measure.size(FILTER_LABEL)[0]
        if view.editing:
            draw_text(draw, x, y, FILTER_LABEL, palette().label)
            field_min = imgui.ImVec2(float(x + label_w), float(row[1]))
            field_max = imgui.ImVec2(float(row[0] + row[2]), float(row[1] + row[3]))
            self._filter_pointer = self._filter_field.paint(
                field_min,
                field_max,
                InlineTextView(
                    view.draft,
                    view.caret_index,
                    view.caret_visible,
                    None,
                    view.selection,
                ),
                text_y=float(y),
            )
            return
        if view.focus is BrowserFocus.FILTER:
            paint_list_row(draw, row, "FOCUSED")
        elif hovered:
            paint_list_row(draw, row, "HOVER")
        draw_text(draw, x, y, FILTER_LABEL, palette().label)
        room = max(1, content_w - label_w)
        if view.filter_text:
            draw_text(
                draw,
                x + label_w,
                y,
                fit_text_to_width(measure, view.filter_text, room),
                palette().value,
            )
        else:
            draw_text(
                draw,
                x + label_w,
                y,
                fit_text_to_width(measure, FILTER_PLACEHOLDER, room),
                palette().muted,
            )

    def _paint_spinner(
        self, draw: Any, measure, x: int, top: int, width: int, height: int
    ) -> None:
        """A turning arc over the list while a listing loads."""
        from cleave.viz.imgui_theme import rgba
        from cleave.viz.theme import palette

        imgui = _imgui()
        line_h = measure.get_linesize()
        radius = max(4.0, line_h * 0.7)
        centre_y = top + min(height / 2.0, line_h * 4.0)
        centre = imgui.ImVec2(x + width / 2.0, centre_y)
        start = (imgui.get_time() * SPINNER_TURNS_PER_SEC * 2.0 * math.pi) % (
            2.0 * math.pi
        )
        draw.path_clear()
        draw.path_arc_to(centre, radius, start, start + SPINNER_ARC, 24)
        draw.path_stroke(
            imgui.get_color_u32(rgba(palette().highlight)),
            thickness=max(2.0, line_h / 6.0),
        )
        label_w = measure.size(LOADING_LABEL)[0]
        draw_text(
            draw,
            int(x + (width - label_w) / 2),
            int(centre_y + radius + line_h / 2),
            LOADING_LABEL,
            palette().muted,
        )

    def _paint_list(
        self,
        measure,
        x: int,
        top: int,
        width: int,
        height: int,
        line_h: int,
        row_step: int,
        scrollbar_width: int,
    ) -> None:
        from cleave.viz.imgui_theme import floating_surface
        from cleave.viz.modal_layout import form_row_pad_y

        imgui = _imgui()
        view = self.view
        total = len(view.rows)
        self.list_rect = (x, top, width, height)
        imgui.set_cursor_screen_pos(imgui.ImVec2(float(x), float(top)))
        imgui.set_next_window_content_size(imgui.ImVec2(0.0, float(total * row_step)))
        imgui.push_style_var(imgui.StyleVar_.window_padding, imgui.ImVec2(0.0, 0.0))
        imgui.push_style_var(imgui.StyleVar_.item_spacing, imgui.ImVec2(0.0, 0.0))
        imgui.push_style_var(imgui.StyleVar_.scrollbar_size, float(scrollbar_width))
        flags = list_child_flags()
        if total * row_step > height:
            flags |= int(imgui.WindowFlags_.always_vertical_scrollbar)
        begun = False
        try:
            with floating_surface():
                imgui.begin_child(
                    PRESET_BROWSER_LIST,
                    imgui.ImVec2(float(width), float(height)),
                    0,
                    flags,
                )
            begun = True
            origin = imgui.get_window_pos()
            scroll_y = self._sync_scroll(row_step, float(height))
            row_w = max(1, int(imgui.get_content_region_avail().x) - 3)
            if total:
                imgui.dummy(imgui.ImVec2(1.0, float(total * row_step)))
            start, end = visible_row_range(scroll_y, float(height), row_step, total)
            left = int(origin.x)
            draw = imgui.get_window_draw_list()
            pointer = imgui.get_io().mouse_pos
            hovered_window = bool(imgui.is_window_hovered())
            rects: list[Rect] = []
            indices: list[int] = []
            for index in range(start, end):
                row_top = int(round(float(origin.y) + index * row_step - scroll_y))
                text_y = row_top + form_row_pad_y()
                rect = outset_list_row((left, text_y, row_w, line_h))
                row = view.rows[index]
                selected = index == view.selected_index
                hovered = (
                    hovered_window
                    and rect[0] <= pointer.x < rect[0] + rect[2]
                    and rect[1] <= pointer.y < rect[1] + rect[3]
                )
                if selected or hovered:
                    push_list_highlight_clip(draw)
                    try:
                        if not selected:
                            paint_list_row(draw, rect, "HOVER")
                        elif view.focus is BrowserFocus.LIST and not view.loading:
                            paint_list_row(draw, rect, "FOCUSED")
                        else:
                            # The filter holds the keys; the row stays chosen.
                            paint_list_row(draw, rect, "SELECTED")
                    finally:
                        draw.pop_clip_rect()
                self._paint_row(draw, measure, row, left, text_y, row_w, selected)
                if hovered:
                    self._row_marker_tooltip(measure, row, left + row_w, pointer.x)
                rects.append(rect)
                indices.append(index)
            self.row_rects = tuple(rects)
            self.row_indices = tuple(indices)
        finally:
            if begun:
                imgui.end_child()
            imgui.pop_style_var(3)

    def _paint_row(
        self,
        draw: Any,
        measure,
        row: BrowserRow,
        x: int,
        y: int,
        width: int,
        selected: bool,
    ) -> None:
        from cleave.viz.theme import palette

        detail = row.detail
        detail_w = measure.size(detail)[0] if detail else 0
        gap = measure.size("  ")[0] if detail else 0
        status = self.view.status
        current = (
            row.kind is BrowserRowKind.PRESET
            and status is not None
            and row.path is not None
            and row.path == status.current_path
        )
        tag_w = measure.size(f"  {CURRENT_TAG}")[0] if current else 0
        label_room = max(1, width - detail_w - gap - tag_w)
        label = fit_text_to_width(measure, row_label(row), label_room)
        if self.view.loading:
            role = palette().disabled
        else:
            role = palette().value if selected else _row_role(row)
        draw_text(draw, x, y, label, role)
        if current:
            tag_x = x + width - detail_w - gap - measure.size(CURRENT_TAG)[0]
            draw_text(draw, tag_x, y, CURRENT_TAG, palette().label)
        if detail:
            detail_role = palette().muted if row.kind is BrowserRowKind.FOLDER else palette().highlight
            draw_text(draw, x + width - detail_w, y, detail, detail_role)

    def _row_marker_tooltip(
        self, measure, row: BrowserRow, right: int, pointer_x: float
    ) -> None:
        """Tooltip for the preset row marker under the pointer, such as ``[F]``."""
        from cleave.viz.tooltips import show_tooltip

        if (
            self._marker_tooltip is None
            or row.kind is not BrowserRowKind.PRESET
            or row.path is None
            or not row.detail
        ):
            return
        x = right - measure.size(row.detail)[0]
        token = marker_token_at(measure, row.detail, x, pointer_x)
        if token is None:
            return
        text = self._marker_tooltip(row.path, token)
        if text is not None:
            show_tooltip(text)

    def _sync_scroll(self, row_step: int, view_h: float) -> float:
        """Keep the selection on screen when it or the listing changes; apply the wheel."""
        from cleave.viz.scroll_follow import clamp_scroll, scroll_to_reveal

        imgui = _imgui()
        view = self.view
        storage = imgui.get_state_storage()
        loc_id = imgui.get_id("##browse-loc")
        sel_id = imgui.get_id("##browse-sel")
        loc_key = int(imgui.get_id(view.location_key)) & 0x7FFFFFFF
        prev_loc = storage.get_int(loc_id, -1)
        prev_sel = storage.get_int(sel_id, -1)
        scroll_y = float(imgui.get_scroll_y())
        count = len(view.rows)
        max_scroll = max(0.0, count * row_step - view_h)
        wheel = float(imgui.get_io().mouse_wheel)
        wheeled = bool(imgui.is_window_hovered()) and wheel != 0.0 and max_scroll > 0.0
        moved = prev_loc != loc_key
        if moved:
            scroll_y = 0.0
        if wheeled:
            scroll_y = clamp_scroll(
                scroll_y + wheel_scroll_px(wheel, row_step),
                row_stride=row_step,
                view_height=view_h,
                row_count=count,
            )
        elif moved or prev_sel != view.selected_index:
            scroll_y = scroll_to_reveal(
                scroll_y,
                view.selected_index,
                row_stride=row_step,
                view_height=view_h,
                row_count=count,
            )
        if abs(scroll_y - float(imgui.get_scroll_y())) > 0.01:
            imgui.set_scroll_y(float(scroll_y))
            window = imgui.internal.get_current_window()
            window.scroll = imgui.ImVec2(float(window.scroll.x), float(scroll_y))
        storage.set_int(loc_id, loc_key)
        storage.set_int(sel_id, view.selected_index)
        return scroll_y

    # -- pointer -------------------------------------------------------------

    def _record_pointer(self) -> None:
        if self.intent is not None:
            return
        if self._filter_pointer is not None:
            self.intent = BrowserPointerIntent(
                BrowserPointerKind.FILTER_POINTER, text_pointer=self._filter_pointer
            )
            return
        imgui = _imgui()
        io = imgui.get_io()
        x, y = float(io.mouse_pos.x), float(io.mouse_pos.y)
        clicked = bool(io.mouse_clicked[0])
        double = bool(imgui.is_mouse_double_clicked(0))
        if clicked and self.use_rect is not None and _contains(self.use_rect, x, y):
            self.intent = BrowserPointerIntent(BrowserPointerKind.USE)
            return
        if clicked and self.solo_rect is not None and _contains(self.solo_rect, x, y):
            self.intent = BrowserPointerIntent(BrowserPointerKind.SOLO)
            return
        if clicked and self.close_rect is not None and _contains(self.close_rect, x, y):
            self.intent = BrowserPointerIntent(BrowserPointerKind.CLOSE)
            return
        row = self.row_at(x, y)
        if double and row is not None:
            self.intent = BrowserPointerIntent(BrowserPointerKind.OPEN_ROW, row)
            return
        if clicked and row is not None:
            self.intent = BrowserPointerIntent(BrowserPointerKind.SELECT_ROW, row)
            return
        if (
            clicked
            and self.filter_rect is not None
            and _contains(self.filter_rect, x, y)
        ):
            self.intent = BrowserPointerIntent(BrowserPointerKind.EDIT_FILTER)
            return
        crumb = index_at(self.crumb_rects, x, y)
        if clicked and crumb is not None:
            self.intent = BrowserPointerIntent(
                BrowserPointerKind.GOTO_CRUMB, self.crumb_indices[crumb]
            )
