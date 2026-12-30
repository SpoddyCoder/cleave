"""Draw choice controls with ImGui: segments, a combo box, its open list, a stepper,
a vertical radio list, a checklist tickbox, and an on/off button with one.

Draw only. Callers turn the returned hit rects and ``ChoiceListPointer`` into
their own mutations, so the inspector and form dialogs share the look.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import Enum, auto

from imgui_bundle import imgui

from cleave.viz.choice_layout import (
    COMBO_CARET,
    RADIO_OFF,
    RADIO_ON,
    Rect,
    choice_list_pad_y,
    choice_list_rects,
    combo_pad_x,
    rect_contains,
    rect_index_at,
    segment_rects,
    stepper_arrow_box,
    stepper_arrow_rects,
    tickbox_side,
)
from cleave.viz.button_paint import (
    ButtonState,
    ButtonTone,
    button_look,
    button_text_role,
    paint_button,
)
from cleave.viz.choice_list import CHOICE_LIST_MAX_VISIBLE, ChoiceListView
from cleave.viz.imgui_icon_button import paint_box
from cleave.viz.imgui_theme import floating_surface, rgba
from cleave.viz.pointer_cursor import PointerShape, request_pointer
from cleave.viz.row_paint import RowState, paint_row
from cleave.viz.text_fit import TextSizer
from cleave.viz.theme import BORDER_WIDTH, palette, ui_px

_LIST_WINDOW_FLAGS = (
    int(imgui.WindowFlags_.no_title_bar)
    | int(imgui.WindowFlags_.no_resize)
    | int(imgui.WindowFlags_.no_move)
    | int(imgui.WindowFlags_.no_saved_settings)
    | int(imgui.WindowFlags_.no_focus_on_appearing)
    | int(imgui.WindowFlags_.no_nav)
    | int(imgui.WindowFlags_.no_scrollbar)
)
_CHOSEN_MARK = "✓ "
# Characters of space in a tick button: one before the box, and the rest shared
# between the sides, so a one-digit button is still easy to hit.
_TICK_BUTTON_SPACES = 4


class ChoiceTone(Enum):
    """How a choice control reads beside its row.

    ``OFF`` greys a control that still edits, on a page that is switched off.
    ``LOCKED`` tints it like a locked row's value.
    """

    NORMAL = auto()
    OFF = auto()
    LOCKED = auto()


def _u32(role: tuple[int, int, int], alpha: float = 1.0) -> int:
    return imgui.get_color_u32(rgba(role, alpha))


def _vec(x: float, y: float) -> imgui.ImVec2:
    return imgui.ImVec2(float(x), float(y))


def _mouse() -> tuple[float, float]:
    pos = imgui.get_io().mouse_pos
    return float(pos.x), float(pos.y)


def _pointer_state(rect: Rect, mx: float, my: float) -> ButtonState:
    """HOVER under the pointer, PRESSED while the left button is down there."""
    if not rect_contains(rect, mx, my):
        return ButtonState.REST
    return ButtonState.PRESSED if imgui.is_mouse_down(0) else ButtonState.HOVER


def _centred_text(
    draw: imgui.ImDrawList,
    measure: TextSizer,
    rect: Rect,
    text: str,
    role: tuple[int, int, int],
) -> None:
    x, y, w, h = rect
    tw, th = measure.size(text)
    draw.add_text(_vec(x + (w - tw) // 2, y + (h - th) // 2), _u32(role), text)


def draw_segments(
    draw: imgui.ImDrawList,
    measure: TextSizer,
    labels: Sequence[str],
    chosen: int,
    *,
    x: int,
    y: int,
    height: int,
    enabled: bool = True,
    tone: ChoiceTone = ChoiceTone.NORMAL,
    hover: bool = True,
    hand: bool = True,
) -> tuple[Rect, ...]:
    """One box per option, the chosen one filled. Returns their rects.

    ``hover`` lights the box under the pointer; pass False while something
    else, such as an open list, owns the pointer. Pass ``hand`` False while
    a click would be refused, so the pointer stays an arrow. *tone* greys or
    tints the control to match its row.
    """
    rects = segment_rects(measure, labels, x=x, y=y, height=height)
    mx, my = _mouse()
    states = [ButtonState.REST] * len(rects)
    for index, rect in enumerate(rects):
        if index != chosen and enabled and hover:
            states[index] = _pointer_state(rect, mx, my)
            if states[index] is not ButtonState.REST and hand:
                request_pointer(PointerShape.HAND)
        if index == chosen:
            paint_button(draw, rect, _chosen_tone(enabled=enabled, tone=tone), ButtonState.REST)
        else:
            paint_button(draw, rect, _rest_tone(enabled=enabled, tone=tone), states[index])
    for index, rect in enumerate(rects):
        state = states[index]
        if state is not ButtonState.REST:
            # Neighbours share edges, so the lit border goes over theirs.
            rx, ry, rw, rh = rect
            border = button_look(ButtonTone.PLAIN, state).border
            draw.add_rect(_vec(rx, ry), _vec(rx + rw, ry + rh), _u32(border))
        role = _segment_text_role(index == chosen, enabled=enabled, tone=tone)
        if state is not ButtonState.REST:
            role = palette().on_hover
        _centred_text(draw, measure, rect, labels[index], role)
    return rects


def _dimmed(*, enabled: bool, tone: ChoiceTone) -> bool:
    """A control on a switched-off or locked page, or one that refuses a press."""
    return not enabled or tone is not ChoiceTone.NORMAL


def _rest_tone(*, enabled: bool, tone: ChoiceTone) -> ButtonTone:
    """Button tone of an unchosen segment or a combo at rest."""
    return ButtonTone.OFF if _dimmed(enabled=enabled, tone=tone) else ButtonTone.PLAIN


def _chosen_tone(*, enabled: bool, tone: ChoiceTone) -> ButtonTone:
    """Button tone of the chosen segment."""
    if _dimmed(enabled=enabled, tone=tone):
        return ButtonTone.OFF_CHOSEN
    return ButtonTone.PRIMARY


def _segment_text_role(
    chosen: bool, *, enabled: bool, tone: ChoiceTone
) -> tuple[int, int, int]:
    """Chosen and unchosen option text. A lock tints even a refused control."""
    if tone is ChoiceTone.LOCKED:
        return palette().locked if chosen else palette().locked_muted
    if _dimmed(enabled=enabled, tone=tone):
        return palette().off_control_text if chosen else palette().off_control_muted
    return palette().on_primary if chosen else palette().muted


def _combo_text_roles(
    *, enabled: bool, tone: ChoiceTone
) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Value and caret colours of a combo."""
    if tone is ChoiceTone.LOCKED:
        return palette().locked, palette().locked_muted
    if _dimmed(enabled=enabled, tone=tone):
        return palette().off_control_text, palette().off_control_muted
    return palette().value, palette().muted


