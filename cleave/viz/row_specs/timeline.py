"""Timeline and song-marker row specs for the live tuning overlay."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, TypeVar

from cleave.choice import step_choice
from cleave.config_schema.timeline import (
    STEM_HOLD_BARS_CHOICES,
    STEM_HOLD_SEC_CHOICES,
    STEM_SENSITIVITY_STEP,
    STEM_SENSITIVITY_STEP_LARGE,
    step_timeline_placement_snap,
    timeline_crossfade_display,
)
from cleave.song_length import (
    SONG_LENGTH_UNITS,
    song_length_display,
    song_length_unit_display,
)
from cleave.song_markers import (
    DEFAULT_SONG_INTENSITY,
    DEFAULT_SONG_MARKER_TYPE,
    SONG_INTENSITIES,
    SONG_INTENSITY_HELP,
    SONG_MARKER_TYPE_HELP,
    SONG_MARKER_TYPES,
    SongMarkerType,
    song_marker_type_display,
    step_song_marker_type,
    format_marker_time,
    parse_song_intensity,
    parse_song_marker_type,
)
from cleave.stem_presence import (
    STEM_SENSITIVITY_MAX,
    STEM_SENSITIVITY_MIN,
    STEM_SNAPS,
)
from cleave.blend_modes import BLEND_MODE_HELP_ENTRIES, BLEND_MODES, BlendMode
from cleave.choice import choice_index
from cleave.cut_types import CUT_TYPES, CutType
from cleave.timeline import ClipEdge, TimelineClip
from cleave.preset_library import BlacklistReason
from cleave.viz.clip_presets import ClipPresetView
from cleave.viz.preset_schedule import ClipPresetRow
from cleave.viz.commands import command_by_id
from cleave.viz.playback import format_mmss
from cleave.viz.timeline_clip_edits import ClipEditor
from cleave.viz.timeline_cut_controls import (
    FadeCut,
    FadeEdge,
    cut_fade_group,
    set_cut_fade,
    set_glide,
    step_cut_fade,
    step_cut_fade_unit,
    step_glide,
    step_glide_unit,
)
from cleave.viz.timeline_stem_controls import (
    set_stem_sensitivity,
    step_stem_hold_bars,
    step_stem_hold_sec,
    step_stem_snap,
)
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.material_icons import DELETE_GLYPH
from cleave.config_schema.timeline import (
    TIMELINE_BAR_PHASE_BEATS,
    TIMELINE_BAR_PHASE_MOVES_OPTIONS,
    TIMELINE_FADE_SECONDS_MAX,
    step_timeline_bar_phase_moves,
    timeline_bar_phase_moves_display,
)
from cleave.viz.numeric_entry import begin_numeric_entry, Limits, NumericEntry
from cleave.viz.timeline_clip_edits import clip_level_min_pct
from cleave.viz.row_spec import (
    ChoiceJump,
    FieldMutator,
    StepTimeFn,
    FitStrategy,
    RowChoice,
    RowNavButton,
    RowPresentStyle,
    RowSpec,
)
from cleave.viz.on_screen import OnScreen
from cleave.viz.row_specs.common import lock_text, on_off_text
from cleave.viz.row_specs.track import (
    PRESET_BROWSER_TOOLTIP,
    PRESET_LIST_MARKER_HELP_ENTRIES,
)
from cleave.viz.tuning_view_state import (
    ClipGroupView,
    TimelineFadeGroupBlock,
    TuningViewState,
)

from cleave.config_schema.timeline import TIMELINE_PLACEMENT_SNAP_OPTIONS
from cleave.viz.placement_snap import set_marker_snap, set_placement_snap
from cleave.viz.row_specs.common import (
    bool_choice,
    clip_step_time,
    on_screen_row_spec,
    options_choice,
    song_length_entry,
)
if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls

T = TypeVar("T")

def _format_timeline_bar_phase(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"+{state.timeline.bar_phase_offset}"

def _apply_timeline_bar_phase(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.timeline_phase.nudge(forward=forward)

def _format_timeline_bar_phase_moves(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return timeline_bar_phase_moves_display(state.timeline.bar_phase_moves)

def _apply_timeline_bar_phase_moves(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    tl = controls.session.timeline
    tl.bar_phase_moves = step_timeline_bar_phase_moves(
        tl.bar_phase_moves, forward=forward
    )

def _format_timeline_bar_phase_off_grid(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return _on_off_display(state.timeline.bar_phase_moves_off_grid)

def _apply_timeline_bar_phase_off_grid(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.session.timeline.bar_phase_moves_off_grid = forward

def _format_timeline_bar_grid(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return _show_hide_display(state.timeline.show_bar_grid)

def _format_row_clips(state: TuningViewState, desc: RowDescriptor) -> str:
    return state.timeline.row_clips.get(desc.slot or "", "")

def _row_on_screen(state: TuningViewState, desc: RowDescriptor) -> OnScreen:
    assert desc.slot is not None
    return state.tracks[desc.slot].on_screen

def _show_hide_display(show: bool) -> str:
    return "show" if show else "hide"

def _apply_timeline_bar_grid(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.session.timeline.show_bar_grid = forward

def _format_timeline_preset_names(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return _show_hide_display(state.timeline.show_preset_names)

def _apply_timeline_preset_names(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.session.timeline.show_preset_names = forward

def _format_timeline_placement_snap(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.timeline.placement_snap

def _apply_timeline_placement_snap(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    tl = controls.session.timeline
    set_placement_snap(
        tl, step_timeline_placement_snap(tl.placement_snap, forward=forward)
    )

def _on_off_display(on: bool) -> str:
    return "on" if on else "off"

def _format_timeline_marker_snap(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return _on_off_display(state.timeline.marker_snap)

def _apply_timeline_marker_snap(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    set_marker_snap(controls.session.timeline, forward)

def _format_timeline_markers_move_clips(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return _on_off_display(state.timeline.markers_move_clips)

def _apply_timeline_markers_move_clips(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.session.timeline.markers_move_clips = forward

def _format_timeline_hard_cut_fades_enabled(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.timeline.hard_cut_fades.enabled)

def _apply_timeline_hard_cut_fades_enabled(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.session.timeline.hard_cut_fades.enabled = forward

_LENGTH_HELP_ENTRIES = (
    ("Left/Right", "next / previous length"),
    ("PgUp/PgDn", "+/- 1s, in time"),
)
_LENGTH_CHOICES = (
    "1/4, 1/2, 1, 2, 3, or 4 beats; 1/2, 1, 2, or 4 bars; or up to 30.0s in time"
)


def _cut_fades(state: TuningViewState, cut: FadeCut) -> TimelineFadeGroupBlock:
    tl = state.timeline
    return tl.hard_cut_fades if cut == "hard" else tl.soft_cut_fades


def _cut_fade_unit_row(cut: FadeCut) -> RowSpec:
    """What both of *cut*'s fades are counted in."""

    def jump(controls: TuningControls, _desc: RowDescriptor, delta: int) -> None:
        step_cut_fade_unit(controls.session, cut, delta=delta)

    return RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="fade lengths in",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda s, _d: song_length_unit_display(
            _cut_fades(s, cut).fade_unit
        ),
        apply_horizontal=lambda c, d, forward, _large: jump(c, d, 1 if forward else -1),
        choice=options_choice(
            SONG_LENGTH_UNITS,
            lambda s, _d: _cut_fades(s, cut).fade_unit,
            song_length_unit_display,
            jump=jump,
        ),
        help_title=f"{cut.capitalize()} Cut Fade Lengths In",
        help_entries=(("Left/Right", "beats / bars / time"),),
        help_description=(
            f"What the {cut} cut fades are counted in. beats and bars follow the song's tempo, so a fade keeps time with the music; time sets them in seconds. Switching keeps the lengths as close as it can.",
        ),
        repeatable=True,
        blocked_by_section_lock=True,
        available=_clip_fades_available,
    )


