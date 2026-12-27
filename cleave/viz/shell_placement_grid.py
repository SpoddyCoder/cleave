"""Draws the placement grid under its title icon and routes the pointer to it."""

from __future__ import annotations

from imgui_bundle import imgui

from cleave.placement import PLACEMENT_SPOTS
from cleave.viz.button_paint import (
    ButtonState,
    ButtonTone,
    button_text_role,
    paint_button,
)
from cleave.viz.menu_rows import FittedWindow
from cleave.viz.placement_grid import FILL, GRID_COLUMNS, GridChoice, PlacementGrid
from cleave.viz.pointer_cursor import PointerShape, request_pointer
from cleave.viz.shell_context import ShellContext
from cleave.viz.shell_layout import Rect
from cleave.viz.shell_placement import FloatRect, box_rect, stroke_rect
from cleave.viz.shell_widgets import packed_color
from cleave.viz.theme import palette, ui_chrome_px
from cleave.viz.tooltips import show_tooltip

_FILL_LABEL = "Full frame"
_NO_ROOM_HINT = "The box fills the frame this way. Make it smaller to move it"
# The grid has the frame's shape: its longer side, and the least its shorter one can be.
_LONG_SIDE_PX = 168.0
_SHORT_SIDE_PX = 72.0
_CELL_GAP_PX = 2.0


def grid_size(frame_width: int, frame_height: int) -> tuple[float, float]:
    """The nine squares' width and height together, before the UI scale."""
    longest = max(frame_width, frame_height, 1)
    return (
        max(_SHORT_SIDE_PX, _LONG_SIDE_PX * frame_width / longest),
        max(_SHORT_SIDE_PX, _LONG_SIDE_PX * frame_height / longest),
    )


