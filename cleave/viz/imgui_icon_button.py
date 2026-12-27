"""The one icon button for ImGui hosts.

Every icon or arrow a press acts on (navigator twisties and toggles, the
inspector title's icon line, row icons, steppers, the transport bar) draws
here. Back and Forward (the inspector title, the preset browser) draw with
``history_button``, a solid button wider than an icon box; a button that opens
something from a heading draws framed with ``framed_icon_button``; and the
inspector title's page tabs with ``tab_button``.
Callers pass the glyph, its colours and state, and the row's band; the box,
the hover wash, glyph placement, the pointer, and the tooltip are the same
everywhere. Geometry lives in ``icon_button``.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass

from imgui_bundle import imgui

from cleave.viz.button_paint import (
    ButtonState,
    ButtonTone,
    button_text_role,
    paint_button,
    paint_gloss,
)
from cleave.viz.icon_button import (
    Band,
    FRect,
    glyph_x,
    icon_box,
    ink_origin,
    strip_rects,
    tab_corner_px,
    tab_rule_px,
)
from cleave.viz.imgui_theme import heading_font, rgba, shift, shift_brightness
from cleave.viz.material_icons import SPLIT_STRIPS_GLYPH, is_letter_icon
from cleave.viz.pointer_cursor import PointerShape, request_pointer
from cleave.viz.theme import palette
from cleave.viz.tooltips import show_tooltip


# An RGB theme role, or a colour already resolved for ImGui.
Color = tuple[int, int, int] | imgui.ImVec4
# Hover text, or a callable that builds it only when hovered.
Tooltip = str | Callable[[], str] | None


@dataclass(frozen=True)
class IconButtonState:
    pressed: bool
    hovered: bool
    held: bool
    activated: bool
    released: bool


def glyph_drop(glyph: str) -> float:
    """Pixels to lower a merged icon so it centres on the capitals beside it."""
    font = imgui.get_font_baked()
    icon = font.find_glyph(ord(glyph))
    cap = font.find_glyph(ord("A"))
    return float(round(((cap.y0 + cap.y1) - (icon.y0 + icon.y1)) * 0.5))


def glyph_ink(glyph: str) -> FRect:
    """Painted bounds of *glyph* in the current font, relative to its draw origin."""
    g = imgui.get_font_baked().find_glyph(ord(glyph))
    return g.x0, g.y0, g.x1 - g.x0, g.y1 - g.y0


def _u32(color: Color) -> int:
    return imgui.get_color_u32(color if isinstance(color, imgui.ImVec4) else rgba(color))


def text_top(box: FRect) -> float:
    """Top of a text line centred in *box*, on a whole pixel."""
    return float(box[1] + round((box[3] - imgui.get_text_line_height()) * 0.5))


def paint_box(
    box: FRect,
    text: str,
    *,
    color: Color,
    hovered: bool = False,
    fill: tuple[int, int, int] | None = None,
    fill_alpha: float = 1.0,
    edge: tuple[int, int, int] | None = None,
    icon: bool = True,
) -> None:
    """Paint one button: its fill or the hover wash, then *text* centred.

    A hovered button with no fill takes the violet hover wash and outline and
    draws its text in the hover yellow. A hovered lit button brightens its own
    fill and outlines it in a paler shade, keeping its glyph colour. A fill with an
    *edge* is an off button's: outlined at rest, and under the pointer it takes
    the hover wash like a button with no fill. With
    *icon*, a single glyph centres by its ink, so its own padding never shifts
    it; text centres on its line, to stay level with the text beside it.
    Letters standing in for an icon (S, M, FX) draw in the bold face.
    ``SPLIT_STRIPS_GLYPH`` is drawn as bars, not from the font.
    """
    if hovered and edge is not None:
        fill = None
    if fill is not None:
        if hovered:
            lit = shift_brightness(fill, palette().icon_lit_hover_lift)
            paint_wash(box, lit, fill_alpha)
            paint_edge(box, shift(lit, palette().icon_lit_hover_edge_lift))
        else:
            paint_wash(box, fill, fill_alpha)
            if edge is not None:
                paint_edge(box, edge)
    elif hovered:
        paint_hover(box)
    text_color = palette().icon_hover_fg if hovered and fill is None else color
    if text == SPLIT_STRIPS_GLYPH:
        draw = imgui.get_window_draw_list()
        for x, y, w, h in strip_rects(box, imgui.get_font_size()):
            draw.add_rect_filled(
                imgui.ImVec2(x, y), imgui.ImVec2(x + w, y + h), _u32(text_color)
            )
        return
    with heading_font() if icon and is_letter_icon(text) else nullcontext():
        if icon and len(text) == 1:
            x, y = ink_origin(box, glyph_ink(text))
        else:
            x, y = glyph_x(box, imgui.calc_text_size(text).x), text_top(box)
        imgui.get_window_draw_list().add_text(imgui.ImVec2(x, y), _u32(text_color), text)


def paint_wash(
    box: FRect,
    color: tuple[int, int, int] | None = None,
    alpha: float | None = None,
    *,
    top_rounding: float = 0.0,
) -> None:
    """Fill *box*: the hover wash by default, or a lit button's colour.

    *top_rounding* rounds the top two corners to that radius. The box may run
    into the window padding, so only the window clips it.
    """
    if color is None:
        color = palette().icon_hover_bg
    if alpha is None:
        alpha = palette().icon_hover_bg_alpha / 255.0
    draw = imgui.get_window_draw_list()
    x, y, w, h = box
    win_pos = imgui.get_window_pos()
    win_size = imgui.get_window_size()
    draw.push_clip_rect(
        win_pos, imgui.ImVec2(win_pos.x + win_size.x, win_pos.y + win_size.y), False
    )
    try:
        draw.add_rect_filled(
            imgui.ImVec2(x, y),
            imgui.ImVec2(x + w, y + h),
            imgui.get_color_u32(rgba(color, alpha)),
            top_rounding,
            _top_corners(top_rounding),
        )
    finally:
        draw.pop_clip_rect()


def _top_corners(rounding: float) -> int:
    """Draw flags that round only the top corners, or none without *rounding*."""
    return int(imgui.ImDrawFlags_.round_top if rounding > 0 else imgui.ImDrawFlags_.round_none)


def paint_hover(box: FRect, *, top_rounding: float = 0.0) -> None:
    """The hover look of an unlit icon or text button: violet wash and outline."""
    paint_wash(box, top_rounding=top_rounding)
    paint_edge(box, palette().icon_hover_edge, top_rounding=top_rounding)


def paint_edge(
    box: FRect, color: tuple[int, int, int], *, top_rounding: float = 0.0
) -> None:
    """A 1px outline just inside *box*, clipped only by the window.

    *top_rounding* rounds the top two corners to that radius."""
    draw = imgui.get_window_draw_list()
    x, y, w, h = box
    win_pos = imgui.get_window_pos()
    win_size = imgui.get_window_size()
    draw.push_clip_rect(
        win_pos, imgui.ImVec2(win_pos.x + win_size.x, win_pos.y + win_size.y), False
    )
    try:
        draw.add_rect(
            imgui.ImVec2(x, y),
            imgui.ImVec2(x + w, y + h),
            imgui.get_color_u32(rgba(color)),
            top_rounding,
            1.0,
            _top_corners(top_rounding),
        )
    finally:
        draw.pop_clip_rect()


def box_button(
    item_id: str,
    box: FRect,
    *,
    enabled: bool = True,
    inert: bool = False,
    pointer: PointerShape = PointerShape.HAND,
    tooltip: Tooltip = None,
) -> IconButtonState:
    """Take hover and press over *box* without moving the layout cursor.

    The hit area is the whole box, so it matches the wash. A row selectable
    drawn first must allow overlap. A disabled button never reports hover;
    an inert one hovers but keeps the arrow pointer.
    """
    x, y, w, h = box
    rect = imgui.internal.ImRect(imgui.ImVec2(x, y), imgui.ImVec2(x + w, y + h))
    iid = imgui.get_id(item_id)
    if not imgui.internal.item_add(rect, iid):
        return IconButtonState(False, False, False, False, False)
    pressed, hovered, held = imgui.internal.button_behavior(rect, iid, False, False)
    if hovered and tooltip is not None:
        show_tooltip(tooltip() if callable(tooltip) else tooltip)
    live = hovered and enabled
    if live and not inert:
        request_pointer(pointer)
    return IconButtonState(
        pressed=pressed,
        hovered=live,
        held=held,
        activated=imgui.is_item_activated(),
        released=imgui.is_item_deactivated(),
    )


def icon_button(
    item_id: str,
    glyph: str,
    x: float,
    band: Band,
    *,
    color: Color,
    fill: tuple[int, int, int] | None = None,
    fill_alpha: float = 1.0,
    edge: tuple[int, int, int] | None = None,
    enabled: bool = True,
    inert: bool = False,
    pointer: PointerShape = PointerShape.HAND,
    tooltip: Tooltip = None,
) -> IconButtonState:
    """A square icon button on *band* with its left edge at *x*."""
    box = icon_box(x, band)
    state = box_button(
        item_id, box, enabled=enabled, inert=inert, pointer=pointer, tooltip=tooltip
    )
    paint_box(
        box,
        glyph,
        color=color,
        hovered=state.hovered,
        fill=fill,
        fill_alpha=fill_alpha,
        edge=edge,
    )
    return state


def history_button(
    item_id: str,
    glyph: str,
    box: FRect,
    *,
    enabled: bool = True,
    tooltip: Tooltip = None,
) -> IconButtonState:
    """A Back or Forward button over *box*: a solid ``history_button_bg`` fill
    that turns ``highlight`` under the pointer or while held, the arrow in
    ``on_history_button`` on both. A disabled one (no page to go to) rests in the OFF
    framed tone with a muted arrow and keeps the arrow pointer. Size *box*
    with ``icon_button.history_button_width``."""
    state = box_button(item_id, box, enabled=enabled, tooltip=tooltip)
    if enabled:
        lit = state.hovered or state.held
        paint_wash(box, palette().highlight if lit else palette().history_button_bg, 1.0)
        colour = palette().on_history_button
    else:
        paint_button(imgui.get_window_draw_list(), box, ButtonTone.OFF, ButtonState.REST)
        colour = palette().off_control_muted
    x, y = ink_origin(box, glyph_ink(glyph))
    imgui.get_window_draw_list().add_text(imgui.ImVec2(x, y), _u32(colour), glyph)
    return state


def framed_icon_button(
    item_id: str,
    glyph: str,
    box: FRect,
    *,
    lit: bool = False,
    enabled: bool = True,
    tooltip: Tooltip = None,
) -> IconButtonState:
    """A framed, glossy icon button over *box*, like the timeline strip's grid
    button: primary blue while *lit*, and in the OFF tone, with the arrow
    pointer, while not *enabled*."""
    state = box_button(item_id, box, enabled=enabled, tooltip=tooltip)
    tone = ButtonTone.PRIMARY if lit else ButtonTone.PLAIN
    if not enabled:
        tone = ButtonTone.OFF
    look = ButtonState.REST
    if enabled and state.held:
        look = ButtonState.PRESSED
    elif state.hovered:
        look = ButtonState.HOVER
    draw = imgui.get_window_draw_list()
    paint_button(draw, box, tone, look)
    if enabled:
        paint_gloss(draw, box, look)
        colour = button_text_role(tone, look) or palette().value
    else:
        colour = palette().off_control_muted
    x, y = ink_origin(box, glyph_ink(glyph))
    draw.add_text(imgui.ImVec2(x, y), _u32(colour), glyph)
    return state


def tab_button(item_id: str, label: str, box: FRect, *, active: bool) -> IconButtonState:
    """A page tab over *box*, sized by ``icon_button.tab_box``.

    The active tab is the open page: the selection's blue at the focused
    row's strength with a ``row_selected_bar`` underline and its label in
    ``value``, and a press on it does nothing, so it keeps the arrow pointer.
    Any other tab is a flat ``tab_bg`` fill (no gradient, so it does not read
    as a button) outlined in ``tab_edge``, its label in ``on_tab``: the history
    buttons' hue, so the row catches the eye. Under the pointer it
    takes the violet hover wash and its label turns ``subheading``. Every tab
    rounds its top corners (``icon_button.tab_corner_px``) and keeps its
    bottom square, so the row reads as tabs.
    """
    state = box_button(item_id, box, inert=active)
    draw = imgui.get_window_draw_list()
    corner = tab_corner_px()
    if active:
        paint_wash(
            box,
            palette().row_select_tint,
            palette().row_focused_alpha[0],
            top_rounding=corner,
        )
        x, y, w, h = box
        rule = tab_rule_px()
        paint_wash((x, y + h - rule, w, rule), palette().row_selected_bar, 1.0)
        colour = palette().value
    else:
        paint_wash(box, palette().tab_bg, 1.0, top_rounding=corner)
        if state.hovered:
            paint_hover(box, top_rounding=corner)
            colour = palette().subheading
        else:
            paint_edge(box, palette().tab_edge, top_rounding=corner)
            colour = palette().on_tab
    x = glyph_x(box, imgui.calc_text_size(label).x)
    draw.add_text(imgui.ImVec2(x, text_top(box)), _u32(colour), label)
    return IconButtonState(
        pressed=state.pressed and not active,
        hovered=state.hovered,
        held=state.held,
        activated=state.activated,
        released=state.released,
    )
