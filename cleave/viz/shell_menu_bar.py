"""The shell's menu bar: titles, project label, and the open dropdown."""

from __future__ import annotations

import math
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING

from imgui_bundle import imgui

from cleave.viz.brand import Logo, draw_logo, logo_size
from cleave.viz.commands import Command, CommandContext, MenuSeparator, MenuSubmenu
from cleave.viz.imgui_theme import heading_font, rgba
from cleave.viz.menu_bar import MenuBarState, menus_for_session
from cleave.viz.pointer_cursor import PointerShape, request_pointer
from cleave.viz.menu_rows import (
    draw_menu_rows,
    FittedWindow,
    MenuRowView,
    Rect,
    menu_popup_edge_gap,
    submenu_origin,
)
from cleave.viz.shell_context import ShellContext
from cleave.viz.shell_widgets import selectable_label_origin
from cleave.viz.update_controls import UPDATE_AVAILABLE_LABEL
from cleave.viz.row_paint import RowState, row_band
from cleave.viz.theme import palette, tuning_ui_metrics, ui_chrome_px

if TYPE_CHECKING:
    from cleave.viz.menu_bar import Menu

# Vertical padding for the menu bar and the transport bar, which shares its height.
# Dear ImGui's default FramePadding.y is 3, which leaves both rows cramped.
_MENU_BAR_FRAME_PADDING_Y = 8.0
# How far a lit menu title's band reaches above its selectable. The gap
# left above it is repeated between the band and the rule below.
_TITLE_BAND_GROW_Y = 4.0
# The C mark before the first menu title: its height over the font size.
_MARK_FONT_HEIGHTS = 1.5


def menu_bar_height_px() -> int:
    """Pixels reserved for the menu bar before the first ImGui layout.

    Safe without a GL context or an ImGui context. ``ShellHost`` replaces
    this with the laid-out bar height after the first frame. The transport
    bar uses the same height.
    """
    font_size = float(tuning_ui_metrics().font_size)
    return max(1, int(round(font_size + _menu_bar_pad_y() * 2.0)))


def menu_bar_project_label(project_slug: str, dirty: bool) -> tuple[str, str]:
    """Prefix and name at the right end of the menu bar; ``*`` marks unsaved changes."""
    return "Project: ", f"{project_slug}*" if dirty else project_slug


def _menu_bar_pad_y() -> float:
    """Menu bar frame padding in whole pixels, so its labels and underlines stay on the pixel grid."""
    return float(round(ui_chrome_px(_MENU_BAR_FRAME_PADDING_Y)))


def _title_band_span(bar_top: float, rule_y: float) -> tuple[float, float]:
    """Top and bottom of a lit title's band, with equal gaps to the bar top and the rule.

    Call right after the title's selectable.
    """
    top = imgui.get_item_rect_min().y - float(round(ui_chrome_px(_TITLE_BAND_GROW_Y)))
    gap = max(0.0, top - bar_top)
    return bar_top + gap, rule_y - gap


@contextmanager
def _menu_bar_frame_padding() -> Iterator[None]:
    """Extra vertical padding for the menu bar. Other rows keep the default."""
    style = imgui.get_style()
    imgui.push_style_var(
        imgui.StyleVar_.frame_padding,
        imgui.ImVec2(style.frame_padding.x, _menu_bar_pad_y()),
    )
    try:
        yield
    finally:
        imgui.pop_style_var()


def _draw_mnemonic_underline(menu: Menu, color: tuple[int, int, int]) -> None:
    """1px underline two pixels under the ink of a top menu's mnemonic letter."""
    letter = menu.label[menu.mnemonic_at : menu.mnemonic_at + 1]
    if not letter:
        return
    origin_x, origin_y = selectable_label_origin()
    origin_x += imgui.calc_text_size(menu.label[: menu.mnemonic_at]).x
    glyph = imgui.get_font_baked().find_glyph(ord(letter))
    letter_width = imgui.calc_text_size(letter).x
    # Two pixels under the glyph. The line box still has descent below that.
    y = origin_y + glyph.y1 + 2.0
    packed = imgui.get_color_u32(rgba(color))
    imgui.get_window_draw_list().add_rect_filled(
        imgui.ImVec2(origin_x, y),
        imgui.ImVec2(origin_x + letter_width, y + 1.0),
        packed,
    )


def _mouse_in_current_window() -> bool:
    origin = imgui.get_window_pos()
    size = imgui.get_window_size()
    mouse = imgui.get_mouse_pos()
    return (
        origin.x <= mouse.x < origin.x + size.x
        and origin.y <= mouse.y < origin.y + size.y
    )


