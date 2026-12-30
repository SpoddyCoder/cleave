"""Keyboard input for the timeline panel overlay."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

import pygame

from cleave.blend_modes import BLEND_MODES, BlendMode
from cleave.cut_types import CUT_TYPES, CutType
from cleave.layer_order import text_layer_id_of
from cleave.timeline import (
    LEVEL_EPS,
    SlotCue,
    lane_last_on_level,
    should_accept_toggle,
)
from cleave.viz.controls import SEEK_LONG, SEEK_SHORT, SEEK_TINY
from cleave.viz.placement_snap import snap_summary, toggle_snap
from cleave.viz.session import TuningSession
from cleave.viz.layer_lifecycle_controls import LayerLifecycleController
from cleave.viz.layer_mutations import LayerMutations
from cleave.viz.layer_row_controls import LayerRowControls
from cleave.viz.key_repeat import (
    KeyRepeatController,
    delete_key_pressed,
    layer_number_index,
    mod_alt,
    mod_ctrl,
    mod_shift,
)
from cleave.viz.layer_visibility import (
    armed_recording_level,
    build_record_punch_cues,
    timeline_committed_level,
)
from cleave.viz.playback import (
    PlaybackState,
    current_sec,
    seek,
    tap_sec,
    toggle_pause,
)
from cleave.viz.timeline_clip_edits import (
    ClipEditor,
    clear_clip_selection,
    clip_selection_allowed,
    drop_moved_selection,
    extend_clip_selection,
    select_clip,
    set_clip_selection,
    snap_for_session,
    step_clip_selection,
    strip_clips,
    toggle_clip_selected,
)
from cleave.viz.clip_clipboard import ClipClipboard
from cleave.viz.clip_context_menu import clip_edit_hint
from cleave.viz.clip_presets import (
    clips_lock_reason,
    layers_label,
    start_new_clips,
)
from cleave.viz.edit_history import EditHistory
from cleave.viz.row_fill_controls import RowFillController
from cleave.viz.strip_rows import (
    is_text_key,
    layer_row,
    row_locked,
    row_name,
    strip_row_count,
    strip_row_key,
    strip_row_layer,
)
from cleave.viz.take_waits import EDIT_CLIPS, waits_for_take
from cleave.viz.text_layer_controls import TextLayerControls, TextLayersControls
from cleave.viz.timeline_text_edits import TextClipEditor

def _next_option(options: tuple, current: object) -> object:
    """Option after *current*, wrapping; the first when *current* is not listed."""
    try:
        index = options.index(current)
    except ValueError:
        index = 0
    return options[(index + 1) % len(options)]


# Opacity, blend, and cut act on a layer's clips only, and arm on its row.
_LAYER_CLIP_KEYS = frozenset(
    (pygame.K_COMMA, pygame.K_PERIOD, pygame.K_b, pygame.K_c)
)
_LAYER_ROW_KEYS = _LAYER_CLIP_KEYS | {pygame.K_a}

# How close to the end of the song the playhead counts as there.
_SONG_END_EPS_SEC = 1e-3

LOCKED_RECORD_TEXT = "Unlock the timeline to record"
LOCKED_ARM_TEXT = "Unlock the timeline to arm"
NOTHING_RECORDED_TEXT = "Nothing recorded"
TAKE_KEYS_TEXT = "Press a visualizer's number to take it out or bring it in"


class TimelineControls:
    """Keyboard focus for the bottom timeline strip when the panel is open."""

    def __init__(
        self,
        session: TuningSession,
        playback: PlaybackState,
        duration_sec: float,
        *,
        on_visibility_change: Callable[[], None] | None = None,
        on_exit_submenu: Callable[[], None] | None = None,
        on_show_strip: Callable[[], None] | None = None,
        on_before_take: Callable[[], None] | None = None,
        on_focus_row: Callable[[int], None] | None = None,
        on_open_row: Callable[[int], None] | None = None,
        on_visit_row: Callable[[int], None] | None = None,
        on_select_song_marker: Callable[[int], None] | None = None,
        on_pick_text_clip: Callable[[str], None] | None = None,
        on_seek: Callable[[float], None] | None = None,
        on_browse_clip_preset: Callable[[str, float | None], None] | None = None,
        on_browse_list_preset: Callable[[str, int], None] | None = None,
        on_convert_to_each_clip: Callable[[str], None] | None = None,
        on_rename_visualizer: Callable[[str], None] | None = None,
        on_notification: Callable[[str], None] | None = None,
        beat_times: Sequence[float] = (),
        bar_times: Sequence[float] = (),
        clip_editor: ClipEditor | None = None,
        text_clip_editor: TextClipEditor | None = None,
        text_layers: TextLayersControls | None = None,
        layer_rows: LayerRowControls | None = None,
        clip_clipboard: ClipClipboard | None = None,
        layer_mutations: LayerMutations | None = None,
        row_fill: RowFillController | None = None,
    ) -> None:
        self.session = session
        self._on_browse_clip_preset = on_browse_clip_preset
        self._on_browse_list_preset = on_browse_list_preset
        self._on_convert_to_each_clip = on_convert_to_each_clip
        self._on_rename_visualizer = on_rename_visualizer
        self.layer_mutations = (
            layer_mutations
            if layer_mutations is not None
            else LayerMutations(
                session,
                preset_root=Path(),
                duration_sec=duration_sec,
                get_layer_bindings=lambda: None,
                on_notification=lambda message: self._notify(message),
            )
        )
        self.clip_editor = (
            clip_editor
            if clip_editor is not None
            else ClipEditor(
                session,
                EditHistory(session),
                duration_sec=duration_sec,
                beat_times=beat_times,
                bar_times=bar_times,
            )
        )
        self.row_fill = (
            row_fill
            if row_fill is not None
            else RowFillController(
                session,
                self.clip_editor.modal,
                self.clip_editor.history,
                duration_sec=duration_sec,
                on_notification=lambda message: self._notify(message),
                on_rows_change=on_visibility_change,
            )
        )
        self.text_clip_editor = (
            text_clip_editor
            if text_clip_editor is not None
            else TextClipEditor(self.clip_editor)
        )
        self.text_layers = (
            text_layers
            if text_layers is not None
            else TextLayersControls(session, duration_sec, self.clip_editor.history)
        )
        self.layer_rows = (
            layer_rows
            if layer_rows is not None
            else LayerRowControls(
                session,
                LayerLifecycleController(session, None, self.clip_editor.modal, None),
                self.text_layers,
                self.clip_editor.history,
                on_notification=lambda message: self._notify(message),
            )
        )
        self.clip_clipboard = (
            clip_clipboard
            if clip_clipboard is not None
            else ClipClipboard(
                self.clip_editor,
                self.text_clip_editor,
                on_notification=lambda message: self._notify(message),
            )
        )
        self.playback = playback
        self.duration_sec = duration_sec
        self._beat_times = tuple(beat_times)
        self._bar_times = tuple(bar_times)
        self._on_visibility_change = on_visibility_change
        self._on_exit_submenu = on_exit_submenu
        self._on_show_strip = on_show_strip
        self._on_before_take = on_before_take
        self._on_focus_row = on_focus_row
        self._on_open_row = on_open_row
        self._on_visit_row = on_visit_row
        self._on_pick_text_clip = on_pick_text_clip
        self._on_select_song_marker = on_select_song_marker
        self._on_seek = on_seek
        self._on_notification = on_notification
        self._last_toggle_t: dict[str, float] = {}
        self._key_repeat = KeyRepeatController()

    @property
    def has_beat_grid(self) -> bool:
        """Whether beats were detected, so there is a grid to show and snap to."""
        return bool(self._beat_times)

    def toggle_snap(self) -> None:
        """Turn snap off, or back on as it last was (G). Blocked while locked."""
        tl = self.session.timeline
        if tl.locked:
            return
        if toggle_snap(tl, has_grid=self.has_beat_grid):
            self._notify(self.snap_summary())
        else:
            self._notify("No beats detected to snap to")

    def snap_summary(self) -> str:
        return snap_summary(self.session.timeline, has_grid=self.has_beat_grid)

    def _snap_placement(self, t_sec: float) -> float:
        return snap_for_session(
            self.session, t_sec, self._beat_times, self._bar_times
        )

    def _cancel_clip_drag(self) -> bool:
        """Put a clip being dragged back (Esc). False when none is."""
        if not (self.clip_editor.dragging or self.text_clip_editor.dragging):
            return False
        self.clip_editor.cancel_drag()
        self.text_clip_editor.cancel_drag()
        return True

    def handle_take_key(self, event: pygame.event.Event) -> bool:
        """Keys that act on a take from every panel. True when consumed.

        R starts and stops one. During a take the numbers, with or without
        Ctrl, play its rows, Esc stops it, and Space, with or without Ctrl,
        stops it and pauses.
        """
        if mod_alt(event.mod):
            return False
        ctrl = mod_ctrl(event.mod)
        if event.key == pygame.K_r and not ctrl:
            self.toggle_record()
            return True
        if not self.session.timeline.recording:
            return False
        if event.key == pygame.K_ESCAPE:
            if not self._cancel_clip_drag():
                self.stop_recording()
            return True
        if event.key == pygame.K_SPACE:
            if ctrl:
                self._stop_record_and_pause()
            else:
                self.toggle_transport()
            return True
        index = layer_number_index(event.key)
        if index is None:
            return False
        slot = self._slot_for_layer_index(index)
        if slot is not None:
            t_sec = tap_sec(self.playback, self.duration_sec)
            if ctrl:
                self._drop_hold_cue_at(slot, t_sec)
            else:
                self._toggle_armed_layer_at(slot, t_sec)
        return True

    def handle_keydown(self, event: pygame.event.Event) -> bool:
        if self.handle_take_key(event):
            return True

        if event.key == pygame.K_ESCAPE:
            # Esc during a drag puts the clip back and stays on the strip.
            if not self._cancel_clip_drag():
                self._exit_submenu()
            return True

        if event.key in (pygame.K_UP, pygame.K_DOWN):
            delta = -1 if event.key == pygame.K_UP else 1
            self._step_focus_row(delta)
            self._key_repeat.on_keydown(
                event.key,
                event.mod,
                accel=False,
                on_repeat=lambda key, _mod: self._step_focus_row(
                    -1 if key == pygame.K_UP else 1
                ),
            )
            return True

        if self._is_clip_edit_key(event) and self.say_clips_wait():
            return True

        if is_text_key(self._focused_row()) and self._handle_text_row_key(event):
            return True

        if event.key == pygame.K_SPACE and mod_ctrl(event.mod):
            self._start_record()
            return True

        if event.key == pygame.K_a:
            self._toggle_arm(self._focused_row())
            return True

        if self.session.timeline.locked:
            # Locked: strip stays viewable; Left/Right select clips, Enter seeks
            # to the selected clip, and Space still toggles transport. Clip
            # edits stay blocked.
            locked_allowed = event.key in (pygame.K_LEFT, pygame.K_RIGHT)
            if event.key == pygame.K_RETURN:
                locked_allowed = True
            if event.key == pygame.K_SPACE:
                locked_allowed = True
            if not locked_allowed:
                return True

        if event.key == pygame.K_SPACE:
            self.toggle_transport()
            return True

        if event.key in (pygame.K_LEFT, pygame.K_RIGHT):
            forward = event.key == pygame.K_RIGHT
            if self.session.timeline.recording:
                self.seek_step(forward)
            else:
                self._step_selected_clip(forward=forward)
                self._key_repeat.on_keydown(
                    event.key,
                    event.mod,
                    accel=False,
                    on_repeat=lambda key, _mod: self._step_selected_clip(
                        forward=key == pygame.K_RIGHT
                    ),
                )
            return True

        if event.key == pygame.K_RETURN:
            if not self.session.timeline.recording:
                self._seek_to_selected_clip()
            return True

        if event.key == pygame.K_g:
            self.toggle_snap()
            return True

        if event.key == pygame.K_COMMA:
            self._nudge_selected_clip_level(
                forward=False, large=mod_ctrl(event.mod)
            )
            if self.clip_editor.allowed:
                self._key_repeat.on_keydown(
                    event.key,
                    event.mod,
                    on_repeat=lambda key, mod: self._nudge_selected_clip_level(
                        forward=False, large=mod_ctrl(mod)
                    ),
                )
            return True

        if event.key == pygame.K_PERIOD:
            self._nudge_selected_clip_level(
                forward=True, large=mod_ctrl(event.mod)
            )
            if self.clip_editor.allowed:
                self._key_repeat.on_keydown(
                    event.key,
                    event.mod,
                    on_repeat=lambda key, mod: self._nudge_selected_clip_level(
                        forward=True, large=mod_ctrl(mod)
                    ),
                )
            return True

        if event.key == pygame.K_b:
            self._cycle_selected_clip_blend()
            return True

        if event.key == pygame.K_c:
            self._cycle_selected_clip_cut(out=mod_shift(event.mod))
            return True

        if event.key == pygame.K_k and mod_ctrl(event.mod):
            self.split_at_playhead()
            return True

        if delete_key_pressed(event):
            self.clip_editor.prompt_delete_selected(self._focused_row())
            return True

        return True

    def _is_clip_edit_key(self, event: pygame.event.Event) -> bool:
        """Whether *event* edits clips on the focused row."""
        if delete_key_pressed(event):
            return True
        if event.key == pygame.K_k and mod_ctrl(event.mod):
            return True
        return event.key in _LAYER_CLIP_KEYS and not is_text_key(self._focused_row())

    def say_clips_wait(self) -> bool:
        """Whether a take keeps clip edits waiting. Says so when it does."""
        return waits_for_take(self.session, EDIT_CLIPS, self._notify)

    def _handle_text_row_key(self, event: pygame.event.Event) -> bool:
        """Clip keys on a text row. Keys for what only a layer has do nothing
        there."""
        if event.key == pygame.K_k and mod_ctrl(event.mod):
            self.split_at_playhead()
            return True
        if delete_key_pressed(event):
            self.text_clip_editor.prompt_delete_selected(self._focused_row())
            return True
        return event.key in _LAYER_ROW_KEYS

    def handle_keyup(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYUP:
            self._key_repeat.on_keyup(event.key)

    def arm_key_repeat(
        self,
        key: int,
        mod: int,
        *,
        on_repeat: Callable[[int, int], None],
        accel: bool = True,
    ) -> None:
        self._key_repeat.on_keydown(key, mod, on_repeat=on_repeat, accel=accel)

    @property
    def key_repeat_armed(self) -> bool:
        return self._key_repeat.is_armed

    def tick(self, dt_sec: float) -> None:
        self._key_repeat.tick(dt_sec)
        drop_moved_selection(self.session, self.duration_sec)
        tl = self.session.timeline
        # A scrub held at the end can still come back.
        if tl.recording and not tl.strip_view.held and self._at_song_end():
            self._stop_record()

    def stop_recording(self) -> None:
        """Stop a running take and keep it. Does nothing when none is."""
        if self.session.timeline.recording:
            self._stop_record()

    def _at_song_end(self) -> bool:
        """Whether the song has played out. The playhead and the tap position
        can both trail the end by their latencies, so neither says."""
        player = self.playback.player
        return (
            player.finished()
            or player.file_position_sec() >= self.duration_sec - _SONG_END_EPS_SEC
        )

    def _record_stop_sec(self) -> float:
        """Where a recording that stops now ends: exactly the end of the song
        once that has played out."""
        if self._at_song_end():
            return self.duration_sec
        return self._snap_placement(tap_sec(self.playback, self.duration_sec))

    def _exit_submenu(self) -> None:
        if self._on_exit_submenu is not None:
            self._on_exit_submenu()

    def _step_focus_row(self, delta: int) -> None:
        """Move the strip lane to the row above or below. Does not wrap."""
        count = strip_row_count(self.session)
        if count <= 0:
            return
        row = self.session.timeline.focus_row
        if row < 0:
            row = 0
        elif row >= count:
            row = count - 1
        nxt = row + delta
        if nxt < 0:
            nxt = 0
        elif nxt >= count:
            nxt = count - 1
        self.session.timeline.strip_view.reveal_row(nxt)
        if nxt == self.session.timeline.focus_row:
            return
        if self._on_focus_row is not None:
            self._on_focus_row(nxt)
            return
        self.session.timeline.focus_row = nxt

    def focus_row(self, row: int) -> None:
        """Put the strip lane on *row* (clamped), as a pointer click does."""
        count = strip_row_count(self.session)
        if count <= 0:
            return
        row = max(0, min(count - 1, row))
        if self._on_focus_row is not None:
            self._on_focus_row(row)
            return
        self.session.timeline.focus_row = row

    def open_row(self, row: int) -> None:
        """Clear the clip selection, and show the page of the layer on *row*, as
        a click on its name, arm, or Follow stem does."""
        self.focus_row(row)
        self.clear_clip_selection()
        if self._on_open_row is not None:
            self._on_open_row(self.session.timeline.focus_row)

    def visit_row(self, row: int) -> None:
        """Move to *row* as solo and power do: an open page of its layer stays,
        and so do its selected clips. From anywhere else, as ``open_row``."""
        if self._on_visit_row is None:
            self.focus_row(row)
            return
        count = strip_row_count(self.session)
        if count > 0:
            self._on_visit_row(max(0, min(count - 1, row)))

    def select_song_marker(self, index: int) -> None:
        """Select song marker *index* and show it on the Song Markers page."""
        if self._on_select_song_marker is not None:
            self._on_select_song_marker(index)
            return
        markers = self.session.song_markers
        if 0 <= index < len(markers.markers):
            markers.selected_index = index

    def select_clip_at(self, slot: str, t_sec: float) -> bool:
        """Select the clip on *slot* that covers *t_sec*. False when none does.

        A clip already in a multi-selection keeps the selection and becomes
        its anchor, so a drag or a right-click acts on every selected clip.
        """
        start = self._clip_start_at(slot, t_sec)
        if start is None:
            return False
        selection = self.session.timeline.clip_selection
        if selection.multiple and selection.contains(slot, start):
            set_clip_selection(self.session, selection.with_anchor(slot, start))
        else:
            select_clip(self.session, slot, start)
        self._picked(slot)
        return True

    def _picked(self, key: str) -> None:
        """Show the page of the clips just selected from the row *key*, or the
        layer's own once a visualizer has none left selected."""
        if not is_text_key(key):
            self.focus_row(self.session.timeline.focus_row)
            return
        if (
            self._on_pick_text_clip is not None
            and self.session.timeline.clip_selection.on_slot(key)
        ):
            self._on_pick_text_clip(key)

    def select_only_clip_at(self, slot: str, t_sec: float) -> None:
        """Select just the clip on *slot* covering *t_sec*."""
        start = self._clip_start_at(slot, t_sec)
        if start is not None:
            select_clip(self.session, slot, start)
            self._picked(slot)

    def toggle_clip_at(self, slot: str, t_sec: float) -> bool:
        """Add the clip covering *t_sec* to the selection, or take it out (Ctrl+click)."""
        start = self._clip_start_at(slot, t_sec)
        if start is None:
            return False
        toggle_clip_selected(self.session, slot, start)
        self._picked(slot)
        return True

    def extend_clip_selection_at(self, slot: str, t_sec: float) -> bool:
        """Extend the selection from the anchor clip to the clip covering *t_sec* (Shift+click)."""
        start = self._clip_start_at(slot, t_sec)
        if start is None:
            return False
        extend_clip_selection(self.session, slot, start, self.duration_sec)
        self._picked(slot)
        return True

    def clip_selected_at(self, slot: str, t_sec: float) -> bool:
        """Whether the clip covering *t_sec* is selected along with others."""
        start = self._clip_start_at(slot, t_sec)
        selection = self.session.timeline.clip_selection
        return start is not None and selection.multiple and selection.contains(slot, start)

    def clear_clip_selection(self) -> None:
        if clip_selection_allowed(self.session):
            clear_clip_selection(self.session)
            self.focus_row(self.session.timeline.focus_row)

    def _clip_start_at(self, slot: str, t_sec: float) -> float | None:
        if not clip_selection_allowed(self.session):
            return None
        for clip in strip_clips(self.session, slot, self.duration_sec):
            if clip.start <= t_sec < clip.end:
                return clip.start
        return None

    def add_clip_at(self, slot: str, t_sec: float) -> None:
        """Add a clip on *slot* from *t_sec*, snapped, and select it. On a text
        row, then edit its words."""
        if is_text_key(slot):
            self._open_text_at(slot, t_sec)
            return
        editor = self.clip_editor
        if editor.allowed and not self._clips_locked(slot) and not editor.add_clip_at(slot, t_sec):
            self._notify("No room for a clip there")

    def editor_for(self, key: str) -> ClipEditor | TextClipEditor:
        """What edits the clips on the row *key*."""
        return self.text_clip_editor if is_text_key(key) else self.clip_editor

    def text_layer(self, key: str) -> TextLayerControls | None:
        """The text on the row *key*, or None on a layer's."""
        layer_id = text_layer_id_of(key)
        return None if layer_id is None else self.text_layers.layer(layer_id)

    def open_clip_at(self, key: str, t_sec: float, clip_t: float) -> None:
        """Open the clip at *clip_t*, or add one in a gap (double-click).

        A text clip opens on its words, and a layer's on the preset browser for
        what plays at *t_sec*, which on a clip's edge may be just outside it.
        """
        if not is_text_key(key) and self.select_clip_at(key, clip_t):
            reason = clips_lock_reason(self.session, (key,))
            if reason is not None:
                self._notify(reason)
            else:
                self.browse_clip_preset(key, t_sec)
            return
        hint = clip_edit_hint(self.editor_for(key), key)
        if hint is not None:
            self._notify(hint)
            return
        self.add_clip_at(key, clip_t)

    def _open_text_at(self, key: str, t_sec: float) -> None:
        """Edit the words of the text clip at *t_sec*, or add one in a gap and
        edit its words. Nothing where text cannot be edited."""
        layer_id = text_layer_id_of(key)
        if layer_id is None or self.text_clip_editor.refused((key,)):
            return
        if self.select_clip_at(key, t_sec):
            self.text_layers.prompt_clip_text(layer_id)
        elif self.text_clip_editor.add_clip_at(key, t_sec):
            self._picked(key)
            self.text_layers.prompt_clip_text(layer_id, new=True)
        else:
            self._notify("No room for a clip there")

    def playhead_sec(self) -> float:
        return current_sec(self.playback, self.duration_sec)

    def browse_clip_preset(self, slot: str, t_sec: float | None = None) -> None:
        """Open the preset browser to replace *slot*'s selected clip's preset, or
        on a timer layer the one playing at *t_sec*."""
        if self._on_browse_clip_preset is not None:
            self._on_browse_clip_preset(slot, t_sec)

    def browse_list_preset(self, slot: str, index: int) -> None:
        """Open the preset browser to replace *slot*'s preset list entry *index*."""
        if self._on_browse_list_preset is not None:
            self._on_browse_list_preset(slot, index)

    def convert_to_each_clip(self, slot: str) -> None:
        """Turn *slot*'s timer presets into clips that hold their own."""
        if self._on_convert_to_each_clip is not None:
            self._on_convert_to_each_clip(slot)

    def prompt_rename_visualizer(self, slot: str) -> None:
        if self._on_rename_visualizer is not None:
            self._on_rename_visualizer(slot)

    def split_at_playhead(self) -> None:
        """Split the focused row's clip under the playhead in two (Ctrl+K).

        With several clips selected, splits each selected clip the playhead
        crosses instead.
        """
        slot = self._focused_row()
        editor = self.editor_for(slot)
        if not editor.allowed or self._clips_locked(slot):
            return
        playhead = current_sec(self.playback, self.duration_sec)
        if self.session.timeline.clip_selection.multiple and editor.targets(slot):
            if not editor.split_selected_at(slot, playhead):
                self._notify("No selected clip to split at the playhead")
            return
        if not editor.split_at(slot, playhead):
            self._notify("No clip to split at the playhead")

    def _clips_locked(self, key: str) -> bool:
        """Whether a layer's or text's lock keeps the clips on the row *key*, or a
        selection it is part of. Says which when one does."""
        reason = clips_lock_reason(
            self.session, [key, *(row for row, _ in self.editor_for(key).targets(key))]
        )
        if reason is not None:
            self._notify(reason)
        return reason is not None

    @property
    def paused(self) -> bool:
        return bool(self.playback.paused)

    def toggle_transport(self) -> None:
        """Play or pause (Space). Pausing while recording stops the take first."""
        if self.session.timeline.recording and not self.playback.paused:
            self._stop_record_and_pause()
            return
        toggle_pause(self.playback, self.duration_sec)
        self._refresh_visibility()

    def toggle_record(self) -> None:
        """Start or stop recording armed rows (R)."""
        if self.session.timeline.recording:
            self._stop_record()
        else:
            self._start_record()

    def toggle_arm_row(self, row: int) -> None:
        """Open *row*'s layer and toggle its arm, as A does. Blocked while locked."""
        self.open_row(row)
        slot = strip_row_layer(self.session, row)
        if slot is not None:
            self._toggle_arm(slot)

    def toggle_row_enabled(self, row: int) -> None:
        """Visit *row* and turn its layer or text on or off."""
        self.visit_row(row)
        layer = layer_row(self.session, self.row_key(row))
        if layer is None:
            return
        text = self.text_layer(layer.key)
        if text is not None:
            text.set_enabled(not layer.enabled)
        else:
            self.layer_mutations.set_enabled(layer.key, not layer.enabled)

    def press_row_number(self, row: int) -> None:
        """Focus *row* and, in a take, do what its layer's number key does."""
        self.focus_row(row)
        slot = strip_row_layer(self.session, row)
        if slot is not None:
            self._toggle_armed_layer_at(
                slot, tap_sec(self.playback, self.duration_sec)
            )

    def toggle_row_follow(self, row: int) -> None:
        """Open *row*'s layer and have it follow its stem, or keep the stem's
        clips as its own."""
        self.open_row(row)
        slot = strip_row_layer(self.session, row)
        if slot is not None:
            self.row_fill.toggle_follow(slot)

    def toggle_row_solo(self, row: int) -> None:
        """Visit *row* and solo its layer, or end the solo if it has it."""
        self.visit_row(row)
        slot = strip_row_layer(self.session, row)
        if slot is None:
            return
        if self.session.solo_slot == slot:
            self.layer_mutations.exit_solo(slot)
        else:
            self.layer_mutations.enter_solo(slot)

    def strip_target_pressable(self, target: str, row: int | None) -> bool:
        """Whether a press on a strip control would act right now.

        Play and the grid button always do. Record needs the timeline
        unlocked and an armed row, or a take to stop. A row's arm button follows
        ``row_arm_available``, its Follow stem button needs the row's clips free
        to change, its solo button needs no take running, its power button
        needs that and the layer unlocked, and its number needs the
        row in a take. A text row's power button needs its text unlocked. A
        row label only selects.
        """
        tl = self.session.timeline
        if target in ("play", "grid"):
            return True
        if target == "record":
            return not tl.locked and (tl.recording or bool(tl.armed_slots))
        if row is None:
            return False
        key = self.row_key(row)
        if is_text_key(key):
            return target == "power" and not row_locked(self.session, key)
        slot = strip_row_layer(self.session, row)
        if slot is None:
            return False
        if target == "arm":
            return self.row_arm_available(row)
        if target == "follow":
            return self.row_fill.refusal((slot,)) is None
        if target == "solo":
            return not tl.recording
        if target == "power":
            return not tl.recording and not self.session.layers[slot].locked
        return target == "number" and self.row_in_take(row)

    def row_in_take(self, row: int) -> bool:
        """Whether *row*'s layer is in the running take, so its number shows
        and hides it."""
        tl = self.session.timeline
        slot = strip_row_layer(self.session, row)
        return tl.recording and slot in tl.armed_slots and slot in tl.record_baseline

    def row_solo(self, row: int) -> bool:
        """Whether *row*'s layer is the soloed one."""
        slot = strip_row_layer(self.session, row)
        return slot is not None and self.session.solo_slot == slot

    def row_arm_available(self, row: int) -> bool:
        """Whether ``toggle_arm_row`` would arm or disarm *row* right now."""
        if self.session.timeline.locked:
            return False
        slot = strip_row_layer(self.session, row)
        if slot is None:
            return False
        return (
            slot in self.session.timeline.armed_slots
            or self._arm_refusal(slot) is None
        )

    def row_key(self, row: int) -> str | None:
        """The key of strip *row* (``strip_rows``), or None past the last one."""
        return strip_row_key(self.session, row)

    def _notify(self, message: str) -> None:
        if self._on_notification is not None:
            self._on_notification(message)

    def _slot_for_layer_index(self, index: int) -> str | None:
        z_order = self.session.layer_z_order
        if index >= len(z_order):
            return None
        return z_order[index]

    def _focused_row(self) -> str:
        """The focused row's key: a layer's slot, or a text's."""
        return strip_row_key(self.session, self.session.timeline.focus_row) or ""

    def _step_selected_clip(self, *, forward: bool) -> None:
        self.session.timeline.strip_view.reveal_row(self.session.timeline.focus_row)
        step_clip_selection(
            self.session,
            self._focused_row(),
            forward=forward,
            playhead_sec=current_sec(self.playback, self.duration_sec),
            duration_sec=self.duration_sec,
        )
        self._picked(self._focused_row())

    def _seek_to_selected_clip(self) -> None:
        if not clip_selection_allowed(self.session):
            return
        row = self._focused_row()
        clip = self.editor_for(row).selected(row)
        if clip is None:
            return
        current = current_sec(self.playback, self.duration_sec)
        delta = clip.start - current
        if self._on_seek is not None:
            self._on_seek(delta)
        else:
            seek(self.playback, delta, self.duration_sec)

    def _nudge_selected_clip_level(self, *, forward: bool, large: bool) -> None:
        """Adjust the selected clip's opacity (multiplies into layer opacity)."""
        self.clip_editor.nudge_level(self._focused_row(), forward=forward, large=large)

    def _cycle_selected_clip_blend(self) -> None:
        slot = self._focused_row()
        clip = self.clip_editor.lead(slot)
        if clip is None:
            return
        options: tuple[BlendMode | None, ...] = (None, *BLEND_MODES)
        self.clip_editor.set_blend(slot, _next_option(options, clip.blend))

    def _cycle_selected_clip_cut(self, *, out: bool) -> None:
        """Cycle the selected clips' cut in, or cut out when *out*, from the anchor clip's."""
        slot = self._focused_row()
        clip = self.clip_editor.lead(slot)
        if clip is None:
            return
        cut = clip.cut_out if out else clip.cut_in
        current: CutType = cut if cut in CUT_TYPES else "none"
        choice = _next_option(CUT_TYPES, current)
        if out:
            self.clip_editor.set_cut_out(slot, choice)
        else:
            self.clip_editor.set_cut_in(slot, choice)

    def _arm_refusal(self, slot: str) -> str | None:
        """Why *slot* cannot be armed, or None when it can: it is locked or off."""
        layer = self.session.layers[slot]
        if layer.locked:
            return f"Unlock {layers_label(self.session, (slot,))} to record it"
        if not layer.enabled:
            return f"Turn {layers_label(self.session, (slot,))} on to record it"
        return None

    def _takes_press(self, slot: str) -> bool:
        """Whether *slot* is in the running take. Says why when it is not."""
        tl = self.session.timeline
        if not tl.recording:
            return False
        if slot in tl.armed_slots and slot in tl.record_baseline:
            return True
        self._notify(
            self._arm_refusal(slot)
            or f"Arm {row_name(self.session, slot)} to record it"
        )
        return False

    def _toggle_arm(self, slot: str) -> None:
        tl = self.session.timeline
        if tl.locked:
            self._notify(LOCKED_ARM_TEXT)
            return
        armed = tl.armed_slots
        if slot in armed:
            armed.discard(slot)
            if tl.recording and slot in tl.record_baseline:
                self._commit_recording_slot(slot)
        else:
            reason = self._arm_refusal(slot)
            if reason is not None:
                self._notify(reason)
                return
            armed.add(slot)
            if tl.recording:
                self.clip_editor.history.take_over_rows((slot,))
                t_sec = tap_sec(self.playback, self.duration_sec)
                self._open_row(slot, t_sec)
                self._last_toggle_t.pop(slot, None)
                self._refresh_visibility()
        tl.arm_flash_start_ms[slot] = pygame.time.get_ticks()

    def _open_row(self, slot: str, t_sec: float) -> None:
        """Start *slot*'s recording at *t_sec*, at the level its clips have there."""
        tl = self.session.timeline
        tl.record_baseline[slot] = timeline_committed_level(self.session, slot, t_sec)
        tl.record_slot_start_sec[slot] = self._snap_placement(t_sec)

    def _punch_take(
        self, record_start: float, record_stop: float, slots: set[str]
    ) -> None:
        """Write the take to the lanes; its hold clips take spare presets.

        A row whose take stops before it starts, once snapped, keeps its clips.
        """
        tl = self.session.timeline
        slots = {
            slot
            for slot in slots
            if tl.record_slot_start_sec.get(slot, record_start) <= record_stop
        }
        for slot in slots:
            # A stop just after a rewind can snap, or lag, to before a press kept.
            tl.record_buffer[slot] = [
                cue for cue in tl.record_buffer.get(slot, []) if cue.t <= record_stop
            ]
        build_record_punch_cues(
            self.session,
            record_start,
            record_stop,
            slots=slots,
            duration_sec=self.duration_sec,
        )
        for slot in slots:
            start_new_clips(
                self.session,
                slot,
                self.duration_sec,
                [cue.t for cue in tl.record_buffer[slot]],
            )

    def _commit_recording_slot(self, slot: str) -> None:
        tl = self.session.timeline
        record_start = tl.record_start_sec
        if record_start is None or slot not in tl.record_baseline:
            return

        self._punch_take(record_start, self._record_stop_sec(), {slot})
        tl.record_baseline.pop(slot, None)
        tl.record_buffer.pop(slot, None)
        tl.record_slot_start_sec.pop(slot, None)
        self._last_toggle_t.pop(slot, None)

        if not tl.armed_slots:
            self._end_take()
        self._refresh_visibility()

    def _end_take(self) -> None:
        """Leave the take, its rows written, as one undo step."""
        tl = self.session.timeline
        tl.recording = False
        tl.record_start_sec = None
        tl.record_buffer = {}
        tl.record_baseline = {}
        tl.record_slot_start_sec = {}
        self._last_toggle_t = {}
        if not self.clip_editor.history.end_take():
            self._notify(NOTHING_RECORDED_TEXT)

    def _start_record(self) -> None:
        tl = self.session.timeline
        if tl.locked:
            self._notify(LOCKED_RECORD_TEXT)
            return
        if not tl.armed_slots:
            self._notify("Arm at least one visualizer to record")
            return
        for slot in self.session.layer_z_order:
            reason = self._arm_refusal(slot)
            if slot in tl.armed_slots and reason is not None:
                self._notify(reason)
                return
        soloed = self.session.solo_slot
        if soloed is not None:
            # Solo would keep the take out of sight.
            self.layer_mutations.exit_solo(soloed)
        if self._on_before_take is not None:
            self._on_before_take()
        if not tl.panel_open and self._on_show_strip is not None:
            self._on_show_strip()

        # The take records as one undo step, from these lanes to the stop. The
        # rows in it have their own clips from here on.
        self.clip_editor.history.begin_take("Record take", rows=tuple(tl.armed_slots))
        if self._at_song_end():
            # Nothing is left to record there. Tap latency plays no part in a
            # start the user did not time.
            self.seek_to(0.0)
            t_sec = 0.0
        else:
            t_sec = tap_sec(self.playback, self.duration_sec)
        tl.record_baseline = {}
        tl.record_slot_start_sec = {}
        for slot in tl.armed_slots:
            self._open_row(slot, t_sec)

        if self.playback.paused:
            toggle_pause(self.playback, self.duration_sec)

        tl.recording = True
        tl.record_start_sec = self._snap_placement(t_sec)
        tl.record_buffer = {}
        self._last_toggle_t = {}

        self._notify(self._started_message(solo_ended=soloed is not None))
        self._refresh_visibility()

    def _started_message(self, *, solo_ended: bool) -> str:
        """What the take records, so a row left armed by mistake is noticed."""
        armed = [
            slot
            for slot in self.session.layer_z_order
            if slot in self.session.timeline.armed_slots
        ]
        what = (
            row_name(self.session, armed[0])
            if len(armed) == 1
            else f"{len(armed)} visualizers"
        )
        lead = "Solo ended. " if solo_ended else ""
        return f"{lead}Recording {what}. {TAKE_KEYS_TEXT}"

    def _stop_record(self) -> None:
        tl = self.session.timeline
        if tl.record_start_sec is not None:
            self._punch_take(
                tl.record_start_sec, self._record_stop_sec(), set(tl.record_baseline)
            )
        self._end_take()
        self._refresh_visibility()

    def _stop_record_and_pause(self) -> None:
        self._stop_record()
        if not self.playback.paused:
            toggle_pause(self.playback, self.duration_sec)

    def _refresh_visibility(self) -> None:
        if self._on_visibility_change is not None:
            self._on_visibility_change()

    def _press_time(self, slot: str, t_sec: float) -> float:
        """Where a press on *slot* at *t_sec* lands: snapped, and never before
        the row's start or its last press. Tap latency puts a press made just
        after a rewind a little before the new position."""
        tl = self.session.timeline
        presses = tl.record_buffer.get(slot)
        floor = presses[-1].t if presses else tl.record_slot_start_sec.get(slot, 0.0)
        return max(self._snap_placement(t_sec), floor)

    def _toggle_armed_layer_at(self, slot: str, t_sec: float) -> None:
        tl = self.session.timeline
        if not self._takes_press(slot):
            return
        if not should_accept_toggle(self._last_toggle_t.get(slot), t_sec):
            return

        snapped = self._press_time(slot, t_sec)
        # A press snapped ahead of the playhead still flips the pending state.
        pending_t = max(t_sec, snapped)
        current_on = (
            armed_recording_level(self.session, slot, pending_t) > LEVEL_EPS
        )
        # Turning on takes the lane's authored level, not full.
        on_level = lane_last_on_level(tl.lanes[slot], snapped)
        tl.record_buffer.setdefault(slot, []).append(
            SlotCue(t=snapped, level=0.0 if current_on else on_level)
        )
        self._last_toggle_t[slot] = t_sec

        if self._on_visibility_change is not None:
            self._on_visibility_change()

    def _drop_hold_cue_at(self, slot: str, t_sec: float) -> None:
        tl = self.session.timeline
        if not self._takes_press(slot):
            return
        if not should_accept_toggle(self._last_toggle_t.get(slot), t_sec):
            return

        snapped = self._press_time(slot, t_sec)
        level = armed_recording_level(self.session, slot, max(t_sec, snapped))
        tl.record_buffer.setdefault(slot, []).append(
            SlotCue(t=snapped, level=level, anchor=True)
        )
        self._last_toggle_t[slot] = t_sec

        if self._on_visibility_change is not None:
            self._on_visibility_change()

    def take_seek(self, new_t: float) -> None:
        """Tell a running take that the playhead is about to move to *new_t*.

        Every seek comes through here, whichever control makes it. Skipping
        forward needs nothing written: each row holds its last press over the
        part skipped. Rewinding means "redo from here": the presses from
        *new_t* on are dropped, and a row whose recording began later starts
        there instead. Rows disarmed during the take are left as they are.
        """
        tl = self.session.timeline
        if not tl.recording:
            return
        new_t = max(0.0, min(self.duration_sec, new_t))
        if new_t < current_sec(self.playback, self.duration_sec):
            start = self._snap_placement(new_t)
            for slot in tl.record_baseline:
                tl.record_buffer[slot] = [
                    cue for cue in tl.record_buffer.get(slot, []) if cue.t < new_t
                ]
                if start < tl.record_slot_start_sec[slot]:
                    self._open_row(slot, new_t)
            if tl.record_start_sec is not None:
                tl.record_start_sec = min(tl.record_start_sec, start)
        # Presses are spaced by song time, which has just jumped.
        self._last_toggle_t = {}
        self._refresh_visibility()

    def seek_step(self, forward: bool, *, long: bool = False, tiny: bool = False) -> None:
        if long:
            delta_sec = SEEK_LONG
        elif tiny:
            delta_sec = SEEK_TINY
        else:
            delta_sec = SEEK_SHORT
        if not forward:
            delta_sec = -delta_sec
        self._seek_by(delta_sec)

    def seek_to(self, t_sec: float) -> None:
        """Move the playhead to *t_sec*."""
        target = max(0.0, min(self.duration_sec, t_sec))
        delta_sec = target - current_sec(self.playback, self.duration_sec)
        if abs(delta_sec) < 1e-6:
            return
        self._seek_by(delta_sec)

    def _seek_by(self, delta_sec: float) -> None:
        self.take_seek(current_sec(self.playback, self.duration_sec) + delta_sec)
        if self._on_seek is not None:
            self._on_seek(delta_sec)
        else:
            seek(self.playback, delta_sec, self.duration_sec)
