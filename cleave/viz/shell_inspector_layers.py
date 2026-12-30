"""The Layers page's list: a row for each layer, front to back, and the Post-FX line.

A row is a drag handle, a dot that is filled while the layer is on screen, its
name, and what it shows. The names share one column, so what the layers show
lines up. The view state has what each row says; this module only draws it, on
the selectable ``shell_inspector.py`` drew for the row.
"""

from __future__ import annotations

from imgui_bundle import imgui

from cleave.layer_order import POST_FX_LINE
from cleave.viz.drag_reorder import DRAG_LAYER_LIST
from cleave.viz.inspector import InspectorRow
from cleave.viz.navigator import POST_FX_LINE_LABEL, post_fx_line_tooltip
from cleave.viz.row_kinds import RowDescriptor
from cleave.viz.row_spec import format_row_value
from cleave.viz.row_specs.layers import layer_item_key, layer_item_on_screen
from cleave.viz.shell_context import ShellContext
from cleave.viz.shell_widgets import (
    drag_glyph_lead,
    draw_line_row,
    ImguiTextSizer,
    packed_color,
    RowDrag,
    selectable_label_origin,
)
from cleave.viz.strip_rows import row_locked, row_name
from cleave.viz.text_fit import fit_text_to_width
from cleave.viz.theme import palette
from cleave.viz.tuning_view_state import TuningViewState

# The dot's radius and the column it is centred in, in text lines.
_DOT_RADIUS = 0.22
_DOT_COLUMN = 0.9
# Most of a row the names may take, so what the layers show keeps some room.
_NAMES_MAX_FRACTION = 0.5


class LayerList:
    """Draws the rows, and takes a press on a handle."""

    def __init__(self, context: ShellContext, row_drag: RowDrag) -> None:
        self._ctx = context
        self._row_drag = row_drag
        # Width of the longest name, measured on the first row of each frame.
        self._names_w: float | None = None

    def begin_frame(self) -> None:
        self._names_w = None

    def _names_width(self, state: TuningViewState) -> float:
        if self._names_w is None:
            session = self._ctx.controls.session
            self._names_w = max(
                (
                    imgui.calc_text_size(row_name(session, key)).x
                    for key in state.layer_order
                ),
                default=0.0,
            )
        return self._names_w

    def draw(
        self,
        state: TuningViewState,
        row: InspectorRow,
        desc: RowDescriptor,
        *,
        selected: bool,
    ) -> None:
        """The layer's row over the selectable just drawn for it."""
        controls = self._ctx.controls
        key = layer_item_key(desc)
        showing = layer_item_on_screen(state, desc).showing
        pal = palette()
        if controls.layer_rows.moving == key:
            name_colour = pal.move_mode
        else:
            name_colour = pal.value if showing or selected else pal.disabled
        rect_min, rect_max = imgui.get_item_rect_min(), imgui.get_item_rect_max()
        x, y = selectable_label_origin()
        right = rect_max.x - imgui.get_style().frame_padding.x
        line = imgui.get_text_line_height()
        space = imgui.calc_text_size(" ").x
        draw = imgui.get_window_draw_list()
        sizer = ImguiTextSizer()

        dot_x = x + imgui.calc_text_size(drag_glyph_lead()).x
        centre = imgui.ImVec2(dot_x + 0.5 * _DOT_COLUMN * line, y + 0.5 * line)
        if showing:
            draw.add_circle_filled(centre, _DOT_RADIUS * line, packed_color(pal.highlight))
        else:
            draw.add_circle(centre, _DOT_RADIUS * line, packed_color(pal.disabled))

        name_x = dot_x + _DOT_COLUMN * line + 0.5 * space
        names_w = min(self._names_width(state), _NAMES_MAX_FRACTION * (right - name_x))
        draw.add_text(
            imgui.ImVec2(name_x, y),
            packed_color(name_colour),
            fit_text_to_width(sizer, row_name(controls.session, key), int(names_w) + 1),
        )
        value_x = name_x + names_w + 2.0 * space
        draw.add_text(
            imgui.ImVec2(value_x, y),
            packed_color(pal.label if showing else pal.disabled),
            fit_text_to_width(
                sizer, format_row_value(state, desc), int(max(0.0, right - value_x))
            ),
        )
        if self._row_drag.draw_layer_handle(
            DRAG_LAYER_LIST,
            key,
            x,
            (rect_min.y, rect_max.y),
            blocked=row_locked(controls.session, key),
        ):
            controls.inspector.focus_row(row)

    def draw_line(self) -> None:
        """The Post-FX line, as the navigator has it."""
        controls = self._ctx.controls
        session = controls.session
        line = draw_line_row(
            "layer-list-line",
            POST_FX_LINE_LABEL,
            post_fx_line_tooltip(session),
            moving=controls.layer_rows.moving == POST_FX_LINE,
            dimmed=not session.post_fx.any_on,
        )
        if line.double_clicked:
            controls.navigator.follow_link("post_fx")
        self._row_drag.draw_layer_handle(
            DRAG_LAYER_LIST,
            POST_FX_LINE,
            line.x,
            line.span,
            blocked=session.post_fx.locked,
            text_color=line.colour,
        )
