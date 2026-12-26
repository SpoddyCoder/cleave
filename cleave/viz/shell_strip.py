"""Pointer forwarding from the shell to the timeline strip."""

from __future__ import annotations

import pygame
from imgui_bundle import imgui

from cleave.song_markers import DEFAULT_SONG_MARKER_TYPE, format_marker_time
from cleave.viz.pointer_cursor import PointerShape
from cleave.viz.shell_context import ShellContext
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_widgets import rect_has_point
from cleave.viz.timeline_pointer import TimelinePointer
from cleave.viz.preset_schedule import label_at, row_labels, row_presets
from cleave.viz.tooltips import show_tooltip


def strip_record_tooltip(*, recording: bool, armed: bool, locked: bool) -> str:
    """Hover text for the corner record button."""
    if recording:
        return "Stop recording"
    if locked:
        return "Locked: unlock the timeline to record"
    return "Record the armed layers" if armed else "Arm a layer to record it"


def strip_arm_tooltip(*, armed: bool, locked: bool) -> str:
    """Hover text for a strip row's arm button."""
    if locked:
        return "Locked: unlock the timeline to arm"
    return "Disarm" if armed else "Arm for recording"


def strip_solo_tooltip(*, solo: bool) -> str:
    """Hover text for a strip row's solo button."""
    return "End solo" if solo else "Solo this layer"


def strip_eye_tooltip(*, overridden: bool, recording: bool, armed: bool) -> str:
    """Hover text for a strip row's live visibility eye."""
    if recording:
        if armed:
            return "Click to record show / hide"
        return "Arm this row to record show / hide"
    if armed:
        return "Armed: press record to record show / hide"
    if overridden:
        return "Override: click to show / hide"
    return "Show / hide, taking over from the timeline"


def strip_release_tooltip(*, recording: bool) -> str:
    """Hover text for a strip row's back-to-timeline button."""
    if recording:
        return "Stop recording to hand back to the timeline"
    return "Back to timeline"