def cell_rects(
    frame: FloatRect, gap: float, fill_height: float
) -> dict[GridChoice, FloatRect]:
    """Each square's box over *frame*, and Full frame's under it unless
    *fill_height* is 0."""
    x, y, w, h = frame
    cell_w = (w - gap * (GRID_COLUMNS - 1)) / GRID_COLUMNS
    cell_h = (h - gap * (GRID_COLUMNS - 1)) / GRID_COLUMNS
    rects: dict[GridChoice, FloatRect] = {}
    for index, spot in enumerate(PLACEMENT_SPOTS):
        left = x + (index % GRID_COLUMNS) * (cell_w + gap)
        top = y + (index // GRID_COLUMNS) * (cell_h + gap)
        rects[spot] = (left, top, cell_w, cell_h)
    if fill_height > 0:
        rects[FILL] = (x, y + h + gap * 2, w, fill_height)
    return rects


def grid_origin(
    button: Rect, size: tuple[float, float], display: tuple[float, float]
) -> tuple[float, float]:
    """Top-left for a popover of *size* under *button*, right edges level.

    It opens above when there is no room below, so the button stays in view.
    """
    bx, by, bw, bh = button
    width, height = size
    x = max(0.0, min(float(bx + bw) - width, display[0] - width))
    y = float(by + bh)
    if y + height > display[1]:
        y = max(0.0, float(by) - height)
    return (x, y)


def _choice_at(
    rects: dict[GridChoice, FloatRect], x: float, y: float
) -> GridChoice | None:
    for choice, (left, top, width, height) in rects.items():
        if left <= x < left + width and top <= y < top + height:
            return choice
    return None


class PlacementGridSurface:
    """The open grid as a top-layer window. Non-modal, like a context menu."""

    modal = False

    def __init__(self, context: ShellContext) -> None:
        self._ctx = context
        self._window = FittedWindow("##placement-grid")
        self._last_hovered: GridChoice | None = None
        # What the held press last picked. Only a press on a square slides on
        # to others, so a slide off the grid never fills the frame.
        self._held: GridChoice | None = None
        # The squares' boxes in the last draw.
        self.rects: dict[GridChoice, FloatRect] = {}

    @property
    def _grid(self) -> PlacementGrid:
        return self._ctx.controls.placement_grid

    def draw(self) -> Rect:
        grid = self._grid
        button = grid.button_rect
        if not grid.is_open or button is None:
            self._window.forget()
            self._held = None
            return (0, 0, 0, 0)
        with self._window.begin(
            grid.generation, lambda size, display: grid_origin(button, size, display)
        ) as (visible, measuring, rect):
            if visible:
                self._draw_body(grid, measuring)
        return rect

    def _draw_body(self, grid: PlacementGrid, measuring: bool) -> None:
        start = imgui.get_cursor_screen_pos()
        resolution = self._ctx.controls.session.project.resolution
        width, height = (
            round(ui_chrome_px(side))
            for side in grid_size(resolution.width, resolution.height)
        )
        fill_h = 0.0
        if grid.can_fill_frame:
            fill_h = (
                imgui.get_text_line_height() + imgui.get_style().frame_padding.y * 2
            )
        frame = (float(start.x), float(start.y), float(width), float(height))
        rects = cell_rects(frame, round(ui_chrome_px(_CELL_GAP_PX)), fill_h)
        self.rects = rects
        bottom = max(top + h for _x, top, _w, h in rects.values())
        imgui.invisible_button("##placement-spots", imgui.ImVec2(width, bottom - start.y))
        if measuring:
            self._last_hovered = self._held = None
        else:
            self._track_pointer(grid, rects)
        self._paint(grid, frame, rects)

    def _track_pointer(
        self, grid: PlacementGrid, rects: dict[GridChoice, FloatRect]
    ) -> None:
        mouse = imgui.get_mouse_pos()
        held = imgui.is_item_active()
        over = imgui.is_item_hovered() or held
        choice = _choice_at(rects, float(mouse.x), float(mouse.y)) if over else None
        live = choice is not None and choice in grid.live_choices()
        if choice != self._last_hovered:
            # Only a move takes the highlight, so a resting pointer does not
            # fight the arrow keys.
            self._last_hovered = choice
            grid.highlight = choice if live else None
        if imgui.is_item_activated():
            self._held = choice
            if live:
                grid.pick(choice)
        elif not held:
            if self._held is not None:
                grid.release()
            self._held = None
        elif live and self._held not in (None, FILL, choice) and choice != FILL:
            self._held = choice
            grid.pick(choice)
        if live:
            request_pointer(PointerShape.HAND)
        elif choice is not None:
            show_tooltip(_NO_ROOM_HINT)

    def _paint(
        self,
        grid: PlacementGrid,
        frame: FloatRect,
        rects: dict[GridChoice, FloatRect],
    ) -> None:
        draw = imgui.get_window_draw_list()
        colors = palette()
        live, current = grid.live_choices(), grid.current()
        for choice, rect in rects.items():
            tone, state = ButtonTone.PLAIN, ButtonState.REST
            if choice not in live:
                tone = ButtonTone.OFF
            elif choice == current:
                tone = ButtonTone.PRIMARY
            if choice in live and choice == grid.highlight:
                held = choice == self._held
                state = ButtonState.PRESSED if held else ButtonState.HOVER
            paint_button(draw, rect, tone, state)
            if choice == FILL:
                size = imgui.calc_text_size(_FILL_LABEL)
                x, y, w, h = rect
                draw.add_text(
                    imgui.ImVec2(round(x + (w - size.x) / 2), round(y + (h - size.y) / 2)),
                    packed_color(button_text_role(tone, state) or colors.value),
                    _FILL_LABEL,
                )
        box = grid.box()
        if box is None:
            return
        x, y, w, h = frame
        draw.push_clip_rect(imgui.ImVec2(x, y), imgui.ImVec2(x + w, y + h), True)
        try:
            stroke_rect(draw, box_rect(box, frame), colors.panel_focus_edge)
        finally:
            draw.pop_clip_rect()
