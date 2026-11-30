"""Layout > Mixer meters: each layer's stem audio level and the light it adds.

Both are measured only while the Mixer page is showing. The audio meter is
the RMS of the stem's PCM just before the playhead, in decibels. The light
meter is the layer's mean luma, read back a frame late from a small grid of
its finished texture (``GlPostProcess.queue_luma_grid``, so the CPU never
waits on the GPU), times the opacity it composites at. Each meter rises at
once and falls smoothly, like an audio channel meter.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from cleave.gl_post_process import GlPostProcess
    from cleave.stem_pcm import StemPcmBank
    from cleave.viz.layer import StemLayer
    from cleave.viz.session import TuningSession

# Audio measured over this much PCM ending at the playhead.
AUDIO_WINDOW_SEC = 0.05
# The audio meter's empty end, in dBFS; 0 dBFS fills it.
AUDIO_FLOOR_DB = -48.0
# Time constant of a meter's fall, in seconds.
METER_RELEASE_SEC = 0.25
# Grid the light meter samples a layer's texture on.
LIGHT_GRID_WIDTH = 16
LIGHT_GRID_HEIGHT = 9


@dataclass
class MeterReading:
    """One card's meters, each 0 (empty) to 1 (full)."""

    audio: float = 0.0
    light: float = 0.0


def light_luma_source(slot: str) -> str:
    """The ``queue_luma_grid`` source key for *slot*'s light meter."""
    return f"mixer:{slot}"


def audio_level(pcm: np.ndarray) -> float:
    """Meter fill for *pcm* (float samples, any channel layout): RMS on a dB scale."""
    if pcm.size == 0:
        return 0.0
    rms = float(np.sqrt(np.mean(np.square(pcm, dtype=np.float64))))
    if rms <= 0.0:
        return 0.0
    db = 20.0 * math.log10(rms)
    return max(0.0, min(1.0, 1.0 - db / AUDIO_FLOOR_DB))


def light_level(mean_luma: float, opacity: float) -> float:
    """Meter fill for a layer of *mean_luma* compositing at *opacity*."""
    return max(0.0, min(1.0, mean_luma * opacity))


def meter_fall(shown: float, target: float, dt_sec: float) -> float:
    """The next shown value: up to *target* at once, down towards it smoothly."""
    if target >= shown:
        return target
    if dt_sec <= 0.0:
        return shown
    keep = math.exp(-dt_sec / METER_RELEASE_SEC)
    return target + (shown - target) * keep


class MixerMeters:
    """The Mixer cards' meter readings, updated once per frame while shown."""

    def __init__(self) -> None:
        self._readings: dict[str, MeterReading] = {}
        self._last_now: float | None = None

    def reading(self, slot: str) -> MeterReading | None:
        """*slot*'s meters, or None while they are not being measured."""
        return self._readings.get(slot)

    def stop(self, post_process: GlPostProcess) -> None:
        """Stop measuring: forget the readings and any grid still in flight."""
        if not self._readings and self._last_now is None:
            return
        for slot in self._readings:
            post_process.drop_queued_luma_grid(light_luma_source(slot))
        self._readings.clear()
        self._last_now = None

    def update(
        self,
        session: TuningSession,
        layers_by_slot: dict[str, StemLayer],
        pcm_bank: StemPcmBank,
        post_process: GlPostProcess,
        t_sec: float,
        *,
        paused: bool,
        now: float,
    ) -> None:
        """Measure every layer for this frame. *now* is a wall clock in seconds."""
        dt = 0.0 if self._last_now is None else now - self._last_now
        self._last_now = now
        for slot in tuple(self._readings):
            if slot not in layers_by_slot:
                post_process.drop_queued_luma_grid(light_luma_source(slot))
                del self._readings[slot]
        n_audio = max(1, int(round(AUDIO_WINDOW_SEC * pcm_bank.sample_rate_hz)))
        with post_process.batch():
            for slot in session.layer_z_order:
                layer = layers_by_slot.get(slot)
                if layer is None:
                    continue
                reading = self._readings.setdefault(slot, MeterReading())
                if paused:
                    audio = 0.0
                else:
                    stem = session.layers[slot].stem
                    start = max(0.0, t_sec - AUDIO_WINDOW_SEC)
                    audio = audio_level(pcm_bank.slice_pcm(stem, start, n_audio))
                reading.audio = meter_fall(reading.audio, audio, dt)
                fbo = layer.fbo
                if not fbo.enabled or fbo.opacity <= 0.0:
                    # Hidden: nothing to sample, and a grid already in flight
                    # shows an image the frame no longer has.
                    post_process.drop_queued_luma_grid(light_luma_source(slot))
                    reading.light = meter_fall(reading.light, 0.0, dt)
                    continue
                grid = post_process.queue_luma_grid(
                    fbo.texture_id,
                    fbo.width,
                    fbo.height,
                    grid_width=LIGHT_GRID_WIDTH,
                    grid_height=LIGHT_GRID_HEIGHT,
                    source=light_luma_source(slot),
                )
                if grid is not None:
                    light = light_level(float(np.mean(grid)), fbo.opacity)
                    reading.light = meter_fall(reading.light, light, dt)
