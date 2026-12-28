"""The shell's navigator: its title bar and tree."""

from __future__ import annotations

import math
import time
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from imgui_bundle import imgui

from cleave.viz.commands import command_by_id
from cleave.viz.config_pages import is_config_page
from cleave.viz.drag_reorder import DRAG_LAYER, DRAG_TEXT
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.icon_button import icon_columns, icon_gap
from cleave.viz.imgui_icon_button import icon_button
from cleave.viz.inspector_controls import run_inspector_command
from cleave.viz.imgui_theme import (
    heading_font,
    padded_row_spacing_y,
    padded_rows,
    rgba,
    row_band_side,
)
from cleave.viz.material_icons import (
    ADD_GLYPH,
    LAYERS_GLYPH,
    LOCK_GLYPH,
    LOCK_OPEN_GLYPH,
    PAUSE_GLYPH,
    PLACED_LAYER_GLYPH,
    PROBLEM_GLYPH,
    POWER_GLYPH,
    PREVIEW_GLYPH,
    SOLO_GLYPH,
    SPLIT_STRIPS_GLYPH,
    STEM_OWNED_GLYPH,
    TIMELINE_OWNED_GLYPH,
)
from cleave.viz.layer_visibility import VisibilityOwner
from cleave.viz.navigator import (
    build_navigator,
    INFO_TOGGLES,
    layer_node_id,
    live_layer_toggle,
    owned_toggle_tooltip,
    navigator_row_text_color,
    navigator_tree_rails,
    NavNode,
    NavToggle,
    timeline_row_slot_of,
    SPECIAL_TOGGLES,
    TEXT_LAYERS_ID,
    TOGGLE_ADD,
    TOGGLE_ENABLED,
    TOGGLE_HOLD,
    TOGGLE_LAYOUT_MODE,
    TOGGLE_LOCK,
    TOGGLE_NOTICE,
    TOGGLE_PLACED,
    TOGGLE_PREVIEW,
    TOGGLE_SOLO,
    TOGGLE_WARN,
    TWISTY_COLLAPSED,
    TWISTY_EXPANDED,
    overlay_item_of,
)
from cleave.viz.overlay_items import text_layer_id_of
from cleave.viz.row_paint import RowState, row_band
from cleave.viz.row_hotkeys import activate_header_toggle, node_control_descriptor
from cleave.viz.scroll_follow import ScrollFollow
from cleave.viz.shell_context import ShellContext, ShellFrame
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.timeline_pointer import DOUBLE_CLICK_PX, DOUBLE_CLICK_SEC
from cleave.viz.shell_widgets import (
    draw_button,
    drawn_row_rect,
    ImguiTextSizer,
    packed_color,
    PANEL_BORDER_PX,
    rect_has_point,
    row_text_y,
    RowDrag,
    space_lead,
    drag_glyph_lead,
)
from cleave.viz.text_fit import fit_text_to_width
from cleave.viz.theme import palette
from cleave.viz.title_bar import paint_title_bar, title_bar_gap

_NAVIGATOR_ROWS = "##navigator-rows"
_CURATION_TITLE = "Preset curation"
# The button under the layer list in preset curation mode.
_BACK_TO_EDITOR = "view.back_to_editor"

if TYPE_CHECKING:
    from cleave.viz.tuning_view_state import TuningViewState


def navigator_twisty(node: NavNode, expanded: Collection[str]) -> str | None:
    """Disclosure glyph for an expandable navigator node."""
    if not node.expandable:
        return None
    return TWISTY_EXPANDED if node.id in expanded else TWISTY_COLLAPSED


def navigator_toggle_glyph(toggle: NavToggle) -> str:
    """Material icon for a navigator toggle."""
    if toggle.id == TOGGLE_ADD:
        return ADD_GLYPH
    if toggle.id == TOGGLE_HOLD:
        return PAUSE_GLYPH
    if toggle.id in (TOGGLE_WARN, TOGGLE_NOTICE):
        return PROBLEM_GLYPH
    if toggle.id == TOGGLE_PLACED:
        return PLACED_LAYER_GLYPH
    if toggle.id == TOGGLE_LOCK:
        return LOCK_GLYPH if toggle.active else LOCK_OPEN_GLYPH
    if toggle.id == TOGGLE_SOLO:
        return SOLO_GLYPH
    if toggle.id == TOGGLE_PREVIEW:
        return PREVIEW_GLYPH
    if toggle.id == TOGGLE_LAYOUT_MODE:
        return SPLIT_STRIPS_GLYPH if toggle.active else LAYERS_GLYPH
    if toggle.owner is VisibilityOwner.TIMELINE:
        return TIMELINE_OWNED_GLYPH
    if toggle.owner is VisibilityOwner.STEMS:
        return STEM_OWNED_GLYPH
    return POWER_GLYPH


