"""Fixed shell windows, their borders, and the chrome above them."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from enum import Enum

from imgui_bundle import imgui

from cleave.viz.imgui_theme import rgba
from cleave.viz.shell_layout import (
    SPLITTER_GRIP_MARK_GAP_PX,
    SPLITTER_GRIP_MARK_WIDTH_PX,
    SPLITTER_GRIP_MARKS,
    GripRect,
    grip_marks,
)
from cleave.viz.shell_widgets import PANEL_BORDER_PX, stroke_h_gradient_rule
from cleave.viz.theme import palette, ui_chrome_px

HELP_WINDOW = "##shell-help"
SHELL_FLAGS = (
    int(imgui.WindowFlags_.no_title_bar)
    | int(imgui.WindowFlags_.no_resize)
    | int(imgui.WindowFlags_.no_move)
    | int(imgui.WindowFlags_.no_saved_settings)
    | int(imgui.WindowFlags_.no_focus_on_appearing)
    | int(imgui.WindowFlags_.no_bring_to_front_on_focus)
    | int(imgui.WindowFlags_.no_nav)
    | int(imgui.WindowFlags_.no_scrollbar)
    | int(imgui.WindowFlags_.no_scroll_with_mouse)
)
_CHROME_WINDOW = "##shell-chrome"
_CHROME_FLAGS = (
    int(imgui.WindowFlags_.no_background)
    | int(imgui.WindowFlags_.no_inputs)
    | int(imgui.WindowFlags_.no_title_bar)
    | int(imgui.WindowFlags_.no_resize)
    | int(imgui.WindowFlags_.no_move)
    | int(imgui.WindowFlags_.no_saved_settings)
    | int(imgui.WindowFlags_.no_focus_on_appearing)
    | int(imgui.WindowFlags_.no_bring_to_front_on_focus)
    | int(imgui.WindowFlags_.no_nav)
)


# How far the panel glow reaches down a panel, at shell scale 1.0.
PANEL_GLOW_DEPTH_PX = 160.0


class ShellSurface(Enum):
    """The fill of a fixed shell window."""

    # Side panels and help: background, with the panel glow at the top.
    PANEL = "panel"
    # The transport: bar_bg, one band with the menu bar.
    BAR = "bar"


def panel_glow_depth(height: float) -> float:
    """Pixels the panel glow fades over, in a panel *height* pixels tall."""
    return max(0.0, min(float(height), ui_chrome_px(PANEL_GLOW_DEPTH_PX)))


def _paint_panel_glow(rect: tuple[int, int, int, int]) -> None:
    """Fade ``panel_glow`` down from the top of *rect*, under the panel's content."""
    p = palette()
    if p.panel_glow_alpha <= 0:
        return
    x, y, w, h = rect
    depth = panel_glow_depth(h)
    if depth <= 0.0 or w <= 0:
        return
    top = imgui.get_color_u32(rgba(p.panel_glow, p.panel_glow_alpha / 255.0))
    clear = imgui.get_color_u32(rgba(p.panel_glow, 0.0))
    draw = imgui.get_window_draw_list()
    x0, y0 = float(x), float(y)
    x1 = x0 + float(w)
    draw.push_clip_rect(imgui.ImVec2(x0, y0), imgui.ImVec2(x1, y0 + float(h)), False)
    try:
        draw.add_rect_filled_multi_color(
            imgui.ImVec2(x0, y0), imgui.ImVec2(x1, y0 + depth), top, top, clear, clear
        )
    finally:
        draw.pop_clip_rect()


def shell_window_flags(base: int, *, scrollable: bool) -> int:
    """Shell window flags. Scrollable panels keep the wheel and the scrollbar."""
    flags = int(base)
    if not scrollable:
        return flags
    hidden = (
        int(imgui.WindowFlags_.no_scrollbar)
        | int(imgui.WindowFlags_.no_scroll_with_mouse)
    )
    return flags & ~hidden


def scroll_clip_span(window_y: float, window_h: float, pad_y: float) -> tuple[float, float]:
    """Top and bottom clip edges for a scrollable panel's content.

    Dear ImGui clips window content at the border, so rows that overflow run
    into it. Insetting by the window padding keeps the same gap at the top
    and bottom edges that an unscrolled list has.
    """
    top = window_y + pad_y
    bottom = max(top, window_y + window_h - pad_y)
    return top, bottom


