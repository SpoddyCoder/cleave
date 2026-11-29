"""Pattern mask row specs for the live tuning overlay."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cleave.config_schema.render import (
    PATTERN_MASK_DENSITY_STEP,
    PATTERN_MASK_DENSITY_STEP_LARGE,
    PATTERN_MASK_FEATHER_PCT_STEP,
    PATTERN_MASK_FEATHER_PCT_STEP_LARGE,
    PATTERN_MASK_TRANSITION_UNITS,
    PatternMaskTransitionUnit,
)
from cleave.pattern_mask import pattern_mask_invert_display
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.config_schema.render.pattern_mask import (
    PATTERN_MASK_DENSITY_MAX,
    PATTERN_MASK_DENSITY_MIN,
    PATTERN_MASK_FEATHER_PCT_MAX,
    PATTERN_MASK_FEATHER_PCT_MIN,
    PATTERN_MASK_SEED_MAX,
    PATTERN_MASK_TRANSITION_MAX,
    PATTERN_MASK_TRANSITION_MIN,
    pattern_mask_transition_steps,
)
from cleave.viz.numeric_entry import Limits, NumericEntry
from cleave.viz.row_spec import FitStrategy, RowPresentStyle, RowSpec
from cleave.viz.row_specs.common import lock_text, on_off_text
from cleave.viz.tuning_view_state import TuningViewState

from cleave.config_schema.render import PATTERN_MASK_TYPES
from cleave.viz.row_specs.common import bool_choice, options_choice
if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls

def _format_pattern_mask_type(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.pattern_mask.type

def _format_pattern_mask_feather(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.pattern_mask.feather_pct}%"

def _format_pattern_mask_density(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.pattern_mask.density:.1f}x"

def _format_pattern_mask_invert(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return pattern_mask_invert_display(state.pattern_mask.invert)

_TRANSITION_UNIT_LABELS: dict[PatternMaskTransitionUnit, str] = {
    "beats": "beats",
    "bars": "bars",
    "seconds": "time",
}
_FRACTIONS = {0.25: "1/4", 0.5: "1/2"}


def transition_unit_display(unit: PatternMaskTransitionUnit) -> str:
    return _TRANSITION_UNIT_LABELS[unit]


def transition_display(amount: float, unit: PatternMaskTransitionUnit) -> str:
    """*amount* of *unit* as the inspector shows it: 1/2 beat, 2 bars, 0.5s."""
    if unit == "seconds":
        return f"{amount:.1f}s"
    if amount <= 0.0:
        return "0 (instant)"
    word = "beat" if unit == "beats" else "bar"
    count = _FRACTIONS.get(amount, f"{amount:g}")
    return f"{count} {word}" if amount <= 1.0 else f"{count} {word}s"


def _format_pattern_mask_transition(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    pm = state.pattern_mask
    return transition_display(pm.transition, pm.transition_unit)


def _format_pattern_mask_transition_unit(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return transition_unit_display(state.pattern_mask.transition_unit)

def _format_pattern_mask_seed(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return str(state.pattern_mask.seed)

def _toggle_pattern_mask_enabled(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    if controls.session.pattern_mask.locked:
        return
    enabled = controls.session.pattern_mask.enabled
    controls.pattern_mask.set_enabled(not enabled)


def _apply_pattern_mask_type(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.pattern_mask.step_type(delta=1 if forward else -1)

def _apply_pattern_mask_feather(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = (
        PATTERN_MASK_FEATHER_PCT_STEP_LARGE if large else PATTERN_MASK_FEATHER_PCT_STEP
    )
    delta = step if forward else -step
    controls.pattern_mask.set_feather_pct(
        controls.session.pattern_mask.feather_pct + delta
    )

def _apply_pattern_mask_density(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = PATTERN_MASK_DENSITY_STEP_LARGE if large else PATTERN_MASK_DENSITY_STEP
    delta = step if forward else -step
    controls.pattern_mask.set_density(
        controls.session.pattern_mask.density + delta
    )

def _apply_pattern_mask_invert(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.pattern_mask.step_invert(forward=forward)

def _apply_pattern_mask_transition(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    controls.pattern_mask.step_transition(forward=forward, large=large)


def _apply_pattern_mask_transition_unit(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.pattern_mask.step_transition_unit(delta=1 if forward else -1)


def _jump_pattern_mask_transition_unit(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    controls.pattern_mask.step_transition_unit(delta=delta)

def _apply_pattern_mask_seed(
    controls: TuningControls,
    _desc: RowDescriptor,
    _forward: bool,
    _large: bool,
) -> None:
    controls.pattern_mask.respin_seed()

def _visibility_pattern_mask(
    state: TuningViewState, _desc: RowDescriptor
) -> tuple[bool, bool]:
    return (state.pattern_mask.enabled, False)

def _format_pattern_mask_enabled(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.pattern_mask.enabled)


def _format_pattern_mask_locked(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return lock_text(state.pattern_mask.locked)


def _apply_pattern_mask_enabled(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.pattern_mask.set_enabled(forward)


def _apply_pattern_mask_locked(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    if controls.session.pattern_mask.locked != forward:
        controls.toggle_pattern_mask_locked()


def _jump_pattern_mask_type(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    controls.pattern_mask.step_type(delta=delta)

def _transition_limits(controls: TuningControls, _desc: RowDescriptor) -> Limits:
    return PATTERN_MASK_TRANSITION_MIN, PATTERN_MASK_TRANSITION_MAX


def _transition_steps(
    controls: TuningControls, _desc: RowDescriptor
) -> tuple[float, ...] | None:
    return pattern_mask_transition_steps(controls.session.pattern_mask.transition_unit)


def _transition_unit(controls: TuningControls, _desc: RowDescriptor) -> str:
    unit = controls.session.pattern_mask.transition_unit
    return "s" if unit == "seconds" else unit


_DENSITY_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.pattern_mask.density,
    write=lambda c, _d, v: c.pattern_mask.set_density(v),
    minimum=PATTERN_MASK_DENSITY_MIN,
    maximum=PATTERN_MASK_DENSITY_MAX,
    decimals=1,
    unit="x",
)
_FEATHER_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.pattern_mask.feather_pct,
    write=lambda c, _d, v: c.pattern_mask.set_feather_pct(int(v)),
    minimum=PATTERN_MASK_FEATHER_PCT_MIN,
    maximum=PATTERN_MASK_FEATHER_PCT_MAX,
    unit="%",
)
# Seconds take any length in range; beats and bars only their listed steps.
_TRANSITION_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.pattern_mask.transition,
    write=lambda c, _d, v: c.pattern_mask.set_transition(v),
    decimals=2,
    limits=_transition_limits,
    allowed=_transition_steps,
    unit_for=_transition_unit,
)
_SEED_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.pattern_mask.seed,
    write=lambda c, _d, v: c.pattern_mask.set_seed(int(v)),
    minimum=0,
    maximum=PATTERN_MASK_SEED_MAX,
)


SPECS: dict[RowKind, RowSpec] = {
    RowKind.PATTERN_MASK_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Pattern Mask",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        visibility_icon=_visibility_pattern_mask,
        help_title="Pattern Mask",
        help_description=(
            "Divides the frame into regions, one per visible layer, so layers sit side by side instead of stacking. While on, it overrides each layer's blend mode and opacity.",
        ),
        toggle_enabled=_toggle_pattern_mask_enabled,
    ),
    RowKind.PATTERN_MASK_PATTERN_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="pattern",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Pattern",
        help_description=(
            "The geometry used to divide the frame between layers.",
        ),
        parent_group="pattern_mask",
    ),
    RowKind.PATTERN_MASK_EDGES_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="edges & motion",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Edges & Motion",
        help_description=(
            "Edge softness, and how regions reshape when a layer comes or goes.",
        ),
        parent_group="pattern_mask",
    ),
    RowKind.PATTERN_MASK_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_pattern_mask_enabled,
        apply_horizontal=_apply_pattern_mask_enabled,
        choice=bool_choice(lambda s, _d: s.pattern_mask.enabled),
        help_title="Pattern Mask Enabled",
        help_description=(
            "Switches the mask on. While it is on, it overrides each layer's blend mode and opacity.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.PATTERN_MASK_LOCKED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="lock",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_pattern_mask_locked,
        apply_horizontal=_apply_pattern_mask_locked,
        choice=bool_choice(lambda s, _d: s.pattern_mask.locked, lock_text),
        help_title="Pattern Mask Lock",
        help_description=(
            "Protects the Pattern Mask settings from accidental edits.",
        ),
        blocked_by_section_lock=False,
    ),
    RowKind.PATTERN_MASK_TYPE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="type",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_pattern_mask_type,
        apply_horizontal=_apply_pattern_mask_type,
        choice=options_choice(PATTERN_MASK_TYPES, lambda s, _d: s.pattern_mask.type, jump=_jump_pattern_mask_type),
        help_title="Type",
        help_entries=(("Left/Right", "choose pattern type"),),
        help_description=(
            "The shape of the regions.",
        ),
        repeatable=True,
        parent_group="pattern_mask",
    ),
    RowKind.PATTERN_MASK_DENSITY: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="density",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_pattern_mask_density,
        apply_horizontal=_apply_pattern_mask_density,
        numeric=_DENSITY_ENTRY,
        help_title="Density",
        help_description=(
            "How many times the pattern repeats across the frame. At 1.0x each layer gets a single region.",
        ),
        repeatable=True,
        parent_group="pattern_mask",
    ),
    RowKind.PATTERN_MASK_FEATHER: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="feather",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_pattern_mask_feather,
        apply_horizontal=_apply_pattern_mask_feather,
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
        parent_group="pattern_mask",
    ),
    RowKind.PATTERN_MASK_INVERT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="invert",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_pattern_mask_invert,
        apply_horizontal=_apply_pattern_mask_invert,
        choice=bool_choice(lambda s, _d: s.pattern_mask.invert, pattern_mask_invert_display),
        help_title="Invert",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Reverses the order in which layers are assigned to regions.",
        ),
        repeatable=True,
        parent_group="pattern_mask",
    ),
    RowKind.PATTERN_MASK_TRANSITION_UNIT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="transition in",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_pattern_mask_transition_unit,
        apply_horizontal=_apply_pattern_mask_transition_unit,
        choice=options_choice(
            PATTERN_MASK_TRANSITION_UNITS,
            lambda s, _d: s.pattern_mask.transition_unit,
            transition_unit_display,
            jump=_jump_pattern_mask_transition_unit,
        ),
        help_title="Transition In",
        help_entries=(("Left/Right", "beats / bars / time"),),
        help_description=(
            "What the transition is counted in. beats and bars follow the song's tempo, so a wipe keeps time with the music; time sets it in seconds. Switching keeps the length as close as it can.",
        ),
        repeatable=True,
        parent_group="pattern_mask",
    ),
    RowKind.PATTERN_MASK_TRANSITION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="transition",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_pattern_mask_transition,
        apply_horizontal=_apply_pattern_mask_transition,
        numeric=_TRANSITION_ENTRY,
        help_title="Transition",
        help_entries=(
            ("Left/Right", "next / previous length"),
            ("PgUp/PgDn", "+/- 1s, in time"),
        ),
        help_description=(
            "How long regions take to reshape when a layer turns on or off: 1/4, 1/2, 1, 2, 3, or 4 beats; 1/2, 1, or 2 bars; or up to 5.0s in time. 0 snaps instantly.",
        ),
        repeatable=True,
        parent_group="pattern_mask",
    ),
    RowKind.PATTERN_MASK_SEED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="seed",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_pattern_mask_seed,
        apply_horizontal=_apply_pattern_mask_seed,
        numeric=_SEED_ENTRY,
        help_title="Seed",
        help_entries=(("Left/Right", "new random seed"),),
        help_description=(
            "Random seed for the plasma patterns. Change it for a different plasma shape.",
        ),
        repeatable=True,
        parent_group="pattern_mask",
    ),
}