def navigator_toggle_boxed(toggle: NavToggle) -> bool:
    """Whether the toggle rests in the neutral square: any that is not lit.
    Add rests in it only at the layer limit. The layout switch is never off:
    each mode has a colour."""
    if toggle.id == TOGGLE_ADD:
        return toggle.blocked
    return not toggle.active and toggle.id != TOGGLE_LAYOUT_MODE


def navigator_toggle_edge(toggle: NavToggle) -> tuple[int, int, int] | None:
    """Outline of a toggle's square: only the neutral one has it."""
    return palette().nav_off_edge if navigator_toggle_boxed(toggle) else None


def navigator_toggle_fill(toggle: NavToggle) -> tuple[int, int, int] | None:
    """Square behind a toggle: green on, red solo, yellow preview, amber
    lock, blue stack or magenta split, bright green add, and neutral for the rest. An
    information icon has none: a box means a control."""
    if toggle.id in INFO_TOGGLES:
        return None
    if navigator_toggle_boxed(toggle):
        return palette().nav_off_bg
    if toggle.id == TOGGLE_ADD:
        return palette().nav_add_bg
    if toggle.id == TOGGLE_LAYOUT_MODE:
        return palette().nav_split_bg if toggle.active else palette().nav_stack_bg
    if toggle.id == TOGGLE_LOCK:
        return palette().nav_lock_bg
    if toggle.id == TOGGLE_SOLO:
        return palette().solo_bg
    if toggle.id == TOGGLE_PREVIEW:
        return palette().override_bg
    return palette().nav_on_bg


def navigator_toggle_color(toggle: NavToggle) -> tuple[int, int, int]:
    """Resting icon color. A lit icon sits on its fill, an off one on the
    neutral square. Information icons sit on the panel: red problem, amber
    notice, yellow held switching, and a placed layer's in the label colour."""
    if toggle.id == TOGGLE_ADD:
        return palette().disabled if toggle.blocked else palette().on_lit_icon
    if toggle.id == TOGGLE_LAYOUT_MODE:
        return palette().on_lit_icon
    if not toggle.active:
        return palette().locked if toggle.blocked else palette().off_control_text
    if toggle.id == TOGGLE_PREVIEW:
        return palette().override_glyph
    if toggle.id == TOGGLE_WARN:
        return palette().problem_icon
    if toggle.id == TOGGLE_NOTICE:
        return palette().notice_icon
    if toggle.id == TOGGLE_HOLD:
        return palette().held_icon
    if toggle.id == TOGGLE_PLACED:
        return palette().label
    return palette().nav_lock_glyph if toggle.id == TOGGLE_LOCK else palette().on_lit_icon


def navigator_toggle_tooltip(toggle: NavToggle) -> str:
    """Hover text naming the state and what a click does."""
    if toggle.id == TOGGLE_ADD:
        if toggle.detail:
            return toggle.detail
        return "Layer limit reached" if toggle.blocked else "Add layer"
    if toggle.id in (TOGGLE_WARN, TOGGLE_NOTICE, TOGGLE_PLACED):
        return toggle.detail
    if toggle.blocked:
        return "Locked: unlock to change"
    if toggle.owner is not None:
        return owned_toggle_tooltip(toggle)
    if toggle.inert:
        return toggle.detail or "Timeline controls layer visibility"
    if toggle.id == TOGGLE_HOLD:
        return toggle.detail
    if toggle.id == TOGGLE_LAYOUT_MODE:
        return "Switch to stack" if toggle.active else "Switch to split"
    if toggle.id == TOGGLE_LOCK:
        return "Locked: click to unlock" if toggle.active else "Unlocked: click to lock"
    if toggle.id == TOGGLE_SOLO:
        return "Solo: click to end solo" if toggle.active else "Click to solo"
    if toggle.id == TOGGLE_PREVIEW:
        return (
            "Previewing cards and text: click to end preview"
            if toggle.active
            else "Click to preview cards and text"
        )
    if not toggle.active:
        return "Off: click to turn on"
    if toggle.detail:
        return f"{toggle.detail}. Click to turn off"
    return "On: click to turn off"