def _draw_padded_scroll_body(body: Callable[[], None]) -> None:
    """Draw *body* clipped inside the window padding, top and bottom."""
    pos = imgui.get_window_pos()
    size = imgui.get_window_size()
    top, bottom = scroll_clip_span(
        float(pos.y), float(size.y), float(imgui.get_style().window_padding.y)
    )
    imgui.push_clip_rect(
        imgui.ImVec2(float(pos.x), top),
        imgui.ImVec2(float(pos.x + size.x), bottom),
        True,
    )
    try:
        body()
    finally:
        imgui.pop_clip_rect()


def panel_border_overlap_px(border_size: float) -> int:
    """Pixels to pull a panel up so its top border shares the rule above.

    The transport rule fills the bar's last *border_size* rows, and a panel
    border fills its first *border_size* rows, so overlapping by the border
    width puts the two strokes on the same rows.
    """
    if border_size <= 0.0:
        return 0
    return max(1, int(round(border_size)))


def overlap_panel(
    rect: tuple[int, int, int, int], overlap: int
) -> tuple[int, int, int, int]:
    """Pull a panel up so its top border sits on the rule above it.

    The bottom edge stays put. The extra pixel covers the line already drawn
    by the window above, so the two strokes share one row.
    """
    x, y, width, height = rect
    if overlap <= 0 or height <= 0 or y < overlap:
        return rect
    return (x, y - overlap, width, height + overlap)


def fill_rect_border(rect: tuple[int, int, int, int], color_rgba: imgui.ImVec4) -> None:
    """Outline of the panel border width around *rect* on the current window.

    A stroked border is anti-aliased, so the solid rule underneath shows
    through it. Filled edges cover that rule.
    """
    x, y, w, h = rect
    if w <= 2 * PANEL_BORDER_PX or h <= 2 * PANEL_BORDER_PX:
        return
    color = imgui.get_color_u32(color_rgba)
    draw = imgui.get_window_draw_list()
    x0, y0 = float(x), float(y)
    x1, y1 = x0 + float(w), y0 + float(h)
    t = PANEL_BORDER_PX
    draw.add_rect_filled(imgui.ImVec2(x0, y0), imgui.ImVec2(x1, y0 + t), color)
    draw.add_rect_filled(imgui.ImVec2(x0, y1 - t), imgui.ImVec2(x1, y1), color)
    draw.add_rect_filled(imgui.ImVec2(x0, y0), imgui.ImVec2(x0 + t, y1), color)
    draw.add_rect_filled(imgui.ImVec2(x1 - t, y0), imgui.ImVec2(x1, y1), color)


def draw_panel_border(
    rect: tuple[int, int, int, int], color_rgba: imgui.ImVec4
) -> None:
    """Outline above the shell windows that share its edges.

    Shell windows stay in an earlier display slot, so a border drawn with
    its panel sits under the rule it overlaps. This window is moved in front
    of those panels and left behind the menu popup, which begins afterwards.
    """
    display = imgui.get_io().display_size
    imgui.set_next_window_pos(imgui.ImVec2(0.0, 0.0), imgui.Cond_.always)
    imgui.set_next_window_size(
        imgui.ImVec2(display.x, display.y), imgui.Cond_.always
    )
    imgui.push_style_var(imgui.StyleVar_.window_border_size, 0.0)
    try:
        _visible, _opened = imgui.begin(
            "##shell-focus-border", None, _CHROME_FLAGS
        )
        try:
            imgui.internal.bring_window_to_display_front(
                imgui.internal.find_window_by_name("##shell-focus-border")
            )
            draw = imgui.get_window_draw_list()
            draw.push_clip_rect(imgui.ImVec2(0.0, 0.0), display, False)
            try:
                fill_rect_border(rect, color_rgba)
            finally:
                draw.pop_clip_rect()
        finally:
            imgui.end()
    finally:
        imgui.pop_style_var()


