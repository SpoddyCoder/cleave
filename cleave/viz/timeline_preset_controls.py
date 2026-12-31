"""The Generate timeline dialog and its clear+apply orchestration."""

from __future__ import annotations

import random
import traceback
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace

from cleave.signals import Signals
from cleave.timeline import (
    TimelineLane,
    copy_lane,
    empty_lane,
    shift_bars_by_beats,
    snap_lane_to_beats,
    snap_time_to_beats,
)
from cleave.config_schema.layers import (
    SOFT_CUT_DURATION_MAX,
    SOFT_CUT_DURATION_MIN,
    preset_switching_mode_for_trigger,
)
from cleave.config_schema.timeline import (
    DEFAULT_TIMELINE_FADE_UNIT,
    DEFAULT_TIMELINE_SOFT_FADE_IN,
)
from cleave.song_markers import SongMarker, resolve_sections
from cleave.timeline_presets.plan import song_phrase_starts
from cleave.timeline_presets.shapes import section_parts
from cleave.timeline_presets.lanes import compose_stack_timeline
from cleave.timeline_presets.layer_setup import (
    FULL_OPACITY_PCT,
    KEEP_SWITCHING,
    TIMELINE_PRESET_OPACITY_OPTIONS,
    TIMELINE_PRESET_SWITCHING_OPTIONS,
    TimelinePresetSwitching,
    opacity_display,
    preset_switching_display,
    timer_durations,
)
from cleave.timeline_presets.split_arrange import compose_split_timeline
from cleave.song_length import song_length_seconds
from cleave.timeline_presets.mask_options import (
    KEEP,
    TIMELINE_PRESET_MASK_CHANGES_OPTIONS,
    TIMELINE_PRESET_MASK_PATTERN_OPTIONS,
    timeline_preset_mask_changes_display,
    timeline_preset_mask_pattern_display,
)
from cleave.timeline_presets.mode import (
    TIMELINE_PRESET_MODE_OPTIONS,
    timeline_preset_mode_display,
)
from cleave.timeline_presets.cue_snap import (
    TIMELINE_PRESET_CUE_SNAP_OPTIONS,
    timeline_preset_cue_snap_display,
)
from cleave.timeline_presets.density import (
    TIMELINE_PRESET_DENSITY_OPTIONS,
    density_bias_for,
    timeline_preset_density_display,
)
from cleave.timeline_presets.frame_fill import (
    TIMELINE_PRESET_FRAME_FILL_OPTIONS,
    timeline_preset_frame_fill_display,
)
from cleave.timeline_presets.repopulate import (
    DEFAULT_TIMELINE_PRESET_REPOPULATE,
    ENOUGH_FAVOURITES,
    KEEP_LIST_REPOPULATES,
    TIMELINE_PRESET_DIRECTORY_OPTIONS,
    TIMELINE_PRESET_REPOPULATE_OPTIONS,
    TimelinePresetDirectory,
    TimelinePresetRepopulate,
    default_timeline_preset_directory,
    timeline_preset_directory_display,
    timeline_preset_repopulate_display,
)
from cleave.timeline_presets.timeline_cuts import (
    TimelinePresetTimelineCuts,
    timeline_cuts_current,
    timeline_cuts_given,
    timeline_cuts_offered,
    timeline_preset_timeline_cuts_display,
)
from cleave.viz.modal import (
    FormField,
    FormSpec,
    FormValues,
    ModalHost,
)
from cleave.viz.row_lanes import give_own_clips
from cleave.viz.session import TuningSession
from cleave.viz.split_group import set_split_screen
from cleave.viz.timeline_clip_edits import row_clips
from cleave.cut_types import CutType
from cleave.viz.timeline_cut_controls import (
    apply_cut_to_lanes,
    centre_soft_fades,
    cut_fades_info,
    soft_fades_off_centre,
    turn_on_cut_fades,
)
from cleave.viz.clip_presets import clips_lock_reason, layers_label
from cleave.viz.edit_history import EditHistory, EditSnapshot
from cleave.viz.preset_list_populate import generate_slots
from cleave.viz.take_waits import waits_for_take

_GENERATE_TITLE = "Generate timeline"
# Generate dialog sections, in order: switching decides whether the presets
# fields show, and those decide whether frame fill (layer density) does.
_ARRANGEMENT_SECTION = "Arrangement"
_SWITCHING_SECTION = "Switching"
_PRESETS_SECTION = "Presets"
_LAYER_DENSITY_SECTION = "Visualizer density"
_CLIP_TIMING_SECTION = "Clip timing"

