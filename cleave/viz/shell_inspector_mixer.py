"""Mixer cards in the inspector.

A short headings row under the page title labels the columns over every
card; a click on a heading opens its Set all to menu (``mixer_context_menu``). Each card is
one two-line row: the first line names the layer, behind a drag handle that
takes the layer number with it and reorders the layers, with an icon after the
name of a placed layer that opens its Placement page, and holds the blend mode
combo and the opacity fader, with a yellow tick where the timeline puts the
layer at the playhead; the second holds solo, mute, and FX, which opens the
layer's Effects page, then two meters (``mixer_meters``): the stem's audio
level under the blend mode, and the light the layer adds under the fader.
With the Mixer's audio line on (``session.mixer_audio_line``, the audio
heading or A), a third line holds a gain fader under the audio meter and a mix
blend fader under the light meter, each as wide as its meter and marked with
its icon (sliders, merging arrows), their values in their tooltips. Gain is
set only there on the Mixer (and on the layer's page). Under split the line's
faders sit on line 2 after the buttons, and the card stays two lines.
Each meter starts with its icon at the column's left edge (a speaker, a light
bulb), so it reads at a glance; the bar fills the rest of the column.
A visualizer in the split screen has no blend mode or fader on its card, and
the meters move up to line 1 in their place. The split screen's own card, a
single line in front of theirs, has both, and a handle that moves the split
screen. Their cards are under it, indented past the arrow that folds them away,
with a line down from the arrow beside them (``shell_inspector``).
Folded, the card has a second line that says how many it holds. A
card behind the split screen has a crossed-out eye while that hides it.

The Output card closes the page on the same grid, metering only: the
limiter's gain reduction (a figure, then a bar filling from the right) under
the blend mode, the finished frame's light (with a peak tick) under the fader,
then the limiter's drive against its threshold, both to the card's right
edge as the layer cards' meters run, with the light's percentage in its
tooltip; a washout lamp before the name, lit while the frame is bright and
colourless. Its meters carry icons too
(squeezing arrows for the limiter, a gauge for drive, tiles for regions), and
the limiter figure lines up with its bar. WG opens the Washout Guards, M
beside it (in line with the layer cards' mute) mutes them all, lit like a
layer's mute while they are off, and FX, in line with the layer cards' FX,
opens Post-FX on its first effect, Mirror. In a split screen with no visualizer
over it the guards and limiter stand down, so M is off, the card drops the
limiter's figure and bar, and line 1 holds the
regions under the blend mode column, then the light, and the lamp beside the
name is the hot lamp, lit while the frame runs near white.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TYPE_CHECKING

from imgui_bundle import imgui

from cleave.blend_modes import BLEND_MODES
from cleave.config_schema.editor import AUDIO_GAIN_MAX, AUDIO_GAIN_MIN, MIX_BLEND_MAX_PCT
from cleave.layer_order import SPLIT_SCREEN
from cleave.layer_names import visualizer_label, visualizer_tag
from cleave.viz.button_paint import ButtonState, ButtonTone, colour_look, paint_button, paint_look
from cleave.viz.choice_layout import choice_width
from cleave.viz.choice_widgets import ChoiceTone
from cleave.viz.drag_reorder import DRAG_MIXER
from cleave.viz.icon_button import FRect, icon_gap
from cleave.viz.imgui_icon_button import box_button, glyph_ink, icon_button
from cleave.viz.imgui_theme import (
    first_line_band,
    rgba,
    row_band_side,
    second_line_drop,
    third_line_drop,
)
from cleave.viz.inspector import InspectorRow
from cleave.viz.material_icons import (
    AUDIO_METER_GLYPH,
    DRIVE_METER_GLYPH,
    GAIN_FADER_GLYPH,
    HIDDEN_LAYER_GLYPH,
    LIGHT_METER_GLYPH,
    LIMITER_METER_GLYPH,
    MIX_FADER_GLYPH,
    OPACITY_FADER_GLYPH,
    PLACED_LAYER_GLYPH,
    REGIONS_METER_GLYPH,
    SOLO_GLYPH,
)
from cleave.viz.mixer_context_menu import MixerColumn
from cleave.viz.mixer_meters import OutputReading
from cleave.viz.navigator import (
    BEHIND_SPLIT_TOOLTIP,
    LAYER_PAGE_EFFECTS,
    LAYER_PAGE_PLACEMENT,
    layer_page_node_id,
    SPLIT_SCREEN_LABEL,
    WASHOUT_GUARDS_ID,
    placed_mark_tooltip,
)
from cleave.viz.on_screen import BEHIND_SPLIT
from cleave.viz.pointer_cursor import PointerShape, request_pointer
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import section_lock_blocks_mutation
from cleave.viz.row_specs.mixer import mixer_playhead_text
from cleave.viz.shell_context import ShellContext
from cleave.viz.shell_widgets import (
    ImguiTextSizer,
    RowDrag,
    drag_glyph_lead,
    draw_split_twisty,
    row_text_y,
    selectable_label_origin,
    space_lead,
)
from cleave.viz.strip_rows import GUARDS_IDLE_REASON, split_count
from cleave.viz.theme import palette, ui_px
from cleave.viz.tooltips import show_tooltip

if TYPE_CHECKING:
    from cleave.viz.shell_inspector_values import ValueControls
    from cleave.viz.tuning_view_state import TrackBlock, TuningViewState

BLEND_HEADING = "blend mode"
OPACITY_HEADING = "opacity"
AUDIO_HEADING = "audio"
SOLO_TOOLTIP = "Solo: show only this visualizer"
MUTE_TOOLTIP = "Mute: turn this layer off"
UNMUTE_TOOLTIP = "Unmute: turn this layer on"
EFFECTS_TOOLTIP = "Effects: open this layer's Cleave Effects"
AUDIO_METER_TOOLTIP = "How loud this layer's stem is"
AUDIO_OVER_TOOLTIP = "over full scale"
# The audio meter's over lamp: this much of the bar's right end, in text lines.
_OVER_LAMP_LINES = 0.5
# The gain fader snaps to this step.
GAIN_HANDLE_STEP = 0.05
MIX_FULL_MIX_TOOLTIP = "Mix blend: a full mix visualizer already hears the whole mix"
LIGHT_METER_TOOLTIP = "How much brightness this layer adds to the frame"
SPLIT_LIGHT_METER_TOOLTIP = "How bright this layer's picture is in its region"
# In capitals, so it reads as a heading over the frame's meters rather than
# another layer.
OUTPUT_LABEL = "OUTPUT"
OUTPUT_LIGHT_TOOLTIP = (
    "How bright the finished frame is, after the Washout Guards"
)
GAIN_REDUCTION_TOOLTIP = (
    "Limiter: how much opacity the Washout Guards' limiter is taking off the visualizers"
)
DRIVE_TOOLTIP = "Drive: how washed out the frame is before the limiter, against its threshold"
WASHOUT_GUARDS_TOOLTIP = "Washout Guards: open the guards that keep layered visualizers from washing out"
POST_FX_TOOLTIP = "Post-FX: open the effects on the finished frame (Mirror, Bloom, Colour, Fade)"
# The Output card's FX opens Post-FX on its first effect.
POST_FX_FIRST_PAGE = "post_fx.mirror"
MUTE_GUARDS_TOOLTIP = "Mute: switch the Washout Guards off to see the visualizers stacked raw"
UNMUTE_GUARDS_TOOLTIP = "Unmute: switch the Washout Guards back on"
GUARDS_LOCKED_TOOLTIP = "Locked: unlock the Mixer to change"
LIMITER_OFF = "limiter off"
# Solo, mute, and FX sit side by side at the start of a card's second line.
_LINE2_BUTTONS = 3
# Meter bar height, as a fraction of the text line.
_METER_LINES = 0.25
# The Output card's light meter is thicker, so it reads as the card's main
# reading.
_MAIN_METER_LINES = 0.4
# The fader's rail is as thin as a meter; its thumb, a full line tall, is what
# says it can be dragged.
_FADER_RAIL_LINES = _METER_LINES
_FADER_THUMB_LINES = 1.0
_FADER_THUMB_WIDTH_LINES = 0.5
# The filled part of the rail, so the thumb carries the eye.
_FADER_FILL_ALPHA = 0.6
# Playhead tick overhang, as a fraction of the text line.
_TICK_OVERHANG_LINES = 0.15
# The lamp's height, as a fraction of the text line.
_LAMP_LINES = 0.6
# The lamp is as wide as this text: the light's percentage above it.
LAMP_WIDTH_TEXT = "00%"
# A limiter cut smaller than this reads as none.
_LIMITER_CUT_SHOWN = 0.005


# Every meter and audio line fader icon, for the shared slot they sit in.
_METER_GLYPHS = (
    AUDIO_METER_GLYPH,
    LIGHT_METER_GLYPH,
    LIMITER_METER_GLYPH,
    DRIVE_METER_GLYPH,
    REGIONS_METER_GLYPH,
    GAIN_FADER_GLYPH,
    MIX_FADER_GLYPH,
    OPACITY_FADER_GLYPH,
)
# Taken off the right margin's space, in base pixels.
_RIGHT_MARGIN_TRIM_PX = 2
# Gap between a meter icon's ink and its bar, in base pixels.
_METER_ICON_GAP_PX = 4


def right_margin() -> float:
    """Room left clear at the card's right edge after the last fader or meter:
    a fader thumb at its maximum overhangs its rail by half its width, so the
    margin is that half plus a space, less ``_RIGHT_MARGIN_TRIM_PX``, keeping
    it off the panel's edge."""
    line = imgui.get_text_line_height()
    thumb_w = max(4.0, round(line * _FADER_THUMB_WIDTH_LINES))
    return thumb_w * 0.5 + imgui.calc_text_size(" ").x - ui_px(_RIGHT_MARGIN_TRIM_PX)


