"""Layout > Mixer cards in the inspector.

The page title's icon line labels the columns over every card. Each card is
one two-line row: the first line names the layer, behind a drag handle that
takes the layer number with it and reorders the layers, and holds the blend mode
combo and the opacity fader, with a yellow tick where the timeline puts the
layer at the playhead; the second holds solo, mute, and FX, which opens the
layer's Effects page, then two meters (``mixer_meters``): the stem's audio
level under the blend mode, and the light the layer adds under the fader.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from imgui_bundle import imgui

from cleave.blend_modes import BLEND_MODES
from cleave.stems import stem_overlay_header
from cleave.viz.choice_layout import choice_width
from cleave.viz.choice_widgets import ChoiceTone
from cleave.viz.drag_reorder import DRAG_MIXER
from cleave.viz.icon_button import icon_gap
from cleave.viz.imgui_icon_button import icon_button
from cleave.viz.imgui_theme import first_line_band, rgba, row_band_side, second_line_drop
from cleave.viz.inspector import InspectorRow
from cleave.viz.navigator import LAYER_PAGE_EFFECTS, layer_page_node_id
from cleave.viz.pointer_cursor import PointerShape, request_pointer
from cleave.viz.row_kinds import RowDescriptor
from cleave.viz.row_specs.mixer import mixer_playhead_text
from cleave.viz.shell_context import ShellContext
from cleave.viz.shell_widgets import (
    ImguiTextSizer,
    RowDrag,
    drag_glyph_lead,
    row_text_y,
    selectable_label_origin,
    space_lead,
)
from cleave.viz.theme import palette
from cleave.viz.tooltips import show_tooltip

if TYPE_CHECKING:
    from cleave.viz.shell_inspector_values import ValueControls
    from cleave.viz.tuning_view_state import TrackBlock, TuningViewState

BLEND_HEADING = "blend mode"
OPACITY_HEADING = "opacity"
SOLO_TOOLTIP = "Solo: show only this layer"
MUTE_TOOLTIP = "Mute: hide this layer"
MUTE_TIMELINE_TOOLTIP = "Mute: hide this layer over the timeline"
UNMUTE_TIMELINE_TOOLTIP = "Unmute: hand this layer back to the timeline"
EFFECTS_TOOLTIP = "Effects: open this layer's Cleave Effects"
AUDIO_METER_TOOLTIP = "Audio: how loud this layer's stem is at the playhead"
LIGHT_METER_TOOLTIP = "Light: how much brightness this layer adds to the frame"
# Solo, mute, and FX sit side by side at the start of a card's second line.
_LINE2_BUTTONS = 3
# Fader rail height and playhead tick overhang, as fractions of the text line.
_RAIL_LINES = 0.4
_TICK_OVERHANG_LINES = 0.15
# Meter bar height, as a fraction of the text line: thinner than the fader.
_METER_LINES = 0.25


def mixer_layer_label(state: TuningViewState, slot: str) -> str:
    """The card's name, as the strip numbers its rows: ``1  Drums``."""
    return f"{mixer_layer_number(state, slot)}  {stem_overlay_header(state.tracks[slot].runtime.stem)}"


def mixer_layer_number(state: TuningViewState, slot: str) -> str:
    """The layer number that leads the card's name, drawn inside its drag handle."""
    return str(state.layer_z_order.index(slot) + 1)


def opacity_at(left: float, width: float, mouse_x: float) -> int:
    """Opacity percent for a press at *mouse_x* on a rail *width* wide from *left*."""
    if width <= 0:
        return 0
    return max(0, min(100, round((mouse_x - left) / width * 100)))


def layer_colour(state: TuningViewState, slot: str) -> tuple[int, int, int]:
    """The layer's strip row colour, so a card matches its timeline row."""
    colours = palette().timeline_track_colors
    return colours[state.layer_z_order.index(slot) % len(colours)]