_GENERATE_HELP = (
    "Builds a new timeline from these settings, replacing the current clips. Each visualizer it arranges then has its own clips, so it no longer follows its stem. Arrangement decides which visualizers play when, Visualizer density how many play, how much of the frame they cover, and how bright, Presets which presets the visualizers play, Switching what happens at each clip edge, and Timing lines the clip edges up with the grid and song markers. Each visualizer whose presets change on each clip gets a preset for every new clip, dealt from its preset list.",
    "Each section is arranged to suit its song marker's type and intensity: how many visualizers play, which one leads, how bright each is, and how often presets change. Back-to-back markers of one type make one longer section, such as a build that rises across all of them. Settings are kept for the rest of the session.",
    "In a split screen timeline every change of visualizers is a wipe. Two or more visualizers are on, though a calm section can drop to one, every song marker changes them, and between markers they change as often as the section's intensity asks.",
    "opacity, preset switching, preset folder, and preset list change the same settings on each visualizer's own pages, so the plan shows as planned. keep current leaves them as they are. Ctrl+Z undoes the changes with the rest of Generate. A locked visualizer keeps its clips, so unlock every visualizer it arranges first.",
    "Placed visualizers are left out, and in a layered timeline those above the Post-FX line are too: the arrangement treats every visualizer as a full picture. As split screen, it arranges only the visualizers in the split screen. One left out keeps its clips, presets, and settings, and goes on following its stem if it does now.",
)
_NONE_TO_ARRANGE = (
    "Every visualizer is placed or above the Post-FX line, so Generate has none to arrange"
)
_NONE_IN_SPLIT = "No visualizer is in the split screen, so Generate has none to arrange"
_DENSITY_HELP = (
    "How many visualizers tend to play at once: sparse favours solos, dense keeps more of the stack in.",
)
_FRAME_FILL_HELP = (
    "How much of the frame the visualizers' new presets cover together. Several presets that each fill the frame wash out when they stack, so Generate picks a fuller one for the visualizer that leads and mostly black ones for the visualizers around it.",
    "It chooses among the presets in each visualizer's folder, so a folder where every preset fills the frame still gives full ones. Presets Cleave did not come with count as medium. Shown only when arranging as layered and some visualizer takes shuffled presets from a folder.",
)
_FRAME_FILL_OPTION_HELP = {
    "airy": "the most black. The leading visualizer fills part of the frame at most, even in a chorus or drop.",
    "balanced": "the leading visualizer fills part of the frame, and may fill all of it in a chorus or drop.",
    "full": "the leading visualizer may fill the frame anywhere, and intense sections may add a second visualizer that fills part of it.",
    "anything": "any preset on any visualizer, however full.",
}
_CUE_SNAP_HELP = ("Moves the edges of every generated clip onto the beat or bar grid.",)
_CUE_SNAP_OPTION_HELP = {
    "none": "keep the generated clip times.",
    "beats": "move each clip edge to the nearest beat.",
    "bars": "move each clip edge to the nearest bar.",
}
_TIMELINE_CUTS_HELP = (
    "The cut type each generated clip edge gets. Fade lengths for each type come from Timeline > Visualizer Cuts, and Generate turns on the types it uses there. For soft cuts it also turns on shift for crossfade, so a visualizer is half in as its stem comes in. The fades play only with split screen off: with it on the regions wipe on the cut instead.",
    "Every cut type but none also sets how visualizers change preset by themselves. all soft and by song marker turn projectM's hard cuts off on visualizers set to projectM, and gives a soft cut length of 0s the Visualizer Cuts soft fade in, so projectM and timer switches and touching clips blend. mostly soft does the same, but turns projectM's hard cuts on, so projectM still cuts hard on strong beats. all hard turns projectM's hard cuts on and sets soft cut length to 0s on projectM and timer visualizers.",
)
_TIMELINE_CUTS_OPTION_HELP = {
    "none": "keep the cut each clip edge was made with.",
    "all soft": "every clip edge is a soft cut.",
    "by song marker": "hard cuts on song markers, soft cuts elsewhere. Offered only when the song has song markers.",
    "mostly soft": "hard cuts where the music moves on to a new phrase (every 4 or 8 bars, and on song markers), soft cuts elsewhere.",
    "all hard": "every clip edge is a hard cut.",
}
_PRESET_LIST_HELP = (
    "The visualizer's Preset List, on each visualizer whose presets switch after Generate. On a timeline clip visualizer it is dealt onto the new clips in order; one on a timer or projectM plays through it. Shown only when there is such a visualizer.",
    "The two use current list choices are offered only when a visualizer has presets in its list.",
)
_PRESET_LIST_OPTION_HELP = {
    "directory random": "a new list from the folder, shuffled.",
    "directory sequential": "a new list from the folder, in order.",
    "keep": "the visualizer's own presets, starting again from the top when there are more clips than presets; an empty list gets a new shuffled one.",
    "top up": "the visualizer's own presets, then new ones from the folder for the clips left over (or, on a timer or projectM visualizer, as many more as the song needs); an empty list gets a new shuffled one.",
}
SHIPPED_FAVOURITES_HINT = (
    "For better presets, import Cleave's: Presets > Import Cleave favourites"
)
_DIRECTORY_HELP = (
    "The folder each visualizer's new presets come from, whenever preset list gives a visualizer new presets: a new list, a top up, or an empty list. Every visualizer gets its own folder, picked at random, and keeps it as its preset directory afterwards. A small folder is as likely as a big one, so a visualizer may repeat a few presets.",
    "Presets you tagged utility, such as equalizers and scopes, are left out. Under current directory, a visualizer whose folder or tag holds nothing else still gets them.",
    "A visualizer that keeps its list as it is keeps its folder too. Shown only when some visualizer switches presets.",
    f"It starts on my favourites once you have {ENOUGH_FAVOURITES} favourites Cleave can use (in your presets folder, not blacklisted, and not tagged utility), and on anywhere in the library until then. Your own choice is kept until you close Cleave.",
)
_DIRECTORY_OPTION_HELP = {
    "library": "any folder in the whole library that holds presets, however deep.",
    "favourites": f"All favourites, or one of your favourite tags that holds at least {ENOUGH_FAVOURITES} presets Cleave can use. Offered once you have a favourite it can use.",
    "current": "the folder each visualizer uses now, or any folder below it that holds presets, each as likely as the others. A visualizer whose folder holds only subfolders always gets one of them. A visualizer browsing a favourites collection keeps it.",
}
_MODE_HELP = (
    "How the arrangement brings visualizers in and out. Either way it follows the song: a visualizer comes in as its stem does and stays off while the stem is silent, overlaps build where the song is fullest, and the busiest visualizer leads. That needs the song's audio analysis; without it, visualizers take turns.",
)
_MODE_OPTION_HELP = {
    "stack": (
        "clips bring whole visualizers in and out, at the opacity each section calls "
        "for; turns split screen off."
    ),
    "split": (
        "visualizers wipe in and out of their regions, at every song marker and as "
        "often as each section's intensity asks; turns split screen on."
    ),
}
_MASK_PATTERN_HELP = (
    "The Split Screen page's pattern, which shapes the regions and how they wipe.",
)
_MASK_PATTERN_OPTION_HELP = {
    "keep": "the pattern the Split Screen page has now.",
    "strips": "vertical strips that slide to make room.",
    "bars": "horizontal bars that slide to make room.",
    "radial": "equal slices around the centre that turn to make room.",
    "checker": "a checkerboard that dissolves from one layout to the next.",
    "plasma": "flowing blobs that dissolve from one layout to the next.",
}
_MASK_CHANGES_HELP = (
    "How often visualizers come and go between song markers. The section's intensity sets the pace, calm sections slower and intense ones faster; this sets how long the frame holds still between wipes. Markers always change, and so do the music's big moments, such as a stem coming in. Each change waits for the last wipe to finish, so a long Split Screen transition spaces them out.",
)
_MASK_CHANGES_OPTION_HELP = {
    "fewer": "long holds, so each wipe stands out: eight bars or more when very calm, a bar or two when very intense.",
    "normal": "holds of two or three bars when very calm, down to a beat or two when intense.",
    "more": "short holds: a bar or two when very calm, and almost none when intense.",
}
_OPACITY_HELP = (
    "The visualizer's opacity on the Mixer, which multiplies the opacity of its clips.",
)
_OPACITY_OPTION_HELP = {
    True: "the brightness Generate plans shows as planned.",
    False: "visualizers below 100% look dimmer than planned.",
}
_PRESET_SWITCHING_HELP = (
    "The visualizer's Milkdrop Preset > preset switching. With timeline clip, Generate plans a new preset at song markers and every few bars.",
)
_PRESET_SWITCHING_OPTION_HELP: dict[TimelinePresetSwitching, str] = {
    "timeline": "every visualizer plays the planned preset changes.",
    "projectm": "projectM switches every visualizer's presets with its own timing, so no preset changes are planned.",
    "timer": "every visualizer switches on its own timer, a whole number of bars long, so the visualizers seldom switch together. Denser timelines get shorter timers.",
    "keep": "each visualizer keeps its switching and its timer; only visualizers already set to timeline clip get planned preset changes.",
}


