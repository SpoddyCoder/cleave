"""Bulk apply or clear hard/soft cut types on timeline clip edges."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from typing import Literal

from cleave.cut_types import CutType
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
from cleave.viz.session import TuningSession
from cleave.viz.edit_history import EditHistory

ApplyCutScope = Literal["all", "except_markers", "markers_only"]

_CUT_OPTIONS: tuple[CutType, ...] = ("hard", "soft", "none")
_SCOPE_OPTIONS: tuple[ApplyCutScope, ...] = ("all", "except_markers", "markers_only")
_SCOPE_LABELS = ("all clips", "except song markers", "song markers only")
_DEFAULT_CUT_INDEX = 1

_SET_CUT_HELP = (
    "Sets the cut type on many clips in one go. Fade lengths for each type come from Timeline > Clip Cuts, and a hard or soft cut turns that type on there. The fades play in stack only: in split the regions wipe on the cut instead.",
)
_CUT_HELP = ("The cut type the clip edges get.",)
_CUT_OPTION_HELP = (
    "the clip edges fade with the hard cut fades.",
    "the clip edges fade with the soft cut fades.",
    "no cut type: the layer steps on or off with no fade.",
)
_SCOPE_HELP = ("Which clip edges change.",)
_SCOPE_OPTION_HELP = (
    "every clip edge on every layer.",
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
    """Of ``cuts``, the fading cut types whose Timeline > Clip Cuts switch is off."""
    tl = session.timeline
    groups = {"hard": tl.hard_cut_fades, "soft": tl.soft_cut_fades}
    return [
        cut
        for cut in ("hard", "soft")
        if cut in cuts and not groups[cut].enabled
    ]


def turn_on_cut_fades(session: TuningSession, cuts: Iterable[CutType]) -> None:
    """Switch on the Timeline > Clip Cuts groups for ``cuts``, so those edges fade."""
    tl = session.timeline
    for cut in cuts:
        if cut == "hard":
            tl.hard_cut_fades.enabled = True
        elif cut == "soft":
            tl.soft_cut_fades.enabled = True


def cut_fades_info(session: TuningSession, cuts: Iterable[CutType]) -> str | None:
    """The info line saying which Clip Cuts switches a confirm turns on."""
    off = cut_fades_off(session, cuts)
    if not off:
        return None
    names = " and ".join(f"{cut} cuts" for cut in off)
    return f"Turns on {names} in Timeline > Clip Cuts"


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
            "cut": _DEFAULT_CUT_INDEX,
            "scope": 0,
        }

    def prompt(self) -> None:
        tl = self.session.timeline
        if tl.locked:
            return
        if tl.recording:
            return
        if not any(lane.cues for lane in tl.lanes.values()):
            self._notify("No timeline clips to update")
            return
        self._modal.prompt_form(
            FormSpec(
                title="Set cut type on clips",
                fields=(
                    FormField(
                        "cut",
                        "cut type",
                        _CUT_OPTIONS,
                        self._last_values["cut"],
                        help=_CUT_HELP,
                        option_help=_CUT_OPTION_HELP,
                    ),
                    FormField(
                        "scope",
                        "applies to",
                        _SCOPE_LABELS,
                        self._last_values["scope"],
                        help=_SCOPE_HELP,
                        option_help=_SCOPE_OPTION_HELP,
                        vertical=True,
                    ),
                ),
                confirm_label="Set cut type",
                on_confirm=self._confirm,
                info=self._change_info,
                help=_SET_CUT_HELP,
            )
        )

    def _change_info(self, values: FormValues) -> str:
        """How many cues the draft would change, from a dry run on a copy."""
        tl = self.session.timeline
        total = sum(len(lane.cues) for lane in tl.lanes.values())
        changed = apply_cut_to_lanes(
            dict(tl.lanes),
            _CUT_OPTIONS[values["cut"]],
            song_marker_times=self.session.song_markers.times,
            scope=_SCOPE_OPTIONS[values["scope"]],
        )
        lines = [f"Changes {changed} of {total} clip edges"]
        fades = cut_fades_info(self.session, (_CUT_OPTIONS[values["cut"]],))
        if changed and fades is not None:
            lines.append(fades)
        return "\n".join(lines)

    def _confirm(self, values: FormValues) -> None:
        self._last_values = values
        with self._history.recording("Set cut type"):
            self._apply(_CUT_OPTIONS[values["cut"]], _SCOPE_OPTIONS[values["scope"]])

    def _apply(self, cut: CutType, scope: ApplyCutScope) -> None:
        tl = self.session.timeline
        if tl.locked or tl.recording:
            return
        count = apply_cut_to_lanes(
            tl.lanes,
            cut,
            song_marker_times=self.session.song_markers.times,
            scope=scope,
        )
        if count == 0:
            self._notify("No matching clip edges to update")
            return
        turn_on_cut_fades(self.session, (cut,))
        noun = "clip edge" if count == 1 else "clip edges"
        self._notify(f"{_applied_prefix(cut)} {count} {noun}")

    def _notify(self, message: str) -> None:
        if self._on_notification is not None:
            self._on_notification(message)
