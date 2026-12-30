"""Inspector value controls: steppers, choices, icon buttons, and the colour picker."""

from __future__ import annotations

from collections.abc import Hashable
from typing import TYPE_CHECKING

from imgui_bundle import imgui

from cleave.choice import choice_kind, ChoiceKind
from cleave.viz.choice_layout import (
    choice_width,
    combo_width,
    rect_contains,
    rect_index_at,
)
from cleave.viz.choice_widgets import (
    ChoiceTone,
    draw_choice_list,
    draw_combo,
    draw_segments,
)
from cleave.viz.breadcrumbs import CRUMB_ELLIPSIS, CRUMB_SEPARATOR, fit_crumbs
from cleave.viz.icon_button import (
    box_contains,
    box_index_at,
    icon_box,
    icon_gap,
    icon_row,
    text_box,
)
from cleave.viz.imgui_icon_button import glyph_drop, paint_box, paint_hover
from cleave.viz.imgui_theme import first_line_band, rgba, row_band_side, second_line_drop
from cleave.viz.inspector import InspectorRow
from cleave.viz.pointer_cursor import PointerShape, request_pointer
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import (
    second_choice_target,
    apply_field_choice,
    apply_field_horizontal,
    apply_field_nav_button,
    apply_field_travel,
    row_inert,
    row_spec,
    RowNavButton,
    section_lock_blocks_mutation,
)
from cleave.viz.shell_context import ShellContext
from cleave.viz.shell_widgets import (
    cluster_widths,
    drag_travel_sec,
    draw_button,
    ImguiTextSizer,
    row_text_y,
    selectable_label_origin,
    smoothed_drag_speed,
    value_drag_steps,
    VALUE_DRAG_THRESHOLD_PX,
)
from cleave.viz.text_fit import fit_text_to_width
from cleave.viz.theme import palette, tuning_ui_metrics, ui_chrome_px
from cleave.viz.tooltips import show_tooltip
from cleave.viz.value_nudge import (
    centre_pad,
    nudge_arrow_box,
    nudge_arrow_rects,
    nudge_hit_at,
    nudge_press_skips_row,
    NudgeRect,
)

if TYPE_CHECKING:
    from cleave.viz.preset_browser import BrowserCrumb
    from cleave.viz.controls import TuningControls
    from cleave.viz.row_spec import RowChoice, RowSpec
    from cleave.viz.tuning_view_state import TuningViewState

# Extra space between the menu-bar rule and the first popup row.
# Space above and below a segment or combo box, around the row's text line.
_CHOICE_PAD_Y = 1.0
# Space between a row's two dropdowns.
_CHOICE_GAP_X = 6
_SWATCH_ASPECT = 1.6
_SWATCH_GAP = 6.0
_PICKER_WINDOW = "##colour-picker"


def colour_picker_origin(
    anchor: tuple[float, float, float],
    size: tuple[float, float],
    display: tuple[float, float],
) -> tuple[float, float]:
    """Top-left of a colour picker *size* opened from a swatch at *anchor*
    (left, top, bottom), so all of it shows on *display*.

    It opens under the swatch, or over it when there is no room below and
    more room above, and is then pushed back onto the display at each edge.
    """
    left, top, bottom = anchor
    width, height = size
    display_w, display_h = display
    y = bottom
    if bottom + height > display_h and top - height >= 0.0:
        y = top - height
    elif bottom + height > display_h:
        y = display_h - height
    x = min(left, display_w - width)
    return max(0.0, x), max(0.0, y)

_PICKER_FLAGS = (
    int(imgui.WindowFlags_.no_title_bar)
    | int(imgui.WindowFlags_.no_resize)
    | int(imgui.WindowFlags_.no_move)
    | int(imgui.WindowFlags_.no_saved_settings)
    | int(imgui.WindowFlags_.always_auto_resize)
)
_PICKER_COLOUR_FLAGS = (
    int(imgui.ColorEditFlags_.no_alpha)
    | int(imgui.ColorEditFlags_.no_side_preview)
    | int(imgui.ColorEditFlags_.display_hex)
)


