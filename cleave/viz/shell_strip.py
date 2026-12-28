"""Pointer forwarding from the shell to the timeline strip."""

from __future__ import annotations

import pygame
from imgui_bundle import imgui

from cleave.song_markers import DEFAULT_SONG_MARKER_TYPE, format_marker_time
from cleave.config import RenderTextLayerConfig
from cleave.text_layers import TextClips
from cleave.viz.overlay_items import (
    find_text_layer,
    text_layer_id_of,
    text_layer_label,
)
from cleave.viz.pointer_cursor import PointerShape
from cleave.viz.shell_context import ShellContext
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_widgets import packed_color, rect_has_point
from cleave.viz.strip_rows import strip_row_key, strip_row_layer
from cleave.viz.theme import palette
from cleave.viz.timeline_pointer import TimelinePointer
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


def strip_text_eye_tooltip(*, enabled: bool, locked: bool) -> str:
    """Hover text for a text row's on/off eye."""
    if locked:
        return "Locked: unlock the Overlay to turn text on or off"
    return "Turn this text layer off" if enabled else "Turn this text on"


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
        """Wheel at *pos* over the open strip zooms, pans, or scrolls its rows.
        False leaves it to ImGui."""
        if pos is None:
            return False
        x, y = pos
        if self._ctx.top_layer.captures_pointer(x, y):
            return False
        pointer = self.under(x, y)
        if pointer is None:
            return False
        mods = pygame.key.get_mods()
        pointer.wheel(
            x,
            y,
            float(event.x),
            float(event.y),
            shift=bool(mods & pygame.KMOD_SHIFT),
            ctrl=bool(mods & pygame.KMOD_CTRL),
        )
        return True

    def cancel(self) -> None:
        if self.pointer is not None:
            self.pointer.cancel()

    def clear_hover(self) -> None:
        if self.pointer is not None:
            self.pointer.clear_hover()

    def show_button_tooltip(self) -> None:
        """Say what a row header button does on click, or give a text row's
        words or name in full."""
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
        if timeline.strip_hover_clip is not None:
            row, start, _grip = timeline.strip_hover_clip
            for clip in self._text_clips(row):
                if clip.start == start:
                    show_tooltip(clip.text)
            return
        if timeline.strip_hover_gap is not None:
            self._show_gap_hint(pointer, timeline.strip_hover_gap[0])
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
        text = self._text_layer(row)
        if text is not None:
            if target == "label":
                show_tooltip(text_layer_label(text))
            elif target == "eye":
                show_tooltip(
                    strip_text_eye_tooltip(
                        enabled=text.enabled, locked=session.overlays.locked
                    )
                )
            return
        if target not in ("arm", "solo", "eye", "release") or row is None:
            return
        slot = strip_row_layer(session, row)
        if slot is None:
            return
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

    def _text_layer(self, row: int | None) -> RenderTextLayerConfig | None:
        """The text on strip *row*, or None on a layer row."""
        session = self._ctx.controls.session
        layer_id = text_layer_id_of(None if row is None else strip_row_key(session, row))
        return None if layer_id is None else find_text_layer(session.overlays, layer_id)

    def _show_gap_hint(self, pointer: TimelinePointer, row: int) -> None:
        """A faint + in the middle of a text row's free time, and how to use it."""
        text = self._text_layer(row)
        box = pointer.gap_hint_box()
        if text is None or box is None:
            return
        x, y, w, h = box
        size = imgui.calc_text_size("+")
        if w > size.x:
            imgui.get_foreground_draw_list().add_text(
                imgui.ImVec2(
                    round(x + (w - size.x) * 0.5), round(y + (h - size.y) * 0.5)
                ),
                packed_color(palette().label),
                "+",
            )
        show_tooltip(f"Double-click to add a clip to {text_layer_label(text)}")

    def _text_clips(self, row: int) -> TextClips:
        text_layer = self._text_layer(row)
        return () if text_layer is None else text_layer.clips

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

    def pointer_shape(self) -> PointerShape | None:
        """Hand over a strip button, left-right over the ruler, a song marker, a scrub, or a clip edge, up-down over the rows scrollbar, move over a clip."""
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
        if pointer.rows_scrollbar_active:
            return PointerShape.RESIZE_NS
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
