"""The inspector's title block: the breadcrumb with its accent swipe and the page history buttons at its right end, then an icon line with an optional page command button on the left and page toggles on the right."""

from __future__ import annotations

import math
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from imgui_bundle import imgui

from cleave.viz.config_pages import config_page_title, is_config_page
from cleave.viz.button_paint import ButtonState, ButtonTone, paint_button
from cleave.viz.icon_button import Band, FRect, icon_box, icon_columns, icon_gap, ink_origin
from cleave.viz.imgui_icon_button import box_button, glyph_ink, icon_button, paint_wash
from cleave.viz.imgui_theme import row_band, row_band_side
from cleave.viz.navigator import (
    ancestor_ids,
    build_navigator,
    preset_preview_tooltip,
    NavNode,
    PageStatus,
    PageToggle,
    TOGGLE_ENABLED,
    TOGGLE_HOLD,
    TOGGLE_LAYOUT_MODE,
    TOGGLE_NOTICE,
    TOGGLE_WARN,
    TOGGLE_PREVIEW,
    TOGGLE_SOLO,
    timeline_row_slot_of,
    timeline_row_title,
)
from cleave.viz.panel_notification import (
    TITLE_ATTENTION_SWIPE_IN_SEC,
    attention_scroll_offset,
    attention_scroll_sec,
    notification_attention,
)
from cleave.viz.progress_bar import accent_at
from cleave.viz.shell_navigator import (
    navigator_toggle_color,
    navigator_toggle_fill,
    navigator_toggle_glyph,
)
from cleave.viz.shell_widgets import draw_button, packed_color, PANEL_BORDER_PX, swipe_fill
from cleave.viz.theme import palette

if TYPE_CHECKING:
    from cleave.viz.session import TuningSession

TITLE_BACK = "back"
TITLE_FORWARD = "forward"

# Width of a page history button on the title bar, in icon boxes.
HISTORY_BUTTON_BOXES = 1.5


def inspector_title(nodes: Sequence[NavNode], selected_id: str) -> str:
    """Breadcrumb title for *selected_id*."""
    if is_config_page(selected_id):
        return config_page_title(selected_id)
    node = next((item for item in nodes if item.id == selected_id), None)
    if node is None:
        return selected_id
    by_id = {item.id: item for item in nodes}
    labels = [node.label]
    parent = by_id.get(node.parent_id)
    while parent is not None:
        labels.insert(0, parent.label)
        parent = by_id.get(parent.parent_id)
    return " > ".join(labels)


def page_title(session: TuningSession, expanded: Collection[str], page_id: str) -> str:
    """Breadcrumb for any inspector page, opening its ancestors to name them."""
    slot = timeline_row_slot_of(page_id)
    if slot is not None:
        return timeline_row_title(session, slot)
    nodes = build_navigator(session, set(expanded) | ancestor_ids(page_id))
    return inspector_title(nodes, page_id)


def page_history_tooltip(
    target_title: str | None, *, forward: bool
) -> str:
    """Tooltip for the inspector's Back or Forward arrow."""
    if target_title is None:
        return "No later page" if forward else "No earlier page"
    if forward:
        return f"Forward to {target_title} (Alt+Right)"
    return f"Back to {target_title} (Alt+Left)"


def inspector_title_icon_xs(
    avail: float, slot_count: int, side: float, gap: float
) -> tuple[float, ...]:
    """The x of each icon box on the icon line: flush right, in order, *gap* apart."""
    cluster_w = slot_count * side + max(0, slot_count - 1) * gap
    return icon_columns(max(avail, cluster_w), slot_count, side, gap)


def inspector_title_history_xs(
    right_x: float, count: int, side: float, gap: float
) -> tuple[float, ...]:
    """The x of each page history button on the title bar, flush right at
    *right_x*. Each is ``HISTORY_BUTTON_BOXES`` icon boxes of *side* wide,
    and together they span as many icon boxes *gap* apart, so their outer
    edges line up with the icon line's boxes below."""
    if count <= 0:
        return ()
    width = history_button_width(side)
    boxes = round(count * HISTORY_BUTTON_BOXES)
    span = boxes * side + max(0, boxes - 1) * gap
    between = (span - count * width) / (count - 1) if count > 1 else 0.0
    return icon_columns(right_x, count, width, between)


def history_button_width(side: float) -> float:
    """Width of a page history button for icon boxes *side* wide."""
    return float(round(side * HISTORY_BUTTON_BOXES))


