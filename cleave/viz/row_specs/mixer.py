"""Mixer row specs: one card per layer with its blend mode and opacity,
one for the split screen, then the Output card."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cleave.blend_modes import BLEND_MODE_HELP_ENTRIES, BLEND_MODES
from cleave.viz.navigator import SPLIT_SCREEN_PAGE_ID, layer_node_id
from cleave.viz.numeric_entry import NumericEntry
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import FitStrategy, RowPresentStyle, RowSpec, SplitHelp
from cleave.viz.row_specs.common import options_choice
from cleave.viz.tuning_view_state import TrackBlock, TuningViewState

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls

OPACITY_STEP = 1
OPACITY_STEP_LARGE = 10


def _block(state: TuningViewState, desc: RowDescriptor) -> TrackBlock:
    assert desc.slot is not None
    return state.tracks[desc.slot]


def _format_opacity(state: TuningViewState, desc: RowDescriptor) -> str:
    return f"{_block(state, desc).runtime.opacity_pct}%"


def _apply_opacity(
    controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool
) -> None:
    if desc.slot is None:
        return
    step = OPACITY_STEP_LARGE if large else OPACITY_STEP
    controls.mixer.step_opacity(desc.slot, step if forward else -step)


def _jump_blend(controls: TuningControls, desc: RowDescriptor, delta: int) -> None:
    if desc.slot is not None:
        controls.mixer.step_blend(desc.slot, delta)


def _toggle_mute(controls: TuningControls, desc: RowDescriptor) -> None:
    if desc.slot is not None:
        controls.mixer.toggle_mute(desc.slot)


def _toggle_solo(controls: TuningControls, desc: RowDescriptor) -> None:
    if desc.slot is not None:
        controls.mixer.toggle_solo(desc.slot)


def _read_opacity(controls: TuningControls, desc: RowDescriptor) -> float:
    assert desc.slot is not None
    return float(controls.session.layers[desc.slot].opacity_pct)


def _write_opacity(controls: TuningControls, desc: RowDescriptor, value: float) -> None:
    if desc.slot is not None:
        controls.mixer.set_opacity(desc.slot, int(value))


def _apply_split_opacity(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool
) -> None:
    step = OPACITY_STEP_LARGE if large else OPACITY_STEP
    now = controls.session.layout.split_opacity_pct
    controls.layout.set_split_opacity_pct(now + (step if forward else -step))


def _in_split(state: TuningViewState, desc: RowDescriptor) -> bool:
    return desc.slot is not None and state.layer_in_split(desc.slot)


def _layer_page(desc: RowDescriptor) -> str:
    assert desc.slot is not None
    return layer_node_id(desc.slot)


def _open_washout_guards(controls: TuningControls, _desc: RowDescriptor) -> None:
    """Open Mixer > Washout Guards from the Output card."""
    controls.navigator.select("mixer.washout_guards")
    controls.navigator.activate()


def mixer_playhead_text(block: TrackBlock) -> str:
    """What the timeline does to the layer at the playhead, or empty for nothing."""
    parts: list[str] = []
    level = block.mixer_level_pct
    if level is not None and level != block.runtime.opacity_pct:
        parts.append(f"{level}% at the playhead (clip level)")
    if block.mixer_clip_blend is not None and block.mixer_clip_blend != block.runtime.blend_mode:
        parts.append(f"clip blend mode: {block.mixer_clip_blend}")
    return "; ".join(parts)


def _tooltip(state: TuningViewState, desc: RowDescriptor) -> str:
    return mixer_playhead_text(_block(state, desc))


_OPACITY_ENTRY = NumericEntry(
    read=_read_opacity,
    write=_write_opacity,
    minimum=0,
    maximum=100,
    unit="%",
)


# Help shared by a card's stack and split help.
_CARD_INTRO = "One card per visualizer, in the order the frame is built. Hover a control to see what it is."
_LAYER_TOPIC = ("Visualizer", (
    "Drag the handle by the visualizer's name to move the visualizer up or down the stack. The name dims while the visualizer is not on screen; hover it to see why. Its preset and stem are on its own page under Layers, which a double-click on the card opens.",
))
_BUTTONS_TOPIC = ("S, M, FX", (
    "S plays this visualizer on its own and M turns it off, the same switch as its power button. FX opens the visualizer's Effects page.",
))
_AUDIO_TOPIC = ("Audio", (
    "The level of what the preset hears at the playhead: the stem, plus any mix blend, times its gain. Past full scale the meter pins and its right end lights yellow; projectM does not clip, but waveforms can run off the frame.",
    "Press A, or click the audio button at the end of the headings, to show the audio controls: a line under each card with gain and mix blend side by side, so you can tune what each preset hears while you watch. Gain is how loud the stem reaches the preset, not what you hear; the visualizer's audio gain row and mix blend row explain both in full.",
))


SPECS: dict[RowKind, RowSpec] = {
    RowKind.MIXER_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="mixer",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Mixer",
        help_description=(
            "Every visualizer's blend mode and opacity on one page, in the order the frame is built, then the Output card's meters.",
            "A yellow tick on a fader indicates the timeline clip is driving opacity.",
        ),
        split_help=SplitHelp(
            description=(
                "Every visualizer on one page, in the order the frame is built, with its audio and light meters, then the Output card's meters. The Split screen card sets how the whole split screen goes over the layers behind it.",
            ),
        ),
    ),
    RowKind.MIXER_CHANNEL: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="",
        present_style=RowPresentStyle.MIXER_CHANNEL,
        format_value=_format_opacity,
        apply_horizontal=_apply_opacity,
        numeric=_OPACITY_ENTRY,
        double_click_page=_layer_page,
        help_double_click="open the visualizer's page",
        # Blend mode is the row's second dropdown, so Left/Right and Enter
        # stay on opacity.
        second_choice=options_choice(
            BLEND_MODES,
            lambda s, d: _block(s, d).runtime.blend_mode,
            jump=_jump_blend,
            combo=True,
        ),
        tooltip=_tooltip,
        # The split screen shows each visualizer in it at full strength.
        inert=_in_split,
        toggle_enabled=_toggle_mute,
        toggle_solo=_toggle_solo,
        help_title="Mixer",
        help_entries=(
            ("Left/Right", "opacity +/- 1%"),
            ("PgUp/PgDn", "opacity +/- 10%"),
            ("B / Shift+B", "next / previous blend mode"),
            ("S", "solo"),
            ("M", "mute"),
            ("A", "show / hide audio controls"),
        ),
        help_description=(_CARD_INTRO,),
        help_topics=(
            _LAYER_TOPIC,
            ("Blend mode", (
                "How the visualizer combines with the visualizers beneath it. An asterisk indicates the timeline clip is driving the blend mode. The modes are listed below.",
            )),
            ("Opacity", (
                "How strongly the visualizer shows. A yellow tick on the fader indicates the timeline clip is driving opacity.",
            )),
            _BUTTONS_TOPIC,
            _AUDIO_TOPIC,
            ("Light", (
                "How much brightness the visualizer adds to the frame, with a tick for the recent peak. A red line holds the highest it has read until you right-click the meter to reset it or every light meter. Hover the card to see what the visual limiter takes off. The Output card and Mixer > Washout Guards cover the rest.",
            )),
        ),
        help_mode_entries=BLEND_MODE_HELP_ENTRIES,
        help_mode_title="Blend modes",
        split_help=SplitHelp(
            entries=(("S", "solo"), ("M", "mute"), ("A", "show / hide audio controls")),
            description=(_CARD_INTRO,),
            topics=(
                _LAYER_TOPIC,
                _BUTTONS_TOPIC,
                _AUDIO_TOPIC,
                ("Light", (
                    "How bright the visualizer's own picture is, however much of the frame its region takes, with a tick for the recent peak. A red line holds the highest it has read until you right-click the meter to reset it or every light meter. The Output card shows how much of the frame each visualizer holds.",
                )),
            ),
            numeric=False,
        ),
        repeatable=True,
        parent_group="mixer",
        blocked_by_section_lock=True,
    ),
    RowKind.MIXER_SPLIT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="",
        present_style=RowPresentStyle.MIXER_CHANNEL,
        format_value=lambda s, _d: f"{s.layout.split_opacity_pct}%",
        apply_horizontal=_apply_split_opacity,
        numeric=NumericEntry(
            read=lambda c, _d: float(c.session.layout.split_opacity_pct),
            write=lambda c, _d, value: c.layout.set_split_opacity_pct(int(value)),
            minimum=0,
            maximum=100,
            unit="%",
        ),
        double_click_page=lambda _d: SPLIT_SCREEN_PAGE_ID,
        help_double_click="open Split Screen",
        second_choice=options_choice(
            BLEND_MODES,
            lambda s, _d: s.layout.split_blend_mode,
            jump=lambda c, _d, delta: c.layout.step_split_blend(delta=delta),
            combo=True,
        ),
        help_title="Split Screen",
        help_entries=(
            ("Left/Right", "opacity +/- 1%"),
            ("PgUp/PgDn", "opacity +/- 10%"),
            ("B / Shift+B", "next / previous blend mode"),
            ("A", "show / hide audio controls"),
            ("F", "fold / unfold"),
        ),
        help_description=(
            "How the whole split screen goes over the layers behind it, as if its regions were one layer. The visualizers in it are the cards indented under this one. A card above this one is in front of the split screen, and one below the indented cards is behind it.",
            "Drag its handle to move the split screen past the other cards. Its arrow, or F, folds the split screen down to this card. Drag a card in among the indented ones, or out, to change who is in the split screen.",
            "On solid at 100% the regions hide everything behind them. With cover or screen, text or a visualizer behind shows through the dark parts of the presets.",
            "With nothing behind the split screen, solid at 100% is the one to use: cover and screen look the same as solid there, and take a little more work to draw.",
        ),
        help_mode_entries=BLEND_MODE_HELP_ENTRIES,
        help_mode_title="Blend modes",
        parent_group="mixer",
        blocked_by_section_lock=True,
    ),
    RowKind.MIXER_OUTPUT: RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label="",
        present_style=RowPresentStyle.MIXER_CHANNEL,
        apply_action=_open_washout_guards,
        activate_on_double_click=True,
        # Set off from the layer cards: it sums them up, it is not one more.
        double_divider_before=True,
        help_title="Output",
        help_entries=(("Enter", "open Washout Guards"),),
        help_description=(
            "What the finished frame looks like after the Washout Guards, before Post-FX and the layers above the Post-FX line. The guards' settings are on Mixer > Washout Guards.",
            "Light: how bright the frame is, with a tick that holds the recent peak and a red line that holds the highest until you right-click it to reset it; hover it for the percentage. The lamp before Output lights when more of the frame than the limiter threshold is bright and colourless.",
            "Limiter: the figure and the bar under it show how far the limiter is pulling the visualizers down. Drive shows how much of the frame is washed out (bright and grey) before the limiter dims it, against the limiter threshold in yellow; when it stays over the line, lower the visualizers' opacity rather than leaning on the limiter.",
            "WG opens the Washout Guards; M mutes them all (lit while they are off), to compare the visualizers raw against guarded. FX opens Post-FX, the effects on the finished frame.",
        ),
        split_help=SplitHelp(
            entries=(("Enter", "open Washout Guards"),),
            description=(
                "What the finished frame looks like, before Post-FX and the layers above the Post-FX line.",
                "Light: how bright the frame is, with a tick that holds the recent peak and a red line that holds the highest until you right-click it to reset it; hover it for the percentage. The lamp before Output lights when more than a sliver of the frame is near white.",
                "Regions: how much of the frame each visualizer holds, in its strip colour.",
                "The Washout Guards have nothing to act on now; WG opens their page, which says why. FX opens Post-FX, the effects on the finished frame.",
            ),
        ),
        parent_group="mixer",
    ),
}