def _cut_fade_row(cut: FadeCut, edge: FadeEdge) -> RowSpec:
    """The length of *cut*'s fade in or fade out."""

    def format_value(state: TuningViewState, _desc: RowDescriptor) -> str:
        fades = _cut_fades(state, cut)
        return song_length_display(getattr(fades, edge), fades.fade_unit)

    def apply(
        controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool
    ) -> None:
        step_cut_fade(controls.session, cut, edge, forward=forward, large=large)

    name = "fade in" if edge == "fade_in" else "fade out"
    where = f"It {'ends' if edge == 'fade_in' else 'starts'} at the edge."
    return RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label=f"{name} duration",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=format_value,
        apply_horizontal=apply,
        numeric=song_length_entry(
            read=lambda c: getattr(cut_fade_group(c.session, cut), edge),
            write=lambda c, value: set_cut_fade(c.session, cut, edge, value),
            unit=lambda c: cut_fade_group(c.session, cut).fade_unit,
            max_seconds=TIMELINE_FADE_SECONDS_MAX,
        ),
        help_title=f"{cut.capitalize()} Cut {name.title()}",
        help_entries=_LENGTH_HELP_ENTRIES,
        help_description=(
            f"How long the {name} at a {cut}-cut clip edge takes: {_LENGTH_CHOICES}. {where} With shift for crossfade on, it is centred on the edge instead.",
        ),
        repeatable=True,
        blocked_by_section_lock=True,
        available=_clip_fades_available,
    )


def _format_timeline_soft_cut_fades_enabled(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.timeline.soft_cut_fades.enabled)