def meter_icon_slot() -> float:
    """Width of the slot every meter icon sits in: the widest icon's ink."""
    return max(glyph_ink(glyph)[2] for glyph in _METER_GLYPHS)


def meter_icon_lead() -> float:
    """Room a meter's icon takes at the left of its column, up to its bar.

    Icons sit centred in one shared slot, so every bar starts the same
    distance in and the icons line up down the column whatever their shape;
    the widest ends the gap before its bar.
    """
    return meter_icon_slot() + ui_px(_METER_ICON_GAP_PX)


def hot_tooltip(fraction: float) -> str:
    return f"Hot: {fraction * 100:.0f}% of the frame is near white"


def washout_tooltip(fraction: float) -> str:
    return f"Washout: {fraction * 100:.0f}% of the frame is bright and colourless"


def drive_tooltip(threshold: float | None) -> str:
    """Drive's tooltip, naming the threshold the yellow tick marks while live."""
    if threshold is None:
        return DRIVE_TOOLTIP
    return f"{DRIVE_TOOLTIP} ({round(threshold * 100)}%)"


def regions_tooltip(
    state: TuningViewState, shares: tuple[tuple[str, float], ...] | None
) -> str:
    """The regions bar's tooltip: one line per layer that holds part of the
    frame, in layer order, with its share; empty, so no tooltip, with none."""
    lines = []
    for slot, share in shares or ():
        if slot in state.layer_z_order and share > 0.0:
            lines.append(f"{mixer_layer_label(state, slot)}  {share * 100:.0f}%")
    return "\n".join(lines)


def cut_text(cut: float) -> str:
    """A limiter cut (0 to 1) as the opacity it takes off: ``-28%``, or ``0%``."""
    if cut < _LIMITER_CUT_SHOWN:
        return "0%"
    return f"-{round(cut * 100)}%"


def limiter_text(output: OutputReading) -> str:
    """The Output card's limiter figure: the opacity it takes off, or off."""
    if output.cut is None:
        return LIMITER_OFF
    return cut_text(output.cut_figure)


def mixer_layer_label(state: TuningViewState, slot: str) -> str:
    """The card's name, as the navigator has it: ``VIZ 1: Drums``."""
    layer = state.tracks[slot].runtime
    return visualizer_label(
        state.layer_z_order.index(slot) + 1, layer.name, layer.stem
    )


def mixer_layer_tag(state: TuningViewState, slot: str) -> str:
    """The ``VIZ 1`` that leads the card's name, drawn inside its drag handle."""
    return visualizer_tag(state.layer_z_order.index(slot) + 1)


def opacity_at(left: float, width: float, mouse_x: float) -> int:
    """Opacity percent for a press at *mouse_x* on a rail *width* wide from *left*."""
    if width <= 0:
        return 0
    return max(0, min(100, round((mouse_x - left) / width * 100)))


def gain_at(left: float, width: float, mouse_x: float) -> float:
    """Audio gain for a press at *mouse_x* on a fader *width* wide from *left*,
    snapped to ``GAIN_HANDLE_STEP``."""
    if width <= 0:
        return AUDIO_GAIN_MIN
    fraction = max(0.0, min(1.0, (mouse_x - left) / width))
    gain = AUDIO_GAIN_MIN + fraction * (AUDIO_GAIN_MAX - AUDIO_GAIN_MIN)
    return round(round(gain / GAIN_HANDLE_STEP) * GAIN_HANDLE_STEP, 2)


def gain_fraction(gain: float) -> float:
    """Where *gain* sits along the audio meter, 0 to 1."""
    span = AUDIO_GAIN_MAX - AUDIO_GAIN_MIN
    return max(0.0, min(1.0, (gain - AUDIO_GAIN_MIN) / span))


def gain_tooltip(gain: float) -> str:
    """The gain fader's tooltip: the gain it sets."""
    return f"Audio gain: {gain:.2f}"


