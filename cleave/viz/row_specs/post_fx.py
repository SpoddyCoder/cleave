"""Render post-FX row specs for the live tuning overlay."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from cleave.config_schema.render import (
    BLOOM_BLEND_HELP_ENTRIES,
    BLOOM_BLENDS,
    BLOOM_RADIUS_PCT_MAX,
    BLOOM_RADIUS_PCT_MIN,
    BLOOM_STRENGTH_PCT_MAX,
    BLOOM_THRESHOLD_PCT_MAX,
    COLOUR_HUE_DEG_MAX,
    COLOUR_SATURATION_PCT_MAX,
    COLOUR_SIGNED_PCT_MAX,
    FADE_CURVE_HELP_ENTRIES,
    FADE_CURVES,
    MIRROR_MODE_HELP_ENTRIES,
    MIRROR_MODES,
    MIRROR_ROTATION_DEG_MAX,
    MIRROR_SEGMENTS_MAX,
    MIRROR_SEGMENTS_MIN,
    MIRROR_SPIN_DEG_PER_SEC_MAX,
    MIRROR_ZOOM_PCT_MAX,
    MIRROR_ZOOM_PCT_MIN,
)
from cleave.viz.numeric_entry import Limits, NumericEntry
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import FitStrategy, RowPresentStyle, RowSpec
from cleave.viz.row_specs.common import (
    POST_FX_LINE_HELP,
    bool_choice,
    lock_text,
    on_off_text,
    options_choice,
)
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

_FADE_IN_START_ENTRY = _fade_entry("fade_in", "start")
_FADE_IN_END_ENTRY = _fade_entry("fade_in", "end")
_FADE_OUT_START_ENTRY = _fade_entry("fade_out", "start")
_FADE_OUT_END_ENTRY = _fade_entry("fade_out", "end")



def _format_post_fx_bloom_enabled(state: TuningViewState, _desc: RowDescriptor) -> str:
    return on_off_text(state.post_fx.bloom.enabled)


def _apply_post_fx_bloom_enabled(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.post_fx.set_bloom_enabled(forward)


def _toggle_post_fx_bloom_enabled(controls: TuningControls, _desc: RowDescriptor) -> None:
    if controls.session.post_fx.locked:
        return
    controls.post_fx.set_bloom_enabled(not controls.session.post_fx.bloom.enabled)


def _format_post_fx_bloom_threshold(state: TuningViewState, _desc: RowDescriptor) -> str:
    return f"{state.post_fx.bloom.threshold_pct}%"


def _format_post_fx_bloom_radius(state: TuningViewState, _desc: RowDescriptor) -> str:
    return f"{state.post_fx.bloom.radius_pct:.1f}%"


def _format_post_fx_bloom_strength(state: TuningViewState, _desc: RowDescriptor) -> str:
    return f"{state.post_fx.bloom.strength_pct}%"


def _format_post_fx_bloom_blend(state: TuningViewState, _desc: RowDescriptor) -> str:
    return state.post_fx.bloom.blend


def _whole_step(forward: bool, large: bool) -> int:
    step = 10 if large else 1
    return step if forward else -step


def _apply_post_fx_bloom_threshold(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    bloom = controls.session.post_fx.bloom
    controls.post_fx.set_bloom_threshold_pct(
        bloom.threshold_pct + _whole_step(forward, large)
    )


def _apply_post_fx_bloom_radius(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    step = 1.0 if large else 0.1
    bloom = controls.session.post_fx.bloom
    controls.post_fx.set_bloom_radius_pct(bloom.radius_pct + (step if forward else -step))


def _apply_post_fx_bloom_strength(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    bloom = controls.session.post_fx.bloom
    controls.post_fx.set_bloom_strength_pct(
        bloom.strength_pct + _whole_step(forward, large)
    )


def _apply_post_fx_bloom_blend(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.post_fx.step_bloom_blend(delta=1 if forward else -1)


def _jump_post_fx_bloom_blend(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    controls.post_fx.step_bloom_blend(delta=delta)


_BLOOM_THRESHOLD_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.post_fx.bloom.threshold_pct,
    write=lambda c, _d, v: c.post_fx.set_bloom_threshold_pct(int(v)),
    minimum=0,
    maximum=BLOOM_THRESHOLD_PCT_MAX,
    unit="%",
)
_BLOOM_RADIUS_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.post_fx.bloom.radius_pct,
    write=lambda c, _d, v: c.post_fx.set_bloom_radius_pct(v),
    minimum=BLOOM_RADIUS_PCT_MIN,
    maximum=BLOOM_RADIUS_PCT_MAX,
    decimals=1,
    unit="%",
)
_BLOOM_STRENGTH_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.post_fx.bloom.strength_pct,
    write=lambda c, _d, v: c.post_fx.set_bloom_strength_pct(int(v)),
    minimum=0,
    maximum=BLOOM_STRENGTH_PCT_MAX,
    unit="%",
)


def _format_post_fx_mirror_enabled(state: TuningViewState, _desc: RowDescriptor) -> str:
    return on_off_text(state.post_fx.mirror.enabled)


def _apply_post_fx_mirror_enabled(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.post_fx.set_mirror_enabled(forward)


def _toggle_post_fx_mirror_enabled(controls: TuningControls, _desc: RowDescriptor) -> None:
    if controls.session.post_fx.locked:
        return
    controls.post_fx.set_mirror_enabled(not controls.session.post_fx.mirror.enabled)


def _format_post_fx_mirror_mode(state: TuningViewState, _desc: RowDescriptor) -> str:
    return state.post_fx.mirror.mode


def _apply_post_fx_mirror_mode(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.post_fx.step_mirror_mode(delta=1 if forward else -1)


def _jump_post_fx_mirror_mode(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    controls.post_fx.step_mirror_mode(delta=delta)


def _format_post_fx_mirror_flip(state: TuningViewState, _desc: RowDescriptor) -> str:
    return on_off_text(state.post_fx.mirror.flip)


def _apply_post_fx_mirror_flip(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.post_fx.set_mirror_flip(forward)


def _format_post_fx_mirror_segments(state: TuningViewState, _desc: RowDescriptor) -> str:
    return str(state.post_fx.mirror.segments)


def _format_post_fx_mirror_rotation(state: TuningViewState, _desc: RowDescriptor) -> str:
    return f"{state.post_fx.mirror.rotation_deg}°"


def _format_post_fx_mirror_spin(state: TuningViewState, _desc: RowDescriptor) -> str:
    return f"{state.post_fx.mirror.spin_deg_per_sec:+d}°/s"


def _format_post_fx_mirror_zoom(state: TuningViewState, _desc: RowDescriptor) -> str:
    return f"{state.post_fx.mirror.zoom_pct}%"


def _apply_post_fx_mirror_segments(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    mirror = controls.session.post_fx.mirror
    controls.post_fx.set_mirror_segments(mirror.segments + (1 if forward else -1))


def _apply_post_fx_mirror_rotation(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    step = 15 if large else 1
    mirror = controls.session.post_fx.mirror
    controls.post_fx.set_mirror_rotation_deg(
        mirror.rotation_deg + (step if forward else -step)
    )


def _apply_post_fx_mirror_spin(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    mirror = controls.session.post_fx.mirror
    controls.post_fx.set_mirror_spin_deg_per_sec(
        mirror.spin_deg_per_sec + _whole_step(forward, large)
    )


def _apply_post_fx_mirror_zoom(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    mirror = controls.session.post_fx.mirror
    controls.post_fx.set_mirror_zoom_pct(mirror.zoom_pct + _whole_step(forward, large))


_MIRROR_SEGMENTS_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.post_fx.mirror.segments,
    write=lambda c, _d, v: c.post_fx.set_mirror_segments(int(v)),
    minimum=MIRROR_SEGMENTS_MIN,
    maximum=MIRROR_SEGMENTS_MAX,
)
_MIRROR_ROTATION_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.post_fx.mirror.rotation_deg,
    write=lambda c, _d, v: c.post_fx.set_mirror_rotation_deg(int(v)),
    minimum=0,
    maximum=MIRROR_ROTATION_DEG_MAX,
    unit="°",
)
_MIRROR_SPIN_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.post_fx.mirror.spin_deg_per_sec,
    write=lambda c, _d, v: c.post_fx.set_mirror_spin_deg_per_sec(int(v)),
    minimum=-MIRROR_SPIN_DEG_PER_SEC_MAX,
    maximum=MIRROR_SPIN_DEG_PER_SEC_MAX,
    unit="°/s",
)
_MIRROR_ZOOM_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.post_fx.mirror.zoom_pct,
    write=lambda c, _d, v: c.post_fx.set_mirror_zoom_pct(int(v)),
    minimum=MIRROR_ZOOM_PCT_MIN,
    maximum=MIRROR_ZOOM_PCT_MAX,
    unit="%",
)


def _format_post_fx_colour_enabled(state: TuningViewState, _desc: RowDescriptor) -> str:
    return on_off_text(state.post_fx.colour.enabled)


def _apply_post_fx_colour_enabled(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.post_fx.set_colour_enabled(forward)


def _toggle_post_fx_colour_enabled(controls: TuningControls, _desc: RowDescriptor) -> None:
    if controls.session.post_fx.locked:
        return
    controls.post_fx.set_colour_enabled(not controls.session.post_fx.colour.enabled)


def _format_signed_pct(value: int) -> str:
    return f"{value:+d}%" if value else "0%"


def _colour_signed_row(
    field: str,
    *,
    label: str,
    help_title: str,
    help_description: tuple[str, ...],
    format_value: Callable[[int], str] = _format_signed_pct,
) -> RowSpec:
    """A Colour row that steps one -100..100 setting around 0."""

    def _format(state: TuningViewState, _desc: RowDescriptor) -> str:
        return format_value(getattr(state.post_fx.colour, field))

    def _apply(
        controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
    ) -> None:
        value = getattr(controls.session.post_fx.colour, field)
        controls.post_fx.set_colour_signed_pct(field, value + _whole_step(forward, large))

    entry = NumericEntry(
        read=lambda c, _d: getattr(c.session.post_fx.colour, field),
        write=lambda c, _d, v: c.post_fx.set_colour_signed_pct(field, int(v)),
        minimum=-COLOUR_SIGNED_PCT_MAX,
        maximum=COLOUR_SIGNED_PCT_MAX,
        unit="%",
    )
    return RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label=label,
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format,
        apply_horizontal=_apply,
        numeric=entry,
        help_title=help_title,
        help_description=help_description,
        repeatable=True,
        parent_group="post_fx_colour",
    )


def _format_colour_temperature(value: int) -> str:
    if value > 0:
        return f"warm {value}%"
    if value < 0:
        return f"cool {-value}%"
    return "neutral"


def _format_post_fx_colour_saturation(state: TuningViewState, _desc: RowDescriptor) -> str:
    return f"{state.post_fx.colour.saturation_pct}%"


def _apply_post_fx_colour_saturation(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    colour = controls.session.post_fx.colour
    controls.post_fx.set_colour_saturation_pct(
        colour.saturation_pct + _whole_step(forward, large)
    )


def _format_post_fx_colour_hue(state: TuningViewState, _desc: RowDescriptor) -> str:
    value = state.post_fx.colour.hue_deg
    return f"{value:+d}°" if value else "0°"


def _apply_post_fx_colour_hue(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    step = 15 if large else 1
    colour = controls.session.post_fx.colour
    controls.post_fx.set_colour_hue_deg(colour.hue_deg + (step if forward else -step))


_COLOUR_SATURATION_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.post_fx.colour.saturation_pct,
    write=lambda c, _d, v: c.post_fx.set_colour_saturation_pct(int(v)),
    minimum=0,
    maximum=COLOUR_SATURATION_PCT_MAX,
    unit="%",
)
_COLOUR_HUE_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.post_fx.colour.hue_deg,
    write=lambda c, _d, v: c.post_fx.set_colour_hue_deg(int(v)),
    minimum=-COLOUR_HUE_DEG_MAX,
    maximum=COLOUR_HUE_DEG_MAX,
    unit="°",
)


SPECS: dict[RowKind, RowSpec] = {
    RowKind.POST_FX_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Post-FX",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Post FX",
        help_description=(
            "Finishing effects applied to the combined picture, each with its own switch: the fade in from black and out to black, bloom, a soft glow around bright areas, mirror, which reflects the picture or turns it into a kaleidoscope, and colour, a grade of brightness, contrast, and colour.",
            "They change only the layers below the Post-FX line in the navigator, visualizers and text alike, and skip the ones above it. Drag the line, or a layer across it, to choose which.",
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
            POST_FX_LINE_HELP,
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
        panel_label="Fade in",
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
        panel_label="Fade out",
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
    RowKind.POST_FX_BLOOM_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="bloom",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Bloom",
        help_description=(
            "A soft glow around the bright parts of the picture: waveforms, sparks and highlights spill light into the dark around them.",
            "It runs after the Washout Guards and before the fade.",
            POST_FX_LINE_HELP,
        ),
        help_entries=(("E", "enable/disable"),),
        toggle_enabled=_toggle_post_fx_bloom_enabled,
        parent_group="post_fx",
    ),
    RowKind.POST_FX_BLOOM_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_bloom_enabled,
        apply_horizontal=_apply_post_fx_bloom_enabled,
        choice=bool_choice(lambda s, _d: s.post_fx.bloom.enabled),
        help_title="Bloom Enabled",
        help_description=(
            "Switches the bloom on or off.",
        ),
        parent_group="post_fx_bloom",
    ),
    RowKind.POST_FX_BLOOM_GLOW_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Glow",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Glow",
        help_description=(
            "Which parts of the picture glow, and how far their glow spreads.",
        ),
        parent_group="post_fx_bloom",
    ),
    RowKind.POST_FX_BLOOM_MIX_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Mix",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Mix",
        help_description=(
            "How bright the glow is, and how it is laid back over the picture.",
        ),
        parent_group="post_fx_bloom",
    ),
    RowKind.POST_FX_BLOOM_THRESHOLD: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="threshold",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_bloom_threshold,
        apply_horizontal=_apply_post_fx_bloom_threshold,
        numeric=_BLOOM_THRESHOLD_ENTRY,
        help_title="Threshold",
        help_description=(
            "How bright a part of the picture must be to glow. Lower it to make more of the picture glow; raise it so only the brightest lines and sparks do.",
            "Many presets are bright already: around 60% keeps the glow on the highlights.",
        ),
        repeatable=True,
        parent_group="post_fx_bloom",
    ),
    RowKind.POST_FX_BLOOM_RADIUS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="radius",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_bloom_radius,
        apply_horizontal=_apply_post_fx_bloom_radius,
        numeric=_BLOOM_RADIUS_ENTRY,
        help_title="Radius",
        help_description=(
            "How far the glow spreads, as a share of the picture height, so the preview and the render glow alike. Small values give a tight halo; large values a hazy wash.",
        ),
        repeatable=True,
        parent_group="post_fx_bloom",
    ),
    RowKind.POST_FX_BLOOM_STRENGTH: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="strength",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_bloom_strength,
        apply_horizontal=_apply_post_fx_bloom_strength,
        numeric=_BLOOM_STRENGTH_ENTRY,
        help_title="Strength",
        help_description=(
            "How bright the glow is. 0% shows no glow; above 100% the glow is brighter than the light it comes from.",
        ),
        repeatable=True,
        parent_group="post_fx_bloom",
    ),
    RowKind.POST_FX_BLOOM_BLEND: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="blend",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_bloom_blend,
        apply_horizontal=_apply_post_fx_bloom_blend,
        choice=options_choice(BLOOM_BLENDS, lambda s, _d: s.post_fx.bloom.blend, jump=_jump_post_fx_bloom_blend),
        help_title="Blend",
        help_entries=(("Left/Right", "choose blend"),),
        help_description=(
            "How the glow lays over the picture.",
        ),
        help_mode_entries=BLOOM_BLEND_HELP_ENTRIES,
        repeatable=True,
        parent_group="post_fx_bloom",
    ),
    RowKind.POST_FX_MIRROR_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="mirror",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Mirror",
        help_description=(
            "Reflects the picture into a symmetric pattern: one half mirrored onto the other, all four corners, or a kaleidoscope of wedges around the centre.",
            "It runs after the Washout Guards and before bloom and the fade.",
            POST_FX_LINE_HELP,
        ),
        help_entries=(("E", "enable/disable"),),
        toggle_enabled=_toggle_post_fx_mirror_enabled,
        parent_group="post_fx",
    ),
    RowKind.POST_FX_MIRROR_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_mirror_enabled,
        apply_horizontal=_apply_post_fx_mirror_enabled,
        choice=bool_choice(lambda s, _d: s.post_fx.mirror.enabled),
        help_title="Mirror Enabled",
        help_description=(
            "Switches the mirror on or off.",
        ),
        parent_group="post_fx_mirror",
    ),
    RowKind.POST_FX_MIRROR_PATTERN_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Pattern",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Pattern",
        help_description=(
            "How the picture is reflected. In kaleidoscope, also how many wedges repeat and how close it looks into the centre.",
        ),
        parent_group="post_fx_mirror",
    ),
    RowKind.POST_FX_MIRROR_TURN_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Turn",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Turn",
        help_description=(
            "Which slice of the picture the kaleidoscope repeats, and how fast it keeps turning. Shown in kaleidoscope only.",
        ),
        parent_group="post_fx_mirror",
    ),
    RowKind.POST_FX_MIRROR_MODE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="mode",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_mirror_mode,
        apply_horizontal=_apply_post_fx_mirror_mode,
        choice=options_choice(MIRROR_MODES, lambda s, _d: s.post_fx.mirror.mode, jump=_jump_post_fx_mirror_mode),
        help_title="Mode",
        help_entries=(("Left/Right", "choose mode"),),
        help_description=(
            "How the picture is reflected.",
        ),
        help_mode_entries=MIRROR_MODE_HELP_ENTRIES,
        repeatable=True,
        parent_group="post_fx_mirror",
    ),
    RowKind.POST_FX_MIRROR_FLIP: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="flip",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_mirror_flip,
        apply_horizontal=_apply_post_fx_mirror_flip,
        choice=bool_choice(lambda s, _d: s.post_fx.mirror.flip),
        help_title="Flip",
        help_description=(
            "Keeps the other side of the picture: the right half instead of the left, the bottom instead of the top, or the bottom-right quarter instead of the top-left.",
        ),
        parent_group="post_fx_mirror",
    ),
    RowKind.POST_FX_MIRROR_SEGMENTS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="segments",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_mirror_segments,
        apply_horizontal=_apply_post_fx_mirror_segments,
        numeric=_MIRROR_SEGMENTS_ENTRY,
        help_title="Segments",
        help_description=(
            "How many wedges the kaleidoscope repeats around the centre. Few segments keep more of the preset's shapes; many make a busier, more intricate pattern.",
        ),
        repeatable=True,
        parent_group="post_fx_mirror",
    ),
    RowKind.POST_FX_MIRROR_ROTATION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="rotation",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_mirror_rotation,
        apply_horizontal=_apply_post_fx_mirror_rotation,
        numeric=_MIRROR_ROTATION_ENTRY,
        help_title="Rotation",
        help_description=(
            "Which slice of the picture the kaleidoscope repeats, like turning a kaleidoscope's tube: the pattern changes while its shape stays put.",
        ),
        repeatable=True,
        parent_group="post_fx_mirror",
    ),
    RowKind.POST_FX_MIRROR_SPIN: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="spin",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_mirror_spin,
        apply_horizontal=_apply_post_fx_mirror_spin,
        numeric=_MIRROR_SPIN_ENTRY,
        help_title="Spin",
        help_description=(
            "Keeps turning the kaleidoscope, in degrees a second; below zero it turns the other way. It follows the song's time, so the render matches the preview.",
            "A few degrees a second keeps the pattern moving without fighting the preset's own motion.",
        ),
        repeatable=True,
        parent_group="post_fx_mirror",
    ),
    RowKind.POST_FX_MIRROR_ZOOM: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="zoom",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_mirror_zoom,
        apply_horizontal=_apply_post_fx_mirror_zoom,
        numeric=_MIRROR_ZOOM_ENTRY,
        help_title="Zoom",
        help_description=(
            "How close the kaleidoscope looks into the centre of the picture. Above 100% it repeats the busy middle many presets draw; below, it takes in more of the picture.",
        ),
        repeatable=True,
        parent_group="post_fx_mirror",
    ),
    RowKind.POST_FX_COLOUR_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="colour",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Colour",
        help_description=(
            "Grades the colour of the finished picture: brightness, contrast, saturation, hue, and warmth, plus separate shadows, midtones, and highlights. Every setting starts neutral, so switching it on changes nothing until you move one.",
            "It runs after bloom, so the glow is graded too, and before the fade.",
            POST_FX_LINE_HELP,
        ),
        help_entries=(("E", "enable/disable"),),
        toggle_enabled=_toggle_post_fx_colour_enabled,
        parent_group="post_fx",
    ),
    RowKind.POST_FX_COLOUR_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_colour_enabled,
        apply_horizontal=_apply_post_fx_colour_enabled,
        choice=bool_choice(lambda s, _d: s.post_fx.colour.enabled),
        help_title="Colour Enabled",
        help_description=(
            "Switches the colour grade on or off. Switch it off to compare the picture before and after.",
        ),
        parent_group="post_fx_colour",
    ),
    RowKind.POST_FX_COLOUR_LIGHT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Light",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Light",
        help_description=(
            "How bright the whole picture is, and how far apart its darks and lights sit.",
        ),
        parent_group="post_fx_colour",
    ),
    RowKind.POST_FX_COLOUR_COLOUR_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Colour",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Colour",
        help_description=(
            "How strong the colours are, where they sit on the colour wheel, and how warm or cool the picture looks.",
        ),
        parent_group="post_fx_colour",
    ),
    RowKind.POST_FX_COLOUR_TONES_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Tones",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Tones",
        help_description=(
            "The dark, middle, and bright parts of the picture, each adjusted on its own (lift, gamma, and gain).",
            "Most presets are bright shapes on black, so a little goes a long way here.",
        ),
        parent_group="post_fx_colour",
    ),
    RowKind.POST_FX_COLOUR_BRIGHTNESS: _colour_signed_row(
        "brightness_pct",
        label="brightness",
        help_title="Brightness",
        help_description=(
            "Makes the whole picture brighter or darker, up to twice as bright at +100% or half as bright at -100%. Black stays black, so a dark preset brightens without turning grey.",
        ),
    ),
    RowKind.POST_FX_COLOUR_CONTRAST: _colour_signed_row(
        "contrast_pct",
        label="contrast",
        help_title="Contrast",
        help_description=(
            "Pushes darks darker and lights lighter, or below zero draws them together for a softer, flatter look.",
            "Many presets are mostly dark: a little contrast makes their shapes pop, but a lot crushes the dim parts to black.",
        ),
    ),
    RowKind.POST_FX_COLOUR_SATURATION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="saturation",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_colour_saturation,
        apply_horizontal=_apply_post_fx_colour_saturation,
        numeric=_COLOUR_SATURATION_ENTRY,
        help_title="Saturation",
        help_description=(
            "How strong the colours are. 100% leaves them as they are, 0% turns the picture black and white, and up to 200% makes them more vivid.",
            "Presets are often vivid already: below 100% calms a garish preset, and above it can make bright colours band or clip.",
        ),
        repeatable=True,
        parent_group="post_fx_colour",
    ),
    RowKind.POST_FX_COLOUR_HUE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="hue",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_post_fx_colour_hue,
        apply_horizontal=_apply_post_fx_colour_hue,
        numeric=_COLOUR_HUE_ENTRY,
        help_title="Hue",
        help_description=(
            "Shifts every colour round the colour wheel, so reds can become greens or blues while greys stay grey. Use it to bring presets with different colours into one palette for the song.",
        ),
        repeatable=True,
        parent_group="post_fx_colour",
    ),
    RowKind.POST_FX_COLOUR_TEMPERATURE: _colour_signed_row(
        "temperature_pct",
        label="temperature",
        help_title="Temperature",
        help_description=(
            "Tints the picture warmer (toward orange) or cooler (toward blue).",
        ),
        format_value=_format_colour_temperature,
    ),
    RowKind.POST_FX_COLOUR_SHADOWS: _colour_signed_row(
        "shadows_pct",
        label="shadows",
        help_title="Shadows",
        help_description=(
            "Raises or lowers the darkest parts of the picture (lift). Above zero the blacks turn grey, for a faded, filmic look; below zero it deepens dim areas toward black.",
        ),
    ),
    RowKind.POST_FX_COLOUR_MIDTONES: _colour_signed_row(
        "midtones_pct",
        label="midtones",
        help_title="Midtones",
        help_description=(
            "Brightens or darkens the middle tones while leaving black and the brightest parts nearly where they are (gamma). Above zero it brings out detail in a dim preset; below zero it gives a moodier look.",
        ),
    ),
    RowKind.POST_FX_COLOUR_HIGHLIGHTS: _colour_signed_row(
        "highlights_pct",
        label="highlights",
        help_title="Highlights",
        help_description=(
            "Brightens or dims the bright parts of the picture (gain), with black left as it is. Lower it to tame a preset that burns to white.",
        ),
    ),
}
