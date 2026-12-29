"""Song-marker drop, drag, snap, and delete for live tuning.

Every change to the markers records one step in :class:`EditHistory`,
or joins a running take's.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

import pygame

from cleave.song_markers import (
    SongIntensity,
    SongMarker,
    SongMarkerType,
    format_marker_time,
    marker_index_near,
    nearest_index,
    place_marker,
    snap_markers,
)
from cleave.timeline import copy_lane, phased_bar_times, snap_placement_time
from cleave.viz.edge_moves import (
    RowTargets,
    count_row_moves,
    edges_at,
    move_row_edges,
)
from cleave.viz.edit_history import EditHistory, EditSnapshot
from cleave.viz.modal import FormField, FormSpec, FormValues, ModalHost
from cleave.viz.playback import PlaybackState, tap_sec
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import strip_row_keys
from cleave.viz.take_waits import waits_for_take
from cleave.viz.text_items import find_text_layer, swap_text_layer, text_layer_id_of
from cleave.viz.timeline_clip_edits import snap_for_session

_TARGET_BEATS = "beats"
_TARGET_BARS = "bars"
_SNAP_TARGETS = (_TARGET_BEATS, _TARGET_BARS)
_SNAP_HELP = (
    "Moves the song markers you have already placed onto the grid. Markers before or after the detected beats stay put, and markers that land on the same time merge.",
    "Clip edges sitting on a marker move with it, on every layer, unless move clips with markers is off. An edge stays where it is when its clip would get too short or run into the next one.",
)
_SNAP_TARGET_HELP = ("Where the song markers move to.",)
_SNAP_TARGET_OPTION_HELP = {
    _TARGET_BEATS: "each marker moves to the nearest beat.",
    _TARGET_BARS: "each marker moves to the nearest bar.",
}
# A marker closer than this to its grid point counts as already there.
_SNAP_EPS_SEC = 1e-6
FIRST_MARKER_FIXED_TEXT = "The first song marker is fixed at the start of the song"


def marker_moves_allowed(session: TuningSession) -> bool:
    """Moving a marker needs an unlocked timeline that is not recording. The
    timeline may be off."""
    tl = session.timeline
    return not tl.locked and not tl.recording


def _edge_count(count: int) -> str:
    return f"{count} clip edge{'' if count == 1 else 's'}"


def _with_edges(moved: int) -> str:
    """How a message about moved markers ends when clip edges went with them."""
    return f", with {_edge_count(moved)}" if moved else ""


@dataclass
class _MarkerDrag:
    """A marker being dragged on the strip."""

    index: int
    # The marker as the drag began, and as the drag last placed it.
    origin: SongMarker
    placed: SongMarker
    # From the marker to where the pointer grabbed it, in seconds.
    grab_offset: float
    # The history's state from before the drag, naming its pending edit.
    before: EditSnapshot
    # The clip edges that move with the marker, by row, as the drag began, and
    # how many of them its last position moved.
    edges: dict[str, tuple[float, ...]]
    edges_moved: int = 0


class SongMarkerController:
    """Mutations for project-scoped song markers."""

    def __init__(
        self,
        session: TuningSession,
        modal_host: ModalHost,
        beat_times: Sequence[float],
        bar_times: Sequence[float],
        playback: PlaybackState,
        duration_sec: float,
        *,
        history: EditHistory | None = None,
        on_notification: Callable[[str], None] | None = None,
        on_focus_marker: Callable[[int | None], None] | None = None,
    ) -> None:
        self.session = session
        self._modal = modal_host
        self._beat_times = tuple(beat_times)
        self._bar_times = tuple(bar_times)
        self._playback = playback
        self._duration_sec = duration_sec
        self._history = history if history is not None else EditHistory(session)
        self._on_notification = on_notification
        self._on_focus_marker = on_focus_marker
        self._last_snap_target = _TARGET_BARS
        self._drag: _MarkerDrag | None = None

    def sync_focus(self, descriptor: RowDescriptor) -> None:
        if (
            descriptor.kind == RowKind.SONG_MARKER_ITEM
            and descriptor.marker_index is not None
        ):
            self.select(descriptor.marker_index)

    def select(self, index: int) -> None:
        """Select marker *index* and start its strip flash when it changes."""
        markers = self.session.song_markers
        if index < 0 or index >= len(markers.markers):
            return
        if markers.selected_index == index:
            return
        markers.selected_index = index
        markers.selected_flash_start_ms = pygame.time.get_ticks()

    def set_type(self, index: int, marker_type: SongMarkerType) -> None:
        """Give marker *index* *marker_type*."""
        markers = self.session.song_markers
        if index < 0 or index >= len(markers.markers):
            return
        current = markers.markers[index]
        if marker_type == current.marker_type:
            return
        with self._history.recording(
            "Song marker type", merge_key=("song_marker_type", index)
        ):
            markers.markers[index] = replace(current, marker_type=marker_type)

    def set_intensity(self, index: int, intensity: SongIntensity) -> None:
        """Give marker *index* *intensity*."""
        markers = self.session.song_markers.markers
        if 0 <= index < len(markers):
            with self._history.recording(
                "Song marker intensity", merge_key=("song_marker_intensity", index)
            ):
                markers[index] = replace(markers[index], intensity=intensity)

    def time_fixed(self, index: int) -> bool:
        """Whether marker *index* is the one that opens the song, at 0:00."""
        times = self.session.song_markers.times
        return index == 0 and bool(times) and times[0] < 0.005

    def refuse_fixed_time(self, index: int) -> bool:
        """Warn and return True when marker *index* cannot be moved."""
        if not self.time_fixed(index):
            return False
        self._notify(FIRST_MARKER_FIXED_TEXT)
        return True

    def time_limits(self, index: int) -> tuple[float, float]:
        """The earliest and latest time marker *index* can move to: a hundredth
        clear of the markers either side, inside the song."""
        times = self.session.song_markers.times
        low = math.floor(times[index - 1] * 100.0 + 1e-6) + 1 if index > 0 else 0
        high = (
            math.ceil(times[index + 1] * 100.0 - 1e-6) - 1
            if index + 1 < len(times)
            else math.floor(self._duration_sec * 100.0 + 1e-6)
        )
        return low / 100.0, high / 100.0

    def set_time(self, index: int, t_sec: float) -> None:
        """Move marker *index* to exactly *t_sec*, unsnapped, keeping its order."""
        markers = self.session.song_markers.markers
        if not 0 <= index < len(markers) or self.refuse_fixed_time(index):
            return
        low, high = self.time_limits(index)
        if low <= t_sec <= high:
            origin = markers[index].time
            edges = self._edges_moving_with(origin)
            moved = 0
            with self._history.recording("Move song marker"):
                markers[index] = replace(markers[index], time=float(t_sec))
                if t_sec != origin:
                    moved = self._carry_edges(edges, float(t_sec))
            if moved:
                self._notify_moved(origin, float(t_sec), moved)

    def _edges_moving_with(self, t_sec: float) -> dict[str, tuple[float, ...]]:
        """The clip edges a move of the marker at *t_sec* carries along, by row."""
        if not self.session.timeline.markers_move_clips or not marker_moves_allowed(
            self.session
        ):
            return {}
        return edges_at(
            self.session, strip_row_keys(self.session), t_sec, self._duration_sec
        )

    def _carry_edges(self, edges: dict[str, tuple[float, ...]], t_sec: float) -> int:
        """Move *edges* to *t_sec*, each as far as it can go. Returns how many
        moved. The clips must be as they were when the edges were found."""
        targets = {key: dict.fromkeys(row, t_sec) for key, row in edges.items()}
        return move_row_edges(
            self.session, targets, self._duration_sec, stop_short=True
        ).moved

    def _notify_moved(self, origin: float, placed: float, edges_moved: int) -> None:
        self._notify(
            f"Song marker moved {format_marker_time(origin)} -> "
            f"{format_marker_time(placed)}{_with_edges(edges_moved)}"
        )

    # A drag spans frames: begin on the first motion, update per motion, then
    # end on release or cancel on Esc.

    @property
    def drag_index(self) -> int | None:
        """The marker being dragged, or None."""
        return None if self._drag is None else self._drag.index

    def can_drag(self, index: int) -> bool:
        """Whether marker *index* can be dragged now. The one at 0:00 never can."""
        return (
            0 <= index < len(self.session.song_markers.markers)
            and marker_moves_allowed(self.session)
            and not self.time_fixed(index)
        )

    def begin_drag(self, index: int, grab_t: float) -> bool:
        """Start dragging marker *index*, grabbed at song time *grab_t*."""
        self.cancel_drag()
        if not self.can_drag(index):
            return False
        marker = self.session.song_markers.markers[index]
        before = self._history.begin("Move song marker")
        self._drag = _MarkerDrag(
            index,
            marker,
            marker,
            grab_t - marker.time,
            before,
            self._edges_moving_with(marker.time),
        )
        return True

    def update_drag(self, t_sec: float, *, snap: bool = True) -> None:
        """Place the dragged marker for the pointer at *t_sec*, between its neighbours.

        It lands on the placement snap grid unless *snap* is False. Clip edges
        that move with it start again from where the drag found them, so
        clamping never accumulates.
        """
        drag = self._live_drag()
        if drag is None:
            return
        low, high = self.time_limits(drag.index)
        if low > high:
            return
        t = max(low, min(high, t_sec - drag.grab_offset))
        if snap:
            t = self._snap_between(t, low, high, drag.origin.time)
        drag.placed = replace(drag.placed, time=float(t))
        self.session.song_markers.markers[drag.index] = drag.placed
        self._restore_clips(drag)
        drag.edges_moved = (
            self._carry_edges(drag.edges, float(t))
            if t != drag.origin.time
            else 0
        )

    def _restore_clips(self, drag: _MarkerDrag) -> None:
        """Put the clips the drag moves back as it found them."""
        if not drag.edges:
            return
        timeline, texts = self.session.timeline, self.session.text
        text_clips = {layer.id: layer.clips for layer in drag.before.text_layers}
        for key in drag.edges:
            layer_id = text_layer_id_of(key)
            if layer_id is None:
                timeline.lanes[key] = copy_lane(drag.before.lanes[key])
                continue
            layer = find_text_layer(texts, layer_id)
            if layer is not None:
                swap_text_layer(texts, replace(layer, clips=text_clips[layer_id]))
        timeline.clip_selection = drag.before.clip_selection
        texts.selected_text_clip = drag.before.text_clip_selection

    def end_drag(self) -> None:
        """Keep the marker where the drag left it, as one undo step."""
        drag = self._live_drag()
        self._drag = None
        if drag is None:
            return
        self._history.commit()
        if drag.placed.time == drag.origin.time:
            return
        self._notify_moved(drag.origin.time, drag.placed.time, drag.edges_moved)

    def cancel_drag(self) -> None:
        """Put the marker, and any clip edges it moved, back where the drag began."""
        drag = self._live_drag()
        self._drag = None
        if drag is not None:
            self.session.song_markers.markers[drag.index] = drag.origin
            self._restore_clips(drag)
            self._history.cancel()

    def _live_drag(self) -> _MarkerDrag | None:
        """The drag, dropped once another edit has begun, which recorded it."""
        if self._drag is not None and not self._history.holds(self._drag.before):
            self._drag = None
        return self._drag

    def _snap_between(
        self, t: float, low: float, high: float, fallback: float
    ) -> float:
        """*t* snapped as placement snaps, to a grid point from *low* to *high*.

        *fallback* when the nearest point is past a neighbour and there is no
        other in between.
        """
        snapped = snap_for_session(
            self.session, t, self._beat_times, self._bar_times
        )
        if low <= snapped <= high:
            return snapped
        timeline = self.session.timeline
        grid = (
            self._beat_times
            if timeline.placement_snap == "beat"
            else phased_bar_times(
                self._bar_times, self._beat_times, timeline.bar_phase_offset
            )
        )
        inside = [point for point in grid if low <= point <= high]
        return inside[nearest_index(inside, t)] if inside else fallback

    def drop(self) -> None:
        """Drop or replace a song marker where the user tapped (session until Save)."""
        self.drop_at(tap_sec(self._playback, self._duration_sec))

    def drop_at(
        self, t_sec: float, marker_type: SongMarkerType | None = None
    ) -> None:
        """Drop or replace a song marker at *t_sec*, snapped as placement snaps.

        Without *marker_type* a replaced marker keeps its type and a new one is
        plain.
        """
        if waits_for_take(self.session, "drop markers", self._notify):
            return
        t = snap_placement_time(
            max(0.0, min(self._duration_sec, t_sec)),
            self.session.timeline.placement_snap,
            beat_times=self._beat_times,
            bar_times=self._bar_times,
            bar_phase=self.session.timeline.bar_phase_offset,
        )
        markers = self.session.song_markers
        prior_selected_time: float | None = None
        if (
            markers.selected_index is not None
            and 0 <= markers.selected_index < len(markers.markers)
        ):
            prior_selected_time = markers.markers[markers.selected_index].time
        markers_before = bool(markers.markers)
        new_markers, replaced_index, replaced_time = place_marker(
            markers.markers, t, marker_type=marker_type
        )
        with self._history.recording("Drop song marker"):
            markers.markers = list(new_markers)
            # Never activate the newly placed marker; keep prior selection by time.
            if prior_selected_time is None:
                if markers.selected_index is not None and (
                    markers.selected_index < 0
                    or markers.selected_index >= len(markers.markers)
                ):
                    markers.selected_index = None
            elif (
                replaced_time is not None
                and replaced_time == prior_selected_time
                and replaced_index is not None
            ):
                markers.selected_index = replaced_index
            else:
                try:
                    markers.selected_index = next(
                        i
                        for i, m in enumerate(new_markers)
                        if m.time == prior_selected_time
                    )
                except StopIteration:
                    markers.selected_index = None
        if self._on_notification is None:
            return
        if replaced_index is not None:
            assert replaced_time is not None
            self._on_notification(
                f"Song marker replaced "
                f"{format_marker_time(replaced_time)} -> "
                f"{format_marker_time(new_markers[replaced_index].time)}"
            )
        elif not markers_before:
            self._on_notification(
                f"Song markers {format_marker_time(0.0)} and {format_marker_time(t)}"
                if len(new_markers) == 2
                else f"Song marker {format_marker_time(t)}"
            )
        else:
            self._on_notification(f"Song marker {format_marker_time(t)}")

    def prompt_snap(self) -> None:
        """Open Snap song markers: move the placed markers to beats or bars."""
        if waits_for_take(self.session, "snap markers", self._notify):
            return
        if self.session.timeline.locked:
            return
        if not self.session.song_markers.markers:
            self._notify("No song markers to snap")
            return
        targets = tuple(t for t in _SNAP_TARGETS if self._grid_for(t))
        if not targets:
            self._notify("No beats available; re-run separate")
            return
        target = (
            self._last_snap_target if self._last_snap_target in targets else targets[0]
        )

        def confirm(values: FormValues) -> None:
            self._last_snap_target = targets[values["target"]]
            self._snap(self._last_snap_target)

        self._modal.prompt_form(
            FormSpec(
                title="Snap song markers",
                fields=(
                    FormField(
                        "target",
                        "snap to",
                        targets,
                        targets.index(target),
                        help=_SNAP_TARGET_HELP,
                        option_help=tuple(
                            _SNAP_TARGET_OPTION_HELP[option] for option in targets
                        ),
                    ),
                ),
                confirm_label="Snap markers",
                on_confirm=confirm,
                info=lambda values: self._snap_info(targets[values["target"]]),
                help=_SNAP_HELP,
            )
        )

    def _grid_for(self, target: str) -> tuple[float, ...]:
        return self._bar_times if target == _TARGET_BARS else self._beat_times

    def _snapped(
        self, target: str
    ) -> tuple[tuple[SongMarker, ...], tuple[int, ...], dict[float, float]]:
        """The markers on *target*'s grid, their new indices, and the new time of
        each one that moves, by its old one."""
        bar_phase = self.session.timeline.bar_phase_offset
        mode = "bar" if target == _TARGET_BARS else "beat"
        markers = self.session.song_markers.markers
        snapped, new_indices = snap_markers(
            markers,
            lambda t: snap_placement_time(
                t,
                mode,
                beat_times=self._beat_times,
                bar_times=self._bar_times,
                bar_phase=bar_phase,
            ),
        )
        moves = {
            marker.time: snapped[index].time
            for marker, index in zip(markers, new_indices)
            if abs(snapped[index].time - marker.time) > _SNAP_EPS_SEC
        }
        return snapped, new_indices, moves

    def _edge_targets(self, moves: Mapping[float, float]) -> RowTargets:
        """Where the clip edges on each marker go when the markers make *moves*,
        their new times by their old ones."""
        targets: dict[str, dict[float, float]] = {}
        for origin, t_sec in moves.items():
            for key, edges in self._edges_moving_with(origin).items():
                targets.setdefault(key, {}).update(dict.fromkeys(edges, t_sec))
        return targets

    def _snap_info(self, target: str) -> str:
        total = len(self.session.song_markers.markers)
        snapped, _new_indices, moves = self._snapped(target)
        merged = total - len(snapped)
        merges = f", merges {merged}" if merged else ""
        lines = [f"Moves {len(moves)} of {total} song markers{merges}"]
        edges = count_row_moves(
            self.session, self._edge_targets(moves), self._duration_sec
        )
        if edges.moved:
            lines.append(f"Moves {_edge_count(edges.moved)} with them")
        if edges.stayed:
            lines.append(f"No room to move {_edge_count(edges.stayed)}")
        return "\n".join(lines)

    def _snap(self, target: str) -> None:
        markers = self.session.song_markers
        snapped, new_indices, moves = self._snapped(target)
        if not moves:
            self._notify(f"No song markers to move onto {target}")
            return
        targets = self._edge_targets(moves)
        with self._history.recording("Snap song markers"):
            selected = markers.selected_index
            if selected is not None:
                markers.selected_index = (
                    new_indices[selected] if 0 <= selected < len(new_indices) else None
                )
            markers.markers = list(snapped)
            edges = move_row_edges(self.session, targets, self._duration_sec)
        noun = "song marker" if len(moves) == 1 else "song markers"
        self._notify(
            f"Snapped {len(moves)} {noun} to {target}{_with_edges(edges.moved)}"
        )

    def _notify(self, message: str) -> None:
        if self._on_notification is not None:
            self._on_notification(message)

    def marker_near(self, t_sec: float, tolerance_sec: float) -> int | None:
        """Index of the marker nearest *t_sec* within *tolerance_sec*, or None."""
        return marker_index_near(self.session.song_markers.times, t_sec, tolerance_sec)

    def prompt_delete(self, index: int) -> None:
        markers = self.session.song_markers
        if index < 0 or index >= len(markers.markers):
            return
        label = format_marker_time(markers.markers[index].time)
        self._modal.prompt_confirm(
            f"Delete song marker {label}?",
            "Delete marker",
            lambda: self.confirm_delete(index),
            destructive=True,
        )

    def confirm_delete(self, index: int) -> None:
        markers = self.session.song_markers
        if index < 0 or index >= len(markers.markers):
            return
        with self._history.recording("Delete song marker"):
            removed = markers.markers.pop(index)
            markers.selected_flash_start_ms = None
            if not markers.markers:
                markers.selected_index = None
            elif markers.selected_index is None:
                pass
            elif markers.selected_index == index:
                markers.selected_index = min(index, len(markers.markers) - 1)
            elif markers.selected_index > index:
                markers.selected_index -= 1
        if self._on_notification is not None:
            self._on_notification(
                f"Song marker removed {format_marker_time(removed.time)}"
            )
        if self._on_focus_marker is None:
            return
        self._on_focus_marker(markers.selected_index)