def apply_value_drag(
    controls: TuningControls,
    desc: RowDescriptor,
    delta_x: float,
    accum: float,
    *,
    speed: float = 0.0,
    threshold: float = VALUE_DRAG_THRESHOLD_PX,
) -> tuple[float, bool]:
    """Apply one Left/Right step per *threshold* pixels of horizontal motion.

    *delta_x* is this frame's mouse delta, added to *accum*. Rightward motion
    is ``forward=True``. ``large`` stays false. A refused mutation still
    consumes its steps so those pixels are not retried later. At a high
    *speed*, in pixels a second, each step takes a time further.

    Returns the leftover accumulator and whether this call consumed a step.
    """
    steps, remaining = value_drag_steps(accum + delta_x, threshold)
    if steps == 0:
        return remaining, False
    forward = steps > 0
    for _ in range(abs(steps)):
        apply_field_travel(controls, desc, forward, drag_travel_sec(speed))
    return remaining, True


def stepper_value_box(
    parts: list[tuple[str, imgui.ImVec4]],
) -> tuple[tuple[float, float, float, float], NudgeRect, NudgeRect]:
    """The value's box between a stepper's two arrows, and the arrows' hit rects.

    Read while the row's selectable is the current item. The box runs from
    the back arrow's square to the forward arrow's, one band tall.
    """
    rect_min = imgui.get_item_rect_min()
    rect_max = imgui.get_item_rect_max()
    back, forward = nudge_arrow_rects(
        rect_min.x,
        rect_min.y,
        rect_max.x,
        rect_max.y,
        cluster_widths(parts),
        frame_pad_x=imgui.get_style().frame_padding.x,
    )
    side = row_band_side()
    left = back.min_x + side
    right = forward.max_x - side
    return (left, rect_min.y, right - left, side), back, forward


def row_icon_boxes(
    start_x: float, band: tuple[float, float], count: int
) -> tuple[tuple[float, float, float, float], ...]:
    """Square boxes for a row's icon buttons, left to right from *start_x*."""
    side = band[1] - band[0]
    return tuple(icon_box(x, band) for x in icon_row(start_x, count, side, icon_gap()))


def list_item_choice_columns(
    label: str, choice: RowChoice
) -> tuple[float, float]:
    """Where a list item's dropdowns start, from its label's left edge: the
    first one, just after *label*, and the second, just after the first."""
    first = imgui.calc_text_size(f"{label}  ").x
    width = choice_width(ImguiTextSizer(), choice.labels(), combo=choice.combo)
    return first, first + width + int(round(ui_chrome_px(_CHOICE_GAP_X)))


