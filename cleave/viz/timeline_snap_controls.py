"""Snap clips dialog and clip edge rewrite for beats, bars, and song markers."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from cleave.timeline import (
    SongMarkerSnapMode,
    TimelineLane,
    phased_bar_times,
    snap_lane_to_beats,
    snap_lanes_to_song_markers,
)
from cleave.viz.modal import (
    FormField,
    FormSpec,
    FormValues,
    ModalHost,
)
from cleave.viz.clip_presets import (
    clips_lock_reason,
    layers_label,
    own_clips_message,
)
from cleave.viz.row_lanes import row_lane
from cleave.viz.session import TuningSession
from cleave.viz.edit_history import EditHistory
from cleave.viz.take_waits import EDIT_CLIPS, waits_for_take

SONG_MARKER_SNAP_PROXIMITY_OPTIONS: tuple[float, ...] = (
    0.5,
    1.0,
    2.0,
    5.0,
    10.0,
    15.0,
    30.0,
)
SONG_MARKER_SNAP_SCOPE_EACH_LAYER = "each_layer"
SONG_MARKER_SNAP_SCOPE_CLOSEST_WINS = "closest_wins"
_ALL_CLOSEST_LABEL = "Closest Wins"
_EACH_LAYER_LABEL = "All Visualizers"
_TARGET_BEATS = "beats"
_TARGET_BARS = "bars"
_TARGET_SONG_MARKERS = "song markers"
_DEFAULT_PROXIMITY = 5.0

_SNAP_HELP = (
    "Quantises the clips already on the timeline. Clip edges that land on the same time merge.",
)
_TARGET_HELP = ("Where the clip edges move to.",)
_TARGET_OPTION_HELP = {
    _TARGET_BEATS: "every clip edge moves to the nearest beat.",
    _TARGET_BARS: "every clip edge moves to the nearest bar.",
    _TARGET_SONG_MARKERS: "clip edges near a song marker move onto it.",
}
_PROXIMITY_HELP = (
    "How far from a song marker a clip edge can be and still be pulled onto it; edges further away stay put.",
)
_SCOPE_HELP = ("Which visualizers' clips move onto the song markers.",)
_SCOPE_OPTION_HELP = {
    SONG_MARKER_SNAP_SCOPE_CLOSEST_WINS: (
        "one clip edge per marker: the closest on any visualizer."
    ),
    SONG_MARKER_SNAP_SCOPE_EACH_LAYER: (
        "on each visualizer, the closest clip edge moves onto each marker."
    ),
}


def _scope_option_help(scope: str, layer_z_order: Sequence[str]) -> str:
    text = _SCOPE_OPTION_HELP.get(scope)
    if text is not None:
        return text
    return f"only visualizer {layer_z_order.index(scope) + 1}'s closest clip edge moves."


def song_marker_snap_proximity_label(proximity: float) -> str:
    return f"{proximity:.1f}s"


def song_marker_snap_scope_options(layer_z_order: Sequence[str]) -> tuple[str, ...]:
    return tuple(layer_z_order) + (
        SONG_MARKER_SNAP_SCOPE_CLOSEST_WINS,
        SONG_MARKER_SNAP_SCOPE_EACH_LAYER,
    )


def song_marker_snap_scope_label(
    scope: str,
    layer_z_order: Sequence[str],
) -> str:
    if scope == SONG_MARKER_SNAP_SCOPE_EACH_LAYER:
        return _EACH_LAYER_LABEL
    if scope == SONG_MARKER_SNAP_SCOPE_CLOSEST_WINS:
        return _ALL_CLOSEST_LABEL
    if scope in layer_z_order:
        return f"Visualizer {layer_z_order.index(scope) + 1}"
    return _EACH_LAYER_LABEL


def resolve_song_marker_snap(
    scope: str,
    layer_z_order: Sequence[str],
) -> tuple[tuple[str, ...], SongMarkerSnapMode]:
    if scope == SONG_MARKER_SNAP_SCOPE_EACH_LAYER:
        return tuple(layer_z_order), "each_layer"
    if scope == SONG_MARKER_SNAP_SCOPE_CLOSEST_WINS:
        return tuple(layer_z_order), "closest_wins"
    if scope in layer_z_order:
        return (scope,), "each_layer"
    return tuple(layer_z_order), "each_layer"


def unlocked_lanes(session: TuningSession) -> dict[str, TimelineLane]:
    """The clips of every layer that is not locked, whoever placed them: what a
    command across rows edits."""
    return {
        slot: row_lane(session, slot)
        for slot in session.layer_z_order
        if not session.layers[slot].locked
    }


def locked_rows_info(session: TuningSession) -> str | None:
    """The dialog line naming the locked layers a command across rows leaves out."""
    locked = [slot for slot in session.layer_z_order if session.layers[slot].locked]
    return f"Leaves out locked {layers_label(session, locked)}" if locked else None


class TimelineSnapController:
    """Prompt for and apply beat/bar/song-marker snapping to committed cues."""

    def __init__(
        self,
        session: TuningSession,
        modal_host: ModalHost,
        beat_times: Sequence[float],
        bar_times: Sequence[float] = (),
        *,
        on_notification: Callable[[str], None] | None = None,
        history: EditHistory | None = None,
    ) -> None:
        self.session = session
        self._modal = modal_host
        self._history = history if history is not None else EditHistory(session)
        self._beat_times = tuple(beat_times)
        self._bar_times = tuple(bar_times)
        self._on_notification = on_notification
        self._last_target = _TARGET_BARS
        self._last_proximity = _DEFAULT_PROXIMITY
        self._last_scope = SONG_MARKER_SNAP_SCOPE_EACH_LAYER

    def prompt_cues(self) -> None:
        """Open Snap clips on the last target."""
        if self._blocked():
            return
        self._prompt(self._last_target)

    def prompt_song_markers(self) -> None:
        """Open Snap clips to markers."""
        if self._blocked():
            return
        if not self.session.song_markers.times:
            self._notify("No song markers to snap to")
            return
        self._prompt(_TARGET_SONG_MARKERS)

    def _blocked(self) -> bool:
        tl = self.session.timeline
        if waits_for_take(self.session, EDIT_CLIPS, self._notify) or tl.locked:
            return True
        lanes = unlocked_lanes(self.session)
        if not any(lane.cues for lane in lanes.values()):
            self._notify(
                "No timeline clips to snap"
                if lanes
                else clips_lock_reason(self.session, self.session.layer_z_order)
                or "No timeline clips to snap"
            )
            return True
        return False

    def _prompt(self, target: str) -> None:
        targets = [_TARGET_BEATS, _TARGET_BARS]
        if self.session.song_markers.times:
            targets.append(_TARGET_SONG_MARKERS)
        target_options = tuple(targets)
        if target not in target_options:
            target = _TARGET_BARS
        layer_z_order = tuple(self.session.layer_z_order)
        scopes = song_marker_snap_scope_options(layer_z_order)
        scope = self._last_scope if self._last_scope in scopes else (
            SONG_MARKER_SNAP_SCOPE_EACH_LAYER
        )

        def on_song_markers(values: FormValues) -> bool:
            return target_options[values["target"]] == _TARGET_SONG_MARKERS

        def resolved(values: FormValues) -> tuple[str, float, str]:
            return (
                target_options[values["target"]],
                SONG_MARKER_SNAP_PROXIMITY_OPTIONS[values["proximity"]],
                scopes[values["scope"]],
            )

        def confirm(values: FormValues) -> None:
            chosen, proximity, chosen_scope = resolved(values)
            self._last_target = chosen
            self._last_proximity = proximity
            self._last_scope = chosen_scope
            rows = tuple(unlocked_lanes(self.session))
            with self._history.recording("Snap clips", rows=rows) as edit:
                if chosen == _TARGET_SONG_MARKERS:
                    message = self._snap_song_markers(
                        proximity=proximity, scope=chosen_scope
                    )
                elif chosen == _TARGET_BARS:
                    message = self._snap_to_bars()
                else:
                    message = self._snap_to_beats()
            if edit.refused is not None:
                return
            if edit.taken:
                message += f". {own_clips_message(self.session, edit.taken)}"
            self._notify(message)

        self._modal.prompt_form(
            FormSpec(
                title="Snap clips",
                fields=(
                    FormField(
                        "target",
                        "snap to",
                        target_options,
                        target_options.index(target),
                        help=_TARGET_HELP,
                        option_help=tuple(
                            _TARGET_OPTION_HELP[option] for option in target_options
                        ),
                    ),
                    FormField(
                        "scope",
                        "visualizers",
                        tuple(
                            song_marker_snap_scope_label(option, layer_z_order)
                            for option in scopes
                        ),
                        scopes.index(scope),
                        on_song_markers,
                        help=_SCOPE_HELP,
                        option_help=tuple(
                            _scope_option_help(option, layer_z_order)
                            for option in scopes
                        ),
                    ),
                    FormField(
                        "proximity",
                        "proximity",
                        tuple(
                            song_marker_snap_proximity_label(option)
                            for option in SONG_MARKER_SNAP_PROXIMITY_OPTIONS
                        ),
                        SONG_MARKER_SNAP_PROXIMITY_OPTIONS.index(self._last_proximity),
                        on_song_markers,
                        help=_PROXIMITY_HELP,
                    ),
                ),
                confirm_label="Snap clips",
                on_confirm=confirm,
                info=lambda values: "\n".join(
                    line
                    for line in (
                        self._move_info(*resolved(values)),
                        locked_rows_info(self.session),
                    )
                    if line is not None
                )
                or None,
                help=_SNAP_HELP,
            )
        )

    def _move_info(self, target: str, proximity: float, scope: str) -> str | None:
        """How many cues the draft would move, from a dry run."""
        lanes = unlocked_lanes(self.session)
        total = sum(len(lane.cues) for lane in lanes.values())
        if target == _TARGET_SONG_MARKERS:
            layer_z_order = tuple(self.session.layer_z_order)
            slots, mode = resolve_song_marker_snap(scope, layer_z_order)
            _updated, moved = snap_lanes_to_song_markers(
                lanes,
                self.session.song_markers.times,
                proximity=proximity,
                layer_z_order=layer_z_order,
                slots=slots,
                mode=mode,
            )
            return f"Moves {moved} of {total} clip edges"
        grid = self._bar_grid() if target == _TARGET_BARS else self._beat_times
        if not grid:
            return None
        moved = 0
        for lane in lanes.values():
            snapped = {cue.t for cue in snap_lane_to_beats(lane, grid).cues}
            moved += sum(1 for cue in lane.cues if cue.t not in snapped)
        return f"Moves {moved} of {total} clip edges"

    def _snap_song_markers(
        self,
        *,
        proximity: float,
        scope: str,
    ) -> str:
        """Move the edges, and say how that went."""
        tl = self.session.timeline
        layer_z_order = tuple(self.session.layer_z_order)
        slots, mode = resolve_song_marker_snap(scope, layer_z_order)
        lanes = unlocked_lanes(self.session)
        if scope in layer_z_order and scope not in lanes:
            reason = clips_lock_reason(self.session, (scope,))
            assert reason is not None
            return reason
        if not any(slot in lanes and lanes[slot].cues for slot in slots):
            return "No timeline clips to snap"
        updated, moved = snap_lanes_to_song_markers(
            lanes,
            self.session.song_markers.times,
            proximity=proximity,
            layer_z_order=layer_z_order,
            slots=slots,
            mode=mode,
        )
        for slot in slots:
            if slot in updated:
                tl.lanes[slot] = updated[slot]
        if moved == 0:
            return "No clip edges within snap proximity"
        noun = "clip edge" if moved == 1 else "clip edges"
        return f"Snapped {moved} {noun} to song markers"

    def _snap_to_beats(self) -> str:
        return self._snap_to(
            self._beat_times,
            empty_grid_msg="No beats available; re-run separate",
            done_msg="Snapped timeline clips to beats",
        )

    def _snap_to_bars(self) -> str:
        return self._snap_to(
            self._bar_grid(),
            empty_grid_msg="No bars available; re-run separate",
            done_msg="Snapped timeline clips to bars",
        )

    def _bar_grid(self) -> tuple[float, ...]:
        """Bars shifted by the bar phase, without those clamped onto the same beat."""
        return phased_bar_times(
            self._bar_times,
            self._beat_times,
            self.session.timeline.bar_phase_offset,
        )

    def _snap_to(
        self,
        grid: Sequence[float],
        *,
        empty_grid_msg: str,
        done_msg: str,
    ) -> str:
        if not grid:
            return empty_grid_msg
        tl = self.session.timeline
        for slot, lane in unlocked_lanes(self.session).items():
            tl.lanes[slot] = snap_lane_to_beats(lane, grid)
        return done_msg

    def _notify(self, message: str) -> None:
        if self._on_notification is not None:
            self._on_notification(message)
