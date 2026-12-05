"""Project header, projectM, compositor, and resolution row specs."""

from __future__ import annotations

from typing import TYPE_CHECKING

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
from cleave.viz.numeric_entry import NumericEntry
from cleave.viz.row_spec import FitStrategy, RowPresentStyle, RowSpec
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










def _format_project_milkdrop_audio_gain(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.project.milkdrop_audio_gain:.2f}"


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










def _apply_project_milkdrop_audio_gain(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    controls.project.adjust_milkdrop_audio_gain(forward=forward, large=large)


_MILKDROP_AUDIO_GAIN_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.project.milkdrop_audio_gain,
    write=lambda c, _d, v: c.project.set_milkdrop_audio_gain(v),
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


SPECS: dict[RowKind, RowSpec] = {
    RowKind.PROJECT_MILKDROP_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="projectM",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="projectM",
        help_description=(
            "Project-wide projectM defaults.",
        ),
        is_pinned=True,
        parent_group="project",
    ),
    RowKind.PROJECT_MILKDROP_AUDIO_GAIN: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="default audio gain",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_project_milkdrop_audio_gain,
        apply_horizontal=_apply_project_milkdrop_audio_gain,
        numeric=_MILKDROP_AUDIO_GAIN_ENTRY,
        help_title="Default Audio Gain",
        help_entries=(
            ("Left/Right", "adjust (0.1)"),
            ("PgUp/PgDn", "large step (0.5)"),
        ),
        help_description=(
            "The audio gain for any layer that does not set its own, and the starting value for new layers. Pushing gain above 1.0 can help improve preset reactivity for some audio and preset combinations.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="project_milkdrop",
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
        parent_group="project",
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
}