class StripPointerRouter:
    """Forwards the pointer to the open timeline strip."""

    def __init__(
        self, context: ShellContext, pointer: TimelinePointer | None
    ) -> None:
        self._ctx = context
        self.pointer = pointer

    def has_scope(self) -> bool:
        return (
            self._ctx.controls.shell_focus.region is ShellRegion.TIMELINE
            and self._ctx.controls.session.timeline.panel_open
        )

    def under(self, x: float, y: float) -> TimelinePointer | None:
        """The strip pointer when (*x*, *y*) is on the open strip."""
        pointer = self.pointer
        layout = self._ctx.layout
        if pointer is None or layout is None:
            return None
        if not self._ctx.controls.session.timeline.panel_open:
            return None
        if layout.timeline[3] > 0 and rect_has_point(layout.timeline, x, y):
            return pointer
        return None

    def press(self, x: float, y: float, button: int = 0) -> None:
        """Press on the open strip: focus a row, select clips, seek, or pan."""
        pointer = self.under(x, y)
        if pointer is not None:
            mods = pygame.key.get_mods()
            pointer.press(
                x,
                y,
                button,
                ctrl=bool(mods & pygame.KMOD_CTRL),
                shift=bool(mods & pygame.KMOD_SHIFT),
            )

    def wheel(
        self, event: pygame.event.Event, pos: tuple[float, float] | None
    ) -> bool:
        """Wheel at *pos* over the open strip zooms or pans it. False leaves it to ImGui."""
        if pos is None:
            return False
        x, y = pos
        if self._ctx.top_layer.captures_pointer(x, y):
            return False
        pointer = self.under(x, y)
        if pointer is None:
            return False
        shift = bool(pygame.key.get_mods() & pygame.KMOD_SHIFT)
        pointer.wheel(x, float(event.x), float(event.y), shift=shift)
        return True

    def cancel(self) -> None:
        if self.pointer is not None:
            self.pointer.cancel()

    def clear_hover(self) -> None:
        if self.pointer is not None:
            self.pointer.clear_hover()

    def show_button_tooltip(self) -> None:
        """Say what a row header button does on click."""
        pointer = self.pointer
        if pointer is None or pointer.scrubbing or pointer.panning:
            return
        dragged = pointer.dragged_marker
        if dragged is not None:
            self._show_marker_tooltip(dragged)
            return
        if imgui.is_any_mouse_down():
            return
        session = self._ctx.controls.session
        timeline = session.timeline
        hover = timeline.strip_hover
        if not timeline.panel_open:
            return
        if timeline.strip_hover_marker is not None:
            self._show_marker_tooltip(timeline.strip_hover_marker)
            return
        if hover is None:
            return
        target, row = hover
        if target == "grid":
            show_tooltip(pointer.snap_summary)
            return
        if target == "record":
            show_tooltip(
                strip_record_tooltip(
                    recording=bool(timeline.recording),
                    armed=bool(timeline.armed_slots),
                    locked=timeline.locked,
                )
            )
            return
        if target not in ("arm", "solo", "eye", "release") or row is None:
            self._show_clip_tooltip()
            return
        z_order = session.layer_z_order
        if not 0 <= row < len(z_order):
            return
        slot = z_order[row]
        if target == "arm":
            text = strip_arm_tooltip(
                armed=slot in timeline.armed_slots,
                locked=timeline.locked,
            )
        elif target == "solo":
            text = strip_solo_tooltip(solo=session.solo_slot == slot)
        elif target == "release":
            if slot not in timeline.override_slots:
                return
            text = strip_release_tooltip(recording=bool(timeline.recording))
        elif target == "eye":
            text = strip_eye_tooltip(
                overridden=slot in timeline.override_slots,
                recording=bool(timeline.recording),
                armed=slot in timeline.armed_slots,
            )
        else:
            return
        show_tooltip(text)

    def _show_marker_tooltip(self, index: int) -> None:
        """Say when song marker *index* is, and its type when it has one."""
        markers = self._ctx.controls.session.song_markers.markers
        if not 0 <= index < len(markers):
            return
        marker = markers[index]
        text = format_marker_time(marker.time)
        if marker.marker_type != DEFAULT_SONG_MARKER_TYPE:
            text = f"{text} {marker.marker_type}"
        show_tooltip(text)

    def _show_clip_tooltip(self) -> None:
        """Name the preset that plays where the pointer is on a clip."""
        controls = self._ctx.controls
        session = controls.session
        timeline = session.timeline
        hovered = timeline.strip_hover_clip
        if hovered is None or hovered[2] is not None:
            return
        row, start = hovered[0], hovered[1]
        z_order = session.layer_z_order
        if not 0 <= row < len(z_order):
            return
        slot = z_order[row]
        labels = row_labels(
            controls.clip_editor.clips(slot),
            row_presets(session, slot),
            timeline_enabled=timeline.enabled,
        )
        t_sec = timeline.strip_hover_t
        label = label_at(labels, start if t_sec is None else t_sec)
        if label is not None:
            show_tooltip(label.tooltip)

    def pointer_shape(self) -> PointerShape | None:
        """Hand over a strip button, left-right over the ruler, a song marker, a scrub, or a clip edge, move over a clip."""
        pointer = self.pointer
        if pointer is None:
            return None
        timeline = self._ctx.controls.session.timeline
        if not timeline.panel_open:
            return None
        if pointer.panning:
            return PointerShape.MOVE
        if (
            pointer.scrubbing
            or pointer.over_ruler
            or pointer.scrollbar_active
            or pointer.marker_grabbable
        ):
            return PointerShape.RESIZE_EW
        # A clip body moves, a clip edge trims, and the middle of a boundary
        # two clips share rolls it, where clips can be edited.
        clip_gesture = pointer.clip_gesture
        if clip_gesture == "roll":
            return PointerShape.RESIZE_EW
        if clip_gesture == "trim_start":
            return PointerShape.TRIM_START
        if clip_gesture == "trim_end":
            return PointerShape.TRIM_END
        if clip_gesture == "move":
            return PointerShape.MOVE
        if pointer.hover_pressable:
            return PointerShape.HAND
        return None