def _apply_timeline_soft_cut_fades_enabled(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    controls.session.timeline.soft_cut_fades.enabled = forward

def _format_timeline_glide(state: TuningViewState, _desc: RowDescriptor) -> str:
    tl = state.timeline
    return "off" if tl.glide <= 0.0 else song_length_display(tl.glide, tl.glide_unit)


def _apply_timeline_glide(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step_glide(controls.session, forward=forward, large=large)


def _jump_timeline_glide_unit(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    step_glide_unit(controls.session, delta=delta)


def _format_timeline_hard_cut_crossfade(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return timeline_crossfade_display(state.timeline.hard_cut_fades.crossfade)

def _apply_timeline_hard_cut_crossfade(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    group = controls.session.timeline.hard_cut_fades
    group.crossfade = forward

def _format_timeline_soft_cut_crossfade(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return timeline_crossfade_display(state.timeline.soft_cut_fades.crossfade)

def _apply_timeline_soft_cut_crossfade(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    group = controls.session.timeline.soft_cut_fades
    group.crossfade = forward

def _format_song_markers_count(state: TuningViewState, _desc: RowDescriptor) -> str:
    return f"({len(state.timeline.song_marker_times)})"

SONG_MARKER_TYPE_HELP_ENTRIES: tuple[tuple[str, str], ...] = tuple(
    (song_marker_type_display(marker_type), SONG_MARKER_TYPE_HELP[marker_type])
    for marker_type in SONG_MARKER_TYPES
)

SONG_INTENSITY_HELP_ENTRIES: tuple[tuple[str, str], ...] = tuple(
    (intensity, SONG_INTENSITY_HELP[intensity]) for intensity in SONG_INTENSITIES
)

def _song_marker_type(state: TuningViewState, desc: RowDescriptor) -> str:
    assert desc.marker_index is not None
    types = state.timeline.song_marker_types
    index = desc.marker_index
    return types[index] if 0 <= index < len(types) else DEFAULT_SONG_MARKER_TYPE

def _format_song_marker_time(state: TuningViewState, desc: RowDescriptor) -> str:
    assert desc.marker_index is not None
    return format_marker_time(state.timeline.song_marker_times[desc.marker_index])

def _format_song_marker_type(state: TuningViewState, desc: RowDescriptor) -> str:
    return song_marker_type_display(_song_marker_type(state, desc))

def _set_song_marker_type(
    controls: TuningControls,
    desc: RowDescriptor,
    step: Callable[[SongMarkerType], SongMarkerType],
) -> None:
    assert desc.marker_index is not None
    markers = controls.session.song_markers.markers
    index = desc.marker_index
    if index < 0 or index >= len(markers):
        return
    current = parse_song_marker_type(markers[index].marker_type)
    controls.song_markers.set_type(index, step(current))

def _apply_song_marker_type(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    _set_song_marker_type(
        controls,
        desc,
        lambda current: step_song_marker_type(current, forward=forward),
    )

def _jump_song_marker_type(
    controls: TuningControls, desc: RowDescriptor, delta: int
) -> None:
    _set_song_marker_type(
        controls,
        desc,
        lambda current: step_choice(SONG_MARKER_TYPES, current, delta),
    )

def _section_lock_blocks(controls: TuningControls, desc: RowDescriptor) -> bool:
    from cleave.viz.row_spec import section_lock_blocks_mutation

    return section_lock_blocks_mutation(controls.session, desc)


def _apply_timeline_generate(controls: TuningControls, _desc: RowDescriptor) -> None:
    command_by_id("timeline.generate").run(controls)


def _apply_timeline_set_visualizer_cuts(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    command_by_id("timeline.set_visualizer_cuts").run(controls)


def _runs_command(
    command_id: str,
) -> Callable[[TuningControls, RowDescriptor], None]:
    return lambda controls, _desc: command_by_id(command_id).run(controls)


def _apply_timeline_snap_clips(controls: TuningControls, _desc: RowDescriptor) -> None:
    command_by_id("timeline.snap_clips").run(controls)


def _apply_timeline_snap_song_markers(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    command_by_id("timeline.snap_song_markers").run(controls)


def _clip_fades_available(state: TuningViewState, _desc: RowDescriptor) -> bool:
    """Layers in the split wipe on the cut, so clip edges fade only in stack and
    on placed layers."""
    return not state.every_layer_in_split


def _always_available(_state: TuningViewState, _desc: RowDescriptor) -> bool:
    return True


def _delete_song_marker(controls: TuningControls, desc: RowDescriptor) -> None:
    if desc.marker_index is not None:
        controls.song_markers.prompt_delete(desc.marker_index)


def _song_marker_intensity(state: TuningViewState, desc: RowDescriptor) -> str:
    intensities = state.timeline.song_marker_intensities
    index = desc.marker_index
    if index is None or not 0 <= index < len(intensities):
        return DEFAULT_SONG_INTENSITY
    return intensities[index]


def _jump_song_marker_intensity(
    controls: TuningControls, desc: RowDescriptor, delta: int
) -> None:
    index = desc.marker_index
    markers = controls.session.song_markers.markers
    if index is None or not 0 <= index < len(markers):
        return
    current = parse_song_intensity(markers[index].intensity)
    controls.song_markers.set_intensity(
        index, step_choice(SONG_INTENSITIES, current, delta)
    )


def _apply_song_marker_item(controls: TuningControls, desc: RowDescriptor) -> None:
    if _section_lock_blocks(controls, desc):
        return
    controls.seek_song_marker(desc)


def _read_song_marker_time(controls: TuningControls, desc: RowDescriptor) -> float:
    assert desc.marker_index is not None
    return controls.session.song_markers.times[desc.marker_index]


def _write_song_marker_time(
    controls: TuningControls, desc: RowDescriptor, value: float
) -> None:
    assert desc.marker_index is not None
    controls.song_markers.set_time(desc.marker_index, value)


def _song_marker_time_limits(controls: TuningControls, desc: RowDescriptor) -> Limits:
    assert desc.marker_index is not None
    return controls.song_markers.time_limits(desc.marker_index)


_SONG_MARKER_TIME_ENTRY = NumericEntry(
    read=_read_song_marker_time,
    write=_write_song_marker_time,
    decimals=2,
    unit="s",
    clock=True,
    limits=_song_marker_time_limits,
)


def _edit_song_marker_time(controls: TuningControls, desc: RowDescriptor) -> None:
    """Open a field over the marker's time, or say why the first one is fixed."""
    index = desc.marker_index
    if index is None or not 0 <= index < len(controls.session.song_markers.markers):
        return
    if controls.song_markers.refuse_fixed_time(index):
        return
    begin_numeric_entry(controls, desc, _SONG_MARKER_TIME_ENTRY)


def _format_timeline_locked(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return lock_text(state.timeline.locked)


def _apply_timeline_locked(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    if controls.session.timeline.locked != forward:
        controls.toggle_timeline_locked()


def _selected_clip(state: TuningViewState, desc: RowDescriptor) -> TimelineClip | None:
    """The row page's clip: the selected one, or the anchor of several selected."""
    if desc.slot is None:
        return None
    group = _clip_group(state, desc)
    if group is not None:
        return group.lead
    return state.timeline.selected_clips.get(desc.slot)


def _clip_group(state: TuningViewState, desc: RowDescriptor) -> ClipGroupView | None:
    """Several selected clips, when the row page's layer holds one of them."""
    group = state.timeline.clip_group
    if group is None or desc.slot not in group.slots:
        return None
    return group


def _clip_mixed(state: TuningViewState, desc: RowDescriptor, name: str) -> bool:
    group = _clip_group(state, desc)
    return group is not None and name in group.mixed


# A group row whose clips do not all share the value.
MIXED_VALUE = "mixed"


def _clip_edits_available(state: TuningViewState, _desc: RowDescriptor) -> bool:
    # Clip rows only show for a selected clip; recording pauses clip
    # selection and edits.
    return not state.timeline_recording


def _clip_cut_out_available(state: TuningViewState, desc: RowDescriptor) -> bool:
    """Cut out needs an end cue of the clip's own: a gap after it."""
    group = _clip_group(state, desc)
    if group is not None:
        return group.any_end_cue and _clip_edits_available(state, desc)
    clip = _selected_clip(state, desc)
    return (
        clip is not None and clip.has_end_cue and _clip_edits_available(state, desc)
    )


def selected_clip_span(state: TuningViewState, slot: str) -> str:
    """The selected clip's span on *slot*'s row page title, or that none is selected.

    Several selected clips show from the earliest start to the latest end.
    """
    group = state.timeline.clip_group
    if group is not None and slot in group.slots:
        return f"{format_mmss(group.start)} - {format_mmss(group.end)}"
    clip = state.timeline.selected_clips.get(slot)
    if clip is None:
        return "No clip selected"
    return f"{format_mmss(clip.start)} - {format_mmss(clip.end)}"


def _format_clip_start(state: TuningViewState, desc: RowDescriptor) -> str:
    clip = _selected_clip(state, desc)
    return "-" if clip is None else format_marker_time(clip.start)


def _format_clip_end(state: TuningViewState, desc: RowDescriptor) -> str:
    clip = _selected_clip(state, desc)
    return "-" if clip is None else format_marker_time(clip.end)


def _clip_trim_row(edge: ClipEdge) -> FieldMutator:
    """Left/Right move one edge by a snap step; the large step is one bar."""

    def horizontal(
        controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool
    ) -> None:
        assert desc.slot is not None
        controls.clip_editor.trim_step(desc.slot, edge, forward=forward, large=large)

    return horizontal


def _format_clip_opacity(state: TuningViewState, desc: RowDescriptor) -> str:
    clip = _selected_clip(state, desc)
    if clip is None:
        return "-"
    if _clip_mixed(state, desc, "level"):
        return MIXED_VALUE
    return f"{int(round(float(clip.level) * 100.0))}%"


def _apply_clip_opacity(
    controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool
) -> None:
    assert desc.slot is not None
    controls.clip_editor.nudge_level(desc.slot, forward=forward, large=large)


def _cut_value(cut: CutType | None) -> CutType:
    return cut if cut in CUT_TYPES else "none"


_BLEND_OPTIONS: tuple[BlendMode | None, ...] = (None, *BLEND_MODES)


def _blend_display(blend: BlendMode | None) -> str:
    # No clip blend holds the layer's own blend mode.
    return "layer" if blend is None else blend


def _clip_cut_in(clip: TimelineClip | None) -> CutType:
    return _cut_value(None if clip is None else clip.cut_in)


def _clip_cut_out(clip: TimelineClip | None) -> CutType:
    return _cut_value(None if clip is None else clip.cut_out)


def _clip_blend(clip: TimelineClip | None) -> BlendMode | None:
    return None if clip is None else clip.blend


def _clip_field(
    read: Callable[[TimelineClip | None], T],
) -> Callable[[TuningViewState, RowDescriptor], T]:
    def value(state: TuningViewState, desc: RowDescriptor) -> T:
        return read(_selected_clip(state, desc))

    return value


def _clip_field_text(
    read: Callable[[TimelineClip | None], T],
    display: Callable[[T], str] = str,
    *,
    mixed: str | None = None,
) -> Callable[[TuningViewState, RowDescriptor], str]:
    """The field's text; ``mixed`` names the group field that may differ across clips."""

    def text(state: TuningViewState, desc: RowDescriptor) -> str:
        clip = _selected_clip(state, desc)
        if clip is None:
            return "-"
        if mixed is not None and _clip_mixed(state, desc, mixed):
            return MIXED_VALUE
        return display(read(clip))

    return text


def _clip_field_text_from(
    read: Callable[[TuningViewState, RowDescriptor], T],
    display: Callable[[T], str],
) -> Callable[[TuningViewState, RowDescriptor], str]:
    def text(state: TuningViewState, desc: RowDescriptor) -> str:
        if _clip_preset_view(state, desc) is None:
            return "-"
        return display(read(state, desc))

    return text


def _clip_option_rows(
    options: Sequence[T],
    read: Callable[[TimelineClip | None], T],
    write: Callable[[ClipEditor, str, T], None],
) -> tuple[FieldMutator, ChoiceJump]:
    """Left/Right and a list pick for one clip field, clamped at the ends."""

    def move(controls: TuningControls, desc: RowDescriptor, delta: int) -> None:
        assert desc.slot is not None
        clip = controls.clip_editor.lead(desc.slot)
        if clip is None:
            return
        index = choice_index(options, read(clip)) + delta
        write(
            controls.clip_editor,
            desc.slot,
            options[max(0, min(len(options) - 1, index))],
        )

    def horizontal(
        controls: TuningControls, desc: RowDescriptor, forward: bool, _large: bool
    ) -> None:
        move(controls, desc, 1 if forward else -1)

    return horizontal, move


# Lambdas keep the editor calls on its public methods.
_apply_clip_cut_in, _jump_clip_cut_in = _clip_option_rows(
    CUT_TYPES, _clip_cut_in, lambda editor, slot, cut: editor.set_cut_in(slot, cut)
)
_apply_clip_cut_out, _jump_clip_cut_out = _clip_option_rows(
    CUT_TYPES, _clip_cut_out, lambda editor, slot, cut: editor.set_cut_out(slot, cut)
)
_apply_clip_blend, _jump_clip_blend = _clip_option_rows(
    _BLEND_OPTIONS,
    _clip_blend,
    lambda editor, slot, blend: editor.set_blend(slot, blend),
)


def _clip_preset_view(
    state: TuningViewState, desc: RowDescriptor
) -> ClipPresetView | None:
    if desc.slot is None:
        return None
    return state.timeline.selected_clip_presets.get(desc.slot)


def _clip_preset_row(
    state: TuningViewState, desc: RowDescriptor
) -> ClipPresetRow | None:
    if desc.slot is None:
        return None
    return state.timeline.selected_clip_preset_rows.get(desc.slot)


def _format_clip_preset(state: TuningViewState, desc: RowDescriptor) -> str:
    row = _clip_preset_row(state, desc)
    return "-" if row is None else row.text


def _format_clip_preset_position(state: TuningViewState, desc: RowDescriptor) -> str:
    """Its place in the preset list, or in its folder while switching is off."""
    row = _clip_preset_row(state, desc)
    if row is None:
        return "-"
    if row.position:
        return row.position
    if row.trigger == "off" and desc.slot in state.tracks:
        return state.tracks[desc.slot].preset_position or "-"
    return "-"


def _clip_preset_markers(state: TuningViewState, desc: RowDescriptor) -> str:
    row = _clip_preset_row(state, desc)
    return "" if row is None else row.markers


def _clip_preset_tags(state: TuningViewState, desc: RowDescriptor) -> tuple[str, ...]:
    row = _clip_preset_row(state, desc)
    return () if row is None else row.tags


def _clip_preset_blacklist(
    state: TuningViewState, desc: RowDescriptor
) -> tuple[BlacklistReason, str] | None:
    row = _clip_preset_row(state, desc)
    return None if row is None else row.blacklist


CLIP_PRESET_PAGE_TOOLTIP = "Double-click to open the layer's Milkdrop Preset page"


def _clip_preset_tooltip(state: TuningViewState, desc: RowDescriptor) -> str:
    """The gesture, where a double-click opens the browser; the row names the preset."""
    row = _clip_preset_row(state, desc)
    if row is None or not _clip_edits_available(state, desc):
        return ""
    if row.trigger == "projectm":
        return CLIP_PRESET_PAGE_TOOLTIP
    if not row.browsable:
        return ""
    if row.trigger == "timeline":
        view = _clip_preset_view(state, desc)
        if view is None or not view.starts:
            return ""
    return PRESET_BROWSER_TOOLTIP


def _clip_preset_available(state: TuningViewState, desc: RowDescriptor) -> bool:
    """Left/Right picks another on each clip, and steps the folder when switching is off.

    The timer and projectM choose their own presets, so those rows draw dimmed.
    """
    row = _clip_preset_row(state, desc)
    if row is None or not _clip_edits_available(state, desc):
        return False
    if row.trigger == "off":
        return True
    view = _clip_preset_view(state, desc)
    return row.trigger == "timeline" and view is not None and view.starts


def _clip_starts_available(state: TuningViewState, desc: RowDescriptor) -> bool:
    """Only a clip touching the one before can continue its preset."""
    view = _clip_preset_view(state, desc)
    return view is not None and view.butted and _clip_edits_available(state, desc)


def _apply_clip_preset(
    controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool
) -> None:
    assert desc.slot is not None
    layer = controls.session.layers[desc.slot]
    if layer.preset_switching == "on" and layer.preset_switching_trigger == "timeline":
        controls.clip_editor.pick_another_preset(desc.slot)
    elif not layer.plays_list:
        controls.layer_mutations.step_preset(desc.slot, forward=forward, large=large)


def _browse_clip_preset(controls: TuningControls, desc: RowDescriptor) -> None:
    """Enter opens the preset browser to replace the clip's preset."""
    assert desc.slot is not None
    controls.browse_clip_preset(desc.slot)


def _clip_starts(state: TuningViewState, desc: RowDescriptor) -> bool:
    view = _clip_preset_view(state, desc)
    return view is not None and view.starts


def _clip_starts_display(starts: bool) -> str:
    return "new preset" if starts else "keep preset"


def _set_clip_starts(controls: TuningControls, desc: RowDescriptor, delta: int) -> None:
    assert desc.slot is not None
    # Options run keep preset, new preset: Right starts a new one.
    controls.clip_editor.set_starts_preset(desc.slot, delta > 0)


def _apply_clip_starts(
    controls: TuningControls, desc: RowDescriptor, forward: bool, _large: bool
) -> None:
    _set_clip_starts(controls, desc, 1 if forward else -1)


def _jump_clip_starts(controls: TuningControls, desc: RowDescriptor, delta: int) -> None:
    _set_clip_starts(controls, desc, delta)


def _clip_spec(
    label: str,
    format_value: Callable[[TuningViewState, RowDescriptor], str],
    apply_horizontal: FieldMutator,
    available: Callable[[TuningViewState, RowDescriptor], bool],
    *,
    help_title: str,
    help_entries: tuple[tuple[str, str], ...],
    help_description: tuple[str, ...],
    help_mode_entries: tuple[tuple[str, str], ...] | None = None,
    choice: RowChoice | None = None,
    apply_action: Callable[[TuningControls, RowDescriptor], None] | None = None,
    repeatable: bool = False,
    blocked_by_section_lock: bool = True,
    tooltip: Callable[[TuningViewState, RowDescriptor], str] | None = None,
    numeric: NumericEntry | None = None,
    step_time: StepTimeFn | None = None,
) -> RowSpec:
    """One field of the selected strip clip. Edits match the strip's clip keys."""
    return RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label=label,
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=format_value,
        apply_horizontal=apply_horizontal,
        apply_action=apply_action,
        choice=choice,
        available=available,
        repeatable=repeatable,
        help_title=help_title,
        help_entries=help_entries,
        help_description=help_description,
        help_mode_entries=help_mode_entries,
        blocked_by_section_lock=blocked_by_section_lock,
        tooltip=tooltip,
        numeric=numeric,
        step_time=step_time,
    )


def _write_bar_phase(
    controls: TuningControls, _desc: RowDescriptor, value: float
) -> None:
    """Go forward to *value* in one step, as pressing Right that far does."""
    current = controls.session.timeline.bar_phase_offset
    controls.timeline_phase.shift((int(value) - current) % TIMELINE_BAR_PHASE_BEATS)


def _clip_edge_entry(edge: ClipEdge) -> NumericEntry:
    """The selected clip's start or end, typed as M:SS.cc or seconds."""

    def read(controls: TuningControls, desc: RowDescriptor) -> float:
        assert desc.slot is not None
        clip = controls.clip_editor.selected(desc.slot)
        if clip is None:
            return 0.0
        return clip.start if edge == "start" else clip.end

    def limits(controls: TuningControls, desc: RowDescriptor) -> Limits:
        assert desc.slot is not None
        bounds = controls.clip_editor.trim_limits(desc.slot, edge)
        return (None, None) if bounds is None else bounds

    def write(controls: TuningControls, desc: RowDescriptor, value: float) -> None:
        assert desc.slot is not None
        controls.clip_editor.trim_to(desc.slot, edge, value)

    return NumericEntry(
        read=read, write=write, decimals=2, unit="s", clock=True, limits=limits
    )


def _read_clip_opacity(controls: TuningControls, desc: RowDescriptor) -> float:
    assert desc.slot is not None
    clip = controls.clip_editor.selected(desc.slot)
    return 0.0 if clip is None else round(float(clip.level) * 100.0)


_GLIDE_ENTRY = song_length_entry(
    read=lambda c: c.session.timeline.glide,
    write=lambda c, value: set_glide(c.session, value),
    unit=lambda c: c.session.timeline.glide_unit,
    max_seconds=TIMELINE_FADE_SECONDS_MAX,
)
_BAR_PHASE_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.timeline.bar_phase_offset,
    write=_write_bar_phase,
    minimum=0,
    maximum=TIMELINE_BAR_PHASE_BEATS - 1,
)
_CLIP_START_ENTRY = _clip_edge_entry("start")
_CLIP_END_ENTRY = _clip_edge_entry("end")
_CLIP_OPACITY_ENTRY = NumericEntry(
    read=_read_clip_opacity,
    write=lambda c, d, v: c.clip_editor.set_level_pct(d.slot or "", int(v)),
    minimum=clip_level_min_pct(),
    maximum=100,
    unit="%",
)


_STEM_SNAP_LABELS = {"bar": "bar", "marker": "song marker", "any": "any time"}


def stem_snap_display(value: str) -> str:
    return _STEM_SNAP_LABELS[value]


def stem_hold_display(bars: int) -> str:
    return f"{bars} bar" if bars == 1 else f"{bars} bars"


def stem_hold_sec_display(seconds: float) -> str:
    return f"{seconds:g}s"


NO_ROW_FOLLOWS_TOOLTIP = "No visualizer follows its stem"


def _stem_rows_available(state: TuningViewState, _desc: RowDescriptor) -> bool:
    return state.timeline.any_row_follows


def _stem_rows_tooltip(state: TuningViewState, _desc: RowDescriptor) -> str:
    return "" if state.timeline.any_row_follows else NO_ROW_FOLLOWS_TOOLTIP


def _apply_stem_sensitivity(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool
) -> None:
    step = STEM_SENSITIVITY_STEP_LARGE if large else STEM_SENSITIVITY_STEP
    session = controls.session
    set_stem_sensitivity(
        session, session.timeline.stem_sensitivity + (step if forward else -step)
    )


def _apply_stem_hold(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool
) -> None:
    step_stem_hold_bars(controls.session, 1 if forward else -1)


def _jump_stem_hold(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    step_stem_hold_bars(controls.session, delta)


def _apply_stem_hold_sec(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool
) -> None:
    step_stem_hold_sec(controls.session, 1 if forward else -1)


def _jump_stem_hold_sec(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    step_stem_hold_sec(controls.session, delta)


def _apply_stem_snap(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool
) -> None:
    step_stem_snap(controls.session, 1 if forward else -1)


def _jump_stem_snap(
    controls: TuningControls, _desc: RowDescriptor, delta: int
) -> None:
    step_stem_snap(controls.session, delta)


_STEM_SENSITIVITY_ENTRY = NumericEntry(
    read=lambda c, _d: c.session.timeline.stem_sensitivity,
    write=lambda c, _d, v: set_stem_sensitivity(c.session, int(v)),
    minimum=STEM_SENSITIVITY_MIN,
    maximum=STEM_SENSITIVITY_MAX,
    unit="%",
)


SPECS: dict[RowKind, RowSpec] = {
    RowKind.TIMELINE_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Timeline",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Timeline",
        help_description=(
            "Sequences the visualizers across the song with clips, so each one comes in and drops out at set times. A row follows its stem, with clips Cleave places where the stem plays, until it has clips of its own.",
        ),
    ),
    RowKind.TIMELINE_LOCKED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="lock",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_timeline_locked,
        apply_horizontal=_apply_timeline_locked,
        choice=bool_choice(lambda s, _d: s.timeline.locked, lock_text),
        help_title="Timeline Lock",
        help_description=(
            "Protects the timeline from accidental edits, the stem settings included.",
        ),
        blocked_by_section_lock=False,
    ),
    RowKind.TIMELINE_PRESET_NAMES: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="preset names on clips",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_timeline_preset_names,
        apply_horizontal=_apply_timeline_preset_names,
        choice=bool_choice(
            lambda s, _d: s.timeline.show_preset_names, _show_hide_display
        ),
        help_title="Preset Names On Clips",
        help_entries=(
            ("Left/Right", "hide / show"),
        ),
        help_description=(
            "Shows each clip's preset name, or the hooked arrow on a clip that continues the preset before it. When hidden, select a clip to see its preset in the inspector.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_STEM_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Rows that follow their stems",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Rows That Follow Their Stems",
        help_description=(
            "Where Cleave places the clips on every row that follows its stem: a clip where the stem plays, and a gap while it is quiet. A visualizer driven by the full mix gets one clip for the whole song. Between them the visualizers that are on never leave the frame empty.",
            "Rows with their own clips are left alone, and these settings are dimmed when no row follows its stem.",
            "In split the regions wipe, over the transition on Layout > Regions. In stack a visualizer fades by the Hard cuts settings on Visualizer Cuts.",
        ),
    ),
    RowKind.TIMELINE_STEM_SENSITIVITY: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="sensitivity",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda state, _d: f"{state.timeline.stem_sensitivity}%",
        apply_horizontal=_apply_stem_sensitivity,
        numeric=_STEM_SENSITIVITY_ENTRY,
        help_title="Sensitivity",
        help_entries=(
            ("Left/Right", "+/- 1%"),
            ("PgUp/PgDn", "+/- 10%"),
        ),
        help_description=(
            "How little sound counts as a stem playing. Raise it to bring visualizers in for quiet parts, such as a soft vocal or a bass that drops back; lower it so only the louder parts count.",
            "Each stem is judged against its own loudest moments, so a quiet stem is not left out because it is quieter than the drums.",
        ),
        repeatable=True,
        blocked_by_section_lock=True,
        available=_stem_rows_available,
        tooltip=_stem_rows_tooltip,
    ),
    RowKind.TIMELINE_STEM_HOLD_BARS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="hold",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda state, _d: stem_hold_display(state.timeline.stem_hold_bars),
        apply_horizontal=_apply_stem_hold,
        choice=options_choice(
            STEM_HOLD_BARS_CHOICES,
            lambda s, _d: s.timeline.stem_hold_bars,
            stem_hold_display,
            jump=_jump_stem_hold,
        ),
        help_title="Hold",
        help_entries=(("Left/Right", "shorter / longer"),),
        help_description=(
            "How many bars a stem must play, or stay quiet, before its visualizer comes in or goes out. Longer holds give fewer, slower changes and ride over short gaps, such as a breath between vocal lines.",
        ),
        repeatable=True,
        blocked_by_section_lock=True,
        available=_stem_rows_available,
        tooltip=_stem_rows_tooltip,
    ),
    RowKind.TIMELINE_STEM_HOLD_SEC: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="hold",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda state, _d: stem_hold_sec_display(state.timeline.stem_hold_sec),
        apply_horizontal=_apply_stem_hold_sec,
        choice=options_choice(
            STEM_HOLD_SEC_CHOICES,
            lambda s, _d: s.timeline.stem_hold_sec,
            stem_hold_sec_display,
            jump=_jump_stem_hold_sec,
        ),
        help_title="Hold",
        help_entries=(("Left/Right", "shorter / longer"),),
        help_description=(
            "How many seconds a stem must play, or stay quiet, before its visualizer comes in or goes out. Longer holds give fewer, slower changes and ride over short gaps, such as a breath between vocal lines.",
            "The hold counts in seconds while visualizers change at any time, or when the song has no bars to count.",
        ),
        repeatable=True,
        blocked_by_section_lock=True,
        available=_stem_rows_available,
        tooltip=_stem_rows_tooltip,
    ),
    RowKind.TIMELINE_STEM_SNAP: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="change on",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda state, _d: stem_snap_display(state.timeline.stem_snap),
        apply_horizontal=_apply_stem_snap,
        choice=options_choice(
            STEM_SNAPS,
            lambda s, _d: s.timeline.stem_snap,
            stem_snap_display,
            jump=_jump_stem_snap,
        ),
        help_title="Change On",
        help_entries=(("Left/Right", "bar / song marker / any time"),),
        help_mode_entries=(
            ("bar", "a visualizer can come in or go out on any bar, once its stem has held for the hold length in bars."),
            ("song marker", "visualizers change only at song markers: each visualizer shows for a whole section when its stem plays for most of it. With no song markers, visualizers change on the bar."),
            ("any time", "a visualizer comes in or goes out as soon as its stem has held for the hold length in seconds, without waiting for a bar. Use it when the song has no steady beat, or its bars were not found."),
        ),
        help_description=(
            "Where visualizers may come in or go out.",
        ),
        repeatable=True,
        blocked_by_section_lock=True,
        available=_stem_rows_available,
        tooltip=_stem_rows_tooltip,
    ),
    RowKind.TIMELINE_GENERATE: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Generate timeline…",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_apply_timeline_generate,
        fit_strategy=FitStrategy.NONE,
        help_title="Generate Timeline",
        help_entries=(("Enter", "open generate dialog"),),
        help_description=(
            "Builds a complete timeline from the settings in a dialog, replacing the current clips. Each section is arranged for its song marker's type and intensity.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_SET_VISUALIZER_CUTS: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Set visualizer cuts…",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_apply_timeline_set_visualizer_cuts,
        fit_strategy=FitStrategy.NONE,
        help_title="Set Visualizer Cuts",
        help_entries=(("Enter", "open set visualizer cuts dialog"),),
        help_description=(
            "Sets the cut type on many clips in one go.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_FILL_ALL_ROWS: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Fill all rows…",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_runs_command("timeline.fill_all_rows"),
        fit_strategy=FitStrategy.NONE,
        help_title="Fill All Rows",
        help_entries=(("Enter", "open fill dialog"),),
        help_description=(
            "Fills every visualizer's row at once: with clips from its stem, with one clip for the whole song, or with nothing. A visualizer that is off stays off, and text layers are left alone.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_ROW_ON_SCREEN: on_screen_row_spec(_row_on_screen),
    RowKind.TIMELINE_ROW_CLIPS: RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label="clips",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_row_clips,
        navigable=False,
    ),
    RowKind.TIMELINE_ROW_FOLLOW: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Follow stem",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_runs_command("timeline.row.follow"),
        fit_strategy=FitStrategy.NONE,
        help_title="Follow Stem",
        help_entries=(("Enter", "follow the stem / keep the clips"),),
        help_description=(
            "Cleave places the row's clips where the layer's stem plays, and moves them when a stem setting changes. It asks before replacing clips of your own.",
            "Keep as my own does the reverse: the clips stay where they are and no longer move by themselves.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_ROW_WHOLE_SONG: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Fill whole song",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_runs_command("timeline.row.whole_song"),
        fit_strategy=FitStrategy.NONE,
        help_title="Fill Whole Song",
        help_entries=(("Enter", "fill the row with one clip"),),
        help_description=(
            "Gives the row one clip for the whole song, so the layer plays throughout. It asks before replacing the clips there.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_ROW_CLEAR: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Clear row…",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_runs_command("timeline.row.clear"),
        fit_strategy=FitStrategy.NONE,
        help_title="Clear Row",
        help_entries=(("Enter", "ask, then remove every clip"),),
        help_description=(
            "Removes every clip on the row, so the layer does not show until you add some. A row that followed its stem stops following it.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_BEAT_BAR_GRID_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="beat / bar grid",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Beat / Bar Grid",
        help_description=(
            "The beat and bar grid detected by Beat This!, used to snap clips and song markers.",
        ),
    ),
    RowKind.TIMELINE_SNAPPING_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Snapping",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Snapping",
        help_description=(
            "What clips and song markers land on as you place or drag them.",
        ),
    ),
    RowKind.TIMELINE_BAR_PHASE_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Bar phase",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Bar Phase",
        help_description=(
            "Moves the detected bars when the downbeat is wrong, and chooses which clip edges move with them.",
        ),
    ),
    RowKind.TIMELINE_BAR_PHASE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="bar phase",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_timeline_bar_phase,
        apply_horizontal=_apply_timeline_bar_phase,
        numeric=_BAR_PHASE_ENTRY,
        help_title="Bar Phase",
        help_entries=(
            ("Left/Right", "move the bars -1 / +1 beat"),
        ),
        help_description=(
            "Shifts the bar grid by one beat, to fix a downbeat detected in the wrong place. Clip edges on a beat or a bar move with it, on the layers bar phase moves chooses; any other edge stays exactly where it is, unless move off-grid edges is on. While move clips with markers is on, an edge on a song marker stays with its marker: use Snap song markers afterwards to take both to the new bars.",
        ),
        repeatable=True,
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_BAR_PHASE_MOVES: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="bar phase moves",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_timeline_bar_phase_moves,
        apply_horizontal=_apply_timeline_bar_phase_moves,
        choice=options_choice(
            TIMELINE_BAR_PHASE_MOVES_OPTIONS,
            lambda s, _d: s.timeline.bar_phase_moves,
            timeline_bar_phase_moves_display,
        ),
        help_title="Bar Phase Moves",
        help_entries=(("Left/Right", "nothing / visualizers / all layers"),),
        help_description=(
            "Which layers' clips move when you change the bar phase. visualizers leaves text and cards alone, since words usually follow the singing; all layers moves their clips too. Visualizers that follow their stems always keep up with the bars, whatever you choose.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_BAR_PHASE_OFF_GRID: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="move off-grid edges",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_timeline_bar_phase_off_grid,
        apply_horizontal=_apply_timeline_bar_phase_off_grid,
        choice=bool_choice(
            lambda s, _d: s.timeline.bar_phase_moves_off_grid, _on_off_display
        ),
        available=lambda s, _d: s.timeline.bar_phase_moves != "nothing",
        help_title="Move Off-Grid Edges",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Whether clip edges that are not on a beat or a bar move with the bar phase too. They move by the same number of beats and keep their place between them, so an edge halfway between two beats stays halfway. Off leaves them exactly where they are. Follows the layers chosen in bar phase moves.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_BAR_GRID: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="bar grid",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_timeline_bar_grid,
        apply_horizontal=_apply_timeline_bar_grid,
        choice=bool_choice(lambda s, _d: s.timeline.show_bar_grid, _show_hide_display),
        help_title="Bar Grid",
        help_entries=(
            ("Left/Right", "hide / show"),
        ),
        help_description=(
            "Draws the detected bars over the timeline strip, with bar numbers under the time ruler. Zoom in to see beats. Gaps are stretches where no beat was found, such as a beatless intro.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_PLACEMENT_SNAP: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="placement snap",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_timeline_placement_snap,
        apply_horizontal=_apply_timeline_placement_snap,
        choice=options_choice(TIMELINE_PLACEMENT_SNAP_OPTIONS, lambda s, _d: s.timeline.placement_snap),
        help_title="Placement Snap",
        help_entries=(("Left/Right", "choose off / beat / bar"),),
        help_description=(
            "Snaps song markers and clips to the nearest beat or bar as you place or drag them. Turn it off if beat detection has gone wrong for this song. G on the timeline turns snap off and on, and holding Alt while you drag a clip or song marker ignores it.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_MARKER_SNAP: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="snap to song markers",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_timeline_marker_snap,
        apply_horizontal=_apply_timeline_marker_snap,
        choice=bool_choice(lambda s, _d: s.timeline.marker_snap, _on_off_display),
        help_title="Marker Snap",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "When you drag a clip, or one of its edges, close to a song marker, it lands on the marker, even one off the beat. Works with placement snap or on its own.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_MARKERS_MOVE_CLIPS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="move clips with markers",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_timeline_markers_move_clips,
        apply_horizontal=_apply_timeline_markers_move_clips,
        choice=bool_choice(
            lambda s, _d: s.timeline.markers_move_clips, _on_off_display
        ),
        help_title="Move Clips With Markers",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "When you drag a song marker, type a new time for it, or use Snap song markers, clip edges sitting on it move with it, on every layer: visualizers, text, and cards. An edge stops where its clip would get too short or reach the next clip, and under Snap song markers it stays where it was instead. Off moves only the markers.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_SNAP_CLIPS: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Snap clips…",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_apply_timeline_snap_clips,
        fit_strategy=FitStrategy.NONE,
        help_title="Snap Clips",
        help_entries=(("Enter", "open snap dialog"),),
        help_description=(
            "Moves the clip edges of the layers you tick, visualizers and text alike, to the nearest beat or bar, or onto nearby song markers. No clip is ever removed.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_SNAP_SONG_MARKERS: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Snap song markers…",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_apply_timeline_snap_song_markers,
        fit_strategy=FitStrategy.NONE,
        help_title="Snap Song Markers",
        help_entries=(("Enter", "open snap dialog"),),
        help_description=(
            "Moves existing song markers to the nearest beat or bar, with the clip edges sitting on them unless move clips with markers is off.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_CUTS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="visualizer cuts",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Visualizer Cuts",
        help_description=(
            "Fade lengths at clip edges, set separately for hard and soft cuts. A visualizer that follows its stem uses the hard cut fades. In split the regions wipe on the cut instead, over the transition on Layout > Regions, so the fades play only on placed visualizers and are dimmed when there are none.",
        ),
    ),
    RowKind.TIMELINE_HARD_CUTS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Hard cuts",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Hard Cuts",
        help_description=(
            "The fades at clip edges with a hard cut.",
        ),
    ),
    RowKind.TIMELINE_SOFT_CUTS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Soft cuts",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Soft Cuts",
        help_description=(
            "The fades at clip edges with a soft cut.",
        ),
    ),
    RowKind.TIMELINE_GLIDE_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Glide",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Glide",
        help_description=(
            "How a visualizer moves from one opacity to another where two of its clips touch.",
        ),
    ),
    RowKind.TIMELINE_HARD_CUTS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_timeline_hard_cut_fades_enabled,
        apply_horizontal=_apply_timeline_hard_cut_fades_enabled,
        choice=bool_choice(lambda s, _d: s.timeline.hard_cut_fades.enabled),
        help_title="Hard Cuts",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Applies a fade at hard-cut clip edges, and where a visualizer that follows its stem comes in or goes out. Off makes them instant.",
        ),
        repeatable=True,
        blocked_by_section_lock=True,
        available=_clip_fades_available,
    ),
    RowKind.TIMELINE_HARD_CUT_FADE_UNIT: _cut_fade_unit_row("hard"),
    RowKind.TIMELINE_HARD_CUT_FADE_IN: _cut_fade_row("hard", "fade_in"),
    RowKind.TIMELINE_HARD_CUT_FADE_OUT: _cut_fade_row("hard", "fade_out"),
    RowKind.TIMELINE_HARD_CUT_CROSSFADE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="shift for crossfade",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_timeline_hard_cut_crossfade,
        apply_horizontal=_apply_timeline_hard_cut_crossfade,
        choice=bool_choice(lambda s, _d: s.timeline.hard_cut_fades.crossfade, timeline_crossfade_display),
        help_title="Hard Cut Shift For Crossfade",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Centres each fade on the clip edge rather than starting or ending it there, so outgoing and incoming visualizers crossfade.",
        ),
        repeatable=True,
        blocked_by_section_lock=True,
        available=_clip_fades_available,
    ),
    RowKind.TIMELINE_SOFT_CUTS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_timeline_soft_cut_fades_enabled,
        apply_horizontal=_apply_timeline_soft_cut_fades_enabled,
        choice=bool_choice(lambda s, _d: s.timeline.soft_cut_fades.enabled),
        help_title="Soft Cuts",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Applies a fade at soft-cut clip edges. Off makes them instant.",
        ),
        repeatable=True,
        blocked_by_section_lock=True,
        available=_clip_fades_available,
    ),
    RowKind.TIMELINE_SOFT_CUT_FADE_UNIT: _cut_fade_unit_row("soft"),
    RowKind.TIMELINE_SOFT_CUT_FADE_IN: _cut_fade_row("soft", "fade_in"),
    RowKind.TIMELINE_SOFT_CUT_FADE_OUT: _cut_fade_row("soft", "fade_out"),
    RowKind.TIMELINE_GLIDE_UNIT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="length in",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda s, _d: song_length_unit_display(s.timeline.glide_unit),
        apply_horizontal=lambda c, d, forward, _large: _jump_timeline_glide_unit(
            c, d, 1 if forward else -1
        ),
        choice=options_choice(
            SONG_LENGTH_UNITS,
            lambda s, _d: s.timeline.glide_unit,
            song_length_unit_display,
            jump=_jump_timeline_glide_unit,
        ),
        help_title="Glide In",
        help_entries=(("Left/Right", "beats / bars / time"),),
        help_description=(
            "What the glide is counted in. beats and bars follow the song's tempo, so a glide keeps time with the music; time sets it in seconds. Switching keeps the length as close as it can.",
        ),
        repeatable=True,
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_GLIDE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="length",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_timeline_glide,
        apply_horizontal=_apply_timeline_glide,
        numeric=_GLIDE_ENTRY,
        help_title="Glide",
        help_entries=_LENGTH_HELP_ENTRIES,
        help_description=(
            f"How long a visualizer takes to change opacity between two clips that touch: {_LENGTH_CHOICES}. A rise ends at the edge, so a drop still lands on its marker, and a fall starts there. Whatever the cut type; 0 changes at once. Fades still apply where a visualizer comes in or goes out.",
        ),
        repeatable=True,
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_SOFT_CUT_CROSSFADE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="shift for crossfade",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_timeline_soft_cut_crossfade,
        apply_horizontal=_apply_timeline_soft_cut_crossfade,
        choice=bool_choice(lambda s, _d: s.timeline.soft_cut_fades.crossfade, timeline_crossfade_display),
        help_title="Soft Cut Shift For Crossfade",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Centres each fade on the clip edge rather than starting or ending it there, so outgoing and incoming visualizers crossfade.",
        ),
        repeatable=True,
        blocked_by_section_lock=True,
        available=_clip_fades_available,
    ),
    RowKind.SONG_MARKERS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="song markers",
        present_style=RowPresentStyle.HEADING,
        format_value=_format_song_markers_count,
        fit_strategy=FitStrategy.NONE,
        help_title="Song Markers",
        help_description=(
            "Markers for the song's structure, such as drops, breakdowns, and builds. Ctrl+Enter drops one at the playhead.",
            "A marker starts a section that runs to the next marker. Its type says how Generate timeline arranges that section, and its intensity how calm or intense it is:",
        ),
        help_mode_entries=SONG_MARKER_TYPE_HELP_ENTRIES + SONG_INTENSITY_HELP_ENTRIES,
    ),
    RowKind.SONG_MARKER_ITEM: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="",
        present_style=RowPresentStyle.LIST_ITEM,
        format_label=_format_song_marker_time,
        format_value=_format_song_marker_type,
        nav_buttons=(
            RowNavButton(DELETE_GLYPH, _always_available, _delete_song_marker),
        ),
        apply_horizontal=_apply_song_marker_type,
        apply_action=_apply_song_marker_item,
        click_action=_apply_song_marker_item,
        double_click_action=_edit_song_marker_time,
        choice=options_choice(
            SONG_MARKER_TYPES,
            _song_marker_type,
            song_marker_type_display,
            jump=_jump_song_marker_type,
        ),
        second_choice=options_choice(
            SONG_INTENSITIES,
            _song_marker_intensity,
            str,
            jump=_jump_song_marker_intensity,
        ),
        fit_strategy=FitStrategy.NONE,
        help_title="Song Marker",
        help_entries=(
            ("Left/Right", "choose marker type"),
            ("I", "choose intensity"),
            ("Enter", "seek to marker"),
            ("Delete", "remove marker"),
        ),
        help_description=(
            "A marker's time, type, and intensity. Click the time to go there. Double-click it to type a new one, as M:SS or seconds, between the markers either side, or drag the marker on the timeline strip. Clip edges on it move too, unless move clips with markers is off on Beat / Bar Grid. The marker at the start of the song cannot move.",
            "The type says what Generate timeline does there:",
        ),
        help_mode_entries=SONG_MARKER_TYPE_HELP_ENTRIES,
        blocked_by_section_lock=True,
    ),
    RowKind.TIMELINE_CLIP_PRESET_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Preset",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Preset",
        help_description=(
            "What plays during the clip.",
        ),
    ),
    RowKind.TIMELINE_CLIP_TIMING_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Timing",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Timing",
        help_description=(
            "Where the clip starts and ends.",
        ),
    ),
    RowKind.TIMELINE_CLIP_CUTS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Cuts",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Cuts",
        help_description=(
            "How the layer comes in and goes out at the clip's edges.",
        ),
    ),
    RowKind.TIMELINE_CLIP_MIX_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Mix",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Mix",
        help_description=(
            "How the clip is laid over the visualizers below it.",
        ),
    ),
    RowKind.TIMELINE_CLIP_PRESET: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="preset",
        present_style=RowPresentStyle.PATH_ICON,
        format_value=_format_clip_preset,
        format_position=_format_clip_preset_position,
        format_markers=_clip_preset_markers,
        marker_tags=_clip_preset_tags,
        marker_blacklist=_clip_preset_blacklist,
        tooltip=_clip_preset_tooltip,
        apply_horizontal=_apply_clip_preset,
        apply_action=_browse_clip_preset,
        activate_on_double_click=True,
        available=_clip_preset_available,
        fit_strategy=FitStrategy.NONE,
        blocked_by_section_lock=True,
        help_title="Clip Preset",
        help_entries=(
            ("Left/Right", "pick another preset"),
            ("Enter", "choose a preset in the browser"),
            ("F", "favourite / unfavourite preset"),
            ("B", "blacklist / unblacklist preset"),
            ("T", "tag preset (tagging favourites it)"),
        ),
        help_description=(
            "The preset playing during this clip. Enter or a double-click opens the preset browser at the preset's folder, to replace it with any preset. On projectM, it opens the layer's Milkdrop Preset page instead.",
            "Timeline clip: the clip's own preset. Left/Right picks another from the layer's preset folder. A clip that continues the clip before it shows that clip's preset after an arrow.",
            "Timer: the preset the timer plays as the clip starts, and its place in the preset list. Replacing it replaces that preset list entry.",
            "Never: the layer's own preset, on every clip. Left/Right steps through its folder.",
            "projectM: projectM picks from the preset list as it plays.",
            "Markers after the label show the preset's curation status:",
        ),
        help_mode_entries=PRESET_LIST_MARKER_HELP_ENTRIES,
    ),
    RowKind.TIMELINE_CLIP_STARTS: _clip_spec(
        "at clip start",
        _clip_field_text_from(_clip_starts, _clip_starts_display),
        _apply_clip_starts,
        _clip_starts_available,
        choice=options_choice(
            (False, True),
            _clip_starts,
            _clip_starts_display,
            jump=_jump_clip_starts,
        ),
        help_title="At Clip Start",
        help_entries=(("Left/Right", "keep preset / new preset"),),
        help_description=(
            "What the preset does where the clip starts: new preset starts a preset of the clip's own, and keep preset carries on the preset of the clip it touches before it. A split clip takes the next spare preset, or carries on when there is none. Only a clip touching the one before can carry on: after a gap, a clip always starts a new preset.",
        ),
    ),
    RowKind.TIMELINE_CLIP_START: _clip_spec(
        "start",
        _format_clip_start,
        _clip_trim_row("start"),
        _clip_edits_available,
        numeric=_CLIP_START_ENTRY,
        step_time=clip_step_time,
        repeatable=True,
        help_title="Clip Start",
        help_entries=(
            ("Left/Right", "trim by one snap step, faster the longer you hold"),
            ("PgUp/PgDn", "trim by one bar"),
        ),
        help_description=(
            "Where the clip begins. It cannot pass the previous clip; where the two touch, moving it rolls the shared edit point. Steps follow Placement Snap.",
        ),
    ),
    RowKind.TIMELINE_CLIP_END: _clip_spec(
        "end",
        _format_clip_end,
        _clip_trim_row("end"),
        _clip_edits_available,
        numeric=_CLIP_END_ENTRY,
        step_time=clip_step_time,
        repeatable=True,
        help_title="Clip End",
        help_entries=(
            ("Left/Right", "trim by one snap step, faster the longer you hold"),
            ("PgUp/PgDn", "trim by one bar"),
        ),
        help_description=(
            "Where the clip ends. It cannot pass the next clip; where the two touch, moving it rolls the shared edit point. Steps follow Placement Snap.",
        ),
    ),
    RowKind.TIMELINE_CLIP_OPACITY: _clip_spec(
        "opacity",
        _format_clip_opacity,
        _apply_clip_opacity,
        _clip_edits_available,
        numeric=_CLIP_OPACITY_ENTRY,
        repeatable=True,
        help_title="Clip Opacity",
        help_entries=(
            ("Left/Right", "1% step"),
            ("PgUp/PgDn", "10% step"),
        ),
        help_description=(
            "Opacity for this clip, multiplied with the layer's own opacity.",
        ),
    ),
    RowKind.TIMELINE_CLIP_BLEND: _clip_spec(
        "blend",
        _clip_field_text(_clip_blend, _blend_display, mixed="blend"),
        _apply_clip_blend,
        _clip_edits_available,
        choice=options_choice(
            _BLEND_OPTIONS,
            _clip_field(_clip_blend),
            _blend_display,
            jump=_jump_clip_blend,
        ),
        help_title="Clip Blend",
        help_entries=(("Left/Right", "choose blend mode"),),
        help_description=(
            "Blend mode for this clip. Layer uses the layer's own blend mode.",
        ),
        help_mode_entries=(
            ("layer", "uses the blend mode of the layer."),
            *BLEND_MODE_HELP_ENTRIES,
        ),
    ),
    RowKind.TIMELINE_CLIP_CUT_IN: _clip_spec(
        "cut in",
        _clip_field_text(_clip_cut_in, mixed="cut_in"),
        _apply_clip_cut_in,
        _clip_edits_available,
        choice=options_choice(
            CUT_TYPES,
            _clip_field(_clip_cut_in),
            jump=_jump_clip_cut_in,
        ),
        help_title="Clip Cut In",
        help_entries=(("Left/Right", "choose none / hard / soft"),),
        help_description=(
            "The transition into this clip. Fade lengths are set in Timeline > Visualizer Cuts; in split the regions wipe instead, except on a placed visualizer.",
        ),
    ),
    RowKind.TIMELINE_CLIP_CUT_OUT: _clip_spec(
        "cut out",
        _clip_field_text(_clip_cut_out, mixed="cut_out"),
        _apply_clip_cut_out,
        _clip_cut_out_available,
        choice=options_choice(
            CUT_TYPES,
            _clip_field(_clip_cut_out),
            jump=_jump_clip_cut_out,
        ),
        help_title="Clip Cut Out",
        help_entries=(("Left/Right", "choose none / hard / soft"),),
        help_description=(
            "The transition out of this clip. Not available when the clip runs straight into the next one (use that clip's Cut in) or to the end of the song. Fade lengths are set in Timeline > Visualizer Cuts; in split the regions wipe instead, except on a placed visualizer.",
        ),
    ),
}
