"""Track / layer row specs for the live tuning overlay."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from cleave.config_schema.layers import (
    PRESET_SWITCHING_TRIGGER_HELP_ENTRIES,
    hard_cut_enabled_display,
    preset_start_clean_display,
    preset_switching_trigger_display,
)
from cleave.placement import (
    EDGE_SOFTNESS_PCT_MAX,
    EDGE_SOFTNESS_PCT_MIN,
    PLACEMENT_SIZE_MIN,
)
from cleave.preset_library import PRESET_FLAG_MARKERS, BlacklistReason
from cleave.stems import StemSource, stem_control_label, unseparated_stems
from cleave.viz.commands import command_by_id
from cleave.viz.material_icons import ADD_GLYPH, ARROW_DOWNWARD_GLYPH, ARROW_UPWARD_GLYPH
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.song_markers import format_marker_time
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.config_schema.editor import AUDIO_GAIN_MAX, AUDIO_GAIN_MIN, MIX_BLEND_MAX_PCT
from cleave.config_schema.layers import (
    EASTER_EGG_MAX,
    EASTER_EGG_MIN,
    HARD_CUT_DURATION_MAX,
    HARD_CUT_DURATION_MIN,
    HARD_CUT_SENSITIVITY_MAX,
    HARD_CUT_SENSITIVITY_MIN,
    PRESET_DURATION_MAX,
    PRESET_DURATION_MIN,
    SOFT_CUT_DURATION_MAX,
    SOFT_CUT_DURATION_MIN,
)
from cleave.config_schema.descriptors import rgb_to_hex
from cleave.config_schema.render.post_fx import (
    COLOUR_HUE_DEG_MAX,
    COLOUR_SATURATION_PCT_MAX,
)
from cleave.layer_names import LAYER_NAME_MAX, visualizer_name
from cleave.layer_colour import LAYER_TINT_AMOUNT_PCT_MAX
from cleave.viz.inline_edit import ColourTarget
from cleave.effects.constants import EFFECT_PCT_MAX, EFFECT_PCT_MIN
from cleave.viz.numeric_entry import NumericEntry, format_entry_number
from cleave.viz.row_spec import FieldMutator, FitStrategy, RowNavButton, RowPresentStyle, RowSpec
from cleave.viz.row_specs.common import colour_edit_action, lock_text, noop_horizontal, on_off_text
from cleave.viz.tuning_view_state import TrackBlock, TuningViewState

from cleave.config_schema.layers import PRESET_SWITCHING_TRIGGERS
from cleave.viz.row_specs.common import (
    bool_choice,
    on_screen_row_spec,
    post_fx_side_row_spec,
    options_choice,
)
from cleave.viz.session import active_stem_sources
from cleave.viz.stem_count_prompt import prompt_separate_for, unseparated_stem_label
if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls

PLACEMENT_STEP = 1
PLACEMENT_STEP_LARGE = 10
COLOUR_STEP = 1
COLOUR_STEP_LARGE = 10
COLOUR_HUE_STEP_LARGE = 15
MIX_BLEND_STEP = 1
MIX_BLEND_STEP_LARGE = 10

def _track_block(state: TuningViewState, desc: RowDescriptor) -> TrackBlock:
    assert desc.slot is not None
    return state.tracks[desc.slot]

def _format_track_name(state: TuningViewState, desc: RowDescriptor) -> str:
    layer = _track_block(state, desc).runtime
    return visualizer_name(layer.name, layer.stem)


def _edit_track_name(controls: TuningControls, desc: RowDescriptor) -> None:
    assert desc.slot is not None
    slot = desc.slot
    layer = controls.session.layers[slot]
    controls.inline_edit.begin_text(
        desc,
        visualizer_name(layer.name, layer.stem),
        lambda name: controls.layer_lifecycle.rename(slot, name),
        max_length=LAYER_NAME_MAX,
    )


def _format_track_stem(state: TuningViewState, desc: RowDescriptor) -> str:
    return stem_control_label(_track_block(state, desc).runtime.stem)

def _format_track_audio_gain(state: TuningViewState, desc: RowDescriptor) -> str:
    return f"{_track_block(state, desc).runtime.audio_gain:.2f}"

def _format_track_mix_blend(state: TuningViewState, desc: RowDescriptor) -> str:
    return f"{_track_block(state, desc).runtime.mix_blend_pct}%"

def _mix_blend_available(state: TuningViewState, desc: RowDescriptor) -> bool:
    """A full mix layer already hears the whole mix, so it has nothing to blend."""
    return _track_block(state, desc).runtime.stem != "full_mix"

def _format_track_preset_switching_trigger(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return preset_switching_trigger_display(
        _track_block(state, desc).runtime.preset_switching_trigger
    )

def _format_track_preset_switching_summary(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    runtime = _track_block(state, desc).runtime
    trigger = runtime.preset_switching_trigger
    text = preset_switching_trigger_display(trigger)
    if trigger in ("timer", "projectm"):
        return f"{text} ({runtime.preset_duration:g}s)"
    return text

def _apply_preset_switching_summary_action(
    controls: TuningControls, desc: RowDescriptor
) -> None:
    # navigator imports the row specs, so it loads here.
    from cleave.viz.navigator import LAYER_PAGE_MILKDROP_PRESET, layer_page_node_id

    if desc.slot is None:
        return
    page = layer_page_node_id(desc.slot, LAYER_PAGE_MILKDROP_PRESET)
    controls.navigator.select(page)
    controls.navigator.activate()
    focus = controls.shell_focus
    if focus.selected_id == page:
        focus.inspector_cursor = RowDescriptor(
            RowKind.TRACK_PRESET_SWITCHING_TRIGGER, slot=desc.slot
        )
        focus.inspector_command_id = None

def _track_in_split(state: TuningViewState, desc: RowDescriptor) -> bool:
    return desc.slot is not None and state.layer_in_split(desc.slot)


def _format_track_in_split(state: TuningViewState, desc: RowDescriptor) -> str:
    return on_off_text(_track_in_split(state, desc))


def _apply_track_in_split(
    controls: TuningControls, desc: RowDescriptor, forward: bool, _large: bool
) -> None:
    if desc.slot is not None:
        controls.layer_rows.set_in_split(desc.slot, forward)


def _out_of_split_because(state: TuningViewState, desc: RowDescriptor) -> str | None:
    """Why the visualizer cannot be in the split screen, or None."""
    if _track_block(state, desc).runtime.placed:
        return "A placed visualizer is never in the split screen"
    return None


def _format_track_mixer_note(state: TuningViewState, desc: RowDescriptor) -> str:
    if desc.slot is not None and state.layer_in_split(desc.slot):
        return "full strength (split screen)"
    runtime = _track_block(state, desc).runtime
    return f"{runtime.blend_mode}, {runtime.opacity_pct}%"


def _apply_mixer_note_action(controls: TuningControls, desc: RowDescriptor) -> None:
    """Open the Mixer on this layer's card."""
    controls.navigator.select("mixer")
    controls.navigator.activate()
    focus = controls.shell_focus
    if focus.selected_id == "mixer":
        if desc.slot in (controls.session.split_group or ()):
            focus.folded_split.discard("mixer")
        focus.inspector_cursor = RowDescriptor(RowKind.MIXER_CHANNEL, slot=desc.slot)
        focus.inspector_command_id = None


