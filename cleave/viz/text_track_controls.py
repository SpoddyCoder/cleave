"""Edits to text tracks: the tracks, their words and times, and their look.

A track is a frozen config, so every edit swaps it for a changed copy. Its
clips, its place, and which tracks there are in what order go through undo.
Its look, name, and on/off do not, as with the cards.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any

from cleave.config import RenderOverlayCardConfig, RenderTextTrackConfig
from cleave.config_schema.render.overlays import (
    DEFAULT_RENDER_TEXT_TRACK_NAME,
    NEW_TEXT_CLIP_SEC,
    NEW_TEXT_CLIP_TEXT,
    TextAlign,
    new_text_track,
)
from cleave.text_tracks import (
    TextClip,
    TextClips,
    add_text_clip,
    nearest_text_clip,
    set_text_clip_text,
    text_clip_at,
    text_clip_trim_limits,
    trim_text_clip,
)
from cleave.timeline import ClipEdge
from cleave.viz.card_look_controls import (
    CardLookControls,
    end_empty_preview,
    recording_overlay,
)
from cleave.viz.clip_selection import EMPTY_SELECTION
from cleave.viz.edit_history import EditHistory
from cleave.viz.modal import ModalHost
from cleave.viz.overlay_items import (
    TextTrackLook,
    current_text_clip,
    find_text_track,
    swap_text_track,
    text_track_card_config,
    text_track_key,
    text_track_label,
    text_track_look,
    text_track_or_blank,
    with_look,
)
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import keeping_focus_row
from cleave.viz.text_track_names import close_name_gap

# How far an edge steps with no grid to step by.
_FREE_STEP_SEC = 0.1

StepTime = Callable[..., float]


def _free_step(t_sec: float, *, forward: bool, large: bool) -> float:
    step = _FREE_STEP_SEC * (10 if large else 1)
    return t_sec + step if forward else t_sec - step


class TextTrackControls(CardLookControls):
    """Edits to one text track. All are ignored once the track is gone."""

    noun = "text"
    wrap_label = "Wrap text"

    def __init__(
        self,
        session: TuningSession,
        track_id: str,
        duration_sec: float,
        history: EditHistory | None = None,
        *,
        now: Callable[[], float] = lambda: 0.0,
        step_time: StepTime = _free_step,
    ) -> None:
        super().__init__(session, text_track_key(track_id), duration_sec, history)
        self.track_id = track_id
        self._now = now
        self._step_time = step_time

    def _track(self) -> RenderTextTrackConfig:
        return text_track_or_blank(self.session.overlays, self.track_id)

    def look(self) -> TextTrackLook:
        return text_track_look(self._track())

    def _set(self, **values: Any) -> None:
        track = self._track()
        look = replace(text_track_look(track), **values)
        swap_text_track(self.session.overlays, with_look(track, look))

    def _set_animation(self, **values: Any) -> None:
        self._set(animation=replace(self._track().animation, **values))

    def _config(self) -> RenderOverlayCardConfig:
        return text_track_card_config(self._track(), self.clip(), self._duration_sec)

    def set_align(self, align: TextAlign) -> None:
        self._set(align=align)

    def clip(self) -> TextClip | None:
        """The clip the track's page shows. None on a track with no clips."""
        return current_text_clip(self.session.overlays, self._track(), self._now())

    def set_clip_text(self, clip: TextClip, text: str) -> None:
        """Change the words of *clip*, unless it has gone since they were read."""
        clips = self._track().clips
        if clip in clips:
            self._edit_clips(
                "Edit text", set_text_clip_text(clips, clip, text), clip.start
            )

    def edge(self, edge: ClipEdge) -> float:
        clip = self.clip()
        if clip is None:
            return 0.0
        return clip.start if edge == "start" else clip.end

    def trim_limits(self, edge: ClipEdge) -> tuple[float, float] | None:
        clip = self.clip()
        if clip is None:
            return None
        clips = self._track().clips
        return text_clip_trim_limits(clips, clip, edge, self._duration_sec)

    def trim_to(self, edge: ClipEdge, t_sec: float) -> None:
        """Start or end the current clip at *t_sec*, stopping at its neighbours."""
        clip = self.clip()
        if clip is None:
            return
        clips = self._track().clips
        index = clips.index(clip)
        trimmed = trim_text_clip(clips, clip, edge, t_sec, self._duration_sec)
        self._edit_clips(
            "Trim text clip",
            trimmed,
            trimmed[index].start,
            part=("trim", edge),
            moved_from=clip.start,
        )

    def step_edge(self, edge: ClipEdge, *, forward: bool, large: bool) -> None:
        self.trim_to(
            edge, self._step_time(self.edge(edge), forward=forward, large=large)
        )

    def _edit_clips(
        self,
        label: str,
        clips: TextClips,
        selected_start: float,
        *,
        part: tuple[str, ...] | None = None,
        moved_from: float | None = None,
    ) -> None:
        """Swap in *clips*. With *moved_from*, the clip that started there now
        starts at *selected_start*, and stays selected on the strip if it was."""
        overlays = self.session.overlays
        timeline = self.session.timeline
        merge_key = None if part is None else ("text_clip", self.track_id, *part)
        with recording_overlay(self._history, label, merge_key):
            swap_text_track(overlays, replace(self._track(), clips=clips))
            overlays.selected_text_clip = (self.track_id, selected_start)
            if moved_from is not None:
                timeline.clip_selection = timeline.clip_selection.remapped(
                    self.key, {moved_from: selected_start}
                )


