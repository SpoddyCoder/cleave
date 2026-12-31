"""Layers page row specs: the list of layers, the Post-FX line and the split
screen among them, and the Visualizers buttons."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cleave.layer_order import SPLIT_SCREEN
from cleave.text_layers import text_clip_at
from cleave.viz.clip_presets import preset_label
from cleave.viz.on_screen import OnScreen
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import FitStrategy, RowPresentStyle, RowSpec
from cleave.viz.row_specs.common import SPLIT_SCREEN_ROW_HELP
from cleave.viz.strip_rows import EMPTY_SPLIT_HINT, split_count
from cleave.viz.text_items import clip_first_words, clip_words
from cleave.viz.tuning_view_state import TuningViewState

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls


def layer_item_key(desc: RowDescriptor) -> str:
    """The row key of the layer, or the split screen, a list row is for."""
    if desc.kind is RowKind.LAYERS_SPLIT_SCREEN:
        return SPLIT_SCREEN
    return desc.text_layer or desc.slot or ""


def layer_item_on_screen(state: TuningViewState, desc: RowDescriptor) -> OnScreen:
    if desc.text_layer is not None:
        return state.text.text_layer(desc.text_layer).on_screen
    assert desc.slot is not None
    return state.tracks[desc.slot].on_screen


def _format_showing(state: TuningViewState, desc: RowDescriptor) -> str:
    """The preset, or the first words of the clip, that is on screen. While
    nothing is, why not."""
    on_screen = layer_item_on_screen(state, desc)
    if on_screen.reason is not None:
        return on_screen.reason
    if desc.text_layer is None:
        assert desc.slot is not None
        return preset_label(state.tracks[desc.slot].preset_label)
    layer = state.text.text_layer(desc.text_layer).layer
    clip = text_clip_at(layer.clips, state.position_sec)
    return "" if clip is None else f'"{clip_first_words(clip)}"'


def _tooltip(state: TuningViewState, desc: RowDescriptor) -> str:
    """The whole of what the row may cut short."""
    on_screen = layer_item_on_screen(state, desc)
    if on_screen.showing and desc.text_layer is not None:
        layer = state.text.text_layer(desc.text_layer).layer
        clip = text_clip_at(layer.clips, state.position_sec)
        return "" if clip is None else clip_words(clip)
    return on_screen.tooltip or _format_showing(state, desc)


def _open_layer(controls: TuningControls, desc: RowDescriptor) -> None:
    # navigator imports the row specs, so it loads here.
    from cleave.viz.navigator import row_node_id

    controls.navigator.follow_link(row_node_id(layer_item_key(desc)))


def _format_split(state: TuningViewState, _desc: RowDescriptor) -> str:
    """The pattern of its regions, how many visualizers it is folded over, or how
    to fill it while it is empty."""
    if not state.split_group:
        return EMPTY_SPLIT_HINT
    if "layers" in state.folded_split:
        return split_count(len(state.split_group))
    return state.layout.pattern


def _open_split_screen(controls: TuningControls, _desc: RowDescriptor) -> None:
    controls.navigator.follow_link("split_screen")


def _open_mixer(controls: TuningControls, _desc: RowDescriptor) -> None:
    controls.navigator.follow_link("mixer")


SPECS: dict[RowKind, RowSpec] = {
    RowKind.LAYERS_ITEM: RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label="",
        present_style=RowPresentStyle.LAYER_ITEM,
        format_value=_format_showing,
        tooltip=_tooltip,
        apply_action=_open_layer,
        help_title="Layer",
        help_entries=(
            ("Enter", "open the layer's page"),
            ("E", "enable/disable layer"),
            ("S", "solo a visualizer"),
            ("L", "lock / unlock"),
            ("M", "change layer order"),
            ("Delete", "delete layer"),
        ),
        help_description=(
            "Every layer in the project, from the front of the picture to the back. A filled dot means the layer is on screen at the playhead, and beside its name is the preset playing or the words showing. A dimmed layer is not on screen, and says why.",
            "Click a layer to open its page, right-click it for its menu, or drag its handle to move it. A layer can go anywhere in the list, past the other type and across the Post-FX line. With split screen on, a visualizer can also go into the split screen or out of it.",
            "Post-FX and the Washout Guards change the layers below the Post-FX line and skip the ones above it. Drag the line by its handle to choose which, or double-click it to open Post-FX.",
        ),
    ),
    RowKind.LAYERS_POST_FX_LINE: RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label="",
        present_style=RowPresentStyle.LAYER_ITEM,
        navigable=False,
    ),
    RowKind.LAYERS_SPLIT_SCREEN: RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label="",
        present_style=RowPresentStyle.LAYER_ITEM,
        format_value=_format_split,
        apply_action=_open_split_screen,
        help_title="Split Screen",
        help_entries=(
            ("Enter", "open Split Screen"),
            ("F", "fold / unfold"),
            ("L", "lock / unlock Split Screen"),
            ("M", "move the split screen"),
        ),
        help_description=SPLIT_SCREEN_ROW_HELP,
    ),
    RowKind.LAYERS_VISUALIZERS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Visualizers",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Visualizers",
        help_description=(
            "Buttons for the visualizers alone. They leave text as it is.",
        ),
    ),
    RowKind.LAYERS_MIXER: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Mixer",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_open_mixer,
        fit_strategy=FitStrategy.NONE,
        help_title="Mixer",
        help_entries=(("Enter", "open the Mixer"),),
        help_description=(
            "Opens the Mixer, which has every visualizer's blend mode, opacity, and audio on one page.",
        ),
    ),
}
