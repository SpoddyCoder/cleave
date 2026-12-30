"""The editor's controls and pointer over a real composed timeline strip."""

from __future__ import annotations

from unittest.mock import MagicMock

import pygame

from cleave.text_layers import TextClip
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.layer_visibility import build_timeline_view_state
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.strip_rows import strip_row_keys
from cleave.viz.timeline_overlay import TimelineOverlay
from cleave.viz.timeline_pointer import TimelinePointer
from cleave.viz.timeline_strip_layout import timeline_band_height_px
from cleave.viz.wiring import make_timeline_controls
from tests.support.confirm import confirm
from tests.support.text_cards import put_text_layers, text_clip, text_layer
from tests.support.viz import keydown, make_controls

TOP = "text_layer:text_1"
LOW = "text_layer:text_2"
A = text_clip(10.0, 20.0, "Hello\nthere")
B = text_clip(20.0, 30.0, "bee")  # touches A
C = text_clip(60.0, 70.0, "sea")
D = text_clip(40.0, 50.0, "dee")
LANE = TimelineLane(baseline=0.0, cues=[SlotCue(10.0, 1.0), SlotCue(20.0, 0.0)])


class ComposedStrip:
    """The editor's controls and pointer over a real composed strip."""

    def __init__(self, *, texts: bool = True, **kwargs) -> None:
        self.controls = make_controls(("layer_1", "layer_2", "layer_3"), **kwargs)
        self.session = self.controls.session
        if texts:
            put_text_layers(
                self.session,
                [
                    *self.session.text.text_layers,
                    text_layer(A, B, C, layer_id="text_1"),
                    text_layer(D, layer_id="text_2"),
                ],
            )
        timeline = self.session.timeline
        timeline.panel_open = True
        if not self.session.layers["layer_1"].follow_stem:
            timeline.lanes["layer_1"] = LANE
        self.duration = self.controls.duration_sec
        self.strip = make_timeline_controls(
            session=self.session,
            playback=self.controls.playback,
            duration_sec=self.duration,
            layers_by_slot={},
            layers=[],
            signals=None,
            effect_runtime=MagicMock(),
            on_notification=self.controls.show_notification,
            tuning_controls=self.controls,
        )
        self.overlay = TimelineOverlay()
        self.now = 0.0
        self.free = False
        # The band's height, or None to fit every row.
        self.height: int | None = None
        self.pointer = TimelinePointer(
            self.overlay,
            self.strip,
            self.session,
            row_order=self.controls.layer_rows,
            clock=lambda: self.now,
            snap_bypassed=lambda: self.free,
        )
        self.controls.set_shell_region(ShellRegion.TIMELINE)
        self.compose()

    def compose(self) -> None:
        state = build_timeline_view_state(
            self.session,
            self.controls.playhead_sec(),
            self.duration,
            focus_cursor=self.controls.focus_cursor,
            strip_focused=True,
            moving_row=self.controls.layer_rows.moving,
        )
        height = timeline_band_height_px(
            len(state.row_keys), line=state.line_row is not None
        )
        if self.height is not None:
            height = self.height
        view = self.session.timeline.strip_view
        view.place_rows(self.overlay.rows_extent(state, height))
        state.row_offset = view.row_offset
        assert self.overlay.compose_panel(
            state,
            viewport_width=1300,
            viewport_height=height,
            timeline_rect=(0, 0, 1300, height),
        )

    def at(self, key: str, t_sec: float) -> tuple[float, float]:
        """The screen point at *t_sec* on the row *key*."""
        row = strip_row_keys(self.session).index(key)
        left, width = self.overlay.bar_layout
        return left + (t_sec / self.duration) * width, self.row_y(row)

    def row_y(self, row: int) -> float:
        _x, y, _w, h = self.overlay.row_label_rect(row)
        return y + h / 2

    def click(self, key: str, t_sec: float, **mods: bool) -> None:
        self.now += 10.0
        self.pointer.press(*self.at(key, t_sec), **mods)
        self.pointer.release()
        self.compose()

    def double_click(self, key: str, t_sec: float) -> None:
        self.click(key, t_sec)
        self.now += 0.05
        self.pointer.press(*self.at(key, t_sec))
        self.pointer.release()
        self.compose()

    def drag(self, key: str, start: float, end: float, *, drop: bool = True) -> None:
        self.now += 10.0
        self.pointer.press(*self.at(key, start))
        self.pointer.motion(*self.at(key, end))
        if drop:
            self.pointer.release()
            self.compose()

    def key(self, key: int, mod: int = 0) -> None:
        self.strip.handle_keydown(keydown(key, mod=mod))

    def delete(self) -> None:
        self.key(pygame.K_DELETE)
        confirm(self.controls.modal_host)

    def clips(self, key: str = TOP) -> tuple[TextClip, ...]:
        return self.strip.text_clip_editor.clips(key)

    @property
    def selection(self) -> set[tuple[str, float]]:
        return set(self.session.timeline.clip_selection.clips)

    def seek(self, t_sec: float) -> None:
        self.controls.playback.player.seek(t_sec)
