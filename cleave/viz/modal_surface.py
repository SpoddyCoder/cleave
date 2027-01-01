"""ImGui modal panel. Draw records a pointer intent and does not call ModalHost."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from typing import Iterator

from imgui_bundle import imgui

from cleave.choice import ChoiceKind
from cleave.viz.brand import draw_logo
from cleave.viz.button_paint import ButtonState, ButtonTone, button_text_role, paint_button
from cleave.viz.choice_layout import tickbox_width
from cleave.viz.choice_widgets import (
    draw_choice_list,
    draw_combo,
    draw_radio_list,
    draw_tickbox,
    draw_segments,
    draw_stepper,
)
from cleave.viz.icon_button import icon_columns, icon_gap
from cleave.viz.imgui_icon_button import paint_box
from cleave.viz.imgui_theme import floating_surface, heading_font, rgba
from cleave.viz.tooltips import show_tooltip
from cleave.viz.pointer_cursor import PointerShape, request_pointer
from cleave.viz.progress_bar import draw_progress_bar, progress_bar_height
from cleave.viz.row_paint import RowState, paint_row
from cleave.viz.text_edit import caret_line_column
from cleave.viz.modal import (
    LIST_VISIBLE_ROWS,
    ButtonRole,
    FormRowView,
    InfoTable,
    ModalHost,
    ModalKind,
    ModalLabeledLine,
    ModalViewState,
    TextFieldView,
    TextFocusRegion,
    list_detail_text,
)
from cleave.viz.modal_layout import (
    CARET_WIDTH,
    TextBlock,
    TextScroll,
    TEXT_BUTTON_LABELS,
    TextMeasure,
    banner_size,
    button_gap,
    button_widths,
    caret_index_at_point,
    focus_highlight_rect,
    form_control_width,
    form_field_height,
    form_divider_height,
    form_info_lines,
    form_measure_rows,
    has_form_results,
    form_heading_height,
    form_row_height,
    form_row_pad_y,
    form_value_x,
    form_section_indent,
    list_scrollbar_width,
    scrollbar_room,
    form_row_index,
    form_scrolls,
    lines_block_height,
    measure_button_row,
    measure_panel,
    measure_text_panel,
    message_lines,
    body_lines,
    option_text,
    panel_labeled_lines,
    table_column_gap,
    table_column_widths,
    title_lines,
    panel_pad_x,
    panel_pad_y,
    single_line_scroll_x,
    text_cta_lines,
    text_error_line,
    text_info_lines,
    text_intro_lines,
    text_blocks,
    text_box_pad,
    title_bar_bottom,
)
from cleave.viz.title_bar import paint_title_bar
from cleave.viz.theme import BORDER_WIDTH, palette, tuning_ui_metrics, ui_px

Rect = tuple[int, int, int, int]
_Role = tuple[int, int, int]

_MODAL_WINDOW = "##modal"
_MODAL_FLAGS = (
    int(imgui.WindowFlags_.no_title_bar)
    | int(imgui.WindowFlags_.no_resize)
    | int(imgui.WindowFlags_.no_move)
    | int(imgui.WindowFlags_.no_saved_settings)
    | int(imgui.WindowFlags_.no_focus_on_appearing)
    | int(imgui.WindowFlags_.no_nav)
    | int(imgui.WindowFlags_.no_bring_to_front_on_focus)
    | int(imgui.WindowFlags_.no_scrollbar)
)
_HIGHLIGHT_PAD = 2


class ModalPointerKind(Enum):
    HOVER_OPTION = "hover_option"
    ACTIVATE_OPTION = "activate_option"
    CANCEL = "cancel"
    FOCUS_TEXT_FIELD = "focus_text_field"
    # Shift+click or a drag in the field: move the caret, keep the other end.
    EXTEND_TEXT_SELECTION = "extend_text_selection"
    # A double-click in the field selects the word under it.
    SELECT_TEXT_WORD = "select_text_word"
    HOVER_TEXT_FIELD = "hover_text_field"
    HOVER_TEXT_BUTTON = "hover_text_button"
    ACTIVATE_TEXT_BUTTON = "activate_text_button"
    FOCUS_FORM_ROW = "focus_form_row"
    SET_FORM_VALUE = "set_form_value"
    PRESS_FORM_STEP = "press_form_step"
    RELEASE_FORM_STEP = "release_form_step"
    OPEN_FORM_CHOICE = "open_form_choice"
    HOVER_FORM_CHOICE = "hover_form_choice"
    PICK_FORM_CHOICE = "pick_form_choice"
    CLOSE_FORM_CHOICE = "close_form_choice"
    FOCUS_LIST_ROW = "focus_list_row"
    HOVER_LIST_ACTION = "hover_list_action"
    RUN_LIST_ACTION = "run_list_action"
    SCROLL_ROWS = "scroll_rows"
    TOGGLE_LIST_ROW = "toggle_list_row"


@dataclass(frozen=True)
class ModalPointerIntent:
    """One pointer result for the frame.

    ``index`` is an option, a text field, a text button, a form row, or a list
    row.
    ``value`` is the form or text dialog option chosen, the step for ``PRESS_FORM_STEP``, the
    list row for ``HOVER_FORM_CHOICE`` and ``PICK_FORM_CHOICE``, a list row's
    icon for ``HOVER_LIST_ACTION`` and ``RUN_LIST_ACTION``, or the rows to
    scroll for ``SCROLL_ROWS``.
    """

    kind: ModalPointerKind
    index: int | None = None
    caret_index: int | None = None
    value: int = 0


def _intent_index(intent: ModalPointerIntent) -> int:
    return 0 if intent.index is None else intent.index


def apply_modal_pointer(host: ModalHost, intent: ModalPointerIntent | None) -> None:
    """Map one recorded intent onto ``ModalHost``. ``None`` does nothing."""
    if intent is None:
        return
    kind = intent.kind
    if kind is ModalPointerKind.HOVER_OPTION:
        host.hover_option(_intent_index(intent))
    elif kind is ModalPointerKind.ACTIVATE_OPTION:
        host.activate_option(_intent_index(intent))
    elif kind is ModalPointerKind.CANCEL:
        host.cancel()
    elif kind is ModalPointerKind.FOCUS_TEXT_FIELD:
        caret = 0 if intent.caret_index is None else intent.caret_index
        host.focus_text_field(caret, field=intent.index)
    elif kind is ModalPointerKind.EXTEND_TEXT_SELECTION:
        caret = 0 if intent.caret_index is None else intent.caret_index
        host.focus_text_field(caret, extend=True, field=intent.index)
    elif kind is ModalPointerKind.SELECT_TEXT_WORD:
        caret = 0 if intent.caret_index is None else intent.caret_index
        host.select_text_word(caret, field=intent.index)
    elif kind is ModalPointerKind.HOVER_TEXT_FIELD:
        host.hover_text_field(intent.index)
    elif kind is ModalPointerKind.HOVER_TEXT_BUTTON:
        host.hover_text_button(_intent_index(intent))
    elif kind is ModalPointerKind.ACTIVATE_TEXT_BUTTON:
        host.activate_text_button(_intent_index(intent))
    elif kind is ModalPointerKind.FOCUS_FORM_ROW:
        host.focus_form_row(_intent_index(intent))
    elif kind is ModalPointerKind.SET_FORM_VALUE:
        host.set_form_value(_intent_index(intent), intent.value)
    elif kind is ModalPointerKind.PRESS_FORM_STEP:
        host.press_form_step(_intent_index(intent), intent.value)
    elif kind is ModalPointerKind.RELEASE_FORM_STEP:
        host.release_form_step()
    elif kind is ModalPointerKind.OPEN_FORM_CHOICE:
        host.open_form_choice(_intent_index(intent))
    elif kind is ModalPointerKind.HOVER_FORM_CHOICE:
        host.hover_form_choice(intent.value)
    elif kind is ModalPointerKind.PICK_FORM_CHOICE:
        host.pick_form_choice(intent.value)
    elif kind is ModalPointerKind.CLOSE_FORM_CHOICE:
        host.close_form_choice()
    elif kind is ModalPointerKind.FOCUS_LIST_ROW:
        host.focus_list_row(_intent_index(intent))
    elif kind is ModalPointerKind.HOVER_LIST_ACTION:
        host.hover_list_action(_intent_index(intent), intent.value)
    elif kind is ModalPointerKind.RUN_LIST_ACTION:
        host.run_list_action(_intent_index(intent), intent.value)
    elif kind is ModalPointerKind.SCROLL_ROWS:
        host.scroll_rows(intent.value)
    elif kind is ModalPointerKind.TOGGLE_LIST_ROW:
        host.toggle_list_row(_intent_index(intent))


def _draw_text_selection(
    draw: imgui.ImDrawList,
    measure: TextMeasure,
    draft: str,
    lines: Sequence[str],
    selection: tuple[int, int],
    *,
    first_line: int,
    visible_count: int,
    origin: tuple[float, float],
    line_h: int,
    line_gap: int,
) -> None:
    """The selection band behind the visible lines of a text field.

    A selection that runs past the end of a line marks that with one space's
    width, so a selected line break shows.
    """
    start_line, start_col = caret_line_column(draft, list(lines), selection[0])
    end_line, end_col = caret_line_column(draft, list(lines), selection[1])
    x0, y0 = origin
    colour = _packed(palette().text_selection_bg)
    space = measure.size(" ")[0]
    for offset in range(visible_count):
        line_i = first_line + offset
        if line_i < start_line or line_i > end_line or line_i >= len(lines):
            continue
        line = lines[line_i]
        a = start_col if line_i == start_line else 0
        b = end_col if line_i == end_line else len(line)
        left = x0 + measure.size(line[:a])[0]
        right = x0 + measure.size(line[:b])[0]
        if line_i != end_line:
            right += space
        if right <= left:
            continue
        top = y0 + offset * (line_h + line_gap)
        draw.add_rect_filled(
            imgui.ImVec2(float(left), float(top)),
            imgui.ImVec2(float(right), float(top + line_h)),
            colour,
        )


@dataclass(frozen=True)
class _TextFieldHit:
    """A text field on screen: where its words are, and where a press counts,
    which takes in its box."""

    block: TextBlock
    rect: Rect
    press_rect: Rect
    scroll_x: int
    line_gap: int


class ImGuiTextMeasure:
    """``TextMeasure`` for the current ImGui font. Valid only inside a frame."""

    def size(self, text: str) -> tuple[int, int]:
        measured = imgui.calc_text_size(text)
        return (int(measured.x), int(measured.y))

    def get_linesize(self) -> int:
        return max(1, int(round(imgui.get_text_line_height())))


def text_field_wrap(display_w: int) -> Callable[[str], list[str]]:
    """Wrap a draft the way the field is drawn. The font must already be current."""
    measure = ImGuiTextMeasure()

    def wrap_draft(draft: str) -> list[str]:
        if not draft:
            return [""]
        lines = message_lines(measure, draft, screen_w=display_w)
        return lines if lines else [""]

    return wrap_draft


# Lines a text field scrolls for each notch of the wheel.
_TEXT_WHEEL_LINES = 3


def _packed(role: _Role, alpha: float = 1.0) -> int:
    return int(imgui.get_color_u32(rgba(role, alpha)))


def _contains(rect: Rect, x: float, y: float) -> bool:
    rx, ry, rw, rh = rect
    return rw > 0 and rh > 0 and rx <= x < rx + rw and ry <= y < ry + rh


def _index_at(rects: tuple[Rect, ...], x: float, y: float) -> int | None:
    for index, rect in enumerate(rects):
        if _contains(rect, x, y):
            return index
    return None


def _raise_modal() -> None:
    imgui.internal.bring_window_to_display_front(
        imgui.internal.find_window_by_name(_MODAL_WINDOW)
    )


def _text(draw: imgui.ImDrawList, x: int, y: int, text: str, role: _Role) -> None:
    if not text:
        return
    draw.add_text(imgui.ImVec2(float(x), float(y)), _packed(role), text)


def _outset(rect: Rect, pad: int = _HIGHLIGHT_PAD, *, pad_y: int | None = None) -> Rect:
    """Grow *rect* by *pad* on the sides and *pad_y* (default *pad*) top and bottom."""
    x, y, width, height = rect
    dy = pad if pad_y is None else pad_y
    return (x - pad, y - dy, width + 2 * pad, height + 2 * dy)


def _highlight_option(draw: imgui.ImDrawList, rect: Rect) -> None:
    """The focused row's look, matching a focused navigator or inspector row."""
    paint_row(draw, rect, RowState.FOCUSED)


