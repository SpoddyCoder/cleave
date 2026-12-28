"""The inspector's title block: the breadcrumb with its accent swipe and the page history buttons at its right end, then, on a page with any, an icon line with the page tabs on the left and page toggles on the right, and under it a text page's tabs, on as many lines as they take."""

from __future__ import annotations

import math
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from imgui_bundle import imgui

from cleave.viz.config_pages import (
    config_page_title,
    first_config_page_id,
    is_config_page,
)
from cleave.viz.icon_button import (
    Band,
    FRect,
    HISTORY_BUTTON_BOXES,
    history_button_width,
    icon_box,
    icon_columns,
    icon_gap,
    tab_box,
)
from cleave.viz.imgui_icon_button import (
    box_button,
    history_button,
    icon_button,
    tab_button,
)
from cleave.viz.imgui_theme import heading_font, row_band, row_band_side
from cleave.viz.navigator import (
    ancestor_ids,
    build_navigator,
    preset_preview_tooltip,
    layer_node_id,
    owned_toggle_tooltip,
    add_text_layer_toggle,
    parent_id_of,
    NavNode,
    PageStatus,
    PageTab,
    PageToggle,
    TOGGLE_ENABLED,
    TOGGLE_HOLD,
    TOGGLE_LAYOUT_MODE,
    TOGGLE_NOTICE,
    TOGGLE_PLACED,
    TOGGLE_WARN,
    TOGGLE_PREVIEW,
    TOGGLE_SOLO,
    timeline_row_slot_of,
    timeline_row_title,
)
from cleave.viz.panel_notification import (
    TITLE_ATTENTION_SWIPE_IN_SEC,
    TITLE_SCROLL_END_PAUSE_SEC,
    attention_scroll_offset,
    attention_scroll_sec,
    notification_attention,
)
from cleave.viz.progress_bar import accent_at
from cleave.viz.row_paint import paint_look, row_look, RowState
from cleave.viz.shell_navigator import (
    navigator_toggle_color,
    navigator_toggle_edge,
    navigator_toggle_fill,
    navigator_toggle_glyph,
)
from cleave.viz.shell_widgets import (
    ImguiTextSizer,
    packed_color,
    PANEL_BORDER_PX,
    swipe_fill,
)
from cleave.viz.text_fit import fit_text_to_width
from cleave.viz.theme import palette
from cleave.viz.title_bar import title_block_growth, title_block_height

if TYPE_CHECKING:
    from cleave.viz.session import TuningSession

_SUBTABS = "##inspector-subtabs"
# Most of the panel's height the tabs under the icon line take before they scroll.
_SUBTABS_MAX_FRACTION = 0.4
ADD_TEXT_LAYER_COMMAND = "overlay.add_text_layer"
TITLE_BACK = "back"
TITLE_FORWARD = "forward"
BREADCRUMB_SEPARATOR = " > "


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
    return BREADCRUMB_SEPARATOR.join(labels)


def title_crumb_targets(page_id: str, title: str) -> tuple[str, ...]:
    """The page each breadcrumb of *title* opens, by position; the last is
    the open page itself.

    A Settings, Project, or Presets page's first breadcrumb is a menu, not a
    page, so it opens the menu's first page. A clip page's middle breadcrumb,
    which a selection across layers leaves out, opens the layer.
    """
    if is_config_page(page_id):
        return first_config_page_id(page_id), page_id
    slot = timeline_row_slot_of(page_id)
    if slot is not None:
        if title.count(BREADCRUMB_SEPARATOR) < 2:
            return "timeline", page_id
        return "timeline", layer_node_id(slot), page_id
    targets = [page_id]
    parent = parent_id_of(page_id)
    while parent is not None:
        targets.insert(0, parent)
        parent = parent_id_of(parent)
    return tuple(targets)


def title_crumb_box(
    text_x: float, text_w: float, space_w: float, clip: tuple[float, float], band: Band
) -> FRect | None:
    """Hover and press box for a breadcrumb drawn at *text_x*, *text_w* wide:
    the text with half a space either side, cut to the title's visible
    *clip* span. None while the title has scrolled it out of view."""
    x0 = max(clip[0], text_x - space_w * 0.5)
    x1 = min(clip[1], text_x + text_w + space_w * 0.5)
    if x1 - x0 < 1.0:
        return None
    return x0, band[0], x1 - x0, band[1] - band[0]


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