def draw_fixed_window(
    title: str,
    rect: tuple[int, int, int, int],
    *,
    active: bool,
    body: Callable[[], None],
    idle_border: tuple[int, int, int] | None = None,
    scrollable: bool = False,
    surface: ShellSurface = ShellSurface.PANEL,
) -> None:
    x, y, w, h = rect
    if w <= 0 or h <= 0:
        return
    border = palette().panel_focus_edge if active else idle_border
    imgui.set_next_window_pos(
        imgui.ImVec2(float(x), float(y)), imgui.Cond_.always
    )
    imgui.set_next_window_size(
        imgui.ImVec2(float(w), float(h)), imgui.Cond_.always
    )
    imgui.push_style_var(
        imgui.StyleVar_.window_border_size,
        PANEL_BORDER_PX if border is not None else 0.0,
    )
    pushed = 0
    if border is not None:
        # ImGui centres a thick window border on a half pixel, which
        # blurs it; hide that stroke and fill the edges instead.
        imgui.push_style_color(imgui.Col_.border, rgba(border, 0.0))
        pushed += 1
    if surface is ShellSurface.BAR:
        imgui.push_style_color(imgui.Col_.window_bg, rgba(palette().bar_bg))
        pushed += 1
    try:
        _visible, _opened = imgui.begin(
            title,
            None,
            shell_window_flags(SHELL_FLAGS, scrollable=scrollable),
        )
        try:
            if surface is ShellSurface.PANEL:
                _paint_panel_glow(rect)
            if scrollable:
                _draw_padded_scroll_body(body)
            else:
                body()
            if border is not None:
                draw = imgui.get_window_draw_list()
                draw.push_clip_rect(
                    imgui.ImVec2(float(x), float(y)),
                    imgui.ImVec2(float(x + w), float(y + h)),
                    False,
                )
                try:
                    fill_rect_border(rect, rgba(border))
                finally:
                    draw.pop_clip_rect()
        finally:
            imgui.end()
    finally:
        if pushed:
            imgui.pop_style_color(pushed)
        imgui.pop_style_var()


def draw_shell_chrome(
    rule_y: float | None,
    dropdown_span: tuple[float, float] | None,
    grips: Sequence[tuple[GripRect, bool]] = (),
) -> None:
    """Menu rule (a ``menu_rule_from`` to ``menu_rule_to`` gradient) and splitter grips, above the shell windows.

    Each grip is a capsule in the focused panel's outline colour; a hot one
    (under the pointer or being dragged) draws in the highlight yellow.

    Full-display, no background, and no inputs. Raised after Begin so the
    order stays shell windows, dropdown, then this window.
    """
    display = imgui.get_io().display_size
    imgui.set_next_window_pos(imgui.ImVec2(0.0, 0.0), imgui.Cond_.always)
    imgui.set_next_window_size(
        imgui.ImVec2(display.x, display.y), imgui.Cond_.always
    )
    # A non-zero border insets the window clip and would eat the edge rule.
    imgui.push_style_var(imgui.StyleVar_.window_border_size, 0.0)
    try:
        _visible, _opened = imgui.begin(_CHROME_WINDOW, None, _CHROME_FLAGS)
        try:
            imgui.internal.bring_window_to_display_front(
                imgui.internal.find_window_by_name(_CHROME_WINDOW)
            )
            draw = imgui.get_window_draw_list()
            draw.push_clip_rect(imgui.ImVec2(0.0, 0.0), display, False)
            try:
                if rule_y is not None:
                    p = palette()
                    stroke_h_gradient_rule(
                        0.0,
                        display.x,
                        rule_y,
                        rgba(p.menu_rule_from),
                        rgba(p.menu_rule_to),
                        PANEL_BORDER_PX,
                    )
                    span = dropdown_span
                    if span is not None:
                        # The popup's top border sits on this row.
                        edge = rgba(p.surface_edge)
                        stroke_h_gradient_rule(
                            span[0], span[1], rule_y, edge, edge, PANEL_BORDER_PX
                        )
                _draw_grips(draw, grips)
            finally:
                draw.pop_clip_rect()
        finally:
            imgui.end()
    finally:
        imgui.pop_style_var()


def _draw_grips(
    draw: imgui.ImDrawList, grips: Sequence[tuple[GripRect, bool]]
) -> None:
    if not grips:
        return
    idle = imgui.get_color_u32(rgba(palette().panel_focus_edge))
    hot = imgui.get_color_u32(rgba(palette().highlight))
    # Notches are the panel background, so they read as cuts in the grip.
    notch = imgui.get_color_u32(rgba(palette().background))
    gap = ui_chrome_px(SPLITTER_GRIP_MARK_GAP_PX)
    width = max(1.0, ui_chrome_px(SPLITTER_GRIP_MARK_WIDTH_PX))
    for rect, is_hot in grips:
        x0, y0, x1, y1 = rect
        rounding = min(x1 - x0, y1 - y0) / 2.0
        draw.add_rect_filled(
            imgui.ImVec2(x0, y0),
            imgui.ImVec2(x1, y1),
            hot if is_hot else idle,
            rounding,
        )
        for mx0, my0, mx1, my1 in grip_marks(rect, SPLITTER_GRIP_MARKS, gap, width):
            draw.add_rect_filled(
                imgui.ImVec2(mx0, my0), imgui.ImVec2(mx1, my1), notch
            )
