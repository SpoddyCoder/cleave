"""The accent bar behind a heading: panel, help column section, and modal titles.

It is the inspector title's settled band: the accent gradient, blue into
violet, across the full width, with the heading in ``on_accent`` on it.
"""

from __future__ import annotations

import math

from imgui_bundle import imgui

from cleave.viz.imgui_theme import rgba, row_band_side
from cleave.viz.progress_bar import accent_at
from cleave.viz.shell_widgets import divider_rule_y, PANEL_BORDER_PX


def paint_title_bar(
    draw: imgui.ImDrawList, x0: float, y0: float, x1: float, y1: float
) -> None:
    """Fill (*x0*, *y0*) to (*x1*, *y1*) with the accent gradient, left to right."""
    if x1 <= x0 or y1 <= y0:
        return
    left = int(imgui.get_color_u32(rgba(accent_at(0.0))))
    right = int(imgui.get_color_u32(rgba(accent_at(1.0))))
    draw.add_rect_filled_multi_color(
        imgui.ImVec2(x0, y0), imgui.ImVec2(x1, y1), left, right, right, left
    )


def title_block_height() -> float:
    """Layout height the inspector's title block reserves: one text line plus a row band.

    With the item spacing after it, that leaves room for the icon line and
    the title line, one row band each.
    """
    return imgui.get_text_line_height() + row_band_side()


def title_block_growth(line_gap: float, *, icon_line: bool) -> float:
    """Height the inspector's title block takes past ``title_block_height``.

    *line_gap* (``title_bar_gap``) goes between the bar and the icon line. A
    page with nothing on its icon line drops the line and that gap, so the
    divider sits as far under the bar as the panel's border is above it.
    """
    return line_gap if icon_line else -row_band_side()


def title_bar_gap() -> float:
    """Gap above a panel's title bar, inside its border, and below it.

    It is the margin the inspector's title block, with no gap between its two
    lines, would leave above the bar and below the icon line, between the
    panel's top border and the divider rule. The inspector adds it between
    the lines too, and the navigator leaves it above its first row, so the
    two panels' bars sit alike. Call inside the panel's window.
    """
    style = imgui.get_style()
    top_y = imgui.get_window_pos().y
    rule_y = divider_rule_y(
        top_y + style.window_padding.y + title_block_height() + style.item_spacing.y
    )
    free = rule_y - top_y - PANEL_BORDER_PX - 2.0 * row_band_side()
    return float(max(0, math.floor(free * 0.5)))