def title_buttons_beside_tabs(
    buttons: Sequence[TitleButton], tabs_w: float, avail: float, side: float, gap: float
) -> tuple[TitleButton, ...]:
    """*buttons*, without the placed icon when it would run into tabs *tabs_w*
    wide: the Placement tab beside it already leads to the same page."""
    kept = tuple(buttons)
    if not tabs_w or not any(button.id == TOGGLE_PLACED for button in kept):
        return kept
    if inspector_title_icon_xs(avail, len(kept), side, gap)[0] >= tabs_w + gap:
        return kept
    return tuple(button for button in kept if button.id != TOGGLE_PLACED)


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
    edge: tuple[int, int, int] | None = None
    # Refuses a press for a reason other than being disabled; draws as usual.
    inert: bool = False


def page_toggle_tooltip(item: PageToggle, status: PageStatus) -> str:
    """Hover text for a page's warning or notice, held-switching, placed layer, on/off, solo, preview, layout mode, or lock button on the title's icon line."""
    toggle = item.toggle
    name = item.owner_label
    if toggle.id in (TOGGLE_WARN, TOGGLE_NOTICE, TOGGLE_PLACED):
        return toggle.detail
    if toggle.blocked:
        return f"Locked: unlock {status.locked_by or name} to change"
    if toggle.owner is not None:
        return owned_toggle_tooltip(toggle)
    if toggle.inert:
        return toggle.detail or "Timeline controls layer visibility"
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
        if toggle.detail:
            return f"{toggle.detail}. Click to turn {name} off"
        return f"{name} is on: click to turn off"
    if toggle.id == TOGGLE_SOLO:
        if toggle.active:
            return f"{name} is soloed: click to end solo"
        return f"Click to solo {name}"
    if toggle.id == TOGGLE_LAYOUT_MODE:
        return "Switch to stack" if toggle.active else "Switch to split"
    if toggle.id == TOGGLE_PREVIEW:
        if toggle.active:
            return "Previewing cards and text: click to end preview"
        return "Click to preview cards and text"
    if toggle.active:
        return f"{name} is locked: click to unlock"
    return f"{name} is unlocked: click to lock"


def page_toggle_buttons(
    toggles: Sequence[PageToggle], status: PageStatus
) -> tuple[TitleButton, ...]:
    """The page's information, on/off, solo or preview, and lock icons as title buttons, drawn like the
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
                edge=navigator_toggle_edge(toggle),
                fill_alpha=0.5 if toggle.blocked or shadowed else 1.0,
                inert=toggle.inert,
            )
        )
    return tuple(buttons)


def add_text_layer_button(*, locked: bool) -> TitleButton:
    """The + after the text layers' tabs, as on their navigator row."""
    toggle = add_text_layer_toggle(locked=locked)
    return TitleButton(
        ADD_TEXT_LAYER_COMMAND,
        navigator_toggle_glyph(toggle),
        not locked,
        lambda: toggle.detail,
        color=navigator_toggle_color(toggle),
        fill=navigator_toggle_fill(toggle),
        edge=navigator_toggle_edge(toggle),
    )


def inspector_title_bar_progress(elapsed_sec: float) -> float:
    """How much of the title bar is filled, *elapsed_sec* after the page opened.

    The bar swipes in and stays. An infinite *elapsed_sec* (highlight new page
    off) is a bar already in, with no swipe.
    """
    if math.isinf(elapsed_sec):
        return 1.0
    return notification_attention(
        elapsed_sec, hold_sec=math.inf, swipe_in_sec=TITLE_ATTENTION_SWIPE_IN_SEC
    ).fill_progress


def has_icon_line(
    buttons: Sequence[TitleButton], tabs: Sequence[PageTab], subtitle: str | None
) -> bool:
    """Whether a page has anything for the title's icon line. Settings,
    Project, Presets, and preset curation pages have nothing."""
    return bool(buttons or tabs or subtitle)