class MixerCards:
    """Draws Layout > Mixer cards and takes their presses."""

    def __init__(
        self, context: ShellContext, values: ValueControls, row_drag: RowDrag
    ) -> None:
        self._ctx = context
        self._values = values
        self._row_drag = row_drag
        # The card whose fader the held press is dragging.
        self._fader_drag: RowDescriptor | None = None

    def _name_column(self, state: TuningViewState) -> float:
        lead = imgui.calc_text_size(drag_glyph_lead()).x
        names = max(
            (lead + imgui.calc_text_size(mixer_layer_label(state, slot)).x for slot in state.layer_z_order),
            default=0.0,
        )
        buttons = _LINE2_BUTTONS * row_band_side() + (_LINE2_BUTTONS - 1) * icon_gap()
        return max(names, buttons) + imgui.calc_text_size("  ").x

    def _columns(
        self, state: TuningViewState, origin_x: float
    ) -> tuple[float, float, float]:
        """The blend mode column's left edge and width, and the opacity column's
        left edge, from the name's *origin_x*."""
        space = imgui.calc_text_size(" ").x
        blend_x = origin_x + self._name_column(state)
        blend_w = max(
            choice_width(ImguiTextSizer(), tuple(BLEND_MODES), combo=True),
            imgui.calc_text_size(BLEND_HEADING).x,
        )
        return blend_x, blend_w, blend_x + blend_w + 2 * space

    def column_headings(self, state: TuningViewState) -> tuple[tuple[float, str], ...]:
        """The blend mode and opacity headings for the title's icon line.

        Each is an x offset from the rows' left edge, where a card's name starts.
        """
        blend_x, _blend_w, fader_x = self._columns(state, 0.0)
        return ((blend_x, BLEND_HEADING), (fader_x, OPACITY_HEADING))

    def draw(
        self,
        state: TuningViewState,
        row: InspectorRow,
        desc: RowDescriptor,
        *,
        activated: bool,
        active: bool,
        hovered: bool,
        stepped: bool,
        tone: ChoiceTone,
    ) -> None:
        assert desc.slot is not None
        slot = desc.slot
        block = state.tracks[slot]
        pal = palette()
        rect_max = imgui.get_item_rect_max()
        card_span = (imgui.get_item_rect_min().y, rect_max.y)
        origin_x, line1_y = selectable_label_origin()
        line2_y = row_text_y(imgui.get_item_rect_min().y + second_line_drop())
        space = imgui.calc_text_size(" ").x
        blend_x, blend_w, fader_x = self._columns(state, origin_x)
        right = rect_max.x - imgui.get_style().frame_padding.x
        dimmed = block.muted or not block.visible
        draw = imgui.get_window_draw_list()

        # Line 1: the layer's name after its drag handle, which draws the
        # number itself, as a navigator layer row does.
        moving = self._ctx.controls.layer_lifecycle.move_mode_slot == slot
        if moving:
            name_colour = pal.move_mode
        else:
            name_colour = pal.disabled if dimmed else pal.value
        number = mixer_layer_number(state, slot)
        lead = drag_glyph_lead()
        draw.add_text(
            imgui.ImVec2(origin_x + imgui.calc_text_size(lead + space_lead(number)).x, line1_y),
            imgui.get_color_u32(rgba(name_colour)),
            mixer_layer_label(state, slot)[len(number):],
        )

        # Line 1: the blend mode combo, starred while a clip sets another. It
        # places itself from the last item's rect, so it draws while that is
        # still the card's selectable, before the S and M buttons add theirs.
        blend = block.runtime.blend_mode
        clip_blend = block.mixer_clip_blend
        shown = f"{blend}*" if clip_blend is not None and clip_blend != blend else blend
        self._values.draw_choice_value(
            state,
            row,
            desc,
            tuple(BLEND_MODES),
            shown,
            enabled=stepped,
            tone=tone,
            activated=activated,
            second=True,
            left_x=blend_x,
        )

        # The handle goes after the combo, which places itself from the
        # selectable's rect.
        self._draw_drag_handle(row, slot, origin_x, card_span, number, name_colour)

        # Line 2: solo, mute, and FX.
        band = (rect_max.y - row_band_side(), rect_max.y)
        step = row_band_side() + icon_gap()
        self._draw_solo(state, slot, origin_x, band)
        self._draw_mute(state, block, slot, origin_x + step, band, stepped)
        self._draw_effects(slot, origin_x + 2 * step, band)

        # Line 1: the opacity fader and its value.
        value = f"{block.runtime.opacity_pct}%"
        value_w = imgui.calc_text_size("100%").x
        rail_left = fader_x
        rail_right = right - value_w - space
        self._draw_fader(state, row, desc, block, rail_left, rail_right, line1_y, dimmed, stepped, activated, active)
        draw.add_text(
            imgui.ImVec2(right - imgui.calc_text_size(value).x, line1_y),
            imgui.get_color_u32(rgba(pal.disabled if not stepped else pal.value)),
            value,
        )

        # Line 2: the audio meter under the blend mode, the light meter under
        # the fader, so the light reads against the opacity set above it.
        reading = self._ctx.controls.mixer_meters.reading(slot)
        if reading is not None:
            self._draw_meter(
                blend_x, blend_x + blend_w, line2_y, reading.audio,
                pal.meter_audio, AUDIO_METER_TOOLTIP,
            )
            self._draw_meter(
                rail_left, rail_right, line2_y, reading.light,
                pal.meter_light, LIGHT_METER_TOOLTIP,
            )
        if hovered and not self._values.control_hovered:
            text = mixer_playhead_text(block)
            if text:
                show_tooltip(text)
                self._values.control_hovered = True

    def _draw_drag_handle(
        self,
        row: InspectorRow,
        slot: str,
        x: float,
        card_span: tuple[float, float],
        number: str,
        colour: tuple[int, int, int],
    ) -> None:
        """The reorder handle and layer number on line 1 of the card spanning
        *card_span*; a drag moves the layer in the stack."""
        order = self._ctx.controls.session.layer_z_order
        if slot not in order:
            return
        index = order.index(slot)
        if self._row_drag.draw_handle(
            f"##drag-mixer-{slot}",
            x,
            first_line_band(card_span[0]),
            blocked=self._ctx.controls.session.layers[slot].locked,
            lead=drag_glyph_lead(),
            text=number,
            text_color=colour,
        ):
            self._row_drag.begin(DRAG_MIXER, slot, index)
            self._ctx.controls.inspector.focus_row(row)
            self._values.press_swallowed = True
        if imgui.is_item_hovered():
            self._values.control_hovered = True
        drag = self._row_drag.gesture
        if drag is not None and drag.kind == DRAG_MIXER:
            drag.record_span(index, *card_span)

    def _draw_meter(
        self,
        left: float,
        right: float,
        text_y: float,
        level: float,
        colour: tuple[int, int, int],
        tooltip: str,
    ) -> None:
        """A thin bar from *left* to *right*, filled to *level* (0 to 1)."""
        pal = palette()
        draw = imgui.get_window_draw_list()
        line = imgui.get_text_line_height()
        width = max(0.0, right - left)
        bar_h = max(2.0, round(line * _METER_LINES))
        top = round(text_y + (line - bar_h) * 0.5)
        bottom = top + bar_h
        draw.add_rect_filled(
            imgui.ImVec2(left, top),
            imgui.ImVec2(left + width, bottom),
            imgui.get_color_u32(rgba(pal.fader_track)),
        )
        filled = round(width * max(0.0, min(1.0, level)))
        if filled > 0:
            draw.add_rect_filled(
                imgui.ImVec2(left, top),
                imgui.ImVec2(left + filled, bottom),
                imgui.get_color_u32(rgba(colour)),
            )
        mouse = imgui.get_mouse_pos()
        if (
            not self._values.control_hovered
            and not self._ctx.input_blocked()
            and left <= mouse.x <= right
            and text_y <= mouse.y <= text_y + line
            and imgui.is_window_hovered()
        ):
            show_tooltip(tooltip)
            self._values.control_hovered = True

    def _draw_solo(
        self, state: TuningViewState, slot: str, x: float, band: tuple[float, float]
    ) -> None:
        pal = palette()
        lit = state.solo_slot == slot
        press = icon_button(
            f"##mixer-solo-{slot}",
            "S",
            x,
            band,
            color=pal.on_lit_icon if lit else pal.label,
            fill=pal.solo_bg if lit else None,
            enabled=not self._ctx.input_blocked(),
            tooltip=SOLO_TOOLTIP,
        )
        if press.hovered:
            self._values.control_hovered = True
        if press.pressed:
            self._ctx.controls.mixer.toggle_solo(slot)
            self._values.press_swallowed = True

    def _draw_effects(self, slot: str, x: float, band: tuple[float, float]) -> None:
        press = icon_button(
            f"##mixer-fx-{slot}",
            "FX",
            x,
            band,
            color=palette().label,
            enabled=not self._ctx.input_blocked(),
            tooltip=EFFECTS_TOOLTIP,
        )
        if press.hovered:
            self._values.control_hovered = True
        if press.pressed:
            navigator = self._ctx.controls.navigator
            navigator.select(layer_page_node_id(slot, LAYER_PAGE_EFFECTS))
            navigator.activate()
            self._values.press_swallowed = True

    def _draw_mute(
        self,
        state: TuningViewState,
        block: TrackBlock,
        slot: str,
        x: float,
        band: tuple[float, float],
        stepped: bool,
    ) -> None:
        pal = palette()
        tl = self._ctx.controls.session.timeline
        lit = block.muted
        inert = tl.enabled and (tl.recording or slot in tl.armed_slots)
        if not tl.enabled:
            tooltip = MUTE_TOOLTIP
        else:
            tooltip = UNMUTE_TIMELINE_TOOLTIP if lit else MUTE_TIMELINE_TOOLTIP
        press = icon_button(
            f"##mixer-mute-{slot}",
            "M",
            x,
            band,
            color=pal.override_glyph if lit else pal.label,
            fill=pal.override_bg if lit else None,
            enabled=stepped and not self._ctx.input_blocked(),
            inert=inert,
            tooltip=tooltip,
        )
        if press.hovered:
            self._values.control_hovered = True
        if press.pressed and not inert:
            self._ctx.controls.mixer.toggle_mute(slot)
            self._values.press_swallowed = True

    def _draw_fader(
        self,
        state: TuningViewState,
        row: InspectorRow,
        desc: RowDescriptor,
        block: TrackBlock,
        left: float,
        right: float,
        text_y: float,
        dimmed: bool,
        stepped: bool,
        activated: bool,
        active: bool,
    ) -> None:
        pal = palette()
        draw = imgui.get_window_draw_list()
        line = imgui.get_text_line_height()
        width = max(0.0, right - left)
        rail_h = max(2.0, round(line * _RAIL_LINES))
        top = round(text_y + (line - rail_h) * 0.5)
        bottom = top + rail_h
        fill_colour = pal.disabled if dimmed or not stepped else layer_colour(state, desc.slot or "")
        draw.add_rect_filled(
            imgui.ImVec2(left, top),
            imgui.ImVec2(left + width, bottom),
            imgui.get_color_u32(rgba(pal.fader_track)),
        )
        filled = width * block.runtime.opacity_pct / 100.0
        if filled > 0:
            draw.add_rect_filled(
                imgui.ImVec2(left, top),
                imgui.ImVec2(left + filled, bottom),
                imgui.get_color_u32(rgba(fill_colour)),
            )
        level = block.mixer_level_pct
        if level is not None and level != block.runtime.opacity_pct:
            tick_x = round(left + width * level / 100.0)
            overhang = round(line * _TICK_OVERHANG_LINES)
            draw.add_rect_filled(
                imgui.ImVec2(tick_x - 1, top - overhang),
                imgui.ImVec2(tick_x + 1, bottom + overhang),
                imgui.get_color_u32(rgba(pal.highlight)),
            )

        # Press or drag on the rail sets the opacity where the pointer is.
        mouse = imgui.get_mouse_pos()
        band_top = text_y - line * 0.5
        band_bottom = text_y + line * 1.5
        over = left <= mouse.x <= right and band_top <= mouse.y <= band_bottom
        controls = self._ctx.controls
        if not stepped or self._ctx.input_blocked():
            if self._fader_drag == desc:
                self._fader_drag = None
            return
        if over or self._fader_drag == desc:
            request_pointer(PointerShape.RESIZE_EW)
            self._values.control_hovered = True
        if activated and over:
            self._fader_drag = desc
            controls.inspector.focus_row(row)
        if self._fader_drag == desc:
            if not (active or imgui.is_mouse_down(0)):
                self._fader_drag = None
                return
            assert desc.slot is not None
            pct = opacity_at(left, width, mouse.x)
            if pct != controls.session.layers[desc.slot].opacity_pct:
                controls.mixer.set_opacity(desc.slot, pct)
            self._values.press_swallowed = True
