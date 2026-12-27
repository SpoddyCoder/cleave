"""Geometry for every icon button in the shell.

One rule for the navigator, the inspector, dialogs, the transport bar, and the
timeline strip: a button's box is as tall as its row's highlight band, an
icon's box is square, and the glyph sits centred in it. Callers choose the
glyph, colours, and state; they never size or place a box themselves.

Pure geometry, so the ImGui hosts, the pygame strip, and tests share it.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from cleave.viz.theme import ui_chrome_px

# Top and bottom y of a row's highlight band.
Band = tuple[float, float]
# x, y, width, height.
FRect = tuple[float, float, float, float]

# Gap between neighbouring icon buttons, so lit fills read apart. Base pixels
# at a shell scale of 1.0.
ICON_GAP_PX = 2.0

# Gap between neighbouring framed play controls: the transport's buttons, and
# the corner buttons on the timeline strip. Base pixels at a shell scale of 1.0.
TRANSPORT_BUTTON_GAP_PX = 3.0


# Thickness of the underline under the active page tab. Base pixels at a
# shell scale of 1.0.
TAB_RULE_PX = 2.0

# Radius of a page tab's top corners. Base pixels at a shell scale of 1.0.
TAB_CORNER_PX = 4.0


# Width of a page history button (Back, Forward), in icon boxes.
HISTORY_BUTTON_BOXES = 1.5


def history_button_width(side: float) -> float:
    """Width of a page history button for icon boxes *side* wide."""
    return float(round(side * HISTORY_BUTTON_BOXES))


def icon_gap() -> float:
    """Gap between neighbouring icon boxes at the live UI scale."""
    return float(round(ui_chrome_px(ICON_GAP_PX)))


def info_icon_gap(side: float) -> float:
    """Gap between a row's information icons and its controls: half an icon
    box *side* wide, so the two groups read apart."""
    return float(round(side * 0.5))


def transport_button_gap() -> float:
    """Gap between neighbouring play controls at the live UI scale.

    Whole pixels: a fractional gap would add up along the row, and the buttons,
    each drawn on a whole pixel, would sit unevenly.
    """
    return float(round(ui_chrome_px(TRANSPORT_BUTTON_GAP_PX)))


def band_side(band: Band) -> float:
    """Side of an icon box on *band*: the band's height."""
    return band[1] - band[0]


def icon_box(x: float, band: Band) -> FRect:
    """Square box with its left edge at *x* and the band's top and bottom."""
    return float(round(x)), band[0], band_side(band), band_side(band)


def text_box(x: float, text_w: float, space_w: float, band: Band) -> FRect:
    """Box for a text glyph or label: the text plus a space, the band tall.

    *x* is where the text's box starts; the text sits centred in it.
    """
    return float(round(x)), band[0], text_w + space_w, band_side(band)


def tab_box(x: float, text_w: float, space_w: float, band: Band) -> FRect:
    """Box for a page tab: its label with a space either side, the band tall."""
    return text_box(x, text_w + space_w, space_w, band)


def tab_rule_px() -> float:
    """Active tab underline thickness at the live UI scale, in whole pixels."""
    return float(max(1, round(ui_chrome_px(TAB_RULE_PX))))


def tab_corner_px() -> float:
    """Page tab top-corner radius at the live UI scale, in whole pixels."""
    return float(max(1, round(ui_chrome_px(TAB_CORNER_PX))))


def glyph_x(box: FRect, glyph_w: float) -> float:
    """Left of a glyph *glyph_w* wide, centred in *box*, on a whole pixel.

    An odd spare pixel goes to the right margin, as in ``ink_origin``.
    """
    return float(box[0] + math.floor((box[2] - glyph_w) * 0.5))


def ink_origin(box: FRect, ink: FRect) -> tuple[float, float]:
    """Where to draw a glyph so its ink sits centred in *box*.

    *ink* is the painted bounds ``(x, y, w, h)`` relative to the glyph's draw
    origin, so a glyph's own uneven padding never shifts it. The ink lands on
    whole pixels; an odd spare pixel goes to the right and bottom margins.
    """
    bx, by, bw, bh = box
    ix, iy, iw, ih = ink
    return bx + math.floor((bw - iw) * 0.5) - ix, by + math.floor((bh - ih) * 0.5) - iy


def strip_rects(box: FRect, font_size: float) -> tuple[FRect, ...]:
    """The split layout mark: four vertical bars centred in *box*.

    Sized to match the font's icons at *font_size*. Bars and gaps are whole
    pixels, so all four look the same and stay sharp.
    """
    bar = float(max(1, round(font_size / 8)))
    gap = float(max(1, round(font_size / 12)))
    height = float(round(font_size * 2 / 3))
    x, y = ink_origin(box, (0.0, 0.0, 4 * bar + 3 * gap, height))
    return tuple((x + index * (bar + gap), y, bar, height) for index in range(4))


def icon_columns(
    right_x: float, count: int, side: float, gap: float
) -> tuple[float, ...]:
    """Left edges of *count* icon columns ending flush at *right_x*, in order."""
    start = right_x - count * side - max(0, count - 1) * gap
    return tuple(start + index * (side + gap) for index in range(count))


def icon_row(
    left_x: float, count: int, side: float, gap: float
) -> tuple[float, ...]:
    """Left edges of *count* icon columns from *left_x*, left to right."""
    return tuple(left_x + index * (side + gap) for index in range(count))


def box_contains(box: FRect, x: float, y: float) -> bool:
    bx, by, bw, bh = box
    return bx <= x < bx + bw and by <= y < by + bh


def box_index_at(boxes: Sequence[FRect], x: float, y: float) -> int | None:
    """Index of the box under the point, or None."""
    for index, box in enumerate(boxes):
        if box_contains(box, x, y):
            return index
    return None
