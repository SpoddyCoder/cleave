"""What can be done to any layer in the Layers list, whatever its type.

A layer is named by its row key (``strip_rows``), and the Post-FX line and the
split screen move as one does, by ``POST_FX_LINE`` and ``SPLIT_SCREEN``. Every move is made here: a drag, move mode, and
one step up or down. Adding and deleting go to ``LayerLifecycleController`` for a
visualizer, and ``TextLayersControls`` for a text layer.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from cleave.config_schema.layers import MAX_LAYER_COUNT
from cleave.layer_order import (
    POST_FX_LINE,
    SPLIT_SCREEN,
    Arrangement,
    arrangement,
    dragged_to,
    move_to_place,
    moved_among,
    moves,
    text_layer_id_of,
)
from cleave.viz.clip_presets import row_lock_reason
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.edit_history import (
    EditHistory,
    layer_order_scope,
    recording_layer_edit,
)
from cleave.viz.layer_lifecycle_controls import LayerLifecycleController
from cleave.viz.session import TuningSession, order_before
from cleave.viz.split_group import (
    arrange,
    arrangement_of,
    can_hold_region,
    set_in_split,
)
from cleave.viz.strip_rows import (
    LayerType,
    is_text_key,
    row_locked,
)
from cleave.viz.take_waits import (
    ADD_VISUALIZER,
    MOVE_POST_FX_LINE,
    MOVE_SPLIT_SCREEN,
    REORDER_LAYERS,
    take_hint,
)
from cleave.viz.text_layer_controls import TextLayersControls

LINE_ABOVE_SPLIT = "The split screen stays below the Post-FX line"


class LayerRowControls:
    """Adds a layer, moves one, the Post-FX line, or the split screen, and deletes
    a layer."""

    def __init__(
        self,
        session: TuningSession,
        visualizers: LayerLifecycleController,
        text_layers: TextLayersControls,
        history: EditHistory | None = None,
        *,
        on_notification: Callable[[str], None],
    ) -> None:
        self.session = session
        self._visualizers = visualizers
        self._text = text_layers
        self._history = history
        self._notify = on_notification
        self._moving: str | None = None
        # The order and the split screen from before the move.
        self._start = arrangement_of(session)
        self._in_split_before: dict[str, bool] = {}

    @property
    def moving(self) -> str | None:
        """The key in move mode or being dragged, a layer's, the Post-FX line's,
        or the split screen's, or None."""
        return self._moving

    def order_before_move(self) -> list[str] | None:
        """The order from before the move under way, which is not an
        edit until it is confirmed. None while nothing is being moved."""
        if self._moving is None:
            return None
        return order_before(self.session, self._start.order)

    def in_split_before_move(self) -> dict[str, bool] | None:
        """Whether each visualizer was in the split screen before the move under
        way. None while nothing is being moved."""
        return None if self._moving is None else dict(self._in_split_before)

    def add_refusal(self, layer_type: LayerType) -> str | None:
        """Why a layer of this type cannot be added now, or None."""
        if layer_type != "visualizer":
            return None
        if not self._visualizers.can_add():
            return f"A project has at most {MAX_LAYER_COUNT} visualizers"
        return take_hint(self.session, ADD_VISUALIZER)

    def add(self, layer_type: LayerType) -> None:
        """Ask for a visualizer's name and stem, or a text layer's words, then
        add it."""
        if layer_type == "visualizer":
            self._visualizers.prompt_add()
        else:
            self._text.prompt_add()

    def _held_by_take(self, key: str) -> str | None:
        """A take is played by the visualizers' numbers, and the line decides the
        split, so both stay put. Text can still move past either."""
        if is_text_key(key):
            return None
        verbs = {POST_FX_LINE: MOVE_POST_FX_LINE, SPLIT_SCREEN: MOVE_SPLIT_SCREEN}
        return take_hint(self.session, verbs.get(key, REORDER_LAYERS))

    def move_refusal(self, key: str) -> str | None:
        """Why the layer, the Post-FX line, or the split screen cannot move now,
        or None. It names the lock, as a message or a menu hint."""
        if key == POST_FX_LINE:
            locked = self.session.post_fx.locked
            reason = "Unlock Post-FX to move the line" if locked else None
        elif key == SPLIT_SCREEN:
            locked = self.session.layout.locked
            reason = "Unlock Layout to move the split screen" if locked else None
        else:
            reason = row_lock_reason(self.session, key, "move it")
        return reason or self._held_by_take(key)

    def drag_refusal(self, key: str) -> str | None:
        """As ``move_refusal``, for the tooltip of a handle that says itself
        what it would move."""
        if key == POST_FX_LINE and self.session.post_fx.locked:
            return "Locked: unlock Post-FX to move"
        if key == SPLIT_SCREEN and self.session.layout.locked:
            return "Locked: unlock Layout to move"
        if row_locked(self.session, key):
            return "Locked: unlock to reorder"
        return self._held_by_take(key)

    def _refused(self, key: str) -> bool:
        reason = self.move_refusal(key)
        if reason is not None:
            self._notify(reason)
        return reason is not None

    def enter_move_mode(self, key: str) -> None:
        if is_preset_curation_mode(self.session.settings.editor_mode):
            return  # It lists one visualizer, and neither text nor the line.
        if self._place(key) is None or self._refused(key):
            return
        self._start = arrangement_of(self.session)
        self._in_split_before = {
            slot: layer.in_split for slot, layer in self.session.layers.items()
        }
        self._moving = key

    def _place(self, key: str) -> int | None:
        """Where *key* is in the whole order: for the split screen, where its first
        visualizer is, or None while it has none."""
        return arrangement_of(self.session).place(key)

    def _options(self, key: str) -> list[Arrangement]:
        """Everywhere *key* can go, front to back."""
        start = self._start if self._moving == key else arrangement_of(self.session)
        return moves(start, key, can_join=can_hold_region(self.session, key))

    def move_to(self, key: str, target: int) -> None:
        """Move the layer, the Post-FX line, or the split screen, to *target* in
        the whole order, from the front, where the line has a place of its own. One
        undo step, unless a drag or move mode holds it. Out of range is ignored. It
        can pass a locked layer, but not be one. It passes the split screen as one
        place, unless it can join it there."""
        now = arrangement_of(self.session)
        if 0 <= target < len(now.order):
            self._move(key, move_to_place(self._options(key), now, key, target))

    def move_among_visualizers(self, slot: str, target: int) -> None:
        """Move the visualizer to *target* among the visualizers. It lands next
        to the one it passed, on the far side, so other layers keep their
        places."""
        order, among = self.session.layer_order, self.session.layer_z_order
        if slot in among and 0 <= target < len(among):
            self.move_to(slot, moved_among(order, among, slot, target).index(slot))

    def drag_to(
        self, key: str, spans: Mapping[str, tuple[float, float]], y: float
    ) -> None:
        """Move what is being dragged to under the pointer at *y*. *spans* are the
        top and bottom of the list's rows, by key: the layers, the Post-FX line,
        and the split screen's own row where the list has one."""
        if self._moving != key:
            return
        now = arrangement_of(self.session)
        can_join = can_hold_region(self.session, key)
        self._move(key, dragged_to(self._start, now, key, spans, y, can_join=can_join))

    def _stepped(self, key: str, delta: int) -> Arrangement | None:
        """One place on by *delta*, or None at the end."""
        options, now = self._options(key), arrangement_of(self.session)
        if now not in options:
            return None
        at = options.index(now) + delta
        return options[at] if 0 <= at < len(options) else None

    def step_refusal(self, key: str, delta: int) -> str | None:
        """Why the layer, the line, or the split screen has no place on by
        *delta*, or None when it has."""
        if self._stepped(key, delta) is not None:
            return None
        now = arrangement_of(self.session)
        if now.group and (
            (key == SPLIT_SCREEN and delta < 0 and POST_FX_LINE in now.order[: now.place(key)])
            or (key == POST_FX_LINE and delta > 0)
        ):
            return LINE_ABOVE_SPLIT
        return "Already at the front" if delta < 0 else "Already at the back"

    def step(self, key: str, delta: int) -> None:
        """Move one place up or down, by *delta*, stopping at the ends. Past the
        Post-FX line is one place, and so is into or out of the split screen."""
        if self._place(key) is None:
            return
        wanted = self._stepped(key, delta)
        if wanted is not None:
            self._move(key, wanted)
        elif self.step_refusal(key, delta) == LINE_ABOVE_SPLIT:
            self._notify(LINE_ABOVE_SPLIT)

    def cross_line(self, key: str) -> None:
        """Move the layer next to the Post-FX line, on its other side, and never
        into the split screen."""
        order = self.session.layer_order
        if key not in order:
            return
        above = order.index(key) < order.index(POST_FX_LINE)
        across = [
            option
            for option in self._options(key)
            if (option.order.index(key) < option.order.index(POST_FX_LINE)) != above
        ]
        if across:
            self._move(key, across[0] if above else across[-1])

    def in_split_refusal(self, slot: str) -> str | None:
        """Why the visualizer cannot be moved into the split screen, or out of it,
        now, or None."""
        layer = self.session.layers[slot]
        if layer.placed:
            return "Turn placed visualizer off first"
        if self.session.above_post_fx(slot):
            return "Move it below the Post-FX line first"
        return self.move_refusal(slot)

    def set_in_split(self, slot: str, on: bool) -> None:
        """Move the visualizer to the front of the split screen, or to just in
        front of it."""
        if self.session.layers[slot].in_split == on:
            return
        reason = self.in_split_refusal(slot)
        if reason is not None:
            self._notify(reason)
            return
        self.confirm_move_mode()
        label = f"Move {'into' if on else 'out of'} split screen"
        with recording_layer_edit(self._history, label, layer_order_scope(slot)):
            set_in_split(self.session, slot, on)
        self._resize_canvases(slot)

    def _move(self, key: str, wanted: Arrangement) -> None:
        if wanted == arrangement_of(self.session) or self._refused(key):
            return
        if self._moving == key:
            arrange(self.session, wanted)
        else:
            self._record(key, wanted)
        self._resize_canvases(key)

    def _record(self, key: str, wanted: Arrangement) -> None:
        labels = {POST_FX_LINE: "Move Post-FX line", SPLIT_SCREEN: "Move split screen"}
        label = labels.get(key, "Reorder layers")
        with recording_layer_edit(self._history, label, layer_order_scope(key)):
            arrange(self.session, wanted)

    def _resize_canvases(self, key: str) -> None:
        """A visualizer's canvas follows its place. A text layer moves none."""
        if not is_text_key(key):
            self._visualizers.apply_preview_resolutions()

    def _go_back(self) -> None:
        """Put back the order and the split screen from before the move."""
        for slot, in_split in self._in_split_before.items():
            if slot in self.session.layers:
                self.session.layers[slot].in_split = in_split
        order = order_before(self.session, self._start.order)
        arrange(self.session, arrangement(order, self.session.split_group))

    def confirm_move_mode(self) -> None:
        """Keep the new order, as one undo step."""
        key = self._moving
        if key is None:
            return
        self._moving = None
        moved = arrangement_of(self.session)
        # The step starts from the order the move began with.
        self._go_back()
        self._record(key, moved)

    def cancel_move_mode(self) -> None:
        key = self._moving
        if key is None:
            return
        self._moving = None
        self._go_back()
        self._resize_canvases(key)

    def prompt_delete(self, key: str) -> None:
        """Ask, then delete the layer. A locked one says why not."""
        layer_id = text_layer_id_of(key)
        if layer_id is not None:
            self._text.prompt_delete(layer_id)
        else:
            self._visualizers.prompt_delete(key)
