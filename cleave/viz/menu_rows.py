"""Menu rows shared by the menu-bar dropdown and context menus.

Both draw the same row: a check column (a tick, or a problem or notice
sign), the label, and a right-aligned shortcut, with the lit row look on the keyboard row and the disabled
colour on rows that cannot run. Callers resolve their own items into
``MenuRowView`` first.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass

from imgui_bundle import imgui

from cleave.viz.context_menu import (
    ContextMenuItem,
    ContextMenuState,
    ContextSubmenu,
    MenuIcon,
)
from cleave.viz.icon_button import icon_box
from cleave.viz.imgui_icon_button import paint_box
from cleave.viz.imgui_theme import floating_surface, padded_row_spacing_y, padded_rows, rgba
from cleave.viz.material_icons import PROBLEM_GLYPH
from cleave.viz.row_paint import RowState, row_band
from cleave.viz.tooltips import show_tooltip
from cleave.viz.theme import palette, ui_chrome_px

Rect = tuple[int, int, int, int]

CHECK_MARK = "✓"
# The ImGui atlas carries this for the navigator twisty.
SUBMENU_MARK = "▸"
# Extra space above and below a separator, so its groups read as sections.
_SEPARATOR_PAD_PX = 3.0


def _highlight_overhang_y(spacing_y: float) -> tuple[float, float]:
    """How far a selectable's highlight reaches above and below its text box.

    Dear ImGui gives the top trunc(spacing / 2) and the bottom the rest.
    """
    above = float(math.trunc(spacing_y * 0.5))
    return above, spacing_y - above


def _row_pad_extra_y() -> tuple[float, float]:
    """Pixels the padded row spacing adds to a highlight, above and below."""
    base_above, base_below = _highlight_overhang_y(imgui.get_style().item_spacing.y)
    above, below = _highlight_overhang_y(padded_row_spacing_y())
    return above - base_above, below - base_below


def menu_popup_edge_gap() -> float:
    """Gap between a popup's edge and its first or last row highlight.

    The last highlight reaches past its text box by its unpadded overhang
    below, so the popup keeps that much of its window padding under it.
    """
    _above, below = _highlight_overhang_y(imgui.get_style().item_spacing.y)
    return float(imgui.get_style().window_padding.y) - below


def _menu_popup_top_shift() -> int:
    """Whole pixels to move the first row, so the top gap matches the bottom."""
    above, _below = _highlight_overhang_y(padded_row_spacing_y())
    return round(
        menu_popup_edge_gap() - float(imgui.get_style().window_padding.y) + above
    )


POPUP_FLAGS = (
    int(imgui.WindowFlags_.no_title_bar)
    | int(imgui.WindowFlags_.no_resize)
    | int(imgui.WindowFlags_.no_move)
    | int(imgui.WindowFlags_.no_scrollbar)
    | int(imgui.WindowFlags_.always_auto_resize)
    | int(imgui.WindowFlags_.no_saved_settings)
    | int(imgui.WindowFlags_.no_focus_on_appearing)
    | int(imgui.WindowFlags_.no_nav)
)

_CONTEXT_WINDOW = "##cleave-context-menu"
_SUBMENU_WINDOW = "##cleave-context-submenu"


@dataclass(frozen=True)
class MenuRowView:
    """One drawn row. ``color`` is the label colour when not highlighted
    (the palette's value colour when None). ``hint`` is a menu-bar row's
    tooltip."""

    id: str
    label: str
    enabled: bool = True
    checked: bool = False
    shortcut: str | None = None
    color: tuple[int, int, int] | None = None
    submenu: bool = False
    icon: MenuIcon | None = None
    hint: str | None = None


@dataclass(frozen=True)
class MenuRowsResult:
    """Row index clicked this frame, the row under the pointer, and row rects.

    ``rects`` has one screen rect per row, None for a separator.
    """

    clicked: int | None = None
    hovered: int | None = None
    rects: tuple[Rect | None, ...] = ()


def draw_menu_rows(
    rows: Sequence[MenuRowView | None],
    highlighted: int | None,
) -> MenuRowsResult:
    """Draw *rows* in the current window; None is a separator."""
    style = imgui.get_style()
    pad_x = style.frame_padding.x
    check_w = imgui.calc_text_size(CHECK_MARK).x
    gap = max(imgui.calc_text_size("  ").x, ui_chrome_px(16.0))
    label_w = 0.0
    shortcut_w = 0.0
    any_submenu = False
    any_icon = False
    for row in rows:
        if row is None:
            continue
        label_w = max(label_w, imgui.calc_text_size(row.label).x)
        if row.shortcut:
            shortcut_w = max(shortcut_w, imgui.calc_text_size(row.shortcut).x)
        any_submenu = any_submenu or row.submenu
        any_icon = any_icon or row.icon is not None
    if any_icon:
        # A sign is a square as tall as the row's highlight.
        check_w = max(check_w, imgui.get_text_line_height() + padded_row_spacing_y())
    mark_w = imgui.calc_text_size(SUBMENU_MARK).x if any_submenu else 0.0
    arrow_w = gap * 0.5 + mark_w if any_submenu else 0.0
    row_w = pad_x * 2.0 + check_w + gap + label_w + gap + shortcut_w + arrow_w + pad_x
    # Whole pixels: text snaps down to a pixel, so a fractional row top
    # leaves the label off-centre in its fill.
    imgui.set_cursor_pos_y(imgui.get_cursor_pos_y() + _menu_popup_top_shift())
    # Separators and the popup's bottom edge take back how much further
    # each padded highlight reaches over and under its text, so only the
    # row highlights grow.
    above, below = _row_pad_extra_y()
    separator_pad = round(ui_chrome_px(_SEPARATOR_PAD_PX))
    with padded_rows():
        draw_list = imgui.get_window_draw_list()
        clicked: int | None = None
        hovered: int | None = None
        rects: list[Rect | None] = []
        for index, row in enumerate(rows):
            if row is None:
                imgui.set_cursor_pos_y(imgui.get_cursor_pos_y() - below + separator_pad)
                imgui.separator()
                imgui.set_cursor_pos_y(imgui.get_cursor_pos_y() - above + separator_pad)
                rects.append(None)
                continue
            is_highlighted = highlighted == index
            pos = imgui.get_cursor_screen_pos()
            # Disabled skips the hover wash. The keyboard row stays selectable
            # so it still lights.
            flags = int(
                imgui.SelectableFlags_.disabled
                if not row.enabled and not is_highlighted
                else imgui.SelectableFlags_.none
            )
            with row_band(RowState.LIT if is_highlighted else None) as mark_band:
                pressed, _selected = imgui.selectable(
                    f"##{row.id}",
                    is_highlighted,
                    flags,
                    imgui.ImVec2(row_w, 0.0),
                )
                mark_band(imgui.get_item_rect_min().x)
            rect_min = imgui.get_item_rect_min()
            rect_max = imgui.get_item_rect_max()
            rects.append(
                (
                    int(rect_min.x),
                    int(rect_min.y),
                    int(rect_max.x - rect_min.x),
                    int(rect_max.y - rect_min.y),
                )
            )
            if imgui.is_item_hovered(int(imgui.HoveredFlags_.allow_when_disabled)):
                hovered = index
            if is_highlighted:
                # Yellow ticks on the lit row, as in the open choice list.
                label_color = rgba(palette().on_hover if row.enabled else palette().muted)
                check_color = rgba(palette().highlight if row.enabled else palette().muted)
                shortcut_color = rgba(palette().on_hover_muted)
            else:
                label_rgb = row.color or palette().value
                label_color = rgba(label_rgb if row.enabled else palette().disabled)
                check_color = rgba(palette().value if row.enabled else palette().disabled)
                shortcut_color = rgba(palette().muted)
            # Selectable anchors the label at the cursor and pads the highlight
            # with half of ItemSpacing on each side. Frame padding would push
            # the label down so the fill sits high, flush with the next row.
            text_y = pos.y
            text_x = pos.x + pad_x
            if row.icon is not None:
                _paint_row_icon(row.icon, pos.x + pad_x, (rect_min.y, rect_max.y))
            elif row.checked:
                draw_list.add_text(
                    imgui.ImVec2(text_x, text_y),
                    imgui.get_color_u32(check_color),
                    CHECK_MARK,
                )
            draw_list.add_text(
                imgui.ImVec2(text_x + check_w + gap, text_y),
                imgui.get_color_u32(label_color),
                row.label,
            )
            if row.shortcut:
                shortcut_width = imgui.calc_text_size(row.shortcut).x
                draw_list.add_text(
                    imgui.ImVec2(
                        pos.x + row_w - pad_x - arrow_w - shortcut_width, text_y
                    ),
                    imgui.get_color_u32(shortcut_color),
                    row.shortcut,
                )
            if row.submenu:
                draw_list.add_text(
                    imgui.ImVec2(pos.x + row_w - pad_x - mark_w, text_y),
                    imgui.get_color_u32(label_color),
                    SUBMENU_MARK,
                )
            if pressed and row.enabled:
                clicked = index
        # The popup fits the cursor extent, which stops at the last row's text
        # box. Reach past it by the padding the last highlight gained.
        imgui.set_cursor_pos_y(
            imgui.get_cursor_pos_y() - imgui.get_style().item_spacing.y + below
        )
        imgui.dummy(imgui.ImVec2(0.0, 0.0))
    return MenuRowsResult(clicked=clicked, hovered=hovered, rects=tuple(rects))


def _paint_row_icon(icon: MenuIcon, x: float, band: tuple[float, float]) -> None:
    """The red problem or amber notice sign, boxed so it reads on a lit row."""
    if icon is MenuIcon.PROBLEM:
        fill, glyph = palette().button_danger_bg, palette().on_danger
    else:
        fill, glyph = palette().notice_bg, palette().on_notice
    paint_box(icon_box(x, band), PROBLEM_GLYPH, color=glyph, fill=fill)


def context_menu_row_views(
    entries: Sequence[object],
) -> tuple[MenuRowView | None, ...]:
    """Rows for a context menu's entries; separators become None."""
    views: list[MenuRowView | None] = []
    for entry in entries:
        if isinstance(entry, ContextSubmenu):
            views.append(
                MenuRowView(
                    id=entry.id,
                    label=entry.label,
                    enabled=entry.enabled,
                    shortcut=entry.shortcut,
                    submenu=True,
                )
            )
            continue
        if not isinstance(entry, ContextMenuItem):
            views.append(None)
            continue
        views.append(
            MenuRowView(
                id=entry.id,
                label=entry.label,
                enabled=entry.enabled,
                checked=bool(entry.checked),
                shortcut=entry.shortcut,
                icon=entry.icon,
            )
        )
    return tuple(views)


def entry_hint(entry: object) -> str | None:
    """Tooltip text for a row: why it is disabled, or what it needs."""
    if isinstance(entry, (ContextMenuItem, ContextSubmenu)):
        return entry.hint
    return None


def clamp_menu_origin(
    anchor: tuple[float, float],
    size: tuple[float, float],
    display: tuple[float, float],
) -> tuple[float, float]:
    """Top-left for a menu of *size* at *anchor*, flipped or pushed inside *display*.

    A menu that would cross the right or bottom edge opens to the left of or
    above the anchor, as long as that fits; otherwise it slides to the edge.
    """
    ax, ay = anchor
    width, height = size
    display_w, display_h = display
    x = ax
    if x + width > display_w:
        x = ax - width if ax - width >= 0 else max(0.0, display_w - width)
    y = ay
    if y + height > display_h:
        y = ay - height if ay - height >= 0 else max(0.0, display_h - height)
    return (x, y)


def button_menu_origin(
    button: Rect,
    size: tuple[float, float],
    display: tuple[float, float],
) -> tuple[float, float]:
    """Top-left for a menu of *size* above *button*, left edges level.

    It opens below when there is no room above, so the button stays in view.
    """
    bx, by, _bw, bh = button
    width, height = size
    display_w, display_h = display
    x = max(0.0, min(float(bx), display_w - width))
    y = float(by) - height
    if y < 0.0:
        y = max(0.0, min(float(by + bh), display_h - height))
    return (x, y)


def submenu_origin(
    parent: Rect,
    size: tuple[float, float],
    display: tuple[float, float],
    *,
    top_pad: float = 0.0,
) -> tuple[float, float]:
    """Top-left for a submenu of *size* beside the *parent* row.

    It opens to the right of the row, its first row level with it, and to
    the left when the right side has no room. It slides up to stay inside.
    """
    px, py, pw, _ph = parent
    width, height = size
    display_w, display_h = display
    x = float(px + pw)
    if x + width > display_w:
        x = px - width if px - width >= 0 else max(0.0, display_w - width)
    y = float(py) - top_pad
    if y + height > display_h:
        y = max(0.0, display_h - height)
    return (x, max(0.0, y))


# Where a window measures its rows before it is shown. Not transparent:
# ImGui skips every item in a window begun with style alpha 0.
_MEASURE_POS = (-100000.0, -100000.0)

Origin = Callable[[tuple[float, float], tuple[float, float]], tuple[float, float]]


class FittedWindow:
    """A menu window sized and placed from the rows it drew last frame.

    The size must be known before ``begin``: ImGui draws a window's
    background and sets its clip rect there, so a window moved inside it
    keeps them at the old spot. ImGui's own auto-fit size also trails new
    rows by a frame or two once a window has been closed. So each frame
    measures the rows it drew (the cursor extent plus window padding), and
    the next frame sets that size and the origin that fits it. The first
    frame for a new *key* has no measure yet and draws off-screen.

    With ``remember_keys`` every key keeps its last measure, so switching
    back to a key shows at its size at once. Use it when keys are a small
    fixed set, like the menu-bar menus.
    """

    def __init__(self, name: str, *, remember_keys: bool = False) -> None:
        self.name = name
        self._remember_keys = remember_keys
        self._fits: dict[object, tuple[float, float]] = {}

    def forget(self) -> None:
        self._fits = {}

    @contextmanager
    def begin(
        self, key: object, origin: Origin
    ) -> Iterator[tuple[bool, bool, Rect]]:
        """Open the window; yield (visible, measuring, rect). Close it after."""
        fit = self._fits.get(key)
        measuring = fit is None
        if measuring:
            imgui.set_next_window_pos(imgui.ImVec2(*_MEASURE_POS), imgui.Cond_.always)
        else:
            assert fit is not None
            display = imgui.get_io().display_size
            x, y = origin(fit, (float(display.x), float(display.y)))
            imgui.set_next_window_size(imgui.ImVec2(*fit), imgui.Cond_.always)
            imgui.set_next_window_pos(imgui.ImVec2(x, y), imgui.Cond_.always)
        with floating_surface():
            visible, _open = imgui.begin(self.name, None, POPUP_FLAGS)
        try:
            imgui.internal.bring_window_to_display_front(
                imgui.internal.find_window_by_name(self.name)
            )
            pos = imgui.get_window_pos()
            size = imgui.get_window_size()
            rect = (int(pos.x), int(pos.y), max(0, int(size.x)), max(0, int(size.y)))
            yield visible, measuring, rect
            if visible:
                if self._remember_keys:
                    self._fits[key] = _drawn_window_size()
                else:
                    self._fits = {key: _drawn_window_size()}
        finally:
            imgui.end()


def _drawn_window_size() -> tuple[float, float]:
    """Size that fits what the current window has drawn so far, as ImGui fits it."""
    dc = imgui.internal.get_current_window().dc
    padding = imgui.get_style().window_padding
    return (
        float(math.ceil(dc.cursor_max_pos.x - dc.cursor_start_pos.x + padding.x * 2.0)),
        float(math.ceil(dc.cursor_max_pos.y - dc.cursor_start_pos.y + padding.y * 2.0)),
    )


class ContextMenuSurface:
    """The open context menu as a top-layer window at its anchor or button.

    Non-modal: the top layer records its rect, so the shell under it does
    not take the pointer. A click on an enabled row runs it; hovering a row
    with a hint shows the hint as a tooltip. Keep one instance and push it
    each frame the menu is open. A newly opened menu draws one frame
    off-screen to measure its rows, then shows at the spot that fits them
    (``FittedWindow``).
    """

    modal = False

    def __init__(self, state: Callable[[], ContextMenuState]) -> None:
        self._state = state
        self._window = FittedWindow(_CONTEXT_WINDOW)
        self._last_hovered: int | None = None
        self.row_rects: tuple[Rect | None, ...] = ()

    @property
    def state(self) -> ContextMenuState:
        return self._state()

    def draw(self) -> Rect:
        state = self._state()
        entries = state.items()
        if not entries:
            self._window.forget()
            return (0, 0, 0, 0)
        anchor = state.anchor
        button = state.button_rect

        def origin(
            size: tuple[float, float], display: tuple[float, float]
        ) -> tuple[float, float]:
            if button is not None:
                return button_menu_origin(button, size, display)
            return clamp_menu_origin(anchor, size, display)

        with self._window.begin(state.generation, origin) as (visible, measuring, rect):
            if not visible:
                return rect
            result = draw_menu_rows(context_menu_row_views(entries), state.highlight)
        self.row_rects = result.rects
        if measuring:
            self._last_hovered = None
            return rect
        if result.hovered != self._last_hovered:
            # Only a move onto a new row takes the highlight, so a resting
            # pointer does not fight the arrow keys.
            self._last_hovered = result.hovered
            if result.hovered is not None:
                state.hover(result.hovered)
        if result.hovered is not None:
            hint = entry_hint(entries[result.hovered])
            if hint:
                show_tooltip(hint)
        if result.clicked is not None:
            state.activate(result.clicked)
        return rect


class ContextSubmenuSurface:
    """The open submenu of a context menu, beside its parent row.

    Push it right after its ``ContextMenuSurface`` every frame the menu is
    open; it draws nothing while no submenu is open. Like the menu, a newly
    opened submenu draws one frame off-screen to measure itself.
    """

    modal = False

    def __init__(self, parent: ContextMenuSurface) -> None:
        self._parent = parent
        self._window = FittedWindow(_SUBMENU_WINDOW)
        self._last_hovered: int | None = None

    def draw(self) -> Rect:
        state = self._parent.state
        sub = state.submenu_items()
        index = state.submenu
        rects = self._parent.row_rects
        if not sub or index is None or not 0 <= index < len(rects):
            self._last_hovered = None
            self._window.forget()
            return (0, 0, 0, 0)
        parent_rect = rects[index]
        if parent_rect is None:
            return (0, 0, 0, 0)
        top_pad = menu_popup_edge_gap()
        with self._window.begin(
            (state.generation, index),
            lambda size, display: submenu_origin(
                parent_rect, size, display, top_pad=top_pad
            ),
        ) as (visible, measuring, rect):
            if not visible:
                return rect
            result = draw_menu_rows(context_menu_row_views(sub), state.sub_highlight)
        if measuring:
            self._last_hovered = None
            return rect
        if result.hovered != self._last_hovered:
            self._last_hovered = result.hovered
            if result.hovered is not None:
                state.hover_submenu(result.hovered)
        if result.hovered is not None:
            hint = entry_hint(sub[result.hovered])
            if hint:
                show_tooltip(hint)
        if result.clicked is not None:
            state.activate_submenu(result.clicked)
        return rect