def command_row_view(command: Command, ctx: CommandContext) -> MenuRowView:
    """A menu-bar command as a drawn menu row."""
    return MenuRowView(
        id=command.id,
        label=command.label,
        enabled=bool(command.enabled(ctx)),
        checked=(
            command.kind == "check"
            and command.checked is not None
            and bool(command.checked(ctx))
        ),
        shortcut=command.shortcut,
        color=command.label_role(ctx) if command.label_role is not None else palette().value,
    )


def submenu_row_view(submenu: MenuSubmenu) -> MenuRowView:
    """A menu-bar submenu as a drawn menu row, with its arrow."""
    return MenuRowView(id=submenu.id, label=submenu.label, submenu=True)


class MenuBarPanel:
    """The menu titles, the project label, and the open dropdown."""

    def __init__(self, context: ShellContext, bar_height: int) -> None:
        self._ctx = context
        self.height_px = bar_height
        # Left and right edge of the open dropdown, for the rule above it.
        self.dropdown_span: tuple[float, float] | None = None
        # One fitted window per top menu, so a hover onto the next title
        # shows its dropdown at its own size, not the last menu's for a frame.
        self._dropdown_window = FittedWindow("##cleave-menu", remember_keys=True)
        self._submenu_window = FittedWindow("##cleave-menu-submenu", remember_keys=True)
        # Screen rect of each dropdown row drawn last, None for a separator.
        self._row_rects: tuple[Rect | None, ...] = ()
        self._submenu_hover_index: int | None = None
        # Top label under the pointer this frame, or None.
        self._bar_hover_index: int | None = None
        # Dropdown row under the pointer last frame. Only a move onto a new
        # row takes the highlight, so a resting pointer does not fight the
        # arrow keys.
        self._dropdown_hover_index: int | None = None

    @property
    def title_hovered(self) -> bool:
        """True when the pointer was on a menu title this frame."""
        return self._bar_hover_index is not None

    def draw(
        self, menu_state: MenuBarState, command_ctx: CommandContext
    ) -> tuple[float | None, dict[int, tuple[float, float]], tuple[Menu, ...]]:
        """Draw the bar. Returns the rule row, each title's dropdown anchor, and the menus."""
        with _menu_bar_frame_padding():
            self.height_px = max(1, int(round(imgui.get_frame_height())))
            return self.draw_bar(menu_state, command_ctx)

    def draw_bar(
        self, menu_state: MenuBarState, command_ctx: CommandContext
    ) -> tuple[float | None, dict[int, tuple[float, float]], tuple[Menu, ...]]:
        menus = menus_for_session(self._ctx.controls.session)
        anchors: dict[int, tuple[float, float]] = {}
        imgui.push_style_color(imgui.Col_.text, rgba(palette().label))
        # The bar's own border is covered by the menu titles. The white rule
        # is drawn later, on top.
        imgui.push_style_var(imgui.StyleVar_.window_border_size, 0.0)
        bar_open = imgui.begin_main_menu_bar()
        rule_y: float | None = None
        hovered_now: int | None = None
        try:
            if bar_open:
                bar_bottom = imgui.get_window_pos().y + imgui.get_window_height()
                self.height_px = max(1, int(round(bar_bottom)))
                rule_y = bar_bottom - 1.0
                pad_x = imgui.get_style().frame_padding.x
                self._draw_mark(pad_x)
                bar_top = imgui.get_window_pos().y
                pointer_free = not self._ctx.modal_has_pointer()
                spacing_x = imgui.get_style().item_spacing.x
                mouse = imgui.get_mouse_pos()
                for index, menu in enumerate(menus):
                    active = menu_state.focused and menu_state.menu_index == index
                    width = imgui.calc_text_size(menu.label).x + pad_x * 2.0
                    # Hit area: the selectable's own horizontal span (ImGui
                    # grows it by ItemSpacing.x, split either side, so titles
                    # abut) over the bar's full height, so a click anywhere
                    # that lights the title opens it.
                    cursor_x = imgui.get_cursor_screen_pos().x
                    left = cursor_x - math.trunc(spacing_x * 0.5)
                    right = cursor_x + width + spacing_x - math.trunc(spacing_x * 0.5)
                    hovered = (
                        pointer_free
                        and left <= mouse.x < right
                        and bar_top <= mouse.y < bar_bottom
                    )
                    # The open title and the title under the pointer share the
                    # lit look (no marker bar), so a title reads as clickable.
                    lit = active or hovered
                    with row_band(RowState.LIT if lit else None, bar=False) as mark_band:
                        if lit:
                            imgui.push_style_color(imgui.Col_.text, rgba(palette().on_hover))
                        # Drawn for its look only. The click is the hit
                        # area's, which is taller than the selectable's rect.
                        with heading_font():
                            imgui.selectable(
                                menu.label,
                                active,
                                0,
                                imgui.ImVec2(width, 0.0),
                            )
                        mark_band(
                            imgui.get_item_rect_min().x,
                            _title_band_span(bar_top, rule_y),
                        )
                        if lit:
                            imgui.pop_style_color()
                    label_y = selectable_label_origin()[1]
                    underline = palette().on_hover if lit else palette().label
                    with heading_font():
                        _draw_mnemonic_underline(menu, underline)
                    # The dropdown's top border sits on the rule row. The
                    # title's item rect ends a few pixels above the bar
                    # bottom, so anchoring there doubled the top border
                    # whenever the popup drew in front of the bar.
                    anchors[index] = (imgui.get_item_rect_min().x, rule_y)
                    if hovered and imgui.is_mouse_clicked(0):
                        menu_state.click_top(index, menus)
                    elif hovered:
                        menu_state.hover_top(index, menus)
                    if hovered:
                        hovered_now = index
                if menus:
                    self._draw_update_available(
                        bar_top, rule_y, pointer_free, spacing_x
                    )
                    self._draw_bar_project_label(label_y, command_ctx.config_dirty)
        finally:
            if bar_open:
                imgui.end_main_menu_bar()
            self._bar_hover_index = hovered_now
            imgui.pop_style_var()
            imgui.pop_style_color()
        return rule_y, anchors, menus

    def _draw_update_available(
        self, bar_top: float, rule_y: float, pointer_free: bool, spacing_x: float
    ) -> None:
        """Update available, after the menu titles while a newer release is offered.

        Yellow, as a signal; lit like a title under the pointer. A click opens
        the release dialog.
        """
        updates = getattr(self._ctx.controls, "updates", None)
        if updates is None or updates.offered is None:
            return
        pad_x = imgui.get_style().frame_padding.x
        with heading_font():
            label_w = imgui.calc_text_size(UPDATE_AVAILABLE_LABEL).x
        # A wider gap than between titles sets it apart from Help.
        imgui.dummy(imgui.ImVec2(spacing_x + pad_x, 0.0))
        width = label_w + pad_x * 2.0
        cursor_x = imgui.get_cursor_screen_pos().x
        bar_bottom = rule_y + 1.0
        mouse = imgui.get_mouse_pos()
        hovered = (
            pointer_free
            and cursor_x <= mouse.x < cursor_x + width
            and bar_top <= mouse.y < bar_bottom
        )
        role = palette().on_hover if hovered else palette().highlight
        with row_band(RowState.LIT if hovered else None, bar=False) as mark_band:
            imgui.push_style_color(imgui.Col_.text, rgba(role))
            with heading_font():
                imgui.selectable(
                    f"{UPDATE_AVAILABLE_LABEL}##cleave-update",
                    False,
                    0,
                    imgui.ImVec2(width, 0.0),
                )
            mark_band(imgui.get_item_rect_min().x, _title_band_span(bar_top, rule_y))
            imgui.pop_style_color()
        if hovered:
            request_pointer(PointerShape.HAND)
            if imgui.is_mouse_clicked(0):
                updates.prompt_release()

    def _draw_mark(self, pad_x: float) -> None:
        """The C mark at the bar's left end. A click opens About Cleave."""
        height = imgui.get_font_size() * _MARK_FONT_HEIGHTS
        width, mark_h = logo_size(Logo.MARK, height)
        bar_h = imgui.get_frame_height()
        if imgui.invisible_button("##cleave-mark", imgui.ImVec2(width + pad_x * 2.0, bar_h)):
            self._ctx.controls.prompt_about()
        if imgui.is_item_hovered():
            request_pointer(PointerShape.HAND)
        # Centred on the whole bar, which runs a little taller than its items.
        bar_top = imgui.get_window_pos().y
        bar_full_h = imgui.get_window_height()
        draw_logo(
            imgui.get_window_draw_list(),
            Logo.MARK,
            (
                int(imgui.get_item_rect_min().x + pad_x),
                int(bar_top + (bar_full_h - mark_h) / 2.0),
                width,
                mark_h,
            ),
            backdrop=palette().bar_bg,
        )

    def _draw_bar_project_label(self, label_y: float, dirty: bool) -> None:
        """Right-aligned project name on the menu titles' text line.

        Painted on the bar's draw list, not laid out as an item, so the menu
        bar's horizontal layout cannot shift or wrap it. Dropped when it would
        overlap the last menu title.
        """
        prefix, name = menu_bar_project_label(
            self._ctx.controls.cfg.project_slug, dirty
        )
        style = imgui.get_style()
        left = imgui.get_item_rect_max().x + style.frame_padding.x
        # Same inset as the transport bar's FPS readout below it.
        right = (
            imgui.get_window_pos().x
            + imgui.get_window_width()
            - style.window_padding.x
        )
        prefix_w = imgui.calc_text_size(prefix).x
        x = right - prefix_w - imgui.calc_text_size(name).x
        if x < left:
            return
        draw = imgui.get_window_draw_list()
        draw.add_text(
            imgui.ImVec2(x, label_y), imgui.get_color_u32(rgba(palette().label)), prefix
        )
        draw.add_text(
            imgui.ImVec2(x + prefix_w, label_y),
            imgui.get_color_u32(rgba(palette().value)),
            name,
        )

    def draw_dropdown(
        self,
        menu_state: MenuBarState,
        command_ctx: CommandContext,
        menus: tuple[Menu, ...],
        anchors: dict[int, tuple[float, float]],
    ) -> bool:
        """Draw the open menu's rows. True when the pointer is on them."""
        self.dropdown_span = None
        if not menu_state.dropdown_open or not menus:
            return False
        index = menu_state.menu_index % len(menus)
        menu = menus[index]
        anchor = anchors.get(index)
        if anchor is None:
            origin_x = 0.0
            origin_y = float(self.height_px) - 1.0
        else:
            origin_x, origin_y = anchor
        # Begun after the shell panels and raised over them; chrome is raised
        # after this window. Do not focus it: FocusWindow clears the menu-bar
        # button's ActiveId, and a later click on another top label never
        # completes. A menu's first open measures off-screen for one frame.
        with self._dropdown_window.begin(
            (index, menu.label),
            lambda _size, _display: (origin_x, origin_y),
        ) as (visible, measuring, rect):
            if not visible:
                return False
            hit = self._draw_rows(
                menu_state, command_ctx, menus, index, menu, measuring=measuring
            )
            if measuring:
                return False
            x, _y, width, _height = rect
            self.dropdown_span = (float(x), float(x + width))
            on_dropdown = hit or _mouse_in_current_window()
        return self._draw_submenu(menu_state, command_ctx, menus, index) or on_dropdown

    def _draw_submenu(
        self,
        menu_state: MenuBarState,
        command_ctx: CommandContext,
        menus: tuple[Menu, ...],
        menu_index: int,
    ) -> bool:
        """Draw the open submenu beside its row. True when the pointer is on it."""
        sub = menu_state.open_submenu_items(menus)
        row = menu_state.item_index
        if not sub or not 0 <= row < len(self._row_rects):
            self._submenu_hover_index = None
            return False
        parent_rect = self._row_rects[row]
        if parent_rect is None:
            return False
        top_pad = menu_popup_edge_gap()
        with self._submenu_window.begin(
            (menu_index, row),
            lambda size, display: submenu_origin(
                parent_rect, size, display, top_pad=top_pad
            ),
        ) as (visible, measuring, _rect):
            if not visible:
                return False
            rows = tuple(command_row_view(command, command_ctx) for command in sub)
            result = draw_menu_rows(rows, menu_state.sub_index)
            if measuring:
                self._submenu_hover_index = None
                return False
            if result.hovered != self._submenu_hover_index:
                self._submenu_hover_index = result.hovered
                if result.hovered is not None:
                    menu_state.hover_sub_item(
                        result.hovered if rows[result.hovered].enabled else None
                    )
            if result.clicked is not None:
                menu_state.click_sub_item(
                    result.clicked, menus, command_ctx, self._ctx.controls
                )
                return True
            return _mouse_in_current_window()

    def _draw_rows(
        self,
        menu_state: MenuBarState,
        command_ctx: CommandContext,
        menus: tuple[Menu, ...],
        menu_index: int,
        menu: Menu,
        *,
        measuring: bool,
    ) -> bool:
        rows = tuple(
            None
            if isinstance(item, MenuSeparator)
            else submenu_row_view(item)
            if isinstance(item, MenuSubmenu)
            else command_row_view(item, command_ctx)
            for item in menu.items
        )
        result = draw_menu_rows(rows, menu_state.item_index)
        self._row_rects = result.rects
        if measuring:
            self._dropdown_hover_index = None
        elif result.hovered != self._dropdown_hover_index:
            self._dropdown_hover_index = result.hovered
            if result.hovered is not None:
                row = rows[result.hovered]
                menu_state.hover_item(
                    result.hovered if row is not None and row.enabled else None,
                    menus,
                )
        if result.clicked is None:
            return False
        menu_state.click_item(
            menu_index,
            result.clicked,
            menus,
            command_ctx,
            self._ctx.controls,
        )
        return True
