"""Splitter drags between the shell's columns, navigator, and timeline."""

from __future__ import annotations

import time
from collections.abc import Callable

from cleave.viz.shell_context import ShellContext
from cleave.viz.shell_layout import (
    clamp_navigator_split,
    clamp_timeline_band_height,
    splitter_hit,
    splitter_request_height,
    splitter_request_timeline_height,
    splitter_request_width,
    splitter_width_bounds,
)
from cleave.viz.strip_rows import strip_row_count, text_row_keys
from cleave.viz.timeline_pointer import DOUBLE_CLICK_PX, DOUBLE_CLICK_SEC
from cleave.viz.timeline_strip_layout import (
    timeline_band_height_px,
    timeline_band_min_height_px,
)


class SplitterDrag:
    """Column, navigator, and timeline splitter drags.

    The four requests are live sizes while a drag is held. A drag that
    moves at least 1px persists its size on release, then clears them.
    A double-click on a splitter puts it back at its default.
    """

    def __init__(
        self,
        context: ShellContext,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ctx = context
        self._clock = clock
        # Last press: (time, x, y, splitter), for double-click detection.
        self._last_press: tuple[float, float, float, str] | None = None
        self.insp_width: int | None = None
        self.help_width: int | None = None
        self.navigator_height: int | None = None
        self.timeline_height: int | None = None
        self.active: str | None = None
        self._down = (0.0, 0.0)
        # Pointer distance below the timeline's top edge at the press, so the
        # edge does not jump to the pointer when the drag starts.
        self._timeline_grab_dy = 0.0

    def at(self, x: float, y: float) -> str | None:
        layout = self._ctx.layout
        if layout is None:
            return None
        return splitter_hit(layout, x, y, stack_split=self.stack_split)

    @property
    def stack_split(self) -> bool:
        """False while the preset browser fills the navigator column."""
        return not self._ctx.controls.preset_browser.active

    def _assign_request(
        self, which: str, pointer: tuple[float, float]
    ) -> None:
        layout = self._ctx.layout
        if layout is None:
            return
        if which == "nav":
            self.navigator_height = clamp_navigator_split(
                splitter_request_height(layout, pointer[1]),
                layout.navigator[3] + layout.inspector[3],
            )
            return
        if which == "timeline":
            self.timeline_height = splitter_request_timeline_height(
                layout, pointer[1] - self._timeline_grab_dy
            )
            return
        if which not in ("insp", "help"):
            return
        floor, ceiling = splitter_width_bounds(layout, which)
        width = max(
            floor, min(splitter_request_width(layout, which, pointer[0]), ceiling)
        )
        if which == "help":
            self.help_width = width
        else:
            self.insp_width = width

    def begin(self, pos: tuple[float, float]) -> bool:
        which = self.at(float(pos[0]), float(pos[1]))
        if which is None:
            return False
        x, y = float(pos[0]), float(pos[1])
        now = self._clock()
        last = self._last_press
        if (
            last is not None
            and last[3] == which
            and now - last[0] <= DOUBLE_CLICK_SEC
            and abs(x - last[1]) <= DOUBLE_CLICK_PX
            and abs(y - last[2]) <= DOUBLE_CLICK_PX
        ):
            self._last_press = None
            self.cancel()
            self._ctx.controls.settings.reset_splitter(which)
            return True
        self._last_press = (now, x, y, which)
        self.active = which
        self._down = (float(pos[0]), float(pos[1]))
        layout = self._ctx.layout
        self._timeline_grab_dy = (
            float(pos[1]) - float(layout.timeline[1])
            if which == "timeline" and layout is not None
            else 0.0
        )
        return True

    def end(self, pos: tuple[float, float]) -> None:
        which = self.active
        pointer = (float(pos[0]), float(pos[1]))
        axis = 1 if which in ("nav", "timeline") else 0
        moved = abs(pointer[axis] - self._down[axis]) >= 1.0
        if which == "timeline" and moved:
            self._assign_request(which, pointer)
            if self.timeline_height is not None:
                self._ctx.controls.settings.set_timeline_height(
                    self._drawn_timeline_height(self.timeline_height)
                )
            self.timeline_height = None
        elif which == "nav" and moved:
            self._assign_request(which, pointer)
            if self.navigator_height is not None:
                self._ctx.controls.settings.set_navigator_height(
                    self.navigator_height
                )
            self.navigator_height = None
        elif which is not None and moved:
            self._assign_request(which, pointer)
            editor = self._ctx.controls.cfg.editor
            insp = (
                self.insp_width
                if self.insp_width is not None
                else editor.inspector_width
            )
            help_w = (
                self.help_width
                if self.help_width is not None
                else editor.help_width
            )
            self._ctx.controls.settings.set_shell_column_widths(insp, help_w)
            self.insp_width = None
            self.help_width = None
        self.active = None

    def _drawn_timeline_height(self, requested: int) -> int:
        """Saved timeline height for *requested*, clamped. 0, the height that
        follows the rows, when it is what the strip opens at."""
        layout = self._ctx.layout
        if layout is None:
            return requested
        rows = strip_row_count(self._ctx.controls.session)
        text_rows = len(text_row_keys(self._ctx.controls.session))
        bar_lane = self._ctx.controls.bar_lane_shown
        fit_h = timeline_band_height_px(rows, text_rows=text_rows, bar_lane=bar_lane)
        min_h = timeline_band_min_height_px(
            rows, text_rows=text_rows, bar_lane=bar_lane
        )
        top_h = layout.menu[3]
        display_h = layout.timeline[1] + layout.timeline[3]
        height, natural = (
            clamp_timeline_band_height(
                wanted, fit_h, min_h, display_h=display_h, top_h=top_h
            )
            for wanted in (max(1, requested), 0)
        )
        return 0 if height == natural else height

    def cancel(self) -> None:
        self.active = None
        self.navigator_height = None
        self.timeline_height = None

    def track_motion(self, x: float, y: float) -> None:
        if self.active is not None:
            self._assign_request(self.active, (x, y))
