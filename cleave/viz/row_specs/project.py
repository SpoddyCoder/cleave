"""Project > Settings row specs: resolution, render, and default audio gain."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cleave.config_schema.project_render import (
    HDR_PEAK_NITS_MAX,
    HDR_PEAK_NITS_MIN,
    HDR_PEAK_NITS_STEP,
    HDR_PEAK_NITS_STEP_LARGE,
    PROJECT_RENDER_FORMAT_HELP,
    PROJECT_RENDER_FORMAT_LABELS,
    PROJECT_RENDER_QUALITIES,
    PROJECT_RENDER_QUALITY_HELP_ENTRIES,
    RENDER_FPS_MAX,
    RENDER_FPS_MIN,
    RENDER_FPS_STEP,
    RENDER_FPS_STEP_LARGE,
    SDR_WHITE_NITS_MAX,
    SDR_WHITE_NITS_MIN,
    SDR_WHITE_NITS_STEP,
    SDR_WHITE_NITS_STEP_LARGE,
)
from cleave.config_schema.project_resolution import (
    RESOLUTION_STEP,
    RESOLUTION_STEP_LARGE,
)
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.config_schema.editor import AUDIO_GAIN_MAX, AUDIO_GAIN_MIN
from cleave.config_schema.project_resolution import (
    RESOLUTION_HEIGHT_MIN,
    RESOLUTION_WIDTH_MIN,
)
from cleave.render_formats import offered_render_formats
from cleave.viz.numeric_entry import NumericEntry
from cleave.viz.row_spec import FitStrategy, RowPresentStyle, RowSpec
from cleave.viz.row_specs.common import options_choice
from cleave.viz.tuning_view_state import TuningViewState

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls


def _format_project_resolution_width(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return str(state.project.width)


def _format_project_resolution_height(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return str(state.project.height)


def _format_project_render_fps(state: TuningViewState, _desc: RowDescriptor) -> str:
    return str(state.project.fps)


def _format_project_render_quality(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.project.quality


def _format_project_render_format(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return PROJECT_RENDER_FORMAT_LABELS[state.project.format]


def _format_project_render_hdr_peak_nits(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.project.hdr_peak_nits} nits"


def _format_project_render_sdr_white_nits(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.project.sdr_white_nits} nits"


def _run_render(controls: TuningControls, _desc: RowDescriptor) -> None:
    from cleave.viz.commands import command_by_id  # commands imports row specs

    command_by_id("project.render").run(controls)


def _format_project_full_mix_audio_gain(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.project.full_mix_audio_gain:.2f}"


def _format_project_stem_audio_gain(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.project.stem_audio_gain:.2f}"


def _apply_project_resolution_width(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    controls.project.adjust_width(forward=forward, large=large)


def _apply_project_resolution_height(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    controls.project.adjust_height(forward=forward, large=large)


def _apply_project_render_fps(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    controls.project.adjust_fps(forward=forward, large=large)


def _apply_project_render_quality(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.project.step_quality(forward=forward)


def _apply_project_render_format(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.project.step_format(forward=forward)


def _apply_project_render_hdr_peak_nits(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    controls.project.adjust_hdr_peak_nits(forward=forward, large=large)


def _apply_project_render_sdr_white_nits(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    controls.project.adjust_sdr_white_nits(forward=forward, large=large)


def _apply_project_full_mix_audio_gain(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    controls.project.adjust_full_mix_audio_gain(forward=forward, large=large)


def _apply_project_stem_audio_gain(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    controls.project.adjust_stem_audio_gain(forward=forward, large=large)


_FULL_MIX_AUDIO_GAIN_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.project.full_mix_audio_gain,
    write=lambda c, _d, v: c.project.set_full_mix_audio_gain(v),
    minimum=AUDIO_GAIN_MIN,
    maximum=AUDIO_GAIN_MAX,
    decimals=2,
)
_STEM_AUDIO_GAIN_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.project.stem_audio_gain,
    write=lambda c, _d, v: c.project.set_stem_audio_gain(v),
    minimum=AUDIO_GAIN_MIN,
    maximum=AUDIO_GAIN_MAX,
    decimals=2,
)
_RESOLUTION_WIDTH_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.project.resolution.width,
    write=lambda c, _d, v: c.project.set_width(v),
    minimum=RESOLUTION_WIDTH_MIN,
    unit="px",
)
_RESOLUTION_HEIGHT_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.project.resolution.height,
    write=lambda c, _d, v: c.project.set_height(v),
    minimum=RESOLUTION_HEIGHT_MIN,
    unit="px",
)

_RENDER_FPS_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.project.render.fps,
    write=lambda c, _d, v: c.project.set_fps(v),
    minimum=RENDER_FPS_MIN,
    maximum=RENDER_FPS_MAX,
)

_HDR_PEAK_NITS_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.project.render.hdr_peak_nits,
    write=lambda c, _d, v: c.project.set_hdr_peak_nits(v),
    minimum=HDR_PEAK_NITS_MIN,
    maximum=HDR_PEAK_NITS_MAX,
    unit="nits",
)

_SDR_WHITE_NITS_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.project.render.sdr_white_nits,
    write=lambda c, _d, v: c.project.set_sdr_white_nits(v),
    minimum=SDR_WHITE_NITS_MIN,
    maximum=SDR_WHITE_NITS_MAX,
    unit="nits",
)

RENDER_FORMAT_HELP_DESCRIPTION = (
    "The kind of video file the render writes. Only the formats this machine can render are listed; the 10-bit ones need high precision rendering (Settings > General).",
)

RENDER_FORMAT_HELP_ENTRIES = tuple(
    (PROJECT_RENDER_FORMAT_LABELS[render_format], text)
    for render_format, text in PROJECT_RENDER_FORMAT_HELP.items()
)

RENDER_HDR_PEAK_NITS_HELP = (
    "How bright the brightest highlights get in an HDR render, in nits. Match it to the screens the video is for; 1000 suits most HDR TVs and monitors.",
)

RENDER_SDR_WHITE_NITS_HELP = (
    "How bright normal white, and text layers, look in an HDR render, in nits. 203 is the usual level; raise it if the HDR video looks dimmer than the SDR one.",
)


SPECS: dict[RowKind, RowSpec] = {
    RowKind.PROJECT_SETTINGS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Settings",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Settings",
        help_description=(
            "Settings saved with this project: the output resolution, the render's frame rate, quality, and format, and the audio gain each visualizer starts with.",
        ),
        is_pinned=True,
        parent_group="project",
    ),
    RowKind.PROJECT_RESOLUTION_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Resolution",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Resolution",
        help_description=(
            "The output video's frame size. Renders use it exactly; the live preview matches its aspect ratio.",
        ),
        is_pinned=True,
        parent_group="project_settings",
    ),
    RowKind.PROJECT_RESOLUTION_WIDTH: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="width",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_project_resolution_width,
        apply_horizontal=_apply_project_resolution_width,
        numeric=_RESOLUTION_WIDTH_ENTRY,
        help_title="Resolution Width",
        help_entries=(
            ("Left/Right", f"adjust width ({RESOLUTION_STEP} px)"),
            ("PgUp/PgDn", f"large step ({RESOLUTION_STEP_LARGE} px)"),
        ),
        help_description=(
            "Output width, in pixels.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="project_resolution",
    ),
    RowKind.PROJECT_RESOLUTION_HEIGHT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="height",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_project_resolution_height,
        apply_horizontal=_apply_project_resolution_height,
        numeric=_RESOLUTION_HEIGHT_ENTRY,
        help_title="Resolution Height",
        help_entries=(
            ("Left/Right", f"adjust height ({RESOLUTION_STEP} px)"),
            ("PgUp/PgDn", f"large step ({RESOLUTION_STEP_LARGE} px)"),
        ),
        help_description=(
            "Output height, in pixels.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="project_resolution",
    ),
    RowKind.PROJECT_RENDER_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Render",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Render",
        help_description=(
            "How Project > Render… makes the video. The Render dialog starts from these, and can change them for one render without changing them here.",
        ),
        is_pinned=True,
        parent_group="project_settings",
    ),
    RowKind.PROJECT_RENDER_FPS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="fps",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_project_render_fps,
        apply_horizontal=_apply_project_render_fps,
        numeric=_RENDER_FPS_ENTRY,
        help_title="Render FPS",
        help_entries=(
            ("Left/Right", f"adjust fps ({RENDER_FPS_STEP})"),
            ("PgUp/PgDn", f"large step ({RENDER_FPS_STEP_LARGE})"),
        ),
        help_description=("Frames per second of the rendered video.",),
        is_pinned=True,
        repeatable=True,
        parent_group="project_render",
    ),
    RowKind.PROJECT_RENDER_QUALITY: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="quality",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_project_render_quality,
        apply_horizontal=_apply_project_render_quality,
        choice=options_choice(
            PROJECT_RENDER_QUALITIES, lambda s, _d: s.project.quality
        ),
        help_title="Render Quality",
        help_entries=(("Left/Right", "choose mode"),),
        help_description=("Trades render speed against output quality.",),
        help_mode_entries=PROJECT_RENDER_QUALITY_HELP_ENTRIES,
        is_pinned=True,
        repeatable=True,
        parent_group="project_render",
    ),
    RowKind.PROJECT_RENDER_FORMAT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="format",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_project_render_format,
        apply_horizontal=_apply_project_render_format,
        choice=options_choice(
            offered_render_formats,
            lambda s, _d: s.project.format,
            lambda render_format: PROJECT_RENDER_FORMAT_LABELS[render_format],
            combo=True,
        ),
        help_title="Render Format",
        help_entries=(("Left/Right", "choose format"),),
        help_description=RENDER_FORMAT_HELP_DESCRIPTION,
        help_mode_entries=RENDER_FORMAT_HELP_ENTRIES,
        is_pinned=True,
        repeatable=True,
        parent_group="project_render",
    ),
    RowKind.PROJECT_RENDER_HDR_PEAK_NITS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="peak brightness",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_project_render_hdr_peak_nits,
        apply_horizontal=_apply_project_render_hdr_peak_nits,
        numeric=_HDR_PEAK_NITS_ENTRY,
        help_title="Peak Brightness",
        help_entries=(
            ("Left/Right", f"adjust ({HDR_PEAK_NITS_STEP} nits)"),
            ("PgUp/PgDn", f"large step ({HDR_PEAK_NITS_STEP_LARGE} nits)"),
        ),
        help_description=RENDER_HDR_PEAK_NITS_HELP,
        is_pinned=True,
        repeatable=True,
        parent_group="project_render",
    ),
    RowKind.PROJECT_RENDER_SDR_WHITE_NITS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="SDR white",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_project_render_sdr_white_nits,
        apply_horizontal=_apply_project_render_sdr_white_nits,
        numeric=_SDR_WHITE_NITS_ENTRY,
        help_title="SDR White",
        help_entries=(
            ("Left/Right", f"adjust ({SDR_WHITE_NITS_STEP} nit)"),
            ("PgUp/PgDn", f"large step ({SDR_WHITE_NITS_STEP_LARGE} nits)"),
        ),
        help_description=RENDER_SDR_WHITE_NITS_HELP,
        is_pinned=True,
        repeatable=True,
        parent_group="project_render",
    ),
    RowKind.PROJECT_RENDER_RUN: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Render",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_run_render,
        fit_strategy=FitStrategy.NONE,
        help_title="Render",
        help_entries=(("Enter", "choose what to render"),),
        help_description=(
            "Opens the Render dialog, the same as Project > Render… or Ctrl+R. It starts from the settings above.",
        ),
        is_pinned=True,
        parent_group="project_render",
    ),
    RowKind.PROJECT_AUDIO_GAIN_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Default audio gain",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Default Audio Gain",
        help_description=(
            "The audio gain a visualizer starts with, by what drives it: the full mix, or a separated stem. A visualizer can set its own on its own page, under its driving stem.",
            "Changing a default here also changes every visualizer still on the old default. Moving a visualizer between the full mix and a stem moves it to the other default, unless you set its gain yourself.",
        ),
        is_pinned=True,
        parent_group="project_settings",
    ),
    RowKind.PROJECT_AUDIO_GAIN_FULL_MIX: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="full mix",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_project_full_mix_audio_gain,
        apply_horizontal=_apply_project_full_mix_audio_gain,
        numeric=_FULL_MIX_AUDIO_GAIN_ENTRY,
        help_title="Full Mix Audio Gain",
        help_entries=(
            ("Left/Right", "adjust (0.1)"),
            ("PgUp/PgDn", "large step (0.5)"),
        ),
        help_description=(
            "The default audio gain for visualizers driven by the full mix. 1.0 leaves the audio as it is.",
            "Pushing gain above 1.0 can help improve preset reactivity for some audio and preset combinations, such as a quiet stem driving a preset that barely moves. Above 1.0 the preset's waveforms and shapes can grow past what it was designed for, so judge it by eye. The sound you hear is never changed.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="project_audio_gain",
    ),
    RowKind.PROJECT_AUDIO_GAIN_STEMS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="stems",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_project_stem_audio_gain,
        apply_horizontal=_apply_project_stem_audio_gain,
        numeric=_STEM_AUDIO_GAIN_ENTRY,
        help_title="Stems Audio Gain",
        help_entries=(
            ("Left/Right", "adjust (0.1)"),
            ("PgUp/PgDn", "large step (0.5)"),
        ),
        help_description=(
            "The default audio gain for visualizers driven by a separated stem, such as drums or vocals. A stem is quieter than the full mix, so this starts at 1.5.",
            "Pushing gain above 1.0 can help improve preset reactivity for some audio and preset combinations, such as a quiet stem driving a preset that barely moves. Above 1.0 the preset's waveforms and shapes can grow past what it was designed for, so judge it by eye. The sound you hear is never changed.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="project_audio_gain",
    ),
}