def draw_combo(
    draw: imgui.ImDrawList,
    measure: TextSizer,
    text: str,
    *,
    rect: Rect,
    open_: bool,
    enabled: bool = True,
    tone: ChoiceTone = ChoiceTone.NORMAL,
    hover: bool = True,
    hand: bool = True,
) -> None:
    """A framed value with a caret at its right edge.

    Pass ``hand`` False while a click would be refused. *tone* greys or
    tints the combo to match its row.
    """
    x, y, w, h = rect
    mx, my = _mouse()
    hovered = enabled and hover and rect_contains(rect, mx, my)
    if hovered and hand:
        request_pointer(PointerShape.HAND)
    if hovered and imgui.is_mouse_down(0):
        state = ButtonState.PRESSED
    elif open_ or hovered:
        state = ButtonState.HOVER
    else:
        state = ButtonState.REST
    rest_tone = _rest_tone(enabled=enabled, tone=tone)
    paint_button(draw, rect, rest_tone if state is ButtonState.REST else ButtonTone.PLAIN, state)
    role, caret_role = _combo_text_roles(enabled=enabled, tone=tone)
    if state is not ButtonState.REST:
        role, caret_role = palette().on_hover, palette().highlight
    th = measure.size(text)[1]
    text_y = y + (h - th) // 2
    draw.add_text(_vec(x + combo_pad_x(), text_y), _u32(role), text)
    caret_w = measure.size(COMBO_CARET)[0]
    draw.add_text(
        _vec(x + w - combo_pad_x() - caret_w, text_y), _u32(caret_role), COMBO_CARET
    )


