"""Layout > Mixer meters: audio level, light level, and their fall."""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace
from typing import Iterator

import numpy as np
import pytest

from cleave.viz.mixer_meters import (
    AUDIO_FLOOR_DB,
    METER_RELEASE_SEC,
    MixerMeters,
    audio_level,
    light_level,
    light_luma_source,
    meter_fall,
)


def test_audio_level_full_scale_fills_and_silence_empties() -> None:
    assert audio_level(np.ones(100, dtype=np.float32)) == pytest.approx(1.0)
    assert audio_level(np.zeros(100, dtype=np.float32)) == 0.0
    assert audio_level(np.array([], dtype=np.float32)) == 0.0


def test_audio_level_is_on_a_db_scale() -> None:
    # Half the floor in dB fills half the meter.
    rms = 10.0 ** (AUDIO_FLOOR_DB / 2.0 / 20.0)
    assert audio_level(np.full(100, rms, dtype=np.float32)) == pytest.approx(0.5)


def test_light_level_scales_by_opacity_and_clamps() -> None:
    assert light_level(0.5, 0.5) == pytest.approx(0.25)
    assert light_level(2.0, 1.0) == 1.0


def test_meter_rises_at_once_and_falls_smoothly() -> None:
    assert meter_fall(0.2, 0.9, 0.016) == 0.9
    fallen = meter_fall(1.0, 0.0, METER_RELEASE_SEC)
    assert fallen == pytest.approx(np.exp(-1.0))
    assert meter_fall(0.5, 0.0, 0.0) == 0.5


class _FakePost:
    def __init__(self, mean: float) -> None:
        self.mean = mean
        self.queued: set[str] = set()
        self.dropped: list[str] = []

    @contextmanager
    def batch(self) -> Iterator[None]:
        yield

    def queue_luma_grid(self, _tex, _w, _h, *, grid_width, grid_height, source):
        previous = source in self.queued
        self.queued.add(source)
        if not previous:
            return None
        return np.full((grid_height, grid_width), self.mean, dtype=np.float32)

    def drop_queued_luma_grid(self, source: str) -> None:
        self.queued.discard(source)
        self.dropped.append(source)


def _world(*, enabled: bool = True, opacity: float = 0.5):
    session = SimpleNamespace(
        layer_z_order=("layer_1",),
        layers={"layer_1": SimpleNamespace(stem="drums")},
    )
    fbo = SimpleNamespace(
        texture_id=5, width=64, height=36, opacity=opacity, enabled=enabled
    )
    layers = {"layer_1": SimpleNamespace(fbo=fbo)}
    pcm = SimpleNamespace(
        sample_rate_hz=1000.0,
        slice_pcm=lambda _stem, _t, n: np.ones(n, dtype=np.float32),
    )
    return session, layers, pcm


def test_update_reads_audio_now_and_light_a_frame_later() -> None:
    session, layers, pcm = _world()
    post = _FakePost(mean=0.8)
    meters = MixerMeters()

    meters.update(session, layers, pcm, post, 10.0, paused=False, now=0.0)
    first = meters.reading("layer_1")
    assert first is not None
    assert first.audio == pytest.approx(1.0)
    assert first.light == 0.0

    meters.update(session, layers, pcm, post, 10.016, paused=False, now=0.016)
    assert meters.reading("layer_1").light == pytest.approx(0.4)


def test_paused_audio_falls_and_hidden_layer_drops_its_grid() -> None:
    session, layers, pcm = _world(enabled=False)
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    meters.update(session, layers, pcm, post, 1.0, paused=True, now=0.0)

    reading = meters.reading("layer_1")
    assert reading is not None
    assert reading.audio == 0.0
    assert reading.light == 0.0
    assert post.dropped == [light_luma_source("layer_1")]


def test_stop_forgets_readings_and_grids() -> None:
    session, layers, pcm = _world()
    post = _FakePost(mean=0.8)
    meters = MixerMeters()
    meters.update(session, layers, pcm, post, 1.0, paused=False, now=0.0)

    meters.stop(post)

    assert meters.reading("layer_1") is None
    assert light_luma_source("layer_1") not in post.queued