def inspector_title_line_gap(rule_y: float) -> float:
    """Gap between the title bar and the icon line: the margin a title block
    with no gap would leave above the bar and below the icon line, between
    the panel's top border and the divider rule on pixel row *rule_y*.

    Call inside the inspector window. Reserve it on top of
    ``inspector_title_height`` and move the rule down by it, so all three
    gaps match.
    """
    free_y = imgui.get_window_pos().y + PANEL_BORDER_PX
    return float(max(0, math.floor((rule_y - free_y - 2.0 * row_band_side()) * 0.5)))


def inspector_title_height() -> float:
    """Layout height the title block reserves: one text line plus a row band.

    With the item spacing after it, that leaves room for the icon line and
    the title line, one row band each.
    """
    return imgui.get_text_line_height() + row_band_side()


@dataclass(frozen=True)
class TitleButton:
    """An icon button on the inspector title's icon line."""

    id: str
    glyph: str
    enabled: bool
    tooltip: Callable[[], str]
    # None draws the glyph in value, or disabled while not enabled.
    color: tuple[int, int, int] | None = None
    fill: tuple[int, int, int] | None = None
    fill_alpha: float = 1.0
    # Refuses a press for a reason other than being disabled; draws as usual.
    inert: bool = False


@dataclass(frozen=True)
class TitleCommand:
    """A labelled button on the left of the inspector title's icon line."""

    id: str
    label: str
    enabled: bool
    text_role: tuple[int, int, int]
    # Rests in the darker OFF tone (locked, switched-off page, or not enabled).
    off: bool = False


def page_toggle_tooltip(item: PageToggle, status: PageStatus) -> str:
    """Hover text for a page's warning or notice, held-switching, on/off, solo, preview, layout mode, or lock button on the title's icon line."""
    toggle = item.toggle
    name = item.owner_label
    if toggle.id in (TOGGLE_WARN, TOGGLE_NOTICE):
        return toggle.detail
    if toggle.blocked:
        return f"Locked: unlock {status.locked_by or name} to change"
    if toggle.inert:
        return "Timeline controls layer visibility"
    if toggle.id == TOGGLE_HOLD:
        return preset_preview_tooltip(name)
    if toggle.id == TOGGLE_ENABLED:
        if not toggle.active:
            return f"{name} is off: these settings have no effect. Click to turn on"
        if status.off_by is not None and status.off_by != name:
            return (
                f"{name} is on, but these settings have no effect until "
                f"{status.off_by} is turned on. Click to turn {name} off"
            )
        return f"{name} is on: click to turn off"
    if toggle.id == TOGGLE_SOLO:
        if toggle.active:
            return f"{name} is soloed: click to end solo"
        return f"Click to solo {name}"
    if toggle.id == TOGGLE_LAYOUT_MODE:
        return "Switch to stack" if toggle.active else "Switch to split"
    if toggle.id == TOGGLE_PREVIEW:
        if toggle.active:
            return "Previewing cards: click to end preview"
        return "Click to preview cards"
    if toggle.active:
        return f"{name} is locked: click to unlock"
    return f"{name} is unlocked: click to lock"


def page_toggle_buttons(
    toggles: Sequence[PageToggle], status: PageStatus
) -> tuple[TitleButton, ...]:
    """The page's warning, held-switching, on/off, solo or preview, and lock icons as title buttons, drawn like the
    navigator's. Each button's id is its toggle id.

    An on switch under a parent that is off draws its fill at half strength.
    """
    buttons: list[TitleButton] = []
    for item in toggles:
        toggle = item.toggle
        shadowed = (
            toggle.id == TOGGLE_ENABLED
            and toggle.active
            and status.off_by is not None
            and status.off_by != item.owner_label
        )
        buttons.append(
            TitleButton(
                toggle.id,
                navigator_toggle_glyph(toggle),
                not toggle.blocked,
                lambda item=item: page_toggle_tooltip(item, status),
                color=navigator_toggle_color(toggle),
                fill=navigator_toggle_fill(toggle),
                fill_alpha=0.5 if toggle.blocked or shadowed else 1.0,
                inert=toggle.inert,
            )
        )
    return tuple(buttons)