def opacity_tooltip(level: int | None, pct: int) -> str:
    """The opacity fader's tooltip: the opacity, and the *level* the timeline
    gives it at the playhead."""
    if level is not None and level != pct:
        return f"Opacity: {pct}% ({level}% at the playhead)"
    return f"Opacity: {pct}%"


def audio_meter_tooltip(over: bool) -> str:
    """The audio meter's tooltip, saying so while its over lamp is lit."""
    if over:
        return f"{AUDIO_METER_TOOLTIP} ({AUDIO_OVER_TOOLTIP})"
    return AUDIO_METER_TOOLTIP


def light_meter_tooltip(tooltip: str, max_hold: float) -> str:
    """A light meter's tooltip, with its max hold and how to clear it."""
    if max_hold <= 0.0:
        return tooltip
    return f"{tooltip}; max {round(max_hold * 100)}% (right-click to reset)"


def output_light_tooltip(figure: float) -> str:
    """The Output light meter's tooltip, with the figure held for half a second."""
    return f"{OUTPUT_LIGHT_TOOLTIP}: {round(figure * 100)}%"


def mix_tooltip(pct: int) -> str:
    """The mix fader's tooltip: the share of the full mix the preset hears."""
    return f"Mix blend: {pct}% of the full mix on top of the stem"


def mixer_card_three_line(state: TuningViewState, desc: RowDescriptor) -> bool:
    """True when *desc* is a layer card showing its audio line on a third line.

    A layer in the split has it on line 2, so its card stays two lines.
    """
    return (
        desc.kind == RowKind.MIXER_CHANNEL
        and state.mixer_audio_line
        and desc.slot is not None
        and not state.layer_in_split(desc.slot)
    )


def _inset(state: TuningViewState, slot: str) -> float:
    """How far in a card starts: one in the split screen is past the arrow that
    folds it, so its handles line up."""
    return row_band_side() if state.layer_in_split(slot) else 0.0


def layer_colour(state: TuningViewState, slot: str) -> tuple[int, int, int]:
    """The layer's strip row colour, so a card matches its timeline row."""
    colours = palette().timeline_track_colors
    return colours[state.layer_z_order.index(slot) % len(colours)]


