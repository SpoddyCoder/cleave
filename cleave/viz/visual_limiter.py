"""Feed-forward visual limiter: proportional compressor on stacked layer opacity.

When enabled, measures how much of the finished frame is washed out (bright
and grey, ``cleave.washout``) after the Washout Guards' other passes, the same
frame the Mixer's washout lamp reads, runs a gain-compensated envelope follower
with ratio-based gain reduction, and multiplies ``StemLayer.limiter_gain`` into
opacity. The threshold is a washout share, 0 to 1. Cue roles weight which hot
layers absorb the cut; a clip with no role ducks at the pulse weight. Persisted
knobs live under ``render.layout.limiter``, and only while the guards are live.
Post-FX solo does not gate this path.
Attack stays a fixed module constant.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from cleave.config_schema.render import (
    DEFAULT_VISUAL_LIMITER_RATIO,
    DEFAULT_VISUAL_LIMITER_RELEASE,
    DEFAULT_VISUAL_LIMITER_THRESHOLD,
)
from cleave.cue_roles import CueRole
from cleave.playhead import SEEK_JUMP_SEC
from cleave.timeline import LEVEL_EPS, TimelineLane, lane_role_at
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.row_lanes import playing_lane
from cleave.washout import washout_fraction

if TYPE_CHECKING:
    from cleave.gl_compositor import GlCompositor
    from cleave.gl_post_process import GlPostProcess
    from cleave.viz.app import VisualizerCore
    from cleave.viz.layer import StemLayer
    from cleave.viz.session import (
        TuningSession,
        VisualLimiterRuntime,
    )

DEFAULT_THRESHOLD = DEFAULT_VISUAL_LIMITER_THRESHOLD
DEFAULT_RATIO = DEFAULT_VISUAL_LIMITER_RATIO
DEFAULT_RELEASE_TC = DEFAULT_VISUAL_LIMITER_RELEASE
ATTACK_TC = 0.08
GAIN_FLOOR = 0.10
GRID_WIDTH = 32
GRID_HEIGHT = 18

# Lower rank absorbs more reduction: bed < accent < pulse < lead.
_ROLE_RANK: dict[CueRole, int] = {
    "bed": 0,
    "accent": 1,
    "pulse": 2,
    "lead": 3,
}
_DEFAULT_ROLE_RANK = _ROLE_RANK["pulse"]
_PRIORITY_WEIGHT_BY_RANK: tuple[float, ...] = (1.0, 0.7, 0.4, 0.15)


@dataclass(frozen=True)
class LimiterFrameState:
    limiter: VisualLimiterRuntime
    guards_live: bool
    solo_slot: str | None
    auditioning: bool
    editor_mode: str
    layer_z_order: Sequence[str]
    # What each layer plays: its clips, or the take over them.
    lanes: Mapping[str, TimelineLane] = field(default_factory=dict)
    # Layers whose switch is off, so none of their clips show.
    off_slots: frozenset[str] = frozenset()
    # Layers the limiter never dims: in a box of their own, above the Post-FX
    # line, in the split screen, or hidden behind it.
    exempt_slots: frozenset[str] = frozenset()
    # Whether the layers it dims share the frame it reads with the split screen,
    # whose light stays.
    over_split: bool = False

    @classmethod
    def from_session(cls, session: TuningSession) -> LimiterFrameState:
        return cls(
            limiter=session.layout.limiter,
            guards_live=session.guards_live,
            solo_slot=session.solo_slot,
            auditioning=session.audition is not None,
            editor_mode=session.settings.editor_mode,
            layer_z_order=session.layer_z_order,
            lanes={
                slot: playing_lane(session, slot) for slot in session.layer_z_order
            },
            off_slots=frozenset(
                slot for slot, layer in session.layers.items() if not layer.enabled
            ),
            exempt_slots=frozenset(
                slot for slot in session.layers if not session.stacks(slot)
            ),
            over_split=session.draws_split and not session.split_above_post_fx,
        )


@dataclass(frozen=True)
class VisualLimiterParams:
    threshold: float = DEFAULT_THRESHOLD
    ratio: float = DEFAULT_RATIO
    release_tc: float = DEFAULT_RELEASE_TC

    @classmethod
    def from_runtime(cls, limiter: VisualLimiterRuntime) -> VisualLimiterParams:
        return cls(
            threshold=float(limiter.threshold),
            ratio=float(limiter.ratio),
            release_tc=float(limiter.release),
        )


@dataclass(frozen=True)
class HotLayerRef:
    slot: str
    role_rank: int
    visibility_level: float
    z_index: int


@dataclass
class VisualLimiterState:
    gains: dict[str, float] = field(default_factory=dict)
    envelope: float = 0.0
    # The bus gain the last step asked for, before it was spread over layers.
    bus_gain: float = 1.0
    last_t_sec: float | None = None
    controller_t_sec: float | None = None

    def reset(self) -> None:
        self.gains.clear()
        self.envelope = 0.0
        self.bus_gain = 1.0
        self.last_t_sec = None
        self.controller_t_sec = None

    def gain_for(self, slot: str) -> float:
        return self.gains.get(slot, 1.0)

    def apply_to_layers(self, layers_by_slot: dict[str, StemLayer]) -> None:
        for slot, layer in layers_by_slot.items():
            layer.limiter_gain = self.gain_for(slot)

    def clear_layer_gains(self, layers_by_slot: dict[str, StemLayer]) -> None:
        for layer in layers_by_slot.values():
            layer.limiter_gain = 1.0


def visual_limiter_active(frame: LimiterFrameState) -> bool:
    """True when the limiter may duck layers.

    Composite busyness is the signal, and a take does not change that. Preset
    curation, solo, and a preset browser audition stay idle. The Post FX master
    and post-FX solo do not gate this.
    """
    if is_preset_curation_mode(frame.editor_mode):
        return False
    if frame.solo_slot is not None or frame.auditioning:
        return False
    if not frame.limiter.enabled:
        return False
    # The Washout Guards switch turns the limiter off with them, and so does a
    # split with no visualizer over it or showing behind it.
    if not frame.guards_live:
        return False
    return True


def role_rank(role: CueRole | None) -> int:
    if role is None:
        return _DEFAULT_ROLE_RANK
    return _ROLE_RANK.get(role, _DEFAULT_ROLE_RANK)


def priority_weight(role_rank_value: int) -> float:
    if 0 <= role_rank_value < len(_PRIORITY_WEIGHT_BY_RANK):
        return _PRIORITY_WEIGHT_BY_RANK[role_rank_value]
    return _PRIORITY_WEIGHT_BY_RANK[_DEFAULT_ROLE_RANK]


def compensated_washout(
    tone_grid: np.ndarray, gains: dict[str, float], *, over_split: bool = False
) -> float:
    """The washout share the frame in *tone_grid* would have without the
    limiter's own *gains*, so the limiter does not release as soon as it bites.

    The frame's luma is scaled back up by the layers' average gain before it is
    counted; dimming layers mostly darkens what they lift. The split screen
    counts as one more layer at full, since its light is in the frame undimmed:
    scaled up in full, it would keep the visualizers around it down for good.
    """
    if not gains:
        return washout_fraction(tone_grid)
    undimmed = 1 if over_split else 0
    avg_gain = (sum(gains.values()) + undimmed) / (len(gains) + undimmed)
    return washout_fraction(tone_grid, luma_scale=1.0 / max(avg_gain, GAIN_FLOOR))


def target_bus_gain(envelope: float, *, threshold: float, ratio: float) -> float:
    if envelope <= threshold + LEVEL_EPS:
        return 1.0
    over_db = 20.0 * math.log10(envelope / threshold)
    reduce_db = over_db * (1.0 - 1.0 / ratio)
    gain = 10.0 ** (-reduce_db / 20.0)
    return max(gain, GAIN_FLOOR)


def layer_gain_from_target(target_gain: float, weight: float) -> float:
    return 1.0 - weight * (1.0 - target_gain)


def distribute_gain(
    state: VisualLimiterState,
    hot: list[HotLayerRef],
    target_gain: float,
) -> None:
    hot_slots = {layer.slot for layer in hot}
    for slot in list(state.gains):
        if slot not in hot_slots:
            del state.gains[slot]

    if target_gain >= 1.0 - LEVEL_EPS:
        state.gains.clear()
        return

    for layer in hot:
        weight = priority_weight(layer.role_rank)
        gain = layer_gain_from_target(target_gain, weight)
        if gain >= 1.0 - LEVEL_EPS:
            state.gains.pop(layer.slot, None)
        else:
            state.gains[layer.slot] = gain


def _pre_limiter_opacity(layer: StemLayer) -> float:
    """Opacity before limiter gain, so a ducked layer stays in the hot set."""
    gain = float(layer.limiter_gain)
    opacity = float(layer.fbo.opacity)
    if gain > LEVEL_EPS:
        return opacity / gain
    return opacity


def collect_hot_layers(
    frame: LimiterFrameState,
    layers_by_slot: dict[str, StemLayer],
    t_sec: float,
) -> list[HotLayerRef]:
    """Layers that absorb gain reduction.

    Those on show, weighted by the role of the clip at the playhead (unset is
    pulse). A layer that is off, between clips, or at zero opacity stays out,
    so it does not dilute gain compensation.
    Placed layers stay out too, so a bright picture behind one does not dim it,
    and so do those in the split screen, where dimming one leaves a dark patch;
    their light still counts in the washout reading. Layers above the Post-FX
    line are drawn after that reading.
    """
    hot: list[HotLayerRef] = []
    for z_index, slot in enumerate(frame.layer_z_order):
        layer = layers_by_slot.get(slot)
        if layer is None or slot in frame.exempt_slots:
            continue
        if slot in frame.off_slots or not layer.fbo.enabled:
            continue
        level = float(layer.visibility_level)
        if level <= LEVEL_EPS or _pre_limiter_opacity(layer) <= LEVEL_EPS:
            continue
        role = lane_role_at(frame.lanes[slot], t_sec)
        hot.append(
            HotLayerRef(
                slot=slot,
                role_rank=role_rank(role),
                visibility_level=level,
                z_index=z_index,
            )
        )
    return hot


def reset_if_seek(state: VisualLimiterState, t_sec: float) -> bool:
    """Clear limiter memory on large playhead jumps. Returns True when reset."""
    jumped = (
        state.last_t_sec is not None
        and abs(t_sec - state.last_t_sec) > SEEK_JUMP_SEC
    )
    if jumped:
        state.reset()
    state.last_t_sec = t_sec
    return jumped


def _playhead_dt(state: VisualLimiterState, t_sec: float) -> float:
    prev = state.controller_t_sec
    state.controller_t_sec = t_sec
    if prev is None:
        return 0.0
    return max(0.0, t_sec - prev)


def _envelope_coeff(dt: float, time_constant: float) -> float:
    if dt <= LEVEL_EPS or time_constant <= LEVEL_EPS:
        return 0.0
    return 1.0 - math.exp(-dt / time_constant)


def update_limiter_state(
    state: VisualLimiterState,
    *,
    washout: float,
    t_sec: float,
    hot: list[HotLayerRef],
    params: VisualLimiterParams | None = None,
) -> None:
    """Pure controller step from the compensated washout share and hot-layer refs."""
    knobs = params if params is not None else VisualLimiterParams()
    dt = _playhead_dt(state, t_sec)
    compensated = float(washout)

    if compensated > state.envelope:
        coeff = _envelope_coeff(dt, ATTACK_TC)
    else:
        coeff = _envelope_coeff(dt, knobs.release_tc)
    state.envelope += coeff * (compensated - state.envelope)

    target_gain = target_bus_gain(
        state.envelope,
        threshold=knobs.threshold,
        ratio=knobs.ratio,
    )
    state.bus_gain = target_gain
    distribute_gain(state, hot, target_gain)


def queue_tone_grid(
    compositor: GlCompositor,
    post_process: GlPostProcess,
    *,
    grid_width: int = GRID_WIDTH,
    grid_height: int = GRID_HEIGHT,
) -> np.ndarray | None:
    """Queue this frame's tone grid of the content FBO; return last frame's.

    The readback lands a frame late so the CPU never waits for the GPU. The
    limiter already acts on the next frame, so it now trails by one more.
    """
    return post_process.queue_tone_grid(
        compositor.content_texture_id,
        compositor.content_width,
        compositor.content_height,
        grid_width=grid_width,
        grid_height=grid_height,
    )


def apply_visual_limiter_gains(
    runtime: VisualizerCore,
    *,
    blank_visualizers: bool = False,
) -> None:
    """Write limiter gains onto layers before opacity is applied this frame."""
    state = runtime.visual_limiter
    if not isinstance(state, VisualLimiterState):
        return
    frame = LimiterFrameState.from_session(runtime.seed.session)
    if blank_visualizers or not visual_limiter_active(frame):
        state.reset()
        state.clear_layer_gains(runtime.layers_by_slot)
        return
    state.apply_to_layers(runtime.layers_by_slot)


def observe_frame_washout(
    core: VisualizerCore,
    t_sec: float,
    frame: LimiterFrameState,
    *,
    blank_visualizers: bool = False,
) -> None:
    """Sample content FBO and update limiter state for the next frame.

    Updates from the grid queued on the previous frame. A seek or a gap in
    sampling drops the queued grid, so content from before it never counts.
    """
    if blank_visualizers or not visual_limiter_active(frame):
        core.post_process.drop_queued_tone_grid()
        return
    state = core.visual_limiter
    if not isinstance(state, VisualLimiterState):
        return
    width = core.compositor.content_width
    height = core.compositor.content_height
    if not isinstance(width, int) or not isinstance(height, int):
        return
    if width <= 0 or height <= 0:
        return
    if reset_if_seek(state, t_sec):
        core.post_process.drop_queued_tone_grid()
    tone_grid = queue_tone_grid(core.compositor, core.post_process)
    if tone_grid is None:
        return
    hot = collect_hot_layers(frame, core.layers_by_slot, t_sec)
    update_limiter_state(
        state,
        washout=compensated_washout(
            tone_grid, state.gains, over_split=frame.over_split
        ),
        t_sec=t_sec,
        hot=hot,
        params=VisualLimiterParams.from_runtime(frame.limiter),
    )
