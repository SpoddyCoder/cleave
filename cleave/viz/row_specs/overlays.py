"""Row specs for the Overlay page: its preview. The rows of the text
layers under it are in ``row_specs/text_layers.py``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import FitStrategy, RowPresentStyle, RowSpec
from cleave.viz.row_specs.common import bool_choice, on_off_text
from cleave.viz.tuning_view_state import TuningViewState

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls


def _toggle_overlays_preview(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    if controls.session.overlay_preview:
        controls.overlays.exit_preview()
    else:
        controls.overlays.enter_preview()


def _format_overlays_preview(state: TuningViewState, _desc: RowDescriptor) -> str:
    return on_off_text(state.overlays.preview)


def _apply_overlays_preview(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    if controls.session.overlay_preview != forward:
        _toggle_overlays_preview(controls, desc)


def _visibility_overlays(
    state: TuningViewState, _desc: RowDescriptor
) -> tuple[bool, bool]:
    block = state.overlays
    any_enabled = any(layer.runtime.enabled for layer in block.text_layers.values())
    return (any_enabled, block.preview)


SPECS: dict[RowKind, RowSpec] = {
    RowKind.OVERLAYS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Overlay",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        visibility_icon=_visibility_overlays,
        help_title="Overlay",
        help_description=(
            "Text and cards drawn over the visuals. A new project starts with a card near the start and another near the end, for your credits.",
        ),
        toggle_preview=_toggle_overlays_preview,
    ),
    RowKind.OVERLAYS_PREVIEW: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="preview",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlays_preview,
        apply_horizontal=_apply_overlays_preview,
        choice=bool_choice(lambda s, _d: s.overlays.preview),
        help_title="Overlay Preview",
        help_description=(
            "Holds each text layer on screen regardless of the playhead, so you can style it without seeking. Not saved with the project.",
        ),
        blocked_by_section_lock=False,
    ),
}
