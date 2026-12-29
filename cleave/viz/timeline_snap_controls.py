"""Snap clips: move the clip edges of the ticked layers, of any type, onto
beats, bars, or song markers. ``edge_moves`` does the moving."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from cleave.clip_edges import closest_to_markers
from cleave.timeline import phased_bar_times, snap_time_to_beats
from cleave.viz.clip_presets import (
    clips_lock_reason,
    own_clips_message,
    stops_following_message,
)
from cleave.viz.edge_moves import (
    RowTargets,
    edge_count_text,
    move_row_edges,
    plan_row_moves,
    row_edges,
    row_spans,
)
from cleave.viz.edit_history import EditHistory
from cleave.viz.modal import FormField, FormSpec, FormValues, ModalHost
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import is_text_key, layer_rows, row_locked, strip_row_keys
from cleave.viz.take_waits import EDIT_CLIPS, waits_for_take
from cleave.viz.timeline_clip_edits import follows_stem

_PROXIMITIES: tuple[float, ...] = (0.5, 1.0, 2.0, 5.0, 10.0, 15.0, 30.0)
_DEFAULT_PROXIMITY = 5.0
_TARGET_BEATS = "beats"
_TARGET_BARS = "bars"
_TARGET_SONG_MARKERS = "song markers"
_PER_MARKER = ("closest on each layer", "closest of all")
_LAYERS_SECTION = "Layers"
_OPTIONS_SECTION = "Options"
# Layers shown at once. More scroll.
_VISIBLE_LAYERS = 8
# An edge closer than this to its grid point counts as already there.
_SNAP_EPS_SEC = 1e-6

_SNAP_HELP = (
    "Moves the clip edges of the ticked layers onto the grid or the song markers. No clip is removed: an edge stays where it is when its clip would get too short or run into the next one.",
)
_LAYER_HELP = "Tick each layer whose clips should move."
_FOLLOWS_HELP = "This visualizer follows its stem, so it starts unticked. Snapping its clips makes them its own, and it stops following."
_LOCKED_HELP = "Unlock the layer to snap its clips."
_TARGET_HELP = ("Where the clip edges move to.",)
_TARGET_OPTION_HELP = {
    _TARGET_BEATS: "every clip edge moves to the nearest beat.",
    _TARGET_BARS: "every clip edge moves to the nearest bar.",
    _TARGET_SONG_MARKERS: "clip edges near a song marker move onto it.",
}
_PER_MARKER_HELP = (
    "Which clip edges move onto each song marker. A marker that already has one on it takes no other.",
)
_PER_MARKER_OPTION_HELP = (
    "on each ticked layer, the closest clip edge.",
    "one clip edge: the closest on any ticked layer.",
)
_PROXIMITY_HELP = (
    "How far from a song marker a clip edge can be and still be pulled onto it; edges further away stay put.",
)
_NO_CLIPS = "No timeline clips to snap"
_NONE_TICKED = "Tick at least one layer"


def _layer_field_id(key: str) -> str:
    return f"layer:{key}"


@dataclass(frozen=True)
class _Choices:
    """What the dialog asks for. ``rows`` are the ticked layers, front to back."""

    rows: tuple[str, ...]
    target: str
    closest_of_all: bool
    proximity: float


class TimelineSnapController:
    """The Snap clips dialog and what it applies."""

    def __init__(
        self,
        session: TuningSession,
        modal_host: ModalHost,
        beat_times: Sequence[float],
        bar_times: Sequence[float] = (),
        *,
        duration_sec: float,
        on_notification: Callable[[str], None] | None = None,
        history: EditHistory | None = None,
    ) -> None:
        self.session = session
        self._modal = modal_host
        self._history = history if history is not None else EditHistory(session)
        self._beat_times = tuple(beat_times)
        self._bar_times = tuple(bar_times)
        self._duration_sec = duration_sec
        self._on_notification = on_notification
        # The last confirmed choices, until the editor closes.
        self._last_ticks: dict[str, bool] = {}
        self._last_target = _TARGET_BARS
        self._last_closest_of_all = False
        self._last_proximity = _DEFAULT_PROXIMITY

    def prompt_cues(self) -> None:
        """Open Snap clips on the last target."""
        if self._blocked():
            return
        self._prompt(self._last_target)

    def prompt_song_markers(self) -> None:
        """Open Snap clips on song markers."""
        if self._blocked():
            return
        if not self.session.song_markers.times:
            self._notify("No song markers to snap to")
            return
        self._prompt(_TARGET_SONG_MARKERS)

    def _blocked(self) -> bool:
        if waits_for_take(self.session, EDIT_CLIPS, self._notify):
            return True
        if self.session.timeline.locked:
            return True
        keys = strip_row_keys(self.session)
        unlocked = [key for key in keys if not row_locked(self.session, key)]
        if any(self._has_edges(key) for key in unlocked):
            return False
        in_the_way = [key for key in keys if self._has_edges(key)] if unlocked else keys
        self._notify(clips_lock_reason(self.session, in_the_way) or _NO_CLIPS)
        return True

    def _has_edges(self, key: str) -> bool:
        return bool(row_edges(self.session, key, self._duration_sec))

    def _starts_ticked(self, key: str) -> bool:
        """As last confirmed, or else on for a visualizer with its own clips. A
        row that follows its stem is only ever ticked by hand."""
        if follows_stem(self.session, key):
            return False
        return self._last_ticks.get(key, not is_text_key(key))

    def _layer_fields(self) -> tuple[FormField, ...]:
        fields: list[FormField] = []
        for row in layer_rows(self.session):
            if row.locked:
                fields.append(
                    FormField(
                        _layer_field_id(row.key),
                        row.name,
                        ("locked",),
                        section=_LAYERS_SECTION,
                        locked=True,
                        help=(_LOCKED_HELP,),
                    )
                )
                continue
            follows = follows_stem(self.session, row.key)
            fields.append(
                FormField(
                    _layer_field_id(row.key),
                    row.name,
                    ("off", "on"),
                    int(self._starts_ticked(row.key)),
                    section=_LAYERS_SECTION,
                    checkbox=True,
                    help=(_LAYER_HELP, _FOLLOWS_HELP) if follows else (_LAYER_HELP,),
                )
            )
        return tuple(fields)

    def _prompt(self, target: str) -> None:
        targets = [_TARGET_BEATS, _TARGET_BARS]
        if self.session.song_markers.times:
            targets.append(_TARGET_SONG_MARKERS)
        if target not in targets:
            target = _TARGET_BARS

        def on_song_markers(values: FormValues) -> bool:
            return targets[values["target"]] == _TARGET_SONG_MARKERS

        def choices(values: FormValues) -> _Choices:
            return _Choices(
                rows=tuple(
                    key
                    for key in strip_row_keys(self.session)
                    if not row_locked(self.session, key)
                    and values.get(_layer_field_id(key)) == 1
                ),
                target=targets[values["target"]],
                closest_of_all=values["per_marker"] == 1,
                proximity=_PROXIMITIES[values["proximity"]],
            )

        self._modal.prompt_form(
            FormSpec(
                title="Snap clips",
                fields=(
                    *self._layer_fields(),
                    FormField(
                        "target",
                        "snap to",
                        tuple(targets),
                        targets.index(target),
                        section=_OPTIONS_SECTION,
                        help=_TARGET_HELP,
                        option_help=tuple(
                            _TARGET_OPTION_HELP[option] for option in targets
                        ),
                    ),
                    FormField(
                        "per_marker",
                        "per marker",
                        _PER_MARKER,
                        int(self._last_closest_of_all),
                        on_song_markers,
                        section=_OPTIONS_SECTION,
                        help=_PER_MARKER_HELP,
                        option_help=_PER_MARKER_OPTION_HELP,
                        vertical=True,
                    ),
                    FormField(
                        "proximity",
                        "proximity",
                        tuple(f"{option:.1f}s" for option in _PROXIMITIES),
                        _PROXIMITIES.index(self._last_proximity),
                        on_song_markers,
                        section=_OPTIONS_SECTION,
                        help=_PROXIMITY_HELP,
                    ),
                ),
                confirm_label="Snap clips",
                on_confirm=lambda values: self._confirm(choices(values)),
                info=lambda values: self._info(choices(values)),
                help=_SNAP_HELP,
                visible_rows=_VISIBLE_LAYERS,
                scroll_section=_LAYERS_SECTION,
            )
        )

    def _grid(self, target: str) -> tuple[float, ...]:
        """The beats, or the bars as the timeline draws them."""
        if target == _TARGET_BEATS:
            return self._beat_times
        return phased_bar_times(
            self._bar_times,
            self._beat_times,
            self.session.timeline.bar_phase_offset,
        )

    def _refusal(self, choices: _Choices) -> str | None:
        """Why the choices can do nothing at all, or None."""
        if not choices.rows:
            return _NONE_TICKED
        if choices.target != _TARGET_SONG_MARKERS and not self._grid(choices.target):
            return f"No {choices.target} available; re-run separate"
        return None

    def _targets(self, choices: _Choices) -> RowTargets:
        """Where each edge that should move goes, on each ticked row."""
        if choices.target == _TARGET_SONG_MARKERS:
            return closest_to_markers(
                {
                    key: row_spans(self.session, key, self._duration_sec)
                    for key in choices.rows
                },
                self.session.song_markers.times,
                self._duration_sec,
                proximity=choices.proximity,
                of_all=choices.closest_of_all,
            )
        grid = self._grid(choices.target)
        return {key: self._onto_grid(key, grid) for key in choices.rows}

    def _onto_grid(self, key: str, grid: Sequence[float]) -> Mapping[float, float]:
        snapped = {
            edge: snap_time_to_beats(edge, grid)
            for edge in row_edges(self.session, key, self._duration_sec)
        }
        return {t: to for t, to in snapped.items() if abs(to - t) > _SNAP_EPS_SEC}

    def _info(self, choices: _Choices) -> str:
        """What the draft would do, from a dry run."""
        refusal = self._refusal(choices)
        if refusal is not None:
            lines = [refusal]
            if not choices.rows and any(
                follows_stem(self.session, key) and not row_locked(self.session, key)
                for key in self.session.layer_z_order
            ):
                lines.append("Visualizers that follow their stems start unticked")
            return "\n".join(lines)
        plans = {
            key: plan_row_moves(self.session, key, targets, self._duration_sec)
            for key, targets in self._targets(choices).items()
        }
        total = sum(
            len(row_edges(self.session, key, self._duration_sec)) for key in plans
        )
        moved = sum(len(plan.moved) for plan in plans.values())
        stayed = sum(len(plan.stayed) for plan in plans.values())
        lines = [f"Moves {moved} of {edge_count_text(total)}"]
        if stayed:
            lines.append(f"No room to move {edge_count_text(stayed)}")
        released = [
            key
            for key, plan in plans.items()
            if plan.moved and follows_stem(self.session, key)
        ]
        if released:
            lines.append(stops_following_message(self.session, released))
        return "\n".join(lines)

    def _confirm(self, choices: _Choices) -> None:
        self._remember(choices)
        refusal = self._refusal(choices)
        if refusal is not None:
            self._notify(refusal)
            return
        targets = self._targets(choices)
        rows = [key for key in choices.rows if not is_text_key(key)]
        with self._history.recording("Snap clips", rows=rows) as edit:
            count = move_row_edges(self.session, targets, self._duration_sec)
        if edit.refused is not None:
            return
        if not count.moved:
            self._notify(f"No clip edges to move onto {choices.target}")
            return
        message = f"Snapped {edge_count_text(count.moved)} to {choices.target}"
        if edit.taken:
            message += f". {own_clips_message(self.session, edit.taken)}"
        self._notify(message)

    def _remember(self, choices: _Choices) -> None:
        for key in strip_row_keys(self.session):
            ticked = key in choices.rows
            # A locked row had no tick to give, and one that follows its stem
            # started without one, so leaving it off says nothing.
            if ticked or not (
                row_locked(self.session, key) or follows_stem(self.session, key)
            ):
                self._last_ticks[key] = ticked
        self._last_target = choices.target
        self._last_closest_of_all = choices.closest_of_all
        self._last_proximity = choices.proximity

    def _notify(self, message: str) -> None:
        if self._on_notification is not None:
            self._on_notification(message)