def _pointer_inside(rect: Rect) -> bool:
    pos = imgui.get_io().mouse_pos
    return _contains(rect, float(pos.x), float(pos.y))


@contextmanager
def _clipped(draw: imgui.ImDrawList, rect: Rect) -> Iterator[None]:
    x, y, width, height = rect
    draw.push_clip_rect(
        imgui.ImVec2(float(x), float(y)),
        imgui.ImVec2(float(x + width), float(y + height)),
        True,
    )
    try:
        yield
    finally:
        draw.pop_clip_rect()


def _draw_line_block(
    draw: imgui.ImDrawList,
    x: int,
    y: int,
    lines: list[str],
    role: _Role,
    line_h: int,
    line_gap: int,
) -> int:
    for index, line in enumerate(lines):
        _text(draw, x, y, line, role)
        y += line_h
        if index + 1 < len(lines):
            y += line_gap
    return y


def _draw_title_bar(
    draw: imgui.ImDrawList,
    panel: tuple[int, int, int],
    x: int,
    y: int,
    lines: list[str],
    line_h: int,
    line_gap: int,
    *,
    clip_w: int | None = None,
) -> int:
    """A modal's title in on_accent on a title bar across the panel, from its top
    border. *clip_w* cuts the title, not the bar. Returns the bar's bottom."""
    ox, oy, panel_w = panel
    bottom = title_bar_bottom(y, lines_block_height(len(lines), line_h, line_gap))
    paint_title_bar(
        draw,
        float(ox + BORDER_WIDTH),
        float(oy + BORDER_WIDTH),
        float(ox + panel_w - BORDER_WIDTH),
        float(bottom),
    )
    with heading_font():
        if clip_w is None:
            _draw_line_block(draw, x, y, lines, palette().on_accent, line_h, line_gap)
        else:
            with _clipped(draw, (x, y, clip_w, bottom - y)):
                _draw_line_block(draw, x, y, lines, palette().on_accent, line_h, line_gap)
    return bottom