def navigator_toggle_xs(
    right_x: float, side: float, gap: float, info: Sequence[str] = ()
) -> dict[str, float]:
    """Left edge of each toggle's column, ending flush at *right_x*.

    A control's column is fixed, so a row without solo keeps its icons under
    the rows that have it. ``SPECIAL_TOGGLES`` share the middle column. *info*, the row's information icons left to
    right, close up against the on/off column, so one that is missing leaves
    no hole.
    """
    enabled_x, special_x, lock_x = icon_columns(right_x, 3, side, gap)
    xs = {TOGGLE_ENABLED: enabled_x, TOGGLE_LOCK: lock_x}
    xs.update(dict.fromkeys(SPECIAL_TOGGLES, special_x))
    info_right_x = enabled_x - gap
    xs.update(zip(info, icon_columns(info_right_x, len(info), side, gap)))
    return xs


def navigator_tree_lines(
    rails: Sequence[bool],
    first_stem_x: float,
    indent: float,
    elbow_right_x: float,
    top_y: float,
    mid_y: float,
    bottom_y: float,
) -> list[tuple[float, float, float, float]]:
    """Connector segments ``(x1, y1, x2, y2)`` for one row's *rails*.

    Stems sit *indent* apart from *first_stem_x*. An outer rail passes through
    only while its branch continues. The last rail always reaches the row: it
    runs on to *bottom_y* for a tee and stops at *mid_y* for a closing elbow,
    and its arm runs to *elbow_right_x*.
    """
    if not rails:
        return []
    lines: list[tuple[float, float, float, float]] = []
    for level, continues in enumerate(rails[:-1]):
        if continues:
            x = first_stem_x + level * indent
            lines.append((x, top_y, x, bottom_y))
    stem_x = first_stem_x + (len(rails) - 1) * indent
    lines.append((stem_x, top_y, stem_x, bottom_y if rails[-1] else mid_y))
    lines.append((stem_x, mid_y, elbow_right_x, mid_y))
    return lines


@dataclass(frozen=True)
class NavLabelClick:
    """What a press or release on a navigator row's label does.

    ``toggle`` opens or closes the row. ``opened_by_click`` is the row a click
    just opened, so the double-click it starts does not close it again.
    ``swallow_release`` skips the release that ends a toggling double-click,
    which would otherwise open the row again.
    """

    select: bool = False
    toggle: bool = False
    opened_by_click: str | None = None
    swallow_release: bool = False


def navigator_label_click(
    mode: str,
    node_id: str,
    *,
    expandable: bool,
    expanded: bool,
    clicked: bool,
    double_pressed: bool,
    opened_by_click: str | None,
    swallowing: bool,
) -> NavLabelClick:
    """Outcome of a label click under the ``navigator_expand_click`` *mode*.

    Selectable reports a click on release, but ImGui flags a double-click on
    the second press, so a double-click acts on that press.
    """
    if mode == "dbl-click" and expandable and double_pressed:
        return NavLabelClick(select=True, toggle=True, swallow_release=True)
    if mode == "click-expand" and expandable and double_pressed:
        if expanded and opened_by_click != node_id:
            return NavLabelClick(select=True, toggle=True, swallow_release=True)
        return NavLabelClick(opened_by_click=opened_by_click)
    if not clicked:
        return NavLabelClick(opened_by_click=opened_by_click)
    if swallowing or not expandable or mode in ("dbl-click", "button-only"):
        return NavLabelClick(select=True)
    if mode == "click-toggle":
        return NavLabelClick(select=True, toggle=True)
    if expanded:
        return NavLabelClick(select=True)
    return NavLabelClick(select=True, toggle=True, opened_by_click=node_id)


def selection_after_nav_collapse(
    visible_ids: Sequence[str],
    selected_id: str,
    toggled_id: str,
) -> str:
    """Selection after a twisty collapses *toggled_id*.

    *selected_id* stays unless the collapse hid it. A Settings or Project
    page and a timeline row page have no row, so a collapse never hides them.
    """
    if (
        selected_id in visible_ids
        or is_config_page(selected_id)
        or timeline_row_slot_of(selected_id) is not None
    ):
        return selected_id
    return toggled_id


def navigator_title(project_slug: str, dirty: bool, *, curating: bool) -> tuple[str, str]:
    """The navigator's title and its unsaved mark: the project whose parts the
    rows list, with ``*`` while it has unsaved changes. Preset curation works
    outside the project, so it names the mode."""
    if curating:
        return _CURATION_TITLE, ""
    return project_slug, "*" if dirty else ""


def _rows_top_px() -> float:
    """Where the first row's band starts, down from the panel's top edge: the
    border, then the title bar with an equal gap above and below it."""
    return PANEL_BORDER_PX + 2.0 * title_bar_gap() + row_band_side()


