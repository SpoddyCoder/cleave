"""Render post-FX row specs for the live tuning overlay."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cleave.config_schema.render import (
    CHROMA_BOOST_APPLY_MODE_HELP_ENTRIES,
    CHROMA_BOOST_APPLY_MODES,
    CHROMA_BOOST_VARIANT_HELP_ENTRIES,
    CHROMA_BOOST_VARIANTS,
    FADE_CURVE_HELP_ENTRIES,
    FADE_CURVES,
)
from cleave.config_schema.render.post_fx import CHROMA_BOOST_AMOUNT_PCT_MAX
from cleave.viz.numeric_entry import Limits, NumericEntry
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import FitStrategy, RowPresentStyle, RowSpec
from cleave.viz.row_specs.common import bool_choice, lock_text, on_off_text, options_choice
from cleave.viz.tuning_view_state import TuningViewState

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls

def _format_fade_seconds(value: float) -> str:
    return f"{value:.1f}s"

def _format_post_fx_fade_in_start(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return _format_fade_seconds(state.post_fx.fade.fade_in.start)

def _format_post_fx_fade_in_end(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return _format_fade_seconds(state.post_fx.fade.fade_in.end)

def _format_post_fx_fade_in_type(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.post_fx.fade.fade_in.type

def _format_post_fx_fade_out_start(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return _format_fade_seconds(state.post_fx.fade.fade_out.start)

def _format_post_fx_fade_out_end(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return _format_fade_seconds(state.post_fx.fade.fade_out.end)

def _format_post_fx_fade_out_type(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.post_fx.fade.fade_out.type

def _format_post_fx_chroma_boost_mode(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.post_fx.chroma_boost.mode

def _format_post_fx_chroma_boost_variant(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.post_fx.chroma_boost.variant

def _format_post_fx_chroma_boost_amount(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.post_fx.chroma_boost.amount_pct}%"

def _fade_step(forward: bool, large: bool) -> float:
    step = 10.0 if large else 1.0
    return step if forward else -step

def _apply_post_fx_fade_in_start(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    fin = controls.session.post_fx.fade.fade_in
    controls.post_fx.set_fade_start(
        "fade_in", fin.start + _fade_step(forward, large)
    )

def _apply_post_fx_fade_in_end(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    fin = controls.session.post_fx.fade.fade_in
    controls.post_fx.set_fade_end(
        "fade_in", fin.end + _fade_step(forward, large)
    )

def _apply_post_fx_fade_in_type(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.post_fx.step_fade_type("fade_in", delta=1 if forward else -1)

def _apply_post_fx_fade_out_start(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    fout = controls.session.post_fx.fade.fade_out
    controls.post_fx.set_fade_start(
        "fade_out", fout.start + _fade_step(forward, large)
    )

def _apply_post_fx_fade_out_end(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    fout = controls.session.post_fx.fade.fade_out
    controls.post_fx.set_fade_end(
        "fade_out", fout.end + _fade_step(forward, large)
    )

def _apply_post_fx_fade_out_type(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.post_fx.step_fade_type("fade_out", delta=1 if forward else -1)

def _apply_post_fx_chroma_boost_mode(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.post_fx.step_chroma_boost_mode(forward=forward)

def _apply_post_fx_chroma_boost_variant(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.post_fx.step_chroma_boost_variant(forward=forward)

def _apply_post_fx_chroma_boost_amount(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    cb = controls.session.post_fx.chroma_boost
    controls.post_fx.set_chroma_boost_amount_pct(cb.amount_pct + delta)

def _format_post_fx_fade_enabled(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.post_fx.fade.enabled)

def _apply_post_fx_fade_enabled(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.post_fx.set_fade_enabled(forward)

def _toggle_post_fx_fade_enabled(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    if controls.session.post_fx.locked:
        return
    controls.post_fx.set_fade_enabled(not controls.session.post_fx.fade.enabled)

def _format_post_fx_chroma_boost_enabled(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.post_fx.chroma_boost.enabled)

def _apply_post_fx_chroma_boost_enabled(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.post_fx.set_chroma_boost_enabled(forward)

def _toggle_post_fx_chroma_boost_enabled(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    if controls.session.post_fx.locked:
        return
    controls.post_fx.set_chroma_boost_enabled(
        not controls.session.post_fx.chroma_boost.enabled
    )

def _format_post_fx_locked(state: TuningViewState, _desc: RowDescriptor) -> str:
    return lock_text(state.post_fx.locked)

def _apply_post_fx_locked(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    if controls.session.post_fx.locked != forward:
        controls.toggle_post_fx_locked()

def _jump_post_fx_fade_in_type(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    controls.post_fx.step_fade_type("fade_in", delta=delta)

def _jump_post_fx_fade_out_type(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    controls.post_fx.step_fade_type("fade_out", delta=delta)

def _fade_entry(side: str, edge: str) -> NumericEntry:
    """A fade window's start or end, in seconds. Fade in ends after it starts;
    fade out, counted back from the song end, starts before it ends."""

    def window(controls: TuningControls):
        return getattr(controls.session.post_fx.fade, side)

    def limits(controls: TuningControls, _desc: RowDescriptor) -> Limits:
        win = window(controls)
        if side == "fade_in" and edge == "end":
            return win.start, None
        if side == "fade_out" and edge == "start":
            return win.end, None
        return 0.0, None

    return NumericEntry(
        read=lambda c, _d: getattr(window(c), edge),
        write=lambda c, _d, v: getattr(c.post_fx, f"set_fade_{edge}")(side, v),
        decimals=1,
        unit="s",
        limits=limits,
    )

def _pct_entry(field: str, setter: str, maximum: int) -> NumericEntry:
    """A whole percent on a post-FX effect (``<effect>.<field>``)."""
    effect, _, name = field.partition(".")
    return NumericEntry(
        read=lambda c, _d: getattr(getattr(c.session.post_fx, effect), name),
        write=lambda c, _d, v: getattr(c.post_fx, setter)(int(v)),
        minimum=0,
        maximum=maximum,
        unit="%",
    )

_FADE_IN_START_ENTRY = _fade_entry("fade_in", "start")
_FADE_IN_END_ENTRY = _fade_entry("fade_in", "end")
_FADE_OUT_START_ENTRY = _fade_entry("fade_out", "start")
_FADE_OUT_END_ENTRY = _fade_entry("fade_out", "end")
_CHROMA_AMOUNT_ENTRY = _pct_entry(
    "chroma_boost.amount_pct",
    "set_chroma_boost_amount_pct",
    CHROMA_BOOST_AMOUNT_PCT_MAX,
)
# The limiter keeps its threshold as 0-1 and shows it as a percent.


SPECS: dict[RowKind, RowSpec] = {
    RowKind.POST_FX_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Post-FX",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Post FX",
        help_description=(
            "Finishing effects applied to the combined picture, each with its own switch: fades, highlight control, colour, and a limiter for busy passages.",
        ),
    ),
    RowKind.POST_FX_LOCKED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="lock",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_locked,
        apply_horizontal=_apply_post_fx_locked,
        choice=bool_choice(lambda s, _d: s.post_fx.locked, lock_text),
        help_title="Post FX Lock",
        help_description=(
            "Protects the Post FX settings from accidental edits.",
        ),
        blocked_by_section_lock=False,
    ),
    RowKind.POST_FX_FADE_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="fade",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Fade",
        help_description=(
            "Fades the picture up from black at the start of the song and down to black at the end.",
        ),
        help_entries=(("E", "enable/disable"),),
        toggle_enabled=_toggle_post_fx_fade_enabled,
        parent_group="post_fx",
    ),
    RowKind.POST_FX_FADE_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_fade_enabled,
        apply_horizontal=_apply_post_fx_fade_enabled,
        choice=bool_choice(lambda s, _d: s.post_fx.fade.enabled),
        help_title="Fade Enabled",
        help_description=(
            "Switches both the fade-in and the fade-out.",
        ),
        parent_group="post_fx_fade",
    ),
    RowKind.POST_FX_FADE_IN_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="fade in",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Fade In",
        help_description=(
            "The fade-in runs from Start to End, both measured in seconds from the start of the song.",
        ),
        parent_group="post_fx_fade",
    ),
    RowKind.POST_FX_FADE_IN_START: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="start",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_fade_in_start,
        apply_horizontal=_apply_post_fx_fade_in_start,
        numeric=_FADE_IN_START_ENTRY,
        help_title="Start",
        help_description=(
            "When the fade-in begins, in seconds from the start of the song.",
        ),
        repeatable=True,
        parent_group="post_fx_fade_in",
    ),
    RowKind.POST_FX_FADE_IN_END: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="end",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_fade_in_end,
        apply_horizontal=_apply_post_fx_fade_in_end,
        numeric=_FADE_IN_END_ENTRY,
        help_title="End",
        help_description=(
            "When the picture reaches full brightness, in seconds from the start of the song. It cannot come before Start.",
        ),
        repeatable=True,
        parent_group="post_fx_fade_in",
    ),
    RowKind.POST_FX_FADE_IN_TYPE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="type",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_fade_in_type,
        apply_horizontal=_apply_post_fx_fade_in_type,
        choice=options_choice(FADE_CURVES, lambda s, _d: s.post_fx.fade.fade_in.type, jump=_jump_post_fx_fade_in_type),
        help_title="Type",
        help_entries=(("Left/Right", "choose type"),),
        help_description=(
            "The fade curve.",
        ),
        help_mode_entries=FADE_CURVE_HELP_ENTRIES,
        repeatable=True,
        parent_group="post_fx_fade_in",
    ),
    RowKind.POST_FX_FADE_OUT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="fade out",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Fade Out",
        help_description=(
            "The fade-out runs from Start to End, both measured in seconds back from the end of the song, so Start is the larger number.",
        ),
        parent_group="post_fx_fade",
    ),
    RowKind.POST_FX_FADE_OUT_START: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="start",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_fade_out_start,
        apply_horizontal=_apply_post_fx_fade_out_start,
        numeric=_FADE_OUT_START_ENTRY,
        help_title="Start",
        help_description=(
            "When the fade-out begins, in seconds before the song ends. It is always larger than End.",
        ),
        repeatable=True,
        parent_group="post_fx_fade_out",
    ),
    RowKind.POST_FX_FADE_OUT_END: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="end",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_fade_out_end,
        apply_horizontal=_apply_post_fx_fade_out_end,
        numeric=_FADE_OUT_END_ENTRY,
        help_title="End",
        help_description=(
            "When the picture reaches black, in seconds before the song ends.",
        ),
        repeatable=True,
        parent_group="post_fx_fade_out",
    ),
    RowKind.POST_FX_FADE_OUT_TYPE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="type",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_fade_out_type,
        apply_horizontal=_apply_post_fx_fade_out_type,
        choice=options_choice(FADE_CURVES, lambda s, _d: s.post_fx.fade.fade_out.type, jump=_jump_post_fx_fade_out_type),
        help_title="Type",
        help_entries=(("Left/Right", "choose type"),),
        help_description=(
            "The fade curve.",
        ),
        help_mode_entries=FADE_CURVE_HELP_ENTRIES,
        repeatable=True,
        parent_group="post_fx_fade_out",
    ),
    RowKind.POST_FX_CHROMA_BOOST_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="chroma boost",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Chroma Boost",
        help_description=(
            "Increases colour intensity. Useful after Highlight Rolloff to win back saturation the compression took out.",
        ),
        help_entries=(("E", "enable/disable"),),
        toggle_enabled=_toggle_post_fx_chroma_boost_enabled,
        parent_group="post_fx",
    ),
    RowKind.POST_FX_CHROMA_BOOST_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_chroma_boost_enabled,
        apply_horizontal=_apply_post_fx_chroma_boost_enabled,
        choice=bool_choice(lambda s, _d: s.post_fx.chroma_boost.enabled),
        help_title="Chroma Boost Enabled",
        help_description=(
            "Switches the chroma boost on or off.",
        ),
        parent_group="post_fx_chroma_boost",
    ),
    RowKind.POST_FX_CHROMA_BOOST_MODE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="mode",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_chroma_boost_mode,
        apply_horizontal=_apply_post_fx_chroma_boost_mode,
        choice=options_choice(CHROMA_BOOST_APPLY_MODES, lambda s, _d: s.post_fx.chroma_boost.mode),
        help_title="Mode",
        help_entries=(("Left/Right", "choose mode"),),
        help_description=(
            "Where in the chain the boost runs.",
        ),
        help_mode_entries=CHROMA_BOOST_APPLY_MODE_HELP_ENTRIES,
        repeatable=True,
        parent_group="post_fx_chroma_boost",
    ),
    RowKind.POST_FX_CHROMA_BOOST_VARIANT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="variant",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_chroma_boost_variant,
        apply_horizontal=_apply_post_fx_chroma_boost_variant,
        choice=options_choice(CHROMA_BOOST_VARIANTS, lambda s, _d: s.post_fx.chroma_boost.variant),
        help_title="Variant",
        help_entries=(("Left/Right", "choose variant"),),
        help_description=(
            "How the boost treats different colours.",
        ),
        help_mode_entries=CHROMA_BOOST_VARIANT_HELP_ENTRIES,
        repeatable=True,
        parent_group="post_fx_chroma_boost",
    ),
    RowKind.POST_FX_CHROMA_BOOST_AMOUNT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="amount",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_chroma_boost_amount,
        apply_horizontal=_apply_post_fx_chroma_boost_amount,
        numeric=_CHROMA_AMOUNT_ENTRY,
        help_title="Amount",
        help_description=(
            "Boost intensity. 0% bypasses it.",
        ),
        repeatable=True,
        parent_group="post_fx_chroma_boost",
    ),
}