def _choice_field(
    field_id: str,
    label: str,
    options: Sequence[object],
    current: object,
    display: Callable[..., str],
    *,
    help: tuple[str, ...] = (),
    option_help: Mapping[object, str] | None = None,
    section: str | None = None,
    visible: Callable[[FormValues], bool] | None = None,
    vertical: bool = False,
    combo: bool = False,
) -> FormField:
    return FormField(
        field_id,
        label,
        tuple(display(option) for option in options),
        options.index(current),
        help=help,
        option_help=()
        if option_help is None
        else tuple(option_help[option] for option in options),
        section=section,
        visible=visible,
        vertical=vertical,
        combo=combo,
    )


def _split_mode(values: FormValues) -> bool:
    """Whether the draft dialog arranges as split screen."""
    return TIMELINE_PRESET_MODE_OPTIONS[values["mode"]] == "split"


def _clips_label(count: int) -> str:
    return "1 clip" if count == 1 else f"{count} clips"


class TimelinePresetController:
    """Prompt for and apply procedural timeline presets from the tuning panel."""

    def __init__(
        self,
        session: TuningSession,
        modal_host: ModalHost,
        beat_times: Sequence[float] = (),
        bar_times: Sequence[float] = (),
        *,
        signals: Signals | None = None,
        on_notification: Callable[[str], None] | None = None,
        on_repopulate: Callable[
            [Callable[[str | None], None], Callable[[Exception], None]], None
        ]
        | None = None,
        usable_favourites: Callable[[], int] | None = None,
        new_shipped_favourites: Callable[[], int] | None = None,
        history: EditHistory | None = None,
        on_rows_change: Callable[[], None] | None = None,
        on_reordered: Callable[[], None] = lambda: None,
    ) -> None:
        self.session = session
        self._modal = modal_host
        self._history = history if history is not None else EditHistory(session)
        self._beat_times = tuple(beat_times)
        self._bar_times = tuple(bar_times)
        self._signals = signals
        self._on_notification = on_notification
        self._on_repopulate = on_repopulate
        self._usable_favourites = usable_favourites or (lambda: 0)
        self._new_shipped_favourites = new_shipped_favourites or (lambda: 0)
        self._on_rows_change = on_rows_change
        self._on_reordered = on_reordered

    def _repopulate_options(self) -> tuple[TimelinePresetRepopulate, ...]:
        """Refill choices: the current list ones only when a layer it
        plans has a list."""
        has_list = any(
            self.session.layers[slot].preset_list
            for slot in generate_slots(self.session, split=False)
        )
        return tuple(
            option
            for option in TIMELINE_PRESET_REPOPULATE_OPTIONS
            if has_list or option not in KEEP_LIST_REPOPULATES
        )

    def _directory_options(
        self, favourites: int
    ) -> tuple[TimelinePresetDirectory, ...]:
        """Folder sources; my favourites only once there is a usable favourite."""
        return tuple(
            option
            for option in TIMELINE_PRESET_DIRECTORY_OPTIONS
            if favourites or option != "favourites"
        )

    def _cut_options(self) -> tuple[TimelinePresetTimelineCuts, ...]:
        """Cut types; by song marker only when the song has song markers."""
        return timeline_cuts_offered(bool(self.session.song_markers.times))

    def prompt(self, duration_sec: float) -> None:
        tl = self.session.timeline
        now = self.session.layout.split
        if tl.locked or self._refuse_generate(now, not now):
            return
        cut_options = self._cut_options()
        repopulate_options = self._repopulate_options()
        repopulate_current = (
            tl.timeline_preset_repopulate
            if tl.timeline_preset_repopulate in repopulate_options
            else DEFAULT_TIMELINE_PRESET_REPOPULATE
        )
        favourites = self._usable_favourites()
        directory_options = self._directory_options(favourites)
        directory_default = default_timeline_preset_directory(favourites)
        offer_shipped = (
            favourites < ENOUGH_FAVOURITES and self._new_shipped_favourites() > 0
        )
        directory_current = (
            tl.timeline_preset_directory
            if tl.timeline_preset_directory in directory_options
            else directory_default
        )

        self._modal.prompt_form(
            FormSpec(
                title=_GENERATE_TITLE,
                fields=(
                    _choice_field(
                        "mode",
                        "arrange as",
                        TIMELINE_PRESET_MODE_OPTIONS,
                        self.session.layout.mode,
                        timeline_preset_mode_display,
                        help=_MODE_HELP,
                        option_help=_MODE_OPTION_HELP,
                        section=_ARRANGEMENT_SECTION,
                    ),
                    _choice_field(
                        "mask_pattern",
                        "pattern",
                        TIMELINE_PRESET_MASK_PATTERN_OPTIONS,
                        tl.timeline_preset_mask_pattern,
                        timeline_preset_mask_pattern_display,
                        help=_MASK_PATTERN_HELP,
                        option_help=_MASK_PATTERN_OPTION_HELP,
                        section=_ARRANGEMENT_SECTION,
                        visible=_split_mode,
                    ),
                    _choice_field(
                        "mask_changes",
                        "visualizer changes",
                        TIMELINE_PRESET_MASK_CHANGES_OPTIONS,
                        tl.timeline_preset_mask_changes,
                        timeline_preset_mask_changes_display,
                        help=_MASK_CHANGES_HELP,
                        option_help=_MASK_CHANGES_OPTION_HELP,
                        section=_ARRANGEMENT_SECTION,
                        visible=_split_mode,
                    ),
                    _choice_field(
                        "preset_switching",
                        "preset switching",
                        TIMELINE_PRESET_SWITCHING_OPTIONS,
                        tl.timeline_preset_switching,
                        preset_switching_display,
                        help=_PRESET_SWITCHING_HELP,
                        option_help=_PRESET_SWITCHING_OPTION_HELP,
                        section=_SWITCHING_SECTION,
                    ),
                    _choice_field(
                        "timeline_cuts",
                        "cut type",
                        cut_options,
                        timeline_cuts_current(tl.timeline_preset_timeline_cuts, cut_options),
                        timeline_preset_timeline_cuts_display,
                        help=_TIMELINE_CUTS_HELP,
                        option_help=_TIMELINE_CUTS_OPTION_HELP,
                        section=_SWITCHING_SECTION,
                    ),
                    _choice_field(
                        "preset_list",
                        "preset list",
                        repopulate_options,
                        repopulate_current,
                        timeline_preset_repopulate_display,
                        help=_PRESET_LIST_HELP,
                        option_help=_PRESET_LIST_OPTION_HELP,
                        section=_PRESETS_SECTION,
                        visible=self._preset_list_used,
                        combo=True,
                    ),
                    _choice_field(
                        "preset_directory",
                        "preset folder",
                        directory_options,
                        directory_current,
                        timeline_preset_directory_display,
                        help=_DIRECTORY_HELP,
                        option_help=_DIRECTORY_OPTION_HELP,
                        section=_PRESETS_SECTION,
                        visible=self._preset_list_used,
                        combo=True,
                    ),
                    _choice_field(
                        "density",
                        "density",
                        TIMELINE_PRESET_DENSITY_OPTIONS,
                        tl.timeline_preset_density,
                        timeline_preset_density_display,
                        help=_DENSITY_HELP,
                        section=_LAYER_DENSITY_SECTION,
                    ),
                    _choice_field(
                        "frame_fill",
                        "frame fill",
                        TIMELINE_PRESET_FRAME_FILL_OPTIONS,
                        tl.timeline_preset_frame_fill,
                        timeline_preset_frame_fill_display,
                        help=_FRAME_FILL_HELP,
                        option_help=_FRAME_FILL_OPTION_HELP,
                        section=_LAYER_DENSITY_SECTION,
                        visible=lambda values: self._frame_fill_used(
                            values, repopulate_options[values["preset_list"]]
                        ),
                    ),
                    _choice_field(
                        "opacity",
                        "opacity",
                        TIMELINE_PRESET_OPACITY_OPTIONS,
                        tl.timeline_preset_full_opacity,
                        opacity_display,
                        help=_OPACITY_HELP,
                        option_help=_OPACITY_OPTION_HELP,
                        section=_LAYER_DENSITY_SECTION,
                        visible=lambda values: not _split_mode(values),
                    ),
                    _choice_field(
                        "cue_snap",
                        "snap to grid",
                        TIMELINE_PRESET_CUE_SNAP_OPTIONS,
                        tl.timeline_preset_cue_snap,
                        timeline_preset_cue_snap_display,
                        help=_CUE_SNAP_HELP,
                        option_help=_CUE_SNAP_OPTION_HELP,
                        section=_CLIP_TIMING_SECTION,
                    ),
                ),
                confirm_label="Generate",
                on_confirm=lambda values: self._confirm_generate(
                    values,
                    duration_sec,
                    repopulate_options,
                    directory_options,
                    directory_default,
                ),
                info=lambda values: self._generate_info(
                    values,
                    duration_sec,
                    repopulate_options,
                    directory_options,
                    offer_shipped,
                ),
                help=_GENERATE_HELP,
            )
        )

    def _refuse_generate(self, *splits: bool) -> bool:
        """Say why Generate can arrange in none of *splits*, as split screen or
        layered: the first one's reason. True when it cannot."""
        if waits_for_take(self.session, "generate a timeline", self._notify):
            return True
        reasons = [self._no_plan_reason(split) for split in splits]
        if None in reasons:
            return False
        self._notify(reasons[0] or "")
        return True

    def _no_plan_reason(self, split: bool) -> str | None:
        """Why Generate cannot arrange as *split* screen, or layered: it has no
        visualizer for it, or locked ones, which keep their clips."""
        slots = generate_slots(self.session, split=split)
        if self.session.layers and not slots:
            stacked = generate_slots(self.session, split=False)
            return _NONE_IN_SPLIT if split and stacked else _NONE_TO_ARRANGE
        return clips_lock_reason(self.session, slots)

    def _generate_info(
        self,
        values: FormValues,
        duration_sec: float,
        repopulate_options: Sequence[TimelinePresetRepopulate],
        directory_options: Sequence[TimelinePresetDirectory],
        offer_shipped: bool,
    ) -> str | None:
        """What stops Generate, else how many clips it would replace, the layers it leaves out, the
        Visualizer Cuts it turns on, when the preset folder would change
        nothing, and where to get more favourites (*offer_shipped*)."""
        split = _split_mode(values)
        reason = self._no_plan_reason(split)
        if reason is not None:
            return reason
        lines: list[str] = []
        planned = generate_slots(self.session, split=split)
        count = self._clip_count(planned, duration_sec)
        if count:
            lines.append(f"Replaces {_clips_label(count)} on the timeline")
        left_out = [slot for slot in self.session.layer_z_order if slot not in planned]
        above = [slot for slot in left_out if self.session.above_post_fx(slot)]
        placed = [
            slot
            for slot in left_out
            if slot not in above and self.session.layers[slot].placed
        ]
        outside = [slot for slot in left_out if slot not in (*above, *placed)]
        if outside:
            lines.append(
                f"Leaves out {layers_label(self.session, outside)}, outside the split screen"
            )
        if placed:
            lines.append(f"Leaves out placed {layers_label(self.session, placed)}")
        if above:
            lines.append(
                f"Leaves out {layers_label(self.session, above)}, above the Post-FX line"
            )
        fades = cut_fades_info(self.session, self._cuts_given(values))
        if fades is not None:
            lines.append(fades)
        if soft_fades_off_centre(self.session, self._cuts_given(values)):
            lines.append("Turns on shift for crossfade for soft cuts")
        if directory_options[values["preset_directory"]] != "current" and (
            self._folder_unused(values, repopulate_options[values["preset_list"]])
        ):
            lines.append("No visualizer takes new presets from the preset folder")
        elif offer_shipped and self._preset_list_used(values):
            lines.append(SHIPPED_FAVOURITES_HINT)
        return "\n".join(lines) or None

    def _folder_unused(
        self, values: FormValues, mode: TimelinePresetRepopulate
    ) -> bool:
        """Whether no layer would take new presets from a folder: every
        switching layer keeps a list it has. A top up depends on the clips Generate builds, so it never says so."""
        choice = TIMELINE_PRESET_SWITCHING_OPTIONS[values["preset_switching"]]
        switching = {
            slot: trigger
            for slot in generate_slots(self.session, split=_split_mode(values))
            if (trigger := self._trigger_after(slot, choice)) != "off"
        }
        if not switching:
            return False
        if mode == "keep":
            return all(self.session.layers[slot].preset_list for slot in switching)
        return False

    def _frame_fill_used(
        self, values: FormValues, mode: TimelinePresetRepopulate
    ) -> bool:
        """Whether frame fill could change what Generate picks: stacked layers
        taking shuffled presets from a folder."""
        return (
            not _split_mode(values)
            and mode != "directory sequential"
            and self._preset_list_used(values)
            and not self._folder_unused(values, mode)
        )

    def _cuts_given(self, values: FormValues) -> tuple[CutType, ...]:
        """The fading cut types Generate would give clip edges."""
        return timeline_cuts_given(self._cut_options()[values["timeline_cuts"]])

    def _preset_list_used(self, values: FormValues) -> bool:
        """Whether any layer would switch presets from its list after Generate."""
        choice = TIMELINE_PRESET_SWITCHING_OPTIONS[values["preset_switching"]]
        return any(
            self._trigger_after(slot, choice) != "off"
            for slot in generate_slots(self.session, split=_split_mode(values))
        )

    def _trigger_after(self, slot: str, choice: TimelinePresetSwitching) -> str:
        """The layer's switching trigger once Generate has set it up."""
        layer = self.session.layers[slot]
        if choice == KEEP_SWITCHING:
            return (
                layer.preset_switching_trigger
                if layer.preset_switching == "on"
                else "off"
            )
        return choice

    def _recast_slots(self) -> set[str]:
        """Layers that will play planned preset changes: those on each clip."""
        choice = self.session.timeline.timeline_preset_switching
        return {
            slot
            for slot in generate_slots(self.session)
            if self._trigger_after(slot, choice) == "timeline"
        }

    def _set_up_layers(self, bar_grid: Sequence[float], rng: random.Random) -> None:
        """Apply the dialog's layer opacity, preset switching, and cut type choices."""
        session = self.session
        tl = session.timeline
        slots = generate_slots(session)
        for slot in slots:
            # Opacity applies only to stacked layers, so only a layered timeline sets it.
            if tl.timeline_preset_full_opacity and tl.timeline_preset_mode == "stack":
                session.layers[slot].opacity_pct = FULL_OPACITY_PCT
        choice = tl.timeline_preset_switching
        if choice != KEEP_SWITCHING:
            self._set_up_switching(slots, choice, bar_grid, rng)
        self._set_up_cuts(slots)

    def _set_up_switching(
        self,
        slots: Sequence[str],
        choice: TimelinePresetSwitching,
        bar_grid: Sequence[float],
        rng: random.Random,
    ) -> None:
        """Give every layer it plans the dialog's preset switching."""
        session = self.session
        tl = session.timeline
        for slot in slots:
            layer = session.layers[slot]
            if layer.preset_switching == "off" or layer.preset_switching_trigger == "off":
                # The preset chosen with switching off stays the layer's own.
                layer.layer_preset = layer.playlist.anchor
            layer.preset_switching_trigger = choice
            layer.preset_switching = preset_switching_mode_for_trigger(choice)
        if choice == "timer":
            durations = timer_durations(
                slots,
                bar_grid,
                density_bias_for(tl.timeline_preset_density),
                rng,
            )
            for slot, seconds in durations.items():
                session.layers[slot].preset_duration = seconds

    def _set_up_cuts(self, slots: Sequence[str]) -> None:
        """Make the layers' own preset changes follow the dialog's cut type.

        all soft and by song marker turn projectM's beat hard cuts off and
        give a 0 s soft cut length the Visualizer Cuts soft fade in, so projectM and
        timer switches and touching each-clip presets blend. mostly soft does
        the same but turns projectM's hard cuts on. all hard turns projectM's hard cuts on and
        sets soft cut length to 0 s on projectM and timer layers, so every
        switch is instant.
        """
        session = self.session
        cuts = session.timeline.timeline_preset_timeline_cuts
        if cuts == "none":
            return
        for slot in slots:
            layer = session.layers[slot]
            trigger = (
                layer.preset_switching_trigger
                if layer.preset_switching == "on"
                else "off"
            )
            if cuts == "all hard":
                if trigger == "projectm":
                    layer.hard_cut_enabled = True
                if trigger in ("projectm", "timer"):
                    layer.soft_cut_duration = SOFT_CUT_DURATION_MIN
                continue
            if trigger == "projectm":
                layer.hard_cut_enabled = cuts == "mostly soft"
            if trigger != "off" and layer.soft_cut_duration <= 0.0:
                layer.soft_cut_duration = self._soft_cut_seconds()

    def _soft_cut_seconds(self) -> float:
        """The soft cut length Generate gives a layer: the Visualizer Cuts soft fade in."""
        fades = self.session.timeline.soft_cut_fades
        length, unit = fades.fade_in, fades.fade_unit
        if length <= 0.0:
            length, unit = DEFAULT_TIMELINE_SOFT_FADE_IN, DEFAULT_TIMELINE_FADE_UNIT
        seconds = round(song_length_seconds(length, unit, self.session.song_tempo), 1)
        return max(SOFT_CUT_DURATION_MIN, min(SOFT_CUT_DURATION_MAX, seconds))

    def _clip_count(self, slots: Sequence[str], duration_sec: float) -> int:
        return sum(
            len(row_clips(self.session, slot, duration_sec))
            for slot in slots
            if slot in self.session.timeline.lanes
        )

    def _confirm_generate(
        self,
        values: FormValues,
        duration_sec: float,
        repopulate_options: Sequence[TimelinePresetRepopulate],
        directory_options: Sequence[TimelinePresetDirectory],
        directory_default: TimelinePresetDirectory,
    ) -> None:
        if self._refuse_generate(_split_mode(values)):
            return
        tl = self.session.timeline
        tl.timeline_preset_density = TIMELINE_PRESET_DENSITY_OPTIONS[values["density"]]
        tl.timeline_preset_frame_fill = TIMELINE_PRESET_FRAME_FILL_OPTIONS[
            values["frame_fill"]
        ]
        tl.timeline_preset_cue_snap = TIMELINE_PRESET_CUE_SNAP_OPTIONS[
            values["cue_snap"]
        ]
        tl.timeline_preset_timeline_cuts = self._cut_options()[values["timeline_cuts"]]
        tl.timeline_preset_repopulate = repopulate_options[values["preset_list"]]
        directory = directory_options[values["preset_directory"]]
        # Left on the default, it keeps following how many favourites there are.
        if tl.timeline_preset_directory is not None or directory != directory_default:
            tl.timeline_preset_directory = directory
        tl.timeline_preset_mode = TIMELINE_PRESET_MODE_OPTIONS[values["mode"]]
        tl.timeline_preset_mask_pattern = TIMELINE_PRESET_MASK_PATTERN_OPTIONS[
            values["mask_pattern"]
        ]
        tl.timeline_preset_mask_changes = TIMELINE_PRESET_MASK_CHANGES_OPTIONS[
            values["mask_changes"]
        ]
        tl.timeline_preset_full_opacity = TIMELINE_PRESET_OPACITY_OPTIONS[
            values["opacity"]
        ]
        tl.timeline_preset_switching = TIMELINE_PRESET_SWITCHING_OPTIONS[
            values["preset_switching"]
        ]
        # A new folder for each layer puts the old ones back on undo.
        before = self._history.begin(
            "Generate timeline",
            restores_browse=True,
        )
        try:
            message = self._apply(duration_sec)
            if message is None:
                self._history.commit()
                return
            if self._on_repopulate is None:
                self._finish_generate(before, message, None)
                return
            # Vetting the new picks may take frames; the edit stays open.
            self._on_repopulate(
                lambda note: self._finish_generate(before, message, note),
                lambda exc: self._fail_generate(before, exc),
            )
        except Exception as exc:
            self._fail_generate(before, exc)

    def _finish_generate(
        self, before: EditSnapshot, message: str, vet_note: str | None
    ) -> None:
        try:
            self._history.commit()
        except Exception as exc:
            self._fail_generate(before, exc)
            return
        if vet_note is not None:
            message = f"{message}; {vet_note[0].lower()}{vet_note[1:]}"
        self._notify(message)

    def _fail_generate(self, before: EditSnapshot, exc: Exception) -> None:
        # A failed generate must not end the session and lose unsaved work.
        traceback.print_exception(exc)
        self._history.rollback(before)
        reason = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
        self._notify(f"Generate timeline failed, timeline unchanged: {reason}")

    def _apply(self, duration_sec: float) -> str | None:
        """Build the timeline; returns the message to show once lists are set,
        or None when there was nothing to build (and says why)."""
        if not self._bar_times:
            self._notify("No bars available; re-run separate")
            return None
        if not self._beat_times:
            self._notify("No beats available; re-run separate")
            return None
        grid = shift_bars_by_beats(
            self._bar_times,
            self._beat_times,
            self.session.timeline.bar_phase_offset,
        )
        if not grid:
            self._notify("No bars available; re-run separate")
            return None
        tl = self.session.timeline
        split = tl.timeline_preset_mode == "split"
        # First, since what it arranges, and the visualizers' order, go by it.
        set_split_screen(self.session, split)
        self._on_reordered()
        slots = generate_slots(self.session)
        markers = self._markers_on_grid(self._cue_snap_grid(grid), duration_sec)
        marker_times = [m.time for m in markers]
        rng = random.Random()
        builder_kwargs: dict = {
            "bar_times": grid,
            "song_markers": markers,
            "density_bias": density_bias_for(tl.timeline_preset_density),
            "signals": self._signals,
            "slot_stems": {slot: self.session.layers[slot].stem for slot in slots},
        }
        recast_slots = self._recast_slots()
        if split:
            self._use_split_pattern()
            built = compose_split_timeline(
                slots,
                duration_sec,
                rng,
                recast_slots=recast_slots,
                beat_times=self._beat_times,
                transition_duration=song_length_seconds(
                    self.session.layout.transition,
                    self.session.layout.transition_unit,
                    self.session.song_tempo,
                ),
                changes=tl.timeline_preset_mask_changes,
                whole_bars=tl.timeline_preset_cue_snap == "bars",
                **builder_kwargs,
            )
            message = "Generated split screen timeline"
        else:
            built = compose_stack_timeline(
                slots,
                duration_sec,
                rng,
                recast_slots=recast_slots,
                **builder_kwargs,
            )
            message = "Generated timeline"
        built = {
            slot: copy_lane(built.get(slot, empty_lane())) for slot in slots
        }
        self._apply_cue_snap(built, grid, duration_sec)
        self._apply_timeline_cuts(
            built,
            marker_times,
            tl.timeline_preset_timeline_cuts,
            phrase_starts=lambda: song_phrase_starts(
                section_parts(resolve_sections(markers, duration_sec)),
                grid,
                duration_sec,
            ),
        )
        cuts_given = timeline_cuts_given(tl.timeline_preset_timeline_cuts)
        turn_on_cut_fades(self.session, cuts_given)
        centre_soft_fades(self.session, cuts_given)
        self._disarm_rows()
        self._write_rows(built)
        self._set_up_layers(grid, rng)
        if self._signals is None:
            message = f"{message} without audio analysis"
        off = sum(1 for slot in slots if not self.session.layers[slot].enabled)
        if off:
            message = f"{message}; {off} {'visualizer' if off == 1 else 'visualizers'} still off"
        return message

    def _use_split_pattern(self) -> None:
        """Give the split screen the dialog's pattern."""
        tl = self.session.timeline
        layout = self.session.layout
        if tl.timeline_preset_mask_pattern != KEEP:
            layout.change_pattern(tl.timeline_preset_mask_pattern)

    def _cue_snap_grid(self, bar_grid: Sequence[float]) -> Sequence[float]:
        """The grid clip edges snap to; empty when snap to grid is off."""
        cue_snap = self.session.timeline.timeline_preset_cue_snap
        if cue_snap == "beats":
            return self._beat_times
        return bar_grid if cue_snap == "bars" else ()

    def _markers_on_grid(
        self, snap_grid: Sequence[float], duration_sec: float
    ) -> list[SongMarker]:
        """The song markers where clip edges will snap to, so none is moved later.

        A change planned near a marker could otherwise snap onto it and undo it.
        """
        out: list[SongMarker] = []
        for marker in self.session.song_markers.markers:
            t = snap_time_to_beats(marker.time, snap_grid)
            out.append(replace(marker, time=t) if t < duration_sec else marker)
        return out

    def _apply_cue_snap(
        self,
        lanes: dict[str, TimelineLane],
        bar_grid: Sequence[float],
        duration_sec: float,
    ) -> None:
        grid = self._cue_snap_grid(bar_grid)
        if not grid:
            return
        for slot in list(lanes):
            lanes[slot] = snap_lane_to_beats(
                lanes[slot], grid, duration_sec=duration_sec
            )

    def _apply_timeline_cuts(
        self,
        lanes: dict[str, TimelineLane],
        markers: Sequence[float],
        cuts: TimelinePresetTimelineCuts,
        *,
        phrase_starts: Callable[[], Sequence[float]],
    ) -> None:
        if cuts == "none":
            return
        if cuts == "mostly soft":
            apply_cut_to_lanes(
                lanes, "soft", song_marker_times=markers, scope="all"
            )
            apply_cut_to_lanes(
                lanes, "hard", song_marker_times=phrase_starts(), scope="markers_only"
            )
            return
        if cuts == "by song marker":
            apply_cut_to_lanes(
                lanes, "soft", song_marker_times=markers, scope="all"
            )
            apply_cut_to_lanes(
                lanes, "hard", song_marker_times=markers, scope="markers_only"
            )
            return
        if cuts == "all soft":
            apply_cut_to_lanes(
                lanes, "soft", song_marker_times=markers, scope="all"
            )
            return
        if cuts == "all hard":
            apply_cut_to_lanes(
                lanes, "hard", song_marker_times=markers, scope="all"
            )

    def _write_rows(self, lanes: Mapping[str, TimelineLane]) -> None:
        """Make *lanes* those rows' own clips, so none of them follows its stem."""
        for slot, lane in lanes.items():
            give_own_clips(self.session, slot, lane)
        if self._on_rows_change is not None:
            self._on_rows_change()

    def _disarm_rows(self) -> None:
        tl = self.session.timeline
        tl.armed_slots.clear()
        tl.arm_flash_start_ms.clear()

    def _notify(self, message: str) -> None:
        if self._on_notification is not None:
            self._on_notification(message)
