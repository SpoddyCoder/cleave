"""Layout > Mixer meters: audio level, light level, and their fall."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from cleave.gl_meter_grids import MeterGridSource
from cleave.viz.mixer_meters import (
    AUDIO_FLOOR_DB,
    HOT_LAMP_HOLD_SEC,
    HOT_LUMA,
    METER_RELEASE_SEC,
    OUTPUT_GRID_KEY,
    PEAK_HOLD_SEC,
    FIGURE_WINDOW_SEC,
    BlockMean,
    LimiterReading,
    AUDIO_OVER_HOLD_SEC,
    MixerMeters,
    audio_level,
    audio_rms,
    opacity_cut,
    hot_fraction,
    light_level,
    meter_fall,
    peak_hold,
)


def test_audio_level_full_scale_fills_and_silence_empties() -> None:
    assert audio_level(audio_rms(np.ones(100, dtype=np.float32))) == pytest.approx(1.0)
    assert audio_level(audio_rms(np.zeros(100, dtype=np.float32))) == 0.0
    assert audio_level(audio_rms(np.array([], dtype=np.float32))) == 0.0


def test_audio_rms_applies_gain_and_past_full_scale_pins() -> None:
    pcm = np.full(100, 0.5, dtype=np.float32)
    assert audio_rms(pcm, 4.0) == pytest.approx(2.0)
    assert audio_level(audio_rms(pcm, 4.0)) == 1.0


def test_audio_level_is_on_a_db_scale() -> None:
    # Half the floor in dB fills half the meter.
    rms = 10.0 ** (AUDIO_FLOOR_DB / 2.0 / 20.0)
    assert audio_level(audio_rms(np.full(100, rms, dtype=np.float32))) == pytest.approx(0.5)


def test_light_level_scales_by_opacity_and_clamps() -> None:
    assert light_level(0.5, 0.5) == pytest.approx(0.25)
    assert light_level(2.0, 1.0) == 1.0


def test_meter_rises_at_once_and_falls_smoothly() -> None:
    assert meter_fall(0.2, 0.9, 0.016) == 0.9
    fallen = meter_fall(1.0, 0.0, METER_RELEASE_SEC)
    assert fallen == pytest.approx(np.exp(-1.0))
    assert meter_fall(0.5, 0.0, 0.0) == 0.5


class _FakePost:
    def __init__(self, mean: float, saturation: float = 0.0) -> None:
        self.mean = mean
        self.saturation = saturation
        self.queued: dict[str, MeterGridSource] = {}
        # True while the GPU has finished nothing new.
        self.stalled = False

    def queue_meter_grids(self, sources):
        """The set queued by the last call, as if the GPU finished in a frame."""
        previous, self.queued = self.queued, {s.key: s for s in sources}
        if self.stalled or not previous:
            return None
        tone = (self.mean, self.saturation)
        return {
            key: np.full((s.grid_height, s.grid_width, 2), tone, dtype=np.float32)
            for key, s in previous.items()
        }

    def drop_meter_grids(self) -> None:
        self.queued = {}


def _light(meters, session, layers, post, *, now: float) -> None:
    meters.measure_light(session, layers, post, 9, 64, 36, now=now)


def _world(
    *,
    enabled: bool = True,
    opacity: float = 0.5,
    split: bool = False,
    placed: bool = False,
    limiter_gain: float = 1.0,
    audio_gain: float = 1.0,
    pcm_level: float = 1.0,
):
    session = SimpleNamespace(
        layer_z_order=("layer_1",),
        layers={"layer_1": SimpleNamespace(stem="drums", mix_blend_pct=0, audio_gain=audio_gain)},
        layout=SimpleNamespace(split=split, limiter=SimpleNamespace(threshold=0.45)),
        layer_in_split=lambda _slot: split and not placed,
        split_group=("layer_1",) if split and not placed else (),
    )
    fbo = SimpleNamespace(
        texture_id=5, width=64, height=36, opacity=opacity, enabled=enabled
    )
    layers = {"layer_1": SimpleNamespace(fbo=fbo, limiter_gain=limiter_gain)}
    pcm = SimpleNamespace(
        sample_rate_hz=1000.0,
        slice_pcm=lambda _stem, _t, n: np.ones(n, dtype=np.float32),
        layer_feed=lambda _stem, _blend, _t, n: np.full(n, pcm_level, dtype=np.float32),
    )
    return session, layers, pcm


def test_update_reads_audio_now_and_light_a_frame_later() -> None:
    session, layers, pcm = _world()
    post = _FakePost(mean=0.8)
    meters = MixerMeters()

    meters.update(session, layers, pcm, 10.0, paused=False, now=0.0)
    _light(meters, session, layers, post, now=0.0)
    first = meters.reading("layer_1")
    assert first is not None
    assert first.audio == pytest.approx(1.0)
    assert first.light == 0.0

    meters.update(session, layers, pcm, 10.016, paused=False, now=0.016)
    _light(meters, session, layers, post, now=0.016)
    assert meters.reading("layer_1").light == pytest.approx(0.4)


def test_audio_meter_reads_after_gain_and_lights_over_full_scale() -> None:
    post = _FakePost(mean=0.8)
    session, layers, pcm = _world(audio_gain=0.5)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 10.0, paused=False, now=0.0)
    reading = meters.reading("layer_1")
    assert reading.audio == pytest.approx(audio_level(0.5))
    assert not reading.audio_over_lit(0.0)

    session, layers, pcm = _world(audio_gain=4.0, pcm_level=0.5)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 10.0, paused=False, now=0.0)
    reading = meters.reading("layer_1")
    assert reading.audio == 1.0
    assert reading.audio_over_lit(AUDIO_OVER_HOLD_SEC / 2)
    assert not reading.audio_over_lit(AUDIO_OVER_HOLD_SEC + 0.01)


def test_paused_audio_falls_and_hidden_layer_drops_its_grid() -> None:
    session, layers, pcm = _world(enabled=False)
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=True, now=0.0)
    _light(meters, session, layers, post, now=0.0)

    reading = meters.reading("layer_1")
    assert reading is not None
    assert reading.audio == 0.0
    assert reading.light == 0.0
    assert "layer_1" not in post.queued


def test_stop_forgets_readings_and_grids() -> None:
    session, layers, pcm = _world()
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0)
    _light(meters, session, layers, post, now=0.0)

    meters.stop(post)

    assert meters.reading("layer_1") is None
    assert "layer_1" not in post.queued


def test_peak_rises_at_once_holds_then_falls() -> None:
    assert peak_hold(0.2, 0.0, 0.7, 1.0, 0.016) == (0.7, 1.0)
    # Held while younger than the hold time.
    assert peak_hold(0.7, 1.0, 0.1, 1.0 + PEAK_HOLD_SEC / 2, 0.016) == (0.7, 1.0)
    peak, held_at = peak_hold(0.7, 1.0, 0.1, 1.0 + PEAK_HOLD_SEC + 0.1, METER_RELEASE_SEC)
    assert held_at == 1.0
    assert 0.1 < peak < 0.7


def test_hot_fraction_counts_samples_near_white() -> None:
    grid = np.zeros((2, 5), dtype=np.float32)
    grid[0, :2] = HOT_LUMA
    assert hot_fraction(grid) == pytest.approx(0.2)
    assert hot_fraction(np.zeros((0,), dtype=np.float32)) == 0.0


def test_opacity_cut_is_the_share_of_opacity_taken_off() -> None:
    assert opacity_cut(1.0) == 0.0
    assert opacity_cut(0.72) == pytest.approx(0.28)
    assert opacity_cut(0.0) == 1.0
    assert opacity_cut(1.2) == 0.0


def test_split_light_reads_the_layers_own_brightness_whatever_its_share() -> None:
    session, layers, pcm = _world(split=True, opacity=0.5)
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0, shares=(0.25,))
    _light(meters, session, layers, post, now=0.0)
    meters.update(session, layers, pcm, 1.016, paused=False, now=0.016, shares=(0.25,))
    _light(meters, session, layers, post, now=0.016)
    assert meters.reading("layer_1").light == pytest.approx(0.8)
    output = meters.output()
    assert output is not None
    assert output.shares == (("layer_1", 0.25),)


def test_a_placed_layer_has_no_region_share_and_reads_at_its_opacity() -> None:
    session, layers, pcm = _world(split=True, placed=True, opacity=0.5)
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    for now in (0.0, 0.016):
        meters.update(session, layers, pcm, 1.0 + now, paused=False, now=now, shares=())
        _light(meters, session, layers, post, now=now)
    assert meters.reading("layer_1").light == pytest.approx(0.4)
    assert meters.output().shares == ()


def test_split_light_is_empty_for_a_layer_with_no_region() -> None:
    session, layers, pcm = _world(split=True, opacity=1.0)
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0, shares=(0.0,))
    _light(meters, session, layers, post, now=0.0)
    meters.update(session, layers, pcm, 1.016, paused=False, now=0.016, shares=(0.0,))
    _light(meters, session, layers, post, now=0.016)
    assert meters.reading("layer_1").light == 0.0


def test_stack_output_has_no_shares_and_reads_the_limiter() -> None:
    session, layers, pcm = _world(limiter_gain=0.5)
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    limiter = LimiterReading(envelope=0.6, bus_gain=0.5, threshold=0.4)
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0, limiter=limiter)
    output = meters.output()
    assert output is not None
    assert output.shares is None
    assert output.drive == pytest.approx(0.6)
    assert output.threshold == pytest.approx(0.4)
    # The bar follows the frame; the figures wait for their block.
    assert output.cut == pytest.approx(0.5)
    assert output.cut_figure == 0.0
    assert meters.reading("layer_1").limiter_cut == 0.0
    meters.update(
        session, layers, pcm, 1.5, paused=False, now=FIGURE_WINDOW_SEC, limiter=limiter
    )
    assert output.cut_figure == pytest.approx(0.5)
    assert meters.reading("layer_1").limiter_cut == pytest.approx(0.5)


def test_limiter_cut_figure_changes_only_once_per_window() -> None:
    session, layers, pcm = _world()
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    for now, gain in ((0.0, 0.6), (0.1, 1.0), (0.3, 1.0)):
        limiter = LimiterReading(envelope=0.6, bus_gain=gain, threshold=0.4)
        meters.update(session, layers, pcm, 1.0, paused=False, now=now, limiter=limiter)
    output = meters.output()
    assert output is not None
    assert output.cut == 0.0
    assert output.cut_figure == 0.0
    limiter = LimiterReading(envelope=0.6, bus_gain=1.0, threshold=0.4)
    meters.update(session, layers, pcm, 1.0, paused=False, now=FIGURE_WINDOW_SEC, limiter=limiter)
    # The block's mean of 0.4, 0, 0 and 0.
    assert output.cut_figure == pytest.approx(0.1)
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.7, limiter=limiter)
    assert output.cut_figure == pytest.approx(0.1)


def test_output_limiter_reads_none_while_not_live() -> None:
    session, layers, pcm = _world()
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0)
    output = meters.output()
    assert output is not None
    assert output.drive is None and output.cut is None


def test_measure_light_reads_light_a_frame_later_and_lights_the_hot_lamp() -> None:
    session, layers, pcm = _world()
    post = _FakePost(mean=1.0)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0)

    _light(meters, session, layers, post, now=0.0)
    output = meters.output()
    assert output is not None and output.light == 0.0

    _light(meters, session, layers, post, now=0.016)
    # The meter and hot lamp follow every frame; the figure waits for its block.
    assert output.light == pytest.approx(1.0)
    assert output.light_peak == pytest.approx(1.0)
    assert output.hot_fraction == pytest.approx(1.0)
    assert output.hot_lit(0.016 + HOT_LAMP_HOLD_SEC / 2)
    assert not output.hot_lit(0.016 + HOT_LAMP_HOLD_SEC + 0.01)
    assert output.light_figure == 0.0

    _light(meters, session, layers, post, now=0.016 + FIGURE_WINDOW_SEC)
    assert output.light_figure == pytest.approx(1.0)


def test_output_light_figure_changes_only_once_per_window() -> None:
    session, layers, pcm = _world()
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0)
    _light(meters, session, layers, post, now=0.0)
    output = meters.output()
    assert output is not None
    _light(meters, session, layers, post, now=0.1)
    assert output.light == pytest.approx(0.8)
    post.mean = 0.2
    _light(meters, session, layers, post, now=0.3)
    # The meter falls toward the new frame while the figure holds.
    assert output.light < 0.8
    assert output.light_figure == 0.0
    _light(meters, session, layers, post, now=0.1 + FIGURE_WINDOW_SEC)
    # The block's mean of 0.8, 0.2 and 0.2, all at once.
    assert output.light_figure == pytest.approx(0.4)
    _light(meters, session, layers, post, now=0.7)
    assert output.light_figure == pytest.approx(0.4)


def test_block_mean_hands_back_each_blocks_mean_once_it_closes() -> None:
    block = BlockMean(0.5)
    assert block.add(0.0, 1.0) is None
    assert block.add(0.25, 0.0) is None
    assert block.add(0.5, 0.5) == pytest.approx(0.5)
    # A new block starts empty.
    assert block.add(0.75, 1.0) is None
    assert block.add(1.0, 1.0) == pytest.approx(1.0)


def test_washout_share_changes_only_once_per_window() -> None:
    session, layers, pcm = _world()
    post = _FakePost(mean=0.9, saturation=0.0)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0)
    _light(meters, session, layers, post, now=0.0)
    output = meters.output()
    assert output is not None
    _light(meters, session, layers, post, now=0.1)
    post.saturation = 1.0
    _light(meters, session, layers, post, now=0.3)
    # Mid-block: the figure has not moved yet.
    assert output.washout_fraction == 0.0
    _light(meters, session, layers, post, now=0.1 + FIGURE_WINDOW_SEC)
    # One pale frame of three: the block's mean, all at once.
    assert output.washout_fraction == pytest.approx(1 / 3)
    _light(meters, session, layers, post, now=0.7)
    assert output.washout_fraction == pytest.approx(1 / 3)


def test_measure_light_lights_the_washout_lamp_on_a_pale_frame_only() -> None:
    session, layers, pcm = _world()
    for saturation, lit in ((0.1, True), (0.8, False)):
        post = _FakePost(mean=0.9, saturation=saturation)
        meters = MixerMeters()
        meters.update(session, layers, pcm, 1.0, paused=False, now=0.0)
        _light(meters, session, layers, post, now=0.0)
        _light(meters, session, layers, post, now=0.016)
        closed = 0.016 + FIGURE_WINDOW_SEC
        _light(meters, session, layers, post, now=closed)
        output = meters.output()
        assert output is not None
        assert output.hot_fraction == 0.0
        assert output.washout_lit(closed + HOT_LAMP_HOLD_SEC / 2) is lit
        assert not output.washout_lit(closed + HOT_LAMP_HOLD_SEC + 0.01)


def test_washout_lamp_lights_past_the_limiter_threshold() -> None:
    session, layers, pcm = _world()
    session.layout.limiter.threshold = 0.6
    post = _FakePost(mean=0.9, saturation=0.0)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0)
    output = meters.output()
    assert output is not None
    assert output.washout_threshold == 0.6
    # A frame washed out all over still sits at, not past, a threshold of 1.
    output.washout_threshold = 1.0
    _light(meters, session, layers, post, now=0.0)
    _light(meters, session, layers, post, now=0.016)
    _light(meters, session, layers, post, now=0.016 + FIGURE_WINDOW_SEC)
    assert output.washout_fraction == 1.0
    assert not output.washout_lit(0.016 + FIGURE_WINDOW_SEC)


def test_measure_light_waits_until_the_mixer_measures() -> None:
    session, layers, _pcm = _world()
    post = _FakePost(mean=1.0)
    meters = MixerMeters()
    _light(meters, session, layers, post, now=0.0)
    assert meters.output() is None
    assert OUTPUT_GRID_KEY not in post.queued


def test_stop_drops_the_output_grid() -> None:
    session, layers, pcm = _world()
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0)
    _light(meters, session, layers, post, now=0.0)

    meters.stop(post)

    assert meters.output() is None
    assert OUTPUT_GRID_KEY not in post.queued


def test_light_max_holds_the_highest_reading_until_reset_and_outlives_stop() -> None:
    session, layers, pcm = _world()
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0)
    _light(meters, session, layers, post, now=0.0)
    meters.update(session, layers, pcm, 1.016, paused=False, now=0.016)
    _light(meters, session, layers, post, now=0.016)
    assert meters.light_max("layer_1") == pytest.approx(0.4)

    post.mean = 0.2
    meters.update(session, layers, pcm, 1.032, paused=False, now=0.032)
    _light(meters, session, layers, post, now=0.032)
    assert meters.light_max("layer_1") == pytest.approx(0.4)

    meters.stop(post)
    assert meters.light_max("layer_1") == pytest.approx(0.4)

    meters.reset_light_max("layer_1")
    assert meters.light_max("layer_1") == 0.0


def test_output_light_max_holds_and_reset_all_clears_every_meter() -> None:
    session, layers, pcm = _world()
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0)
    meters.update(session, layers, pcm, 1.016, paused=False, now=0.016)
    _light(meters, session, layers, post, now=0.016)
    _light(meters, session, layers, post, now=0.032)
    assert meters.output_light_max() == pytest.approx(0.8)

    post.mean = 0.1
    _light(meters, session, layers, post, now=0.048)
    assert meters.output_light_max() == pytest.approx(0.8)

    meters.reset_output_light_max()
    assert meters.output_light_max() == pytest.approx(0.0)
    _light(meters, session, layers, post, now=0.064)
    meters.reset_all_light_max()
    assert meters.output_light_max() == 0.0
    assert meters.light_max("layer_1") == 0.0


def test_light_carries_on_towards_the_last_grid_while_the_gpu_is_behind() -> None:
    session, layers, pcm = _world(opacity=1.0)
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0)
    _light(meters, session, layers, post, now=0.0)
    _light(meters, session, layers, post, now=0.016)
    post.mean = 0.2
    _light(meters, session, layers, post, now=0.032)
    output = meters.output()
    assert output is not None
    layer = meters.reading("layer_1").light
    whole = output.light
    samples = output.light_block.count

    post.stalled = True
    _light(meters, session, layers, post, now=0.132)
    assert 0.2 < meters.reading("layer_1").light < layer
    assert 0.2 < output.light < whole
    # A figure averages frames that were sampled, not frames that waited.
    assert output.light_block.count == samples


def test_a_layer_hidden_with_a_grid_in_flight_ignores_it() -> None:
    session, layers, pcm = _world(opacity=1.0)
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0)
    _light(meters, session, layers, post, now=0.0)
    layers["layer_1"].fbo.enabled = False
    _light(meters, session, layers, post, now=0.016)
    assert meters.reading("layer_1").light == 0.0
    # Shown again before anything new lands: still nothing to show.
    layers["layer_1"].fbo.enabled = True
    post.stalled = True
    _light(meters, session, layers, post, now=0.032)
    assert meters.reading("layer_1").light == 0.0


def test_a_removed_layer_is_forgotten() -> None:
    session, layers, pcm = _world(opacity=1.0)
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    meters.update(session, layers, pcm, 1.0, paused=False, now=0.0)
    _light(meters, session, layers, post, now=0.0)
    session.layer_z_order = ()
    meters.update(session, {}, pcm, 1.0, paused=False, now=0.016)
    _light(meters, session, {}, post, now=0.016)
    assert meters.reading("layer_1") is None
    assert meters.light_max("layer_1") == 0.0
