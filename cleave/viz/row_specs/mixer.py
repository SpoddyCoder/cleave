"""Layout > Mixer row specs: one card per layer with its blend mode and opacity."""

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
            "Every layer's blend mode and opacity on one page, in the order the frame is built. They apply while the Layout is stack; under split each layer fills its own region at full strength.",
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
            "Blend mode is how the layer combines with the layers beneath it. Opacity is how strongly it shows. Drag the handle by the layer number to change the layer order. S plays this layer on its own; M hides it; FX opens the layer's Effects page. While the timeline is on, M overrides the timeline for this layer, as the strip's eye does.",
        ),
        help_mode_entries=BLEND_MODE_HELP_ENTRIES,
        repeatable=True,
        parent_group="layout.mixer",
        blocked_by_section_lock=True,
    ),
}
