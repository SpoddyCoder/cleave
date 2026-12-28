"""Context menu items for a point in song time on the timeline strip.

A right-click on the ruler, or on a row away from any cue, gets a Drop song
marker submenu: at the playhead (the Ctrl+Enter path), or at the clicked
time. On a song marker the marker's items replace them: seek to it, play
from it, set its type and intensity, and delete it. The ruler also
lists Undo and Redo and a Timeline submenu of the timeline commands
(Generate, Snap, Set cut type, Reset); a row keeps its menu short and leaves
them out. Commands come
from ``commands.py`` through ``command_menu_item``, so they share the menu
bar's label, shortcut, and enabled state.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from cleave.song_markers import (
    DEFAULT_SONG_MARKER_TYPE,
    SONG_INTENSITIES,
    SONG_MARKER_TYPES,
    format_marker_time,
    song_marker_type_display,
)
from cleave.viz.commands import (
    CommandContext,
    command_by_id,
    command_context,
    command_menu_item,
)
from cleave.viz.context_menu import (
    CONTEXT_SEPARATOR,
    ContextMenuEntry,
    ContextMenuItem,
    ContextSubmenu,
)
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.timeline_clip_edits import TIMELINE_OFF_CLIPS_REASON

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls

# These edit the clips on the rows, so they need the timeline on. Generate and
# Reset turn it on.
_CLIP_COMMAND_IDS = frozenset(
    ("timeline.snap_clips", "timeline.snap_to_markers", "timeline.set_cut_type")
)
_TIMELINE_COMMAND_IDS: tuple[str, ...] = (
    "timeline.generate",
    "timeline.snap_clips",
    "timeline.snap_to_markers",
    "timeline.set_cut_type",
    "timeline.reset",
)


class StripTransport(Protocol):
    @property
    def paused(self) -> bool: ...

    def seek_to(self, t_sec: float) -> None: ...

    def toggle_transport(self) -> None: ...


class TimelineTimeMenu:
    """Builds the time items for a clicked point on the strip."""

    def __init__(self, controls: TuningControls, transport: StripTransport) -> None:
        self._controls = controls
        self._transport = transport

    def entries(
        self,
        t_sec: float,
        tolerance_sec: float,
        *,
        commands: bool,
        marker_index: int | None = None,
        marker_selected: bool = True,
    ) -> tuple[ContextMenuEntry, ...]:
        """Items at *t_sec*, or for song marker *marker_index* when given.

        *commands* adds Undo, Redo, and the timeline commands.
        *marker_selected* False (a clip keeps the selection) leaves the Delete
        key off the marker's delete item, since the key acts on the clip.
        """
        marker_items = (
            self._marker_items(marker_index, marker_selected)
            if marker_index is not None
            else None
        )
        time_items = (
            marker_items if marker_items is not None else self._time_items(t_sec)
        )
        if not commands:
            return time_items
        return (
            *time_items,
            CONTEXT_SEPARATOR,
            *self._history_items(),
            CONTEXT_SEPARATOR,
            self._command_submenu(),
        )

    def _play_from(self, t_sec: float) -> None:
        transport = self._transport
        transport.seek_to(t_sec)
        if transport.paused:
            transport.toggle_transport()

    def _time_items(self, t_sec: float) -> tuple[ContextMenuEntry, ...]:
        markers = self._controls.song_markers
        recording = bool(self._controls.session.timeline.recording)
        hint = "Stop recording to drop markers" if recording else None
        return (
            ContextSubmenu(
                id="timeline.time.drop_marker",
                label="Drop song marker",
                items=(
                    ContextMenuItem(
                        id="timeline.time.drop_marker.playhead",
                        label="At playhead",
                        run=markers.drop,
                        enabled=not recording,
                        shortcut="Ctrl+Enter",
                        hint=hint,
                    ),
                    ContextMenuItem(
                        id="timeline.time.drop_marker.here",
                        label="Here",
                        run=lambda: markers.drop_at(t_sec),
                        enabled=not recording,
                        hint=hint,
                    ),
                ),
                enabled=not recording,
                hint=hint,
            ),
            ContextSubmenu(
                id="timeline.time.drop_section",
                label="Drop section here",
                items=tuple(
                    ContextMenuItem(
                        id=f"timeline.time.drop_section.{marker_type}",
                        label=marker_type,
                        run=lambda marker_type=marker_type: markers.drop_at(
                            t_sec, marker_type
                        ),
                        enabled=not recording,
                        hint=hint,
                    )
                    for marker_type in SONG_MARKER_TYPES
                    if marker_type != DEFAULT_SONG_MARKER_TYPE
                ),
                enabled=not recording,
                hint=hint,
            ),
        )

    def _marker_items(
        self, index: int, selected: bool
    ) -> tuple[ContextMenuEntry, ...] | None:
        """Seek, play, type, intensity, and delete for song marker *index*; None when gone."""
        session_markers = self._controls.session.song_markers.markers
        if not 0 <= index < len(session_markers):
            return None
        marker = session_markers[index]
        transport = self._transport
        markers = self._controls.song_markers
        recording = bool(self._controls.session.timeline.recording)
        hint = "Stop recording to edit markers" if recording else None
        type_items = tuple(
            ContextMenuItem(
                id=f"timeline.marker.type.{marker_type}",
                label=song_marker_type_display(marker_type),
                run=lambda marker_type=marker_type: markers.set_type(
                    index, marker_type
                ),
                enabled=not recording,
                checked=marker_type == marker.marker_type,
                hint=hint,
            )
            for marker_type in SONG_MARKER_TYPES
        )
        intensity_items = tuple(
            ContextMenuItem(
                id=f"timeline.marker.intensity.{intensity}",
                label=intensity,
                run=lambda intensity=intensity: markers.set_intensity(
                    index, intensity
                ),
                enabled=not recording,
                checked=intensity == marker.intensity,
                hint=hint,
            )
            for intensity in SONG_INTENSITIES
        )
        return (
            ContextMenuItem(
                id="timeline.marker.seek",
                label="Seek to marker",
                run=lambda: transport.seek_to(marker.time),
            ),
            ContextMenuItem(
                id="timeline.marker.play",
                label="Play from marker",
                run=lambda: self._play_from(marker.time),
            ),
            CONTEXT_SEPARATOR,
            ContextSubmenu(
                id="timeline.marker.type",
                label="Type",
                items=type_items,
                enabled=not recording,
                hint=hint,
            ),
            ContextSubmenu(
                id="timeline.marker.intensity",
                label="Intensity",
                items=intensity_items,
                enabled=not recording,
                hint=hint,
            ),
            ContextMenuItem(
                id="timeline.marker.delete",
                label=f"Delete marker {format_marker_time(marker.time)}…",
                run=lambda: markers.prompt_delete(index),
                enabled=not recording,
                shortcut="Delete" if selected else None,
                hint=hint,
            ),
        )

    def _history_items(self) -> tuple[ContextMenuItem, ...]:
        controls = self._controls
        history = controls.edit_history
        ctx = command_context(controls)
        undo_label = history.undo_label
        redo_label = history.redo_label
        return (
            command_menu_item(
                command_by_id("edit.undo"),
                controls,
                label=f"Undo {undo_label}" if undo_label else "Undo",
                disabled_hint=_history_hint(ctx, ctx.can_undo, "undo"),
            ),
            command_menu_item(
                command_by_id("edit.redo"),
                controls,
                label=f"Redo {redo_label}" if redo_label else "Redo",
                disabled_hint=_history_hint(ctx, ctx.can_redo, "redo"),
            ),
        )

    def _command_submenu(self) -> ContextSubmenu:
        """The timeline commands, disabled as one while the timeline is blocked.
        Those that edit clips are disabled while it is off."""
        controls = self._controls
        hint = _timeline_edit_hint(command_context(controls))
        off = not controls.session.timeline.enabled
        return ContextSubmenu(
            id="timeline.commands",
            label="Timeline",
            items=tuple(
                command_menu_item(
                    command_by_id(command_id),
                    controls,
                    enabled=not (off and command_id in _CLIP_COMMAND_IDS),
                    disabled_hint=hint or TIMELINE_OFF_CLIPS_REASON,
                )
                for command_id in _TIMELINE_COMMAND_IDS
            ),
            enabled=hint is None,
            hint=hint,
        )


def _timeline_edit_hint(ctx: CommandContext) -> str | None:
    if is_preset_curation_mode(ctx.editor_mode):
        return "Leave preset curation to edit the timeline"
    if ctx.timeline_locked:
        return "Unlock the timeline to edit"
    return None


def _history_hint(ctx: CommandContext, available: bool, verb: str) -> str | None:
    edit_hint = _timeline_edit_hint(ctx)
    if edit_hint is not None:
        return edit_hint
    if ctx.timeline_recording:
        return f"Stop recording to {verb}"
    if not available:
        return f"Nothing to {verb}"
    return None