def _draw_labeled(
    draw: imgui.ImDrawList,
    x: int,
    y: int,
    lines: tuple[ModalLabeledLine, ...],
    measure: TextMeasure,
    line_h: int,
    line_gap: int,
) -> int:
    for index, line in enumerate(lines):
        prefix = line.prefix()
        _text(draw, x, y, prefix, palette().label)
        _text(draw, x + measure.size(prefix)[0], y, line.value, palette().value)
        y += line_h
        if index + 1 < len(lines):
            y += line_gap
    return y


def _draw_table(
    draw: imgui.ImDrawList,
    x: int,
    y: int,
    table: InfoTable,
    measure: TextMeasure,
    line_h: int,
    line_gap: int,
) -> int:
    """Headings in subheading over the value columns, then each row: its label
    in label, its values in value. Numeric columns are right-aligned."""
    widths = table_column_widths(measure, table)
    gap = table_column_gap(measure)
    starts = [x]
    for width in widths[:-1]:
        starts.append(starts[-1] + width + gap)

    def cell(column: int, text: str, role: _Role) -> None:
        start = starts[column + 1]
        numeric = column < len(table.numeric) and table.numeric[column]
        offset = widths[column + 1] - measure.size(text)[0] if numeric else 0
        _text(draw, start + offset, y, text, role)

    first = True
    if table.columns:
        for column, heading in enumerate(table.columns):
            cell(column, heading, palette().subheading)
        first = False
    for label, values in table.rows:
        if not first:
            y += line_h + line_gap
        first = False
        _text(draw, x, y, label, palette().label)
        role = palette().subheading if label in table.emphasis else palette().value
        for column, text in enumerate(values):
            cell(column, text, role)
    return y + line_h


def _button_focused(view: ModalViewState, index: int, rect: Rect) -> bool:
    """A form's fields hold focus until Tab reaches the buttons. Hover still shows."""
    if view.kind is ModalKind.FORM and not view.form_buttons_focused:
        return _pointer_inside(rect)
    if view.kind is ModalKind.LIST and not view.list_buttons_focused:
        return _pointer_inside(rect)
    return index == view.focus_index


_BUTTON_TONES: dict[ButtonRole, ButtonTone] = {
    ButtonRole.PLAIN: ButtonTone.PLAIN,
    ButtonRole.PRIMARY: ButtonTone.PRIMARY,
    ButtonRole.DANGER: ButtonTone.DANGER,
}


