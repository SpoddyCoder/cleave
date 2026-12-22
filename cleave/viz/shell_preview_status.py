"""What the shell draws over the preview's top edge: toasts and the frame rate."""

from __future__ import annotations

from dataclasses import dataclass

from imgui_bundle import imgui

from cleave.viz.frame_rate import format_fps_value
from cleave.viz.imgui_theme import floating_surface, rgba, row_band_side
from cleave.viz.panel_notification import (
    attention_scroll_hold_sec,
    attention_scroll_offset,
    attention_scroll_sec,
    notification_attention,
    PanelNotificationActive,
)
from cleave.viz.pointer_cursor import PointerShape, request_pointer
from cleave.viz.shell_layout import Rect
from cleave.viz.shell_widgets import packed_color, rect_has_point, swipe_fill
from cleave.viz.shell_windows import SHELL_FLAGS
from cleave.viz.theme import palette, ui_chrome_px

_TOAST_WINDOW = "##shell-toast"
_FPS_WINDOW = "##shell-fps"
# Gap from the preview's edges to a toast or the frame rate.
_INSET_PX = 8.0
# Room a toast always gets. Over a narrower preview it spills onto the panels.
_TOAST_MIN_ROOM_PX = 360.0
_TOAST_BORDER_PX = 1.0
_FPS_BACKING_ALPHA = 0.7
# The readout holds this width, so it does not jitter as the number changes.
_FPS_TEMPLATE = "000 FPS"


def fps_text(fps: float | None) -> str:
    """Frame-rate label, with a dash until the rate is measured."""
    return f"{format_fps_value(fps) if fps is not None else '—'} FPS"


@dataclass(frozen=True)
class Toast:
    """One warning or error line drawn over the top of the preview.

    A timed warning uses ``highlight``. A persistent error uses
    ``error_notification``.
    """

    text: str
    accent: tuple[int, int, int]
    elapsed_sec: float


def active_toast(active: PanelNotificationActive) -> Toast | None:
    """The line to show, or None when nothing is up.

    A timed warning wins when both lines are active, so a new toast is not
    hidden behind a pinned error. The error returns once the warning clears.
    """
    if active.message:
        return Toast(active.message, palette().highlight, active.elapsed_sec)
    if active.persistent_message:
        return Toast(
            active.persistent_message,
            palette().error_notification,
            active.persistent_elapsed_sec,
        )
    return None


def toast_span(
    want_w: float,
    preview_x: float,
    preview_w: float,
    display_w: float,
    inset: float,
    min_room: float,
) -> tuple[float, float]:
    """Toast x and width: centred on the preview, inside the window.

    The toast fits between the preview's edges less *inset*, or in *min_room*
    when the preview is narrower than that. A toast wider than its room fills
    it.
    """
    room = min(max(preview_w - inset * 2.0, min_room), display_w - inset * 2.0)
    width = max(0.0, min(want_w, room))
    x = preview_x + (preview_w - width) * 0.5
    x = max(inset, min(x, display_w - inset - width))
    return float(round(x)), float(round(width))


def fps_rect(preview: Rect, width: float, height: float, inset: float) -> Rect | None:
    """Frame-rate box in the preview's top right corner, None when it does not fit."""
    x, y, w, h = preview
    if width + inset * 2.0 > w or height + inset * 2.0 > h:
        return None
    return (
        int(round(x + w - inset - width)),
        int(round(y + inset)),
        int(round(width)),
        int(round(height)),
    )


