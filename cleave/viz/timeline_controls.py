"""Keyboard input for the timeline panel overlay."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

import pygame

from cleave.blend_modes import BLEND_MODES, BlendMode
from cleave.cut_types import CUT_TYPES, CutType
from cleave.timeline import (
    LEVEL_EPS,
    SlotCue,
    canonicalize,
    empty_lane,
    lane_last_on_level,
    should_accept_toggle,
)
from cleave.viz.controls import SEEK_LONG, SEEK_SHORT, SEEK_TINY
from cleave.viz.placement_snap import snap_summary, toggle_snap
from cleave.viz.session import TuningSession
from cleave.viz.layer_mutations import LayerMutations
from cleave.viz.key_repeat import (
    KeyRepeatController,
    delete_key_pressed,
    mod_ctrl,
    mod_shift,
)
from cleave.viz.layer_visibility import (
    armed_recording_level,
    build_record_punch_cues,
    layer_enabled_in_mix,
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
    TIMELINE_OFF_CLIPS_REASON,
    TIMELINE_OFF_OVERRIDE_REASON,
    TIMELINE_OFF_RECORD_REASON,
    ClipEditor,
    clear_clip_selection,
    clip_selection_allowed,
    extend_clip_selection,
    select_clip,
    set_clip_selection,
    snap_for_session,
    step_clip_selection,
    strip_clips,
    toggle_clip_selected,
)
from cleave.viz.clip_clipboard import ClipClipboard
from cleave.viz.clip_presets import (
    clip_preset_lock_reason,
    layers_label,
    start_new_clips,
)
from cleave.viz.edit_history import EditHistory
from cleave.viz.overlay_items import text_layer_id_of
from cleave.viz.strip_rows import (
    is_text_key,
    strip_row_count,
    strip_row_key,
    strip_row_layer,
)
from cleave.viz.text_layer_controls import TextLayerControls, TextLayersControls
from cleave.viz.timeline_text_edits import TextClipEditor

def _next_option(options: tuple, current: object) -> object:
    """Option after *current*, wrapping; the first when *current* is not listed."""
    try:
        index = options.index(current)
    except ValueError:
        index = 0
    return options[(index + 1) % len(options)]


_LAYER_KEY_INDEX: dict[int, int] = {
    pygame.K_1: 0,
    pygame.K_2: 1,
    pygame.K_3: 2,
    pygame.K_4: 3,
    pygame.K_5: 4,
    pygame.K_6: 5,
    pygame.K_7: 6,
    pygame.K_8: 7,
    pygame.K_KP1: 0,
    pygame.K_KP2: 1,
    pygame.K_KP3: 2,
    pygame.K_KP4: 3,
    pygame.K_KP5: 4,
    pygame.K_KP6: 5,
    pygame.K_KP7: 6,
    pygame.K_KP8: 7,
}


# Opacity, blend, and cut act on a layer's clips only, and arm on its row.
_LAYER_CLIP_KEYS = frozenset(
    (pygame.K_COMMA, pygame.K_PERIOD, pygame.K_b, pygame.K_c)
)
_LAYER_ROW_KEYS = _LAYER_CLIP_KEYS | {pygame.K_a}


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
        on_focus_row: Callable[[int], None] | None = None,
        on_select_song_marker: Callable[[int], None] | None = None,
        on_seek: Callable[[float], None] | None = None,
        on_browse_clip_preset: Callable[[str], None] | None = None,
        on_browse_list_preset: Callable[[str, int], None] | None = None,
        on_convert_to_each_clip: Callable[[str], None] | None = None,
        on_notification: Callable[[str], None] | None = None,
        beat_times: Sequence[float] = (),
        bar_times: Sequence[float] = (),
        clip_editor: ClipEditor | None = None,
        text_clip_editor: TextClipEditor | None = None,
        text_layers: TextLayersControls | None = None,
        clip_clipboard: ClipClipboard | None = None,
        layer_mutations: LayerMutations | None = None,
    ) -> None:
        self.session = session
        self._on_browse_clip_preset = on_browse_clip_preset
        self._on_browse_list_preset = on_browse_list_preset
        self._on_convert_to_each_clip = on_convert_to_each_clip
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
        self._on_focus_row = on_focus_row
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

    def handle_keydown(self, event: pygame.event.Event) -> bool:
        if event.key == pygame.K_ESCAPE:
            if self.clip_editor.dragging or self.text_clip_editor.dragging:
                # Esc during a drag puts the clip back and stays on the strip.
                self.clip_editor.cancel_drag()
                self.text_clip_editor.cancel_drag()
            elif not self.session.timeline.recording:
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

        if is_text_key(self._focused_row()) and self._handle_text_row_key(event):
            return True

        # Before the lock, which swallows keys: a timeline that is off says so.
        if self._layer_rows_read_only and self._handle_timeline_off_key(event):
            return True

        if self.session.timeline.locked:
            # Locked: strip stays viewable; Left/Right select clips, Enter seeks
            # to the selected clip, and Space still toggles transport. Clip and
            # record mutations stay blocked.
            locked_allowed = event.key in (pygame.K_LEFT, pygame.K_RIGHT)
            if event.key == pygame.K_RETURN and not mod_shift(event.mod):
                locked_allowed = True
            if event.key == pygame.K_SPACE and not mod_ctrl(event.mod):
                locked_allowed = True
            if not locked_allowed:
                return True

        if event.key == pygame.K_r:
            self.toggle_record()
            return True

        if event.key == pygame.K_SPACE and mod_ctrl(event.mod):
            if self.session.timeline.recording:
                self._stop_record_and_pause()
            else:
                self._start_record()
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

        if event.key in _LAYER_KEY_INDEX:
            tl = self.session.timeline
            if mod_ctrl(event.mod):
                if tl.recording:
                    slot = self._slot_for_layer_index(_LAYER_KEY_INDEX[event.key])
                    if slot is not None:
                        self._drop_hold_cue_at(
                            slot, tap_sec(self.playback, self.duration_sec)
                        )
                return True

            slot = self._slot_for_layer_index(_LAYER_KEY_INDEX[event.key])
            if slot is not None:
                self._toggle_slot_visibility(slot)
            return True

        if event.key == pygame.K_RETURN and mod_shift(event.mod):
            if not self.session.timeline.recording:
                self.toggle_override(self._focused_row())
            return True

        if event.key == pygame.K_RETURN:
            if not self.session.timeline.recording:
                self._seek_to_selected_clip()
            return True

        if event.key == pygame.K_a:
            self._toggle_arm(self._focused_row())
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

    def _handle_text_row_key(self, event: pygame.event.Event) -> bool:
        """Clip keys on a text row, which follow the Overlay lock and not the
        timeline's. Keys for what only a layer has do nothing there."""
        if event.key == pygame.K_k and mod_ctrl(event.mod):
            self.split_at_playhead()
            return True
        if delete_key_pressed(event):
            self.text_clip_editor.prompt_delete_selected(self._focused_row())
            return True
        if event.key == pygame.K_RETURN:
            return mod_shift(event.mod)
        return event.key in _LAYER_ROW_KEYS

    @property
    def _layer_rows_read_only(self) -> bool:
        """The timeline is off, so layer rows show clips Cleave placed. A take
        still running when it went off keeps its keys until it stops."""
        tl = self.session.timeline
        return not tl.enabled and not tl.recording

    def _handle_timeline_off_key(self, event: pygame.event.Event) -> bool:
        """Keys that act on layers while the timeline is off, whatever its lock
        says: number keys switch layers, and the rest say why they do nothing."""
        ctrl = mod_ctrl(event.mod)
        if event.key in _LAYER_KEY_INDEX:
            slot = self._slot_for_layer_index(_LAYER_KEY_INDEX[event.key])
            if slot is not None and not ctrl:
                self._toggle_slot_visibility(slot)
            return True
        if event.key in (pygame.K_r, pygame.K_a) or (
            event.key == pygame.K_SPACE and ctrl
        ):
            self._notify(TIMELINE_OFF_RECORD_REASON)
            return True
        if event.key == pygame.K_RETURN and mod_shift(event.mod):
            self._notify(TIMELINE_OFF_OVERRIDE_REASON)
            return True
        if (
            event.key in _LAYER_CLIP_KEYS
            or (event.key == pygame.K_k and ctrl)
            or delete_key_pressed(event)
        ):
            self._notify(TIMELINE_OFF_CLIPS_REASON)
            return True
        return False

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

    def stop_recording(self) -> None:
        """Stop an in-progress timeline take without closing the panel."""
        self._stop_record()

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
        return True

    def select_only_clip_at(self, slot: str, t_sec: float) -> None:
        """Select just the clip on *slot* covering *t_sec*."""
        start = self._clip_start_at(slot, t_sec)
        if start is not None:
            select_clip(self.session, slot, start)

    def toggle_clip_at(self, slot: str, t_sec: float) -> bool:
        """Add the clip covering *t_sec* to the selection, or take it out (Ctrl+click)."""
        start = self._clip_start_at(slot, t_sec)
        if start is None:
            return False
        toggle_clip_selected(self.session, slot, start)
        return True

    def extend_clip_selection_at(self, slot: str, t_sec: float) -> bool:
        """Extend the selection from the anchor clip to the clip covering *t_sec* (Shift+click)."""
        start = self._clip_start_at(slot, t_sec)
        if start is None:
            return False
        extend_clip_selection(self.session, slot, start, self.duration_sec)
        return True

    def clip_selected_at(self, slot: str, t_sec: float) -> bool:
        """Whether the clip covering *t_sec* is selected along with others."""
        start = self._clip_start_at(slot, t_sec)
        selection = self.session.timeline.clip_selection
        return start is not None and selection.multiple and selection.contains(slot, start)

    def clear_clip_selection(self) -> None:
        if clip_selection_allowed(self.session):
            clear_clip_selection(self.session)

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
            self.open_text_at(slot, t_sec)
            return
        editor = self.clip_editor
        if editor.allowed and not editor.add_clip_at(slot, t_sec):
            self._notify("No room for a clip there")

    def editor_for(self, key: str) -> ClipEditor | TextClipEditor:
        """What edits the clips on the row *key*."""
        return self.text_clip_editor if is_text_key(key) else self.clip_editor

    def text_layer(self, key: str) -> TextLayerControls | None:
        """The text on the row *key*, or None on a layer's."""
        layer_id = text_layer_id_of(key)
        return None if layer_id is None else self.text_layers.layer(layer_id)

    def open_text_at(self, key: str, t_sec: float) -> bool:
        """Edit the words of the text clip at *t_sec*, or add one in a gap and
        edit its words. False on a layer row, and where text cannot be edited."""
        layer_id = text_layer_id_of(key)
        if layer_id is None or not self.text_clip_editor.allowed:
            return False
        if self.select_clip_at(key, t_sec):
            self.text_layers.prompt_clip_text(layer_id)
        elif self.text_clip_editor.add_clip_at(key, t_sec):
            self.text_layers.prompt_new_clip(layer_id)
        else:
            self._notify("No room for a clip there")
        return True

    def playhead_sec(self) -> float:
        return current_sec(self.playback, self.duration_sec)

    def browse_clip_preset(self, slot: str) -> None:
        """Open the preset browser to replace *slot*'s selected clip's preset."""
        if self._on_browse_clip_preset is not None:
            self._on_browse_clip_preset(slot)

    def browse_list_preset(self, slot: str, index: int) -> None:
        """Open the preset browser to replace *slot*'s preset list entry *index*."""
        if self._on_browse_list_preset is not None:
            self._on_browse_list_preset(slot, index)

    def convert_to_each_clip(self, slot: str) -> None:
        """Turn *slot*'s timer presets into clips that hold their own."""
        if self._on_convert_to_each_clip is not None:
            self._on_convert_to_each_clip(slot)

    def split_at_playhead(self) -> None:
        """Split the focused row's clip under the playhead in two (Ctrl+K).

        With several clips selected, splits each selected clip the playhead
        crosses instead.
        """
        slot = self._focused_row()
        editor = self.editor_for(slot)
        if not editor.allowed:
            return
        playhead = current_sec(self.playback, self.duration_sec)
        if self.session.timeline.clip_selection.multiple and editor.targets(slot):
            if not editor.split_selected_at(slot, playhead):
                self._notify("No selected clip to split at the playhead")
            return
        if not editor.split_at(slot, playhead):
            self._notify("No clip to split at the playhead")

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
        """Start or stop recording armed rows (R). Blocked while locked, and
        while the timeline is off."""
        if self._layer_rows_read_only:
            self._notify(TIMELINE_OFF_RECORD_REASON)
            return
        if self.session.timeline.locked:
            return
        if self.session.timeline.recording:
            self._stop_record()
        else:
            self._start_record()

    def toggle_arm_row(self, row: int) -> None:
        """Focus *row* and toggle its arm, as A does. Blocked while locked, and
        while the timeline is off."""
        self.focus_row(row)
        if self._layer_rows_read_only:
            self._notify(TIMELINE_OFF_RECORD_REASON)
            return
        if self.session.timeline.locked:
            return
        slot = strip_row_layer(self.session, row)
        if slot is not None:
            self._toggle_arm(slot)

    def toggle_row_visibility(self, row: int) -> None:
        """Focus *row* and toggle its visibility, as its number key does, or
        turn its text on or off."""
        self.focus_row(row)
        text = self.text_layer(self.row_key(row) or "")
        if text is not None:
            if not self.text_layers.locked:
                text.set_enabled(not text.look().enabled)
            return
        slot = strip_row_layer(self.session, row)
        if slot is not None:
            self._toggle_slot_visibility(slot)

    def toggle_row_solo(self, row: int) -> None:
        """Focus *row* and solo its layer, or end the solo if it has it."""
        self.focus_row(row)
        slot = strip_row_layer(self.session, row)
        if slot is None:
            return
        if self.session.solo_slot == slot:
            self.layer_mutations.exit_solo(slot)
        else:
            self.layer_mutations.enter_solo(slot)

    def release_row_override(self, row: int) -> None:
        """Focus *row* and hand it back to the timeline if it is overridden."""
        self.focus_row(row)
        if self.row_override_releasable(row):
            slot = strip_row_layer(self.session, row)
            assert slot is not None
            self.toggle_override(slot)

    def strip_target_pressable(self, target: str, row: int | None) -> bool:
        """Whether a press on a strip control would act right now.

        Play and the grid button always do. Record needs the timeline on and
        unlocked and an armed row, or a take to stop. A row's arm button follows
        ``row_arm_available``, its solo button always acts, its eye follows
        ``row_visibility_toggleable``, and its back-to-timeline button
        ``row_override_releasable``. A text row's eye needs the Overlay
        unlocked. A row label only selects.
        """
        tl = self.session.timeline
        if target in ("play", "grid"):
            return True
        if target == "record":
            return (
                not tl.locked
                and not self._layer_rows_read_only
                and (tl.recording or bool(tl.armed_slots))
            )
        if row is None:
            return False
        if is_text_key(self.row_key(row)):
            return target == "eye" and not self.text_layers.locked
        if strip_row_layer(self.session, row) is None:
            return False
        if target == "arm":
            return self.row_arm_available(row)
        if target == "solo":
            return True
        if target == "eye":
            return self.row_visibility_toggleable(row)
        if target == "release":
            return self.row_override_releasable(row)
        return False

    def row_visibility_toggleable(self, row: int) -> bool:
        """Whether ``toggle_row_visibility`` would change *row* right now.

        Outside a take, any unarmed row: a row the timeline drives takes an
        override. An armed row waits for the take. While recording, only an
        armed row. With the timeline off, any layer that is not locked.
        """
        slot = strip_row_layer(self.session, row)
        if slot is None:
            return False
        if self._layer_rows_read_only:
            return not self.session.layers[slot].locked
        tl = self.session.timeline
        if tl.recording:
            return slot in tl.armed_slots and slot in tl.record_baseline
        return slot not in tl.armed_slots

    def row_override_releasable(self, row: int) -> bool:
        """Whether *row* has an override to hand back, outside a take. None
        applies while the timeline is off."""
        slot = strip_row_layer(self.session, row)
        tl = self.session.timeline
        return (
            slot is not None
            and tl.enabled
            and not tl.recording
            and slot in tl.override_slots
        )

    def row_solo(self, row: int) -> bool:
        """Whether *row*'s layer is the soloed one."""
        slot = strip_row_layer(self.session, row)
        return slot is not None and self.session.solo_slot == slot

    def row_arm_available(self, row: int) -> bool:
        """Whether ``toggle_arm_row`` would arm or disarm *row* right now."""
        if self.session.timeline.locked or self._layer_rows_read_only:
            return False
        slot = strip_row_layer(self.session, row)
        if slot is None:
            return False
        return (
            slot in self.session.timeline.armed_slots
            or clip_preset_lock_reason(self.session, slot) is None
        )

    def row_key(self, row: int) -> str | None:
        """The key of strip *row* (``strip_rows``), or None past the last one."""
        return strip_row_key(self.session, row)

    def row_visible(self, row: int) -> bool:
        """Whether *row*'s layer shows at the playhead right now."""
        slot = strip_row_layer(self.session, row)
        if slot is None:
            return False
        return layer_enabled_in_mix(
            self.session, slot, current_sec(self.playback, self.duration_sec)
        )

    def toggle_override(self, slot: str) -> None:
        """Start or release a visibility override on *slot* (Shift+Enter).

        Starting holds the layer as it shows now; releasing hands it back to
        the timeline. Blocked while recording or the timeline is off, and an
        armed row cannot start one.
        """
        if self._layer_rows_read_only:
            self._notify(TIMELINE_OFF_OVERRIDE_REASON)
            return
        tl = self.session.timeline
        if tl.recording:
            return
        if slot in tl.override_slots:
            tl.override_slots.discard(slot)
            tl.override_visible.pop(slot, None)
        elif slot in tl.armed_slots:
            return
        else:
            t_sec = current_sec(self.playback, self.duration_sec)
            tl.override_visible[slot] = layer_enabled_in_mix(
                self.session, slot, t_sec
            )
            tl.override_slots.add(slot)
        self._refresh_visibility()

    def release_all_overrides(self) -> None:
        """Hand every overridden row back to the timeline."""
        tl = self.session.timeline
        if not tl.override_slots:
            return
        tl.override_slots.clear()
        tl.override_visible.clear()
        self._refresh_visibility()

    def _toggle_slot_visibility(self, slot: str) -> None:
        """What the row's eye and number key do: flip an armed layer in a take,
        else the override, or the layer's own switch while the timeline is off."""
        tl = self.session.timeline
        if self._layer_rows_read_only:
            layer = self.session.layers[slot]
            if layer.locked:
                label = layers_label(self.session, (slot,))
                self._notify(f"Unlock {label} to turn it on or off")
                return
            self.layer_mutations.set_enabled(slot, not layer.enabled)
            return
        if tl.recording:
            self._toggle_armed_layer_at(
                slot, tap_sec(self.playback, self.duration_sec)
            )
        elif slot not in tl.armed_slots:
            # A row the timeline drives takes an override, then flips.
            if slot not in tl.override_slots:
                self.toggle_override(slot)
            tl.override_visible[slot] = not tl.override_visible.get(slot, True)
            self._refresh_visibility()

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

    def _record_on_level(self, slot: str, t_sec: float) -> float:
        """Level a take starts at for a row that is showing at *t_sec*.

        The lane's own level there, or its last on level when the row shows
        only by an override.
        """
        committed = timeline_committed_level(self.session, slot, t_sec)
        if committed > LEVEL_EPS:
            return committed
        return lane_last_on_level(
            self.session.timeline.lanes.get(slot) or empty_lane(), t_sec
        )

    def _toggle_arm(self, slot: str) -> None:
        tl = self.session.timeline
        armed = tl.armed_slots
        if slot in armed:
            armed.discard(slot)
            if tl.recording and slot in tl.record_baseline:
                self._commit_recording_slot(slot)
        else:
            # A take gives clips presets, which a locked layer keeps.
            reason = clip_preset_lock_reason(self.session, slot)
            if reason is not None:
                self._notify(reason)
                return
            armed.add(slot)
            # Arming hands an overridden row back to the timeline.
            if slot in tl.override_slots:
                tl.override_slots.discard(slot)
                tl.override_visible.pop(slot, None)
                self._refresh_visibility()
            if tl.recording:
                t_sec = tap_sec(self.playback, self.duration_sec)
                tl.record_baseline[slot] = (
                    self._record_on_level(slot, t_sec)
                    if layer_enabled_in_mix(self.session, slot, t_sec)
                    else 0.0
                )
                tl.record_slot_start_sec[slot] = self._snap_placement(t_sec)
                self._last_toggle_t.pop(slot, None)
                self._refresh_visibility()
        tl.arm_flash_start_ms[slot] = pygame.time.get_ticks()

    def _punch_take(
        self, record_start: float, punch_end: float, slots: set[str]
    ) -> None:
        """Write the take to the lanes; its hold clips take spare presets."""
        build_record_punch_cues(
            self.session, record_start, punch_end, slots=slots
        )
        for slot in slots:
            start_new_clips(
                self.session,
                slot,
                self.duration_sec,
                [cue.t for cue in self.session.timeline.record_buffer.get(slot, [])],
            )

    def _commit_recording_slot(self, slot: str) -> None:
        tl = self.session.timeline
        record_start = tl.record_start_sec
        if record_start is None or slot not in tl.record_baseline:
            return

        record_stop = self._snap_placement(
            tap_sec(self.playback, self.duration_sec)
        )
        punch_end = self._snap_placement(
            max(record_stop, tl.record_high_water_mark or record_stop)
        )
        self._punch_take(record_start, punch_end, {slot})
        tl.record_baseline.pop(slot, None)
        tl.record_buffer.pop(slot, None)
        tl.record_slot_start_sec.pop(slot, None)
        self._last_toggle_t.pop(slot, None)

        if not tl.armed_slots:
            tl.recording = False
            tl.record_start_sec = None
            tl.record_buffer = {}
            tl.record_baseline = {}
            tl.record_slot_start_sec = {}
            tl.record_high_water_mark = None
            self._last_toggle_t = {}
            self.clip_editor.history.commit()

        if self._on_visibility_change is not None:
            self._on_visibility_change()

    def _start_record(self) -> None:
        tl = self.session.timeline
        if not tl.armed_slots:
            self._notify("Arm at least one layer to record")
            return
        for slot in self.session.layer_z_order:
            reason = clip_preset_lock_reason(self.session, slot)
            if slot in tl.armed_slots and reason is not None:
                self._notify(reason)
                return

        t_sec = tap_sec(self.playback, self.duration_sec)
        snapped = self._snap_placement(t_sec)
        tl.record_baseline = {
            stem: (
                self._record_on_level(stem, t_sec)
                if layer_enabled_in_mix(self.session, stem, t_sec)
                else 0.0
            )
            for stem in tl.armed_slots
        }
        tl.record_slot_start_sec = {stem: snapped for stem in tl.armed_slots}

        if self.playback.paused:
            toggle_pause(self.playback, self.duration_sec)

        # The take records as one undo step, from these lanes to the stop.
        self.clip_editor.history.begin("Record take")
        tl.recording = True
        tl.record_start_sec = snapped
        tl.record_buffer = {}
        tl.record_high_water_mark = None
        self._last_toggle_t = {}

        self._refresh_visibility()

    def _stop_record(self) -> None:
        tl = self.session.timeline
        record_start = tl.record_start_sec
        if record_start is None:
            tl.recording = False
            tl.record_buffer = {}
            tl.record_baseline = {}
            tl.record_slot_start_sec = {}
            tl.record_high_water_mark = None
            self.clip_editor.history.commit()
            return

        record_stop = self._snap_placement(
            tap_sec(self.playback, self.duration_sec)
        )
        punch_end = self._snap_placement(
            max(record_stop, tl.record_high_water_mark or record_stop)
        )
        self._punch_take(record_start, punch_end, set(tl.record_baseline))
        tl.recording = False
        tl.record_start_sec = None
        tl.record_buffer = {}
        tl.record_baseline = {}
        tl.record_slot_start_sec = {}
        tl.record_high_water_mark = None
        self._last_toggle_t = {}
        self.clip_editor.history.commit()

        if self._on_visibility_change is not None:
            self._on_visibility_change()

    def _stop_record_and_pause(self) -> None:
        self._stop_record()
        if not self.playback.paused:
            toggle_pause(self.playback, self.duration_sec)

    def _refresh_visibility(self) -> None:
        if self._on_visibility_change is not None:
            self._on_visibility_change()

    def _toggle_armed_layer_at(self, slot: str, t_sec: float) -> None:
        tl = self.session.timeline
        if slot not in tl.armed_slots or slot not in tl.record_baseline:
            return
        if not should_accept_toggle(self._last_toggle_t.get(slot), t_sec):
            return

        snapped = self._snap_placement(t_sec)
        # A press snapped ahead of the playhead still flips the pending state.
        pending_t = max(t_sec, snapped)
        current_on = (
            armed_recording_level(self.session, slot, pending_t) > LEVEL_EPS
        )
        # Turning on takes the lane's authored level, not full.
        on_level = lane_last_on_level(
            tl.lanes.get(slot) or empty_lane(), snapped
        )
        tl.record_buffer.setdefault(slot, []).append(
            SlotCue(t=snapped, level=0.0 if current_on else on_level)
        )
        self._last_toggle_t[slot] = t_sec

        if self._on_visibility_change is not None:
            self._on_visibility_change()

    def _drop_hold_cue_at(self, slot: str, t_sec: float) -> None:
        tl = self.session.timeline
        if slot not in tl.armed_slots or slot not in tl.record_baseline:
            return
        if not should_accept_toggle(self._last_toggle_t.get(slot), t_sec):
            return

        snapped = self._snap_placement(t_sec)
        level = armed_recording_level(self.session, slot, max(t_sec, snapped))
        tl.record_buffer.setdefault(slot, []).append(
            SlotCue(t=snapped, level=level, anchor=True)
        )
        self._last_toggle_t[slot] = t_sec

        if self._on_visibility_change is not None:
            self._on_visibility_change()

    def _fill_record_at_seek(self, old_t: float, new_t: float) -> None:
        tl = self.session.timeline
        skip_start = min(old_t, new_t)
        skip_end = max(old_t, new_t)
        for slot in list(tl.armed_slots):
            if slot not in tl.record_baseline:
                continue
            level = armed_recording_level(self.session, slot, old_t)
            buf = tl.record_buffer.get(slot, [])
            kept = [
                cue for cue in buf if not (skip_start <= cue.t <= skip_end)
            ]
            tl.record_buffer[slot] = canonicalize(
                tl.record_baseline[slot],
                kept + [SlotCue(t=skip_start, level=level)],
            )
            self._last_toggle_t.pop(slot, None)
        tl.record_high_water_mark = max(tl.record_high_water_mark or 0.0, old_t)
        if tl.record_start_sec is not None and new_t < tl.record_start_sec:
            prior_start = tl.record_start_sec
            tl.record_start_sec = new_t
            for slot, slot_start in list(tl.record_slot_start_sec.items()):
                if slot_start == prior_start:
                    tl.record_slot_start_sec[slot] = new_t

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
        """Move the playhead to *t_sec*; recording fills the skipped range."""
        target = max(0.0, min(self.duration_sec, t_sec))
        delta_sec = target - current_sec(self.playback, self.duration_sec)
        if abs(delta_sec) < 1e-6:
            return
        self._seek_by(delta_sec)

    def _seek_by(self, delta_sec: float) -> None:
        if self.session.timeline.recording:
            old_t = current_sec(self.playback, self.duration_sec)
            new_t = max(0.0, min(self.duration_sec, old_t + delta_sec))
            self._fill_record_at_seek(old_t, new_t)
            self._refresh_visibility()
        if self._on_seek is not None:
            self._on_seek(delta_sec)
        else:
            seek(self.playback, delta_sec, self.duration_sec)
