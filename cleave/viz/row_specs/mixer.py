"""Layout > Mixer row specs: one card per layer with its blend mode and opacity,
then the Output card."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cleave.blend_modes import BLEND_MODE_HELP_ENTRIES, BLEND_MODES
from cleave.viz.numeric_entry import NumericEntry
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import FitStrategy, RowPresentStyle, RowSpec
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


def _split(state: TuningViewState, _desc: RowDescriptor) -> bool:
    return state.layout.split


def _open_washout_guards(controls: TuningControls, _desc: RowDescriptor) -> None:
    """Open Layout > Washout Guards from the Output card; listed only in stack."""
    if controls.session.layout.split:
        return
    controls.navigator.select("layout.washout_guards")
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


SPECS: dict[RowKind, RowSpec] = {
    RowKind.MIXER_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="mixer",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Mixer",
        help_description=(
            "Every layer's blend mode and opacity on one page, in the order the frame is built, then the Output card's meters. Blend mode and opacity apply while the Layout is stack; under split each layer fills its own region at full strength, so they rest switched off.",
            "A yellow tick on a fader shows the opacity the timeline gives the layer at the playhead.",
        ),
        parent_group="layout",
    ),
    RowKind.MIXER_CHANNEL: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="",
        present_style=RowPresentStyle.MIXER_CHANNEL,
        format_value=_format_opacity,
        apply_horizontal=_apply_opacity,
        numeric=_OPACITY_ENTRY,
        # Blend mode is the row's second dropdown, so Left/Right and Enter
        # stay on opacity.
        second_choice=options_choice(
            BLEND_MODES,
            lambda s, d: _block(s, d).runtime.blend_mode,
            jump=_jump_blend,
            combo=True,
        ),
        tooltip=_tooltip,
        # Split uses each layer at full opacity with screen blend.
        inert=_split,
        toggle_enabled=_toggle_mute,
        toggle_solo=_toggle_solo,
        help_title="Mixer",
        help_entries=(
            ("Left/Right", "opacity +/- 1%"),
            ("PgUp/PgDn", "opacity +/- 10%"),
            ("B / Shift+B", "next / previous blend mode"),
            ("S", "solo"),
            ("M", "mute"),
        ),
        help_description=(
            "Blend mode is how the layer combines with the layers beneath it. Opacity is how strongly it shows. The handle over the audio meter sets the layer's audio gain, how loud its stem reaches the preset; the meter still shows the stem as it is. Drag the handle by the layer number to change the layer order. S plays this layer on its own; M hides it; FX opens the layer's Effects page. While the timeline is on, M overrides the timeline for this layer, as the strip's eye does.",
        ),
        help_mode_entries=BLEND_MODE_HELP_ENTRIES,
        repeatable=True,
        parent_group="layout.mixer",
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
        help_entries=(("Enter", "open Washout Guards (stack)"),),
        help_description=(
            "What the finished frame looks like after the Washout Guards, before the fade and the overlay cards. Master fade is on Post-FX > Fade and the guards' settings are on Layout > Washout Guards.",
            "Light: how bright the frame is, with a tick that holds the recent peak. The lamp at the end lights when more than a sliver of the frame is near white.",
            "Limiter (stack): the figure and the bar under it show how far the limiter is pulling the layers down. Drive shows how much of the frame is washed out (bright and grey) before the limiter dims it, against the limiter threshold in yellow; when it stays over the line, lower the layers' opacity rather than leaning on the limiter.",
            "Regions (split): how much of the frame each layer holds, in its strip colour.",
            "WG opens the Washout Guards; M mutes them all (lit while they are off), to compare the layers raw against guarded. FX opens Post-FX > Fade, the effects on the finished frame.",
        ),
        parent_group="layout.mixer",
    ),
}
