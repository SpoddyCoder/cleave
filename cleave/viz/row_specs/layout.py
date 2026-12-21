"""Layout row specs: the Layout page (mode, automatic layer visibility, layer in / out) and the Regions page for split."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cleave.config_schema.render import (
    LAYOUT_MODES,
    SPLIT_DENSITY_STEP,
    SPLIT_DENSITY_STEP_LARGE,
    SPLIT_FEATHER_PCT_STEP,
    SPLIT_FEATHER_PCT_STEP_LARGE,
    LAYOUT_TRANSITION_UNITS,
    STEM_HOLD_BARS_CHOICES,
    STEM_HOLD_SEC_CHOICES,
    STEM_SENSITIVITY_STEP,
    STEM_SENSITIVITY_STEP_LARGE,
    LayoutTransitionUnit,
)
from cleave.stem_presence import (
    STEM_SENSITIVITY_MAX,
    STEM_SENSITIVITY_MIN,
    STEM_SNAPS,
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
    LAYOUT_TRANSITION_MIN,
    layout_transition_steps,
)
from cleave.viz.numeric_entry import Limits, NumericEntry
from cleave.viz.row_spec import FitStrategy, RowPresentStyle, RowSpec
from cleave.viz.row_specs.common import lock_text
from cleave.viz.tuning_view_state import TuningViewState

from cleave.config_schema.render import SPLIT_PATTERNS
from cleave.viz.row_specs.common import bool_choice, on_off_text, options_choice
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

_TRANSITION_UNIT_LABELS: dict[LayoutTransitionUnit, str] = {
    "beats": "beats",
    "bars": "bars",
    "seconds": "time",
}
_FRACTIONS = {0.25: "1/4", 0.5: "1/2"}


def transition_unit_display(unit: LayoutTransitionUnit) -> str:
    return _TRANSITION_UNIT_LABELS[unit]


def transition_display(amount: float, unit: LayoutTransitionUnit) -> str:
    """*amount* of *unit* as the inspector shows it: 1/2 beat, 2 bars, 0.5s."""
    if unit == "seconds":
        return f"{amount:.1f}s"
    if amount <= 0.0:
        return "0 (instant)"
    word = "beat" if unit == "beats" else "bar"
    count = _FRACTIONS.get(amount, f"{amount:g}")
    return f"{count} {word}" if amount <= 1.0 else f"{count} {word}s"


def _format_layout_transition(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    pm = state.layout
    return transition_display(pm.transition, pm.transition_unit)


def _format_layout_transition_unit(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return transition_unit_display(state.layout.transition_unit)

_STEM_SNAP_LABELS = {"bar": "bar", "marker": "song marker", "any": "any time"}


def stem_snap_display(value: str) -> str:
    return _STEM_SNAP_LABELS[value]


def stem_hold_display(bars: int) -> str:
    return f"{bars} bar" if bars == 1 else f"{bars} bars"


def stem_hold_sec_display(seconds: float) -> str:
    return f"{seconds:g}s"


def _auto_visibility_available(state: TuningViewState, _desc: RowDescriptor) -> bool:
    """The timeline decides which layers show while it is on."""
    return not state.timeline.enabled


def _transition_available(state: TuningViewState, _desc: RowDescriptor) -> bool:
    """Split wipes always use it; stack fades only while automatic layer visibility is on."""
    layout = state.layout
    return layout.split or (layout.auto_visibility and not state.timeline.enabled)


def _apply_auto_visibility(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool
) -> None:
    controls.layout.set_auto_visibility(forward)


def _apply_stem_sensitivity(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool
) -> None:
    step = STEM_SENSITIVITY_STEP_LARGE if large else STEM_SENSITIVITY_STEP
    controls.layout.set_stem_sensitivity(
        controls.session.layout.stem_sensitivity + (step if forward else -step)
    )


def _apply_stem_hold(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool
) -> None:
    controls.layout.step_stem_hold_bars(forward=forward)


def _jump_stem_hold(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    layout = controls.session.layout
    index = STEM_HOLD_BARS_CHOICES.index(layout.stem_hold_bars) + delta
    index = max(0, min(len(STEM_HOLD_BARS_CHOICES) - 1, index))
    controls.layout.set_stem_hold_bars(STEM_HOLD_BARS_CHOICES[index])


def _apply_stem_hold_sec(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool
) -> None:
    controls.layout.step_stem_hold_sec(forward=forward)


def _jump_stem_hold_sec(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    layout = controls.session.layout
    index = STEM_HOLD_SEC_CHOICES.index(layout.stem_hold_sec) + delta
    index = max(0, min(len(STEM_HOLD_SEC_CHOICES) - 1, index))
    controls.layout.set_stem_hold_sec(STEM_HOLD_SEC_CHOICES[index])


def _apply_stem_snap(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool
) -> None:
    controls.layout.step_stem_snap(delta=1 if forward else -1)


def _jump_stem_snap(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    controls.layout.step_stem_snap(delta=delta)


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
    return state.layout.mode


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


def _jump_layout_mode(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    controls.layout.step_mode(delta=delta)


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

def _transition_limits(controls: TuningControls, _desc: RowDescriptor) -> Limits:
    return LAYOUT_TRANSITION_MIN, LAYOUT_TRANSITION_MAX


def _transition_steps(
    controls: TuningControls, _desc: RowDescriptor
) -> tuple[float, ...] | None:
    return layout_transition_steps(controls.session.layout.transition_unit)


def _transition_unit(controls: TuningControls, _desc: RowDescriptor) -> str:
    unit = controls.session.layout.transition_unit
    return "s" if unit == "seconds" else unit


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
_TRANSITION_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.layout.transition,
    write=lambda c, _d, v: c.layout.set_transition(v),
    decimals=2,
    limits=_transition_limits,
    allowed=_transition_steps,
    unit_for=_transition_unit,
)
_STEM_SENSITIVITY_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.layout.stem_sensitivity,
    write=lambda c, _d, v: c.layout.set_stem_sensitivity(int(v)),
    minimum=STEM_SENSITIVITY_MIN,
    maximum=STEM_SENSITIVITY_MAX,
    unit="%",
)
_SEED_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.layout.seed,
    write=lambda c, _d, v: c.layout.set_seed(int(v)),
    minimum=0,
    maximum=SPLIT_SEED_MAX,
)


SPECS: dict[RowKind, RowSpec] = {
    RowKind.LAYOUT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Layout",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Layout",
        help_description=(
            "How the layers share the frame. stack lays them on top of one another, each with its own blend mode and opacity. split divides the frame into regions, one per visible layer, so they sit side by side.",
        ),
    ),
    RowKind.LAYOUT_REGIONS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="regions",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Regions",
        help_description=(
            "The regions split divides the frame into: their pattern, how often it repeats, and how soft their edges are. How quickly they reshape when a layer comes or goes is the transition on the Layout page.",
        ),
        parent_group="layout",
    ),
    RowKind.LAYOUT_AUTO_VISIBILITY_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Automatic layer visibility",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Automatic Layer Visibility",
        help_description=(
            "Whether layers come in and go out with their stems while the timeline is off, and how they decide when.",
        ),
        parent_group="layout",
    ),
    RowKind.LAYOUT_LAYER_IN_OUT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Layer in / out",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Layer In / Out",
        help_description=(
            "How long a layer takes to come in or go out: the wipe between regions in split, and in stack the fade of a layer that follows its stem.",
        ),
        parent_group="layout",
    ),
    RowKind.LAYOUT_MODE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="mode",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_layout_mode,
        apply_horizontal=_apply_layout_mode,
        choice=options_choice(LAYOUT_MODES, lambda s, _d: s.layout.mode, jump=_jump_layout_mode),
        help_title="Layout Mode",
        help_entries=(("Left/Right", "stack / split"),),
        help_mode_entries=(
            ("stack", "layers lie on top of one another, each with its own blend mode and opacity."),
            ("split", "each visible layer fills its own region of the frame, set on the Regions page."),
        ),
        help_description=(
            "How the layers share the frame.",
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
            "How many times the pattern repeats across the frame. At 1.0x each layer gets a single region. Plasma starts at 5.0x; a density you have set stays when the pattern changes.",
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
            "Reverses the order in which layers are assigned to regions.",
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
            LAYOUT_TRANSITION_UNITS,
            lambda s, _d: s.layout.transition_unit,
            transition_unit_display,
            jump=_jump_layout_transition_unit,
        ),
        help_title="Transition In",
        help_entries=(("Left/Right", "beats / bars / time"),),
        help_description=(
            "What the transition is counted in. beats and bars follow the song's tempo, so a wipe or fade keeps time with the music; time sets it in seconds. Switching keeps the length as close as it can.",
        ),
        repeatable=True,
        parent_group="layout",
        available=_transition_available,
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
            "How long a layer takes to come in or go out: 1/4, 1/2, 1, 2, 3, or 4 beats; 1/2, 1, 2, or 4 bars; or up to 5.0s in time. 0 is instant.",
            "In split the regions wipe over this length. In stack a layer that follows its stem fades in over it, arriving fully at the change, and fades out over it from the change. Timeline clips in stack use the fades on Timeline > Clip Cuts instead, so this row is dimmed while the timeline is on in stack.",
        ),
        repeatable=True,
        parent_group="layout",
        available=_transition_available,
    ),
    RowKind.LAYOUT_AUTO_VISIBILITY_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda state, _d: on_off_text(state.layout.auto_visibility),
        apply_horizontal=_apply_auto_visibility,
        choice=bool_choice(lambda s, _d: s.layout.auto_visibility),
        help_title="Enabled",
        help_entries=(("Left/Right", "off / on"),),
        help_mode_entries=(
            ("off", "every layer that is on plays the whole song."),
            ("on", "each layer comes in while its stem is playing and goes out while it is quiet, at the moments change on allows. A full-mix layer always plays."),
        ),
        help_description=(
            "Whether layers follow their stems while the timeline is off. With the timeline on, its clips decide, and this row is dimmed.",
            "The changes use the Layer in / out transition below: a wipe in split, a fade in stack. Mute still hides a layer, and solo still shows only one.",
        ),
        repeatable=True,
        parent_group="layout",
        available=_auto_visibility_available,
    ),
    RowKind.LAYOUT_STEM_SENSITIVITY: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="sensitivity",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda state, _d: f"{state.layout.stem_sensitivity}%",
        apply_horizontal=_apply_stem_sensitivity,
        numeric=_STEM_SENSITIVITY_ENTRY,
        help_title="Sensitivity",
        help_entries=(
            ("Left/Right", "+/- 1%"),
            ("PgUp/PgDn", "+/- 10%"),
        ),
        help_description=(
            "How little sound counts as a stem playing. Raise it to bring layers in for quiet parts, such as a soft vocal or a bass that drops back; lower it so only the louder parts count.",
            "Each stem is judged against its own loudest moments, so a quiet stem is not left out because it is quieter than the drums.",
        ),
        repeatable=True,
        parent_group="layout",
        available=_auto_visibility_available,
    ),
    RowKind.LAYOUT_STEM_HOLD_BARS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="hold",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda state, _d: stem_hold_display(state.layout.stem_hold_bars),
        apply_horizontal=_apply_stem_hold,
        choice=options_choice(
            STEM_HOLD_BARS_CHOICES,
            lambda s, _d: s.layout.stem_hold_bars,
            stem_hold_display,
            jump=_jump_stem_hold,
        ),
        help_title="Hold",
        help_entries=(("Left/Right", "shorter / longer"),),
        help_description=(
            "How many bars a stem must play, or stay quiet, before its layer comes in or goes out. Longer holds give fewer, slower changes and ride over short gaps, such as a breath between vocal lines.",
        ),
        repeatable=True,
        parent_group="layout",
        available=_auto_visibility_available,
    ),
    RowKind.LAYOUT_STEM_HOLD_SEC: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="hold",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda state, _d: stem_hold_sec_display(state.layout.stem_hold_sec),
        apply_horizontal=_apply_stem_hold_sec,
        choice=options_choice(
            STEM_HOLD_SEC_CHOICES,
            lambda s, _d: s.layout.stem_hold_sec,
            stem_hold_sec_display,
            jump=_jump_stem_hold_sec,
        ),
        help_title="Hold",
        help_entries=(("Left/Right", "shorter / longer"),),
        help_description=(
            "How many seconds a stem must play, or stay quiet, before its layer comes in or goes out. Longer holds give fewer, slower changes and ride over short gaps, such as a breath between vocal lines.",
            "The hold counts in seconds while layers change at any time, or when the song has no bars to count.",
        ),
        repeatable=True,
        parent_group="layout",
        available=_auto_visibility_available,
    ),
    RowKind.LAYOUT_STEM_SNAP: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="change on",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda state, _d: stem_snap_display(state.layout.stem_snap),
        apply_horizontal=_apply_stem_snap,
        choice=options_choice(
            STEM_SNAPS,
            lambda s, _d: s.layout.stem_snap,
            stem_snap_display,
            jump=_jump_stem_snap,
        ),
        help_title="Change On",
        help_entries=(("Left/Right", "bar / song marker / any time"),),
        help_mode_entries=(
            ("bar", "a layer can come in or go out on any bar, once its stem has held for the hold length in bars."),
            ("song marker", "layers change only at song markers: each layer shows for a whole section when its stem plays for most of it. With no song markers, layers change on the bar."),
            ("any time", "a layer comes in or goes out as soon as its stem has held for the hold length in seconds, without waiting for a bar. Use it when the song has no steady beat, or its bars were not found."),
        ),
        help_description=(
            "Where layers may come in or go out.",
        ),
        repeatable=True,
        parent_group="layout",
        available=_auto_visibility_available,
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
