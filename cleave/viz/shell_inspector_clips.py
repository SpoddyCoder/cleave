"""The clip buttons in the inspector's title: which of a text layer's clips the page changes.

They sit between the title bar and the page tabs, after a short label, so the
title reads which clips first and then which of their settings.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from imgui_bundle import imgui

from cleave.viz.choice_widgets import tick_button_width
from cleave.viz.icon_button import FRect, icon_gap
from cleave.viz.imgui_theme import row_band_side
from cleave.viz.shell_widgets import PANEL_BORDER_PX, packed_color
from cleave.viz.theme import palette

CLIP_BUTTONS_LABEL = "Clips"
_CLIP_BUTTONS = "##inspector-clip-buttons"
# Most of the panel's height the buttons take before they scroll.
_MAX_HEIGHT_FRACTION = 0.4


def wrap_buttons(
    widths: Sequence[float], room: float, gap: float
) -> tuple[tuple[float, ...], ...]:
    """Buttons *widths* wide, *gap* apart, on as many lines of *room* as they
    take: for each line, the x offset of each of its buttons, in order. One
    wider than *room* has a line to itself."""
    lines: list[list[float]] = []
    x = 0.0
    for width in widths:
        if not lines or x + width > room:
            lines.append([])
            x = 0.0
        lines[-1].append(x)
        x += width + gap
    return tuple(tuple(line) for line in lines)


def button_lines_shown(line_count: int, panel_h: float, stride: float) -> int:
    """How many of *line_count* lines of buttons, *stride* apart, show at once in
    a panel *panel_h* tall: all of them, up to a share of it that leaves the
    settings room, and never fewer than two."""
    most = max(2, math.floor(panel_h * _MAX_HEIGHT_FRACTION / stride))
    return min(line_count, most)


@dataclass(frozen=True)
class TitleClipButtons:
    """Where the buttons go, worked out before the title they sit in is drawn."""

    # Each button's x from the first, its line, and its width.
    places: tuple[tuple[float, int, float], ...]
    # The note's x and line.
    note_place: tuple[float, int] | None
    note: str | None
    line_count: int
    # Screen position of the first button, and the room for a line of them.
    x: float
    y: float
    room: float
    # Height of the lines that show at once. The rest scroll.
    height: float

    @classmethod
    def measure(
        cls, labels: Sequence[str], note: str | None, line_gap: float
    ) -> TitleClipButtons:
        """Lay out a button for each of *labels*, then *note*, on as many lines
        as they take, lined up under the first button.

        Call inside the inspector's window before ``draw_inspector_title``,
        with its *line_gap*. Numbered buttons are all one width.
        """
        win_pos, win_size = imgui.get_window_pos(), imgui.get_window_size()
        side, gap = row_band_side(), icon_gap()
        stride = side + gap
        # The title block's own margins (``title_bar_gap``).
        inset = PANEL_BORDER_PX + line_gap
        space_w = imgui.calc_text_size(" ").x
        label_w = imgui.calc_text_size(CLIP_BUTTONS_LABEL).x
        x = float(round(imgui.get_cursor_screen_pos().x + label_w + space_w))
        room = max(1.0, win_pos.x + win_size.x - inset - x)
        number_w = tick_button_width([label for label in labels if label.isdigit()])
        widths = [
            float(round(number_w if label.isdigit() else tick_button_width([label])))
            for label in labels
        ]
        items = list(widths)
        if note is not None:
            items.append(space_w + imgui.calc_text_size(note).x)
        lines = wrap_buttons(items, room, gap)
        shown = button_lines_shown(len(lines), win_size.y, stride)
        if shown < len(lines):
            scrollbar_w = imgui.get_style().scrollbar_size + gap
            lines = wrap_buttons(items, max(1.0, room - scrollbar_w), gap)
            shown = button_lines_shown(len(lines), win_size.y, stride)
        spots = [(left, line) for line, lefts in enumerate(lines) for left in lefts]
        return cls(
            places=tuple(
                (left, line, width)
                for (left, line), width in zip(spots, widths)
            ),
            note_place=None if note is None else spots[-1],
            note=note,
            line_count=len(lines),
            x=x,
            y=win_pos.y + inset + side + line_gap,
            room=room,
            height=shown * stride - gap,
        )

    def draw(self, draw_button: Callable[[int, FRect], None]) -> None:
        """Draw the label, the note, and each button through *draw_button*,
        which gets its index and box. The cursor ends where it began."""
        cursor = imgui.get_cursor_screen_pos()
        side = row_band_side()
        stride = side + icon_gap()
        text_drop = (side - imgui.get_text_line_height()) * 0.5
        space_w = imgui.calc_text_size(" ").x
        imgui.get_window_draw_list().add_text(
            imgui.ImVec2(cursor.x, self.y + text_drop),
            packed_color(palette().label),
            CLIP_BUTTONS_LABEL,
        )
        imgui.set_cursor_screen_pos(imgui.ImVec2(self.x, self.y))
        imgui.begin_child(
            _CLIP_BUTTONS,
            imgui.ImVec2(self.room, self.height),
            window_flags=imgui.WindowFlags_.no_background,
        )
        try:
            origin = imgui.get_cursor_screen_pos()
            for index, (left, line, width) in enumerate(self.places):
                box = (
                    origin.x + left,
                    origin.y + line * stride,
                    width,
                    side,
                )
                draw_button(index, box)
            if self.note is not None and self.note_place is not None:
                left, line = self.note_place
                imgui.get_window_draw_list().add_text(
                    imgui.ImVec2(
                        origin.x + left + space_w,
                        origin.y + line * stride + text_drop,
                    ),
                    packed_color(palette().muted),
                    self.note,
                )
            imgui.set_cursor_screen_pos(origin)
            imgui.dummy(
                imgui.ImVec2(1.0, self.line_count * stride - icon_gap())
            )
        finally:
            imgui.end_child()
        imgui.set_cursor_screen_pos(cursor)