def draw_inspector_title(
    title: str,
    elapsed_sec: float,
    rule_y: float,
    buttons: Sequence[TitleButton] = (),
    history: Sequence[TitleButton] = (),
    command: TitleCommand | None = None,
    line_gap: float = 0.0,
    button_rects: dict[str, FRect] | None = None,
    headings: Sequence[tuple[float, str]] = (),
) -> str | None:
    """Inspector page title on two lines: the title with the toast's accent
    swipe behind it, then an icon line.

    *history* (Back, Forward) sit flush right on the title line as solid
    amber buttons wider than an icon box; the accent bar and the title stop short
    of them by the gap above the bar. *buttons* sit flush right on the icon
    line; *command*, if any, sits at its left, a framed button one row band
    tall. *headings* are column
    labels on the icon line, each at an x offset from the rows' left edge. *line_gap*
    (``inspector_title_line_gap``) separates the bar from the icon line. Each line is one padded row
    tall; together they centre between the panel's top border and the
    divider rule on pixel row *rule_y*. The title line starts and ends inset
    from the panel edge by the gap above the bar, and the icons end where
    it does. A title wider than its room waits, scrolls to its last words,
    pauses, then snaps back to its start, cut at its right edge. The bar
    stays once it has swiped in. Returns the id of a pressed, enabled button
    or command. *button_rects*, when given, receives each button's screen
    box by id, for a right-click after the frame.
    """
    start = imgui.get_cursor_screen_pos()
    avail = max(0.0, imgui.get_content_region_avail().x)
    line_h = imgui.get_text_line_height()
    space_w = imgui.calc_text_size(" ").x
    side = row_band_side()
    imgui.dummy(imgui.ImVec2(avail, inspector_title_height() + line_gap))
    win_pos = imgui.get_window_pos()
    win_size = imgui.get_window_size()
    # Each line is a row's highlight band, so the icons match the rows'.
    # An odd spare pixel goes below them.
    free_y = win_pos.y + PANEL_BORDER_PX
    block_top = free_y + max(
        0.0, math.floor((rule_y - free_y - 2.0 * side - line_gap) * 0.5)
    )
    text_y = block_top + (side - line_h) * 0.5
    bar_y0, bar_y1 = row_band(text_y)
    icon_band = row_band(text_y + side + line_gap)
    # The blank gap above the bar, inside the panel border, repeats at both
    # ends of the title line, and the icons end where the title line does.
    inset = bar_y0 - win_pos.y
    bar_x0 = win_pos.x + inset
    line_x1 = max(start.x, win_pos.x + win_size.x - inset)
    reach = line_x1 - start.x
    slot_xs = inspector_title_icon_xs(reach, len(buttons), side, icon_gap())
    # The history buttons end the title line; the bar stops the same gap
    # short of them.
    history_xs = inspector_title_history_xs(line_x1, len(history), side, icon_gap())
    bar_x1 = max(start.x, history_xs[0] - inset) if history_xs else line_x1
    # The title stops half a space short of the bar's end.
    title_room = max(0.0, bar_x1 - start.x - space_w * 0.5)
    title_w = imgui.calc_text_size(title).x
    overflow = title_w - title_room
    scroll_sec = attention_scroll_sec(overflow, space_w)
    # The bar swipes in and stays. An infinite elapsed (highlight off) draws no bar.
    attention = notification_attention(
        elapsed_sec, hold_sec=math.inf, swipe_in_sec=TITLE_ATTENTION_SWIPE_IN_SEC
    )
    # The bar, title, and icons run into the window padding, past the
    # window's own clip rect, so only the window's edge clips them (and
    # bounds the icons' hover).
    imgui.push_clip_rect(
        imgui.ImVec2(win_pos.x, win_pos.y),
        imgui.ImVec2(win_pos.x + win_size.x, win_pos.y + win_size.y),
        False,
    )
    try:
        draw = imgui.get_window_draw_list()
        fill = swipe_fill(
            bar_x1 - bar_x0, attention.fill_progress, from_left=attention.fill_from_left
        )
        if fill is not None:
            fill_x, fill_w = fill
            # The accent gradient spans the whole bar, so the swipe reveals
            # it rather than stretching it.
            span_w = max(1.0, bar_x1 - bar_x0)
            left = packed_color(accent_at(fill_x / span_w))
            right = packed_color(accent_at((fill_x + fill_w) / span_w))
            draw.add_rect_filled_multi_color(
                imgui.ImVec2(bar_x0 + fill_x, bar_y0),
                imgui.ImVec2(bar_x0 + fill_x + fill_w, bar_y1),
                left,
                right,
                right,
                left,
            )
        offset = attention_scroll_offset(
            elapsed_sec,
            overflow,
            scroll_sec,
            swipe_in_sec=TITLE_ATTENTION_SWIPE_IN_SEC,
        )
        draw.push_clip_rect(
            imgui.ImVec2(start.x, bar_y0),
            imgui.ImVec2(start.x + title_room, bar_y1),
            True,
        )
        title_xy = imgui.ImVec2(start.x - offset, text_y)
        try:
            draw.add_text(title_xy, packed_color(palette().value), title)
            if fill is not None:
                # The part of the title over the swipe is in on_accent.
                fill_x, fill_w = fill
                draw.push_clip_rect(
                    imgui.ImVec2(bar_x0 + fill_x, bar_y0),
                    imgui.ImVec2(bar_x0 + fill_x + fill_w, bar_y1),
                    True,
                )
                try:
                    draw.add_text(title_xy, packed_color(palette().on_accent), title)
                finally:
                    draw.pop_clip_rect()
        finally:
            draw.pop_clip_rect()
        heading_colour = packed_color(palette().label)
        heading_y = text_y + side + line_gap
        for heading_x, heading in headings:
            draw.add_text(imgui.ImVec2(start.x + heading_x, heading_y), heading_colour, heading)
        pressed = _draw_title_buttons(buttons, start, slot_xs, icon_band, button_rects)
        history_pressed = _draw_history_buttons(
            history, history_xs, history_button_width(side), (bar_y0, bar_y1), button_rects
        )
        if history_pressed is not None:
            pressed = history_pressed
        if command is not None and _draw_title_command(command, bar_x0, icon_band):
            pressed = command.id
        return pressed
    finally:
        imgui.pop_clip_rect()


