"""The selected item's box over the preview: its outline, handles, and drags.

Drawn by the shell, never into the content frame, so it cannot show in a render
or a grabbed still. ``PlacementControls`` holds the box and its edits.
"""

from __future__ import annotations

from collections.abc import Callable

from imgui_bundle import imgui

from cleave.gl_fit import present_dest_rect
from cleave.placement import Handle, Placement
from cleave.viz.overlay_items import text_layer_id_of
from cleave.viz.placement_controls import PlacementTarget
from cleave.viz.pointer_cursor import PointerShape
from cleave.viz.row_kinds import RowKind
from cleave.viz.shell_context import ShellContext
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_layout import SPLITTER_HIT_PX, Rect
from cleave.viz.shell_widgets import packed_color, rect_has_point
from cleave.viz.text_layer_controls import text_layer_placement_key
from cleave.viz.theme import palette, ui_chrome_px

FloatRect = tuple[float, float, float, float]

_HANDLE_PX = 8.0

# How far either side of an edge or corner a press takes hold of it.
_GRAB_PX = 6.0
_LINE_PX = 1.5
# Dark under-stroke on each side of a line, so it shows on any picture.
_BACKING_PX = 1.0
# A press moves the box only once the pointer has gone this far, so a click
# that focuses the preview leaves it alone.
_DRAG_START_PX = 3.0
_SNAP_PX = 8.0
# Rows that style the edge the outline would cover.
_EDGE_ROWS = frozenset(
    (RowKind.TEXT_LAYER_BORDER_WIDTH, RowKind.TEXT_LAYER_BORDER_COLOUR)
)


def box_rect(box: Placement, frame: FloatRect) -> FloatRect:
    """*box* in window pixels, for a frame drawn at *frame*."""
    x, y, w, h = frame
    return (
        x + (box.x - box.width / 2) * w,
        y + (box.y - box.height / 2) * h,
        box.width * w,
        box.height * h,
    )


def reachable_rect(rect: FloatRect, preview: Rect, inset: float) -> FloatRect:
    """The part of *rect* on *preview*, less *inset* at its edges.

    Handles sit here, so a box that fills the frame or hangs off it keeps them
    all in reach and clear of the splitters.
    """
    px, py, pw, ph = preview
    left = max(rect[0], px + inset)
    top = max(rect[1], py + inset)
    right = min(rect[0] + rect[2], px + pw - inset)
    bottom = min(rect[1] + rect[3], py + ph - inset)
    return (left, top, max(0.0, right - left), max(0.0, bottom - top))


def handle_point(rect: FloatRect, handle: Handle) -> tuple[float, float]:
    x, y, w, h = rect
    return (x + w * (handle.x + 1) / 2, y + h * (handle.y + 1) / 2)


def _edge_at(pos: float, start: float, size: float, grab: float) -> int | None:
    """-1 at the near edge, 1 at the far one, 0 between, None outside."""
    if not start - grab <= pos <= start + size + grab:
        return None
    # A small box keeps its middle half free to move by.
    inner = min(grab, size / 4)
    if pos < start + inner:
        return -1
    if pos > start + size - inner:
        return 1
    return 0


def handle_at(rect: FloatRect, x: float, y: float, grab: float) -> Handle | None:
    """What a press at (*x*, *y*) holds: an edge, a corner, or ``Handle(0, 0)``
    for the box itself. None outside it. An edge holds along its whole length."""
    across = _edge_at(x, rect[0], rect[2], grab)
    down = _edge_at(y, rect[1], rect[3], grab)
    if across is None or down is None:
        return None
    return Handle(across, down)


def _pointer_for(handle: Handle | None) -> PointerShape:
    if handle is None or handle == Handle(0, 0):
        return PointerShape.MOVE
    if handle.corner:
        return (
            PointerShape.RESIZE_NWSE
            if handle.x == handle.y
            else PointerShape.RESIZE_NESW
        )
    return PointerShape.RESIZE_EW if handle.x else PointerShape.RESIZE_NS