class TextTracksControls:
    """Adds, names, orders, and removes text tracks, and asks for their words."""

    def __init__(
        self,
        session: TuningSession,
        duration_sec: float,
        history: EditHistory | None = None,
        *,
        now: Callable[[], float] = lambda: 0.0,
        step_time: StepTime = _free_step,
        modal: ModalHost | None = None,
        on_open: Callable[[str], None] | None = None,
        on_removed: Callable[[str, str | None], None] | None = None,
        on_notification: Callable[[str], None] | None = None,
        clip_held: Callable[[], bool] = lambda: False,
    ) -> None:
        """``on_open`` shows a track's page, with its words focused.
        ``clip_held`` is true while a clip is dragged on the strip.
        ``on_removed`` runs after a delete with the track's id and that of the
        track now nearest, or None when it was the last."""
        self.session = session
        self._duration_sec = duration_sec
        self._history = history
        self._now = now
        self._step_time = step_time
        self._modal = modal
        self._on_open = on_open
        self._on_removed = on_removed
        self._on_notification = on_notification
        self._clip_held = clip_held
        self._last_number = 0
        self._seen_at: float | None = None
        self.move_mode_track: str | None = None
        self._move_mode_order: list[str] = []

    @property
    def locked(self) -> bool:
        return bool(self.session.overlays.locked)

    @property
    def _tracks(self) -> list[RenderTextTrackConfig]:
        return self.session.overlays.text_tracks

    def track(self, track_id: str) -> TextTrackControls:
        return TextTrackControls(
            self.session,
            track_id,
            self._duration_sec,
            self._history,
            now=self._now,
            step_time=self._step_time,
        )

    def tick(self) -> None:
        """Let go of the selected clip once the playhead moves onto another.

        One picked while the playhead is already on another stays until the
        playhead reaches the next, so a clip can be picked while the song
        plays. The strip lets go of it too when it is the only one selected.
        """
        now, before = self._now(), self._seen_at
        if now == before:
            return
        self._seen_at = now
        overlays = self.session.overlays
        if overlays.selected_text_clip is None or self._clip_held():
            return
        track_id, start = overlays.selected_text_clip
        track = find_text_track(overlays, track_id)
        clip = None if track is None else text_clip_at(track.clips, now)
        if track is not None:
            if clip is None or clip.start == start:
                return
            if before is not None and text_clip_at(track.clips, before) == clip:
                return
        overlays.selected_text_clip = None
        timeline = self.session.timeline
        if timeline.clip_selection.sole_start(text_track_key(track_id)) == start:
            timeline.clip_selection = EMPTY_SELECTION

    def add(self) -> None:
        """Add a track with one clip at the playhead, and open its words."""
        if self.locked:
            return
        # Moved back near the end of the song, so the clip keeps its length.
        latest = max(0.0, self._duration_sec - NEW_TEXT_CLIP_SEC)
        start = round(max(0.0, min(self._now(), latest)), 3)
        clip = TextClip(start, start + NEW_TEXT_CLIP_SEC, NEW_TEXT_CLIP_TEXT)
        clips = add_text_clip((), clip, self._duration_sec)
        track = new_text_track(
            self._new_id(), self._next_name(DEFAULT_RENDER_TEXT_TRACK_NAME), clips
        )
        self._insert("Add text", len(self._tracks), track)
        self.prompt_clip_text(track.id, select_all=True)

    def duplicate(self, track_id: str) -> None:
        """Add a copy of the track right after it."""
        track = find_text_track(self.session.overlays, track_id)
        if track is None or self.locked:
            return
        copy = replace(track, id=self._new_id(), name=self._free_name(track.name))
        self._insert("Duplicate text", self._tracks.index(track) + 1, copy)

    def prompt_delete(self, track_id: str) -> None:
        """Ask, then delete the track."""
        track = find_text_track(self.session.overlays, track_id)
        if track is None or self.locked or self._modal is None:
            return
        self._modal.prompt_confirm(
            f"Delete {text_track_label(track)}?",
            "Delete text",
            lambda: self.delete(track_id),
            body="The text and its settings are removed.",
            destructive=True,
        )

    def delete(self, track_id: str) -> None:
        """Remove the track. Texts numbered after it move down by one."""
        track = find_text_track(self.session.overlays, track_id)
        if track is None or self.locked:
            return
        self._note_ids()
        index = self._tracks.index(track)
        timeline = self.session.timeline
        with (
            keeping_focus_row(self.session),
            recording_overlay(self._history, "Delete text"),
        ):
            self._tracks.remove(track)
            self._tracks[:] = close_name_gap(self._tracks, track)
            timeline.clip_selection = timeline.clip_selection.without_slot(
                text_track_key(track_id)
            )
        if self.move_mode_track == track_id:
            self.confirm_move_mode()
        end_empty_preview(self.session)
        if self._on_removed is not None:
            nearest = min(index, len(self._tracks) - 1)
            self._on_removed(
                track_id, None if nearest < 0 else self._tracks[nearest].id
            )
        if self._on_notification is not None:
            self._on_notification(f"Deleted {text_track_label(track)}")

    def rename(self, track_id: str, name: str) -> None:
        track = find_text_track(self.session.overlays, track_id)
        name = " ".join(name.split())
        if track is not None and name and not self.locked:
            swap_text_track(self.session.overlays, replace(track, name=name))

    def prompt_rename(self, track_id: str) -> None:
        track = find_text_track(self.session.overlays, track_id)
        if track is None or self.locked or self._modal is None:
            return
        self._modal.prompt_text(
            cta="Rename text",
            initial=track.name,
            on_confirm=lambda name: self.rename(track_id, name),
            single_line=True,
            validate=lambda name: None if name.strip() else "Type a name",
            select_all=True,
        )

    def prompt_clip_text(self, track_id: str, *, select_all: bool = False) -> None:
        """Edit the words of the track's current clip, over several lines."""
        track = self.track(track_id)
        clip = track.clip()
        if clip is None or self.locked or self._modal is None:
            return
        self._modal.prompt_text(
            cta="Edit text",
            initial=clip.text,
            on_confirm=lambda text: track.set_clip_text(clip, text),
            validate=lambda text: None if text.strip() else "Type some words",
            select_all=select_all,
        )

    def move_to(self, track_id: str, target: int) -> None:
        """Move the track to *target* from the front, as one undo step unless
        a drag or move mode holds it. Out of range is ignored."""
        order = [track.id for track in self._tracks]
        if self.locked or track_id not in order or not 0 <= target < len(order):
            return
        order.remove(track_id)
        order.insert(target, track_id)
        if self.move_mode_track == track_id:
            self._reorder(order)
            return
        with recording_overlay(self._history, "Reorder text"):
            self._reorder(order)

    @property
    def count(self) -> int:
        return len(self._tracks)

    def index_of(self, track_id: str) -> int | None:
        order = [track.id for track in self._tracks]
        return order.index(track_id) if track_id in order else None

    def step(self, track_id: str, delta: int) -> None:
        index = self.index_of(track_id)
        if index is not None:
            self.move_to(track_id, index + delta)

    def enter_move_mode(self, track_id: str) -> None:
        if self.locked or self.index_of(track_id) is None:
            return
        self._move_mode_order = [track.id for track in self._tracks]
        self.move_mode_track = track_id

    def confirm_move_mode(self) -> None:
        """Keep the new order, as one undo step."""
        if self.move_mode_track is None:
            return
        self.move_mode_track = None
        moved = [track.id for track in self._tracks]
        # The step starts from the order the move began with.
        self._reorder(self._move_mode_order)
        with recording_overlay(self._history, "Reorder text"):
            self._reorder(moved)

    def cancel_move_mode(self) -> None:
        if self.move_mode_track is None:
            return
        self.move_mode_track = None
        self._reorder(self._move_mode_order)

    def _reorder(self, order: Sequence[str]) -> None:
        place = {track_id: index for index, track_id in enumerate(order)}
        with keeping_focus_row(self.session):
            self._tracks.sort(key=lambda track: place.get(track.id, len(place)))

    def _insert(self, label: str, index: int, track: RenderTextTrackConfig) -> None:
        self.confirm_move_mode()
        with keeping_focus_row(self.session), recording_overlay(self._history, label):
            self._tracks.insert(index, track)
            clip = nearest_text_clip(track.clips, self._now())
            if clip is not None:
                self.session.overlays.selected_text_clip = (track.id, clip.start)
        if self._on_open is not None:
            self._on_open(track.id)

    def _note_ids(self) -> None:
        for track in self._tracks:
            match = re.fullmatch(r"text_(\d+)", track.id)
            if match:
                self._last_number = max(self._last_number, int(match[1]))

    def _new_id(self) -> str:
        """An id no track has had since the project opened, since undo can
        bring a deleted one back."""
        self._note_ids()
        self._last_number += 1
        return f"text_{self._last_number}"

    def _next_name(self, stem: str) -> str:
        """*stem* and one more than the highest number any track has after it,
        so new texts count up in the order they are listed."""
        found = (
            re.fullmatch(rf"{re.escape(stem)} (\d+)", track.name)
            for track in self._tracks
        )
        return f"{stem} {max((int(match[1]) for match in found if match), default=0) + 1}"

    def _free_name(self, name: str) -> str:
        """*name*, with the next free number after it when it is taken."""
        taken = {track.name for track in self._tracks}
        if name not in taken:
            return name
        stem = re.sub(r"\s+\d+$", "", name)
        number = 2
        while f"{stem} {number}" in taken:
            number += 1
        return f"{stem} {number}"