def draw_radio_list(
    draw: imgui.ImDrawList,
    measure: TextSizer,
    labels: Sequence[str],
    chosen: int,
    *,
    rows: Sequence[Rect],
    text_x: int,
    hover: bool = True,
) -> None:
    """One radio button and option per row in *rows*, the chosen one filled.

    An option under the pointer washes like a hovered row; the chosen one
    keeps the arrow, since a press there changes nothing.
    """
    mx, my = _mouse()
    for index, (label, rect) in enumerate(zip(labels, rows)):
        is_chosen = index == chosen
        hovered = hover and rect_contains(rect, mx, my)
        if hovered and not is_chosen:
            paint_row(draw, rect, RowState.HOVER)
            request_pointer(PointerShape.HAND)
        _x, y, _w, h = rect
        text_y = y + (h - measure.size(label)[1]) // 2
        glyph = RADIO_ON if is_chosen else RADIO_OFF
        glyph_role = palette().value if is_chosen or hovered else palette().muted
        draw.add_text(_vec(text_x, text_y), _u32(glyph_role), glyph)
        role = palette().value if is_chosen or hovered else palette().label
        draw.add_text(
            _vec(text_x + measure.size(RADIO_OFF)[0], text_y), _u32(role), label
        )


def draw_stepper(
    draw: imgui.ImDrawList,
    measure: TextSizer,
    text: str,
    *,
    rect: Rect,
    at_start: bool,
    at_end: bool,
    held: bool | None = None,
    hover: bool = True,
) -> tuple[Rect, Rect]:
    """``< value >`` with the value centred. Returns the back and forward arrows.

    Dim arrows in square boxes the row tall, like icon buttons, and the arrow
    under the pointer lit. ``held`` names an arrow being held (True for
    forward), which stays lit while the pointer wanders. An arrow at its end
    of the range does not light and keeps the arrow pointer.
    """
    back, forward = stepper_arrow_rects(rect)
    _centred_text(draw, measure, rect, text, palette().value)
    mx, my = _mouse()
    lit: bool | None = held
    if lit is None and hover:
        if not at_start and rect_contains(back, mx, my):
            lit = False
        elif not at_end and rect_contains(forward, mx, my):
            lit = True
    if lit is not None:
        request_pointer(PointerShape.HAND)
    for slot, is_forward in ((back, False), (forward, True)):
        paint_box(
            tuple(float(v) for v in stepper_arrow_box(slot, forward=is_forward)),
            ">" if is_forward else "<",
            color=palette().disabled,
            hovered=lit is is_forward,
        )
    return back, forward


@dataclass(frozen=True)
class ChoiceListPointer:
    """What the pointer did to an open list this frame.

    ``hovered`` is the option under the pointer. ``picked`` is the option
    clicked. ``outside`` is a click anywhere else, which should close the list.
    ``rect`` is the list window.
    """

    hovered: int | None = None
    picked: int | None = None
    outside: bool = False
    rows: tuple[Rect, ...] = ()
    rect: Rect | None = None


@dataclass
class _ListMemory:
    target: object
    opened_frame: int
    drawn_frame: int
    highlighted: int


_list_memory: dict[str, _ListMemory] = {}


def raise_open_choice_lists() -> None:
    """Bring every list drawn this frame back in front of the shell's windows.

    A list opened from an inspector row draws inside the inspector, before the
    shell paints its panel focus outlines on a window raised in front of the
    panels. Call this after those outlines so they do not cross the list.
    """
    frame = imgui.get_frame_count()
    for window_id, memory in _list_memory.items():
        if memory.drawn_frame != frame:
            continue
        window = imgui.internal.find_window_by_name(f"##{window_id}")
        if window is not None:
            imgui.internal.bring_window_to_display_front(window)