class ValueControls:
    """The controls right of an inspector row's label, and their gestures.

    ``choice_rects`` is this frame's segment or combo rect for each choice
    row; an open list hangs from its row's rect. ``press_swallowed`` is true
    from a press one of these controls took until the button comes up, so
    the row under it does not also act. ``value_drag_crossed`` is true once
    a held value has stepped.
    """

    def __init__(self, context: ShellContext) -> None:
        self._ctx = context
        self.choice_rects: dict[Hashable, tuple[int, int, int, int]] = {}
        self.choice_list_rows: tuple[tuple[int, int, int, int], ...] = ()
        self.value_drag_accum = 0.0
        self._value_drag_speed = 0.0
        self.value_drag_crossed = False
        self.press_swallowed = False
        # True once a control on the row being drawn has the pointer, so the
        # row's own tooltip stays out of the way.
        self.control_hovered = False
        # The swatch the picker opened from: left, top, and bottom.
        self._picker_anchor = (0.0, 0.0, 0.0)
        # The open picker's screen rect from its last draw, for pointer routing.
        self._picker_rect: tuple[float, float, float, float] | None = None
        # Widest value each stepped row has shown, in characters, so its arrows
        # hold still as the number changes. The shell font is monospace.
        self._stepper_chars: dict[tuple[RowKind, int], int] = {}

    def handle_colour_swatch(
        self,
        state: TuningViewState,
        row: InspectorRow,
        desc: RowDescriptor,
        spec: RowSpec,
        parts: list[tuple[str, imgui.ImVec4]],
        clicked: bool,
    ) -> bool:
        """Paint the swatch left of the hex value. True when it took the click."""
        if spec.colour_target is None:
            return False
        target = spec.colour_target(self._ctx.controls, desc)
        line = imgui.get_text_line_height()
        rect_min = imgui.get_item_rect_min()
        rect_max = imgui.get_item_rect_max()
        pad = imgui.get_style().frame_padding.x
        text_w = sum(cluster_widths(parts))
        right = rect_max.x - pad - text_w - ui_chrome_px(_SWATCH_GAP)
        y = row_text_y(rect_min.y)
        swatch_min = imgui.ImVec2(right - line * _SWATCH_ASPECT, y)
        swatch_max = imgui.ImVec2(right, y + line)
        draw = imgui.get_window_draw_list()
        if target.current is not None:
            draw.add_rect_filled(
                swatch_min, swatch_max, imgui.get_color_u32(rgba(target.current))
            )
        draw.add_rect(swatch_min, swatch_max, imgui.get_color_u32(rgba(palette().button_border)))
        if not imgui.is_mouse_hovering_rect(swatch_min, swatch_max):
            return False
        locked = section_lock_blocks_mutation(state, desc)
        if not locked and imgui.is_window_hovered():
            request_pointer(PointerShape.HAND)
        if clicked and not locked:
            self._ctx.controls.inspector.focus_row(row)
            self._ctx.controls.inline_edit.begin_colour(desc, target)
            self._picker_anchor = (swatch_min.x, swatch_min.y, swatch_max.y)
        return True

    def colour_picker_contains(self, x: float, y: float) -> bool:
        """Whether the open colour picker, as last drawn, covers (*x*, *y*)."""
        rect = self._picker_rect
        if rect is None or self._ctx.controls.inline_edit.colour_edit is None:
            return False
        left, top, width, height = rect
        return left <= x < left + width and top <= y < top + height

    def raise_colour_picker(self) -> None:
        """Bring the open colour picker in front of the shell's chrome.

        It draws inside the inspector pass, before the panel outlines and the
        splitter grips, which are raised in front of the panels.
        """
        if self._ctx.controls.inline_edit.colour_edit is None:
            return
        window = imgui.internal.find_window_by_name(_PICKER_WINDOW)
        if window is not None:
            imgui.internal.bring_window_to_display_front(window)

    def draw_colour_picker(self) -> None:
        """The picker window for the colour being edited, updating it live."""
        inline = self._ctx.controls.inline_edit
        edit = inline.colour_edit
        if edit is None:
            self._picker_rect = None
            return
        # Its size from the last frame it drew; a first open has none yet.
        window = imgui.internal.find_window_by_name(_PICKER_WINDOW)
        size = (0.0, 0.0) if window is None else (window.size.x, window.size.y)
        display = imgui.get_io().display_size
        x, y = colour_picker_origin(
            self._picker_anchor, size, (display.x, display.y)
        )
        imgui.set_next_window_pos(imgui.ImVec2(x, y), imgui.Cond_.always)
        imgui.begin(_PICKER_WINDOW, None, _PICKER_FLAGS)
        try:
            # Read before the widgets: a press on the picker makes it the
            # active item, and ImGui then reports the window as not hovered.
            hovered = imgui.is_window_hovered(
                imgui.HoveredFlags_.root_and_child_windows
                | imgui.HoveredFlags_.allow_when_blocked_by_active_item
            )
            value = edit.value if edit.value is not None else palette().value
            changed, picked = imgui.color_picker3(
                "##colour",
                [channel / 255.0 for channel in value],
                _PICKER_COLOUR_FLAGS,
            )
            if changed:
                inline.set_colour(
                    tuple(int(round(channel * 255.0)) for channel in picked)
                )
            done = draw_button("Done")
            if edit.target.optional:
                imgui.same_line()
                cleared = draw_button("None")
                if cleared:
                    inline.set_colour(None)
                    done = True
            if done or (imgui.is_mouse_clicked(0) and not hovered):
                inline.finish()
            pos = imgui.get_window_pos()
            size = imgui.get_window_size()
            self._picker_rect = (pos.x, pos.y, size.x, size.y)
        finally:
            imgui.end()

    def handle_nav_buttons(
        self,
        state: TuningViewState,
        row: InspectorRow,
        desc: RowDescriptor,
        label: str | None,
        buttons: tuple[RowNavButton, ...],
        value_color: imgui.ImVec4,
        *,
        stepped: bool,
        activated: bool,
        two_line: bool,
        end_x: float | None = None,
    ) -> None:
        """Paint the icon buttons, and take hover and press.

        The buttons follow *label*, or end at *end_x* (the row's right edge
        when that is None) when *label* is None. On a two-line row they cover
        the first line only.
        A press on a dimmed button is swallowed. Otherwise a double-click on
        it would reach the row and open a child directory.
        """
        origin_x, _text_y = selectable_label_origin()
        rect_min = imgui.get_item_rect_min()
        rect_max = imgui.get_item_rect_max()
        band = first_line_band(rect_min.y) if two_line else (rect_min.y, rect_max.y)
        side = band[1] - band[0]
        gap = icon_gap()
        if label is None:
            right_x = (
                rect_max.x - imgui.get_style().frame_padding.x
                if end_x is None
                else end_x
            )
            start_x = right_x - len(buttons) * (side + gap) + gap
        else:
            start_x = origin_x + imgui.calc_text_size(f"{label} ").x
        boxes = row_icon_boxes(start_x, band, len(buttons))
        blocked = not stepped or self._ctx.input_blocked()
        mouse = imgui.get_mouse_pos()
        hit = None if blocked else box_index_at(boxes, mouse.x, mouse.y)
        hold_armed = self._ctx.controls.value_nudge.armed
        available = [button.available(state, desc) for button in buttons]
        if hit is not None:
            self.control_hovered = True
            if buttons[hit].tooltip is not None:
                show_tooltip(buttons[hit].tooltip(state, desc))
        for index, (button, box) in enumerate(zip(buttons, boxes)):
            lit = index == hit and available[index] and not hold_armed
            if lit:
                request_pointer(PointerShape.HAND)
            paint_box(
                box,
                button.glyph,
                color=value_color if available[index] else palette().disabled,
                hovered=lit,
            )
        if not activated or hit is None:
            return
        self._ctx.controls.inspector.focus_row(row)
        if available[hit]:
            apply_field_nav_button(self._ctx.controls, desc, hit)
        self.clear_value_drag()
        self.press_swallowed = True

    def handle_path_crumbs(
        self,
        row: InspectorRow,
        desc: RowDescriptor,
        crumbs: tuple[BrowserCrumb, ...],
        value_color: tuple[int, int, int],
        icon: tuple[str, tuple[int, int, int]] | None,
        *,
        lead_x: float,
        enabled: bool,
        activated: bool,
    ) -> None:
        """The second line of a path row as folders a press jumps to.

        Coloured as in the preset browser: parent folders in the label colour,
        separators muted, the folder shown in the value colour. Parents that
        do not fit fold into an ellipsis that goes to the nearest of them. A
        press on a folder is swallowed, so it never opens a subfolder too.
        """
        origin_x, origin_y = selectable_label_origin()
        line = imgui.get_text_line_height()
        y = origin_y + second_line_drop()
        x = origin_x + lead_x
        right_x = imgui.get_item_rect_max().x - imgui.get_style().frame_padding.x
        draw = imgui.get_window_draw_list()
        dimmed = value_color in (palette().disabled, palette().locked)
        if icon is not None:
            glyph, accent = icon
            draw.add_text(
                imgui.ImVec2(x, y + glyph_drop(glyph)),
                imgui.get_color_u32(rgba(value_color if dimmed else accent)),
                glyph,
            )
            x += imgui.calc_text_size(f"{glyph} ").x
        sizer = ImguiTextSizer()
        labels = tuple(crumb.label for crumb in crumbs)
        slots = fit_crumbs(
            labels,
            max(1, int(right_x - x)),
            lambda text: int(imgui.calc_text_size(text).x),
            lambda text, px: fit_text_to_width(sizer, text, px),
        )
        last = len(labels) - 1
        separator_w = imgui.calc_text_size(CRUMB_SEPARATOR).x
        space_w = imgui.calc_text_size(" ").x
        band = (y, y + line)
        blocked = not enabled or self._ctx.input_blocked()
        mouse = imgui.get_mouse_pos()
        hit: int | None = None
        for position, slot in enumerate(slots):
            slot_x = x + slot.x
            if position:
                draw.add_text(
                    imgui.ImVec2(slot_x - separator_w, y),
                    imgui.get_color_u32(rgba(value_color if dimmed else palette().muted)),
                    CRUMB_SEPARATOR,
                )
            current = slot.index == last and slot.text != CRUMB_ELLIPSIS
            target = crumbs[slot.index].path
            if not current and target is not None and not blocked:
                box = text_box(slot_x - space_w / 2, slot.width, space_w, band)
                if box_contains(box, mouse.x, mouse.y):
                    self.control_hovered = True
                    paint_hover(box)
                    request_pointer(PointerShape.HAND)
                    show_tooltip(f"Go to {crumbs[slot.index].label}")
                    hit = slot.index
            if crumbs[slot.index].missing and slot.text != CRUMB_ELLIPSIS:
                color = palette().error_notification
            elif current or dimmed:
                color = value_color
            else:
                color = palette().label
            draw.add_text(imgui.ImVec2(slot_x, y), imgui.get_color_u32(rgba(color)), slot.text)
        if not activated or hit is None or desc.slot is None:
            return
        self._ctx.controls.inspector.focus_row(row)
        target = crumbs[hit].path
        if target is not None:
            self._ctx.controls.layer_mutations.browse_directory(desc.slot, target)
        self.clear_value_drag()
        self.press_swallowed = True

    def handle_value_nudge(
        self,
        row: InspectorRow,
        desc: RowDescriptor,
        parts: list[tuple[str, imgui.ImVec4]],
        *,
        repeatable: bool,
        activated: bool,
        two_line: bool,
        hand: bool,
    ) -> None:
        """Hover and press the painted side arrows. The value string is not a hit.

        On a two-line row the arrows cover the first line only. *hand* is
        False while a step would be refused, so the pointer stays an arrow.
        """
        if len(parts) != 3:
            return
        rect_min = imgui.get_item_rect_min()
        rect_max = imgui.get_item_rect_max()
        widths = cluster_widths(parts)
        pad = imgui.get_style().frame_padding.x
        arrows_max_y = first_line_band(rect_min.y)[1] if two_line else rect_max.y
        back_rect, forward_rect = nudge_arrow_rects(
            rect_min.x,
            rect_min.y,
            rect_max.x,
            arrows_max_y,
            widths,
            frame_pad_x=pad,
        )
        blocked = self._ctx.input_blocked()
        mouse = imgui.get_mouse_pos()
        hit = (
            None
            if blocked
            else nudge_hit_at(mouse.x, mouse.y, back_rect, forward_rect)
        )
        hold = self._ctx.controls.value_nudge
        held_here = hold.armed and hold.desc == desc
        hover_forward: bool | None = None
        if held_here:
            hover_forward = hold.forward
        elif hit is not None and not hold.armed:
            hover_forward = hit.forward
        if hover_forward is not None:
            self.control_hovered = True
            if hand:
                request_pointer(PointerShape.HAND)
            self._paint_nudge_hover(
                forward_rect if hover_forward else back_rect,
                hover_forward,
            )
        if (
            not activated
            or blocked
            or not nudge_press_skips_row(hit)
            or hit is None
        ):
            return
        self._ctx.controls.inspector.focus_row(row)
        apply_field_horizontal(self._ctx.controls, desc, hit.forward, False)
        self._ctx.controls.begin_value_nudge(desc, hit.forward, repeatable)
        self.clear_value_drag()
        self.press_swallowed = True

    def _paint_nudge_hover(
        self,
        rect: NudgeRect,
        forward: bool,
    ) -> None:
        paint_box(
            nudge_arrow_box(rect, forward=forward),
            ">" if forward else "<",
            color=palette().disabled,
            hovered=True,
        )

    def numeric_value_lit(
        self,
        desc: RowDescriptor,
        back: NudgeRect,
        forward: NudgeRect,
        *,
        hovered: bool,
        held: bool,
    ) -> bool:
        """Whether a number row's value draws lit, as one you can drag or type.

        Lit while the row is held, or hovered away from its arrows, so it
        lights wherever the pointer shows the sideways drag.
        """
        if self._ctx.input_blocked():
            return False
        hold = self._ctx.controls.value_nudge
        if hold.armed and hold.desc == desc:
            return False
        if held:
            return True
        if not hovered:
            return False
        mouse = imgui.get_mouse_pos()
        return nudge_hit_at(mouse.x, mouse.y, back, forward) is None

    def fixed_width_value(self, kind: RowKind, text: str) -> str:
        """``text`` centred in the widest value this row has shown."""
        key = (kind, tuning_ui_metrics().font_size)
        width = max(len(text), self._stepper_chars.get(key, 0))
        self._stepper_chars[key] = width
        return centre_pad(text, width)

    def draw_choice_value(
        self,
        state: TuningViewState,
        row: InspectorRow,
        desc: RowDescriptor,
        labels: tuple[str, ...],
        value: str,
        *,
        enabled: bool,
        tone: ChoiceTone,
        activated: bool,
        after_label: str | None = None,
        second: bool = False,
        left_x: float | None = None,
        second_line: bool = False,
    ) -> None:
        """Segments or a combo at the row's right edge, and their clicks.

        With *after_label*, the control sits just after that label instead.
        With *second*, it is the row's second dropdown, just after the first.
        With *left_x*, it starts there; with *second_line*, it sits on a
        two-line row's second line.
        A segment click chooses that option; a combo click opens its list. Either
        press skips the row's own click.
        """
        spec = row_spec(desc.kind)
        choice = spec.second_choice if second else spec.choice
        assert choice is not None
        target = second_choice_target(desc) if second else desc
        measure = ImguiTextSizer()
        rect_min = imgui.get_item_rect_min()
        rect_max = imgui.get_item_rect_max()
        line = imgui.get_text_line_height()
        pad_y = max(1, int(round(ui_chrome_px(_CHOICE_PAD_Y))))
        # A combo shows the row's value, which can add to the label (a font's
        # place in the list), so it fits that too.
        kind = choice_kind(len(labels), combo=choice.combo)
        width = choice_width(measure, labels, combo=choice.combo)
        if kind is ChoiceKind.COMBO:
            width = max(width, combo_width(measure, (value,)))
        first = self.choice_rects.get(desc) if second else None
        if left_x is not None:
            left = int(round(left_x))
        elif first is not None:
            left = first[0] + first[2] + int(round(ui_chrome_px(_CHOICE_GAP_X)))
        elif after_label is None:
            left = int(rect_max.x - imgui.get_style().frame_padding.x) - width
        else:
            origin_x, _origin_y = selectable_label_origin()
            left = int(origin_x + imgui.calc_text_size(f"{after_label}  ").x)
        line_top = rect_min.y + (second_line_drop() if second_line else 0.0)
        top = int(row_text_y(line_top)) - pad_y
        rect = (left, top, width, int(line) + pad_y * 2)
        index = choice.index(state, desc)
        mixed = choice.mixed(state, desc)
        draw = imgui.get_window_draw_list()
        inline = self._ctx.controls.inline_edit
        list_view = inline.choice_view
        open_here = list_view is not None and list_view.target == target
        hover = list_view is None and not self._ctx.input_blocked()
        hand = not row_inert(state, desc)
        self.choice_rects[target] = rect
        if open_here and activated:
            # A press anywhere on the open row closes its list. Swallow it so
            # the release does not activate the row and open the list again.
            inline.finish()
            self.clear_value_drag()
            self.press_swallowed = True
            return
        if kind is ChoiceKind.SEGMENT:
            rects = draw_segments(
                draw,
                measure,
                labels,
                -1 if mixed else index,
                x=rect[0],
                y=rect[1],
                height=rect[3],
                enabled=enabled,
                tone=tone,
                hover=hover,
                hand=hand,
            )
            mouse = imgui.get_mouse_pos()
            hit = rect_index_at(rects, mouse.x, mouse.y)
            if not activated or not enabled or not hover or hit is None:
                return
            self._ctx.controls.inspector.focus_row(row)
            apply_field_choice(
                self._ctx.controls, desc, hit - index, mixed=mixed
            )
        else:
            draw_combo(
                draw,
                measure,
                value,
                rect=rect,
                open_=open_here,
                enabled=enabled,
                tone=tone,
                hover=hover,
                hand=hand,
            )
            mouse = imgui.get_mouse_pos()
            if not activated or not enabled or not hover:
                return
            if not rect_contains(rect, mouse.x, mouse.y):
                return
            self._ctx.controls.inspector.open_choice(row, second=second)
        self.clear_value_drag()
        self.press_swallowed = True

    def draw_choice_list_window(self) -> None:
        """The open combo list of an inspector row, over every other window."""
        inline = self._ctx.controls.inline_edit
        view = inline.choice_view
        if view is None:
            return
        anchor = self.choice_rects.get(view.target)
        if anchor is None:
            # The row scrolled away or left the page.
            inline.finish()
            return
        pointer = draw_choice_list(
            "inspector-choice-list", view, ImguiTextSizer(), anchor=anchor
        )
        self.choice_list_rows = pointer.rows
        if pointer.rect is not None:
            self._ctx.top_layer.claim(pointer.rect)
        if pointer.picked is not None:
            inline.pick_choice(pointer.picked)
        elif pointer.outside:
            inline.finish()
        elif pointer.hovered is not None:
            inline.hover_choice(pointer.hovered)

    def track_value_drag(
        self,
        row: InspectorRow,
        desc: RowDescriptor,
        *,
        activated: bool,
        active: bool,
    ) -> None:
        """Step a held inspector value from this frame's horizontal mouse delta."""
        if not active:
            return
        if activated:
            self.value_drag_accum = 0.0
            self._value_drag_speed = 0.0
            self.value_drag_crossed = False
        io = imgui.get_io()
        delta_x = float(io.mouse_delta.x)
        self._value_drag_speed = smoothed_drag_speed(
            self._value_drag_speed, delta_x, float(io.delta_time)
        )
        remaining, crossed = apply_value_drag(
            self._ctx.controls,
            desc,
            delta_x,
            self.value_drag_accum,
            speed=self._value_drag_speed,
        )
        self.value_drag_accum = remaining
        if not crossed:
            return
        self.value_drag_crossed = True
        self._ctx.controls.inspector.focus_row(row)

    def clear_value_drag(self) -> None:
        self.value_drag_accum = 0.0
        self.value_drag_crossed = False

    def release_gestures(self) -> None:
        """Drop the value drag and the swallowed press once the button is up."""
        if not imgui.is_mouse_down(0):
            self.clear_value_drag()
            self.press_swallowed = False
