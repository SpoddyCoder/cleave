"""Mouse gestures on the timeline strip: transport, row buttons, select, seek, scrub, zoom.

The corner buttons above the row labels play/pause, record, and open the grid
and snap menu. A press on the ruler seeks and a held drag scrubs. A press on a row focuses it
and selects the clip under the pointer without moving the playhead; Ctrl
adds or removes the clip from the selection, Shift extends the selection
from the anchor clip over the rows between, and a press in a gap clears it.
A press on a clip inside a multi-selection keeps it, so a drag moves every
selected clip; releasing without dragging then selects only that clip. A held
press on a clip that moves past ``PAN_DRAG_PX`` drags it: the body moves the
clip at its length and an edge trims it. Where two clips butt, the middle of
the boundary rolls it (both clips change) and just inside either clip trims
only that clip, opening a gap (``ClipGrip``, ``ClipEditor.begin_drag`` /
``update_drag``). Release keeps the
result as one undo step; Esc puts the clip back. A text row takes the same
gestures on its clips. A double-click in a gap adds a clip. On a clip it opens
the preset browser for what plays there, or edits a text clip's words. A press
on a song marker selects it, shows it on the Song Markers page, and seeks
to it, on the ruler or a row; on a row a clip under the pointer wins.
Dragging the marker moves it between its neighbours (``StripMarkers``), and
the seek waits for a release without a drag, so a drag leaves the playhead
alone. A marker that cannot move scrubs from a ruler press instead. A
press on a row's label (layer number and name) focuses it, clears the selection,
and opens the layer's own page. Dragging it up or down reorders the layer, past
others of any type and the Post-FX line, as its handle in the navigator does
(``StripRowOrder``), and Esc puts it back. The line itself is dragged only in
the navigator. Its header buttons act on one press: arm toggles arming,
solo solos the layer, and power turns it on or off. During a take the number
at the left of a layer row is a button too, which shows and hides an armed
layer as its number key does. A right-click on a row focuses it and
returns that row's context menu (``timeline_context_menu``), selecting a
clip under the pointer first so the menu can edit it. In a gap the row
menu leads with Add clip here. On a row, clip or gap, and on the ruler, the
menu has the clicked time's items (``timeline_time_menu``), or a song
marker's items when one is under the pointer, selected first unless a clip
is.

The wheel zooms the visible window about the time under the pointer, and
Shift+wheel or a sideways wheel pans it. While zoomed, a left drag on a gap
in a row (or on a clip while clips cannot be edited) or a middle drag on the
ruler or a row pans, and the scrollbar under the rows
drags the window along the song (a press on its track centres it there).

While there are rows out of view, the wheel over the row headers, or with
Ctrl anywhere on the strip, scrolls the rows, and so does the scrollbar
beside them.

The strip is a pygame texture, so hits come from the overlay's last compose
(``TimelineOverlay.hit_at``). Every action goes through ``TimelineControls``,
the same paths the strip keys use.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Callable, Literal, Protocol

from cleave.layer_order import POST_FX_LINE
from cleave.timeline import ClipGrip

from cleave.viz.context_menu import (
    ContextMenuEntry,
    ContextMenuProvider,
    MenuButtonRect,
)
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import strip_row_of
from cleave.viz.timeline_clip_edits import ClipEditor
from cleave.viz.timeline_context_menu import TimelineRowMenuActions, timeline_row_menu
from cleave.viz.timeline_strip_hit import StripHit
from cleave.viz.timeline_strip_layout import ROW_HEADER_BUTTONS, StripTarget
from cleave.viz.timeline_text_edits import TextClipEditor
from cleave.viz.timeline_view import (
    WHEEL_PAN_FRACTION,
    WHEEL_ZOOM_FACTOR,
    StripView,
)


# Same window and slack as ImGui's double-click defaults.
DOUBLE_CLICK_SEC: float = 0.30
DOUBLE_CLICK_PX: float = 6.0
# A held row press pans once the pointer moves this far sideways.
PAN_DRAG_PX: float = 4.0
# A dragged clip edge catches on a song marker this close to it.
MARKER_SNAP_PX: float = 8.0
# A dragged row held past the edge of the rows area moves on a row this often.
ROW_EDGE_STEP_SEC: float = 0.15
# ImGui button indices, as ``imgui_host.mouse_button`` returns them.
LEFT_BUTTON: int = 0
RIGHT_BUTTON: int = 1
MIDDLE_BUTTON: int = 2
_SCROLLBAR_TARGETS = ("scroll_thumb", "scroll_track")
_ROWS_SCROLLBAR_TARGETS = ("rows_thumb", "rows_track")
_ROW_BUTTON_TARGETS = frozenset(("number", *ROW_HEADER_BUTTONS))

# What a clip drag does: move the body, trim one clip's start or end, or roll
# the boundary two butted clips share.
ClipGesture = Literal["move", "trim_start", "trim_end", "roll"]


def _clip_gesture(grip: ClipGrip | None) -> ClipGesture:
    if grip is None:
        return "move"
    if grip == "roll":
        return "roll"
    return "trim_start" if grip == "start" else "trim_end"


class StripGeometry(Protocol):
    def hit_at(self, x: float, y: float) -> StripHit | None: ...

    def time_at_x(self, x: float) -> float | None: ...

    def view_sec_per_px(self) -> float: ...

    def scrollbar_sec_per_px(self) -> float: ...

    def wheel_scrolls_rows_at(self, x: float, y: float) -> bool: ...

    def row_offset(self) -> int: ...

    def rows_offset_centred_at(self, y: float) -> float: ...

    def rows_px_per_px(self) -> float: ...

    def row_span(self, row: int) -> tuple[float, float] | None: ...

    def line_span(self) -> tuple[float, float] | None: ...

    def rows_area(self) -> tuple[float, float] | None: ...

    def row_label_rect(self, row: int) -> tuple[int, int, int, int] | None: ...

    def grid_button_rect(self) -> tuple[int, int, int, int] | None: ...


class StripActions(TimelineRowMenuActions, Protocol):
    duration_sec: float

    def focus_row(self, row: int) -> None: ...

    def open_row(self, row: int) -> None: ...

    def select_song_marker(self, index: int) -> None: ...

    def select_clip_at(self, slot: str, t_sec: float) -> bool: ...

    def toggle_clip_at(self, slot: str, t_sec: float) -> bool: ...

    def extend_clip_selection_at(self, slot: str, t_sec: float) -> bool: ...

    def select_only_clip_at(self, slot: str, t_sec: float) -> None: ...

    def clip_selected_at(self, slot: str, t_sec: float) -> bool: ...

    def clear_clip_selection(self) -> None: ...

    def open_clip_at(self, key: str, t_sec: float, clip_t: float) -> None: ...

    def seek_to(self, t_sec: float) -> None: ...

    def toggle_transport(self) -> None: ...

    def toggle_record(self) -> None: ...

    def snap_summary(self) -> str: ...

    def toggle_arm_row(self, row: int) -> None: ...

    def toggle_row_enabled(self, row: int) -> None: ...

    def press_row_number(self, row: int) -> None: ...

    def toggle_row_solo(self, row: int) -> None: ...

    def strip_target_pressable(self, target: str, row: int | None) -> bool: ...

    def say_clips_wait(self) -> bool: ...


class StripMarkers(Protocol):
    @property
    def drag_index(self) -> int | None: ...

    def can_drag(self, index: int) -> bool: ...

    def begin_drag(self, index: int, grab_t: float) -> bool: ...

    def update_drag(self, t_sec: float, *, snap: bool = True) -> None: ...

    def end_drag(self) -> None: ...

    def cancel_drag(self) -> None: ...


class StripRowOrder(Protocol):
    @property
    def moving(self) -> str | None: ...

    def drag_refusal(self, key: str) -> str | None: ...

    def enter_move_mode(self, key: str) -> None: ...

    def step(self, key: str, delta: int) -> None: ...

    def drag_to(
        self, key: str, spans: Mapping[str, tuple[float, float]], y: float
    ) -> None: ...

    def confirm_move_mode(self) -> None: ...

    def cancel_move_mode(self) -> None: ...


class StripTimeMenu(Protocol):
    def entries(
        self,
        t_sec: float,
        tolerance_sec: float,
        *,
        commands: bool,
        marker_index: int | None = None,
        marker_selected: bool = True,
    ) -> tuple[ContextMenuEntry, ...]: ...


class TimelinePointer:
    """Press, drag, release, and wheel on the open strip."""

    def __init__(
        self,
        geometry: StripGeometry,
        actions: StripActions,
        session: TuningSession,
        *,
        markers: StripMarkers | None = None,
        row_order: StripRowOrder | None = None,
        time_menu: StripTimeMenu | None = None,
        grid_menu: ContextMenuProvider | None = None,
        open_menu: Callable[[ContextMenuProvider, MenuButtonRect], None] | None = None,
        snap_bypassed: Callable[[], bool] = lambda: False,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """*open_menu* shows *grid_menu* against the grid button. *snap_bypassed*
        says whether the key that ignores snap while dragging a clip or song
        marker is held. Without *markers*, song markers cannot be dragged,
        and without *row_order* rows cannot."""
        self._markers = markers
        self._row_order = row_order
        self._geometry = geometry
        self._grid_menu = grid_menu
        self._open_menu = open_menu
        self._snap_bypassed = snap_bypassed
        # Where a clip or marker drag last put the pointer, and whether it
        # ignored snap, so pressing or releasing the key acts without moving
        # the mouse.
        self._snap_drag_x: float | None = None
        self._snap_drag_free = False
        self._actions = actions
        self._session = session
        self._time_menu = time_menu
        self._clock = clock
        self._scrubbing = False
        self._over_ruler = False
        self._over_scrollbar = False
        self._over_rows_scrollbar = False
        # Where the hover was last read, and the row offset it was read at.
        self._hover_at: tuple[float, float, int] | None = None
        self._pending_t: float | None = None
        # Held drag: a pan or the scrollbar thumb move the window; "rows"
        # scrolls the rows by the scrollbar beside them; "clip"
        # moves or trims the selected clip through the clip editor,
        # "marker" moves a song marker, and "row" reorders a layer.
        self._drag: (
            Literal["pan", "thumb", "rows", "clip", "marker", "row"] | None
        ) = None
        # Held press on a row's label: (y, row key). It drags the row once it
        # moves far enough.
        self._row_pending: tuple[float, str] | None = None
        # The row a "row" drag moves, where the pointer is, and when it last
        # moved on past the edge of the rows area.
        self._row_drag_key: str | None = None
        self._row_drag_to_y = 0.0
        self._row_edge_step_at: float | None = None
        # What a "clip" drag edits: layer clips or text clips.
        self._drag_editor: ClipEditor | TextClipEditor | None = None
        self._drag_x = 0.0
        self._drag_start_sec = 0.0
        self._drag_sec_per_px = 0.0
        # The rows scrollbar's press: pointer y, and the row offset there.
        self._rows_drag_y = 0.0
        self._rows_drag_offset = 0
        # X of a held row press that has not yet moved far enough to pan.
        self._pan_pending_x: float | None = None
        # Held press on a clip that has not yet moved far enough to drag:
        # (x, slot, grip or None for the body, the clip's start).
        self._clip_pending: tuple[float, str, ClipGrip | None, float] | None = None
        # X of a held press on a clip that a take keeps as it is. A drag says why.
        self._clip_waits_x: float | None = None
        # Held press on a song marker that can move: (x, index). A release
        # without a drag seeks to it.
        self._marker_pending: tuple[float, int] | None = None
        # A plain press on a clip inside a multi-selection keeps the
        # selection so it can be dragged; a release without a drag then
        # selects only that clip: (slot, time).
        self._select_only_on_release: tuple[str, float] | None = None
        # Last row press: (time, x, y, row, target), for double-click detection.
        self._last_row_press: (
            tuple[float, float, float, int, StripTarget | None] | None
        ) = None

    @property
    def scrubbing(self) -> bool:
        return self._scrubbing

    @property
    def snap_summary(self) -> str:
        """The grid button's hover text: what snaps now."""
        return self._actions.snap_summary()

    @property
    def ignoring_snap(self) -> bool:
        """True while a clip or marker drag has the snap bypass key held."""
        return self._drag in ("clip", "marker") and self._snap_drag_free

    @property
    def dragged_marker(self) -> int | None:
        """The song marker a drag is moving, or None."""
        return None if self._markers is None else self._markers.drag_index

    @property
    def marker_grabbable(self) -> bool:
        """True while a song marker is dragged, or a drag from here would move one."""
        if self.dragged_marker is not None or self._marker_pending is not None:
            return True
        if self._drag is not None or self._scrubbing:
            return False
        hover = self._session.timeline.strip_hover_marker
        return hover is not None and self._can_drag_marker(hover)

    @property
    def row_grabbable(self) -> bool:
        """True while a row is dragged, or a drag from here would reorder one."""
        if self._drag == "row":
            return True
        hover = self._session.timeline.strip_hover
        if self._drag is not None or self._scrubbing or hover is None:
            return False
        target, row = hover
        if target != "label" or row is None:
            return False
        key = self._actions.row_key(row)
        return key is not None and self._can_move_row(key)

    def row_move_hint(self, row: int) -> str:
        """What dragging *row*'s label does, or why it cannot."""
        key = self._actions.row_key(row)
        if key is None or self._row_order is None:
            return ""
        return self._row_order.drag_refusal(key) or "Drag to reorder"

    @property
    def panning(self) -> bool:
        """True while a drag on the ruler or rows moves the window."""
        return self._drag == "pan"

    @property
    def clip_gesture(self) -> ClipGesture | None:
        """What a drag is doing to a clip, or what a press here would start.

        None away from clips and wherever clips cannot be edited.
        """
        if self._drag == "clip":
            editor = self._drag_editor
            if editor is None or not editor.dragging:
                return None
            return _clip_gesture(editor.drag_grip)
        if self._drag is not None or self._scrubbing:
            return None
        hover = self._session.timeline.strip_hover_clip
        key = None if hover is None else self._actions.row_key(hover[0])
        if hover is None or key is None:
            return None
        if not self._actions.editor_for(key).row_allowed(key):
            return None
        return _clip_gesture(hover[2])

    @property
    def scrollbar_active(self) -> bool:
        """True while the thumb is dragged, or the pointer rests on a scrollbar that can move."""
        return self._drag == "thumb" or (
            self._drag is None and self._over_scrollbar and self._view.zoomed
        )

    @property
    def rows_scrollbar_active(self) -> bool:
        """True while the rows' scrollbar is dragged, or the pointer rests on it."""
        return self._drag == "rows" or (
            self._drag is None and self._over_rows_scrollbar
        )

    @property
    def _view(self) -> StripView:
        return self._session.timeline.strip_view

    @property
    def over_ruler(self) -> bool:
        """True while the pointer rests on the time scale, clear of the buttons."""
        return self._over_ruler

    @property
    def hover_pressable(self) -> bool:
        """True while the hovered control would act on a press.

        Read each frame: a power button stops acting when a take starts, and
        record when the timeline locks, with no mouse motion.
        """
        hover = self._session.timeline.strip_hover
        if hover is None:
            return False
        target, row = hover
        return self._actions.strip_target_pressable(target, row)

    def context_menu_at(self, x: float, y: float) -> ContextMenuProvider | None:
        """Return the menu for a screen point on the strip, or None.

        On the ruler, the clicked time's items and the timeline commands. On
        a row the row is focused first. A clip under the point is
        selected and the menu opens with its items; in a gap the menu opens
        with the clicked time's items. A song marker under the point (and no
        clip) is selected, and its items replace the time items.
        """
        hit = self._geometry.hit_at(x, y)
        if hit is None:
            return None
        time_menu = self._time_menu
        if hit.row is None:
            if hit.target is not None or hit.t_sec is None or time_menu is None:
                return None
            t_sec = hit.t_sec
            tolerance = hit.tolerance_sec
            marker_index = hit.marker_index
            if marker_index is not None:
                self._actions.select_song_marker(marker_index)

            def ruler_entries() -> tuple[ContextMenuEntry, ...]:
                return time_menu.entries(
                    t_sec, tolerance, commands=True, marker_index=marker_index
                )

            return ruler_entries
        slot = self._actions.row_key(hit.row)
        if slot is None:
            return None
        self._last_row_press = None
        self._actions.focus_row(hit.row)
        on_clip = hit.t_sec is not None and self._actions.select_clip_at(
            slot, hit.t_sec
        )
        add_clip_t = hit.t_sec if not on_clip else None
        time_entries: Callable[[], tuple[ContextMenuEntry, ...]] | None = None
        if hit.t_sec is not None and time_menu is not None:
            row_t = hit.t_sec
            row_tolerance = hit.tolerance_sec
            row_marker = hit.marker_index
            # A clip under the pointer keeps the selection, as on a press.
            if row_marker is not None and not on_clip:
                self._actions.select_song_marker(row_marker)
            time_entries = lambda: time_menu.entries(  # noqa: E731
                row_t,
                row_tolerance,
                commands=False,
                marker_index=row_marker,
                marker_selected=not on_clip,
            )

        return timeline_row_menu(
            self._actions,
            self._session,
            hit.row,
            clip=on_clip,
            time_entries=time_entries,
            add_clip_t=add_clip_t,
            split_t=hit.t_sec if on_clip else None,
        )

    def row_menu(self, row: int) -> ContextMenuProvider:
        """Focus *row* and return its menu, with its selected clip's items."""
        self._last_row_press = None
        self._actions.focus_row(row)
        self._view.reveal_row(row)
        return timeline_row_menu(self._actions, self._session, row)

    def row_menu_anchor(self, row: int) -> tuple[float, float] | None:
        """Screen point under *row*'s label, where a keyboard-opened menu hangs."""
        rect = self._geometry.row_label_rect(row)
        if rect is None:
            return None
        x, y, _w, h = rect
        return (float(x), float(y + h))

    def press(
        self,
        x: float,
        y: float,
        button: int = LEFT_BUTTON,
        *,
        ctrl: bool = False,
        shift: bool = False,
    ) -> bool:
        """Handle a left or middle press. False when the point misses the strip.

        On a clip, Ctrl adds or removes it from the selection and Shift
        extends the selection from the anchor clip to it.
        """
        self.cancel()
        hit = self._geometry.hit_at(x, y)
        if hit is None:
            self._last_row_press = None
            return False
        if button == MIDDLE_BUTTON:
            self._last_row_press = None
            if hit.target is None and hit.t_sec is not None:
                self._begin_pan(x)
            return True
        if button != LEFT_BUTTON:
            return False
        if hit.row is None:
            self._last_row_press = None
            if hit.target == "play":
                self._actions.toggle_transport()
            elif hit.target == "record":
                self._actions.toggle_record()
            elif hit.target == "grid":
                self._open_grid_menu()
            elif hit.target in _SCROLLBAR_TARGETS:
                if hit.target == "scroll_track" and hit.t_sec is not None:
                    self._view.centre_on(hit.t_sec, self._actions.duration_sec)
                self._begin_thumb_drag(x)
            elif hit.target in _ROWS_SCROLLBAR_TARGETS:
                if hit.target == "rows_track":
                    self._view.scroll_rows_to(self._geometry.rows_offset_centred_at(y))
                self._drag = "rows"
                self._rows_drag_y = y
                self._rows_drag_offset = self._view.row_offset
            elif hit.marker_index is not None:
                marker_t = self._marker_time(hit.marker_index)
                self._actions.select_song_marker(hit.marker_index)
                if self._can_drag_marker(hit.marker_index):
                    self._hold_marker(x, hit.marker_index)
                elif marker_t is not None:
                    self._start_scrub(marker_t)
            elif hit.t_sec is not None:
                self._start_scrub(hit.t_sec)
            return True
        if hit.target in _ROW_BUTTON_TARGETS:
            self._last_row_press = None
            self._press_row_button(hit.target, hit.row)
            return True
        if hit.target == "label":
            self._last_row_press = None
            key = self._actions.row_key(hit.row)
            self._actions.open_row(hit.row)
            if key is not None and self._row_order is not None:
                self._row_pending = (y, key)
            return True
        now = self._clock()
        double = not (ctrl or shift) and self._is_double_click(
            now, x, y, hit.row, hit.target
        )
        self._actions.focus_row(hit.row)
        if hit.t_sec is None:
            self._last_row_press = None
            return True
        slot = self._actions.row_key(hit.row)
        # An edge can be hit from just outside its clip, so select by the
        # clip the hit names.
        clip_t = hit.clip_start if hit.clip_start is not None else hit.t_sec
        on_clip = False
        if slot is not None:
            if ctrl:
                on_clip = self._actions.toggle_clip_at(slot, clip_t)
            elif shift:
                on_clip = self._actions.extend_clip_selection_at(slot, clip_t)
            else:
                multi_member = self._actions.clip_selected_at(slot, clip_t)
                on_clip = self._actions.select_clip_at(slot, clip_t)
                if on_clip and multi_member:
                    self._select_only_on_release = (slot, clip_t)
            if not on_clip and not (ctrl or shift):
                self._actions.clear_clip_selection()
        # Off a clip, a song marker under the pointer is selected and the
        # playhead goes to it, as on the ruler.
        marker_t = (
            self._marker_time(hit.marker_index)
            if not on_clip and hit.marker_index is not None
            else None
        )
        if double and marker_t is None:
            self._last_row_press = None
            if slot is not None:
                self._actions.open_clip_at(slot, hit.t_sec, clip_t)
            return True
        self._last_row_press = (now, x, y, hit.row, hit.target)
        if marker_t is not None and hit.marker_index is not None:
            self._actions.select_song_marker(hit.marker_index)
            if self._can_drag_marker(hit.marker_index):
                self._hold_marker(x, hit.marker_index)
                return True
            self._actions.seek_to(marker_t)
        if (
            on_clip
            and slot is not None
            and self._actions.editor_for(slot).row_allowed(slot)
            and (not ctrl or self._actions.clip_selected_at(slot, clip_t))
        ):
            self._clip_pending = (x, slot, hit.clip_grip, clip_t)
            return True
        if self._session.timeline.recording and hit.clip_start is not None:
            self._clip_waits_x = x
        if self._view.zoomed:
            self._pan_pending_x = x
        return True

    def open_button_menu(self, x: float, y: float) -> bool:
        """Open the menu of the strip button at a screen point, as a click would.

        False when no button with a menu is there.
        """
        hit = self._geometry.hit_at(x, y)
        if hit is None or hit.target != "grid":
            return False
        self.cancel()
        self._open_grid_menu()
        return True

    def _open_grid_menu(self) -> None:
        if self._grid_menu is not None and self._open_menu is not None:
            self._open_menu(self._grid_menu, self._geometry.grid_button_rect)

    def _drag_clip_to(self, x: float) -> None:
        t_sec = self._geometry.time_at_x(x)
        if t_sec is None:
            return
        self._snap_drag_x = x
        self._snap_drag_free = self._snap_bypassed()
        if self._drag_editor is None:
            return
        self._drag_editor.update_drag(
            t_sec,
            marker_tolerance_sec=MARKER_SNAP_PX * self._geometry.view_sec_per_px(),
            snap=not self._snap_drag_free,
        )

    def _can_drag_marker(self, index: int) -> bool:
        return self._markers is not None and self._markers.can_drag(index)

    def _hold_marker(self, x: float, index: int) -> None:
        self._marker_pending = (x, index)
        self._session.timeline.strip_hover_marker = index
        self._view.held = True

    def _drag_marker_to(self, x: float) -> None:
        t_sec = self._geometry.time_at_x(x)
        if t_sec is None or self._markers is None:
            return
        self._snap_drag_x = x
        self._snap_drag_free = self._snap_bypassed()
        self._markers.update_drag(t_sec, snap=not self._snap_drag_free)

    def _can_move_row(self, key: str) -> bool:
        return self._row_order is not None and (
            self._row_order.drag_refusal(key) is None
        )

    def _begin_row_drag(self, key: str) -> None:
        """Reorder the row in move mode, so Esc puts it back. A row that
        cannot move says why."""
        order = self._row_order
        if order is None:
            return
        order.confirm_move_mode()
        order.enter_move_mode(key)
        if order.moving == key:
            self._drag = "row"
            self._row_drag_key = key
            self._row_edge_step_at = None

    def _drag_row(self) -> None:
        """Move the dragged row under the pointer, past rows of any type and the
        Post-FX line, and into or out of the split screen.

        With rows out of view, a pointer past the edge of the rows area moves
        the row on one at a time, and the rows scroll with it.
        """
        key, order = self._row_drag_key, self._row_order
        if key is None or order is None:
            return
        if order.moving != key:
            # Esc, or a take starting, ended the move.
            self._drag = None
            self._row_drag_key = None
            if self._hover_at is not None:
                self._update_hover(self._hover_at[0], self._row_drag_to_y)
            return
        area = self._geometry.rows_area()
        if key not in self._session.layer_order or area is None:
            return
        y = self._row_drag_to_y
        top, bottom = area
        if self._view.rows.max_offset and not top <= y < bottom:
            now = self._clock()
            last = self._row_edge_step_at
            if last is not None and now - last < ROW_EDGE_STEP_SEC:
                return
            self._row_edge_step_at = now
            order.step(key, -1 if y < top else 1)
        else:
            self._row_edge_step_at = None
            placed = ((k, self._place_span(k)) for k in self._session.layer_order)
            spans = {other: span for other, span in placed if span is not None}
            order.drag_to(key, spans, y)
        row = strip_row_of(self._session, key)
        if row is not None:
            self._view.reveal_row(row)
            self._session.timeline.strip_hover = ("label", row)

    def _place_span(self, key: str) -> tuple[float, float] | None:
        """Screen top and bottom of the row *key* names, or of the Post-FX line."""
        if key == POST_FX_LINE:
            return self._geometry.line_span()
        row = strip_row_of(self._session, key)
        return None if row is None else self._geometry.row_span(row)

    def _marker_time(self, index: int) -> float | None:
        markers = self._session.song_markers.markers
        return markers[index].time if 0 <= index < len(markers) else None

    def _begin_pan(self, x: float) -> None:
        """Hold the time under *x* under the pointer. Nothing to pan at full zoom."""
        self._pan_pending_x = None
        if not self._view.zoomed:
            return
        self._begin_drag("pan", x, self._geometry.view_sec_per_px())

    def _begin_thumb_drag(self, x: float) -> None:
        if not self._view.zoomed:
            return
        self._begin_drag("thumb", x, self._geometry.scrollbar_sec_per_px())

    def _begin_drag(
        self, kind: Literal["pan", "thumb"], x: float, sec_per_px: float
    ) -> None:
        view = self._view
        self._drag = kind
        self._drag_x = x
        self._drag_start_sec = view.window(self._actions.duration_sec)[0]
        self._drag_sec_per_px = sec_per_px
        view.held = True

    def _drag_to(self, x: float) -> None:
        delta_sec = (x - self._drag_x) * self._drag_sec_per_px
        # A pan drags the content; the thumb drags the window.
        if self._drag == "pan":
            delta_sec = -delta_sec
        self._view.pan_to(
            self._drag_start_sec + delta_sec, self._actions.duration_sec
        )

    def wheel(
        self,
        x: float,
        y: float,
        dx: float,
        dy: float,
        *,
        shift: bool = False,
        ctrl: bool = False,
    ) -> None:
        """Zoom about the time under *x*; Shift or a sideways wheel pans.

        While there are rows out of view, Ctrl or a pointer over the row
        headers scrolls the rows instead.
        """
        if self._drag is not None or self._scrubbing:
            return
        if self._view.rows.max_offset and (
            ctrl or (not shift and self._geometry.wheel_scrolls_rows_at(x, y))
        ):
            self._view.scroll_rows_by(-dy)
            dy = 0.0
        anchor = self._geometry.time_at_x(x)
        if anchor is None:
            return
        view = self._view
        duration = self._actions.duration_sec
        # Shift+wheel up pans toward the song start, as a sideways scroll does.
        pan_notches = dx - dy if shift else dx
        if pan_notches:
            start, end = view.window(duration)
            view.pan_by(pan_notches * WHEEL_PAN_FRACTION * (end - start), duration)
        if dy and not shift:
            view.zoom_at(anchor, WHEEL_ZOOM_FACTOR**dy, duration)

    def _press_row_button(self, target: str, row: int) -> None:
        if target == "arm":
            self._actions.toggle_arm_row(row)
        elif target == "follow":
            self._actions.toggle_row_follow(row)
        elif target == "solo":
            self._actions.toggle_row_solo(row)
        elif target == "power":
            self._actions.toggle_row_enabled(row)
        elif target == "number":
            self._actions.press_row_number(row)

    def _is_double_click(
        self, now: float, x: float, y: float, row: int, target: StripTarget | None
    ) -> bool:
        last = self._last_row_press
        if last is None:
            return False
        last_t, last_x, last_y, last_row, last_target = last
        return (
            row == last_row
            and target == last_target
            and now - last_t <= DOUBLE_CLICK_SEC
            and abs(x - last_x) <= DOUBLE_CLICK_PX
            and abs(y - last_y) <= DOUBLE_CLICK_PX
        )

    def _start_scrub(self, t_sec: float) -> None:
        self._actions.seek_to(t_sec)
        self._scrubbing = True
        self._view.held = True

    def motion(self, x: float, y: float) -> None:
        if self._scrubbing:
            t_sec = self._geometry.time_at_x(x)
            if t_sec is not None:
                self._pending_t = t_sec
            return
        waits_x = self._clip_waits_x
        if waits_x is not None and abs(x - waits_x) >= PAN_DRAG_PX:
            self._clip_waits_x = None
            self._actions.say_clips_wait()
        pending_x = self._pan_pending_x
        if pending_x is not None and abs(x - pending_x) >= PAN_DRAG_PX:
            self._last_row_press = None
            self._begin_pan(pending_x)
        clip_pending = self._clip_pending
        if clip_pending is not None and abs(x - clip_pending[0]) >= PAN_DRAG_PX:
            self._last_row_press = None
            self._clip_pending = None
            press_x, slot, grip, clip_t = clip_pending
            self._select_only_on_release = None
            grab_t = self._geometry.time_at_x(press_x)
            editor = self._actions.editor_for(slot)
            if grab_t is not None and editor.begin_drag(slot, clip_t, grip, grab_t):
                self._drag = "clip"
                self._drag_editor = editor
                self._view.held = True
        marker_pending = self._marker_pending
        if marker_pending is not None:
            press_x, index = marker_pending
            if abs(x - press_x) < PAN_DRAG_PX:
                return
            self._last_row_press = None
            self._marker_pending = None
            grab_t = self._geometry.time_at_x(press_x)
            if (
                grab_t is None
                or self._markers is None
                or not self._markers.begin_drag(index, grab_t)
            ):
                self._view.held = False
                return
            self._drag = "marker"
        row_pending = self._row_pending
        if row_pending is not None and abs(y - row_pending[0]) >= PAN_DRAG_PX:
            self._row_pending = None
            self._begin_row_drag(row_pending[1])
        if self._drag == "row":
            self._row_drag_to_y = y
            self._hover_at = (x, y, self._geometry.row_offset())
            self._drag_row()
            return
        if self._drag == "clip":
            self._drag_clip_to(x)
            return
        if self._drag == "marker":
            self._drag_marker_to(x)
            return
        if self._drag == "rows":
            self._view.scroll_rows_to(
                self._rows_drag_offset
                + (y - self._rows_drag_y) * self._geometry.rows_px_per_px()
            )
            return
        if self._drag is not None:
            self._drag_to(x)
            return
        self._update_hover(x, y)

    def release(self) -> None:
        if self._scrubbing:
            self.tick()
        if self._drag == "clip" and self._drag_editor is not None:
            self._drag_editor.end_drag()
            self._drag = None
        elif self._drag == "marker" and self._markers is not None:
            self._markers.end_drag()
            self._drag = None
        elif self._drag == "row" and self._row_order is not None:
            if self._row_order.moving == self._row_drag_key:
                self._row_order.confirm_move_mode()
            self._drag = None
        marker_t = (
            self._marker_time(self._marker_pending[1])
            if self._marker_pending is not None
            else None
        )
        select_only = self._select_only_on_release
        self.cancel()
        if marker_t is not None:
            self._actions.seek_to(marker_t)
        if select_only is not None:
            self._actions.select_only_clip_at(*select_only)

    def _update_hover(self, x: float, y: float) -> None:
        self._hover_at = (x, y, self._geometry.row_offset())
        hit = self._geometry.hit_at(x, y)
        self._over_scrollbar = hit is not None and hit.target in _SCROLLBAR_TARGETS
        self._over_rows_scrollbar = (
            hit is not None and hit.target in _ROWS_SCROLLBAR_TARGETS
        )
        hover = (
            (hit.target, hit.row)
            if hit is not None
            and hit.target
            and not self._over_scrollbar
            and not self._over_rows_scrollbar
            else None
        )
        timeline = self._session.timeline
        timeline.strip_hover = hover
        timeline.strip_hover_clip = (
            (hit.row, hit.clip_start, hit.clip_grip)
            if hit is not None
            and hit.row is not None
            and hit.target is None
            and hit.clip_start is not None
            else None
        )
        # A clip under the pointer takes a press ahead of a marker.
        timeline.strip_hover_marker = (
            hit.marker_index
            if hit is not None
            and hit.target is None
            and timeline.strip_hover_clip is None
            else None
        )
        timeline.strip_hover_gap = (
            hit.row
            if hit is not None
            and hit.t_sec is not None
            and hit.target is None
            and hit.clip_start is None
            and hit.marker_index is None
            else None
        )
        self._over_ruler = (
            hit is not None
            and hit.row is None
            and hit.target is None
            and hit.t_sec is not None
        )

    def clear_hover(self) -> None:
        self._session.timeline.strip_hover = None
        self._session.timeline.strip_hover_clip = None
        self._session.timeline.strip_hover_marker = None
        self._session.timeline.strip_hover_gap = None
        self._over_ruler = False
        self._over_scrollbar = False
        self._over_rows_scrollbar = False
        self._hover_at = None

    def cancel(self) -> None:
        """Stop a scrub or drag without applying a pending scrub target.

        A clip, song marker, or row being dragged goes back where the drag began.
        """
        if self._drag == "clip" and self._drag_editor is not None:
            self._drag_editor.cancel_drag()
        elif self._drag == "marker" and self._markers is not None:
            self._markers.cancel_drag()
        elif self._drag == "row" and self._row_order is not None:
            if self._row_order.moving == self._row_drag_key:
                self._row_order.cancel_move_mode()
        self._row_pending = None
        self._row_drag_key = None
        self._scrubbing = False
        self._pending_t = None
        self._drag = None
        self._drag_editor = None
        self._pan_pending_x = None
        self._clip_pending = None
        self._clip_waits_x = None
        self._marker_pending = None
        self._snap_drag_x = None
        self._snap_drag_free = False
        self._select_only_on_release = None
        self._view.held = False

    def tick(self) -> None:
        """Once per frame: apply the latest scrub target, re-place a dragged
        clip or song marker when the snap bypass key changes, and read the
        hover again when the rows scrolled under a still pointer."""
        if not self._session.timeline.panel_open:
            self.cancel()
            self.clear_hover()
            return
        if self._drag == "row":
            self._drag_row()
        if (
            self._hover_at is not None
            and self._drag is None
            and not self._scrubbing
            and self._hover_at[2] != self._geometry.row_offset()
        ):
            self._update_hover(*self._hover_at[:2])
        if (
            self._snap_drag_x is not None
            and self._snap_bypassed() != self._snap_drag_free
        ):
            if self._drag == "clip":
                self._drag_clip_to(self._snap_drag_x)
            elif self._drag == "marker":
                self._drag_marker_to(self._snap_drag_x)
        if self._pending_t is None:
            return
        t_sec = self._pending_t
        self._pending_t = None
        self._actions.seek_to(t_sec)