def _draw_navigator_title(name: str, mark: str) -> None:
    """The title on an accent bar one padded row tall, placed as the inspector's.

    The bar is inset from the panel's sides by the space above it. A name
    wider than its room is shortened, and keeps the unsaved *mark*.
    """
    pos = imgui.get_window_pos()
    pad_x = imgui.get_style().window_padding.x
    side = row_band_side()
    inset = PANEL_BORDER_PX + title_bar_gap()
    x1 = pos.x + imgui.get_window_width() - inset
    y0 = pos.y + inset
    draw = imgui.get_window_draw_list()
    paint_title_bar(draw, pos.x + inset, y0, x1, y0 + side)
    text_x = pos.x + pad_x
    with heading_font():
        room = x1 - text_x - imgui.calc_text_size(f"{mark} ").x
        draw.add_text(
            imgui.ImVec2(text_x, y0 + (side - imgui.get_text_line_height()) * 0.5),
            packed_color(palette().on_accent),
            fit_text_to_width(ImguiTextSizer(), name, int(room)) + mark,
        )


def _begin_navigator_rows() -> bool:
    """Open the scrolling child that holds the rows, under the title bar.

    It spans the panel inside its border and stops at the bottom padding, so
    overflowing rows never touch the border. Returns False when no part of it
    shows. Call ``end_child`` either way.
    """
    style = imgui.get_style()
    pos = imgui.get_window_pos()
    pad_x = max(0.0, style.window_padding.x - PANEL_BORDER_PX)
    top = _rows_top_px()
    height = imgui.get_window_height() - top - style.window_padding.y
    imgui.set_cursor_screen_pos(imgui.ImVec2(pos.x + PANEL_BORDER_PX, pos.y + top))
    imgui.push_style_var(imgui.StyleVar_.window_padding, imgui.ImVec2(pad_x, 0.0))
    try:
        return imgui.begin_child(
            _NAVIGATOR_ROWS,
            imgui.ImVec2(
                imgui.get_window_width() - 2.0 * PANEL_BORDER_PX, max(1.0, height)
            ),
            imgui.ChildFlags_.always_use_window_padding,
        )
    finally:
        imgui.pop_style_var()


def _footer_height_px() -> float:
    """Height the Back to editor button adds under the list: a row gap, then the button."""
    return padded_row_spacing_y() + float(imgui.get_frame_height())


def _nav_indent() -> float:
    """Navigator indent per level: one icon column, on whole pixels."""
    return float(round(row_band_side()))


def _text_layer_outdent() -> float:
    """How far left a text layer's row and tree line move, on whole pixels.

    Text Layers' twisty hangs in the gutter, so the column its rows' line would
    drop down starts at its label. This centres the line under the label's T.
    """
    return float(round((_nav_indent() - imgui.calc_text_size("T").x) * 0.5))


def _draw_nav_twisty(
    node: NavNode,
    twisty: str,
    selected: bool,
    x: float,
    band: tuple[float, float],
) -> bool:
    """Disclosure button in the column at *x*, drawn after the row's label.

    The label selectable allows overlap, so the press reaches this button.
    Returns whether it was pressed.
    """
    return icon_button(
        f"##nav-twisty-{node.id}",
        twisty,
        x,
        band,
        color=navigator_row_text_color(node, selected=selected, moving=False),
    ).pressed


def navigator_height_for_rows(
    measured_px: int,
    measured_rows: int,
    rows: int,
    *,
    chrome_px: float,
    spacing_px: float,
) -> int:
    """Navigator outer height for *rows* given one measured frame.

    The window is sized a frame after the rows change, so the tree is
    resized from the last measurement to avoid one frame of overflow, which
    draws a scrollbar. *chrome_px* is the space outside the first and last
    rows' text and *spacing_px* the gap between rows. Rows are uniform.
    """
    if measured_px <= 0 or measured_rows <= 0 or rows == measured_rows:
        return measured_px
    step = (measured_px - chrome_px + spacing_px) / measured_rows
    return max(1, int(math.ceil(measured_px + (rows - measured_rows) * step)))


def nav_handle_text(node: NavNode) -> str:
    """The part of a navigator label drawn inside its drag handle."""
    text = node.handle_text
    return text if text and node.label.startswith(text) else ""


def _draw_nav_tree_lines(
    rails: tuple[bool, ...], left_x: float, row_x: float
) -> None:
    """Connector lines in the gutter of the row just drawn.

    Selectable rects tile with no gap, so stems join up between rows. Each stem
    drops from the center of the parent's twisty, and the arm stops where the
    row's highlight starts. Coordinates land on pixel centers to stay one pixel wide.
    """
    if not rails:
        return
    rect_min = imgui.get_item_rect_min()
    rect_max = imgui.get_item_rect_max()
    line = imgui.get_text_line_height()
    first_stem_x = math.floor(left_x + _nav_indent() * 0.5)
    mid_y = math.floor(row_text_y(rect_min.y) + line * 0.5) + 0.5
    elbow_right_x = row_x - math.floor(imgui.get_style().item_spacing.x * 0.5)
    color = imgui.get_color_u32(rgba(palette().navigator_tree_line))
    draw = imgui.get_window_draw_list()
    for x1, y1, x2, y2 in navigator_tree_lines(
        rails,
        first_stem_x + 0.5,
        _nav_indent(),
        elbow_right_x,
        rect_min.y,
        mid_y,
        rect_max.y,
    ):
        draw.add_line(imgui.ImVec2(x1, y1), imgui.ImVec2(x2, y2), color)