def draw_inspector_title(
    title: str,
    elapsed_sec: float,
    rule_y: float,
    buttons: Sequence[TitleButton] = (),
    history: Sequence[TitleButton] = (),
    tabs: Sequence[PageTab] = (),
    line_gap: float = 0.0,
    button_rects: dict[str, FRect] | None = None,
    subtitle: str | None = None,
    crumb_targets: Sequence[str] = (),
) -> str | None:
    """Inspector page title on two lines: the title with the toast's accent
    swipe behind it, then an icon line, which a page with no *buttons*,
    *tabs*, or *subtitle* leaves out (``has_icon_line``).

    *history* (Back, Forward) sit flush right on the title line as solid
    amber buttons wider than an icon box; the accent bar and the title stop short
    of them by an icon gap, level with the icon below. *buttons* sit flush right on the icon
    line; *tabs* sit at its left, in order, an icon gap apart.
    *subtitle*, if any, starts the icon line in the value colour. Each
    breadcrumb opens its page in *crumb_targets* (``title_crumb_targets``), as
    a link: it takes the hand pointer and, under it, the lit row's solid
    fill with its text in ``on_hover``, and a press returns its page id. The
    separators are inert. *line_gap*
    (``title_bar_gap``) separates the bar from the icon line. Each line is one padded row
    tall; together they centre between the panel's top border and the
    divider rule on pixel row *rule_y*. The title line starts and ends inset
    from the panel edge by the gap above the bar, and the icons end where
    it does. A title wider than its room waits, then scrolls to its last words,
    cut at its left edge, so the page's own name shows, holds there
    ``TITLE_SCROLL_END_PAUSE_SEC``, and snaps back to its start, so its first
    breadcrumb is in reach. The bar stays once it has swiped in. With the
    highlight off (*elapsed_sec* infinite) the bar is already in and the
    title shows its start, unmoving. Returns the id of a pressed, enabled button,
    or the page id of a pressed tab. *button_rects*, when given, receives each button's screen
    box by id, for a right-click after the frame.
    """
    start = imgui.get_cursor_screen_pos()
    avail = max(0.0, imgui.get_content_region_avail().x)
    line_h = imgui.get_text_line_height()
    space_w = imgui.calc_text_size(" ").x
    side = row_band_side()
    icon_line = has_icon_line(buttons, tabs, subtitle)
    growth = title_block_growth(line_gap, icon_line=icon_line)
    imgui.dummy(imgui.ImVec2(avail, title_block_height() + growth))
    win_pos = imgui.get_window_pos()
    win_size = imgui.get_window_size()
    # Each line is a row's highlight band, so the icons match the rows'.
    # An odd spare pixel goes below them.
    free_y = win_pos.y + PANEL_BORDER_PX
    lines_h = 2.0 * side + line_gap if icon_line else side
    block_top = free_y + max(0.0, math.floor((rule_y - free_y - lines_h) * 0.5))
    text_y = block_top + (side - line_h) * 0.5
    bar_y0, bar_y1 = row_band(text_y)
    icon_band = row_band(text_y + side + line_gap)
    # The blank gap above the bar, inside the panel border, repeats at both
    # ends of the title line, and the icons end where the title line does.
    inset = bar_y0 - win_pos.y
    bar_x0 = win_pos.x + inset
    line_x1 = max(start.x, win_pos.x + win_size.x - inset)
    reach = line_x1 - start.x
    narrowest_tabs_w = tabs_width(
        [tab.label if tab.compact is None else tab.compact for tab in tabs],
        lambda text: imgui.calc_text_size(text).x,
        space_w,
        icon_gap(),
    )
    buttons = title_buttons_beside_tabs(
        buttons, bar_x0 + narrowest_tabs_w - start.x, reach, side, icon_gap()
    ) if tabs else buttons
    slot_xs = inspector_title_icon_xs(reach, len(buttons), side, icon_gap())
    # The history buttons end the title line; the bar stops an icon gap
    # short of them, so it ends level with the icon box below.
    history_xs = inspector_title_history_xs(line_x1, len(history), side, icon_gap())
    bar_x1 = max(start.x, history_xs[0] - icon_gap()) if history_xs else line_x1
    # The title stops half a space short of the bar's end.
    title_room = max(0.0, bar_x1 - start.x - space_w * 0.5)
    title_w = imgui.calc_text_size(title).x
    overflow = title_w - title_room
    scroll_sec = attention_scroll_sec(overflow, space_w)
    progress = inspector_title_bar_progress(elapsed_sec)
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
        fill = swipe_fill(bar_x1 - bar_x0, progress, from_left=True)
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
            end_pause_sec=TITLE_SCROLL_END_PAUSE_SEC,
        )
        crumb_pressed, crumb_hover = _draw_crumb_links(
            title,
            crumb_targets,
            start.x - offset,
            space_w,
            (bar_x0, start.x + title_room),
            (bar_y0, bar_y1),
        )
        draw.push_clip_rect(
            imgui.ImVec2(start.x, bar_y0),
            imgui.ImVec2(start.x + title_room, bar_y1),
            True,
        )
        with heading_font():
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
                if crumb_hover is not None:
                    # The hovered crumb sits on the lit fill, so it takes on_hover.
                    x, y, w, h = crumb_hover
                    draw.push_clip_rect(imgui.ImVec2(x, y), imgui.ImVec2(x + w, y + h), True)
                    try:
                        draw.add_text(title_xy, packed_color(palette().on_hover), title)
                    finally:
                        draw.pop_clip_rect()
            finally:
                draw.pop_clip_rect()
        heading_y = text_y + side + line_gap
        if subtitle:
            draw.add_text(
                imgui.ImVec2(start.x, heading_y), packed_color(palette().value), subtitle
            )
        pressed = _draw_title_buttons(buttons, start, slot_xs, icon_band, button_rects)
        history_pressed = _draw_history_buttons(
            history, history_xs, history_button_width(side), (bar_y0, bar_y1), button_rects
        )
        if history_pressed is not None:
            pressed = history_pressed
        if crumb_pressed is not None:
            pressed = crumb_pressed
        # The tabs end an icon gap short of the page buttons, or at the
        # line's end.
        tabs_x1 = start.x + slot_xs[0] - icon_gap() if slot_xs else line_x1
        tab_pressed = _draw_title_tabs(tabs, bar_x0, tabs_x1 - bar_x0, icon_band, space_w)
        if tab_pressed is not None:
            pressed = tab_pressed
        return pressed
    finally:
        imgui.pop_clip_rect()