class ShellPlacement:
    """Draws the box and routes the pointer to it."""

    def __init__(
        self,
        context: ShellContext,
        snap_bypassed: Callable[[], bool] = lambda: False,
    ) -> None:
        self._ctx = context
        self._snap_bypassed = snap_bypassed
        self._down = (0.0, 0.0)
        self._pointer = (0.0, 0.0)
        # True once the held pointer has moved far enough to be a drag.
        self._moved = False

    @property
    def dragging(self) -> bool:
        return self._ctx.controls.placement.dragging

    @property
    def ignoring_snap(self) -> bool:
        """True while a drag has the snap bypass key held."""
        return self.dragging and self._snap_bypassed()

    def _frame(self) -> FloatRect | None:
        """Where the picture is drawn, as ``present_content`` fits it."""
        layout = self._ctx.layout
        if layout is None:
            return None
        content = self._ctx.controls.visualiser_resolution.applied_size
        return present_dest_rect(layout.visualiser, 0, 0, *content)

    def _hit(self, x: float, y: float, *, locked: bool = False) -> Handle | None:
        """What a press here would hold. A locked box has nothing to hold, but
        with *locked* counts too, to say so."""
        layout = self._ctx.layout
        target = self._ctx.controls.placement.target()
        if target is None or layout is None or (target.locked and not locked):
            return None
        frame = self._frame()
        if frame is None or not rect_has_point(layout.visualiser, x, y):
            return None
        rect = reachable_rect(
            box_rect(target.box(), frame), layout.visualiser, _edge_inset()
        )
        held = handle_at(rect, x, y, ui_chrome_px(_GRAB_PX))
        return held if held is None or held in target.handles else Handle(0, 0)

    def press(self, x: float, y: float) -> bool:
        """Take hold of the box under the pointer. False when there is none."""
        held = self._hit(x, y, locked=True)
        if held is None:
            return False
        controls = self._ctx.controls
        # A click elsewhere keeps an open text field's value. Do it now, so
        # a typed position is the one the drag starts from.
        if controls.inline_edit.text_target is not None:
            controls.inline_edit.finish()
        self._down = self._pointer = (x, y)
        self._moved = False
        return controls.placement.begin_drag(None if held == Handle(0, 0) else held)

    def motion(self, x: float, y: float) -> None:
        if not self.dragging:
            return
        self._pointer = (x, y)
        if not self._moved:
            gone = max(abs(x - self._down[0]), abs(y - self._down[1]))
            if gone < ui_chrome_px(_DRAG_START_PX):
                return
            self._moved = True
        self._update()

    def _update(self) -> None:
        frame = self._frame()
        if frame is None:
            return
        _x, _y, width, height = frame
        near = ui_chrome_px(_SNAP_PX)
        self._ctx.controls.placement.drag_by(
            (self._pointer[0] - self._down[0]) / width,
            (self._pointer[1] - self._down[1]) / height,
            frame_aspect=width / height,
            near=None if self._snap_bypassed() else (near / width, near / height),
        )

    def release(self) -> None:
        self._ctx.controls.placement.end_drag()

    def cancel(self) -> None:
        """Drop a held drag and put the box back."""
        self._ctx.controls.placement.cancel_drag()

    def tick(self) -> None:
        """Follow the snap bypass key while the pointer rests, and drop a drag
        when a dialog or Play full screen takes the window."""
        if not self.dragging:
            return
        if self._ctx.modal_has_pointer() or self._ctx.controls.window.play_fullscreen:
            self.cancel()
        elif self._moved:
            self._update()

    def pointer_shape(self, x: float, y: float) -> PointerShape | None:
        """The shape for the held handle, else for what a press here would hold."""
        if self.dragging:
            return _pointer_for(self._ctx.controls.placement.drag_handle)
        held = None if imgui.is_any_mouse_down() else self._hit(x, y)
        return None if held is None else _pointer_for(held)

    def _shows_bare_edge(self, target: PlacementTarget) -> bool:
        """True while a text layer's border is being set, so its outline and
        handles stay off it. Pointing at the text brings them back."""
        focus = self._ctx.controls.shell_focus
        cursor = focus.inspector_cursor
        if (
            focus.region is not ShellRegion.INSPECTOR
            or cursor is None
            or cursor.kind not in _EDGE_ROWS
            or cursor.text_layer is None
            or target.key != text_layer_placement_key(
                text_layer_id_of(cursor.text_layer) or ""
            )
            or self.dragging
            or self._ctx.controls.placement_grid.is_open
        ):
            return False
        # Not a pointer on the colour picker, or dragging in it, over the text.
        if (
            self._ctx.input_blocked()
            or imgui.is_any_mouse_down()
            or imgui.is_window_hovered(imgui.HoveredFlags_.any_window)
        ):
            return True
        mouse = imgui.get_mouse_pos()
        return self._hit(float(mouse.x), float(mouse.y)) is None

    def draw(self) -> None:
        """Outline, handles, and guides, over the picture and under every window.

        A second outline shows where the placement grid's highlighted square
        would put the box. Nothing draws on text whose border is being set.
        """
        controls = self._ctx.controls.placement
        layout = self._ctx.layout
        target = controls.target()
        if target is None or layout is None or self._shows_bare_edge(target):
            return
        frame = self._frame()
        if frame is None:
            return
        colors = palette()
        px, py, pw, ph = layout.visualiser
        draw = imgui.get_background_draw_list()
        draw.push_clip_rect(
            imgui.ImVec2(px, py), imgui.ImVec2(px + pw, py + ph), False
        )
        try:
            self._draw_guides(draw, frame)
            rect = box_rect(target.box(), frame)
            ghost = self._ctx.controls.placement_grid.preview_box()
            if ghost is not None:
                stroke_rect(draw, box_rect(ghost, frame), colors.hover)
            locked = target.locked
            stroke_rect(draw, rect, colors.locked if locked else colors.panel_focus_edge)
            if not locked:
                mouse = imgui.get_mouse_pos()
                shown = reachable_rect(rect, layout.visualiser, _edge_inset())
                self._draw_handles(
                    draw, target.handles, shown, float(mouse.x), float(mouse.y)
                )
        finally:
            draw.pop_clip_rect()

    def _draw_handles(
        self,
        draw: imgui.ImDrawList,
        handles: tuple[Handle, ...],
        rect: FloatRect,
        x: float,
        y: float,
    ) -> None:
        size = ui_chrome_px(_HANDLE_PX)
        if self.dragging:
            lit = self._ctx.controls.placement.drag_handle
        elif self._ctx.input_blocked():
            lit = None
        else:
            lit = self._hit(x, y)
        colors = palette()
        for handle in handles:
            # A side too short for three handles keeps its corners. The side
            # still drags, by its edge.
            if not handle.corner and (rect[2] if handle.y else rect[3]) < size * 4:
                continue
            cx, cy = handle_point(rect, handle)
            half = size / 2
            _fill_rect(draw, cx, cy, half + ui_chrome_px(_BACKING_PX), colors.surface_bg)
            color = colors.hover if handle == lit else colors.panel_focus_edge
            _fill_rect(draw, cx, cy, half, color)

    def _draw_guides(self, draw: imgui.ImDrawList, frame: FloatRect) -> None:
        guides = self._ctx.controls.placement.guides
        if guides is None:
            return
        x, y, w, h = frame
        for share in guides.guide_xs:
            _stroke_line(draw, (x + share * w, y), (x + share * w, y + h))
        for share in guides.guide_ys:
            _stroke_line(draw, (x, y + share * h), (x + w, y + share * h))