def draw_modal_button(
    draw: imgui.ImDrawList,
    rect: Rect,
    label: str,
    role: ButtonRole,
    measure: TextMeasure,
    *,
    focused: bool,
    off: bool = False,
) -> None:
    """The modal button in its role's tone, lit while *focused*, sunk while pressed.

    Focus follows the pointer, so a focused button is the one hovered or
    reached by key; it lights like any hovered shell button. An *off* button
    (the text dialog's buttons while the field holds the keys) rests in the
    darker OFF tone with dimmed text.
    """
    x, y, w, h = rect
    state = ButtonState.REST
    if focused:
        held = _pointer_inside(rect) and imgui.is_mouse_down(0)
        state = ButtonState.PRESSED if held else ButtonState.HOVER
    resting_off = off and state is ButtonState.REST
    tone = ButtonTone.OFF if resting_off else _BUTTON_TONES[role]
    paint_button(draw, rect, tone, state)
    text = option_text(label)
    text_w, text_h = measure.size(text)
    rest_text = palette().off_control_text if resting_off else palette().value
    text_role = button_text_role(tone, state) or rest_text
    _text(draw, x + (w - text_w) // 2, y + (h - text_h) // 2, text, text_role)


@dataclass(frozen=True)
class _FormHit:
    """A clickable part of a form row. ``kind`` says what a click does."""

    rect: Rect
    kind: ModalPointerKind
    row: int
    value: int = 0


def _draw_form_control(
    draw: imgui.ImDrawList,
    measure: TextMeasure,
    row: FormRowView,
    index: int,
    *,
    rect: Rect,
    open_: bool,
    hover: bool,
    held: int | None = None,
) -> list[_FormHit]:
    """Segments, a stepper, a combo that opens the row's list, a tickbox, or
    a locked field's muted value, filling ``rect``.
    """
    x, y, _w, h = rect
    if row.locked:
        _text(draw, x, y, row.options[row.value], palette().muted)
        return []
    if row.checkbox:
        under = hover and _pointer_inside(rect)
        if under:
            request_pointer(PointerShape.HAND)
        draw_tickbox(
            draw,
            x=x,
            y=y,
            row_h=h,
            line_h=measure.get_linesize(),
            checked=row.value == 1,
            lit=row.focused or under,
        )
        return [_FormHit(rect, ModalPointerKind.SET_FORM_VALUE, index, 1 - row.value)]
    if row.stepper:
        back, forward = draw_stepper(
            draw,
            measure,
            row.options[row.value],
            rect=rect,
            at_start=row.value <= 0,
            at_end=row.value >= len(row.options) - 1,
            held=None if held is None else held > 0,
            hover=hover,
        )
        return [
            _FormHit(back, ModalPointerKind.PRESS_FORM_STEP, index, -1),
            _FormHit(forward, ModalPointerKind.PRESS_FORM_STEP, index, 1),
        ]
    if row.kind is ChoiceKind.SEGMENT:
        rects = draw_segments(
            draw, measure, row.options, row.value, x=x, y=y, height=h, hover=hover
        )
        return [
            _FormHit(segment, ModalPointerKind.SET_FORM_VALUE, index, option)
            for option, segment in enumerate(rects)
        ]
    draw_combo(
        draw, measure, row.options[row.value], rect=rect, open_=open_, hover=hover
    )
    return [_FormHit(rect, ModalPointerKind.OPEN_FORM_CHOICE, index)]


def _draw_form_radio_list(
    draw: imgui.ImDrawList,
    measure: TextMeasure,
    row: FormRowView,
    index: int,
    *,
    left: int,
    right: int,
    y: int,
    line_h: int,
    hover: bool,
) -> list[_FormHit]:
    """A vertical field's options, one radio button per line, the first beside its label."""
    row_h = form_row_height(line_h)
    # The hover band reaches past the glyph like the focus outline does.
    band_left = left - _HIGHLIGHT_PAD - 1
    rows = tuple(
        (band_left, y + option * row_h, right - band_left, row_h)
        for option in range(len(row.options))
    )
    draw_radio_list(
        draw, measure, row.options, row.value, rows=rows, text_x=left, hover=hover
    )
    return [
        _FormHit(rect, ModalPointerKind.SET_FORM_VALUE, index, option)
        for option, rect in enumerate(rows)
    ]


def _draw_rule(draw: imgui.ImDrawList, x0: int, x1: int, y: int) -> None:
    """A one-pixel rule on row *y*, filled so it stays crisp."""
    draw.add_rect_filled(
        imgui.ImVec2(x0, y),
        imgui.ImVec2(x1, y + 1),
        imgui.get_color_u32(rgba(palette().inspector_divider)),
    )


def _draw_form_results(
    draw: imgui.ImDrawList,
    x: int,
    y: int,
    view: ModalViewState,
    measure: TextMeasure,
    line_h: int,
    line_gap: int,
) -> int:
    """A form's info lines in yellow, then its table a line below."""
    if view.form_info is not None:
        for index, line in enumerate(form_info_lines(view.form_info)):
            if index:
                y += line_gap
            _text(draw, x, y, line, palette().highlight)
            y += line_h
    if view.form_table is not None:
        if view.form_info is not None:
            y += line_h
        y = _draw_table(draw, x, y, view.form_table, measure, line_h, line_gap)
    return y


def _draw_form_rows(
    draw: imgui.ImDrawList,
    view: ModalViewState,
    measure: TextMeasure,
    *,
    ox: int,
    panel_w: int,
    y: int,
    line_h: int,
    line_gap: int,
) -> tuple[int, tuple[_FormHit, ...], dict[int, Rect]]:
    """Draw the shown fields.

    Returns the y below them, the clickable parts, and each row's control rect
    (the anchor for an open list).
    """
    hits: list[_FormHit] = []
    controls: dict[int, Rect] = {}
    open_row = None if view.form_choice is None else view.form_choice.target
    held_row, held_step = view.form_step_held or (None, None)
    left = ox + panel_pad_x()
    right = ox + panel_w - panel_pad_x()
    scroll_top = scroll_bottom = y
    track_right = right
    if form_scrolls(view):
        right -= scrollbar_room()
    value_x = left + form_value_x(measure, form_measure_rows(view), right - left)
    for offset, row in enumerate(view.form_rows):
        index = form_row_index(view, offset)
        if row.heading is not None:
            heading_h = form_heading_height(line_h, first=offset == 0)
            heading_y = y + heading_h - form_row_height(line_h) + form_row_pad_y()
            _text(draw, left, heading_y, row.heading, palette().subheading)
            y += heading_h
        if offset == view.form_first:
            scroll_top = y
        height = form_field_height(line_h, row)
        if offset == view.form_first + view.form_shown - 1:
            scroll_bottom = y + height
        row_left = left + (form_section_indent(measure) if row.indented else 0)
        rect = (row_left, y, right - row_left, height)
        hits.append(_FormHit(rect, ModalPointerKind.FOCUS_FORM_ROW, index))
        if row.focused:
            # A 2px gap between the outline and the label / control.
            _highlight_option(draw, _outset(rect, _HIGHLIGHT_PAD + 1, pad_y=0))
        text_y = y + form_row_pad_y()
        label_rgb = palette().value if row.focused else palette().label
        _text(draw, row_left, text_y, row.label, label_rgb)
        width = form_control_width(measure, row)
        if row.vertical:
            controls[index] = (value_x, y, width, height)
            hits.extend(
                _draw_form_radio_list(
                    draw,
                    measure,
                    row,
                    index,
                    left=value_x,
                    right=right,
                    y=y,
                    line_h=line_h,
                    hover=open_row is None and held_row is None,
                )
            )
            y += height
            continue
        # A stepper's arrows are square buttons the row tall, like the
        # inspector's. Segments and combos sit on the text line.
        if row.stepper or (row.checkbox and not row.locked):
            control = (value_x, y, width, height)
        else:
            control = (value_x, text_y, width, line_h)
        controls[index] = control
        parts = _draw_form_control(
            draw,
            measure,
            row,
            index,
            rect=control,
            open_=open_row == index,
            hover=open_row is None and held_row is None,
            held=held_step if held_row == index else None,
        )
        hits.extend(parts)
        y += height
    if form_scrolls(view):
        bar_w = list_scrollbar_width()
        _draw_scrollbar(
            draw,
            (track_right - bar_w, scroll_top, bar_w, scroll_bottom - scroll_top),
            top=view.form_top,
            shown=view.form_shown,
            count=view.form_count,
        )
    return y, tuple(hits), controls


@dataclass(frozen=True)
class _ListHit:
    """A list row (``action`` None) or one of its icons. ``row`` counts from
    the first row, not the first shown."""

    rect: Rect
    row: int
    action: int | None = None


def _draw_list_rows(
    draw: imgui.ImDrawList,
    view: ModalViewState,
    measure: TextMeasure,
    *,
    ox: int,
    panel_w: int,
    y: int,
    line_h: int,
) -> tuple[int, tuple[_ListHit, ...], Rect]:
    """Draw the shown rows: a checklist's tickbox, the name, a muted detail,
    then the icons flush right.

    Returns the y below them, the clickable parts, and the rows' whole rect
    (where the wheel scrolls).
    """
    hits: list[_ListHit] = []
    left = ox + panel_pad_x()
    right = ox + panel_w - panel_pad_x()
    row_h = form_row_height(line_h)
    scrolls = view.list_count > LIST_VISIBLE_ROWS
    icons_right = right - (scrollbar_room() if scrolls else 0)
    columns = icon_columns(
        float(icons_right), len(view.list_glyphs), float(row_h), icon_gap()
    )
    top = y
    for offset, row in enumerate(view.list_rows):
        index = view.list_top + offset
        band = _outset((left, y, icons_right - left, row_h), _HIGHLIGHT_PAD + 1, pad_y=0)
        hovered_row = _pointer_inside(band)
        if row.focused:
            _highlight_option(draw, band)
        elif hovered_row:
            paint_row(draw, band, RowState.HOVER)
        hits.append(_ListHit(band, index))
        text_y = y + form_row_pad_y()
        text_x = left
        label_role = palette().value
        if row.checked is not None:
            lit = row.focused or hovered_row
            draw_tickbox(
                draw, x=left, y=y, row_h=row_h, line_h=line_h, checked=row.checked, lit=lit
            )
            text_x += tickbox_width(line_h)
            label_role = palette().value if row.checked or lit else palette().label
        _text(draw, text_x, text_y, row.label, label_role)
        detail = list_detail_text(row.detail)
        if detail:
            _text(
                draw, text_x + measure.size(row.label)[0], text_y, detail, palette().muted
            )
        for action, (glyph, column) in enumerate(zip(view.list_glyphs, columns)):
            box = (float(column), float(y), float(row_h), float(row_h))
            rect = (int(column), y, row_h, row_h)
            under = _pointer_inside(rect)
            if under:
                show_tooltip(view.list_action_labels[action])
            lit = under or (row.focused and action == view.list_action)
            paint_box(
                box,
                glyph,
                color=palette().value if row.focused else palette().label,
                hovered=lit,
            )
            hits.append(_ListHit(rect, index, action))
        y += row_h
    rows_rect = (left, top, right - left, y - top)
    if scrolls:
        bar_w = list_scrollbar_width()
        _draw_scrollbar(
            draw,
            (right - bar_w, top, bar_w, y - top),
            top=view.list_top,
            shown=LIST_VISIBLE_ROWS,
            count=view.list_count,
        )
    return y, tuple(hits), rows_rect


def _draw_scrollbar(
    draw: imgui.ImDrawList, track: Rect, *, top: int, shown: int, count: int
) -> None:
    """A scrollbar in *track* for rows *top* to *top* + *shown* of *count*."""
    x, y, w, h = track
    draw.add_rect_filled(
        imgui.ImVec2(float(x), float(y)),
        imgui.ImVec2(float(x + w), float(y + h)),
        _packed(palette().scrollbar_track),
    )
    count = max(1, count)
    thumb_h = max(ui_px(12), h * shown // count)
    travel = max(0, h - thumb_h)
    limit = max(1, count - shown)
    thumb_y = y + travel * top // limit
    draw.add_rect_filled(
        imgui.ImVec2(float(x), float(thumb_y)),
        imgui.ImVec2(float(x + w), float(thumb_y + thumb_h)),
        _packed(palette().scrollbar_thumb),
    )


def _draw_button_row(
    draw: imgui.ImDrawList,
    view: ModalViewState,
    measure: TextMeasure,
    *,
    ox: int,
    panel_w: int,
    y: int,
) -> tuple[Rect, ...]:
    """Buttons along the bottom right of the panel, in option order."""
    widths = button_widths(measure, view.options)
    total_w, height = measure_button_row(measure, view.options)
    x = ox + panel_w - panel_pad_x() - total_w
    rects: list[Rect] = []
    for index, label in enumerate(view.options):
        rect = (x, y, widths[index], height)
        draw_modal_button(
            draw,
            rect,
            label,
            view.option_roles[index],
            measure,
            focused=_button_focused(view, index, rect),
        )
        rects.append(rect)
        x += widths[index] + button_gap()
    return tuple(rects)


def _draw_text_buttons(
    draw: imgui.ImDrawList,
    view: ModalViewState,
    measure: TextMeasure,
    *,
    ox: int,
    panel_w: int,
    y: int,
    line_h: int,
) -> tuple[Rect, ...]:
    widths = button_widths(measure, TEXT_BUTTON_LABELS)
    total_w, height = measure_button_row(measure, TEXT_BUTTON_LABELS)
    bx = ox + panel_w - panel_pad_x() - total_w
    buttons_focused = view.focus_region == TextFocusRegion.BUTTONS
    field_focused = view.focus_region == TextFocusRegion.FIELD
    rects: list[Rect] = []
    for index, label in enumerate(TEXT_BUTTON_LABELS):
        width = widths[index]
        rect = (bx, y, width, height)
        focused = buttons_focused and view.button_index == index
        # The caret stays put while editing. The button under the pointer
        # still takes the hover highlight; only a click leaves the field.
        pointer_hover = view.editing and _pointer_inside(rect)
        draw_modal_button(
            draw,
            rect,
            label,
            ButtonRole.PRIMARY if index == 0 else ButtonRole.PLAIN,
            measure,
            focused=focused or pointer_hover,
            off=field_focused and not pointer_hover,
        )
        rects.append(rect)
        bx += width + button_gap()
    return tuple(rects)


def dialog_left(area: tuple[int, int], screen_w: int, width: int) -> int:
    """Left edge of a *width* dialog: centred on screen, then moved only as far
    as it takes to fit in *area*, an ``(x, width)`` span.

    A dialog wider than the area covers what is beside it rather than leaving
    the screen.
    """
    area_x, area_w = area
    left = min((screen_w - width) // 2, area_x + area_w - width)
    return max(0, min(max(left, area_x), screen_w - width))


class ModalPlacement:
    """Where an open dialog sits, and what its text fields are scrolled to,
    kept across frames so it holds still.

    A dialog opens centred top to bottom. While it stays open (the same ``serial``, on the
    same screen) its width never shrinks, and its top edge stays put, so
    showing or hiding a field, or a changing summary, grows or shrinks it
    only at the bottom. It moves up only to stay on screen.
    """

    def __init__(self) -> None:
        self._key: tuple[int, int, int] | None = None
        self._width = 0
        self._top = 0
        self.text_scrolls: dict[int, TextScroll] = {}

    def place(
        self, serial: int, screen: tuple[int, int], size: tuple[int, int]
    ) -> tuple[int, int]:
        """The panel's width and top for a dialog measured at *size*."""
        screen_w, screen_h = screen
        width, height = size
        key = (serial, screen_w, screen_h)
        if key != self._key:
            self._key = key
            self._width = width
            self.text_scrolls = {}
            self._top = max(0, (screen_h - height) // 2)
        self._width = min(max(self._width, width), screen_w)
        top = min(self._top, max(0, screen_h - height))
        return self._width, top


class ModalSurface:
    """Centred modal window. ``modal`` keeps the top-layer scrim up.

    ``area`` is the ``(x, width)`` span it keeps to when it fits, the whole
    screen by default.

    ``intent`` is the pointer result of the last ``draw`` (one, or None).
    ``panel_rect``, ``option_rects``, ``text_button_rects``, and
    ``text_field_rect`` (the field with the caret) are that frame's hit
    targets, in screen pixels.
    ``passthrough`` returns rects, read at draw time, where a press does not
    cancel.
    """

    modal = True

    def __init__(
        self,
        view: ModalViewState,
        measure: TextMeasure,
        *,
        passthrough: Callable[[], tuple[Rect, ...]] = tuple,
        placement: ModalPlacement | None = None,
        area: tuple[int, int] | None = None,
    ) -> None:
        self.view = view
        self.measure = measure
        self._passthrough = passthrough
        self._placement = placement
        self._area = area
        self.intent: ModalPointerIntent | None = None
        self.panel_rect: Rect | None = None
        self.option_rects: tuple[Rect, ...] = ()
        self.text_button_rects: tuple[Rect, ...] = ()
        self._form_hits: tuple[_FormHit, ...] = ()
        self._form_controls: dict[int, Rect] = {}
        self._list_hits: tuple[_ListHit, ...] = ()
        self._scroll_rect: Rect | None = None
        self.choice_list_rows: tuple[Rect, ...] = ()
        self.text_field_rect: Rect | None = None
        self._text_field_hits: tuple[_TextFieldHit, ...] = ()

    def draw(self) -> Rect:
        self.intent = None
        self.panel_rect = None
        self.option_rects = ()
        self.text_button_rects = ()
        self._form_hits = ()
        self._form_controls = {}
        self._list_hits = ()
        self._scroll_rect = None
        self.choice_list_rows = ()
        self.text_field_rect = None
        self._text_field_hits = ()

        display = imgui.get_io().display_size
        screen_w = max(1, int(display.x))
        screen_h = max(1, int(display.y))
        line_gap = tuning_ui_metrics().line_gap
        view = self.view
        if view.kind == ModalKind.TEXT:
            panel_w, panel_h = measure_text_panel(
                self.measure,
                view,
                line_gap=line_gap,
                screen_w=screen_w,
                screen_h=screen_h,
            )
        else:
            panel_w, panel_h = measure_panel(
                self.measure, view, line_gap=line_gap, screen_w=screen_w
            )

        if self._placement is None:
            top = (screen_h - panel_h) // 2
        else:
            panel_w, top = self._placement.place(
                view.serial, (screen_w, screen_h), (panel_w, panel_h)
            )
        left = dialog_left(self._area or (0, screen_w), screen_w, panel_w)
        imgui.set_next_window_pos(
            imgui.ImVec2(float(left), float(top)), imgui.Cond_.always
        )
        imgui.set_next_window_size(
            imgui.ImVec2(float(panel_w), float(panel_h)),
            imgui.Cond_.always,
        )
        # Pad is inside the measured size. Zero ImGui padding keeps that inset.
        # Pop however many pushes landed so a failure between them cannot leak.
        pushed = 0
        begun = False
        try:
            imgui.push_style_var(
                imgui.StyleVar_.window_padding, imgui.ImVec2(0.0, 0.0)
            )
            pushed += 1
            imgui.push_style_var(
                imgui.StyleVar_.window_border_size, float(BORDER_WIDTH)
            )
            pushed += 1
            with floating_surface():
                imgui.begin(_MODAL_WINDOW, None, _MODAL_FLAGS)
            begun = True
            _raise_modal()
            pos = imgui.get_window_pos()
            size = imgui.get_window_size()
            ox, oy = int(pos.x), int(pos.y)
            if view.kind == ModalKind.TEXT:
                self._draw_text(ox, oy, panel_w, line_gap, screen_w, screen_h)
            else:
                self._draw_standard(ox, oy, panel_w, line_gap, screen_w)
            panel = (ox, oy, max(0, int(size.x)), max(0, int(size.y)))
            self.panel_rect = panel
            self._record_pointer(panel)
        finally:
            try:
                if begun:
                    imgui.end()
            finally:
                if pushed:
                    imgui.pop_style_var(pushed)
        self._draw_form_choice()
        return panel

    def _draw_form_choice(self) -> None:
        """The open combo list of a form row, above the panel. It owns the pointer."""
        choice = self.view.form_choice
        if choice is None:
            return
        anchor = self._form_controls.get(int(choice.target))
        if anchor is None:
            return
        pointer = draw_choice_list(
            "modal-choice-list", choice, self.measure, anchor=anchor
        )
        self.choice_list_rows = pointer.rows
        if pointer.picked is not None:
            self.intent = ModalPointerIntent(
                ModalPointerKind.PICK_FORM_CHOICE, value=pointer.picked
            )
        elif pointer.outside:
            self.intent = ModalPointerIntent(ModalPointerKind.CLOSE_FORM_CHOICE)
        elif pointer.hovered is not None:
            self.intent = ModalPointerIntent(
                ModalPointerKind.HOVER_FORM_CHOICE, value=pointer.hovered
            )

    def _draw_standard(
        self, ox: int, oy: int, panel_w: int, line_gap: int, screen_w: int
    ) -> None:
        view = self.view
        measure = self.measure
        line_h = measure.get_linesize()
        x = ox + panel_pad_x()
        y = oy + panel_pad_y()
        draw = imgui.get_window_draw_list()
        has_message = view.message is not None or view.body is not None
        has_labeled = bool(view.labeled_lines)
        has_bar = view.progress_fraction is not None
        if view.message is not None:
            lines = title_lines(measure, view, screen_w=screen_w)
            y = _draw_title_bar(
                draw,
                (ox, oy, panel_w),
                x,
                y,
                lines,
                line_h,
                line_gap,
            )
        banner = banner_size(view, line_h, screen_w=screen_w)
        if view.banner is not None and banner is not None:
            y += panel_pad_y()
            banner_w, banner_h = banner
            draw_logo(
                draw,
                view.banner,
                (ox + (panel_w - banner_w) // 2, y, banner_w, banner_h),
                backdrop=palette().surface_bg,
            )
            y += banner_h
        if view.body is not None:
            if view.message is not None:
                y += panel_pad_y()
            y = _draw_line_block(
                draw,
                x,
                y,
                body_lines(measure, view, screen_w=screen_w),
                palette().value,
                line_h,
                line_gap,
            )
        results = has_form_results(view)
        if has_labeled:
            if has_message:
                y += line_h + line_gap
            y = _draw_labeled(
                draw,
                x,
                y,
                panel_labeled_lines(measure, view, screen_w=screen_w),
                measure,
                line_h,
                line_gap,
            )
        if has_bar:
            if has_message or has_labeled:
                y += line_h + line_gap
            bar_h = progress_bar_height()
            draw_progress_bar(
                draw,
                (x, y, panel_w - panel_pad_x() * 2, bar_h),
                view.progress_fraction or 0.0,
            )
            y += bar_h
        if view.form_rows or results:
            if has_message:
                y += line_h
            form_top = y
            y, self._form_hits, self._form_controls = _draw_form_rows(
                draw,
                view,
                measure,
                ox=ox,
                panel_w=panel_w,
                y=y,
                line_h=line_h,
                line_gap=line_gap,
            )
            if form_scrolls(view):
                self._scroll_rect = (x, form_top, panel_w - panel_pad_x() * 2, y - form_top)
            if results:
                if view.form_rows:
                    divider_h = form_divider_height(line_h)
                    _draw_rule(draw, x, ox + panel_w - panel_pad_x(), y + divider_h // 2)
                    y += divider_h
                y = _draw_form_results(draw, x, y, view, measure, line_h, line_gap)
        if view.list_rows:
            if has_message:
                y += line_h
            y, self._list_hits, self._scroll_rect = _draw_list_rows(
                draw, view, measure, ox=ox, panel_w=panel_w, y=y, line_h=line_h
            )
        if view.options:
            if has_message or has_labeled or has_bar:
                y += line_h + line_gap
            self.option_rects = _draw_button_row(
                draw, view, measure, ox=ox, panel_w=panel_w, y=y
            )

    def _draw_text(
        self,
        ox: int,
        oy: int,
        panel_w: int,
        line_gap: int,
        screen_w: int,
        screen_h: int,
    ) -> None:
        view = self.view
        measure = self.measure
        line_h = measure.get_linesize()
        section_gap = line_h + line_gap
        x = ox + panel_pad_x()
        content_w = panel_w - panel_pad_x() * 2
        y = oy + panel_pad_y()
        draw = imgui.get_window_draw_list()
        stride = line_h + line_gap

        cta = text_cta_lines(view)
        y = _draw_title_bar(
            draw,
            (ox, oy, panel_w),
            x,
            y,
            list(cta[:1]),
            line_h,
            line_gap,
            clip_w=content_w,
        )
        intro = text_intro_lines(measure, view, screen_w=screen_w)
        if intro:
            y += panel_pad_y()
            for index, line in enumerate(intro):
                _text(draw, x, y + index * stride, line, palette().value)
            y += len(intro) * stride
        for line in cta[1:]:
            y += panel_pad_y()
            with _clipped(draw, (x, y, content_w, line_h)):
                _text(draw, x, y, line, palette().disabled)
            y += line_h
        y += section_gap

        error = text_error_line(view)
        blocks = text_blocks(
            measure,
            view,
            line_gap=line_gap,
            screen_w=screen_w,
            screen_h=screen_h,
            scrolls=None if self._placement is None else self._placement.text_scrolls,
        )
        hits: list[_TextFieldHit] = []
        for index, block in enumerate(blocks):
            if index:
                y += line_gap * 2
            heading = block.field.heading
            if heading is not None:
                y += form_heading_height(line_h, first=index == 0)
                heading_y = y - form_row_height(line_h) + form_row_pad_y()
                _text(draw, x, heading_y, heading, palette().subheading)
            if block.field.choice is not None:
                y = self._draw_text_choice(
                    draw, block.field, (ox, oy, panel_w), (x, y, content_w), line_gap
                )
                continue
            hit, y = self._draw_text_field(
                draw, block, (ox, oy, panel_w), (x, y, content_w), line_gap
            )
            hits.append(hit)
        self._text_field_hits = tuple(hits)
        if self._placement is not None:
            for block in blocks:
                self._scroll_text(block, block.first_line)

        for line in text_info_lines(measure, view, screen_w=screen_w):
            y += line_gap
            _text(draw, x, y, line, palette().highlight)
            y += line_h
        if error is not None:
            y += line_gap
            with _clipped(draw, (x, y, content_w, line_h)):
                _text(draw, x, y, error, palette().highlight)
            y += line_h
        y += section_gap
        self.text_button_rects = _draw_text_buttons(
            draw,
            view,
            measure,
            ox=ox,
            panel_w=panel_w,
            y=y,
            line_h=line_h,
        )

    def _scroll_text(self, block: TextBlock, first_line: int) -> None:
        """Show *block*'s field from *first_line* until its text or caret changes."""
        if self._placement is not None:
            field = block.field
            last = len(block.lines) - len(block.visible)
            self._placement.text_scrolls[field.index] = TextScroll(
                max(0, min(first_line, last)), field.draft, field.caret_index
            )

    def _draw_text_choice(
        self,
        draw: imgui.ImDrawList,
        field: TextFieldView,
        panel: tuple[int, int, int],
        at: tuple[int, int, int],
        line_gap: int,
    ) -> int:
        """A field that is a choice, from *at* (x, y, width): its label, then
        its options, as tall as a text field's box. Returns the y under it."""
        view = self.view
        row = field.choice
        assert row is not None
        x, y, width = at
        line_h = self.measure.get_linesize()
        _text(draw, x, y, field.label, palette().label)
        y += line_h + line_gap
        height = line_h + text_box_pad() * 2
        if row.focused:
            ox, oy, panel_w = panel
            hx, hy, hw, hh = focus_highlight_rect(
                self.measure, panel_width=panel_w, y=y - oy, line_h=height
            )
            _highlight_option(draw, (ox + hx, oy + hy, hw, hh))
        rect = (x, y, width, height)
        open_row = None if view.form_choice is None else view.form_choice.target
        self._form_controls[field.index] = rect
        self._form_hits += tuple(
            _draw_form_control(
                draw,
                self.measure,
                row,
                field.index,
                rect=rect,
                open_=open_row == field.index,
                hover=open_row is None,
            )
        )
        return y + height

    def _draw_text_field(
        self,
        draw: imgui.ImDrawList,
        block: TextBlock,
        panel: tuple[int, int, int],
        at: tuple[int, int, int],
        line_gap: int,
    ) -> tuple[_TextFieldHit, int]:
        """One field from *at* (x, y, width), with its label and box when the
        dialog labels them. Returns it and the y under it."""
        view = self.view
        measure = self.measure
        line_h = measure.get_linesize()
        field = block.field
        active = not view.text_fields or field.index == view.text_field_index
        x, y, width = at
        rect = press_rect = (x, y, width, block.height)
        if view.text_fields:
            _text(draw, x, y, field.label, palette().label)
            y += line_h + line_gap
            pad = text_box_pad()
            press_rect = (x, y, width, block.height + pad * 2)
            rect = (x + pad, y + pad, width - pad * 2, block.height)
        x, y, width, height = rect
        bottom = press_rect[1] + press_rect[3]
        visual_caret, caret_col = block.caret
        visible = block.visible
        scroll_x = 0
        if field.single_line:
            scroll_x = single_line_scroll_x(measure, visible[0], caret_col, width)

        if active and not view.editing and view.focus_region == TextFocusRegion.FIELD:
            ox, oy, panel_w = panel
            hx, hy, hw, hh = focus_highlight_rect(
                measure,
                panel_width=panel_w,
                y=press_rect[1] - oy,
                line_h=press_rect[3],
            )
            _highlight_option(draw, (ox + hx, oy + hy, hw, hh))
        if view.text_fields:
            typing = active and view.editing
            bx, by, bw, bh = press_rect
            draw.add_rect(
                imgui.ImVec2(float(bx), float(by)),
                imgui.ImVec2(float(bx + bw), float(by + bh)),
                _packed(palette().panel_focus_edge if typing else palette().panel_edge),
            )

        with _clipped(draw, rect):
            if active and view.selection is not None:
                _draw_text_selection(
                    draw,
                    measure,
                    field.draft,
                    block.lines,
                    view.selection,
                    first_line=block.first_line,
                    visible_count=len(visible),
                    origin=(x - scroll_x, y),
                    line_h=line_h,
                    line_gap=line_gap,
                )
            for index, line in enumerate(visible):
                line_y = y + index * (line_h + line_gap)
                _text(draw, x - scroll_x, line_y, line, palette().value)
            if active and view.caret_visible and 0 <= visual_caret < len(visible):
                caret_text = visible[visual_caret]
                column = max(0, min(caret_col, len(caret_text)))
                caret_x = x + measure.size(caret_text[:column])[0] - scroll_x
                caret_y = y + visual_caret * (line_h + line_gap)
                draw.add_rect_filled(
                    imgui.ImVec2(float(caret_x), float(caret_y)),
                    imgui.ImVec2(
                        float(caret_x + CARET_WIDTH), float(caret_y + line_h)
                    ),
                    _packed(palette().highlight),
                )
        if active:
            self.text_field_rect = rect
        return _TextFieldHit(block, rect, press_rect, scroll_x, line_gap), bottom

    def _record_pointer(self, panel: Rect) -> None:
        progress = self.view.kind == ModalKind.PROGRESS
        if progress and not self.view.options:
            return
        if self.view.form_choice is not None:
            # The open list takes the pointer; see _draw_form_choice.
            return
        io = imgui.get_io()
        if self.view.form_step_held is not None:
            # A held stepper arrow owns the pointer until the button comes up.
            if not io.mouse_down[0]:
                self.intent = ModalPointerIntent(ModalPointerKind.RELEASE_FORM_STEP)
            return
        pos = io.mouse_pos
        x, y = float(pos.x), float(pos.y)
        clicked = bool(io.mouse_clicked[0])
        if any(_contains(rect, x, y) for rect in self._passthrough()):
            return
        if self.view.kind == ModalKind.TEXT:
            self._record_text(panel, x, y, clicked)
            return
        hit = _index_at(self.option_rects, x, y)
        if hit is not None:
            request_pointer(PointerShape.HAND)
        if clicked and hit is not None:
            self.intent = ModalPointerIntent(
                ModalPointerKind.ACTIVATE_OPTION, index=hit
            )
            return
        if clicked and self._record_form_click(x, y):
            return
        if self._record_list(x, y, clicked):
            return
        if clicked and not progress and not _contains(panel, x, y):
            self.intent = ModalPointerIntent(ModalPointerKind.CANCEL)
            return
        if hit is not None:
            self.intent = ModalPointerIntent(
                ModalPointerKind.HOVER_OPTION, index=hit
            )

    def _record_list(self, x: float, y: float, clicked: bool) -> bool:
        """A click on an icon runs it; on a row it takes the keys, or flips a
        checklist row's tick. Hovering an icon focuses it; the wheel scrolls
        the rows."""
        rows = self._scroll_rect
        wheel = imgui.get_io().mouse_wheel
        if rows is not None and wheel and _contains(rows, x, y):
            self.intent = ModalPointerIntent(
                ModalPointerKind.SCROLL_ROWS, value=-1 if wheel > 0 else 1
            )
            return True
        for hit in reversed(self._list_hits):
            if not _contains(hit.rect, x, y):
                continue
            if hit.action is None and self.view.list_checklist:
                request_pointer(PointerShape.HAND)
                if clicked:
                    self.intent = ModalPointerIntent(
                        ModalPointerKind.TOGGLE_LIST_ROW, index=hit.row
                    )
                return True
            if hit.action is None:
                if clicked:
                    self.intent = ModalPointerIntent(
                        ModalPointerKind.FOCUS_LIST_ROW, index=hit.row
                    )
                    return True
                return False
            request_pointer(PointerShape.HAND)
            kind = (
                ModalPointerKind.RUN_LIST_ACTION
                if clicked
                else ModalPointerKind.HOVER_LIST_ACTION
            )
            self.intent = ModalPointerIntent(kind, index=hit.row, value=hit.action)
            return True
        return False

    def _record_form_click(self, x: float, y: float) -> bool:
        """Take the smallest part under the pointer: a control over its row."""
        for form_hit in reversed(self._form_hits):
            if _contains(form_hit.rect, x, y):
                self.intent = ModalPointerIntent(
                    form_hit.kind, index=form_hit.row, value=form_hit.value
                )
                return True
        return False

    def _record_text(
        self, panel: Rect, x: float, y: float, clicked: bool
    ) -> None:
        field = next(
            (hit for hit in self._text_field_hits if _contains(hit.press_rect, x, y)),
            None,
        )
        button = _index_at(self.text_button_rects, x, y)
        wheel = imgui.get_io().mouse_wheel
        if field is not None and wheel:
            step = -_TEXT_WHEEL_LINES if wheel > 0 else _TEXT_WHEEL_LINES
            self._scroll_text(field.block, field.block.first_line + step)
        if clicked and self._record_form_click(x, y):
            return
        if field is not None:
            request_pointer(PointerShape.TEXT)
        elif button is not None:
            request_pointer(PointerShape.HAND)
        if field is not None and imgui.is_mouse_double_clicked(0):
            self.intent = _field_intent(
                ModalPointerKind.SELECT_TEXT_WORD, field, self._caret_at(field, x, y)
            )
            return
        if clicked and field is not None:
            extend = self.view.editing and imgui.get_io().key_shift
            self.intent = _field_intent(
                ModalPointerKind.EXTEND_TEXT_SELECTION
                if extend
                else ModalPointerKind.FOCUS_TEXT_FIELD,
                field,
                self._caret_at(field, x, y),
            )
            return
        dragged = self._dragged_field()
        if dragged is not None:
            self.intent = _field_intent(
                ModalPointerKind.EXTEND_TEXT_SELECTION,
                dragged,
                self._caret_at(dragged, x, y),
            )
            return
        if clicked and button is not None:
            self.intent = ModalPointerIntent(
                ModalPointerKind.ACTIVATE_TEXT_BUTTON, index=button
            )
            return
        if clicked and not _contains(panel, x, y):
            self.intent = ModalPointerIntent(ModalPointerKind.CANCEL)
            return
        if field is not None:
            self.intent = _field_intent(ModalPointerKind.HOVER_TEXT_FIELD, field)
            return
        # Hover must not steal the caret. A click on the button is
        # ACTIVATE_TEXT_BUTTON, which commits or discards and runs it.
        if button is not None and not self.view.editing:
            self.intent = ModalPointerIntent(
                ModalPointerKind.HOVER_TEXT_BUTTON, index=button
            )

    def _dragged_field(self) -> _TextFieldHit | None:
        """The field being edited, while a press in it is held and has moved."""
        if not self.view.editing or not imgui.is_mouse_dragging(0, 0.0):
            return None
        pos = imgui.get_io().mouse_pos
        delta = imgui.get_mouse_drag_delta(0, 0.0)
        x, y = float(pos.x - delta.x), float(pos.y - delta.y)
        for hit in self._text_field_hits:
            if hit.block.field.index == self.view.text_field_index and _contains(
                hit.press_rect, x, y
            ):
                return hit
        return None

    def _caret_at(self, hit: _TextFieldHit, x: float, y: float) -> int:
        return caret_index_at_point(
            hit.block.field.draft,
            list(hit.block.lines),
            hit.block.first_line,
            int(x - hit.rect[0]),
            int(y - hit.rect[1]),
            self.measure,
            hit.line_gap,
            hit.scroll_x,
        )


def _field_intent(
    kind: ModalPointerKind, hit: _TextFieldHit, caret_index: int | None = None
) -> ModalPointerIntent:
    return ModalPointerIntent(
        kind, index=hit.block.field.index, caret_index=caret_index
    )