def draw_choice_list(
    window_id: str,
    view: ChoiceListView,
    measure: TextSizer,
    *,
    anchor: Rect,
) -> ChoiceListPointer:
    """The open list as its own window under ``anchor``, above every other window.

    It is at least as wide as the anchor and scrolls past
    ``CHOICE_LIST_MAX_VISIBLE`` rows, keeping the highlighted row in view. The
    click that opened it does not count as a click outside.
    """
    frame = imgui.get_frame_count()
    memory = _list_memory.get(window_id)
    reopened = memory is not None and memory.drawn_frame not in (frame, frame - 1)
    if memory is None or reopened or memory.target != view.target:
        memory = _ListMemory(view.target, frame, frame, -1)
        _list_memory[window_id] = memory
    memory.drawn_frame = frame
    just_opened = frame == memory.opened_frame
    line_h = int(imgui.get_text_line_height())
    widest = max(
        (measure.size(f"{_CHOSEN_MARK}{label}")[0] for label in view.options),
        default=0,
    )
    ax, ay, aw, ah = anchor
    width = max(aw, widest + combo_pad_x() * 2)
    row_h = line_h + choice_list_pad_y() * 2
    visible = min(len(view.options), CHOICE_LIST_MAX_VISIBLE)
    height = visible * row_h + BORDER_WIDTH * 2

    display = imgui.get_io().display_size
    x = min(ax, max(0, int(display.x) - width))
    y = ay + ah
    if y + height > display.y and ay - height >= 0:
        y = ay - height

    window_name = f"##{window_id}"
    imgui.set_next_window_pos(_vec(x, y), imgui.Cond_.always)
    imgui.set_next_window_size(_vec(width, height), imgui.Cond_.always)
    imgui.push_style_var(imgui.StyleVar_.window_padding, _vec(0, 0))
    imgui.push_style_var(imgui.StyleVar_.window_border_size, float(BORDER_WIDTH))
    try:
        with floating_surface():
            imgui.begin(window_name, None, _LIST_WINDOW_FLAGS)
        try:
            imgui.internal.bring_window_to_display_front(
                imgui.internal.find_window_by_name(window_name)
            )
            result = _draw_list_rows(
                view, measure, memory, width, row_h, visible, just_opened=just_opened
            )
            hovered_window = imgui.is_window_hovered(
                imgui.HoveredFlags_.root_and_child_windows
            )
        finally:
            imgui.end()
    finally:
        imgui.pop_style_var(2)
    rect = (int(x), int(y), int(width), int(height))
    clicked = imgui.is_mouse_clicked(0) and not just_opened
    outside = clicked and result.picked is None and not hovered_window
    return replace(result, outside=outside, rect=rect)


def _draw_list_rows(
    view: ChoiceListView,
    measure: TextSizer,
    memory: _ListMemory,
    width: int,
    row_h: int,
    visible: int,
    *,
    just_opened: bool,
) -> ChoiceListPointer:
    count = len(view.options)
    scroll = imgui.get_scroll_y()
    max_scroll = max(0, (count - visible) * row_h)
    if view.highlighted != memory.highlighted:
        # Keep a row moved to by key, or the chosen row on open, in view.
        top = view.highlighted * row_h
        if top < scroll:
            scroll = top
        elif top + row_h > scroll + visible * row_h:
            scroll = top + row_h - visible * row_h
        memory.highlighted = view.highlighted
    wheel = imgui.get_io().mouse_wheel
    if wheel and imgui.is_window_hovered():
        scroll -= wheel * row_h * 3
    scroll = max(0, min(max_scroll, scroll))
    imgui.set_scroll_y(scroll)
    imgui.dummy(_vec(width, count * row_h))

    origin = imgui.get_window_pos()
    ox = int(origin.x) + BORDER_WIDTH
    oy = int(origin.y) + BORDER_WIDTH - int(scroll)
    rects = choice_list_rects(
        x=ox,
        y=oy,
        width=width - BORDER_WIDTH * 2,
        line_h=row_h - choice_list_pad_y() * 2,
        count=count,
    )
    draw = imgui.get_window_draw_list()
    mx, my = _mouse()
    inside = imgui.is_window_hovered()
    hovered = rect_index_at(rects, mx, my) if inside else None
    for index, rect in enumerate(rects):
        rx, ry, rw, rh = rect
        lit = index == view.highlighted
        if lit:
            paint_row(draw, (rx, ry, rw, rh), RowState.LIT)
        chosen = index == view.chosen
        th = measure.size(view.options[index])[1]
        text_x = rx + combo_pad_x()
        text_y = ry + (rh - th) // 2
        if chosen:
            draw.add_text(_vec(text_x, text_y), _u32(palette().highlight), _CHOSEN_MARK)
        mark_w = measure.size(_CHOSEN_MARK)[0]
        draw.add_text(
            _vec(text_x + mark_w, text_y),
            _u32(
                palette().on_hover
                if lit
                else palette().value if chosen else palette().surface_text
            ),
            view.options[index],
        )
    picked = hovered if imgui.is_mouse_clicked(0) and not just_opened else None
    # A resting pointer leaves a highlight moved by key alone.
    delta = imgui.get_io().mouse_delta
    moved = delta.x != 0.0 or delta.y != 0.0
    return ChoiceListPointer(
        hovered=hovered if moved else None, picked=picked, rows=rects
    )


