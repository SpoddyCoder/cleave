"""A composed strip whose rows all follow their stems, the vocals coming and going."""

from __future__ import annotations

from unittest.mock import MagicMock

from cleave.timeline import clip_shown_preset, lane_clips
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.layer import StemLayer
from cleave.viz.layer_visibility import apply_layer_visibility
from cleave.viz.row_lanes import row_lane
from tests.support.preset_list import entries
from tests.support.stem_signals import BAR_SEC, bar_signals
from tests.support.timeline_strip import ComposedStrip

A, B, C, D = entries("/p/a.milk", "/p/b.milk", "/p/c.milk", "/p/d.milk")
BARS = [1.0, 1.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0]
DURATION = len(BARS) * BAR_SEC
SLOTS = ("layer_1", "layer_2", "layer_3")
SLOT = "layer_3"
# The vocals' clips: bars 0 to 2, 3 to 4, and 5 to 7.
FIRST, MIDDLE, LAST = 0.0, 3 * BAR_SEC, 5 * BAR_SEC


class FollowingStrip(ComposedStrip):
    """Every layer follows its stem, and the vocals come and go."""

    def __init__(self, *presets, mode: str = "stack") -> None:
        super().__init__(
            texts=False,
            follow_stem=True,
            duration_sec=DURATION,
            bar_times=tuple(i * BAR_SEC for i in range(len(BARS))),
        )
        session = self.session
        on = [1.0] * len(BARS)
        session.signals = bar_signals({"drums": on, "bass": on, "vocals": BARS})
        session.layout.mode = mode
        timeline = session.timeline
        timeline.stem_hold_bars = 1
        timeline.placement_snap = "off"
        timeline.marker_snap = False
        layer = session.layers[SLOT]
        layer.preset_switching = "on"
        layer.preset_switching_trigger = "timeline"
        layer.preset_list = list(presets or (A, B, C))
        self.strip.focus_row(SLOTS.index(SLOT))
        self.said()
        self.compose()

    @property
    def editor(self):
        return self.controls.clip_editor

    @property
    def layer(self):
        return self.session.layers[SLOT]

    def select(self, *starts: float) -> None:
        self.session.timeline.clip_selection = ClipSelection.of(
            (SLOT, start) for start in starts
        )

    def said(self) -> str | None:
        message = self.controls.notification_active().message
        self.controls.dismiss_notification()
        return message or None

    def lane_clips(self, slot: str = SLOT):
        return lane_clips(row_lane(self.session, slot), duration_sec=DURATION)

    def spans(self) -> list[tuple[float, float]]:
        return [(clip.start, clip.end) for clip in self.lane_clips()]

    def state(self) -> tuple:
        """What Undo has to bring back."""
        session = self.session
        return (
            dict(session.timeline.lanes),
            {slot: layer.follow_stem for slot, layer in session.layers.items()},
            {slot: list(layer.preset_list) for slot, layer in session.layers.items()},
            {slot: self.lane_clips(slot) for slot in SLOTS},
        )

    def picture(self, t_sec: float) -> dict[str, tuple]:
        layers = {
            slot: StemLayer(
                slot=slot, pm=MagicMock(), fbo=MagicMock(), playlist=MagicMock()
            )
            for slot in SLOTS
        }
        apply_layer_visibility(self.session, layers, t_sec)
        found = {}
        for slot, layer in layers.items():
            clips = self.lane_clips(slot)
            clip = next((c for c in clips if c.start <= t_sec < c.end), None)
            preset = None if clip is None else clip_shown_preset(clips, clip)
            found[slot] = (
                layer.fbo.enabled,
                layer.visibility_level,
                layer.fbo.blend_mode,
                preset,
            )
        return found

    def pictures(self) -> dict[float, dict[str, tuple]]:
        steps = int(DURATION * 5)
        return {
            t: self.picture(t) for t in (0.05 + i / 5 for i in range(steps))
        }
