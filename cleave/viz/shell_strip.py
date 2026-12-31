"""Pointer forwarding from the shell to the timeline strip."""

from __future__ import annotations

import pygame
from imgui_bundle import imgui

from cleave.layer_order import text_layer_id_of, text_layer_key
from cleave.song_markers import DEFAULT_SONG_MARKER_TYPE, format_marker_time
from cleave.stems import StemSource, stem_phrase
from cleave.config import TextLayerConfig
from cleave.viz.layer_mutations import SWITCH_DURING_TAKE_REASON
from cleave.viz.layer_visibility import hidden_by_split
from cleave.viz.navigator import (
    BEHIND_SPLIT_TOOLTIP,
    named_visualizer_tooltip,
    post_fx_line_tooltip,
)
from cleave.viz.pointer_cursor import PointerShape
from cleave.viz.row_fill_controls import RowFillState
from cleave.viz.shell_context import ShellContext
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_widgets import rect_has_point
from cleave.viz.strip_rows import row_name, strip_row_key, strip_row_layer
from cleave.viz.take_waits import SOLO_LAYER, wait_text
from cleave.viz.text_items import find_text_layer, first_words, text_layer_in_words
from cleave.viz.timeline_clip_edits import clip_edits_allowed
from cleave.viz.timeline_pointer import TimelinePointer
from cleave.viz.tooltips import show_tooltip


def strip_record_tooltip(*, recording: bool, armed: bool, locked: bool) -> str:
    """Hover text for the corner record button."""
    if recording:
        return "Stop recording"
    if locked:
        return "Locked: unlock the timeline to record"
    return "Record the armed visualizers" if armed else "Arm a visualizer to record it"


def strip_arm_tooltip(*, armed: bool, locked: bool, layer_locked: bool) -> str:
    """Hover text for a strip row's arm button. ``locked`` is the timeline's lock."""
    if locked:
        return "Locked: unlock the timeline to arm"
    if armed:
        return "Disarm"
    return "Locked: unlock the layer to arm" if layer_locked else "Arm for recording"


def strip_follow_tooltip(*, state: RowFillState, stem: StemSource) -> str:
    """Hover text for a strip row's Follow stem button."""
    if state.refusal is not None:
        return state.refusal
    source = stem_phrase(stem)
    if state.follows:
        return f"Follows the {source}. Click to keep its clips as your own"
    return f"Follow the {source}"


def strip_stem_clip_tooltip(*, stem: StemSource, analysed: bool) -> str:
    """Hover text for a clip Cleave placed on a row that follows its stem."""
    if not analysed:
        return "Placed for the whole song, as the song has no analysis"
    return f"Placed by the {stem_phrase(stem)}"


def strip_solo_tooltip(*, solo: bool, recording: bool) -> str:
    """Hover text for a strip row's solo button."""
    if recording:
        return wait_text(SOLO_LAYER)
    return "End solo" if solo else "Solo this layer"


def strip_text_switch_tooltip(*, enabled: bool, locked: bool) -> str:
    """Hover text for a text row's power button."""
    if locked:
        return "Locked: unlock this text to turn it on or off"
    return f"Turn this text {'off' if enabled else 'on'}"


def strip_layer_switch_tooltip(*, enabled: bool, locked: bool, recording: bool) -> str:
    """Hover text for a layer row's power button."""
    if recording:
        return SWITCH_DURING_TAKE_REASON
    if locked:
        return "Locked: unlock the layer to turn it on or off"
    return "Turn this layer off" if enabled else "Turn this layer on"


def strip_number_tooltip(*, in_take: bool) -> str:
    """Hover text for a layer row's number during a take."""
    if in_take:
        return "Show / hide this layer in the take"
    return "Arm this layer to record it"