def _draw_nav_label_value(
    text_pos: imgui.ImVec2, drawn_label: str, value: str, right_x: float
) -> None:
    """The colon after *drawn_label* in the row's colour, then *value* in white,
    shortened to end before the row's icons at *right_x*."""
    draw_list = imgui.get_window_draw_list()
    colon_x = text_pos.x + imgui.calc_text_size(drawn_label).x
    value_x = colon_x + imgui.calc_text_size(": ").x
    room = right_x - value_x
    if room <= 0:
        return
    draw_list.add_text(
        imgui.ImVec2(colon_x, text_pos.y), imgui.get_color_u32(imgui.Col_.text), ":"
    )
    draw_list.add_text(
        imgui.ImVec2(value_x, text_pos.y),
        imgui.get_color_u32(rgba(palette().value)),
        fit_text_to_width(ImguiTextSizer(), value, int(room)),
    )


def _nav_toggle_xs(
    toggles: Sequence[NavToggle], row_right_x: float
) -> dict[str, float]:
    """``navigator_toggle_xs`` for *toggles* on a row that ends at *row_right_x*."""
    return navigator_toggle_xs(
        row_right_x - imgui.get_style().frame_padding.x,
        row_band_side(),
        icon_gap(),
        [toggle.id for toggle in toggles if toggle.id in INFO_TOGGLES],
    )


