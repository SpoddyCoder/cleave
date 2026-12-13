"""Windows drawn above the shell: a modal scrim, then each pushed surface.

A lifted shell window (the help column while a form shows its help) is raised
between the scrim and the surfaces.

``draw`` records the rects it submitted. Hit testing reads that record on
the next frame. ``empty`` is this frame's push list, not the record.
"""

from __future__ import annotations

from typing import Protocol

from imgui_bundle import imgui

from cleave.viz.imgui_theme import floating_surface, heading_font, rgba
from cleave.viz.info_panel import InfoPanelViewState
from cleave.viz.theme import palette
from cleave.viz.title_bar import paint_title_bar

Rect = tuple[int, int, int, int]

_SCRIM_WINDOW = "##top-scrim"
_INFO_WINDOW = "##info-panel"
_FLASH_WINDOW = "##calibration-flash"
_SCRIM_FLAGS = (
    int(imgui.WindowFlags_.no_title_bar)
    | int(imgui.WindowFlags_.no_resize)
    | int(imgui.WindowFlags_.no_move)
    | int(imgui.WindowFlags_.no_saved_settings)
    | int(imgui.WindowFlags_.no_focus_on_appearing)
    | int(imgui.WindowFlags_.no_nav)
    | int(imgui.WindowFlags_.no_bring_to_front_on_focus)
    | int(imgui.WindowFlags_.no_scrollbar)
    | int(imgui.WindowFlags_.no_scroll_with_mouse)
)
_INFO_FLAGS = (
    int(imgui.WindowFlags_.no_title_bar)
    | int(imgui.WindowFlags_.no_resize)
    | int(imgui.WindowFlags_.no_move)
    | int(imgui.WindowFlags_.always_auto_resize)
    | int(imgui.WindowFlags_.no_saved_settings)
    | int(imgui.WindowFlags_.no_focus_on_appearing)
    | int(imgui.WindowFlags_.no_nav)
    | int(imgui.WindowFlags_.no_bring_to_front_on_focus)
)

_FLASH_FLAGS = (
    _SCRIM_FLAGS
    | int(imgui.WindowFlags_.no_inputs)
    | int(imgui.WindowFlags_.no_background)
)


class TopLayerSurface(Protocol):
    modal: bool

    def draw(self) -> Rect:
        """Open one window and return its rect in pixels."""


def _raise(name: str) -> None:
    imgui.internal.bring_window_to_display_front(
        imgui.internal.find_window_by_name(name)
    )


def _current_rect() -> Rect:
    pos = imgui.get_window_pos()
    size = imgui.get_window_size()
    return (int(pos.x), int(pos.y), max(0, int(size.x)), max(0, int(size.y)))


def _contains(rect: Rect, x: float, y: float) -> bool:
    rx, ry, rw, rh = rect
    return rw > 0 and rh > 0 and rx <= x < rx + rw and ry <= y < ry + rh


def _style_color(slot: imgui.Col_) -> imgui.ImVec4:
    color = imgui.get_style().color_(slot)
    return imgui.ImVec4(color.x, color.y, color.z, color.w)


def _draw_scrim() -> Rect:
    display = imgui.get_io().display_size
    imgui.set_next_window_pos(imgui.ImVec2(0.0, 0.0), imgui.Cond_.always)
    imgui.set_next_window_size(
        imgui.ImVec2(display.x, display.y), imgui.Cond_.always
    )
    imgui.push_style_color(
        imgui.Col_.window_bg,
        _style_color(imgui.Col_.modal_window_dim_bg),
    )
    imgui.push_style_var(imgui.StyleVar_.window_border_size, 0.0)
    try:
        imgui.begin(_SCRIM_WINDOW, None, _SCRIM_FLAGS)
        try:
            _raise(_SCRIM_WINDOW)
            return _current_rect()
        finally:
            imgui.end()
    finally:
        imgui.pop_style_var()
        imgui.pop_style_color()


def _draw_lines(lines: tuple[str, ...], color: tuple[int, int, int]) -> None:
    packed = rgba(color)
    for line in lines:
        imgui.text_colored(packed, line)


def _draw_title(lines: tuple[str, ...]) -> None:
    """Title lines in value on a title bar across the window, from its top border."""
    pos = imgui.get_window_pos()
    size = imgui.get_window_size()
    style = imgui.get_style()
    border = style.window_border_size
    pad_y = style.window_padding.y
    top = imgui.get_cursor_screen_pos().y
    text_h = len(lines) * imgui.get_text_line_height() + max(
        0, len(lines) - 1
    ) * style.item_spacing.y
    draw = imgui.get_window_draw_list()
    draw.push_clip_rect(pos, imgui.ImVec2(pos.x + size.x, pos.y + size.y), False)
    try:
        paint_title_bar(
            draw,
            pos.x + border,
            pos.y + border,
            pos.x + size.x - border,
            top + text_h + max(0.0, pad_y - border),
        )
    finally:
        draw.pop_clip_rect()
    with heading_font():
        _draw_lines(lines, palette().on_accent)
    imgui.dummy(imgui.ImVec2(0.0, max(0.0, pad_y - border)))


