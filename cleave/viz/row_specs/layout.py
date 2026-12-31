"""Layout row specs: the Layout page (mode) and the Regions page for split (shape, transition)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cleave.config_schema.render import (
    SPLIT_DENSITY_STEP,
    SPLIT_DENSITY_STEP_LARGE,
    SPLIT_FEATHER_PCT_STEP,
    SPLIT_FEATHER_PCT_STEP_LARGE,
)
from cleave.song_length import (
    SONG_LENGTH_UNITS,
    song_length_display,
    song_length_unit_display,
)
from cleave.split_mask import split_invert_display
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.config_schema.render.layout import (
    SPLIT_DENSITY_MAX,
    SPLIT_DENSITY_MIN,
    SPLIT_FEATHER_PCT_MAX,
    SPLIT_FEATHER_PCT_MIN,
    SPLIT_SEED_MAX,
    LAYOUT_TRANSITION_MAX,
)
from cleave.viz.numeric_entry import NumericEntry
from cleave.viz.row_spec import FitStrategy, RowPresentStyle, RowSpec
from cleave.viz.row_specs.common import SPLIT_SCREEN_ROW_HELP, lock_text
from cleave.viz.tuning_view_state import TuningViewState

from cleave.config_schema.render import SPLIT_PATTERNS
from cleave.viz.row_specs.common import (
    bool_choice,
    on_off_text,
    options_choice,
    song_length_entry,
)
if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls

def _format_layout_pattern(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.layout.pattern

def _format_layout_feather(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.layout.feather_pct}%"

def _format_layout_density(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.layout.density:.1f}x"

def _format_layout_invert(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return split_invert_display(state.layout.invert)

def _format_layout_transition(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    pm = state.layout
    return song_length_display(pm.transition, pm.transition_unit)


def _format_layout_transition_unit(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return song_length_unit_display(state.layout.transition_unit)

def _format_layout_seed(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return str(state.layout.seed)

def _apply_layout_pattern(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.layout.step_pattern(delta=1 if forward else -1)

def _apply_layout_feather(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = (
        SPLIT_FEATHER_PCT_STEP_LARGE if large else SPLIT_FEATHER_PCT_STEP
    )
    delta = step if forward else -step
    controls.layout.set_feather_pct(
        controls.session.layout.feather_pct + delta
    )

def _apply_layout_density(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = SPLIT_DENSITY_STEP_LARGE if large else SPLIT_DENSITY_STEP
    delta = step if forward else -step
    controls.layout.set_density(
        controls.session.layout.density + delta
    )

def _apply_layout_invert(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.layout.step_invert(forward=forward)

def _apply_layout_transition(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    controls.layout.step_transition(forward=forward, large=large)


def _apply_layout_transition_unit(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.layout.step_transition_unit(delta=1 if forward else -1)


def _jump_layout_transition_unit(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    controls.layout.step_transition_unit(delta=delta)

def _apply_layout_seed(
    controls: TuningControls,
    _desc: RowDescriptor,
    _forward: bool,
    _large: bool,
) -> None:
    controls.layout.respin_seed()

def _format_layout_mode(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.layout.split)


def _format_layout_locked(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return lock_text(state.layout.locked)


def _apply_layout_mode(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.layout.step_mode(delta=1 if forward else -1)


def _apply_layout_locked(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    if controls.session.layout.locked != forward:
        controls.toggle_layout_locked()


def _jump_layout_pattern(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    controls.layout.step_pattern(delta=delta)

_DENSITY_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.layout.density,
    write=lambda c, _d, v: c.layout.set_density(v),
    minimum=SPLIT_DENSITY_MIN,
    maximum=SPLIT_DENSITY_MAX,
    decimals=1,
    unit="x",
)
_FEATHER_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.layout.feather_pct,
    write=lambda c, _d, v: c.layout.set_feather_pct(int(v)),
    minimum=SPLIT_FEATHER_PCT_MIN,
    maximum=SPLIT_FEATHER_PCT_MAX,
    unit="%",
)
# Seconds take any length in range; beats and bars only their listed steps.
_TRANSITION_ENTRY = song_length_entry(
    read=lambda c: c.session.layout.transition,
    write=lambda c, v: c.layout.set_transition(v),
    unit=lambda c: c.session.layout.transition_unit,
    max_seconds=LAYOUT_TRANSITION_MAX,
)
_SEED_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.layout.seed,
    write=lambda c, _d, v: c.layout.set_seed(int(v)),
    minimum=0,
    maximum=SPLIT_SEED_MAX,
)


SPECS: dict[RowKind, RowSpec] = {
    # Heads the first group of any page: see row_sections._general_section.
    RowKind.PAGE_GENERAL_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="General",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="General",
        help_description=(
            "The switches and settings that apply to the whole page.",
        ),
    ),
    RowKind.LAYOUT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Layout",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Layout",
        help_description=(
            "How the visualizers share the frame. They lie on top of one another, each with its own blend mode and opacity, or with split screen on the ones in the split screen sit side by side, each visible one in its own region of the frame. The Split screen card on Layout > Mixer sets how they go over the layers behind. Choose which those are under Split screen in the Layers list.",
        ),
    ),
    RowKind.LAYOUT_REGIONS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="regions",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Regions",
        help_description=(
            "The regions that split screen divides the frame into: their pattern, how often it repeats, how soft their edges are, and how quickly they reshape when a visualizer comes or goes.",
        ),
        parent_group="layout",
    ),
    RowKind.SPLIT_SCREEN_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="split screen",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Split Screen",
        help_entries=(
            ("Enter", "open Layout > Regions"),
            ("L", "lock / unlock Layout"),
            ("M", "move the split screen"),
        ),
        help_description=SPLIT_SCREEN_ROW_HELP,
        parent_group="layout",
    ),
    RowKind.LAYOUT_SHAPE_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Shape",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Shape",
        help_description=(
            "The shape of the regions, which visualizer gets which, and how soft their edges are.",
        ),
        parent_group="layout",
    ),
    RowKind.LAYOUT_TRANSITION_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Transition",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Transition",
        help_description=(
            "How long the regions take to wipe when a visualizer comes in or goes out.",
        ),
        parent_group="layout",
    ),
    RowKind.LAYOUT_MODE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="split screen",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_layout_mode,
        apply_horizontal=_apply_layout_mode,
        choice=bool_choice(lambda s, _d: s.layout.split),
        help_title="Split Screen",
        help_entries=(("Left/Right", "off / on"),),
        help_mode_entries=(
            ("off", "visualizers lie on top of one another, each with its own blend mode and opacity."),
            ("on", "each visible visualizer fills its own region of the frame, set on the Regions page."),
        ),
        help_description=(
            "How the visualizers share the frame.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.LAYOUT_LOCKED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="lock",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_layout_locked,
        apply_horizontal=_apply_layout_locked,
        choice=bool_choice(lambda s, _d: s.layout.locked, lock_text),
        help_title="Layout Lock",
        help_description=(
            "Protects the Layout settings from accidental edits.",
        ),
        blocked_by_section_lock=False,
    ),
    RowKind.LAYOUT_PATTERN: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="pattern",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_layout_pattern,
        apply_horizontal=_apply_layout_pattern,
        choice=options_choice(SPLIT_PATTERNS, lambda s, _d: s.layout.pattern, jump=_jump_layout_pattern),
        help_title="Pattern",
        help_entries=(("Left/Right", "choose pattern"),),
        help_description=(
            "The shape of the regions.",
        ),
        repeatable=True,
        parent_group="layout",
    ),
    RowKind.LAYOUT_DENSITY: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="density",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_layout_density,
        apply_horizontal=_apply_layout_density,
        numeric=_DENSITY_ENTRY,
        help_title="Density",
        help_description=(
            "How many times the pattern repeats across the frame. At 1.0x each visualizer gets a single region. Plasma starts at 5.0x; a density you have set stays when the pattern changes.",
        ),
        repeatable=True,
        parent_group="layout",
    ),
    RowKind.LAYOUT_FEATHER: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="feather",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_layout_feather,
        apply_horizontal=_apply_layout_feather,
        numeric=_FEATHER_ENTRY,
        help_title="Feather",
        help_entries=(
            ("Left/Right", "+/- 1%"),
            ("PgUp/PgDn", "+/- 10%"),
        ),
        help_description=(
            "Softness of the edges between regions, from hard lines at 0% to maximum overlap at 100%.",
        ),
        repeatable=True,
        parent_group="layout",
    ),
    RowKind.LAYOUT_INVERT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="invert",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_layout_invert,
        apply_horizontal=_apply_layout_invert,
        choice=bool_choice(lambda s, _d: s.layout.invert, split_invert_display),
        help_title="Invert",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Reverses the order in which visualizers are assigned to regions.",
        ),
        repeatable=True,
        parent_group="layout",
    ),
    RowKind.LAYOUT_TRANSITION_UNIT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="transition in",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_layout_transition_unit,
        apply_horizontal=_apply_layout_transition_unit,
        choice=options_choice(
            SONG_LENGTH_UNITS,
            lambda s, _d: s.layout.transition_unit,
            song_length_unit_display,
            jump=_jump_layout_transition_unit,
        ),
        help_title="Transition In",
        help_entries=(("Left/Right", "beats / bars / time"),),
        help_description=(
            "What the transition is counted in. beats and bars follow the song's tempo, so a wipe keeps time with the music; time sets it in seconds. Switching keeps the length as close as it can.",
        ),
        repeatable=True,
        parent_group="layout",
    ),
    RowKind.LAYOUT_TRANSITION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="transition",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_layout_transition,
        apply_horizontal=_apply_layout_transition,
        numeric=_TRANSITION_ENTRY,
        help_title="Transition",
        help_entries=(
            ("Left/Right", "next / previous length"),
            ("PgUp/PgDn", "+/- 1s, in time"),
        ),
        help_description=(
            "How long the regions take to wipe when a visualizer comes in or goes out: 1/4, 1/2, 1, 2, 3, or 4 beats; 1/2, 1, 2, or 4 bars; or up to 5.0s in time. 0 is instant.",
            "Visualizers outside the split screen use the fades on Timeline > Visualizer Cuts instead.",
        ),
        repeatable=True,
        parent_group="layout",
    ),
    RowKind.LAYOUT_SEED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="seed",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_layout_seed,
        apply_horizontal=_apply_layout_seed,
        numeric=_SEED_ENTRY,
        help_title="Seed",
        help_entries=(("Left/Right", "new random seed"),),
        help_description=(
            "Random seed for the plasma patterns. Change it for a different plasma shape.",
        ),
        repeatable=True,
        parent_group="layout",
    ),
}
