"""Washout Guards page row specs: highlight rolloff, chroma boost, and the visual limiter.

Each guards against layers piling up past white, or wins back the colour that
guarding takes. The page holds only a notice while there is no visualizer for them
to act on (``TuningSession.guards_act``): the regions of a split screen never pile up.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from cleave.config_schema.render import (
    CHROMA_BOOST_AMOUNT_PCT_MAX,
    CHROMA_BOOST_APPLY_MODE_HELP_ENTRIES,
    CHROMA_BOOST_APPLY_MODES,
    CHROMA_BOOST_VARIANT_HELP_ENTRIES,
    CHROMA_BOOST_VARIANTS,
    HIGHLIGHT_ROLLOFF_APPLY_MODE_HELP_ENTRIES,
    HIGHLIGHT_ROLLOFF_APPLY_MODES,
    HIGHLIGHT_ROLLOFF_CURVE_HELP_ENTRIES,
    HIGHLIGHT_ROLLOFF_CURVES,
    HIGHLIGHT_ROLLOFF_STRENGTH_PCT_MAX,
    HIGHLIGHT_ROLLOFF_THRESHOLD_PCT_MAX,
    VISUAL_LIMITER_RATIO_STEP,
    VISUAL_LIMITER_RELEASE_STEP,
    VISUAL_LIMITER_THRESHOLD_STEP,
)
from cleave.config_schema.render.stack import (
    VISUAL_LIMITER_RATIO_MAX,
    VISUAL_LIMITER_RATIO_MIN,
    VISUAL_LIMITER_RELEASE_MAX,
    VISUAL_LIMITER_RELEASE_MIN,
    VISUAL_LIMITER_THRESHOLD_MAX,
    VISUAL_LIMITER_THRESHOLD_MIN,
)
from cleave.viz.numeric_entry import Limits, NumericEntry
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import FitStrategy, RowPresentStyle, RowSpec
from cleave.viz.row_specs.common import bool_choice, on_off_text, options_choice
from cleave.viz.strip_rows import GUARDS_IDLE_REASON
from cleave.viz.tuning_view_state import TuningViewState

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls


def _format_washout_guards_enabled(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.layout.washout_guards)


def _apply_washout_guards_enabled(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.layout.set_washout_guards(forward)


def _toggle_washout_guards_enabled(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    controls.layout.toggle_washout_guards()


def _pct_entry(field: str, setter: str, maximum: int) -> NumericEntry:
    """A whole percent on a Stack block (``<block>.<field>``)."""
    block, _, name = field.partition(".")
    return NumericEntry(
        read=lambda c, _d: getattr(getattr(c.session.layout, block), name),
        write=lambda c, _d, v: getattr(c.layout, setter)(int(v)),
        minimum=0,
        maximum=maximum,
        unit="%",
    )


def _format_stack_highlight_rolloff_mode(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.layout.highlight_rolloff.mode


def _format_stack_highlight_rolloff_curve(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.layout.highlight_rolloff.curve


def _format_stack_highlight_rolloff_threshold(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.layout.highlight_rolloff.threshold_pct}%"


def _format_stack_highlight_rolloff_ceiling(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.layout.highlight_rolloff.ceiling_pct}%"


def _format_stack_highlight_rolloff_strength(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.layout.highlight_rolloff.strength_pct}%"


def _format_stack_highlight_rolloff_softness(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.layout.highlight_rolloff.softness_pct}%"


def _apply_stack_highlight_rolloff_mode(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.layout.step_highlight_rolloff_mode(forward=forward)


def _apply_stack_highlight_rolloff_curve(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.layout.step_highlight_rolloff_curve(forward=forward)


def _apply_stack_highlight_rolloff_threshold(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    hr = controls.session.layout.highlight_rolloff
    controls.layout.set_highlight_rolloff_threshold_pct(
        hr.threshold_pct + delta
    )


def _apply_stack_highlight_rolloff_ceiling(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    hr = controls.session.layout.highlight_rolloff
    controls.layout.set_highlight_rolloff_ceiling_pct(
        hr.ceiling_pct + delta
    )


def _apply_stack_highlight_rolloff_strength(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    hr = controls.session.layout.highlight_rolloff
    controls.layout.set_highlight_rolloff_strength_pct(
        hr.strength_pct + delta
    )


def _apply_stack_highlight_rolloff_softness(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    hr = controls.session.layout.highlight_rolloff
    controls.layout.set_highlight_rolloff_softness_pct(
        hr.softness_pct + delta
    )


def _format_stack_limiter_enabled(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return "on" if state.layout.limiter.enabled else "off"


def _apply_stack_limiter_enabled(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.layout.set_limiter_enabled(forward)


def _format_stack_limiter_threshold(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{int(round(state.layout.limiter.threshold * 100))}%"


def _apply_stack_limiter_threshold(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    del _large
    lim = controls.session.layout.limiter
    delta = VISUAL_LIMITER_THRESHOLD_STEP if forward else -VISUAL_LIMITER_THRESHOLD_STEP
    controls.layout.set_limiter_threshold(round(lim.threshold + delta, 2))


def _format_stack_limiter_ratio(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.layout.limiter.ratio:.1f}:1"


def _apply_stack_limiter_ratio(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    del _large
    lim = controls.session.layout.limiter
    delta = VISUAL_LIMITER_RATIO_STEP if forward else -VISUAL_LIMITER_RATIO_STEP
    controls.layout.set_limiter_ratio(round(lim.ratio + delta, 1))


def _format_stack_limiter_release(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.layout.limiter.release:.1f}s"


def _apply_stack_limiter_release(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    del _large
    lim = controls.session.layout.limiter
    delta = VISUAL_LIMITER_RELEASE_STEP if forward else -VISUAL_LIMITER_RELEASE_STEP
    controls.layout.set_limiter_release(round(lim.release + delta, 1))


def _format_stack_highlight_rolloff_enabled(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.layout.highlight_rolloff.enabled)


def _apply_stack_highlight_rolloff_enabled(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.layout.set_highlight_rolloff_enabled(forward)


def _toggle_stack_highlight_rolloff_enabled(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    if controls.session.mixer_locked:
        return
    controls.layout.set_highlight_rolloff_enabled(
        not controls.session.layout.highlight_rolloff.enabled
    )


def _format_stack_chroma_boost_enabled(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.layout.chroma_boost.enabled)


def _apply_stack_chroma_boost_enabled(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.layout.set_chroma_boost_enabled(forward)


def _toggle_stack_chroma_boost_enabled(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    if controls.session.mixer_locked:
        return
    controls.layout.set_chroma_boost_enabled(
        not controls.session.layout.chroma_boost.enabled
    )


def _format_stack_chroma_boost_mode(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.layout.chroma_boost.mode


def _format_stack_chroma_boost_variant(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.layout.chroma_boost.variant


def _format_stack_chroma_boost_amount(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.layout.chroma_boost.amount_pct}%"


def _apply_stack_chroma_boost_mode(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.layout.step_chroma_boost_mode(forward=forward)


def _apply_stack_chroma_boost_variant(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.layout.step_chroma_boost_variant(forward=forward)


def _apply_stack_chroma_boost_amount(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    cb = controls.session.layout.chroma_boost
    controls.layout.set_chroma_boost_amount_pct(cb.amount_pct + delta)


def _toggle_stack_limiter_enabled(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    if controls.session.mixer_locked:
        return
    controls.layout.set_limiter_enabled(
        not controls.session.layout.limiter.enabled
    )


def _ceiling_limits(controls: TuningControls, _desc: RowDescriptor) -> Limits:
    return 0, controls.session.layout.highlight_rolloff.threshold_pct


_ROLLOFF_THRESHOLD_ENTRY = _pct_entry(
    "highlight_rolloff.threshold_pct",
    "set_highlight_rolloff_threshold_pct",
    HIGHLIGHT_ROLLOFF_THRESHOLD_PCT_MAX,
)


_ROLLOFF_CEILING_ENTRY = replace(
    _pct_entry(
        "highlight_rolloff.ceiling_pct", "set_highlight_rolloff_ceiling_pct", 100
    ),
    limits=_ceiling_limits,
)


_ROLLOFF_STRENGTH_ENTRY = _pct_entry(
    "highlight_rolloff.strength_pct",
    "set_highlight_rolloff_strength_pct",
    HIGHLIGHT_ROLLOFF_STRENGTH_PCT_MAX,
)


_ROLLOFF_SOFTNESS_ENTRY = _pct_entry(
    "highlight_rolloff.softness_pct", "set_highlight_rolloff_softness_pct", 100
)




_CHROMA_AMOUNT_ENTRY = _pct_entry(
    "chroma_boost.amount_pct",
    "set_chroma_boost_amount_pct",
    CHROMA_BOOST_AMOUNT_PCT_MAX,
)


_LIMITER_THRESHOLD_ENTRY = NumericEntry(
    read=lambda c, _d: round(c.session.layout.limiter.threshold * 100.0),
    write=lambda c, _d, v: c.layout.set_limiter_threshold(round(v / 100.0, 2)),
    minimum=round(VISUAL_LIMITER_THRESHOLD_MIN * 100),
    maximum=round(VISUAL_LIMITER_THRESHOLD_MAX * 100),
    unit="%",
)


_LIMITER_RATIO_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.layout.limiter.ratio,
    write=lambda c, _d, v: c.layout.set_limiter_ratio(v),
    minimum=VISUAL_LIMITER_RATIO_MIN,
    maximum=VISUAL_LIMITER_RATIO_MAX,
    decimals=1,
    unit=":1",
)


_LIMITER_RELEASE_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.layout.limiter.release,
    write=lambda c, _d, v: c.layout.set_limiter_release(v),
    minimum=VISUAL_LIMITER_RELEASE_MIN,
    maximum=VISUAL_LIMITER_RELEASE_MAX,
    decimals=1,
    unit="s",
)


SPECS: dict[RowKind, RowSpec] = {
    RowKind.WASHOUT_GUARDS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="washout guards",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Washout Guards",
        help_description=(
            "Guards for when visualizers lie on top of one another and bright ones pile up toward white: highlight rolloff, chroma boost, and the visual limiter tame what piles up past white.",
            "They work on the layers below the Post-FX line in the navigator, and leave the ones above it at full strength. With split screen on, they work on a visualizer in front of the regions, or one that shows through from behind them. The limiter never dims a region. With nothing else for them to work on, this page has no settings and says why.",
        ),
        help_entries=(("E", "enable/disable"),),
        toggle_enabled=_toggle_washout_guards_enabled,
        parent_group="mixer.washout_guards",
    ),
    RowKind.WASHOUT_GUARDS_NOTICE: RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label=f"{GUARDS_IDLE_REASON}. The guards come back, with their settings as they were, when split screen is off, or when a visualizer below the Post-FX line plays over the split screen or shows through from behind it.",
        present_style=RowPresentStyle.NOTICE,
        parent_group="mixer.washout_guards",
        navigable=False,
    ),
    RowKind.WASHOUT_GUARDS_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_washout_guards_enabled,
        apply_horizontal=_apply_washout_guards_enabled,
        choice=bool_choice(lambda s, _d: s.layout.washout_guards),
        help_title="Washout Guards Enabled",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Switches every guard on this page at once: highlight rolloff, chroma boost, and the visual limiter. Each keeps its own setting, so turning the guards back on restores them as they were.",
        ),
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_HIGHLIGHT_ROLLOFF_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Highlight rolloff",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Highlight Rolloff",
        help_description=(
            "Brings bright highlights down so stacked visualizers do not clip to flat white.",
        ),
        toggle_enabled=_toggle_stack_highlight_rolloff_enabled,
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_HIGHLIGHT_ROLLOFF_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_highlight_rolloff_enabled,
        apply_horizontal=_apply_stack_highlight_rolloff_enabled,
        choice=bool_choice(lambda s, _d: s.layout.highlight_rolloff.enabled),
        help_title="Highlight Rolloff",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Compresses highlights so stacked visualizers, those set to screen or add especially, do not clip to flat white. A highlight comes down in lightness and keeps its hue and colour, so it turns a deeper colour rather than a darker grey; it gives up colour only where the screen cannot show it. A gentle rolloff always runs on the finished picture, and these settings add to it.",
            "Switches the highlight rolloff on or off.",
        ),
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_HIGHLIGHT_ROLLOFF_MODE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="mode",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_highlight_rolloff_mode,
        apply_horizontal=_apply_stack_highlight_rolloff_mode,
        choice=options_choice(HIGHLIGHT_ROLLOFF_APPLY_MODES, lambda s, _d: s.layout.highlight_rolloff.mode),
        help_title="Mode",
        help_entries=(("Left/Right", "choose mode"),),
        help_description=(
            "Where in the chain the rolloff runs.",
        ),
        help_mode_entries=HIGHLIGHT_ROLLOFF_APPLY_MODE_HELP_ENTRIES,
        repeatable=True,
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_HIGHLIGHT_ROLLOFF_CURVE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="curve",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_highlight_rolloff_curve,
        apply_horizontal=_apply_stack_highlight_rolloff_curve,
        choice=options_choice(HIGHLIGHT_ROLLOFF_CURVES, lambda s, _d: s.layout.highlight_rolloff.curve),
        help_title="Curve",
        help_entries=(("Left/Right", "choose curve"),),
        help_description=(
            "The tone curve applied above the threshold.",
        ),
        help_mode_entries=HIGHLIGHT_ROLLOFF_CURVE_HELP_ENTRIES,
        repeatable=True,
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_HIGHLIGHT_ROLLOFF_THRESHOLD: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="threshold",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_highlight_rolloff_threshold,
        apply_horizontal=_apply_stack_highlight_rolloff_threshold,
        numeric=_ROLLOFF_THRESHOLD_ENTRY,
        help_title="Threshold",
        help_description=(
            "The brightness where compression begins. Lower values touch more of the image; higher values affect only the hottest highlights.",
        ),
        repeatable=True,
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_HIGHLIGHT_ROLLOFF_CEILING: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="ceiling",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_highlight_rolloff_ceiling,
        apply_horizontal=_apply_stack_highlight_rolloff_ceiling,
        numeric=_ROLLOFF_CEILING_ENTRY,
        help_title="Ceiling",
        help_description=(
            "The brightness highlights are compressed towards; at 100% strength they land exactly on it. Keep it at or below the threshold.",
        ),
        repeatable=True,
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_HIGHLIGHT_ROLLOFF_STRENGTH: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="strength",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_highlight_rolloff_strength,
        apply_horizontal=_apply_stack_highlight_rolloff_strength,
        numeric=_ROLLOFF_STRENGTH_ENTRY,
        help_title="Strength",
        help_description=(
            "How far highlights are pulled towards the ceiling. 100% reaches it, values above push harder, and lower values keep more of the original brightness.",
        ),
        repeatable=True,
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_HIGHLIGHT_ROLLOFF_SOFTNESS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="softness",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_highlight_rolloff_softness,
        apply_horizontal=_apply_stack_highlight_rolloff_softness,
        numeric=_ROLLOFF_SOFTNESS_ENTRY,
        help_title="Softness",
        help_description=(
            "Width of the knee at the threshold. Higher values ease into compression; lower values give a hard knee.",
        ),
        repeatable=True,
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_CHROMA_BOOST_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Chroma boost",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Chroma Boost",
        help_description=(
            "Wins back the colour that stacking visualizers drains out.",
        ),
        toggle_enabled=_toggle_stack_chroma_boost_enabled,
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_CHROMA_BOOST_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_chroma_boost_enabled,
        apply_horizontal=_apply_stack_chroma_boost_enabled,
        choice=bool_choice(lambda s, _d: s.layout.chroma_boost.enabled),
        help_title="Chroma Boost",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Increases colour intensity, to win back saturation that stacking visualizers drains out.",
            "Switches the chroma boost on or off.",
        ),
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_CHROMA_BOOST_MODE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="mode",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_chroma_boost_mode,
        apply_horizontal=_apply_stack_chroma_boost_mode,
        choice=options_choice(CHROMA_BOOST_APPLY_MODES, lambda s, _d: s.layout.chroma_boost.mode),
        help_title="Mode",
        help_entries=(("Left/Right", "choose mode"),),
        help_description=(
            "Where in the chain the boost runs.",
        ),
        help_mode_entries=CHROMA_BOOST_APPLY_MODE_HELP_ENTRIES,
        repeatable=True,
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_CHROMA_BOOST_VARIANT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="variant",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_chroma_boost_variant,
        apply_horizontal=_apply_stack_chroma_boost_variant,
        choice=options_choice(CHROMA_BOOST_VARIANTS, lambda s, _d: s.layout.chroma_boost.variant),
        help_title="Variant",
        help_entries=(("Left/Right", "choose variant"),),
        help_description=(
            "How the boost treats different colours.",
        ),
        help_mode_entries=CHROMA_BOOST_VARIANT_HELP_ENTRIES,
        repeatable=True,
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_CHROMA_BOOST_AMOUNT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="amount",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_chroma_boost_amount,
        apply_horizontal=_apply_stack_chroma_boost_amount,
        numeric=_CHROMA_AMOUNT_ENTRY,
        help_title="Amount",
        help_description=(
            "Boost intensity. 0% bypasses it.",
        ),
        repeatable=True,
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_LIMITER_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Visual limiter",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Visual Limiter",
        help_description=(
            "Pulls the visualizers down when too much of the frame turns bright and grey.",
        ),
        toggle_enabled=_toggle_stack_limiter_enabled,
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_LIMITER_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_limiter_enabled,
        apply_horizontal=_apply_stack_limiter_enabled,
        choice=bool_choice(lambda s, _d: s.layout.limiter.enabled),
        help_title="Visual Limiter",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Works like an audio compressor for washout: when too much of the frame turns bright and grey, as stacked visualizers drain each other's colour, it pulls the visualizers down. In a generated timeline, background visualizers give way first and the leading visualizer least.",
            "Switches the visual limiter on or off.",
        ),
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_LIMITER_THRESHOLD: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="threshold",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_limiter_threshold,
        apply_horizontal=_apply_stack_limiter_threshold,
        numeric=_LIMITER_THRESHOLD_ENTRY,
        help_title="Visual Limiter Threshold",
        help_entries=(
            ("Left/Right", "decrease / increase"),
        ),
        help_description=(
            "How much of the frame may wash out (turn bright and grey) before the limiter starts dimming visualizers. The Mixer's washout lamp lights when the frame passes it. Lower values guard harder; higher ones let more of the stack's glow through.",
        ),
        repeatable=True,
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_LIMITER_RATIO: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="ratio",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_limiter_ratio,
        apply_horizontal=_apply_stack_limiter_ratio,
        numeric=_LIMITER_RATIO_ENTRY,
        help_title="Visual Limiter Ratio",
        help_entries=(
            ("Left/Right", "decrease / increase"),
        ),
        help_description=(
            "How hard the limiter dims once washout passes the threshold. Higher ratios clamp washed-out passages harder.",
        ),
        repeatable=True,
        parent_group="mixer.washout_guards",
    ),
    RowKind.STACK_LIMITER_RELEASE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="release",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_stack_limiter_release,
        apply_horizontal=_apply_stack_limiter_release,
        numeric=_LIMITER_RELEASE_ENTRY,
        help_title="Visual Limiter Release",
        help_entries=(
            ("Left/Right", "decrease / increase"),
        ),
        help_description=(
            "How long, in seconds, the visualizers take to recover after the limiter lets go.",
        ),
        repeatable=True,
        parent_group="mixer.washout_guards",
    ),
}
