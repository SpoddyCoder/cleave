"""Whether a layer is on screen at a moment of the song, and why not.

The one place that answers. The **on screen now** line on a layer's pages and
the Mixer card both ask here. It goes by the same levels as the picture, fades
included.

It is about the song, not the editor: a preset being tried in the preset
browser, and text held on the preview while its page is open, do not count.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from cleave.config import TextLayerConfig
from cleave.layer_order import text_layer_key
from cleave.text_layers import TextClip, text_clip_at
from cleave.timeline import LEVEL_EPS, TimelineClip, lane_clips
from cleave.viz.editor_mode_controls import curation_focus_slot
from cleave.viz.layer_visibility import hidden_by_split, timeline_level_multiplier
from cleave.viz.row_lanes import row_lane
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import row_name
from cleave.viz.timeline_ruler import format_ruler_time

LAYER_OFF = "layer is off"
ROW_EMPTY = "row has no clips"
STEM_SILENT = "stem has no sound"
NO_MORE_CLIPS = "no more clips"
BEHIND_SPLIT = "hidden by the split screen"
HIDDEN_IN_TAKE = "hidden in this take"
OTHER_LAYER_CURATED = "another visualizer is being curated"


@dataclass(frozen=True)
class OnScreen:
    """The answer: on screen, or the *reason* it is not."""

    reason: str | None = None

    @property
    def showing(self) -> bool:
        return self.reason is None

    @property
    def text(self) -> str:
        """The on screen now line."""
        return "yes" if self.reason is None else f"no: {self.reason}"

    @property
    def tooltip(self) -> str:
        """Why it is not, with no label beside it. Empty while it is."""
        return "" if self.reason is None else f"Not on screen: {self.reason}"


ON_SCREEN = OnScreen()


def _between_clips(
    clips: Sequence[TimelineClip] | Sequence[TextClip], t_sec: float
) -> OnScreen:
    following = next((clip for clip in clips if clip.start > t_sec), None)
    if following is None:
        return OnScreen(NO_MORE_CLIPS)
    return OnScreen(f"next clip at {format_ruler_time(int(following.start), 1.0)}")


def layer_on_screen(
    session: TuningSession, slot: str, t_sec: float, duration_sec: float
) -> OnScreen:
    """Whether the visualizer layer *slot* is on screen at *t_sec*."""
    curated = curation_focus_slot(session)
    if curated is not None:
        return ON_SCREEN if slot == curated else OnScreen(OTHER_LAYER_CURATED)
    solo = session.solo_slot
    if solo is not None:
        # Solo shows its layer whatever its switch and clips say.
        if slot == solo:
            return ON_SCREEN
        return OnScreen(f"{row_name(session, solo)} is solo")
    layer = session.layers[slot]
    if not layer.enabled:
        return OnScreen(LAYER_OFF)
    if slot in hidden_by_split(session, t_sec):
        return OnScreen(BEHIND_SPLIT)
    if timeline_level_multiplier(session, slot, t_sec) > LEVEL_EPS:
        return ON_SCREEN
    if session.timeline.in_take(slot):
        # The take hides it, whatever its clips say.
        return OnScreen(HIDDEN_IN_TAKE)
    clips = lane_clips(row_lane(session, slot), duration_sec=duration_sec)
    if clips:
        return _between_clips(clips, t_sec)
    if layer.follow_stem and layer.stem in session.silent_stems:
        return OnScreen(STEM_SILENT)
    return OnScreen(ROW_EMPTY)


def text_on_screen(
    session: TuningSession, layer: TextLayerConfig, t_sec: float
) -> OnScreen:
    """Whether a text layer is on screen at *t_sec*. Solo leaves text alone."""
    if not layer.enabled:
        return OnScreen(LAYER_OFF)
    if text_layer_key(layer.id) in hidden_by_split(session, t_sec):
        return OnScreen(BEHIND_SPLIT)
    if text_clip_at(layer.clips, t_sec) is not None:
        return ON_SCREEN
    if not layer.clips:
        return OnScreen(ROW_EMPTY)
    return _between_clips(layer.clips, t_sec)