def tick_button_width(labels: Sequence[str]) -> float:
    """How wide :func:`draw_tick_button` is, to fit the widest of *labels*."""
    space = imgui.calc_text_size(" ").x
    widest = max((imgui.calc_text_size(label).x for label in labels), default=0.0)
    side = tickbox_side(int(imgui.get_text_line_height()))
    pad = imgui.get_style().frame_padding.x
    return pad * 2.0 + side + widest + space * _TICK_BUTTON_SPACES


class TickButtonPart(Enum):
    """What a click on a tick button landed on."""

    LABEL = auto()
    TICKBOX = auto()


def draw_tick_button(
    label: str,
    *,
    width: float,
    height: float,
    checked: bool,
    tone: ChoiceTone = ChoiceTone.NORMAL,
    selected: bool = False,
    split: bool = True,
) -> TickButtonPart | None:
    """An on/off button *width* by *height* at the cursor: *label*, then a tickbox,
    centred together, filled like a chosen segment while *checked*. Returns the
    part clicked, if any: the tickbox takes the button's right end, from half way
    between it and the label. Without *split* the whole button is the label.
    *selected* lights the one the keys are on as the pointer would, with no
    outline, since the buttons sit too close for one. Text after ``##`` is the
    id only."""
    text = label.split("##", 1)[0]
    line = imgui.get_text_line_height()
    clicked = imgui.invisible_button(label, _vec(width, height))
    low = imgui.get_item_rect_min()
    space = imgui.calc_text_size(" ").x
    side = tickbox_side(int(line))
    text_w = imgui.calc_text_size(text).x
    text_x = int(low.x + (width - text_w - space - side) / 2.0)
    box_x = int(text_x + text_w + space)
    split_x = box_x - space / 2.0
    over_box = False
    state = ButtonState.HOVER if selected else ButtonState.REST
    if imgui.is_item_hovered():
        request_pointer(PointerShape.HAND)
        over_box = split and imgui.get_io().mouse_pos.x >= split_x
        if imgui.is_item_active():
            state = ButtonState.PRESSED
        elif not over_box:
            state = ButtonState.HOVER
    paint = _chosen_tone if checked else _rest_tone
    button_tone = paint(enabled=True, tone=tone)
    draw = imgui.get_window_draw_list()
    paint_button(draw, (low.x, low.y, width, height), button_tone, state)
    role = button_text_role(button_tone, state) or _segment_text_role(
        checked, enabled=True, tone=tone
    )
    draw_tickbox(
        draw,
        x=box_x,
        y=int(low.y),
        row_h=int(height),
        line_h=int(line),
        checked=checked,
        lit=False,
        role=role,
        # The tickbox stands out, not the button, while a click would only tick.
        thickness=float(BORDER_WIDTH + ui_px(1)) if over_box else float(BORDER_WIDTH),
    )
    draw.add_text(_vec(text_x, int(low.y + (height - line) / 2.0)), _u32(role), text)
    if not clicked:
        return None
    return TickButtonPart.TICKBOX if over_box else TickButtonPart.LABEL


def draw_tickbox(
    draw: imgui.ImDrawList,
    *,
    x: int,
    y: int,
    row_h: int,
    line_h: int,
    checked: bool,
    lit: bool,
    role: tuple[int, int, int] | None = None,
    thickness: float = float(BORDER_WIDTH),
) -> None:
    """A square tickbox at *x*, centred in a row *row_h* tall from *y*.

    The box is muted at rest and takes the value colour when ticked or *lit*
    (hovered or focused); a tick draws in highlight, never as a fill. On a
    filled button, *role* colours both, as it does the button's text.
    """
    side = tickbox_side(line_h)
    top = y + (row_h - side) // 2
    box_role = role or (palette().value if checked or lit else palette().muted)
    draw.add_rect(
        _vec(x, top),
        _vec(x + side, top + side),
        _u32(box_role),
        rounding=0.0,
        thickness=thickness,
    )
    if not checked:
        return
    inset = side * 0.22
    left, right = x + inset, x + side - inset
    upper, lower = top + inset, top + side - inset
    points = [
        imgui.ImVec2(left, top + side * 0.52),
        imgui.ImVec2(x + side * 0.42, lower),
        imgui.ImVec2(right, upper),
    ]
    draw.add_polyline(
        points, _u32(role or palette().highlight), thickness=max(1.5, float(ui_px(2))), flags=0
    )
