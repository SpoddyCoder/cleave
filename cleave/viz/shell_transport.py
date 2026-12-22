"""The shell's transport: play controls, clock, and bar, at the right of the top row."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pygame
from imgui_bundle import imgui

from cleave.viz.button_paint import (
    button_text_role,
    ButtonState,
    ButtonTone,
    paint_button,
    paint_gloss,
)
from cleave.viz.controls import SEEK_LONG, SEEK_TINY
from cleave.viz.icon_button import FRect, glyph_x, text_box
from cleave.viz.imgui_icon_button import box_button, glyph_drop, paint_hover, text_top
from cleave.viz.imgui_theme import rgba, row_band
from cleave.viz.key_repeat import mod_ctrl, mod_shift
from cleave.viz.material_icons import (
    FAST_FORWARD_GLYPH,
    FAST_REWIND_GLYPH,
    PAUSE_GLYPH,
    PLAY_GLYPH,
)
from cleave.viz.playback import format_mmss
from cleave.viz.pointer_cursor import PointerShape, request_pointer
from cleave.viz.shell_context import ShellContext
from cleave.viz.shell_widgets import (
    InlineField,
    PANEL_BORDER_PX,
    value_drag_steps,
    VALUE_DRAG_THRESHOLD_PX,
)
from cleave.viz.text_edit import TextPointer
from cleave.viz.theme import palette, ui_chrome_px
from cleave.viz.transport_controls import TRANSPORT_STEP_SEC, TransportField

if TYPE_CHECKING:
    from cleave.viz.inline_edit import InlineTextView

_TRANSPORT_GAP = 16.0
# Space between neighbouring transport buttons, and above and below each one.
_BUTTON_GAP = 3.0
_BUTTON_INSET = 2.0
_BAR_PREFIX = "BAR "
# Room kept for the bar number, so the buttons do not move as it grows.
_BAR_TEMPLATE = "BAR 000"


@dataclass(frozen=True)
class TransportReadout:
    """Playback numbers for the shell, which does not read the app.

    ``fps`` shows over the preview, not in the transport.
    """

    paused: bool
    position_sec: float
    duration_sec: float
    bar_text: str
    fps: float | None


@dataclass(frozen=True)
class TransportPart:
    """One piece of transport bar text.

    ``field`` is set on a part the pointer can use. ``gap`` is false on a
    part that runs on from the one before it, such as the clock's duration.
    ``icon`` is drawn before the text, one space apart, centred on its capitals.
    """

    text: str
    color: tuple[int, int, int]
    field: TransportField | None = None
    gap: bool = True
    icon: str = ""

    @property
    def label(self) -> str:
        """Icon and text as laid out, for measuring."""
        if self.icon and self.text:
            return f"{self.icon} {self.text}"
        return self.icon or self.text


def transport_parts(readout: TransportReadout) -> list[TransportPart]:
    """Rewind, play and pause, forward, clock, and bar, all in the value role.

    The buttons are icon-only. Play and pause shows the current state.
    They, play and pause, the current time, and the bar take the pointer. The bar
    has no field when there is no downbeat grid.
    """
    icon = PAUSE_GLYPH if readout.paused else PLAY_GLYPH
    has_bars = readout.bar_text != "—"
    return [
        TransportPart("", palette().value, TransportField.REWIND, icon=FAST_REWIND_GLYPH),
        TransportPart("", palette().value, TransportField.PLAY, gap=False, icon=icon),
        TransportPart(
            "", palette().value, TransportField.FORWARD, gap=False, icon=FAST_FORWARD_GLYPH
        ),
        TransportPart(format_mmss(readout.position_sec), palette().value, TransportField.TIME),
        TransportPart(f"/ {format_mmss(readout.duration_sec)}", palette().value, gap=False),
        TransportPart(
            f"{_BAR_PREFIX}{readout.bar_text}",
            palette().value,
            TransportField.BAR if has_bars else None,
        ),
    ]


# Parts that act on click rather than drag.
_TRANSPORT_BUTTONS = frozenset(
    {TransportField.PLAY, TransportField.REWIND, TransportField.FORWARD}
)


def _is_button(part: TransportPart) -> bool:
    return part.field in _TRANSPORT_BUTTONS


def _part_gap(previous: TransportPart, part: TransportPart) -> float:
    """Space between two neighbouring parts, in whole pixels.

    A fractional gap would add up along the row, and the buttons, each drawn
    on a whole pixel, would sit unevenly.
    """
    if part.gap:
        return float(round(ui_chrome_px(_TRANSPORT_GAP)))
    if _is_button(previous) and _is_button(part):
        return float(round(ui_chrome_px(_BUTTON_GAP)))
    return 0.0


def transport_button_tone(field: TransportField, *, paused: bool) -> ButtonTone:
    """Play lights in the primary blue while playing; the rest are plain."""
    if field is TransportField.PLAY and not paused:
        return ButtonTone.PRIMARY
    return ButtonTone.PLAIN


def transport_button_box(
    x: float,
    label_w: float,
    space_w: float,
    window_y: float,
    window_h: float,
    rule_px: float,
    inset: float,
) -> FRect:
    """A transport button's frame: its label with a space either side, as tall
    as the bar above its rule less *inset* top and bottom, on whole pixels."""
    top = float(round(window_y + inset))
    bottom = float(round(window_y + window_h - rule_px - inset))
    return float(round(x)), top, float(round(label_w + space_w * 2.0)), max(0.0, bottom - top)


def transport_tooltip(field: TransportField, *, paused: bool) -> str | None:
    """The keyboard shortcuts for a transport button, or None for other parts."""
    if field is TransportField.PLAY:
        return f"{'Play' if paused else 'Pause'} (Space)"
    if field is TransportField.REWIND:
        return f"Shift+Left: back {SEEK_TINY}s\nCtrl+Left: back {SEEK_LONG}s"
    if field is TransportField.FORWARD:
        return f"Shift+Right: forward {SEEK_TINY}s\nCtrl+Right: forward {SEEK_LONG}s"
    return None


def transport_step_sec(*, ctrl: bool, shift: bool) -> float:
    """Seconds one click on rewind or forward moves.

    Ctrl and Shift match Ctrl+Left/Right and Shift+Left/Right; Ctrl wins
    when both are held, as it does on the keys.
    """
    if ctrl:
        return float(SEEK_LONG)
    if shift:
        return float(SEEK_TINY)
    return TRANSPORT_STEP_SEC


# Widest text the transport time and bar fields are sized for.
_TRANSPORT_FIELD_TEMPLATE = {
    TransportField.TIME: "000:00.0",
    TransportField.BAR: "00000",
}


def transport_content_pad_y(
    window_height: float, line_height: float, rule_px: float
) -> float:
    """Top padding that centres one text line between the bar's top and its rule.

    The menu rule fills the bar's last *rule_px* rows, so the line centres
    in the rows above it, on a whole pixel.
    """
    spare = float(window_height) - float(rule_px) - float(line_height)
    return float(max(0, math.floor(spare * 0.5)))


class TransportBar:
    """The play controls, clock, and bar."""

    def __init__(self, context: ShellContext, inline_field: InlineField) -> None:
        self._ctx = context
        self._inline = inline_field
        self._drag_accum = 0.0
        # True from a double-click's jump until its release, so it does not step.
        self._jumped = False

    def width(self, readout: TransportReadout) -> float:
        """Pixels the bar takes at the right of the top row, padding included.

        The bar number holds room for three digits, so the buttons keep their
        place as it counts up. An open text field takes the width it draws at.
        """
        total = imgui.get_style().window_padding.x * 2.0
        previous: TransportPart | None = None
        for part in transport_parts(readout):
            if previous is not None:
                total += _part_gap(previous, part)
            previous = part
            width = self._part_width(part)
            if part.text.startswith(_BAR_PREFIX):
                space = imgui.calc_text_size(" ").x
                width = max(width, imgui.calc_text_size(_BAR_TEMPLATE).x + space)
            total += width
        return float(math.ceil(total))

    def draw(self, readout: TransportReadout) -> None:
        # The menu bar window spans the row and comes forward when clicked.
        imgui.internal.bring_window_to_display_front(imgui.internal.get_current_window())
        previous: TransportPart | None = None
        for part in transport_parts(readout):
            if previous is not None:
                imgui.same_line(0.0, _part_gap(previous, part))
            previous = part
            self._draw_part(part, paused=readout.paused)
        if not imgui.is_mouse_down(0):
            self._jumped = False

    def _part_width(self, part: TransportPart) -> float:
        """Layout width of *part*: a button's frame, or text and one space."""
        space = imgui.calc_text_size(" ").x
        text_w = imgui.calc_text_size(part.label).x
        if _is_button(part):
            return float(round(text_w + space * 2.0))
        field = part.field
        if field is not None and self._ctx.controls.inline_edit.text_target is field:
            template = imgui.calc_text_size(_TRANSPORT_FIELD_TEMPLATE[field]).x
            return max(text_w, template) + space
        return text_w + space

    def _draw_part(self, part: TransportPart, *, paused: bool) -> None:
        """One transport part, a space wider than its text for the hover fill.

        The buttons draw through ``_draw_button``. The time and the bar step
        while dragged sideways and open a text field on double-click.
        """
        space = imgui.calc_text_size(" ").x
        line = imgui.get_text_line_height()
        text_w = imgui.calc_text_size(part.label).x
        field = part.field
        inline = self._ctx.controls.inline_edit
        if field is not None and inline.text_target is field:
            width = self._part_width(part)
            imgui.dummy(imgui.ImVec2(width, line))
            view = inline.text_view()
            if view is not None:
                origin = imgui.get_item_rect_min()
                pointer = self._paint_field(
                    text_box(origin.x, width - space, space, row_band(origin.y)), view
                )
                if pointer is not None:
                    inline.pointer(pointer)
            return
        if field in _TRANSPORT_BUTTONS:
            self._draw_button(part, field, paused=paused)
            return
        imgui.dummy(imgui.ImVec2(text_w + space, line))
        origin = imgui.get_item_rect_min()
        box = text_box(origin.x, text_w, space, row_band(origin.y))
        if field is None or self._ctx.input_blocked():
            self._paint_text(part, box, hovered=False)
            return
        pointer = PointerShape.RESIZE_EW
        state = box_button(
            f"##transport-{field.value}",
            box,
            pointer=pointer,
            tooltip=transport_tooltip(field, paused=paused),
        )
        self._paint_text(part, box, hovered=state.hovered or state.held)
        if state.held:
            request_pointer(pointer)
        transport = self._ctx.controls.transport
        if state.activated:
            self._drag_accum = 0.0
            transport.begin_drag(field)
        if state.held:
            steps, self._drag_accum = value_drag_steps(
                self._drag_accum + float(imgui.get_io().mouse_delta.x),
                VALUE_DRAG_THRESHOLD_PX,
            )
            transport.drag_step(field, steps)
        if state.released:
            transport.end_drag()
        if state.hovered and imgui.is_mouse_double_clicked(0):
            transport.end_drag()
            transport.begin_entry(field)
            self._inline.began = True

    def _paint_field(self, box: FRect, view: InlineTextView) -> TextPointer | None:
        """The open time or bar field, as tall as the hover wash it replaces.

        The bar's padding clips to its text line, which would cut off the
        field's top and bottom border, so this clips to the whole bar.
        """
        x, y, w, h = box
        win_pos = imgui.get_window_pos()
        win_size = imgui.get_window_size()
        imgui.push_clip_rect(
            win_pos, imgui.ImVec2(win_pos.x + win_size.x, win_pos.y + win_size.y), False
        )
        try:
            return self._inline.paint(
                imgui.ImVec2(x, y), imgui.ImVec2(x + w, y + h), view, text_y=text_top(box)
            )
        finally:
            imgui.pop_clip_rect()

    def _draw_button(self, part: TransportPart, field: TransportField, *, paused: bool) -> None:
        """Rewind, play and pause, or forward: a framed, glossy button.

        Play and pause toggle on click. Rewind and forward step
        ``TRANSPORT_STEP_SEC`` on click (``SEEK_TINY`` with Shift, ``SEEK_LONG``
        with Ctrl, as the arrow keys do), fast seek ever quicker while held,
        and jump to the start or end on double-click. Hovering shows the
        keyboard shortcuts.
        """
        space = imgui.calc_text_size(" ").x
        label_w = imgui.calc_text_size(part.label).x
        win_pos = imgui.get_window_pos()
        win_size = imgui.get_window_size()
        cursor = imgui.get_cursor_screen_pos()
        box = transport_button_box(
            cursor.x,
            label_w,
            space,
            win_pos.y,
            win_size.y,
            PANEL_BORDER_PX,
            ui_chrome_px(_BUTTON_INSET),
        )
        imgui.dummy(imgui.ImVec2(box[2], imgui.get_text_line_height()))
        tone = transport_button_tone(field, paused=paused)
        if self._ctx.input_blocked():
            self._paint_button(part, box, tone, ButtonState.REST)
            return
        state = box_button(
            f"##transport-{field.value}",
            box,
            tooltip=transport_tooltip(field, paused=paused),
        )
        if state.held:
            look = ButtonState.PRESSED
            request_pointer(PointerShape.HAND)
        elif state.hovered:
            look = ButtonState.HOVER
        else:
            look = ButtonState.REST
        self._paint_button(part, box, tone, look)
        transport = self._ctx.controls.transport
        if field is TransportField.PLAY:
            if state.pressed:
                transport.toggle_pause()
            return
        forward = field is TransportField.FORWARD
        if state.hovered and imgui.is_mouse_double_clicked(0):
            transport.end_hold()
            transport.jump(forward)
            self._jumped = True
        elif state.activated:
            transport.begin_hold(forward)
        if state.held:
            transport.hold_tick(float(imgui.get_io().delta_time))
        if state.pressed and not transport.hold_seeking and not self._jumped:
            # The ImGui host feeds only the mouse, so read modifiers from pygame.
            mods = pygame.key.get_mods()
            transport.step(
                forward, transport_step_sec(ctrl=mod_ctrl(mods), shift=mod_shift(mods))
            )
        if state.released:
            transport.end_hold()

    def _paint_button(
        self,
        part: TransportPart,
        box: FRect,
        tone: ButtonTone,
        state: ButtonState,
    ) -> None:
        """Frame, gloss, then the icon and label centred; a held button's
        label drops a pixel with it."""
        draw = imgui.get_window_draw_list()
        win_pos = imgui.get_window_pos()
        win_size = imgui.get_window_size()
        draw.push_clip_rect(
            win_pos, imgui.ImVec2(win_pos.x + win_size.x, win_pos.y + win_size.y), False
        )
        try:
            paint_button(draw, box, tone, state)
            paint_gloss(draw, box, state)
            role = button_text_role(tone, state) or part.color
            u32 = imgui.get_color_u32(rgba(role))
            x = glyph_x(box, imgui.calc_text_size(part.label).x)
            y = text_top(box) + (1.0 if state is ButtonState.PRESSED else 0.0)
            if part.icon:
                draw.add_text(imgui.ImVec2(x, y + glyph_drop(part.icon[0])), u32, part.icon)
                x += imgui.calc_text_size(f"{part.icon} ").x
            if part.text:
                draw.add_text(imgui.ImVec2(x, y), u32, part.text)
        finally:
            draw.pop_clip_rect()

    def _paint_text(
        self,
        part: TransportPart,
        box: tuple[float, float, float, float],
        *,
        hovered: bool,
    ) -> None:
        """The part's icon and text, centred in *box*, on the wash when hovered."""
        color = part.color
        if hovered:
            paint_hover(box)
            color = palette().icon_hover_fg
        draw = imgui.get_window_draw_list()
        u32 = imgui.get_color_u32(rgba(color))
        x = glyph_x(box, imgui.calc_text_size(part.label).x)
        y = text_top(box)
        if part.icon:
            draw.add_text(imgui.ImVec2(x, y + glyph_drop(part.icon[0])), u32, part.icon)
            x += imgui.calc_text_size(f"{part.icon} ").x
        if part.text:
            draw.add_text(imgui.ImVec2(x, y), u32, part.text)