def _show_lines(*lines: str) -> None:
    text = "\n".join(line for line in lines if line)
    if text:
        show_tooltip(text)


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
        """Say what a row header button does on click, give a text row's
        words or name in full, name the stem that placed a clip, or say how
        to add a clip in a text row's free time."""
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
            text = self._text_layer(row)
            for clip in () if text is None else text.clips:
                if clip.start == start:
                    show_tooltip(
                        "\n".join(part for part in (clip.title, clip.body) if part)
                    )
            slot = strip_row_layer(session, row) if text is None else None
            if slot is not None and session.layers[slot].follow_stem:
                show_tooltip(
                    strip_stem_clip_tooltip(
                        stem=session.layers[slot].stem,
                        analysed=session.signals is not None,
                    )
                )
            return
        if timeline.strip_hover_gap is not None:
            self._show_gap_tooltip(timeline.strip_hover_gap)
            return
        if hover is None:
            return
        target, row = hover
        if target == "grid":
            show_tooltip(pointer.snap_summary)
            return
        if target == "post_fx_line":
            show_tooltip(post_fx_line_tooltip(session))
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
            if target == "label" and row is not None:
                name = (
                    row_name(session, text_layer_key(text.id))
                    if text.name.strip()
                    else first_words(text)
                )
                _show_lines(
                    name,
                    self._split_line(text_layer_key(text.id)),
                    pointer.row_move_hint(row),
                )
            elif target == "power":
                show_tooltip(
                    strip_text_switch_tooltip(
                        enabled=text.enabled,
                        locked=text.locked,
                    )
                )
            return
        if row is None:
            return
        slot = strip_row_layer(session, row)
        if slot is None:
            return
        if target == "label":
            detail = named_visualizer_tooltip(session.layers[slot])
            name = row_name(session, slot) if detail else ""
            _show_lines(
                name, detail, self._split_line(slot), pointer.row_move_hint(row)
            )
            return
        elif target == "arm":
            text = strip_arm_tooltip(
                armed=slot in timeline.armed_slots,
                locked=timeline.locked,
                layer_locked=session.layers[slot].locked,
            )
        elif target == "follow":
            text = strip_follow_tooltip(
                state=self._ctx.controls.row_fill.state(slot),
                stem=session.layers[slot].stem,
            )
        elif target == "solo":
            text = strip_solo_tooltip(
                solo=session.solo_slot == slot, recording=timeline.recording
            )
        elif target == "power":
            layer = session.layers[slot]
            text = strip_layer_switch_tooltip(
                enabled=layer.enabled,
                locked=layer.locked,
                recording=timeline.recording,
            )
        elif target == "number":
            text = strip_number_tooltip(in_take=slot in timeline.record_baseline)
        else:
            return
        show_tooltip(text)

    def _split_line(self, key: str) -> str:
        """What the split screen does with the row's layer: the bar beside those
        in it, or why one it hides is grey."""
        session = self._ctx.controls.session
        if key in (session.split_group or ()):
            return "In the split screen"
        hidden = hidden_by_split(session, self._ctx.controls.playhead_sec())
        return BEHIND_SPLIT_TOOLTIP if key in hidden else ""

    def _text_layer(self, row: int | None) -> TextLayerConfig | None:
        """The text on strip *row*, or None on a layer row."""
        session = self._ctx.controls.session
        layer_id = text_layer_id_of(None if row is None else strip_row_key(session, row))
        return None if layer_id is None else find_text_layer(session.text, layer_id)

    def _show_gap_tooltip(self, row: int) -> None:
        """Say how to add a clip in a text row's free time."""
        text = self._text_layer(row)
        if text is not None and clip_edits_allowed(
            self._ctx.controls.session, text_layer_key(text.id)
        ):
            show_tooltip(f"Double-click to add a clip to {text_layer_in_words(text)}")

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
        """Hand over a strip button, left-right over the ruler, a song marker, a scrub, or a clip edge, up-down over the rows scrollbar, move over a clip or a row name that can be dragged."""
        pointer = self.pointer
        if pointer is None:
            return None
        timeline = self._ctx.controls.session.timeline
        if not timeline.panel_open:
            return None
        if pointer.panning or pointer.row_grabbable:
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