class MixerCards:
    """Draws the Mixer cards and takes their presses."""

    def __init__(
        self, context: ShellContext, values: ValueControls, row_drag: RowDrag
    ) -> None:
        self._ctx = context
        self._values = values
        self._row_drag = row_drag
        # The card whose fader the held press is dragging.
        self._fader_drag: RowDescriptor | None = None
        # The audio line fader ("gain" or "mix") and card the held press drags.
        self._audio_drag: tuple[str, RowDescriptor] | None = None
        # Each light meter's box this frame and its layer (None for Output),
        # for a right-click after the frame.
        self.light_meter_hits: list[tuple[FRect, str | None]] = []

    def begin_frame(self) -> None:
        """Forget last frame's meter boxes before the cards draw again."""
        self.light_meter_hits = []

    def _name_column(self, state: TuningViewState) -> float:
        lead = imgui.calc_text_size(drag_glyph_lead()).x
        # The placed icon takes one of the two spaces that end the column, to
        # leave a narrow panel's faders their room.
        placed_w = row_band_side() - imgui.calc_text_size(" ").x
        # Room for the hidden icon even while a layer shows, so the columns stay
        # put as the song plays.
        group = state.split_group or ()
        order = state.layer_z_order
        behind = order[order.index(group[-1]) + 1 :] if group else ()
        names = max(
            (
                lead
                + _inset(state, slot)
                + imgui.calc_text_size(mixer_layer_label(state, slot)).x
                + (placed_w if state.tracks[slot].runtime.placed else 0.0)
                + (placed_w if slot in behind else 0.0)
                for slot in state.layer_z_order
            ),
            default=0.0,
        )
        buttons = _LINE2_BUTTONS * row_band_side() + (_LINE2_BUTTONS - 1) * icon_gap()
        if group:
            label_w = imgui.calc_text_size(SPLIT_SCREEN_LABEL).x
            names = max(names, row_band_side() + lead + label_w)
            buttons += row_band_side()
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

    def column_headings(
        self, state: TuningViewState
    ) -> tuple[tuple[float | None, str, MixerColumn], ...]:
        """The headings for the row above the cards.

        Each is an x offset from the rows' left edge, where a card's name
        starts, its label, and the column its Set all to menu sets. The
        audio switch ends the row flush right (no offset).
        """
        blend_x, _blend_w, fader_x = self._columns(state, 0.0)
        return (
            (blend_x, BLEND_HEADING, MixerColumn.BLEND),
            (fader_x, OPACITY_HEADING, MixerColumn.OPACITY),
            (None, AUDIO_HEADING, MixerColumn.AUDIO),
        )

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
        if desc.kind == RowKind.MIXER_OUTPUT:
            self._draw_output(state)
            return
        if desc.kind == RowKind.MIXER_SPLIT:
            self._draw_split_screen(
                state, row, desc, activated=activated, active=active,
                stepped=stepped, tone=tone,
            )
            return
        assert desc.slot is not None
        slot = desc.slot
        split = state.layer_in_split(slot)
        block = state.tracks[slot]
        pal = palette()
        rect_max = imgui.get_item_rect_max()
        card_span = (imgui.get_item_rect_min().y, rect_max.y)
        origin_x, line1_y = selectable_label_origin()
        line2_y = row_text_y(imgui.get_item_rect_min().y + second_line_drop())
        space = imgui.calc_text_size(" ").x
        blend_x, blend_w, fader_x = self._columns(state, origin_x)
        origin_x += _inset(state, slot)
        right = rect_max.x - imgui.get_style().frame_padding.x
        dimmed = not block.on_screen.showing
        draw = imgui.get_window_draw_list()

        # Line 1: the layer's name after its drag handle, which draws the
        # tag itself, as a navigator layer row does.
        moving = self._ctx.controls.layer_rows.moving == slot
        if moving:
            name_colour = pal.move_mode
        else:
            name_colour = pal.disabled if dimmed else pal.value
        tag = mixer_layer_tag(state, slot)
        lead = drag_glyph_lead()
        name_x = origin_x + imgui.calc_text_size(lead + space_lead(tag)).x
        name = mixer_layer_label(state, slot)[len(tag):]
        draw.add_text(
            imgui.ImVec2(name_x, line1_y),
            imgui.get_color_u32(rgba(name_colour)),
            name,
        )
        # A dimmed name says why the layer is not on screen.
        if dimmed:
            self._hover_tooltip(
                name_x,
                name_x + imgui.calc_text_size(name).x,
                line1_y,
                block.on_screen.tooltip,
            )

        # Line 1: the blend mode combo, starred while a clip sets another. It
        # places itself from the last item's rect, so it draws while that is
        # still the card's selectable, before the S and M buttons add theirs.
        # Split has no blend mode, so the card leaves it out.
        if not split:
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
        self._draw_drag_handle(row, slot, origin_x, card_span, tag, name_colour)
        mark_x = name_x + imgui.calc_text_size(name).x
        if block.on_screen.reason == BEHIND_SPLIT:
            self._draw_hidden_mark(slot, mark_x, first_line_band(card_span[0]))
            mark_x += row_band_side()
        if block.runtime.placed:
            self._draw_placed_mark(
                slot,
                mark_x,
                first_line_band(card_span[0]),
                split=state.layout.split,
                dimmed=dimmed,
            )

        # Line 2: solo, mute, and FX.
        # A third line adds one padded row under it, so line 2's band ends
        # that much above the card's bottom.
        audio_line = state.mixer_audio_line
        line2_bottom = rect_max.y - (row_band_side() if mixer_card_three_line(state, desc) else 0.0)
        band = (line2_bottom - row_band_side(), line2_bottom)
        step = row_band_side() + icon_gap()
        self._draw_solo(state, slot, origin_x, band)
        self._draw_mute(state, block, slot, origin_x + step, band, stepped)
        self._draw_effects(slot, origin_x + 2 * step, band)

        # Line 1: the opacity fader after its icon, as wide as the light meter
        # under it; its value is in its tooltip. Split has no opacity.
        rail_left = fader_x
        rail_right = right - right_margin()
        if not split:
            fader_left = self._draw_meter_icon(
                rail_left, line1_y, OPACITY_FADER_GLYPH,
                pal.label if stepped else pal.disabled, _METER_LINES,
            )
            level = block.mixer_level_pct
            self._draw_fader(
                row, desc, fader_left, rail_right, line1_y,
                pct=block.runtime.opacity_pct,
                level=level,
                colour=layer_colour(state, slot),
                tooltip=opacity_tooltip(level, block.runtime.opacity_pct),
                set_pct=lambda pct: self._ctx.controls.mixer.set_opacity(slot, pct),
                dimmed=dimmed, stepped=stepped, activated=activated, active=active,
                hover_left=rail_left,
            )

        # Line 2: the audio meter under the blend mode, the light meter under
        # the fader, so the light reads against the opacity set above it.
        # Split moves them up into line 1, where those controls would be.
        meter_y = line1_y if split else line2_y
        reading = self._ctx.controls.mixer_meters.reading(slot)
        if reading is not None:
            over = reading.audio_over_lit(time.perf_counter())
            self._draw_meter(
                blend_x, blend_x + blend_w, meter_y, reading.audio,
                pal.meter_audio, audio_meter_tooltip(over),
                icon=AUDIO_METER_GLYPH,
                over=over,
            )
            meters = self._ctx.controls.mixer_meters
            self._draw_light_meter(
                slot, rail_left, rail_right, meter_y, reading.light,
                SPLIT_LIGHT_METER_TOOLTIP if split else LIGHT_METER_TOOLTIP,
                peak=reading.light_peak,
                max_hold=meters.light_max(slot),
                lines=_METER_LINES,
            )
        # The audio line: gain under the audio meter, mix blend under the
        # light meter, each as wide as the meter above it. Split has nothing
        # else on line 2 past the buttons, so it goes there, and the card
        # stays two lines.
        if audio_line:
            audio_y = line2_y if split else row_text_y(card_span[0] + third_line_drop())
            self._draw_audio_line(
                state, row, desc, (blend_x, blend_x + blend_w),
                (rail_left, rail_right), audio_y, dimmed,
            )
        if hovered and not self._values.control_hovered:
            parts = []
            playhead = "" if split else mixer_playhead_text(block)
            if playhead:
                parts.append(playhead)
            if reading is not None and reading.limiter_cut >= _LIMITER_CUT_SHOWN:
                parts.append(f"limiter {cut_text(reading.limiter_cut)} opacity")
            if parts:
                show_tooltip("; ".join(parts))
                self._values.control_hovered = True

    def _draw_split_screen(
        self,
        state: TuningViewState,
        row: InspectorRow,
        desc: RowDescriptor,
        *,
        activated: bool,
        active: bool,
        stepped: bool,
        tone: ChoiceTone,
    ) -> None:
        """The split screen's card: the arrow that folds it, its handle, then its
        blend mode and opacity over what is behind it, on the first line of the
        layer cards' grid. Folded, a second line says how many it holds."""
        pal = palette()
        rect_max = imgui.get_item_rect_max()
        card_span = (imgui.get_item_rect_min().y, rect_max.y)
        origin_x, text_y = selectable_label_origin()
        blend_x, _blend_w, fader_x = self._columns(state, origin_x)
        layout = state.layout
        dimmed = not any(
            state.tracks[slot].on_screen.showing for slot in state.split_group or ()
        )
        group = state.split_group or ()
        handle_x = origin_x + row_band_side()
        name_x = handle_x + imgui.calc_text_size(drag_glyph_lead()).x
        if self._ctx.controls.layer_rows.moving == SPLIT_SCREEN:
            name_colour = pal.move_mode
        else:
            name_colour = pal.disabled if dimmed else pal.value
        draw = imgui.get_window_draw_list()
        draw.add_text(
            imgui.ImVec2(name_x, text_y),
            imgui.get_color_u32(rgba(name_colour)),
            SPLIT_SCREEN_LABEL,
        )
        if "mixer" in state.folded_split:
            draw.add_text(
                imgui.ImVec2(name_x, row_text_y(card_span[0] + second_line_drop())),
                imgui.get_color_u32(rgba(pal.label)),
                split_count(len(group)),
            )
        # The combo places itself from the card's selectable, so it goes first.
        self._values.draw_choice_value(
            state,
            row,
            desc,
            tuple(BLEND_MODES),
            layout.split_blend_mode,
            enabled=stepped,
            tone=tone,
            activated=activated,
            second=True,
            left_x=blend_x,
        )
        fold = draw_split_twisty(
            self._ctx, "mixer", origin_x, first_line_band(card_span[0])
        )
        if fold.hovered:
            self._values.control_hovered = True
        if fold.pressed:
            self._ctx.controls.inspector.focus_row(row)
            self._values.press_swallowed = True
        self._draw_drag_handle(row, SPLIT_SCREEN, handle_x, card_span, "", name_colour)
        fader_left = self._draw_meter_icon(
            fader_x, text_y, OPACITY_FADER_GLYPH,
            pal.label if stepped else pal.disabled, _METER_LINES,
        )
        right = rect_max.x - imgui.get_style().frame_padding.x - right_margin()
        self._draw_fader(
            row, desc, fader_left, right, text_y,
            pct=layout.split_opacity_pct,
            level=None,
            colour=pal.value,
            tooltip=opacity_tooltip(None, layout.split_opacity_pct),
            set_pct=self._ctx.controls.layout.set_split_opacity_pct,
            dimmed=dimmed, stepped=stepped, activated=activated, active=active,
            hover_left=fader_x,
        )

    def _draw_output(self, state: TuningViewState) -> None:
        """The Output card: the finished frame's meters, on the layer cards' grid."""
        pal = palette()
        rect_max = imgui.get_item_rect_max()
        origin_x, line1_y = selectable_label_origin()
        line2_y = row_text_y(imgui.get_item_rect_min().y + second_line_drop())
        space = imgui.calc_text_size(" ").x
        blend_x, blend_w, fader_x = self._columns(state, origin_x)
        right = rect_max.x - imgui.get_style().frame_padding.x
        draw = imgui.get_window_draw_list()
        # A split with no visualizer over it, whose regions cannot add up.
        split = not state.guards_act
        # Line 1: the lamp at the card's left edge, where a layer card's drag
        # handle sits, then the name where a layer card's name sits, or a
        # space after the lamp if the lamp is wider than the handle.
        lamp_right = origin_x + imgui.calc_text_size(LAMP_WIDTH_TEXT).x
        name_x = max(origin_x + imgui.calc_text_size(drag_glyph_lead()).x, lamp_right + space)
        draw.add_text(
            imgui.ImVec2(name_x, line1_y),
            imgui.get_color_u32(rgba(pal.value)),
            OUTPUT_LABEL,
        )

        # Line 2: WG where a layer card has solo, M (muting the guards) where
        # it has mute, and FX where a layer card has its own, opening Post-FX.
        # With nothing for the guards to act on, M is off and its tooltip says why.
        band = (rect_max.y - row_band_side(), rect_max.y)
        self._draw_washout_guards(origin_x, band)
        self._draw_guards_mute(state, origin_x + row_band_side() + icon_gap(), band)
        self._draw_post_fx(origin_x + 2 * (row_band_side() + icon_gap()), band)

        output = self._ctx.controls.mixer_meters.output()
        if output is None:
            return

        if split:
            # Line 1: the regions under the blend mode column, then the light;
            # the limiter stands down, so it has no figure or bar.
            self._draw_regions(state, output, blend_x, blend_x + blend_w, line1_y)
            self._draw_output_light(output, fader_x, right - right_margin(), line1_y)
            self._draw_lamp(output, lamp_right, line1_y, split=True)
            return

        # Line 1: the limiter's figure under the blend mode, lined up with its
        # bar below, past the icon; the light meter (fader thick, so it reads
        # as the card's main reading) under the fader.
        figure = limiter_text(output)
        figure_x = blend_x + meter_icon_lead()
        draw.add_text(
            imgui.ImVec2(figure_x, line1_y),
            imgui.get_color_u32(rgba(pal.muted if output.cut is None else pal.value)),
            figure,
        )
        self._hover_tooltip(
            figure_x, figure_x + imgui.calc_text_size(figure).x, line1_y,
            GAIN_REDUCTION_TOOLTIP,
        )
        self._draw_output_light(output, fader_x, right - right_margin(), line1_y)
        self._draw_lamp(output, lamp_right, line1_y, split=False)

        # Line 2: gain reduction filling from the right under the figure, then
        # the drive.
        self._draw_meter(
            blend_x, blend_x + blend_w, line2_y, output.cut or 0.0,
            pal.meter_reduction, GAIN_REDUCTION_TOOLTIP, from_right=True,
            icon=LIMITER_METER_GLYPH,
        )
        self._draw_meter(
            fader_x, right - right_margin(), line2_y, output.drive or 0.0,
            pal.meter_reduction,
            drive_tooltip(output.threshold if output.drive is not None else None),
            threshold=output.threshold if output.drive is not None else None,
            icon=DRIVE_METER_GLYPH,
        )

    def _draw_output_light(
        self,
        output: OutputReading,
        left: float,
        right: float,
        text_y: float,
    ) -> None:
        """The finished frame's light meter, fader thick so it reads as the
        card's main reading, to the card's right edge; its percentage is in
        its tooltip."""
        meters = self._ctx.controls.mixer_meters
        self._draw_light_meter(
            None, left, right, text_y, output.light,
            output_light_tooltip(output.light_figure),
            peak=output.light_peak,
            max_hold=meters.output_light_max(),
            lines=_MAIN_METER_LINES,
        )

    def _draw_light_meter(
        self,
        slot: str | None,
        left: float,
        right: float,
        text_y: float,
        level: float,
        tooltip: str,
        *,
        peak: float,
        max_hold: float,
        lines: float,
    ) -> None:
        """A light meter with its red max hold line, which stays until a
        right-click on the meter (icon or bar) opens ``light_meter_menu`` from
        ``light_meter_hits`` to clear it. *slot* is the layer's, or None for
        the Output card.
        """
        line = imgui.get_text_line_height()
        self._draw_meter(
            left, right, text_y, level, palette().meter_light,
            light_meter_tooltip(tooltip, max_hold),
            peak=peak, max_hold=max_hold, lines=lines, icon=LIGHT_METER_GLYPH,
        )
        box = (left, text_y - line * 0.25, max(0.0, right - left), line * 1.5)
        self.light_meter_hits.append((box, slot))

    def _hover_tooltip(self, left: float, right: float, text_y: float, tooltip: str) -> bool:
        """Show *tooltip* while the pointer is over a span of one text line."""
        mouse = imgui.get_mouse_pos()
        line = imgui.get_text_line_height()
        if (
            not self._values.control_hovered
            and not self._ctx.input_blocked()
            and left <= mouse.x <= right
            and text_y <= mouse.y <= text_y + line
            and imgui.is_window_hovered()
        ):
            show_tooltip(tooltip)
            self._values.control_hovered = True
            return True
        return False

    def _draw_washout_guards(self, x: float, band: tuple[float, float]) -> None:
        press = icon_button(
            "##mixer-output-wg",
            "WG",
            x,
            band,
            color=palette().label,
            enabled=not self._ctx.input_blocked(),
            tooltip=WASHOUT_GUARDS_TOOLTIP,
        )
        if press.hovered:
            self._values.control_hovered = True
        if press.pressed:
            navigator = self._ctx.controls.navigator
            navigator.select(WASHOUT_GUARDS_ID)
            navigator.activate()
            self._values.press_swallowed = True

    def _draw_guards_mute(
        self, state: TuningViewState, x: float, band: tuple[float, float]
    ) -> None:
        """M: mute every Washout Guard, lit like a layer's mute while they are off."""
        pal = palette()
        layout = state.layout
        lit = not layout.washout_guards
        refused = state.mixer_locked or not state.guards_act
        if state.mixer_locked:
            tooltip = GUARDS_LOCKED_TOOLTIP
        elif refused:
            tooltip = GUARDS_IDLE_REASON
        else:
            tooltip = UNMUTE_GUARDS_TOOLTIP if lit else MUTE_GUARDS_TOOLTIP
        color = pal.override_glyph if lit else pal.label
        if not state.guards_act and not lit:
            color = pal.disabled
        fill = pal.override_bg if lit else None
        press = icon_button(
            "##mixer-output-mute",
            "M",
            x,
            band,
            color=color,
            fill=fill,
            # A refused mute keeps its state readable at half strength.
            fill_alpha=0.5 if refused else 1.0,
            enabled=not refused and not self._ctx.input_blocked(),
            tooltip=tooltip,
        )
        if press.hovered:
            self._values.control_hovered = True
        if press.pressed and not refused:
            self._ctx.controls.layout.set_washout_guards(lit)
            self._values.press_swallowed = True

    def _draw_regions(
        self,
        state: TuningViewState,
        output: OutputReading,
        left: float,
        right: float,
        text_y: float,
    ) -> None:
        """The regions icon, then one segment per layer in its strip colour,
        as wide as its share."""
        pal = palette()
        draw = imgui.get_window_draw_list()
        line = imgui.get_text_line_height()
        icon_left = left
        left = self._draw_meter_icon(
            left, text_y, REGIONS_METER_GLYPH, pal.label, _METER_LINES
        )
        width = max(0.0, right - left)
        bar_h = max(2.0, round(line * _METER_LINES))
        top = round(text_y + (line - bar_h) * 0.5)
        bottom = top + bar_h
        draw.add_rect_filled(
            imgui.ImVec2(left, top),
            imgui.ImVec2(left + width, bottom),
            imgui.get_color_u32(rgba(pal.fader_track)),
        )
        x = left
        for slot, share in output.shares or ():
            if slot not in state.layer_z_order or share <= 0.0:
                continue
            seg_right = min(left + width, x + width * share)
            draw.add_rect_filled(
                imgui.ImVec2(round(x), top),
                imgui.ImVec2(round(seg_right), bottom),
                imgui.get_color_u32(rgba(layer_colour(state, slot))),
            )
            x = seg_right
        self._hover_tooltip(
            icon_left, right, text_y, regions_tooltip(state, output.shares)
        )

    def _draw_lamp(
        self,
        output: OutputReading,
        right: float,
        text_y: float,
        *,
        split: bool,
    ) -> None:
        """A lamp ending at *right*, before the card's name on line 1, as wide
        as ``LAMP_WIDTH_TEXT``: under split, lit while the frame runs hot;
        under stack, where the guards keep it off white, lit while it washes
        out."""
        pal = palette()
        draw = imgui.get_window_draw_list()
        line = imgui.get_text_line_height()
        side = max(4.0, round(line * _LAMP_LINES))
        top = round(text_y + (line - side) * 0.5)
        lamp_left = right - imgui.calc_text_size(LAMP_WIDTH_TEXT).x
        now = time.perf_counter()
        if split:
            lit = output.hot_lit(now)
            tooltip = hot_tooltip(output.hot_fraction)
        else:
            lit = output.washout_lit(now)
            tooltip = washout_tooltip(output.washout_fraction)
        draw.add_rect_filled(
            imgui.ImVec2(lamp_left, top),
            imgui.ImVec2(right, top + side),
            imgui.get_color_u32(rgba(pal.meter_clip if lit else pal.fader_track)),
        )
        self._hover_tooltip(lamp_left, right, text_y, tooltip)

    def _draw_drag_handle(
        self,
        row: InspectorRow,
        key: str,
        x: float,
        card_span: tuple[float, float],
        tag: str,
        colour: tuple[int, int, int],
    ) -> None:
        """The reorder handle and ``VIZ 1`` on line 1 of the card spanning
        *card_span*; a drag moves the layer, or the split screen, in the stack."""
        session = self._ctx.controls.session
        if key == SPLIT_SCREEN:
            locked = session.layout.locked
        elif key in session.layers:
            locked = session.layers[key].locked
        else:
            return
        if self._row_drag.draw_layer_handle(
            DRAG_MIXER,
            key,
            x,
            first_line_band(card_span[0]),
            blocked=locked,
            text=tag,
            text_color=colour,
            span=card_span,
        ):
            self._ctx.controls.inspector.focus_row(row)
            self._values.press_swallowed = True
        if imgui.is_item_hovered():
            self._values.control_hovered = True

    def _draw_meter(
        self,
        left: float,
        right: float,
        text_y: float,
        level: float,
        colour: tuple[int, int, int],
        tooltip: str,
        *,
        peak: float | None = None,
        max_hold: float | None = None,
        threshold: float | None = None,
        from_right: bool = False,
        lines: float = _METER_LINES,
        icon: str | None = None,
        over: bool = False,
    ) -> None:
        """A bar from *left* to *right*, filled to *level* (0 to 1).

        *over* lights the bar's right end in ``highlight``, as the audio
        meter does while what the preset hears is past full scale.

        *max_hold* draws a red line, as tall as the yellow ticks, at the
        highest level the meter has read.

        *icon* draws that glyph at *left*, in *colour*, and starts the bar
        after it; its tooltip covers both.

        *peak* draws a tick that holds the recent peak. *threshold* draws a
        yellow tick there and fills past it in ``meter_reduction``.
        *from_right* fills from the right end, as gain reduction does.
        """
        pal = palette()
        draw = imgui.get_window_draw_list()
        line = imgui.get_text_line_height()
        hover_left = left
        if icon is not None:
            left = self._draw_meter_icon(left, text_y, icon, colour, lines)
        width = max(0.0, right - left)
        bar_h = max(2.0, round(line * lines))
        top = round(text_y + (line - bar_h) * 0.5)
        bottom = top + bar_h
        draw.add_rect_filled(
            imgui.ImVec2(left, top),
            imgui.ImVec2(left + width, bottom),
            imgui.get_color_u32(rgba(pal.fader_track)),
        )
        level = max(0.0, min(1.0, level))
        filled = round(width * level)
        if filled > 0:
            if from_right:
                start, end = left + width - filled, left + width
            else:
                start, end = left, left + filled
            draw.add_rect_filled(
                imgui.ImVec2(start, top),
                imgui.ImVec2(end, bottom),
                imgui.get_color_u32(rgba(colour)),
            )
        if over:
            lamp = min(width, round(line * _OVER_LAMP_LINES))
            draw.add_rect_filled(
                imgui.ImVec2(left + width - lamp, top),
                imgui.ImVec2(left + width, bottom),
                imgui.get_color_u32(rgba(pal.highlight)),
            )
        overhang = round(line * _TICK_OVERHANG_LINES)
        if threshold is not None:
            mark = max(0.0, min(1.0, threshold))
            tick_x = round(left + width * mark)
            if level > mark:
                draw.add_rect_filled(
                    imgui.ImVec2(tick_x, top),
                    imgui.ImVec2(left + filled, bottom),
                    imgui.get_color_u32(rgba(pal.meter_reduction)),
                )
            draw.add_rect_filled(
                imgui.ImVec2(tick_x - 1, top - overhang),
                imgui.ImVec2(tick_x + 1, bottom + overhang),
                imgui.get_color_u32(rgba(pal.highlight)),
            )
        if peak is not None and peak > level and peak > 0.0:
            peak_x = round(left + width * max(0.0, min(1.0, peak)))
            draw.add_rect_filled(
                imgui.ImVec2(peak_x - 1, top),
                imgui.ImVec2(peak_x + 1, bottom),
                imgui.get_color_u32(rgba(colour)),
            )
        if max_hold is not None and max_hold > 0.0:
            max_x = round(left + width * max(0.0, min(1.0, max_hold)))
            draw.add_rect_filled(
                imgui.ImVec2(max_x - 1, top - overhang),
                imgui.ImVec2(max_x + 1, bottom + overhang),
                imgui.get_color_u32(rgba(pal.meter_clip)),
            )
        self._hover_tooltip(hover_left, right, text_y, tooltip)

    @staticmethod
    def _draw_meter_icon(
        left: float,
        text_y: float,
        glyph: str,
        colour: tuple[int, int, int],
        lines: float,
    ) -> float:
        """*glyph* in the icon slot at *left*, its ink centred in the slot and
        on the bar (*lines* of the text line tall) beside it.

        Returns where the bar starts.
        """
        line = imgui.get_text_line_height()
        bar_h = max(2.0, round(line * lines))
        bar_mid = round(text_y + (line - bar_h) * 0.5) + bar_h * 0.5
        ink_x, ink_y, ink_w, ink_h = glyph_ink(glyph)
        slot = meter_icon_slot()
        x = round(left + (slot - ink_w) * 0.5 - ink_x)
        y = round(bar_mid - ink_h * 0.5 - ink_y)
        imgui.get_window_draw_list().add_text(
            imgui.ImVec2(x, y),
            imgui.get_color_u32(rgba(colour)),
            glyph,
        )
        return left + slot + ui_px(_METER_ICON_GAP_PX)

    def _draw_solo(
        self, state: TuningViewState, slot: str, x: float, band: tuple[float, float]
    ) -> None:
        pal = palette()
        lit = state.solo_slot == slot
        press = icon_button(
            f"##mixer-solo-{slot}",
            SOLO_GLYPH,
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

    def _draw_hidden_mark(
        self, slot: str, x: float, band: tuple[float, float]
    ) -> None:
        """The icon after the name of a layer the split screen hides."""
        if icon_button(
            f"##mixer-hidden-{slot}",
            HIDDEN_LAYER_GLYPH,
            x,
            band,
            color=palette().label,
            enabled=not self._ctx.input_blocked(),
            inert=True,
            tooltip=BEHIND_SPLIT_TOOLTIP,
        ).hovered:
            self._values.control_hovered = True

    def _draw_placed_mark(
        self,
        slot: str,
        x: float,
        band: tuple[float, float],
        *,
        split: bool,
        dimmed: bool,
    ) -> None:
        """The icon after a placed layer's name. A press opens its Placement page."""
        press = icon_button(
            f"##mixer-placed-{slot}",
            PLACED_LAYER_GLYPH,
            x,
            band,
            color=palette().disabled if dimmed else palette().label,
            enabled=not self._ctx.input_blocked(),
            tooltip=placed_mark_tooltip(split=split),
        )
        if press.hovered:
            self._values.control_hovered = True
        if press.pressed:
            self._open_layer_page(slot, LAYER_PAGE_PLACEMENT)

    def _open_layer_page(self, slot: str, page: str) -> None:
        navigator = self._ctx.controls.navigator
        navigator.select(layer_page_node_id(slot, page))
        navigator.activate()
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
            self._open_layer_page(slot, LAYER_PAGE_EFFECTS)

    def _draw_post_fx(self, x: float, band: tuple[float, float]) -> None:
        """The Output card's FX: opens Post-FX on its first effect, Mirror."""
        press = icon_button(
            "##mixer-output-fx",
            "FX",
            x,
            band,
            color=palette().label,
            enabled=not self._ctx.input_blocked(),
            tooltip=POST_FX_TOOLTIP,
        )
        if press.hovered:
            self._values.control_hovered = True
        if press.pressed:
            navigator = self._ctx.controls.navigator
            navigator.select(POST_FX_FIRST_PAGE)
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
        lit = block.muted
        press = icon_button(
            f"##mixer-mute-{slot}",
            "M",
            x,
            band,
            color=pal.override_glyph if lit else pal.label,
            fill=pal.override_bg if lit else None,
            enabled=stepped and not self._ctx.input_blocked(),
            tooltip=UNMUTE_TOOLTIP if lit else MUTE_TOOLTIP,
        )
        if press.hovered:
            self._values.control_hovered = True
        if press.pressed:
            self._ctx.controls.mixer.toggle_mute(slot)
            self._values.press_swallowed = True

    def _draw_audio_line(
        self,
        state: TuningViewState,
        row: InspectorRow,
        desc: RowDescriptor,
        gain_span: tuple[float, float],
        mix_span: tuple[float, float],
        text_y: float,
        dimmed: bool,
    ) -> None:
        """The card's gain and mix blend faders, under the audio and light
        meters and as wide as them; their values are in their tooltips.
        """
        assert desc.slot is not None
        slot = desc.slot
        controls = self._ctx.controls
        runtime = controls.session.layers[slot]
        locked = section_lock_blocks_mutation(controls.session, desc)
        live = not locked and not self._ctx.input_blocked()
        mixer = controls.mixer

        def set_gain(left: float, width: float, x: float) -> None:
            gain = gain_at(left, width, x)
            if gain != runtime.audio_gain:
                mixer.set_audio_gain(slot, gain)

        def set_mix(left: float, width: float, x: float) -> None:
            pct = opacity_at(left, width, x)
            if pct != runtime.mix_blend_pct:
                mixer.set_mix_blend(slot, pct)

        self._draw_line_fader(
            state, row, desc, "gain", GAIN_FADER_GLYPH, gain_span, text_y,
            fraction=lambda: gain_fraction(runtime.audio_gain),
            tooltip=lambda: gain_tooltip(runtime.audio_gain),
            live=live,
            dimmed=dimmed,
            set_at=set_gain,
        )
        blendable = runtime.stem != "full_mix"
        self._draw_line_fader(
            state, row, desc, "mix", MIX_FADER_GLYPH, mix_span, text_y,
            fraction=lambda: runtime.mix_blend_pct / 100.0 if blendable else 0.0,
            tooltip=lambda: mix_tooltip(runtime.mix_blend_pct) if blendable else MIX_FULL_MIX_TOOLTIP,
            live=live and blendable,
            dimmed=dimmed or not blendable,
            set_at=set_mix,
        )

    def _draw_line_fader(
        self,
        state: TuningViewState,
        row: InspectorRow,
        desc: RowDescriptor,
        name: str,
        glyph: str,
        span: tuple[float, float],
        text_y: float,
        *,
        fraction: Callable[[], float],
        tooltip: Callable[[], str],
        live: bool,
        dimmed: bool,
        set_at: Callable[[float, float, float], None],
    ) -> None:
        """*glyph* in the meter icon slot, then a fader filled to *fraction*,
        across *span*, as a meter would sit there. A press or drag on it calls
        *set_at* with the rail's left edge, its width, and the pointer's x;
        *fraction* and *tooltip* are read after that, so they show the new value.
        """
        assert desc.slot is not None
        pal = palette()
        draw = imgui.get_window_draw_list()
        line = imgui.get_text_line_height()
        left, right = span
        icon_colour = pal.label if live else pal.disabled
        rail_left = self._draw_meter_icon(left, text_y, glyph, icon_colour, _METER_LINES)
        width = max(0.0, right - rail_left)

        # Its own hit item over the icon and rail, after the card's
        # selectable, so the press is the fader's and not the card's.
        press = box_button(
            f"##mixer-{name}-{desc.slot}",
            (left, text_y - line * 0.25, max(0.0, right - left), line * 1.5),
            enabled=not self._ctx.input_blocked(),
            inert=not live,
            pointer=PointerShape.RESIZE_EW,
        )
        if press.activated and live:
            self._audio_drag = (name, desc)
            self._ctx.controls.inspector.focus_row(row)
        dragging = self._audio_drag == (name, desc)
        if dragging:
            if not live or not press.held:
                self._audio_drag = None
                dragging = False
            else:
                request_pointer(PointerShape.RESIZE_EW)
                set_at(rail_left, width, imgui.get_mouse_pos().x)
                # The card's own click must not also act on this press.
                self._values.press_swallowed = True
        if press.hovered or dragging:
            self._values.control_hovered = True
            show_tooltip(tooltip())

        rail_h = max(2.0, round(line * _FADER_RAIL_LINES))
        top = round(text_y + (line - rail_h) * 0.5)
        bottom = top + rail_h
        fill_colour = pal.disabled if dimmed or not live else layer_colour(state, desc.slot)
        draw.add_rect_filled(
            imgui.ImVec2(rail_left, top),
            imgui.ImVec2(rail_left + width, bottom),
            imgui.get_color_u32(rgba(pal.fader_track)),
        )
        thumb_x = rail_left + width * max(0.0, min(1.0, fraction()))
        if thumb_x > rail_left:
            draw.add_rect_filled(
                imgui.ImVec2(rail_left, top),
                imgui.ImVec2(thumb_x, bottom),
                imgui.get_color_u32(rgba(fill_colour, _FADER_FILL_ALPHA)),
            )
        thumb_w = max(4.0, round(line * _FADER_THUMB_WIDTH_LINES))
        thumb_h = max(rail_h + 4.0, round(line * _FADER_THUMB_LINES))
        if dragging:
            thumb_state = ButtonState.PRESSED
        elif press.hovered and live:
            thumb_state = ButtonState.HOVER
        else:
            thumb_state = ButtonState.REST
        thumb = (
            round(thumb_x - thumb_w * 0.5),
            round(text_y + (line - thumb_h) * 0.5),
            thumb_w,
            thumb_h,
        )
        if live and not dimmed:
            paint_look(draw, thumb, colour_look(fill_colour, thumb_state))
        else:
            paint_button(draw, thumb, ButtonTone.OFF, thumb_state)

    def _draw_fader(
        self,
        row: InspectorRow,
        desc: RowDescriptor,
        left: float,
        right: float,
        text_y: float,
        *,
        pct: int,
        level: int | None,
        colour: tuple[int, int, int],
        tooltip: str,
        set_pct: Callable[[int], None],
        dimmed: bool,
        stepped: bool,
        activated: bool,
        active: bool,
        hover_left: float,
    ) -> None:
        """The opacity rail from *left* to *right*, at *pct*, with a tick at the
        timeline's *level*; its icon starts at *hover_left*, and a press there
        sets the opacity too."""
        pal = palette()
        draw = imgui.get_window_draw_list()
        line = imgui.get_text_line_height()
        width = max(0.0, right - left)
        controls = self._ctx.controls
        live = stepped and not self._ctx.input_blocked()
        if not live and self._fader_drag == desc:
            self._fader_drag = None

        # Press or drag on the rail sets the opacity where the pointer is.
        mouse = imgui.get_mouse_pos()
        band_top = text_y - line * 0.5
        band_bottom = text_y + line * 1.5
        over = live and hover_left <= mouse.x <= right and band_top <= mouse.y <= band_bottom
        if over or self._fader_drag == desc:
            request_pointer(PointerShape.RESIZE_EW)
            self._values.control_hovered = True
            show_tooltip(tooltip)
        if over and activated:
            self._fader_drag = desc
            controls.inspector.focus_row(row)
        if self._fader_drag == desc:
            if not (active or imgui.is_mouse_down(0)):
                self._fader_drag = None
            else:
                pointed = opacity_at(left, width, mouse.x)
                if pointed != pct:
                    set_pct(pointed)
                self._values.press_swallowed = True

        # A thin rail, part filled in *colour*, then the thumb at
        # the opacity, then the playhead tick, so the thumb never hides it.
        rail_h = max(2.0, round(line * _FADER_RAIL_LINES))
        top = round(text_y + (line - rail_h) * 0.5)
        bottom = top + rail_h
        fill_colour = pal.disabled if dimmed or not stepped else colour
        draw.add_rect_filled(
            imgui.ImVec2(left, top),
            imgui.ImVec2(left + width, bottom),
            imgui.get_color_u32(rgba(pal.fader_track)),
        )
        thumb_x = left + width * pct / 100.0
        if thumb_x > left:
            draw.add_rect_filled(
                imgui.ImVec2(left, top),
                imgui.ImVec2(thumb_x, bottom),
                imgui.get_color_u32(rgba(fill_colour, _FADER_FILL_ALPHA)),
            )
        thumb_w = max(4.0, round(line * _FADER_THUMB_WIDTH_LINES))
        thumb_h = max(rail_h + 4.0, round(line * _FADER_THUMB_LINES))
        if self._fader_drag == desc:
            thumb_state = ButtonState.PRESSED
        elif over:
            thumb_state = ButtonState.HOVER
        else:
            thumb_state = ButtonState.REST
        thumb = (
            round(thumb_x - thumb_w * 0.5),
            round(text_y + (line - thumb_h) * 0.5),
            thumb_w,
            thumb_h,
        )
        if live and not dimmed:
            # In *colour*, with the shared button gradient.
            paint_look(draw, thumb, colour_look(fill_colour, thumb_state))
        else:
            paint_button(draw, thumb, ButtonTone.OFF, thumb_state)
        if level is not None and level != pct:
            tick_x = round(left + width * level / 100.0)
            overhang = round(line * _TICK_OVERHANG_LINES)
            draw.add_rect_filled(
                imgui.ImVec2(tick_x - 1, top - overhang),
                imgui.ImVec2(tick_x + 1, bottom + overhang),
                imgui.get_color_u32(rgba(pal.highlight)),
            )