def _draw_crumb_links(
    title: str,
    targets: Sequence[str],
    text_x: float,
    space_w: float,
    clip: tuple[float, float],
    band: Band,
) -> tuple[str | None, FRect | None]:
    """The title's breadcrumbs, as links: the hand pointer
    over each one's visible part, and under the pointer the lit row's solid
    button-hover fill (``RowState.LIT``, no bar). Returns the page id of a
    pressed one, and the hovered box, for its text in ``on_hover``."""
    crumbs = title.split(BREADCRUMB_SEPARATOR)
    pressed: str | None = None
    hovered: FRect | None = None
    for index, (crumb, target) in enumerate(zip(crumbs, targets)):
        lead = "".join(part + BREADCRUMB_SEPARATOR for part in crumbs[:index])
        crumb_x = text_x + imgui.calc_text_size(lead).x
        box = title_crumb_box(crumb_x, imgui.calc_text_size(crumb).x, space_w, clip, band)
        if box is None:
            continue
        state = box_button(f"##inspector-title-crumb-{index}", box)
        if state.pressed:
            pressed = target
        if state.hovered:
            paint_look(imgui.get_window_draw_list(), box, row_look(RowState.LIT, bar=False))
            hovered = box
    return pressed, hovered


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
            edge=button.edge,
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
    """Back and Forward on the title bar (``history_button``)."""
    pressed_id: str | None = None
    for button, x in zip(buttons, xs):
        box = (float(round(x)), band[0], width, band[1] - band[0])
        if rects is not None:
            rects[button.id] = box
        state = history_button(
            f"##inspector-title-{button.id}",
            button.glyph,
            box,
            enabled=button.enabled,
            tooltip=button.tooltip,
        )
        if state.pressed and button.enabled:
            pressed_id = button.id
    return pressed_id


def tabs_width(
    labels: Sequence[str], text_w: Callable[[str], float], space_w: float, gap: float
) -> float:
    """Width of a row of tabs; an empty label is a tab left out."""
    shown = [label for label in labels if label]
    return sum(text_w(label) + 2.0 * space_w for label in shown) + gap * max(
        0, len(shown) - 1
    )


def tab_labels(
    tabs: Sequence[PageTab],
    room: float,
    text_w: Callable[[str], float],
    space_w: float,
    gap: float,
) -> tuple[str, ...]:
    """Each tab's label: the full labels when they fit in *room*, otherwise
    every tab's compact label (its full one when it has none). An empty
    label is a tab to leave out."""
    labels = tuple(tab.label for tab in tabs)
    if all(tab.compact is None for tab in tabs):
        return labels
    if tabs_width(labels, text_w, space_w, gap) <= room:
        return labels
    return tuple(tab.label if tab.compact is None else tab.compact for tab in tabs)


def _draw_title_tabs(
    tabs: Sequence[PageTab], left_x: float, room: float, band: Band, space_w: float
) -> str | None:
    """The page tabs from *left_x*, the title bar's left end, on the icon
    line's row band, in compact labels when the full ones are wider than
    *room*. Returns the page id of a pressed tab."""
    pressed_id: str | None = None
    x = left_x
    labels = tab_labels(
        tabs, room, lambda text: imgui.calc_text_size(text).x, space_w, icon_gap()
    )
    for tab, label in zip(tabs, labels):
        if not label:
            continue
        box = tab_box(x, imgui.calc_text_size(label).x, space_w, band)
        item_id = f"##inspector-title-tab-{tab.page_id}"
        if tab_button(item_id, label, box, active=tab.active).pressed:
            pressed_id = tab.page_id
        x = box[0] + box[2] + icon_gap()
    return pressed_id