def _format_track_preset_duration(state: TuningViewState, desc: RowDescriptor) -> str:
    return f"{_track_block(state, desc).runtime.preset_duration:g}s"

def _format_track_soft_cut_duration(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_track_block(state, desc).runtime.soft_cut_duration:g}s"

def _format_track_easter_egg(state: TuningViewState, desc: RowDescriptor) -> str:
    return f"{_track_block(state, desc).runtime.easter_egg:.2f}"

def _format_track_preset_start_clean(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return preset_start_clean_display(
        _track_block(state, desc).runtime.preset_start_clean
    )

def _format_track_hard_cut_enabled(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return hard_cut_enabled_display(
        _track_block(state, desc).runtime.hard_cut_enabled
    )

def _format_track_hard_cut_duration(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_track_block(state, desc).runtime.hard_cut_duration:g}s"

def _format_track_hard_cut_sensitivity(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_track_block(state, desc).runtime.hard_cut_sensitivity:.2f}"

def _apply_track_stem(
    controls: TuningControls, desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    if desc.slot is None:
        return
    controls.layer_mutations.step_stem(desc.slot, delta=1 if forward else -1)

def _apply_track_audio_gain(
    controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    if desc.slot is None:
        return
    step = 0.1 if large else 0.01
    delta = step if forward else -step
    controls.layer_mutations.set_audio_gain(
        desc.slot, controls.session.layers[desc.slot].audio_gain + delta
    )

def _apply_track_mix_blend(
    controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    if desc.slot is None:
        return
    step = MIX_BLEND_STEP_LARGE if large else MIX_BLEND_STEP
    controls.layer_mutations.set_mix_blend(
        desc.slot,
        controls.session.layers[desc.slot].mix_blend_pct + (step if forward else -step),
    )

def _apply_track_preset_switching_trigger(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    if desc.slot is None:
        return
    controls.layer_mutations.step_preset_switching_trigger(desc.slot, delta=1 if forward else -1)

def _apply_track_preset_duration(
    controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    if desc.slot is None:
        return
    controls.layer_mutations.step_preset_duration(desc.slot, forward=forward, large=large)

def _apply_track_soft_cut_duration(
    controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    if desc.slot is None:
        return
    controls.layer_mutations.step_soft_cut_duration(desc.slot, forward=forward, large=large)

def _apply_track_easter_egg(
    controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    if desc.slot is None:
        return
    controls.layer_mutations.step_easter_egg(desc.slot, forward=forward, large=large)

def _apply_track_preset_start_clean(
    controls: TuningControls, desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    if desc.slot is None:
        return
    controls.layer_mutations.step_preset_start_clean(desc.slot, forward=forward)

def _apply_track_hard_cut_enabled(
    controls: TuningControls, desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    if desc.slot is None:
        return
    controls.layer_mutations.step_hard_cut_enabled(desc.slot, forward=forward)

def _apply_track_hard_cut_duration(
    controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    if desc.slot is None:
        return
    controls.layer_mutations.step_hard_cut_duration(desc.slot, forward=forward, large=large)

def _apply_track_hard_cut_sensitivity(
    controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    if desc.slot is None:
        return
    step = 0.1 if large else 0.01
    delta = step if forward else -step
    controls.layer_mutations.set_hard_cut_sensitivity(
        desc.slot, controls.session.layers[desc.slot].hard_cut_sensitivity + delta
    )

def _toggle_track_enabled(
    controls: TuningControls, desc: RowDescriptor
) -> None:
    slot = desc.slot
    if slot is None:
        return
    layer = controls.session.layers[slot]
    controls.layer_mutations.set_enabled(slot, not layer.enabled)


def _toggle_track_solo(
    controls: TuningControls, desc: RowDescriptor
) -> None:
    slot = desc.slot
    if slot is None:
        return
    if controls.session.solo_slot == slot:
        controls.layer_mutations.exit_solo(slot)
    else:
        controls.layer_mutations.enter_solo(slot)


def _format_track_enabled(state: TuningViewState, desc: RowDescriptor) -> str:
    return on_off_text(_track_block(state, desc).runtime.enabled)


def _format_track_solo(state: TuningViewState, desc: RowDescriptor) -> str:
    return on_off_text(state.solo_slot == desc.slot)


def _format_track_locked(state: TuningViewState, desc: RowDescriptor) -> str:
    return lock_text(_track_block(state, desc).runtime.locked)


def _apply_track_enabled(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    assert desc.slot is not None
    controls.layer_mutations.set_enabled(desc.slot, forward)


def _apply_track_solo(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    assert desc.slot is not None
    if forward:
        controls.layer_mutations.enter_solo(desc.slot)
    else:
        controls.layer_mutations.exit_solo(desc.slot)


def _apply_track_locked(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    assert desc.slot is not None
    if controls.session.layers[desc.slot].locked != forward:
        controls.toggle_layer_locked(desc.slot)


def _format_track_preset_dir(state: TuningViewState, desc: RowDescriptor) -> str:
    return _track_block(state, desc).preset_dir_label

def _format_track_preset(state: TuningViewState, desc: RowDescriptor) -> str:
    return _track_block(state, desc).preset_label

def _format_track_preset_dir_position(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _track_block(state, desc).preset_dir_position

def _preset_dir_can_go_up(state: TuningViewState, desc: RowDescriptor) -> bool:
    return _track_block(state, desc).preset_dir_can_go_up

def _preset_dir_can_go_down(state: TuningViewState, desc: RowDescriptor) -> bool:
    return _track_block(state, desc).preset_dir_can_go_down

def _format_track_preset_position(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _track_block(state, desc).preset_position

_PRESET_MARKER_HELP_TEXT: dict[str, str] = {
    "[F]": "favourite",
    "[B]": "blacklisted",
    "[L]": "in this layer's preset list (not in preset curation)",
}
_PRESET_MARKER_HELP_ENTRIES: tuple[tuple[str, str], ...] = tuple(
    (token, _PRESET_MARKER_HELP_TEXT[token]) for token, _ in PRESET_FLAG_MARKERS
)
PRESET_LIST_MARKER_HELP_ENTRIES: tuple[tuple[str, str], ...] = tuple(
    entry for entry in _PRESET_MARKER_HELP_ENTRIES if entry[0] != "[L]"
)


def _format_track_preset_markers(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _track_block(state, desc).preset_markers


def _track_preset_tags(state: TuningViewState, desc: RowDescriptor) -> tuple[str, ...]:
    return _track_block(state, desc).preset_tags

def _track_preset_blacklist(
    state: TuningViewState, desc: RowDescriptor
) -> tuple[BlacklistReason, str] | None:
    return _track_block(state, desc).preset_blacklist

def _track_preset_list_item_blacklist(
    state: TuningViewState, desc: RowDescriptor
) -> tuple[BlacklistReason, str] | None:
    assert desc.preset_index is not None
    reasons = _track_block(state, desc).preset_list_blacklist
    return reasons[desc.preset_index] if desc.preset_index < len(reasons) else None

def _format_track_preset_list_count(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return str(len(_track_block(state, desc).runtime.preset_list))

def _format_track_preset_list_item(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    assert desc.preset_index is not None
    block = _track_block(state, desc)
    return block.preset_list_labels[desc.preset_index]

def _format_track_preset_list_item_position(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    assert desc.preset_index is not None
    block = _track_block(state, desc)
    starts = block.preset_list_clip_starts
    if desc.preset_index < len(starts):
        # A clip holds this entry: show where it starts.
        return format_marker_time(starts[desc.preset_index])
    if block.runtime.preset_switching_trigger == "timeline":
        return "spare"
    first_times = block.preset_list_first_times
    if desc.preset_index < len(first_times):
        first = first_times[desc.preset_index]
        return "not shown" if first is None else format_marker_time(first)
    return f"{desc.preset_index + 1}/{len(block.preset_list_labels)}"

def _format_track_preset_list_item_markers(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    assert desc.preset_index is not None
    return _track_block(state, desc).preset_list_markers[desc.preset_index]


def _track_preset_list_item_tags(
    state: TuningViewState, desc: RowDescriptor
) -> tuple[str, ...]:
    assert desc.preset_index is not None
    tags = _track_block(state, desc).preset_list_tags
    return tags[desc.preset_index] if desc.preset_index < len(tags) else ()

def _format_track_effect(state: TuningViewState, desc: RowDescriptor) -> str:
    assert desc.effect_id is not None and desc.driver_slug is not None
    pct = _track_block(state, desc).runtime.effects.get(desc.effect_id, {}).get(
        desc.driver_slug, 0
    )
    return f"{pct}%"

def _apply_track_preset_dir(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    slot = desc.slot
    if slot is None:
        return
    controls.layer_mutations.step_directory(slot, forward=forward)

def _apply_track_preset(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    slot = desc.slot
    if slot is None:
        return
    controls.layer_mutations.step_preset(slot, forward=forward, large=large)

def _apply_track_effect(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    slot = desc.slot
    if slot is None:
        return
    effect_id = desc.effect_id
    driver_slug = desc.driver_slug
    if effect_id is None or driver_slug is None:
        return
    step = 10 if large else 1
    delta = step if forward else -step
    current = controls.session.layers[slot].effects.get(effect_id, {}).get(
        driver_slug, 0
    )
    controls.layer_mutations.set_effect(slot, effect_id, driver_slug, current + delta)

def _visibility_track(
    state: TuningViewState, desc: RowDescriptor
) -> tuple[bool, bool]:
    assert desc.slot is not None
    block = state.tracks[desc.slot]
    return (block.on_screen.showing, state.solo_slot == desc.slot)


def _apply_preset_dir_action(controls: TuningControls, desc: RowDescriptor) -> None:
    slot = desc.slot
    if slot is None:
        return
    controls.layer_mutations.enter_directory(slot)


def _apply_preset_dir_open_action(controls: TuningControls, desc: RowDescriptor) -> None:
    """Enter or a double-click: the first subfolder, or the browser when there is none."""
    slot = desc.slot
    if slot is None:
        return
    if controls.layer_mutations.can_enter_directory(slot):
        controls.layer_mutations.enter_directory(slot)
    else:
        controls.preset_browser.open(slot)


def _track_preset_label(state: TuningViewState, desc: RowDescriptor) -> str:
    """"previewing" while a picked preset holds the layer's switching."""
    if desc.slot is not None and desc.slot in state.tracks:
        runtime = state.tracks[desc.slot].runtime
        if runtime.switching_paused and runtime.preset_switching == "on":
            return "previewing"
    return "preset"


# Tooltips name only mouse gestures: whoever reads one is using the mouse.
PRESET_BROWSER_TOOLTIP = "Double-click to open the preset browser"


def preset_row_problem(state: TuningViewState, desc: RowDescriptor) -> str | None:
    """Why the folder on the directory row, or the preset file on a preset row
    or preset list entry, cannot be used."""
    if desc.slot is None or desc.slot not in state.tracks:
        return None
    block = state.tracks[desc.slot]
    if desc.kind is RowKind.TRACK_PRESET_DIR:
        return block.preset_dir_problem
    if desc.kind is RowKind.TRACK_PRESET:
        return block.preset_problem
    if desc.kind is RowKind.TRACK_PRESET_LIST_ITEM and desc.preset_index is not None:
        if desc.preset_index < len(block.preset_list_problems):
            return block.preset_list_problems[desc.preset_index]
    return None


def _preset_row_tooltip(state: TuningViewState, desc: RowDescriptor) -> str:
    problem = preset_row_problem(state, desc)
    if problem is not None:
        return f"{problem}\n{PRESET_BROWSER_TOOLTIP}"
    return PRESET_BROWSER_TOOLTIP


def _stem_row_tooltip(state: TuningViewState, desc: RowDescriptor) -> str:
    block = _track_block(state, desc)
    if not block.stem_silent:
        return ""
    return (
        f"The {stem_control_label(block.runtime.stem)} stem is silent in this "
        "song, so this layer has no audio to react to"
    )


def _preset_list_item_tooltip(state: TuningViewState, desc: RowDescriptor) -> str:
    return preset_row_problem(state, desc) or ""


def _preset_dir_row_tooltip(state: TuningViewState, desc: RowDescriptor) -> str:
    if _preset_dir_can_go_down(state, desc):
        click = "Double-click to open the first subfolder"
    else:
        click = PRESET_BROWSER_TOOLTIP
    problem = preset_row_problem(state, desc)
    return click if problem is None else f"{problem}\n{click}"


def _preset_dir_up_tooltip(state: TuningViewState, desc: RowDescriptor) -> str:
    if _preset_dir_can_go_up(state, desc):
        return "Up to the parent folder"
    return "Already at the top of this pack"


def _preset_dir_down_tooltip(state: TuningViewState, desc: RowDescriptor) -> str:
    if _preset_dir_can_go_down(state, desc):
        return "Open the first subfolder"
    return "No subfolders here"


def _apply_preset_browse_action(controls: TuningControls, desc: RowDescriptor) -> None:
    slot = desc.slot
    if slot is None:
        return
    controls.preset_browser.open(slot)


def _apply_preset_dir_parent_action(
    controls: TuningControls, desc: RowDescriptor
) -> None:
    slot = desc.slot
    if slot is None:
        return
    controls.layer_mutations.parent_directory(slot)


def _apply_preset_add_to_list_action(
    controls: TuningControls, desc: RowDescriptor
) -> None:
    slot = desc.slot
    if slot is None:
        return
    controls.preset_list.add_current(slot)


def _preset_can_add_to_list(state: TuningViewState, desc: RowDescriptor) -> bool:
    return (
        not is_preset_curation_mode(state.settings.editor_mode)
        and _track_block(state, desc).runtime.preset_switching_trigger != "off"
    )


def _preset_add_to_list_tooltip(state: TuningViewState, desc: RowDescriptor) -> str:
    if _preset_can_add_to_list(state, desc):
        return "Add to preset list (P)"
    return "Turn on preset switching to keep a preset list"


def _apply_preset_list_item_action(
    controls: TuningControls, desc: RowDescriptor
) -> None:
    slot = desc.slot
    index = desc.preset_index
    if slot is None or index is None:
        return
    controls.preset_list.audition(slot, index)


def _open_preset_list_item_replace(
    controls: TuningControls, desc: RowDescriptor
) -> None:
    """Double-click: open the preset browser to replace this entry."""
    slot = desc.slot
    index = desc.preset_index
    if slot is None or index is None:
        return
    if controls.preset_list.project_dir is None:
        return
    controls.preset_browser.open(slot, replace_index=index)


def _apply_preset_switching_resume_action(
    controls: TuningControls, desc: RowDescriptor
) -> None:
    slot = desc.slot
    if slot is None:
        return
    controls.preset_list.resume(slot)


def _apply_layer_add_action(controls: TuningControls, _desc: RowDescriptor) -> None:
    if is_preset_curation_mode(controls.session.settings.editor_mode):
        return
    command_by_id("layers.add").run(controls)


def _apply_layer_randomize_presets_action(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    command_by_id("layers.randomize_presets").run(controls)


def _apply_layer_delete_action(controls: TuningControls, _desc: RowDescriptor) -> None:
    if is_preset_curation_mode(controls.session.settings.editor_mode):
        return
    command_by_id("layers.delete").run(controls)


def _jump_track_preset_switching_trigger(
    controls: TuningControls, desc: RowDescriptor, delta: int
) -> None:
    if desc.slot is not None:
        controls.layer_mutations.step_preset_switching_trigger(desc.slot, delta=delta)

def _jump_track_stem(controls: TuningControls, desc: RowDescriptor, delta: int) -> None:
    """Choose from the list. A stem the project does not have yet asks to
    separate the song first."""
    slot = desc.slot
    if slot is None:
        return
    sources = controls.session.stem_sources
    choices = (*sources, *unseparated_stems(sources))
    index = choices.index(controls.session.layers[slot].stem) + delta
    stem = choices[max(0, min(len(choices) - 1, index))]
    if stem in sources:
        controls.layer_mutations.set_stem(slot, stem)
    else:
        prompt_separate_for(controls, stem, lambda: slot)


def _stem_choices() -> tuple[StemSource, ...]:
    """The project's stems, then the ones it can be separated to get."""
    sources = active_stem_sources()
    return (*sources, *unseparated_stems(sources))


def _stem_choice_label(stem: StemSource) -> str:
    if stem in active_stem_sources():
        return stem_control_label(stem)
    return unseparated_stem_label(stem)

def _layer_entry(
    field: str,
    setter: str,
    *,
    minimum: float,
    maximum: float,
    decimals: int = 0,
    unit: str = "",
) -> NumericEntry:
    """A layer number read from *field* and written through ``LayerMutations.<setter>``."""

    def read(controls: TuningControls, desc: RowDescriptor) -> float:
        assert desc.slot is not None
        return float(getattr(controls.session.layers[desc.slot], field))

    def write(controls: TuningControls, desc: RowDescriptor, value: float) -> None:
        if desc.slot is None:
            return
        set_value = getattr(controls.layer_mutations, setter)
        set_value(desc.slot, int(value) if decimals == 0 else value)

    return NumericEntry(
        read=read,
        write=write,
        minimum=minimum,
        maximum=maximum,
        decimals=decimals,
        unit=unit,
    )


def _placement_rows(
    field: str, minimum: float
) -> tuple[Callable[[TuningViewState, RowDescriptor], str], FieldMutator, NumericEntry]:
    """How the row for one ``Placement`` *field* shows, steps, and types it, in percent."""

    def write(controls: TuningControls, desc: RowDescriptor, pct: float) -> None:
        if desc.slot is not None:
            setter = getattr(controls.layer_mutations, f"set_placement_{field}")
            setter(desc.slot, pct / 100.0)

    def read(controls: TuningControls, desc: RowDescriptor) -> float:
        assert desc.slot is not None
        return getattr(controls.session.layers[desc.slot].placement, field) * 100.0

    def display(state: TuningViewState, desc: RowDescriptor) -> str:
        pct = getattr(_track_block(state, desc).runtime.placement, field) * 100.0
        return f"{format_entry_number(pct, 1)}%"

    def step(
        controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool
    ) -> None:
        if desc.slot is not None:
            write(controls, desc, read(controls, desc) + _placement_step(forward, large))

    entry = NumericEntry(
        read=read, write=write, minimum=minimum, maximum=100.0, decimals=1, unit="%"
    )
    return display, step, entry


def _placement_step(forward: bool, large: bool) -> int:
    step = PLACEMENT_STEP_LARGE if large else PLACEMENT_STEP
    return step if forward else -step


def _format_track_placed(state: TuningViewState, desc: RowDescriptor) -> str:
    return on_off_text(_track_block(state, desc).runtime.placed)


def _apply_track_placed(
    controls: TuningControls, desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    if desc.slot is not None:
        controls.layer_mutations.set_placed(desc.slot, forward)


def _format_track_edge_softness(state: TuningViewState, desc: RowDescriptor) -> str:
    return f"{_track_block(state, desc).runtime.edge_softness_pct}%"


def _apply_track_edge_softness(
    controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    if desc.slot is not None:
        current = controls.session.layers[desc.slot].edge_softness_pct
        controls.layer_mutations.set_edge_softness(
            desc.slot, current + _placement_step(forward, large)
        )


def _format_track_colour_hue(state: TuningViewState, desc: RowDescriptor) -> str:
    value = _track_block(state, desc).runtime.colour.hue_deg
    return f"{value:+d}°" if value else "0°"


def _format_track_colour_saturation(state: TuningViewState, desc: RowDescriptor) -> str:
    return f"{_track_block(state, desc).runtime.colour.saturation_pct}%"


def _format_track_colour_tint(state: TuningViewState, desc: RowDescriptor) -> str:
    tint = _track_block(state, desc).runtime.colour.tint
    return "none" if tint is None else rgb_to_hex(tint)


def _format_track_colour_tint_amount(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_track_block(state, desc).runtime.colour.tint_amount_pct}%"


def _has_tint(state: TuningViewState, desc: RowDescriptor) -> bool:
    return _track_block(state, desc).runtime.colour.tint is not None


def _track_tint_target(controls: TuningControls, desc: RowDescriptor) -> ColourTarget:
    assert desc.slot is not None
    slot = desc.slot
    return ColourTarget(
        current=controls.session.layers[slot].colour.tint,
        apply=lambda rgb: controls.layer_mutations.set_colour_tint(slot, rgb),
        optional=True,
    )


def _colour_rows(
    field: str,
    setter: str,
    *,
    minimum: int,
    maximum: int,
    unit: str,
    large_step: int = COLOUR_STEP_LARGE,
) -> tuple[FieldMutator, NumericEntry]:
    """How the row for one ``LayerColour`` number steps and types it."""

    def read(controls: TuningControls, desc: RowDescriptor) -> float:
        assert desc.slot is not None
        return getattr(controls.session.layers[desc.slot].colour, field)

    def write(controls: TuningControls, desc: RowDescriptor, value: float) -> None:
        if desc.slot is not None:
            getattr(controls.layer_mutations, setter)(desc.slot, int(value))

    def step(
        controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool
    ) -> None:
        if desc.slot is not None:
            size = large_step if large else COLOUR_STEP
            write(controls, desc, read(controls, desc) + (size if forward else -size))

    return step, NumericEntry(
        read=read, write=write, minimum=minimum, maximum=maximum, unit=unit
    )


def _read_effect_pct(controls: TuningControls, desc: RowDescriptor) -> float:
    assert desc.slot is not None and desc.effect_id is not None
    drivers = controls.session.layers[desc.slot].effects.get(desc.effect_id, {})
    return float(drivers.get(desc.driver_slug or "", 0))


def _write_effect_pct(
    controls: TuningControls, desc: RowDescriptor, value: float
) -> None:
    if desc.slot is None or desc.effect_id is None or desc.driver_slug is None:
        return
    controls.layer_mutations.set_effect(
        desc.slot, desc.effect_id, desc.driver_slug, int(value)
    )


_PRESET_DURATION_ENTRY = _layer_entry(
    "preset_duration",
    "set_preset_duration",
    minimum=PRESET_DURATION_MIN,
    maximum=PRESET_DURATION_MAX,
    decimals=1,
    unit="s",
)
_SOFT_CUT_DURATION_ENTRY = _layer_entry(
    "soft_cut_duration",
    "set_soft_cut_duration",
    minimum=SOFT_CUT_DURATION_MIN,
    maximum=SOFT_CUT_DURATION_MAX,
    decimals=1,
    unit="s",
)
_HARD_CUT_DURATION_ENTRY = _layer_entry(
    "hard_cut_duration",
    "set_hard_cut_duration",
    minimum=HARD_CUT_DURATION_MIN,
    maximum=HARD_CUT_DURATION_MAX,
    decimals=1,
    unit="s",
)
_EASTER_EGG_ENTRY = _layer_entry(
    "easter_egg",
    "set_easter_egg",
    minimum=EASTER_EGG_MIN,
    maximum=EASTER_EGG_MAX,
    decimals=2,
)
_HARD_CUT_SENSITIVITY_ENTRY = _layer_entry(
    "hard_cut_sensitivity",
    "set_hard_cut_sensitivity",
    minimum=HARD_CUT_SENSITIVITY_MIN,
    maximum=HARD_CUT_SENSITIVITY_MAX,
    decimals=2,
)
_AUDIO_GAIN_ENTRY = _layer_entry(
    "audio_gain",
    "set_audio_gain",
    minimum=AUDIO_GAIN_MIN,
    maximum=AUDIO_GAIN_MAX,
    decimals=2,
)
_MIX_BLEND_ENTRY = _layer_entry(
    "mix_blend_pct",
    "set_mix_blend",
    minimum=0,
    maximum=MIX_BLEND_MAX_PCT,
    unit="%",
)
_EFFECT_ENTRY = NumericEntry(
    read=_read_effect_pct,
    write=_write_effect_pct,
    minimum=EFFECT_PCT_MIN,
    maximum=EFFECT_PCT_MAX,
    unit="%",
)


_EDGE_SOFTNESS_ENTRY = _layer_entry(
    "edge_softness_pct",
    "set_edge_softness",
    minimum=EDGE_SOFTNESS_PCT_MIN,
    maximum=EDGE_SOFTNESS_PCT_MAX,
    unit="%",
)
_APPLY_HUE, _HUE_ENTRY = _colour_rows(
    "hue_deg",
    "set_colour_hue",
    minimum=-COLOUR_HUE_DEG_MAX,
    maximum=COLOUR_HUE_DEG_MAX,
    unit="°",
    large_step=COLOUR_HUE_STEP_LARGE,
)
_APPLY_SATURATION, _SATURATION_ENTRY = _colour_rows(
    "saturation_pct",
    "set_colour_saturation",
    minimum=0,
    maximum=COLOUR_SATURATION_PCT_MAX,
    unit="%",
)
_APPLY_TINT_AMOUNT, _TINT_AMOUNT_ENTRY = _colour_rows(
    "tint_amount_pct",
    "set_colour_tint_amount",
    minimum=0,
    maximum=LAYER_TINT_AMOUNT_PCT_MAX,
    unit="%",
)

_FORMAT_X, _APPLY_X, _X_ENTRY = _placement_rows("x", 0.0)
_FORMAT_Y, _APPLY_Y, _Y_ENTRY = _placement_rows("y", 0.0)
_FORMAT_WIDTH, _APPLY_WIDTH, _WIDTH_ENTRY = _placement_rows(
    "width", PLACEMENT_SIZE_MIN * 100
)
_FORMAT_HEIGHT, _APPLY_HEIGHT, _HEIGHT_ENTRY = _placement_rows(
    "height", PLACEMENT_SIZE_MIN * 100
)


SPECS: dict[RowKind, RowSpec] = {
    RowKind.TRACK_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Visualizer",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        visibility_icon=_visibility_track,
        help_title="Visualizer",
        help_description=(
            "A Milkdrop preset driven by a single audio stem, stacked with the other visualizers to build the final picture.",
        ),
        toggle_enabled=_toggle_track_enabled,
        toggle_solo=_toggle_track_solo,
        can_enter_move_mode=True,
    ),
    RowKind.TRACK_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_enabled,
        apply_horizontal=_apply_track_enabled,
        choice=bool_choice(lambda s, d: _track_block(s, d).runtime.enabled),
        help_title="Visualizer Enabled",
        help_description=(
            "Turns the visualizer on or off. Off hides it, whatever its clips say, and its clips stay on the timeline strip in grey. It cannot change during a take: the number keys show and hide armed visualizers then.",
        ),
        parent_group="track",
        blocked_by_section_lock=True,
    ),
    RowKind.TRACK_ON_SCREEN: on_screen_row_spec(
        lambda s, d: _track_block(s, d).on_screen, parent_group="track"
    ),
    RowKind.TRACK_POST_FX: post_fx_side_row_spec(parent_group="track"),
    RowKind.TRACK_SOLO: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="solo",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_solo,
        apply_horizontal=_apply_track_solo,
        choice=bool_choice(lambda s, d: s.solo_slot == d.slot),
        help_title="Visualizer Solo",
        help_description=(
            "Isolates this visualizer so you can judge it on its own, without touching the other visualizers' settings.",
        ),
        parent_group="track",
        blocked_by_section_lock=False,
    ),
    RowKind.TRACK_LOCKED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="lock",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_locked,
        apply_horizontal=_apply_track_locked,
        choice=bool_choice(lambda s, d: _track_block(s, d).runtime.locked, lock_text),
        help_title="Visualizer Lock",
        help_description=(
            "Protects the layer's settings, and its clips on the timeline, from accidental edits while you work elsewhere.",
        ),
        parent_group="track",
        blocked_by_section_lock=False,
    ),
    RowKind.TRACK_NAME: RowSpec(
        affordance=RowAffordance.VALUE_TEXT,
        panel_label="layer name",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_name,
        apply_action=_edit_track_name,
        help_title="Visualizer Name",
        help_entries=(("Enter", "edit the name"),),
        help_description=(
            f"What this visualizer is called in the editor, in up to {LAYER_NAME_MAX} characters. It goes by its driving stem until you type a name; clear the name to go back to that. It never shows on the video.",
        ),
        parent_group="track",
        blocked_by_section_lock=True,
    ),
    RowKind.TRACK_AUDIO_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Audio",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Audio",
        help_description=(
            "What the layer's preset hears: the stem that drives it, how loud, and how much of the full mix is blended in.",
        ),
    ),
    RowKind.TRACK_MILKDROP_PRESET_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="milkdrop preset",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Milkdrop Preset",
        help_description=(
            "The Milkdrop preset this layer renders, and how hard it responds to the beat.",
            "Below them, preset switching: whether the layer moves through a list of presets automatically, on a timer, on projectM's own schedule, or on timeline clips.",
        ),
        parent_group="track",
    ),
    RowKind.TRACK_PRESET_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Preset",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Preset",
        help_description=(
            "The preset the layer plays, and the folder it comes from.",
        ),
    ),
    RowKind.TRACK_SWITCHING_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Switching",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Switching",
        help_description=(
            "When the layer moves on to another preset, and how it changes over.",
        ),
    ),
    RowKind.TRACK_PRESET_DIR: RowSpec(
        affordance=RowAffordance.PATH_DIR,
        panel_label="preset directory",
        present_style=RowPresentStyle.PATH_ICON,
        format_value=_format_track_preset_dir,
        format_position=_format_track_preset_dir_position,
        nav_buttons=(
            RowNavButton(
                ARROW_UPWARD_GLYPH,
                _preset_dir_can_go_up,
                _apply_preset_dir_parent_action,
                tooltip=_preset_dir_up_tooltip,
            ),
            RowNavButton(
                ARROW_DOWNWARD_GLYPH,
                _preset_dir_can_go_down,
                _apply_preset_dir_action,
                tooltip=_preset_dir_down_tooltip,
            ),
        ),
        tooltip=_preset_dir_row_tooltip,
        apply_horizontal=_apply_track_preset_dir,
        apply_action=_apply_preset_dir_open_action,
        activate_on_double_click=True,
        fit_strategy=FitStrategy.NONE,
        help_title="Preset Directory",
        help_description=(
            "The folder this layer browses for presets. Click a folder in the path to go back to it. The up arrow moves to the parent folder; the down arrow, Enter, or a double-click opens the first subfolder, and with no subfolders Enter or a double-click opens the preset browser.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_PRESET: RowSpec(
        affordance=RowAffordance.PATH_PRESET,
        panel_label="preset",
        format_label=_track_preset_label,
        present_style=RowPresentStyle.PATH_ICON,
        format_value=_format_track_preset,
        format_position=_format_track_preset_position,
        format_markers=_format_track_preset_markers,
        marker_tags=_track_preset_tags,
        marker_blacklist=_track_preset_blacklist,
        nav_buttons=(
            RowNavButton(
                ADD_GLYPH,
                _preset_can_add_to_list,
                _apply_preset_add_to_list_action,
                tooltip=_preset_add_to_list_tooltip,
            ),
        ),
        nav_buttons_before_value=True,
        tooltip=_preset_row_tooltip,
        apply_horizontal=_apply_track_preset,
        apply_action=_apply_preset_browse_action,
        activate_on_double_click=True,
        fit_strategy=FitStrategy.NONE,
        help_title="Milkdrop Preset File",
        help_description=(
            "The Milkdrop preset this layer is rendering. Enter or a double-click opens the preset browser, to see every folder and preset and filter them by name. While preset switching is on, the + button left of the arrows adds this preset to the layer's preset list (P does the same from any row of the layer); while previewing, that is the one you are previewing, and the file is copied into the project so it travels with it. Markers after the name show its curation status; hover over one for a reminder (a favourite's lists its tags):",
        ),
        help_mode_entries=_PRESET_MARKER_HELP_ENTRIES,
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_PRESET_SWITCHING_RESUME: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Resume switching",
        present_style=RowPresentStyle.FULL_LINE,
        apply_horizontal=noop_horizontal,
        apply_action=_apply_preset_switching_resume_action,
        fit_strategy=FitStrategy.NONE,
        help_title="Resume Switching",
        help_description=(
            "Picking a preset yourself, in the preset browser or the preset list, previews it and holds switching. This ends the preview: the layer jumps to the list entry scheduled for this point in the song (highlighted in the list), as if you had never previewed.",
        ),
        parent_group="track",
        blocked_by_section_lock=True,
    ),
    RowKind.TRACK_PRESET_SWITCHING_TRIGGER: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="preset switching",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_preset_switching_trigger,
        apply_horizontal=_apply_track_preset_switching_trigger,
        choice=options_choice(PRESET_SWITCHING_TRIGGERS, lambda s, d: _track_block(s, d).runtime.preset_switching_trigger, preset_switching_trigger_display, jump=_jump_track_preset_switching_trigger),
        help_title="Preset Switching",
        help_entries=(("Left/Right", "choose when presets change"),),
        help_description=(
            "When the layer moves on to another preset. The timeline decides when a layer is on screen; this decides which preset it shows.",
        ),
        help_mode_entries=PRESET_SWITCHING_TRIGGER_HELP_ENTRIES,
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_PRESET_SWITCHING_SUMMARY: RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label="preset switching",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_preset_switching_summary,
        apply_action=_apply_preset_switching_summary_action,
        activate_on_double_click=True,
        help_title="Preset Switching",
        help_entries=(("Enter", "open it on the Milkdrop Preset page"),),
        help_description=(
            "When this layer's presets change, and for how long each plays. Set it with preset switching on the Milkdrop Preset page.",
        ),
        parent_group="track",
    ),
    RowKind.TRACK_PRESET_LIST: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="preset list",
        present_style=RowPresentStyle.HEADING,
        format_value=_format_track_preset_list_count,
        fit_strategy=FitStrategy.NONE,
        help_title="Preset List",
        help_description=(
            "The presets this layer cycles through, in playback order.",
        ),
        parent_group="track",
    ),
    RowKind.TRACK_PRESET_LIST_ENTRIES_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Presets",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Presets",
        help_description=(
            "The presets the layer moves through, in order.",
        ),
    ),
    RowKind.TRACK_PRESET_LIST_ITEM: RowSpec(
        affordance=RowAffordance.PATH_PRESET,
        panel_label="preset",
        present_style=RowPresentStyle.PATH_ICON,
        format_value=_format_track_preset_list_item,
        format_position=_format_track_preset_list_item_position,
        format_markers=_format_track_preset_list_item_markers,
        marker_tags=_track_preset_list_item_tags,
        marker_blacklist=_track_preset_list_item_blacklist,
        tooltip=_preset_list_item_tooltip,
        apply_action=_apply_preset_list_item_action,
        click_action=_apply_preset_list_item_action,
        double_click_action=_open_preset_list_item_replace,
        fit_strategy=FitStrategy.NONE,
        help_title="Preset List Entry",
        help_description=(
            "A preset in this layer's switching list. The highlighted entry is the one scheduled for this point in the song.",
            "Timer: the time is when the entry first plays. Timeline clip: it is when its clip starts; a spare is on no clip.",
            "Right-click for more ways to edit the list.",
            "Markers after the name show its curation status; hover over one for a reminder (a favourite's lists its tags):",
        ),
        help_mode_entries=PRESET_LIST_MARKER_HELP_ENTRIES,
        can_enter_move_mode=True,
        drag_reorder=True,
        parent_group="track",
    ),
    RowKind.TRACK_PRESET_DURATION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="duration",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_preset_duration,
        apply_horizontal=_apply_track_preset_duration,
        numeric=_PRESET_DURATION_ENTRY,
        help_title="Preset Duration",
        help_entries=(("Left/Right", "adjust value"),),
        help_description=(
            "How long each preset plays, in seconds, before the next one takes over.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_SOFT_CUT_DURATION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="soft cut length",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_soft_cut_duration,
        apply_horizontal=_apply_track_soft_cut_duration,
        numeric=_SOFT_CUT_DURATION_ENTRY,
        help_title="Soft Cut Length",
        help_entries=(("Left/Right", "adjust value"),),
        help_description=(
            "Length of the blend from one preset into the next, in seconds. Longer values give slower, smoother morphs.",
            "Timer: every switch blends in this way; 0 cuts straight to the next preset.",
            "Timeline clip: a clip whose cut in is soft blends in this way when it touches the clip before it; other clips cut straight to their preset.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_EASTER_EGG: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="easter egg",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_easter_egg,
        apply_horizontal=_apply_track_easter_egg,
        numeric=_EASTER_EGG_ENTRY,
        help_title="Easter Egg",
        help_entries=(
            ("Left/Right", "adjust value"),
            ("PgUp/PgDn", "large step"),
        ),
        help_description=(
            "How far, in seconds, each preset's play time may drift from the duration. At 20 and 2, most presets play 18 to 22 seconds.",
            "Higher gives looser, less predictable changes; lower keeps them steady.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_PRESET_START_CLEAN: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="start clean",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_preset_start_clean,
        apply_horizontal=_apply_track_preset_start_clean,
        choice=bool_choice(lambda s, d: _track_block(s, d).runtime.preset_start_clean, preset_start_clean_display),
        help_title="Start Clean",
        help_entries=(("Left/Right", "yes / no"),),
        help_description=(
            "Starts each new preset from a black frame instead of letting it build on the previous preset's last image. Off gives more continuity between presets.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_HARD_CUT_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="hard cut",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_hard_cut_enabled,
        apply_horizontal=_apply_track_hard_cut_enabled,
        choice=bool_choice(lambda s, d: _track_block(s, d).runtime.hard_cut_enabled, hard_cut_enabled_display),
        help_title="Hard Cut",
        help_entries=(("Left/Right", "enabled / disabled"),),
        help_description=(
            "Lets projectM jump straight to the next preset on a strong beat, skipping the blend. Good for punchy, rhythmic material.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_HARD_CUT_DURATION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="hard cut min gap",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_hard_cut_duration,
        apply_horizontal=_apply_track_hard_cut_duration,
        numeric=_HARD_CUT_DURATION_ENTRY,
        help_title="Hard Cut Min Gap",
        help_entries=(("Left/Right", "adjust value"),),
        help_description=(
            "Minimum gap between hard cuts, in seconds, so busy passages do not trigger a cut on every hit.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_HARD_CUT_SENSITIVITY: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="hard cut sensitivity",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_hard_cut_sensitivity,
        apply_horizontal=_apply_track_hard_cut_sensitivity,
        numeric=_HARD_CUT_SENSITIVITY_ENTRY,
        help_title="Hard Cut Sens",
        help_entries=(("Left/Right", "adjust value"),),
        help_description=(
            "How strong a beat must be to trigger a hard cut. Raise it if cuts are too frequent.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_STEM: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="driving stem",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_stem,
        tooltip=_stem_row_tooltip,
        apply_horizontal=_apply_track_stem,
        choice=options_choice(_stem_choices, lambda s, d: _track_block(s, d).runtime.stem, _stem_choice_label, jump=_jump_track_stem),
        help_title="Stem",
        help_entries=(("Left/Right", "choose from the stems the project has"),),
        help_description=(
            "What this layer reacts to: the full mix, which is the whole song, or one stem of it, such as the vocals. Changing it resets the layer's Cleave Effects, since their drivers depend on the stem.",
            "Stems marked separate… are not in the project yet. Pick one and Cleave offers to separate the song, downloading the model for it first if needed.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_MIXER_NOTE: RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label="mixer",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_mixer_note,
        apply_action=_apply_mixer_note_action,
        activate_on_double_click=True,
        help_title="Mixer",
        help_entries=(("Enter", "open the Mixer"),),
        help_description=(
            "The visualizer's blend mode and opacity, set on the Mixer with every other visualizer's. A visualizer in the split screen fills its own region at full strength, so they do not apply to it.",
        ),
        parent_group="track",
    ),
    RowKind.TRACK_AUDIO_GAIN: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="audio gain",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_audio_gain,
        apply_horizontal=_apply_track_audio_gain,
        numeric=_AUDIO_GAIN_ENTRY,
        help_title="Audio Gain",
        help_description=(
            "How loud this visualizer's stem is when it reaches the preset. Higher values draw bigger waveforms and spectrum shapes; lower values draw smaller ones. 1.0 leaves the audio as it is. A visualizer starts at the default for the full mix or for stems, set on Project > Settings.",
            "Pushing gain above 1.0 can help improve preset reactivity for some audio and preset combinations, such as a quiet stem driving a preset that barely moves. Above 1.0 the preset's waveforms and shapes can grow past what it was designed for, so judge it by eye. The sound you hear is never changed.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_MIX_BLEND: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="mix blend",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_mix_blend,
        apply_horizontal=_apply_track_mix_blend,
        numeric=_MIX_BLEND_ENTRY,
        available=_mix_blend_available,
        help_title="Mix Blend",
        help_description=(
            "How much of the full mix this layer's preset hears on top of its stem. Presets are written for a whole song, so a stem on its own can leave them short of material: a vocal stem has almost no bass, and when a stem drops out the preset idles. A little of the mix, 10 to 30%, fills those gaps while the stem still leads. 0% feeds the stem alone.",
            "Like audio gain, it changes only what the preset hears, never the sound you hear. A visualizer driven by the full mix has nothing to blend.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_EFFECTS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="effects",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Effects",
        help_description=(
            "The Cleave Effects: audio-reactive effects Cleave adds on top of the preset, each driven by this layer's stem. The layer's blend mode and opacity are on the Mixer.",
        ),
        parent_group="track",
    ),
    RowKind.TRACK_COLOUR_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Colour",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Visualizer Colour",
        help_description=(
            "Recolours this layer and no other. It stays as you set it for the whole song, where Cleave effects move with the music.",
            "It applies to every preset the layer plays, so a layer that switches presets shows them all in this colour. To recolour the finished picture, use Post-FX > Colour.",
        ),
    ),
    RowKind.TRACK_COLOUR_HUE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="hue",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_colour_hue,
        apply_horizontal=_APPLY_HUE,
        numeric=_HUE_ENTRY,
        help_title="Hue",
        help_description=(
            "Shifts every colour in the layer round the colour wheel, so a green equalizer can turn blue or pink. Its colours stay as far apart as they were, and greys stay grey.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_COLOUR_SATURATION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="saturation",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_colour_saturation,
        apply_horizontal=_APPLY_SATURATION,
        numeric=_SATURATION_ENTRY,
        help_title="Saturation",
        help_description=(
            "How strong the layer's colours are. 100% leaves them as they are, 0% turns the layer black and white, and up to 200% makes them more vivid.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_COLOUR_TINT: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="tint",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_colour_tint,
        apply_action=colour_edit_action(_track_tint_target),
        colour_target=_track_tint_target,
        help_title="Tint",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "One colour for the whole layer. Click the swatch to pick it, or type a hex value. Black stays black, and dim parts take a darker shade of it.",
            "Hue and saturation apply first. Choose None in the picker, or clear the value, for no tint.",
        ),
        parent_group="track",
    ),
    RowKind.TRACK_COLOUR_TINT_AMOUNT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="tint amount",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_colour_tint_amount,
        apply_horizontal=_APPLY_TINT_AMOUNT,
        available=_has_tint,
        numeric=_TINT_AMOUNT_ENTRY,
        help_title="Tint Amount",
        help_description=(
            "How far the layer's colours move toward the tint. At 100% the tint is the only colour left; lower keeps some of the preset's own.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_CLEAVE_EFFECTS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Cleave effects",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Cleave Effects",
        help_description=(
            "Audio-reactive effects added on top of the preset, each with the part of the audio that drives it.",
        ),
    ),
    RowKind.TRACK_EFFECT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="",
        present_style=RowPresentStyle.DYNAMIC,
        format_value=_format_track_effect,
        apply_horizontal=_apply_track_effect,
        numeric=_EFFECT_ENTRY,
        help_title="Cleave Effects",
        help_description=(
            "Effect depth. 0 bypasses it.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_PLACEMENT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="placement",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Placement",
        help_description=(
            "Where the layer sits on the frame: the whole of it, or a box of any size anywhere on it, such as an equalizer in a corner over a broader visual.",
        ),
        parent_group="track",
    ),
    RowKind.TRACK_PLACED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="placed visualizer",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_placed,
        apply_horizontal=_apply_track_placed,
        choice=bool_choice(lambda s, d: _track_block(s, d).runtime.placed),
        help_title="Placed Visualizer",
        help_description=(
            "On makes this a placed visualizer, drawn inside its own box; off fills the frame. The box is kept while this is off, so it is there when you switch it back on.",
            "With split screen off a placed visualizer keeps its position in the Layers list, so visualizers above it still draw over it. Set its blend mode to solid on the Mixer to stop the visualizers below showing through.",
            "With split screen on, turning this on takes the visualizer out of the split screen, to just in front of it, with its own blend mode and opacity. Turning it off puts the visualizer back. Generate timeline leaves placed visualizers and their clips alone.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_IN_SPLIT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="in split screen",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_in_split,
        apply_horizontal=_apply_track_in_split,
        choice=bool_choice(_track_in_split),
        available=lambda s, d: _out_of_split_because(s, d) is None,
        tooltip=lambda s, d: _out_of_split_because(s, d) or "",
        help_title="In Split Screen",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "On gives this visualizer a region of the split screen. Off takes it out, to just in front: it fills the frame with its own blend mode, opacity, and clip fades.",
            "A placed visualizer is never in the split screen.",
        ),
        parent_group="track",
    ),
    RowKind.TRACK_PLACEMENT_BOX_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Placement",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Visualizer Placement",
        help_description=(
            "The box the layer is drawn in, as a share of the frame, so it looks the same in the preview and at any render size.",
            "You can also drag the box on the preview: inside it to move it, a corner to resize it, or a side to stretch it. Hold Alt to ignore snap.",
            "The grid button on this heading moves the box to a corner, an edge, or the centre, or makes it fill the frame.",
            "The preset renders at the size of the box. Many presets draw at fixed pixel sizes, so they can look brighter and fuller in a small one. Set preview quality to output to see what the render will look like.",
        ),
    ),
    RowKind.TRACK_PLACEMENT_X: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="x",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_FORMAT_X,
        apply_horizontal=_APPLY_X,
        numeric=_X_ENTRY,
        help_title="X",
        help_description=(
            "Where the middle of the box sits across the frame: 0% is the left edge, 100% the right. The box can hang off an edge.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_PLACEMENT_Y: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="y",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_FORMAT_Y,
        apply_horizontal=_APPLY_Y,
        numeric=_Y_ENTRY,
        help_title="Y",
        help_description=(
            "Where the middle of the box sits down the frame: 0% is the top edge, 100% the bottom. The box can hang off an edge.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_PLACEMENT_WIDTH: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="width",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_FORMAT_WIDTH,
        apply_horizontal=_APPLY_WIDTH,
        numeric=_WIDTH_ENTRY,
        help_title="Width",
        help_description=(
            "How much of the frame's width the box covers. It grows and shrinks from its middle.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_PLACEMENT_HEIGHT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="height",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_FORMAT_HEIGHT,
        apply_horizontal=_APPLY_HEIGHT,
        numeric=_HEIGHT_ENTRY,
        help_title="Height",
        help_description=(
            "How much of the frame's height the box covers. It grows and shrinks from its middle.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.TRACK_EDGE_SOFTNESS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="edge softness",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_track_edge_softness,
        apply_horizontal=_apply_track_edge_softness,
        numeric=_EDGE_SOFTNESS_ENTRY,
        help_title="Edge Softness",
        help_description=(
            "How far in from its edges the layer fades out, so it blends into what is below. 0% is a hard edge; 100% fades all the way from the middle of the box.",
        ),
        repeatable=True,
        parent_group="track",
    ),
    RowKind.LAYER_MANAGEMENT_ADD: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Add layer",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_apply_layer_add_action,
        fit_strategy=FitStrategy.NONE,
        help_title="Add Layer",
        help_description=(
            "Opens a menu of what to add: a visualizer or text. New text goes behind the other text above the Post-FX line. A new visualizer goes behind every other layer or, with split screen on, to the front of the split screen. Its page opens.",
            "A visualizer asks for its name and the stem that drives it. The name is the stem's until you type one, and the visualizer shows only while its stem plays.",
            "Text puts words on the video, such as a caption or the credits. Type a title, a body, or both, and they start at the playhead. You can also name the layer, to tell it from others in the editor.",
            "For more words with the same look and place, such as the next line of a verse, use Add clip on the layer's page instead.",
            "A project can hold up to eight visualizers, and as much text as you like.",
        ),
    ),
    RowKind.LAYER_MANAGEMENT_RANDOMIZE_PRESETS: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Randomize presets…",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_apply_layer_randomize_presets_action,
        fit_strategy=FitStrategy.NONE,
        help_title="Randomize Presets",
        help_entries=(("Enter", "open randomize dialog"),),
        help_description=(
            "Gives some or all visualizers a random preset directory, random presets, or both, in one dialog. Locked visualizers are left as they are, and Ctrl+Z undoes it all.",
        ),
    ),
    RowKind.LAYER_MANAGEMENT_DELETE: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Delete visualizer…",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_apply_layer_delete_action,
        fit_strategy=FitStrategy.NONE,
        help_title="Delete Visualizer",
        help_description=(
            "Removes this visualizer and all its settings. A project needs at least one visualizer, so the last one cannot be deleted.",
        ),
        parent_group="track",
        blocked_by_section_lock=False,
        navigable_when_section_locked=True,
    ),
}