def _edge_inset() -> float:
    """Gap from the preview's edge to a handle's middle, clear of the splitters."""
    return SPLITTER_HIT_PX / 2 + ui_chrome_px(_HANDLE_PX) / 2


def stroke_rect(
    draw: imgui.ImDrawList, rect: FloatRect, color: tuple[int, int, int]
) -> None:
    """Outline centred on *rect*, from filled edges: ImGui strokes a rectangle
    to one side, which would hide half the backing."""
    x0, y0 = round(rect[0]), round(rect[1])
    x1, y1 = round(rect[0] + rect[2]), round(rect[1] + rect[3])
    half = max(1.0, round(ui_chrome_px(_LINE_PX) / 2))
    backing = half + max(1.0, round(ui_chrome_px(_BACKING_PX)))
    for reach, role in ((backing, palette().surface_bg), (half, color)):
        packed = packed_color(role)
        for left, top, right, bottom in (
            (x0, y0, x1, y0),
            (x0, y1, x1, y1),
            (x0, y0, x0, y1),
            (x1, y0, x1, y1),
        ):
            draw.add_rect_filled(
                imgui.ImVec2(left - reach, top - reach),
                imgui.ImVec2(right + reach, bottom + reach),
                packed,
            )


def _stroke_line(
    draw: imgui.ImDrawList, start: tuple[float, float], end: tuple[float, float]
) -> None:
    line = ui_chrome_px(_LINE_PX)
    backing = line + 2 * ui_chrome_px(_BACKING_PX)
    a, b = imgui.ImVec2(*start), imgui.ImVec2(*end)
    draw.add_line(a, b, packed_color(palette().surface_bg), backing)
    draw.add_line(a, b, packed_color(palette().highlight), line)


def _fill_rect(
    draw: imgui.ImDrawList, cx: float, cy: float, half: float, color: tuple[int, int, int]
) -> None:
    draw.add_rect_filled(
        imgui.ImVec2(cx - half, cy - half),
        imgui.ImVec2(cx + half, cy + half),
        packed_color(color),
    )
