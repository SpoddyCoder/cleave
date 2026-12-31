"""Visualizer Cuts: fade and glide lengths, and hard/soft cut types set in bulk."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from typing import Literal

from cleave.choice import step_choice
from cleave.config_schema.timeline import (
    TIMELINE_FADE_SECONDS_MAX,
    clamp_timeline_fade,
)
from cleave.cut_types import CutType
from cleave.song_length import (
    SONG_LENGTH_UNITS,
    SongLengthUnit,
    convert_song_length,
    step_song_length,
)
from cleave.timeline import (
    SONG_MARKER_CUT_MATCH_EPS,
    SlotCue,
    TimelineLane,
    canonicalize,
    matches_song_marker,
)
from cleave.viz.modal import (
    FormField,
    FormSpec,
    FormValues,
    ModalHost,
)
from cleave.viz.session import TimelineFadeGroupRuntime, TuningSession
from cleave.viz.clip_presets import (
    clips_lock_reason,
    layers_label,
    own_clips_message,
)
from cleave.viz.edit_history import EditHistory
from cleave.viz.row_lanes import row_lane
from cleave.viz.take_waits import EDIT_CLIPS, waits_for_take

# The cut types that fade, and the ends of a clip they fade.
FadeCut = Literal["hard", "soft"]
FadeEdge = Literal["fade_in", "fade_out"]

ApplyCutScope = Literal["all", "except_markers", "markers_only"]

_CUT_OPTIONS: tuple[CutType, ...] = ("hard", "soft", "none")
_SCOPE_OPTIONS: tuple[ApplyCutScope, ...] = ("all", "except_markers", "markers_only")
_SCOPE_LABELS = ("all clips", "except song markers", "song markers only")
_DEFAULT_CUT_INDEX = 1

_SET_VISUALIZER_CUTS_HELP = (
    "Sets the cut type on many clips in one go. Fade lengths for each type come from Timeline > Visualizer Cuts, and a hard or soft cut turns that type on there. The fades play with split screen off and on placed visualizers: with it on the regions wipe on the cut instead.",
)
_CUT_HELP = ("The cut type the clip edges get.",)
_CUT_OPTION_HELP = (
    "the clip edges fade with the hard cut fades.",
    "the clip edges fade with the soft cut fades.",
    "no cut type: the visualizer steps on or off with no fade.",
)
_SCOPE_HELP = ("Which clip edges change.",)
_SCOPE_OPTION_HELP = (
    "every clip edge on every visualizer.",
    "every clip edge except those on a song marker.",
    "only clip edges on a song marker.",
)


def _applied_prefix(cut: CutType) -> str:
    if cut == "none":
        return "Removed cuts from"
    label = "soft" if cut == "soft" else "hard"
    return f"Applied {label} cuts to"


def apply_cut_to_lanes(
    lanes: dict[str, TimelineLane],
    cut: CutType,
    *,
    song_marker_times: Sequence[float],
    scope: ApplyCutScope,
) -> int:
    """Set ``cut`` on matching cues (on and off) across lanes.

    Returns the number of cues updated.
    """
    markers = tuple(float(t) for t in song_marker_times)
    updated = 0
    for slot, lane in list(lanes.items()):
        new_cues: list[SlotCue] = []
        changed = False
        for cue in lane.cues:
            at_marker = matches_song_marker(
                cue.t,
                markers,
                eps=SONG_MARKER_CUT_MATCH_EPS,
            )
            if scope == "all":
                apply = True
            elif scope == "except_markers":
                apply = not at_marker
            else:
                apply = at_marker
            if apply and cue.cut != cut:
                # Only the cut changes: a clip keeps its preset and its link
                # to the clip before it.
                new_cues.append(replace(cue, cut=cut))
                changed = True
                updated += 1
            else:
                new_cues.append(cue)
        if changed:
            lanes[slot] = TimelineLane(
                baseline=lane.baseline,
                cues=canonicalize(lane.baseline, new_cues),
            )
    return updated


def cut_fades_off(session: TuningSession, cuts: Iterable[CutType]) -> list[CutType]:
    """Of ``cuts``, the fading cut types whose Timeline > Visualizer Cuts switch is off."""
    tl = session.timeline
    groups = {"hard": tl.hard_cut_fades, "soft": tl.soft_cut_fades}
    return [
        cut
        for cut in ("hard", "soft")
        if cut in cuts and not groups[cut].enabled
    ]


def set_cut_fade(
    session: TuningSession, cut: FadeCut, edge: FadeEdge, length: float
) -> None:
    fades = cut_fade_group(session, cut)
    setattr(fades, edge, clamp_timeline_fade(length, fades.fade_unit))


def step_cut_fade(
    session: TuningSession, cut: FadeCut, edge: FadeEdge, *, forward: bool, large: bool
) -> None:
    fades = cut_fade_group(session, cut)
    length = step_song_length(
        getattr(fades, edge),
        fades.fade_unit,
        forward=forward,
        large=large,
        max_seconds=TIMELINE_FADE_SECONDS_MAX,
    )
    setattr(fades, edge, length)


def step_cut_fade_unit(session: TuningSession, cut: FadeCut, *, delta: int) -> None:
    """Count both of *cut*'s fades in the next unit, keeping their lengths as
    near as they go."""
    fades = cut_fade_group(session, cut)
    unit = step_choice(SONG_LENGTH_UNITS, fades.fade_unit, delta)
    fades.fade_in = _convert(session, fades.fade_in, fades.fade_unit, unit)
    fades.fade_out = _convert(session, fades.fade_out, fades.fade_unit, unit)
    fades.fade_unit = unit


def set_glide(session: TuningSession, length: float) -> None:
    tl = session.timeline
    tl.glide = clamp_timeline_fade(length, tl.glide_unit)


def step_glide(session: TuningSession, *, forward: bool, large: bool) -> None:
    tl = session.timeline
    tl.glide = step_song_length(
        tl.glide,
        tl.glide_unit,
        forward=forward,
        large=large,
        max_seconds=TIMELINE_FADE_SECONDS_MAX,
    )


def step_glide_unit(session: TuningSession, *, delta: int) -> None:
    """Count the glide in the next unit, keeping its length as near as it goes."""
    tl = session.timeline
    unit = step_choice(SONG_LENGTH_UNITS, tl.glide_unit, delta)
    tl.glide = _convert(session, tl.glide, tl.glide_unit, unit)
    tl.glide_unit = unit


def cut_fade_group(session: TuningSession, cut: FadeCut) -> TimelineFadeGroupRuntime:
    tl = session.timeline
    return tl.hard_cut_fades if cut == "hard" else tl.soft_cut_fades


def _convert(
    session: TuningSession,
    length: float,
    unit: SongLengthUnit,
    new_unit: SongLengthUnit,
) -> float:
    if new_unit == unit:
        return length
    return convert_song_length(
        length,
        unit,
        new_unit,
        session.song_tempo,
        max_seconds=TIMELINE_FADE_SECONDS_MAX,
    )


def turn_on_cut_fades(session: TuningSession, cuts: Iterable[CutType]) -> None:
    """Switch on the Timeline > Visualizer Cuts groups for ``cuts``, so those edges fade."""
    tl = session.timeline
    for cut in cuts:
        if cut == "hard":
            tl.hard_cut_fades.enabled = True
        elif cut == "soft":
            tl.soft_cut_fades.enabled = True


def soft_fades_off_centre(session: TuningSession, cuts: Iterable[CutType]) -> bool:
    """Whether ``cuts`` has soft cuts while their fades end on the clip edge."""
    return "soft" in cuts and not session.timeline.soft_cut_fades.crossfade


def centre_soft_fades(session: TuningSession, cuts: Iterable[CutType]) -> None:
    """Centre soft fades on the clip edge when ``cuts`` has soft cuts, so a
    layer is half in as its stem enters rather than full before it."""
    if soft_fades_off_centre(session, cuts):
        session.timeline.soft_cut_fades.crossfade = True


def cut_fades_info(session: TuningSession, cuts: Iterable[CutType]) -> str | None:
    """The info line saying which Visualizer Cuts switches a confirm turns on."""
    off = cut_fades_off(session, cuts)
    if not off:
        return None
    names = " and ".join(f"{cut} cuts" for cut in off)
    return f"Turns on {names} in Timeline > Visualizer Cuts"


def unlocked_lanes(session: TuningSession) -> dict[str, TimelineLane]:
    """The clips of every visualizer that is not locked, whoever placed them:
    what Set visualizer cuts edits."""
    return {
        slot: row_lane(session, slot)
        for slot in session.layer_z_order
        if not session.layers[slot].locked
    }


def locked_rows_info(session: TuningSession) -> str | None:
    """The dialog line naming the locked visualizers Set visualizer cuts leaves out."""
    locked = [slot for slot in session.layer_z_order if session.layers[slot].locked]
    return f"Leaves out locked {layers_label(session, locked)}" if locked else None


class TimelineCutController:
    """Prompt for and apply or clear hard/soft cut types on committed clip edges."""

    def __init__(
        self,
        session: TuningSession,
        modal_host: ModalHost,
        *,
        on_notification: Callable[[str], None] | None = None,
        history: EditHistory | None = None,
    ) -> None:
        self.session = session
        self._modal = modal_host
        self._history = history if history is not None else EditHistory(session)
        self._on_notification = on_notification
        self._last_values: FormValues = {
            "scope": 0,
            "cut": _DEFAULT_CUT_INDEX,
        }

    def prompt(self) -> None:
        if waits_for_take(self.session, EDIT_CLIPS, self._notify):
            return
        if self.session.timeline.locked:
            return
        lanes = unlocked_lanes(self.session)
        if not any(lane.cues for lane in lanes.values()):
            self._notify(
                "No timeline clips to update"
                if lanes
                else clips_lock_reason(self.session, self.session.layer_z_order)
                or "No timeline clips to update"
            )
            return
        self._modal.prompt_form(
            FormSpec(
                title="Set visualizer cuts",
                fields=(
                    FormField(
                        "scope",
                        "applies to",
                        _SCOPE_LABELS,
                        self._last_values["scope"],
                        help=_SCOPE_HELP,
                        option_help=_SCOPE_OPTION_HELP,
                        vertical=True,
                    ),
                    FormField(
                        "cut",
                        "cut type",
                        _CUT_OPTIONS,
                        self._last_values["cut"],
                        help=_CUT_HELP,
                        option_help=_CUT_OPTION_HELP,
                    ),
                ),
                confirm_label="Set visualizer cuts",
                on_confirm=self._confirm,
                info=self._change_info,
                help=_SET_VISUALIZER_CUTS_HELP,
            )
        )

    def _change_info(self, values: FormValues) -> str:
        """How many cues the draft would change, from a dry run on a copy."""
        lanes = unlocked_lanes(self.session)
        total = sum(len(lane.cues) for lane in lanes.values())
        changed = apply_cut_to_lanes(
            lanes,
            _CUT_OPTIONS[values["cut"]],
            song_marker_times=self.session.song_markers.times,
            scope=_SCOPE_OPTIONS[values["scope"]],
        )
        lines = [f"Changes {changed} of {total} clip edges"]
        fades = cut_fades_info(self.session, (_CUT_OPTIONS[values["cut"]],))
        if changed and fades is not None:
            lines.append(fades)
        left_out = locked_rows_info(self.session)
        if left_out is not None:
            lines.append(left_out)
        return "\n".join(lines)

    def _confirm(self, values: FormValues) -> None:
        self._last_values = values
        tl = self.session.timeline
        if tl.locked or tl.recording:
            return
        rows = tuple(unlocked_lanes(self.session))
        with self._history.recording("Set visualizer cuts", rows=rows) as edit:
            message = self._apply(
                _CUT_OPTIONS[values["cut"]], _SCOPE_OPTIONS[values["scope"]]
            )
        if edit.refused is not None:
            return
        if edit.taken:
            message += f". {own_clips_message(self.session, edit.taken)}"
        self._notify(message)

    def _apply(self, cut: CutType, scope: ApplyCutScope) -> str:
        """Set the cuts, and say how many."""
        lanes = unlocked_lanes(self.session)
        count = apply_cut_to_lanes(
            lanes,
            cut,
            song_marker_times=self.session.song_markers.times,
            scope=scope,
        )
        if count == 0:
            return "No matching clip edges to update"
        self.session.timeline.lanes.update(lanes)
        turn_on_cut_fades(self.session, (cut,))
        noun = "clip edge" if count == 1 else "clip edges"
        return f"{_applied_prefix(cut)} {count} {noun}"

    def _notify(self, message: str) -> None:
        if self._on_notification is not None:
            self._on_notification(message)