def wrap_tabs(
    widths: Sequence[float], room: float, gap: float
) -> tuple[tuple[float, ...], ...]:
    """Tabs *widths* wide, *gap* apart, on as many lines of *room* as they
    take: for each line, the x offset of each of its tabs, in order. A tab
    wider than *room* has a line to itself."""
    lines: list[list[float]] = []
    x = 0.0
    for width in widths:
        if not lines or x + width > room:
            lines.append([])
            x = 0.0
        lines[-1].append(x)
        x += width + gap
    return tuple(tuple(line) for line in lines)


def subtab_lines_shown(line_count: int, panel_h: float, stride: float) -> int:
    """How many of *line_count* lines of tabs, *stride* apart, show at once in
    a panel *panel_h* tall: all of them, up to a share of it that leaves the
    settings room, and never fewer than two."""
    most = max(2, math.floor(panel_h * _SUBTABS_MAX_FRACTION / stride))
    return min(line_count, most)


def draw_inspector_subtabs(
    tabs: Sequence[PageTab],
    line_gap: float,
    *,
    reveal: bool,
    button: TitleButton | None = None,
) -> str | None:
    """A second set of tabs under the icon line, wrapped onto as many lines as
    they take and lined up with the page tabs above them. *button* follows the
    last one. Neither takes no height.

    Call right after ``draw_inspector_title``, with its *line_gap*: the
    lines go between the icon line and the space above the divider, which
    moves down by their height. Past ``subtab_lines_shown`` they scroll.
    *reveal* scrolls to the open page's tab. Returns the page id of a pressed
    tab, or the id of a pressed *button*.
    """
    if not tabs and button is None:
        return None
    cursor = imgui.get_cursor_screen_pos()
    win_pos = imgui.get_window_pos()
    win_size = imgui.get_window_size()
    side = row_band_side()
    gap = icon_gap()
    stride = side + gap
    # The title block's own margins (``title_bar_gap``).
    inset = PANEL_BORDER_PX + line_gap
    icon_line_bottom = win_pos.y + PANEL_BORDER_PX + 2.0 * (side + line_gap)
    room = max(1.0, win_size.x - 2.0 * inset)
    space_w = imgui.calc_text_size(" ").x

    def layout(line_w: float) -> tuple[list[str], tuple[tuple[float, ...], ...]]:
        sizer = ImguiTextSizer()
        label_w = max(1, int(line_w - 2.0 * space_w))
        labels = [fit_text_to_width(sizer, tab.label, label_w) for tab in tabs]
        widths = [imgui.calc_text_size(label).x + 2.0 * space_w for label in labels]
        if button is not None:
            widths.append(side)
        return labels, wrap_tabs(widths, line_w, gap)

    labels, lines = layout(room)
    shown = subtab_lines_shown(len(lines), win_size.y, stride)
    if shown < len(lines):
        labels, lines = layout(room - imgui.get_style().scrollbar_size - gap)
        shown = subtab_lines_shown(len(lines), win_size.y, stride)
    imgui.set_cursor_screen_pos(
        imgui.ImVec2(win_pos.x + inset, icon_line_bottom + gap)
    )
    pressed_id: str | None = None
    imgui.begin_child(_SUBTABS, imgui.ImVec2(room, shown * stride - gap))
    try:
        origin = imgui.get_cursor_screen_pos()
        places = [(x, line) for line, xs in enumerate(lines) for x in xs]
        for tab, label, (x, line) in zip(tabs, labels, places):
            y = origin.y + line * stride
            box = tab_box(
                origin.x + x, imgui.calc_text_size(label).x, space_w, (y, y + side)
            )
            item_id = f"##inspector-subtab-{tab.page_id}"
            if tab_button(item_id, label, box, active=tab.active).pressed:
                pressed_id = tab.page_id
            if tab.active and reveal and shown < len(lines):
                imgui.set_scroll_from_pos_y(y + side * 0.5 - imgui.get_window_pos().y)
        if button is not None:
            x, line = places[-1]
            y = origin.y + line * stride
            pressed_id = (
                _draw_title_buttons(
                    (button,), imgui.ImVec2(origin.x + x, y), (0.0,), (y, y + side)
                )
                or pressed_id
            )
        imgui.set_cursor_screen_pos(origin)
        imgui.dummy(imgui.ImVec2(1.0, len(lines) * stride - gap))
    finally:
        imgui.end_child()
    imgui.set_cursor_screen_pos(imgui.ImVec2(cursor.x, cursor.y + shown * stride))
    return pressed_id