class InfoPanelSurface:
    """Centred, auto-sized, non-modal panel. Phase 8 reuses it."""

    modal = False

    def __init__(self, view: InfoPanelViewState) -> None:
        self.view = view

    def draw(self) -> Rect:
        display = imgui.get_io().display_size
        imgui.set_next_window_pos(
            imgui.ImVec2(display.x * 0.5, display.y * 0.5),
            imgui.Cond_.always,
            imgui.ImVec2(0.5, 0.5),
        )
        with floating_surface():
            imgui.begin(_INFO_WINDOW, None, _INFO_FLAGS)
        try:
            _raise(_INFO_WINDOW)
            view = self.view
            if view.title_lines:
                _draw_title(view.title_lines)
            if view.title_lines and view.body_lines:
                imgui.spacing()
            if view.body_lines:
                _draw_lines(view.body_lines, palette().value)
            if view.footer_line is not None:
                if view.title_lines or view.body_lines:
                    imgui.spacing()
                imgui.text_colored(rgba(palette().value), view.footer_line)
            return _current_rect()
        finally:
            imgui.end()


class FlashSurface:
    """Fills the visualiser with the calibration flash, above the scrim.

    Push it before a modal so the dialog stays on top. It takes no pointer.
    """

    modal = False

    def __init__(self, rect: Rect) -> None:
        self.rect = rect

    def draw(self) -> Rect:
        x, y, w, h = self.rect
        imgui.set_next_window_pos(imgui.ImVec2(float(x), float(y)), imgui.Cond_.always)
        imgui.set_next_window_size(
            imgui.ImVec2(float(w), float(h)), imgui.Cond_.always
        )
        imgui.push_style_var(imgui.StyleVar_.window_border_size, 0.0)
        try:
            imgui.begin(_FLASH_WINDOW, None, _FLASH_FLAGS)
            try:
                _raise(_FLASH_WINDOW)
                imgui.get_window_draw_list().add_rect_filled(
                    imgui.ImVec2(float(x), float(y)),
                    imgui.ImVec2(float(x + w), float(y + h)),
                    int(imgui.get_color_u32(rgba(palette().calibration_flash))),
                )
            finally:
                imgui.end()
        finally:
            imgui.pop_style_var()
        return (0, 0, 0, 0)


class TopLayer:
    """Surfaces pushed for this frame, drawn above the shell chrome."""

    def __init__(self) -> None:
        self._pending: list[TopLayerSurface] = []
        self._lifts: list[tuple[str, Rect]] = []
        self._rects: list[Rect] = []
        self._claims: list[Rect] = []
        self._modal = False

    def push(self, surface: TopLayerSurface) -> None:
        self._pending.append(surface)

    def lift(self, window_name: str, rect: Rect) -> None:
        """Keep an already drawn shell window above this frame's scrim.

        A modal still sits above it. The window stays bright and takes the
        pointer, so it scrolls; a press in it does not cancel the modal.
        """
        self._lifts.append((window_name, rect))

    def claim(self, rect: Rect) -> None:
        """Take the pointer in *rect* for a window drawn outside the top layer.

        An inspector choice list draws inside the shell, so a press on it
        must not reach the timeline strip under it.
        """
        self._claims.append(rect)

    def lifted_rects(self) -> tuple[Rect, ...]:
        """Rects lifted this frame. Surfaces read it while ``draw`` runs."""
        return tuple(rect for _name, rect in self._lifts)

    @property
    def empty(self) -> bool:
        """True when nothing has been pushed since the last ``draw``."""
        return not self._pending

    @property
    def modal_active(self) -> bool:
        """True when the last ``draw`` included a modal surface."""
        return self._modal

    def captures_pointer(self, x: float, y: float) -> bool:
        """True when a modal was up, or the point is inside a recorded rect."""
        if self._modal:
            return True
        return any(_contains(rect, x, y) for rect in self._rects)

    def draw(self) -> None:
        """Submit the scrim and each surface, then clear the push list.

        An empty call records no rects and does not open a window, so it is
        safe when no ImGui frame is current.
        """
        pending = self._pending
        modal = any(surface.modal for surface in pending)
        rects: list[Rect] = list(self._claims)
        try:
            if modal:
                rects.append(_draw_scrim())
                for name, _rect in self._lifts:
                    _raise(name)
            for surface in pending:
                rects.append(surface.draw())
        finally:
            self._rects = rects
            self._modal = modal
            self._pending.clear()
            self._lifts.clear()
            self._claims.clear()
