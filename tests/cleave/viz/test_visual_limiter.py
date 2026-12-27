"""Pure logic tests for the feed-forward visual limiter (no GL)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest

from cleave.config_schema.layers import DEFAULT_LAYER_SLOTS
from cleave.cue_roles import CueRole
from cleave.preset_playlist import PresetPlaylist
from cleave.timeline import SlotCue, TimelineLane, empty_lane
from cleave.viz.layer import StemLayer
from cleave.viz.layer_pipeline import apply_effect_modifiers
from cleave.viz.session import LayerAudition, LayerRuntime, TimelineRuntime, TuningSession
from cleave.viz.visual_limiter import (
    ATTACK_TC,
    DEFAULT_RATIO,
    DEFAULT_RELEASE_TC,
    DEFAULT_THRESHOLD,
    GRID_HEIGHT,
    GRID_WIDTH,
    HotLayerRef,
    LimiterFrameState,
    VisualLimiterParams,
    VisualLimiterState,
    apply_visual_limiter_gains,
    collect_hot_layers,
    compensated_washout,
    distribute_gain,
    layer_gain_from_target,
    observe_frame_washout,
    priority_weight,
    queue_tone_grid,
    role_rank,
    reset_if_seek,
    target_bus_gain,
    update_limiter_state,
    visual_limiter_active,
)
from tests.support.config import TEST_LAYER_STEMS

_OVER = DEFAULT_THRESHOLD + 0.10
_UNDER = DEFAULT_THRESHOLD - 0.10
_SAMPLE_GAIN = 0.6


def _tone_grid(washed: float, *, gain: float = 1.0) -> np.ndarray:
    """A 10x10 tone grid with *washed* of it bright and grey, dimmed by *gain*."""
    cells = 100
    luma = np.full(cells, 0.3, dtype=np.float32)
    luma[: round(washed * cells)] = 0.9
    grid = np.zeros((cells, 2), dtype=np.float32)
    grid[:, 0] = luma * gain
    return grid.reshape(10, 10, 2)


def _playlist(slot: str) -> PresetPlaylist:
    current_dir = Path(f"/tmp/presets/{slot}")
    return PresetPlaylist(
        current_dir=current_dir,
        paths=(current_dir / "preset.milk",),
        index=0,
    )


def _session(*, timeline_enabled: bool = True) -> TuningSession:
    return TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        timeline=TimelineRuntime(enabled=timeline_enabled, lanes={}),
        layers={
            slot: LayerRuntime(
                playlist=_playlist(slot),
                browse_floor=Path(f"/tmp/presets/{slot}"),
                stem=TEST_LAYER_STEMS[slot],
            )
            for slot in DEFAULT_LAYER_SLOTS
        },
    )


def _hot(
    slot: str,
    *,
    role: CueRole | None = "pulse",
    level: float = 1.0,
    z_index: int = 0,
) -> HotLayerRef:
    return HotLayerRef(
        slot=slot,
        role_rank=role_rank(role),
        visibility_level=level,
        z_index=z_index,
    )


def _stem(
    slot: str,
    *,
    visibility_level: float = 1.0,
    enabled: bool = True,
    opacity: float = 1.0,
) -> StemLayer:
    return StemLayer(
        slot=slot,
        pm=MagicMock(),
        fbo=MagicMock(enabled=enabled, opacity=opacity),
        playlist=_playlist(slot),
        visibility_level=visibility_level,
    )


def _drive(
    state: VisualLimiterState,
    *,
    washout: float,
    t_sec: float,
    hot: list[HotLayerRef],
    params: VisualLimiterParams | None = None,
) -> None:
    update_limiter_state(
        state,
        washout=washout,
        t_sec=t_sec,
        hot=hot,
        params=params,
    )


def test_unset_role_ranks_as_pulse() -> None:
    assert role_rank(None) == role_rank("pulse")


def test_priority_weight_favors_bed_over_lead() -> None:
    assert priority_weight(role_rank("bed")) > priority_weight(role_rank("lead"))


def test_layer_gain_from_target_spreads_by_weight() -> None:
    target = 0.6
    assert layer_gain_from_target(target, 1.0) == pytest.approx(0.6)
    assert layer_gain_from_target(target, 0.15) == pytest.approx(0.94)


def test_target_bus_gain_below_threshold_is_unity() -> None:
    assert target_bus_gain(0.5, threshold=0.65, ratio=3.0) == pytest.approx(1.0)


def test_target_bus_gain_higher_ratio_reduces_more() -> None:
    envelope = 0.85
    gentle = target_bus_gain(envelope, threshold=0.65, ratio=2.0)
    aggressive = target_bus_gain(envelope, threshold=0.65, ratio=8.0)
    assert gentle < 1.0
    assert aggressive < gentle


def test_compensated_washout_undoes_applied_gains() -> None:
    dimmed = _tone_grid(0.4, gain=0.5)
    assert compensated_washout(dimmed, {}) == 0.0
    gains = {"layer_1": 0.5, "layer_2": 0.5}
    assert compensated_washout(dimmed, gains) == pytest.approx(0.4)


def test_envelope_attacks_on_sustained_high_busyness() -> None:
    state = VisualLimiterState()
    hot = [_hot("layer_1", role="bed")]
    params = VisualLimiterParams(release_tc=1.0)
    unducked = _OVER

    _drive(state, washout=unducked, t_sec=0.0, hot=hot, params=params)
    assert state.envelope == pytest.approx(0.0)

    _drive(state, washout=unducked, t_sec=ATTACK_TC * 0.5, hot=hot, params=params)
    assert 0.0 < state.envelope < unducked

    for step in range(20):
        t = ATTACK_TC + step * 0.05
        _drive(state, washout=unducked, t_sec=t, hot=hot, params=params)
    assert state.envelope > DEFAULT_THRESHOLD
    assert state.gain_for("layer_1") < 1.0


def test_envelope_releases_when_busyness_drops() -> None:
    state = VisualLimiterState()
    hot = [_hot("layer_1", role="bed")]
    params = VisualLimiterParams(release_tc=0.3)

    for step in range(30):
        _drive(
            state,
            washout=_OVER,
            t_sec=step * 0.05,
            hot=hot,
            params=params,
        )
    peak_envelope = state.envelope
    assert peak_envelope > DEFAULT_THRESHOLD
    assert state.gain_for("layer_1") < 1.0

    for step in range(40):
        _drive(
            state,
            washout=_UNDER,
            t_sec=1.5 + step * 0.05,
            hot=hot,
            params=params,
        )
    assert state.envelope < peak_envelope
    assert state.gain_for("layer_1") == pytest.approx(1.0, abs=0.05)


def test_gain_compensation_stabilizes_under_feedback() -> None:
    state = VisualLimiterState()
    hot = [_hot("layer_1", role="bed")]
    params = VisualLimiterParams(release_tc=DEFAULT_RELEASE_TC)
    unducked = _OVER

    def measured() -> float:
        avg_gain = (
            sum(state.gains.values()) / len(state.gains) if state.gains else 1.0
        )
        return compensated_washout(_tone_grid(unducked, gain=avg_gain), state.gains)

    for step in range(80):
        _drive(state, washout=measured(), t_sec=step * 0.05, hot=hot, params=params)

    assert state.envelope > DEFAULT_THRESHOLD
    final_gain = state.gain_for("layer_1")
    for step in range(10):
        t = 4.0 + step * 0.05
        _drive(state, washout=measured(), t_sec=t, hot=hot, params=params)
        assert abs(state.gain_for("layer_1") - final_gain) < 0.08
        final_gain = state.gain_for("layer_1")


def test_distribute_gain_bed_ducks_more_than_lead() -> None:
    state = VisualLimiterState()
    hot = [
        _hot("layer_1", role="bed", z_index=0),
        _hot("layer_2", role="lead", z_index=1),
    ]
    distribute_gain(state, hot, 0.6)
    assert state.gain_for("layer_1") == pytest.approx(0.6)
    assert state.gain_for("layer_2") == pytest.approx(0.94)


def test_seek_clears_state() -> None:
    state = VisualLimiterState()
    hot = [_hot("layer_1", role="bed")]

    state.last_t_sec = 10.0
    for step in range(20):
        _drive(state, washout=_OVER, t_sec=10.0 + step * 0.05, hot=hot)
    assert state.gain_for("layer_1") < 1.0

    assert reset_if_seek(state, 1.0) is True
    assert state.gains == {}
    assert state.envelope == pytest.approx(0.0)
    assert state.last_t_sec == pytest.approx(1.0)
    assert state.controller_t_sec is None

    _drive(state, washout=_UNDER, t_sec=1.0, hot=hot)
    assert state.gains == {}


def test_collect_hot_layers_uses_role_and_level() -> None:
    session = _session(timeline_enabled=True)
    session.timeline.lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=[SlotCue(t=0.0, level=1.0, role="lead")],
        ),
        "layer_2": TimelineLane(
            baseline=0.0,
            cues=[SlotCue(t=0.0, level=0.5, role="bed")],
        ),
        "layer_3": empty_lane(),
        "layer_4": empty_lane(),
    }
    layers = {
        "layer_1": _stem("layer_1", visibility_level=1.0),
        "layer_2": _stem("layer_2", visibility_level=0.5),
        "layer_3": _stem("layer_3", visibility_level=0.0),
        "layer_4": _stem("layer_4", visibility_level=0.0),
    }
    hot = collect_hot_layers(LimiterFrameState.from_session(session), layers, 1.0)
    assert [h.slot for h in hot] == ["layer_1", "layer_2"]


@pytest.mark.parametrize("timeline_enabled", [False, True])
def test_the_limiter_never_dims_a_placed_layer(timeline_enabled: bool) -> None:
    session = _session(timeline_enabled=timeline_enabled)
    session.timeline.lanes = {
        slot: TimelineLane(baseline=1.0, cues=[]) for slot in session.layer_z_order
    }
    session.layers["layer_1"].placed = True
    layers = {slot: _stem(slot) for slot in session.layer_z_order}
    hot = collect_hot_layers(LimiterFrameState.from_session(session), layers, 1.0)
    assert [h.slot for h in hot] == ["layer_2", "layer_3", "layer_4"]


def test_apply_effect_modifiers_includes_limiter_gain() -> None:
    session = _session(timeline_enabled=False)
    layer = _stem("layer_1", visibility_level=0.5)
    layer.limiter_gain = _SAMPLE_GAIN
    effect_runtime = MagicMock()
    mod = MagicMock(
        opacity=0.8,
        flash_alpha=0.0,
        bloom_strength=0.0,
        hue_rgb=(1.0, 1.0, 1.0),
        hue_mix=0.0,
        grit_strength=0.0,
        aberration_px=0.0,
    )
    effect_runtime.modifiers.return_value = {
        slot: mod for slot in session.layer_z_order
    }
    apply_effect_modifiers(
        session,
        {"layer_1": layer},
        effect_runtime,
        None,
        0.0,
        update=False,
    )
    assert layer.fbo.opacity == pytest.approx(0.8 * 0.5 * _SAMPLE_GAIN)


def test_visual_limiter_inactive_when_disabled() -> None:
    session = _session(timeline_enabled=False)
    assert visual_limiter_active(LimiterFrameState.from_session(session)) is True
    session.layout.limiter.enabled = False
    assert visual_limiter_active(LimiterFrameState.from_session(session)) is False


def test_visual_limiter_inactive_under_split() -> None:
    session = _session(timeline_enabled=False)
    session.layout.mode = "split"
    assert session.layout.limiter.enabled is True
    assert visual_limiter_active(LimiterFrameState.from_session(session)) is False


def test_visual_limiter_inactive_while_washout_guards_are_off() -> None:
    session = _session(timeline_enabled=False)
    session.layout.washout_guards = False
    assert session.layout.limiter.enabled is True
    assert visual_limiter_active(LimiterFrameState.from_session(session)) is False


def test_visual_limiter_active_when_timeline_disabled() -> None:
    session = _session(timeline_enabled=False)
    frame = LimiterFrameState.from_session(session)
    assert visual_limiter_active(frame) is True
    layers = {
        "layer_1": _stem("layer_1"),
        "layer_2": _stem("layer_2", enabled=False),
        "layer_3": _stem("layer_3", opacity=0.0),
        "layer_4": _stem("layer_4"),
    }
    hot = collect_hot_layers(frame, layers, 1.0)
    assert [item.slot for item in hot] == ["layer_1", "layer_4"]
    assert all(item.role_rank == role_rank(None) for item in hot)

    state = VisualLimiterState()
    for step in range(30):
        _drive(state, washout=_OVER, t_sec=step * 0.05, hot=hot)
    assert state.gain_for("layer_1") < 1.0
    assert state.gain_for("layer_1") == pytest.approx(state.gain_for("layer_4"))
    assert state.gain_for("layer_2") == pytest.approx(1.0)
    assert state.gain_for("layer_3") == pytest.approx(1.0)


def test_collect_hot_layers_unset_role_is_pulse() -> None:
    session = _session(timeline_enabled=True)
    session.timeline.lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=[SlotCue(t=0.0, level=1.0)],
        ),
        "layer_2": TimelineLane(
            baseline=1.0,
            cues=[],
        ),
    }
    layers = {
        "layer_1": _stem("layer_1", visibility_level=1.0),
        "layer_2": _stem("layer_2", visibility_level=1.0),
        "layer_3": _stem("layer_3", visibility_level=0.0),
        "layer_4": _stem("layer_4", visibility_level=0.0, enabled=False),
    }
    hot = collect_hot_layers(LimiterFrameState.from_session(session), layers, 1.0)
    assert [item.slot for item in hot] == ["layer_1", "layer_2"]
    assert all(item.role_rank == role_rank("pulse") for item in hot)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda session: setattr(session, "solo_slot", "layer_1"),
        lambda session: setattr(session, "audition", LayerAudition("layer_1")),
        lambda session: setattr(session.settings, "editor_mode", "preset_curation"),
        lambda session: setattr(session.timeline, "recording", True),
    ],
)
def test_visual_limiter_idle_for_exclusions(mutate) -> None:
    session = _session(timeline_enabled=True)
    mutate(session)
    assert visual_limiter_active(LimiterFrameState.from_session(session)) is False
    session.timeline.enabled = False
    assert visual_limiter_active(LimiterFrameState.from_session(session)) is False


def test_visual_limiter_ignores_post_fx_master_and_solo() -> None:
    session = _session(timeline_enabled=False)
    session.post_fx.enabled = False
    session.post_fx_solo = True
    assert visual_limiter_active(LimiterFrameState.from_session(session)) is True
    session.timeline.enabled = True
    assert visual_limiter_active(LimiterFrameState.from_session(session)) is True


def test_apply_visual_limiter_gains_resets_when_disabled() -> None:
    session = _session(timeline_enabled=False)
    session.layout.limiter.enabled = False
    state = VisualLimiterState()
    state.gains["layer_1"] = _SAMPLE_GAIN
    layer = _stem("layer_1", visibility_level=1.0)
    layer.limiter_gain = _SAMPLE_GAIN
    runtime = MagicMock()
    runtime.visual_limiter = state
    runtime.seed.session = session
    runtime.layers_by_slot = {"layer_1": layer}
    apply_visual_limiter_gains(runtime)
    assert state.gains == {}
    assert layer.limiter_gain == pytest.approx(1.0)


def test_update_limiter_state_uses_session_params() -> None:
    state = VisualLimiterState()
    hot = [_hot("layer_1", role="bed")]
    params = VisualLimiterParams(threshold=0.40, ratio=3.0, release_tc=0.45)

    _drive(state, washout=0.30, t_sec=0.0, hot=hot, params=params)
    assert state.gains == {}

    for step in range(30):
        _drive(
            state,
            washout=0.60,
            t_sec=0.05 + step * 0.05,
            hot=hot,
            params=params,
        )
    assert state.gain_for("layer_1") < 1.0


def test_queue_tone_grid_delegates_to_post_process() -> None:
    compositor = MagicMock(content_texture_id=9, content_width=1280, content_height=720)
    post_process = MagicMock()
    expected = np.zeros((GRID_HEIGHT, GRID_WIDTH, 2), dtype=np.float32)
    post_process.queue_tone_grid.return_value = expected

    grid = queue_tone_grid(compositor, post_process)

    post_process.queue_tone_grid.assert_called_once_with(
        9,
        1280,
        720,
        grid_width=GRID_WIDTH,
        grid_height=GRID_HEIGHT,
    )
    assert grid is expected


def _washout_core(session: TuningSession, grids: list[np.ndarray | None]) -> MagicMock:
    core = MagicMock()
    core.visual_limiter = VisualLimiterState()
    core.compositor = MagicMock(content_texture_id=9, content_width=64, content_height=36)
    core.post_process.queue_tone_grid.side_effect = grids
    core.layers_by_slot = {"layer_1": _stem("layer_1")}
    return core


def test_observe_frame_washout_skips_until_a_grid_arrives() -> None:
    session = _session(timeline_enabled=False)
    frame = LimiterFrameState.from_session(session)
    core = _washout_core(session, [None, _tone_grid(1.0)])

    observe_frame_washout(core, 1.0, frame)
    assert core.visual_limiter.controller_t_sec is None

    observe_frame_washout(core, 1.02, frame)
    assert core.visual_limiter.controller_t_sec == pytest.approx(1.02)


def test_observe_frame_washout_ducks_a_washed_out_frame() -> None:
    session = _session(timeline_enabled=False)
    frame = LimiterFrameState.from_session(session)
    washed = _tone_grid(DEFAULT_THRESHOLD + 0.3)
    core = _washout_core(session, [washed] * 30)
    for step in range(30):
        observe_frame_washout(core, 1.0 + step * 0.05, frame)
    assert core.visual_limiter.gain_for("layer_1") < 1.0


def test_observe_frame_washout_leaves_a_bright_colourful_frame_alone() -> None:
    session = _session(timeline_enabled=False)
    frame = LimiterFrameState.from_session(session)
    vivid = _tone_grid(1.0)
    vivid[..., 1] = 1.0
    core = _washout_core(session, [vivid] * 30)
    for step in range(30):
        observe_frame_washout(core, 1.0 + step * 0.05, frame)
    assert core.visual_limiter.gain_for("layer_1") == 1.0


def test_observe_frame_washout_drops_queued_grid_on_seek() -> None:
    session = _session(timeline_enabled=False)
    frame = LimiterFrameState.from_session(session)
    grid = _tone_grid(0.5)
    core = _washout_core(session, [grid, grid])

    observe_frame_washout(core, 1.0, frame)
    core.post_process.drop_queued_tone_grid.assert_not_called()

    observe_frame_washout(core, 30.0, frame)
    core.post_process.drop_queued_tone_grid.assert_called_once()


def test_observe_frame_washout_drops_queued_grid_while_inactive() -> None:
    session = _session(timeline_enabled=False)
    session.layout.limiter.enabled = False
    core = _washout_core(session, [])

    observe_frame_washout(core, 1.0, LimiterFrameState.from_session(session))

    core.post_process.drop_queued_tone_grid.assert_called_once()
    core.post_process.queue_tone_grid.assert_not_called()


def test_bus_gain_follows_the_target_and_resets_to_unity() -> None:
    state = VisualLimiterState()
    hot = [_hot("layer_1", role="bed")]
    params = VisualLimiterParams(release_tc=1.0)
    for step in range(20):
        _drive(state, washout=_OVER, t_sec=step * 0.05, hot=hot, params=params)
    expected = target_bus_gain(
        state.envelope, threshold=params.threshold, ratio=params.ratio
    )
    assert state.bus_gain == pytest.approx(expected)
    assert state.bus_gain < 1.0
    state.reset()
    assert state.bus_gain == 1.0