class PreviewStatus:
    """The toast and the frame rate over the preview."""

    def __init__(self) -> None:
        # True on the frame a click landed on the toast.
        self.toast_clicked = False
        self._toast_rect: Rect | None = None

    @property
    def toast_rect(self) -> Rect | None:
        """The toast drawn last frame, or None."""
        return self._toast_rect

    def captures_pointer(self, x: float, y: float) -> bool:
        """True on the toast, which takes a press before what it covers."""
        return self._toast_rect is not None and rect_has_point(self._toast_rect, x, y)

    def draw(
        self,
        preview: Rect,
        *,
        fps: float | None,
        show_fps: bool,
        notice: PanelNotificationActive | None,
    ) -> None:
        """Draw over *preview*, the toast above the frame rate."""
        if show_fps:
            self._draw_fps(preview, fps)
        toast = None if notice is None else active_toast(notice)
        self._toast_rect = None
        if toast is not None and preview[3] > 0:
            self._draw_toast(preview, toast)

    def _draw_fps(self, preview: Rect, fps: float | None) -> None:
        text = fps_text(fps)
        size = imgui.calc_text_size(text)
        space = imgui.calc_text_size(" ").x
        width = max(size.x, imgui.calc_text_size(_FPS_TEMPLATE).x) + space * 2.0
        rect = fps_rect(preview, width, row_band_side(), ui_chrome_px(_INSET_PX))
        if rect is None:
            return
        x, y, w, h = rect
        imgui.push_style_color(
            imgui.Col_.window_bg, rgba(palette().surface_bg, _FPS_BACKING_ALPHA)
        )
        try:
            _begin(_FPS_WINDOW, rect, 0.0, int(imgui.WindowFlags_.no_inputs))
        finally:
            imgui.pop_style_color()
        try:
            draw = imgui.get_window_draw_list()
            draw.push_clip_rect(imgui.ImVec2(x, y), imgui.ImVec2(x + w, y + h), False)
            try:
                draw.add_text(
                    imgui.ImVec2(x + w - space - size.x, y + round((h - size.y) * 0.5)),
                    packed_color(palette().value),
                    text,
                )
            finally:
                draw.pop_clip_rect()
        finally:
            imgui.end()

    def _draw_toast(self, preview: Rect, toast: Toast) -> None:
        """The message on a solid backing, with the accent swipe across it.

        A message too long for its room waits, scrolls to its last words,
        pauses, then snaps back to its start; the accent bar holds for as long
        as that takes. Dark text is used only while the bar covers the message.
        """
        text_size = imgui.calc_text_size(toast.text)
        space = imgui.calc_text_size(" ").x
        inset = ui_chrome_px(_INSET_PX)
        x, w = toast_span(
            text_size.x + space * 2.0,
            float(preview[0]),
            float(preview[2]),
            float(imgui.get_io().display_size.x),
            inset,
            ui_chrome_px(_TOAST_MIN_ROOM_PX),
        )
        if w <= space * 2.0:
            return
        y = float(round(preview[1] + inset))
        h = float(round(row_band_side() + space))
        rect = (int(x), int(y), int(w), int(h))
        self._toast_rect = rect
        with floating_surface():
            _begin(_TOAST_WINDOW, rect, _TOAST_BORDER_PX)
            try:
                if imgui.is_window_hovered():
                    request_pointer(PointerShape.HAND)
                    if imgui.is_mouse_clicked(0):
                        self.toast_clicked = True
                self._paint_toast(toast, x, y, w, h, text_size, space)
            finally:
                imgui.end()

    def _paint_toast(
        self,
        toast: Toast,
        x: float,
        y: float,
        w: float,
        h: float,
        text_size: imgui.ImVec2,
        space: float,
    ) -> None:
        text_room = max(0.0, w - space * 2.0)
        overflow = text_size.x - text_room
        # Rounding the box can leave the text a fraction of a pixel over.
        if overflow < 1.0:
            overflow = 0.0
        scroll_sec = attention_scroll_sec(overflow, space)
        attention = notification_attention(
            toast.elapsed_sec, hold_sec=attention_scroll_hold_sec(scroll_sec)
        )
        fill = swipe_fill(w, attention.fill_progress, from_left=attention.fill_from_left)
        draw = imgui.get_window_draw_list()
        role = toast.accent
        if fill is not None:
            fill_x, fill_w = fill
            draw.push_clip_rect(imgui.ImVec2(x, y), imgui.ImVec2(x + w, y + h), False)
            try:
                draw.add_rect_filled(
                    imgui.ImVec2(x + fill_x, y),
                    imgui.ImVec2(x + fill_x + fill_w, y + h),
                    packed_color(toast.accent),
                )
            finally:
                draw.pop_clip_rect()
            if attention.text_on_fill and fill_x <= w * 0.5 < fill_x + fill_w:
                role = palette().notification_on_fill
        if overflow > 0.0:
            text_x = x + space - attention_scroll_offset(
                toast.elapsed_sec, overflow, scroll_sec
            )
        else:
            text_x = x + (w - text_size.x) * 0.5
        draw.push_clip_rect(
            imgui.ImVec2(x + space, y),
            imgui.ImVec2(x + space + text_room + 1.0, y + h),
            False,
        )
        try:
            draw.add_text(
                imgui.ImVec2(text_x, y + round((h - text_size.y) * 0.5)),
                packed_color(role),
                toast.text,
            )
        finally:
            draw.pop_clip_rect()


def _begin(name: str, rect: Rect, border: float, flags: int = 0) -> None:
    """Open a window at *rect* above the panels. Menus begin later and cover it."""
    x, y, w, h = rect
    imgui.set_next_window_pos(imgui.ImVec2(float(x), float(y)), imgui.Cond_.always)
    imgui.set_next_window_size(imgui.ImVec2(float(w), float(h)), imgui.Cond_.always)
    imgui.push_style_var(imgui.StyleVar_.window_border_size, border)
    try:
        imgui.begin(name, None, SHELL_FLAGS | flags)
    finally:
        imgui.pop_style_var()
    imgui.internal.bring_window_to_display_front(imgui.internal.get_current_window())