def _draw_title_buttons(
    buttons: Sequence[TitleButton],
    start: imgui.ImVec2,
    slot_xs: Sequence[float],
    band: tuple[float, float],
    rects: dict[str, FRect] | None = None,
) -> str | None:
    """Icon buttons on the title's icon line, like navigator toggles. A disabled
    button has no hover fill and keeps the arrow pointer."""
    pressed_id: str | None = None
    for button, slot_x in zip(buttons, slot_xs):
        if rects is not None:
            rects[button.id] = icon_box(start.x + slot_x, band)
        pressed = icon_button(
            f"##inspector-title-{button.id}",
            button.glyph,
            start.x + slot_x,
            band,
            color=button.color or (palette().value if button.enabled else palette().disabled),
            fill=button.fill,
            fill_alpha=button.fill_alpha,
            enabled=button.enabled,
            inert=button.inert,
            tooltip=button.tooltip,
        ).pressed
        if pressed and button.enabled and not button.inert:
            pressed_id = button.id
    return pressed_id


def _draw_history_buttons(
    buttons: Sequence[TitleButton],
    xs: Sequence[float],
    width: float,
    band: Band,
    rects: dict[str, FRect] | None = None,
) -> str | None:
    """Back and Forward on the title bar: solid buttons in the notice
    amber that turn highlight yellow under the pointer, the arrow in the notice
    ink on both. One with no page to go to rests in the OFF framed tone, its
    arrow muted, and keeps the arrow pointer."""
    draw = imgui.get_window_draw_list()
    pressed_id: str | None = None
    for button, x in zip(buttons, xs):
        box = (float(round(x)), band[0], width, band[1] - band[0])
        if rects is not None:
            rects[button.id] = box
        state = box_button(
            f"##inspector-title-{button.id}",
            box,
            enabled=button.enabled,
            tooltip=button.tooltip,
        )
        if button.enabled:
            lit = state.hovered or state.held
            paint_wash(box, palette().highlight if lit else palette().notice_bg, 1.0)
            colour = palette().on_notice
        else:
            paint_button(draw, box, ButtonTone.OFF, ButtonState.REST)
            colour = palette().off_control_muted
        glyph_x, glyph_y = ink_origin(box, glyph_ink(button.glyph))
        draw.add_text(imgui.ImVec2(glyph_x, glyph_y), packed_color(colour), button.glyph)
        if state.pressed and button.enabled:
            pressed_id = button.id
    return pressed_id


def _draw_title_command(
    command: TitleCommand, left_x: float, band: tuple[float, float]
) -> bool:
    """The command button at *left_x*, the title bar's left end, filling the icon line's row band.
    Returns whether it was clicked while enabled. The cursor is put back after."""
    cursor = imgui.get_cursor_screen_pos()
    band_top, band_bottom = band
    pad_y = max(0.0, (band_bottom - band_top - imgui.get_text_line_height()) * 0.5)
    imgui.set_cursor_screen_pos(imgui.ImVec2(left_x, band_top))
    imgui.push_style_var(
        imgui.StyleVar_.frame_padding,
        imgui.ImVec2(imgui.get_style().frame_padding.x, pad_y),
    )
    try:
        clicked = draw_button(
            f"{command.label}##inspector-title-cmd-{command.id}",
            text_role=command.text_role,
            enabled=command.enabled,
            off=command.off,
        )
    finally:
        imgui.pop_style_var()
        imgui.set_cursor_screen_pos(cursor)
    return clicked and command.enabled