class NavigatorPanel:
    """The navigator: title bar, rows, twisties, toggles, and the layer and text drags."""

    def __init__(self, context: ShellContext, row_drag: RowDrag) -> None:
        self._ctx = context
        self._row_drag = row_drag
        # Drawn navigator list height, applied on the next frame. 0 until measured.
        self._content_height_px = 0
        self._measured_rows = 0
        self._follow = ScrollFollow()
        # False on the first frame, when the panel does not have its height yet.
        self._sized = False
        # Navigator row rects from the last draw, for right-click and Shift+F10.
        self.row_rects: dict[str, tuple[int, int, int, int]] = {}
        # Label-click state for ``navigator_label_click``.
        self._opened_by_click: str | None = None
        # When and where a click last moved the rows, for ``swallows_press``.
        self._moving_click: tuple[float, float, float] | None = None
        # The row lit for the open page this frame.
        self._lit_id: str | None = None
        self._swallow_release: str | None = None
        # This frame's view state, for lighting an owned on/off while its
        # layer shows.
        self._view_state: TuningViewState | None = None

    @property
    def content_height_px(self) -> int:
        """Navigator list height for the rows now visible. 0 until measured.

        Rows opened or closed since the last draw are included, so the window
        never lags the tree by a frame.
        """
        if self._content_height_px <= 0:
            return 0
        rows_px = navigator_height_for_rows(
            self._content_height_px,
            self._measured_rows,
            len(self.visible_nodes()),
            chrome_px=self._content_height_px
            - self._measured_rows * row_band_side()
            + padded_row_spacing_y(),
            spacing_px=padded_row_spacing_y(),
        )
        if not self._shows_back_to_editor():
            return rows_px
        return int(math.ceil(rows_px + _footer_height_px()))

    def _shows_back_to_editor(self) -> bool:
        return is_preset_curation_mode(self._ctx.controls.session.settings.editor_mode)

    def visible_nodes(self) -> tuple[NavNode, ...]:
        return self._ctx.controls.navigator.rows()

    def row_at(self, x: float, y: float) -> str | None:
        """Navigator row under a screen point, from the last draw."""
        for node_id, rect in self.row_rects.items():
            if rect_has_point(rect, x, y):
                return node_id
        return None

    def swallows_press(self, x: float, y: float) -> bool:
        """True for the second press of a double-click whose first moved the rows.

        Another row, or the inspector, may now sit under the pointer.
        """
        last, self._moving_click = self._moving_click, None
        return (
            last is not None
            and time.monotonic() - last[0] <= DOUBLE_CLICK_SEC
            and abs(x - last[1]) <= DOUBLE_CLICK_PX
            and abs(y - last[2]) <= DOUBLE_CLICK_PX
        )

    def draw(self, frame: ShellFrame) -> None:
        nodes = frame.nav_nodes
        self._lit_id = self._ctx.controls.navigator.lit_row_id(nodes)
        self._view_state = frame.view_state
        self.row_rects = {}
        _draw_navigator_title(
            *navigator_title(
                self._ctx.controls.cfg.project_slug,
                frame.command_ctx.config_dirty,
                curating=self._shows_back_to_editor(),
            )
        )
        self._sized = self._content_height_px > 0
        # The rows alone: ``content_height_px`` adds the button below. Rows are
        # one band tall, so this holds even while the panel is too short to
        # show any, as on the first frame.
        self._content_height_px = int(
            math.ceil(
                _rows_top_px()
                + len(nodes) * row_band_side()
                + imgui.get_style().window_padding.y
            )
        )
        self._measured_rows = len(nodes)
        # Only the rows scroll, so the title bar stays in view.
        visible = _begin_navigator_rows()
        try:
            if visible:
                self._draw_rows(nodes)
            self._row_drag.finish(DRAG_LAYER)
            self._row_drag.finish(DRAG_TEXT)
            drag = self._row_drag.gesture
            self._ctx.controls.navigator_follow.dragging = (
                drag is not None and drag.kind in (DRAG_LAYER, DRAG_TEXT)
            )
        finally:
            imgui.end_child()

    def _draw_rows(self, nodes: Sequence[NavNode]) -> None:
        imgui.push_style_color(imgui.Col_.text, rgba(palette().label))
        try:
            with padded_rows():
                # A row's band reaches half the spacing past its text, so the
                # first and last rows are kept that far inside the child.
                half = 0.5 * padded_row_spacing_y()
                imgui.set_cursor_pos_y(imgui.get_cursor_pos_y() + half)
                for node, rails in zip(nodes, navigator_tree_rails(nodes)):
                    self._draw_node(node, rails)
                imgui.set_cursor_pos_y(imgui.get_cursor_pos_y() - half)
                # An empty item, so the space below the last row scrolls into view.
                imgui.dummy(imgui.ImVec2(0.0, 0.0))
                if self._shows_back_to_editor():
                    self._draw_back_to_editor()
        finally:
            imgui.pop_style_color()

    def _draw_back_to_editor(self) -> None:
        """The Back to editor button, one row gap under the last row."""
        list_bottom = imgui.get_cursor_pos_y() - float(imgui.get_style().item_spacing.y)
        imgui.set_cursor_pos_y(list_bottom + padded_row_spacing_y())
        command = command_by_id(_BACK_TO_EDITOR)
        if draw_button(
            f"{command.label}##nav-{_BACK_TO_EDITOR}", text_role=palette().value
        ):
            run_inspector_command(self._ctx.controls, _BACK_TO_EDITOR)

    def _draw_node(self, node: NavNode, rails: tuple[bool, ...]) -> None:
        focus = self._ctx.controls.shell_focus
        # One icon column per level, so a child's twisty sits under its
        # parent's label and the stem from the parent's twisty has an arm.
        outdent = _text_layer_outdent() if node.parent_id == TEXT_LAYERS_ID else 0.0
        indent = node.depth * _nav_indent() - outdent
        left_x = imgui.get_cursor_screen_pos().x
        if indent:
            imgui.indent(indent)
        try:
            selected = node.id == self._lit_id
            focused = (
                selected
                and focus.region is ShellRegion.NAVIGATOR
                and not self._ctx.menu_state.focused
            )
            band_state = (
                RowState.FOCUSED
                if focused
                else RowState.SELECTED if selected else None
            )
            twisty = navigator_twisty(node, focus.nav_expanded)
            row_x = imgui.get_cursor_screen_pos().x
            hung = twisty is not None and node.hang_twisty
            twisty_x = row_x - _nav_indent() if hung else row_x
            if twisty is not None and not hung:
                # The label starts right after the twisty's column, with no
                # item gap. The twisty draws over that column once the row is done.
                imgui.set_cursor_pos_x(imgui.get_cursor_pos_x() + _nav_indent())
            with row_band(band_state) as mark_band:
                moving = node.draggable and self._is_moving(node)
                text_color = navigator_row_text_color(
                    node, selected=selected, moving=moving
                )
                bright = text_color != palette().label
                if bright:
                    imgui.push_style_color(imgui.Col_.text, rgba(text_color))
                try:
                    text_pos = imgui.get_cursor_screen_pos()
                    label = node.label
                    lead = ""
                    if node.draggable:
                        handle_text = nav_handle_text(node)
                        # The handle draws its part of the label itself.
                        lead = drag_glyph_lead() + space_lead(handle_text)
                        label = label[len(handle_text):]
                    if text_layer_id_of(overlay_item_of(node.id)) is not None:
                        # Its name is the user's, and may be of any length.
                        label = self._fit_label(node, lead, label)
                    overlap = (
                        bool(node.toggles) or node.draggable or twisty is not None
                    )
                    clicked, _selected = imgui.selectable(
                        f"{lead}{label}##nav-{node.id}",
                        selected,
                        imgui.SelectableFlags_.allow_overlap if overlap else 0,
                    )
                    double_pressed = (
                        imgui.is_item_activated() and imgui.is_mouse_double_clicked(0)
                    )
                    # The band spans the whole row, under the tree gutter and
                    # twisty, from where an unindented row's highlight starts.
                    mark_band(left_x - math.floor(imgui.get_style().item_spacing.x * 0.5))
                    span = (imgui.get_item_rect_min().y, imgui.get_item_rect_max().y)
                    row_right_x = imgui.get_item_rect_max().x
                    self._record_row_rect(node.id, left_x)
                    if node.label_value:
                        xs = _nav_toggle_xs(node.toggles, row_right_x)
                        _draw_nav_label_value(
                            text_pos,
                            f"{lead}{label}",
                            node.label_value,
                            min(
                                (xs[toggle.id] for toggle in node.toggles),
                                default=row_right_x,
                            )
                            - icon_gap(),
                        )
                    if selected and self._sized:
                        self._follow.follow(node.id)
                finally:
                    if bright:
                        imgui.pop_style_color()
            if not hung:
                # The outdent moves every stem, but a text layer's row has only
                # its own: Text Layers is Overlay's last page.
                _draw_nav_tree_lines(rails, left_x - outdent, left_x + indent)
            if node.toggles:
                self._draw_toggles(node, row_right_x, span)
            if node.closed_marks:
                self._draw_closed_marks(node, row_right_x, span)
            if node.draggable:
                self._draw_drag_handle(node, text_pos.x, span, text_color)
            twisty_clicked = twisty is not None and _draw_nav_twisty(
                node, twisty, selected, twisty_x, span
            )
            if twisty_clicked:
                self._opened_by_click = None
                self.toggle_expanded(node.id)
            elif clicked or double_pressed:
                self._label_click(node, clicked, double_pressed)
        finally:
            if indent:
                imgui.unindent(indent)

    def _label_click(
        self, node: NavNode, clicked: bool, double_pressed: bool
    ) -> None:
        follow = self._ctx.controls.navigator_follow
        if follow.following:
            # A click opens the row; only the twisty and Left close one.
            if clicked:
                self._ctx.controls.navigator.select(node.id)
                if follow.apply():
                    pos = imgui.get_mouse_pos()
                    self._moving_click = (time.monotonic(), pos.x, pos.y)
            return
        outcome = navigator_label_click(
            self._ctx.controls.cfg.editor.navigator_expand_click,
            node.id,
            expandable=node.expandable,
            expanded=node.id in self._ctx.controls.shell_focus.nav_expanded,
            clicked=clicked,
            double_pressed=double_pressed,
            opened_by_click=self._opened_by_click,
            swallowing=self._swallow_release == node.id,
        )
        self._opened_by_click = outcome.opened_by_click
        if clicked:
            self._swallow_release = None
        if outcome.swallow_release:
            self._swallow_release = node.id
        if outcome.select:
            self._ctx.controls.navigator.select(node.id)
        if outcome.toggle:
            self.toggle_expanded(node.id)

    def _record_row_rect(self, node_id: str, left_x: float) -> None:
        """Remember the row just drawn, for right-click and Shift+F10."""
        rect = drawn_row_rect(left_x)
        if rect is not None:
            self.row_rects[node_id] = rect

    def _draw_toggles(
        self, node: NavNode, row_right_x: float, band: tuple[float, float]
    ) -> None:
        """Icon buttons at the right of the row just drawn.

        The row selectable allows overlap, so a press here reaches the button
        and not the label. It selects the row but never opens or closes it. A
        blocked toggle has no hover fill, and a press on it only selects.
        """
        descriptor = node_control_descriptor(node.id)
        if descriptor is None and not node.toggles:
            return
        xs = _nav_toggle_xs(node.toggles, row_right_x)
        for owned in node.toggles:
            toggle = owned
            if owned.owner is not None and self._view_state is not None:
                track = self._view_state.tracks.get(node.slot or "")
                if track is not None:
                    toggle = live_layer_toggle(owned, track.visible)
            pressed = icon_button(
                f"##nav-toggle-{node.id}-{toggle.id}",
                navigator_toggle_glyph(toggle),
                xs[toggle.id],
                band,
                color=navigator_toggle_color(toggle),
                fill=navigator_toggle_fill(toggle),
                edge=navigator_toggle_edge(toggle),
                # A blocked toggle keeps its state readable at half strength.
                fill_alpha=0.5 if toggle.blocked else 1.0,
                enabled=not toggle.blocked,
                inert=toggle.inert,
                tooltip=lambda toggle=toggle: navigator_toggle_tooltip(toggle),
            ).pressed
            if pressed:
                self._ctx.controls.navigator.select_row(node.id)
                self._ctx.controls.navigator_follow.skip()
                if toggle.blocked:
                    continue
                if toggle.id == TOGGLE_ADD:
                    command_id = (
                        "overlay.add_text_layer"
                        if node.id == TEXT_LAYERS_ID
                        else "layers.add"
                    )
                    command_by_id(command_id).run(self._ctx.controls)
                else:
                    activate_header_toggle(self._ctx.controls, toggle.id, descriptor)

    def _draw_closed_marks(
        self, node: NavNode, row_right_x: float, band: tuple[float, float]
    ) -> None:
        """Icons for the layers a closed Layers row hides. A press acts on the
        layer. Add has the solo column, so solo sits in the on/off one."""
        xs = _nav_toggle_xs(node.closed_marks, row_right_x)
        xs[TOGGLE_SOLO] = xs[TOGGLE_ENABLED]
        for mark in node.closed_marks:
            assert mark.slot is not None
            descriptor = node_control_descriptor(layer_node_id(mark.slot))
            if descriptor is None:
                continue
            if icon_button(
                f"##nav-closed-{node.id}-{mark.id}",
                navigator_toggle_glyph(mark),
                xs[mark.id],
                band,
                color=navigator_toggle_color(mark),
                fill=navigator_toggle_fill(mark),
                edge=navigator_toggle_edge(mark),
                tooltip=lambda mark=mark: mark.detail,
            ).pressed:
                activate_header_toggle(self._ctx.controls, mark.id, descriptor)

    def toggle_expanded(self, node_id: str) -> None:
        focus = self._ctx.controls.shell_focus
        if node_id not in focus.nav_expanded:
            focus.nav_expanded.add(node_id)
            return
        focus.nav_expanded.discard(node_id)
        visible = tuple(
            node.id
            for node in build_navigator(
                self._ctx.controls.session, focus.nav_expanded
            )
        )
        focus.selected_id = selection_after_nav_collapse(
            visible,
            focus.selected_id,
            node_id,
        )
        # The user closed it, so the tree does not open it again.
        self._ctx.controls.navigator_follow.skip()

    def _is_moving(self, node: NavNode) -> bool:
        controls = self._ctx.controls
        layer_id = text_layer_id_of(overlay_item_of(node.id))
        if layer_id is not None:
            return layer_id == controls.overlays.text_layers.move_mode_layer
        return (
            node.slot is not None
            and node.slot == controls.layer_lifecycle.move_mode_slot
        )

    def _fit_label(self, node: NavNode, lead: str, label: str) -> str:
        """*label* cut to end before the icons of the row about to be drawn."""
        x = imgui.get_cursor_screen_pos().x
        right_x = x + imgui.get_content_region_avail().x
        xs = _nav_toggle_xs(node.toggles, right_x)
        room = min(xs[toggle.id] for toggle in node.toggles) - icon_gap() - x
        room -= imgui.calc_text_size(lead).x
        if node.label_value:
            room -= imgui.calc_text_size(f": {node.label_value}").x + icon_gap()
        return fit_text_to_width(ImguiTextSizer(), label, max(0, int(room)))

    def _draw_drag_handle(
        self,
        node: NavNode,
        x: float,
        span: tuple[float, float],
        text_color: tuple[int, int, int],
    ) -> None:
        controls = self._ctx.controls
        layer_id = text_layer_id_of(overlay_item_of(node.id))
        if layer_id is not None:
            kind, slot = DRAG_TEXT, layer_id
            order = [layer.id for layer in controls.session.overlays.text_layers]
        else:
            kind, slot = DRAG_LAYER, node.slot
            order = controls.session.layer_z_order
        if slot is None or slot not in order:
            return
        index = order.index(slot)
        if self._row_drag.draw_handle(
            f"##drag-{kind}-{slot}",
            x,
            span,
            blocked=node.drag_blocked,
            lead=drag_glyph_lead(),
            text=nav_handle_text(node),
            text_color=text_color,
        ):
            self._row_drag.begin(kind, slot, index)
            self._ctx.controls.navigator.select_row(node.id)
        drag = self._row_drag.gesture
        if drag is not None and drag.kind == kind:
            drag.record_span(index, *span)
