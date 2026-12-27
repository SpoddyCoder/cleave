"""Layout > Mixer meters: each layer's stem audio level and the light it adds,
and the Output card's readings of the finished frame.

All are measured only while the Mixer page is showing. The audio meter is
the RMS of what the layer's preset hears just before the playhead (the stem
with its mix blend, times its audio gain), in decibels; past 0 dBFS it pins
full and its over lamp lights. The light
meter is the layer's mean luma, from a small grid of its finished texture,
times the opacity it composites at. Under split, where every
layer shows at full strength in its own region, it is the layer's own mean
luma, so it reads how bright the layer's picture is whatever its share of the
frame (a layer with no region reads empty). Each meter rises at once and falls smoothly, like an
audio channel meter, and a light meter's peak tick holds before it falls.

Every grid is read back together a few frames late
(``GlPostProcess.queue_meter_grids``), so the CPU never waits on the GPU. On a
frame with no new grids the light meters carry on towards their last ones.

The Output card reads the content frame after the Washout Guards and before
the fade and overlay cards (``measure_light``, called from
``finish_content_frame``): its mean light, the share of it near white (the hot
lamp under split), the share of it bright and colourless (the washout lamp
under stack, where the Washout Guards keep highlights off white but layers
can still pile up to a pale wash), the limiter's drive against its threshold,
and the opacity cut it asks for.

Limiter cuts are shown as a share of opacity taken off, since the limiter's
gain multiplies each layer's opacity. Each cut's bar follows every frame; its
figure changes once per ``FIGURE_WINDOW_SEC``, as the light figure does.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from cleave.config_schema.render.stack import DEFAULT_VISUAL_LIMITER_THRESHOLD
from cleave.gl_meter_grids import MeterGridSource
from cleave.washout import washout_fraction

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
# Grid the Output card samples the finished frame on: finer, for the lamps.
OUTPUT_GRID_WIDTH = 64
OUTPUT_GRID_HEIGHT = 36
OUTPUT_GRID_KEY = "output"
# A light meter's peak tick holds this long before it falls.
PEAK_HOLD_SEC = 1.5
# Luma at or above this counts as near white.
HOT_LUMA = 0.95
# The hot lamp lights while more of the frame than this is near white,
# and stays lit this long after.
HOT_FRACTION = 0.02
HOT_LAMP_HOLD_SEC = 1.0
# The audio meter's over lamp stays lit this long after the level drops back
# under full scale.
AUDIO_OVER_HOLD_SEC = 1.0
# The Mixer's figures (the Output card's light, washout share, and limiter
# cut, and each layer's limiter cut) change once per this many seconds, to the
# mean of the frames sampled since they last changed, so they can be read and
# the washout lamp does not follow every frame. Meters follow every frame.
FIGURE_WINDOW_SEC = 0.5


@dataclass
class BlockMean:
    """Averages samples in blocks of *span_sec*, handing back each block's
    mean as it closes, so a figure built on it changes once per block."""

    span_sec: float
    started: float | None = None
    total: float = 0.0
    count: int = 0

    def add(self, now: float, value: float) -> float | None:
        """Add *value* at *now*; the block's mean once *span_sec* has passed
        since it started, else None."""
        if self.started is None:
            self.started = now
        self.total += value
        self.count += 1
        if now - self.started < self.span_sec:
            return None
        mean = self.total / self.count
        self.started, self.total, self.count = now, 0.0, 0
        return mean


@dataclass
class MeterReading:
    """One card's meters, each 0 (empty) to 1 (full)."""

    audio: float = 0.0
    # The audio meter's over lamp stays lit until this wall clock time.
    audio_over_until: float = 0.0
    light: float = 0.0
    # The light meter's peak tick, and when it last rose.
    light_peak: float = 0.0
    light_peak_at: float = 0.0
    # The share of this layer's opacity the limiter takes off, 0 to 1 (0 while
    # it is not ducked): the mean of the frames in the last block.
    limiter_cut: float = 0.0
    limiter_block: BlockMean = field(
        default_factory=lambda: BlockMean(FIGURE_WINDOW_SEC), repr=False
    )


    def audio_over_lit(self, now: float) -> bool:
        """True while the audio has been past full scale within the hold."""
        return now < self.audio_over_until


@dataclass
class OutputReading:
    """The Output card's readings of the finished frame."""

    # Mean light, 0 to 1, with its peak tick, following every frame.
    light: float = 0.0
    light_peak: float = 0.0
    light_peak_at: float = 0.0
    # The light figure: the mean of the frames in the last
    # ``FIGURE_WINDOW_SEC`` block, and the frames since it last changed.
    light_figure: float = 0.0
    light_block: BlockMean = field(
        default_factory=lambda: BlockMean(FIGURE_WINDOW_SEC), repr=False
    )
    # Share of the frame near white, 0 to 1, and when the hot lamp goes out.
    hot_fraction: float = 0.0
    hot_until: float = 0.0
    # Share of the frame bright and colourless, 0 to 1, and when the washout
    # lamp goes out.
    washout_fraction: float = 0.0
    washout_until: float = 0.0
    # The washout lamp lights past this share: the visual limiter's threshold,
    # whether or not the limiter is running, so it warns at the level the user
    # chose and stays put while they compare the guards on and off.
    washout_threshold: float = DEFAULT_VISUAL_LIMITER_THRESHOLD
    # The frames' washout shares since the figure last changed.
    washout_block: BlockMean = field(
        default_factory=lambda: BlockMean(FIGURE_WINDOW_SEC), repr=False
    )
    # The limiter's detector, 0 to 1, and its threshold; None while it is not live.
    drive: float | None = None
    threshold: float = 0.0
    # The share of opacity the limiter takes off a layer of full weight, 0 to 1,
    # this frame (the bar); None while it is not live. Its figure is the mean
    # of the frames in the last block.
    cut: float | None = None
    cut_figure: float = 0.0
    cut_block: BlockMean = field(
        default_factory=lambda: BlockMean(FIGURE_WINDOW_SEC), repr=False
    )
    # Each layer's share of the frame under split, in layer order; None in stack.
    shares: tuple[tuple[str, float], ...] | None = None

    def hot_lit(self, now: float) -> bool:
        return now < self.hot_until

    def washout_lit(self, now: float) -> bool:
        return now < self.washout_until


def audio_rms(pcm: np.ndarray, gain: float = 1.0) -> float:
    """RMS of *pcm* (float samples, any channel layout) times *gain*."""
    if pcm.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(pcm, dtype=np.float64)))) * gain


def audio_level(rms: float) -> float:
    """Meter fill for an RMS of *rms* on a dB scale; 0 dBFS and past fill it."""
    if rms <= 0.0:
        return 0.0
    db = 20.0 * math.log10(rms)
    return max(0.0, min(1.0, 1.0 - db / AUDIO_FLOOR_DB))


def light_level(mean_luma: float, opacity: float) -> float:
    """Meter fill for a layer of *mean_luma* compositing at *opacity*."""
    return max(0.0, min(1.0, mean_luma * opacity))


def opacity_cut(gain: float) -> float:
    """The share of opacity a limiter *gain* (0 to 1) takes off, 0 to 1."""
    return max(0.0, min(1.0, 1.0 - gain))


def hot_fraction(grid: np.ndarray) -> float:
    """The share of *grid*'s samples near white."""
    if grid.size == 0:
        return 0.0
    return float(np.mean(grid >= HOT_LUMA))


def peak_hold(
    peak: float, held_at: float, level: float, now: float, dt_sec: float
) -> tuple[float, float]:
    """The next peak tick and when it rose: up to *level* at once, held for
    ``PEAK_HOLD_SEC``, then falling towards *level* like a meter."""
    if level >= peak:
        return level, now
    if now - held_at < PEAK_HOLD_SEC:
        return peak, held_at
    return meter_fall(peak, level, dt_sec), held_at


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
        self._output: OutputReading | None = None
        self._light_last_now: float | None = None
        # Each layer's mean luma, and the frame's light, in the newest grids.
        self._layer_luma: dict[str, float] = {}
        self._output_light: float | None = None
        # The highest light each meter has read, held until the user resets
        # it. Kept apart from the readings, so leaving the Mixer keeps them.
        self._light_max: dict[str, float] = {}
        self._output_light_max = 0.0

    @property
    def measuring(self) -> bool:
        """Whether the Mixer page is showing, so the meters are live."""
        return self._last_now is not None

    def reading(self, slot: str) -> MeterReading | None:
        """*slot*'s meters, or None while they are not being measured."""
        return self._readings.get(slot)

    def output(self) -> OutputReading | None:
        """The Output card's readings, or None while they are not being measured."""
        return self._output

    def light_max(self, slot: str) -> float:
        """The highest light *slot*'s meter has read since its last reset."""
        return self._light_max.get(slot, 0.0)

    def output_light_max(self) -> float:
        """The highest light the Output meter has read since its last reset."""
        return self._output_light_max

    def reset_light_max(self, slot: str) -> None:
        """Clear *slot*'s max hold."""
        self._light_max.pop(slot, None)

    def reset_output_light_max(self) -> None:
        """Clear the Output meter's max hold."""
        self._output_light_max = 0.0

    def reset_all_light_max(self) -> None:
        """Clear every light meter's max hold, the Output's too."""
        self._light_max.clear()
        self._output_light_max = 0.0

    def stop(self, post_process: GlPostProcess) -> None:
        """Stop measuring: forget the readings and any grid still in flight."""
        if not self._readings and self._last_now is None and self._output is None:
            return
        post_process.drop_meter_grids()
        self._readings.clear()
        self._last_now = None
        self._output = None
        self._light_last_now = None
        self._layer_luma.clear()
        self._output_light = None

    def measure_light(
        self,
        session: TuningSession,
        layers_by_slot: dict[str, StemLayer],
        post_process: GlPostProcess,
        texture_id: int,
        width: int,
        height: int,
        *,
        now: float,
    ) -> None:
        """Sample every shown layer and the finished frame (*texture_id*).

        Call after ``update``, whose split shares it reads.
        """
        if not self.measuring:
            return
        output = self._output if self._output is not None else OutputReading()
        self._output = output
        dt = 0.0 if self._light_last_now is None else now - self._light_last_now
        self._light_last_now = now
        sources = [
            MeterGridSource(
                OUTPUT_GRID_KEY,
                texture_id,
                width,
                height,
                OUTPUT_GRID_WIDTH,
                OUTPUT_GRID_HEIGHT,
            )
        ]
        shares = dict(output.shares or ())
        weights: dict[str, float] = {}
        for slot in session.layer_z_order:
            layer = layers_by_slot.get(slot)
            if layer is None:
                continue
            fbo = layer.fbo
            if not fbo.enabled or fbo.opacity <= 0.0:
                # Hidden: nothing to sample, and grids already in flight show
                # an image the frame no longer has.
                self._layer_luma.pop(slot, None)
                self._show_light(slot, 0.0, now, dt)
                continue
            if session.layer_in_split(slot):
                weights[slot] = 1.0 if shares.get(slot, 0.0) > 0.0 else 0.0
            else:
                weights[slot] = fbo.opacity
            sources.append(
                MeterGridSource(
                    slot,
                    fbo.texture_id,
                    fbo.width,
                    fbo.height,
                    LIGHT_GRID_WIDTH,
                    LIGHT_GRID_HEIGHT,
                )
            )
        grids = post_process.queue_meter_grids(sources) or {}
        for slot, weight in weights.items():
            if slot in grids:
                self._layer_luma[slot] = float(np.mean(grids[slot][..., 0]))
            if slot in self._layer_luma:
                self._show_light(
                    slot, light_level(self._layer_luma[slot], weight), now, dt
                )
        if OUTPUT_GRID_KEY in grids:
            self._read_output_tone(output, grids[OUTPUT_GRID_KEY], now)
        if self._output_light is not None:
            output.light = meter_fall(output.light, self._output_light, dt)
            output.light_peak, output.light_peak_at = peak_hold(
                output.light_peak, output.light_peak_at, self._output_light, now, dt
            )

    def _read_output_tone(
        self, output: OutputReading, tone: np.ndarray, now: float
    ) -> None:
        """Take the Output card's light, figures, and lamps from a new grid."""
        grid = tone[..., 0]
        light = max(0.0, min(1.0, float(np.mean(grid))))
        self._output_light = light
        self._output_light_max = max(self._output_light_max, light)
        light_figure = output.light_block.add(now, light)
        if light_figure is not None:
            output.light_figure = light_figure
        output.hot_fraction = hot_fraction(grid)
        if output.hot_fraction > HOT_FRACTION:
            output.hot_until = now + HOT_LAMP_HOLD_SEC
        block = output.washout_block.add(now, washout_fraction(tone))
        if block is not None:
            output.washout_fraction = block
            if block > output.washout_threshold:
                output.washout_until = now + HOT_LAMP_HOLD_SEC

    def _update_output_state(
        self,
        session: TuningSession,
        limiter: LimiterReading | None,
        shares: tuple[float, ...] | None,
        now: float,
    ) -> None:
        output = self._output if self._output is not None else OutputReading()
        self._output = output
        output.washout_threshold = session.layout.limiter.threshold
        if limiter is None:
            output.drive = None
            output.cut = None
            output.cut_figure = 0.0
            output.cut_block = BlockMean(FIGURE_WINDOW_SEC)
        else:
            output.drive = max(0.0, min(1.0, limiter.envelope))
            output.threshold = limiter.threshold
            output.cut = opacity_cut(limiter.bus_gain)
            figure = output.cut_block.add(now, output.cut)
            if figure is not None:
                output.cut_figure = figure
        if not session.layout.split or shares is None:
            output.shares = None
            return
        output.shares = tuple(
            (slot, shares[index] if index < len(shares) else 0.0)
            for index, slot in enumerate(session.layer_z_order)
            if session.layer_in_split(slot)
        )

    def update(
        self,
        session: TuningSession,
        layers_by_slot: dict[str, StemLayer],
        pcm_bank: StemPcmBank,
        t_sec: float,
        *,
        paused: bool,
        now: float,
        limiter: LimiterReading | None = None,
        shares: tuple[float, ...] | None = None,
    ) -> None:
        """Read every layer's audio and limiter for this frame.

        *now* is a wall clock in seconds.

        *limiter* is the limiter's state while it is live, and *shares* each
        layer's share of the frame (layer order) under split.
        """
        dt = 0.0 if self._last_now is None else now - self._last_now
        self._last_now = now
        for slot in tuple(self._readings):
            if slot not in layers_by_slot:
                del self._readings[slot]
                self._layer_luma.pop(slot, None)
                self._light_max.pop(slot, None)
        n_audio = max(1, int(round(AUDIO_WINDOW_SEC * pcm_bank.sample_rate_hz)))
        self._update_output_state(session, limiter, shares, now)
        for slot in session.layer_z_order:
            layer = layers_by_slot.get(slot)
            if layer is None:
                continue
            reading = self._readings.setdefault(slot, MeterReading())
            if paused:
                audio = 0.0
            else:
                runtime = session.layers[slot]
                start = max(0.0, t_sec - AUDIO_WINDOW_SEC)
                rms = audio_rms(
                    pcm_bank.layer_feed(
                        runtime.stem, runtime.mix_blend_pct, start, n_audio
                    ),
                    runtime.audio_gain,
                )
                audio = audio_level(rms)
                if rms > 1.0:
                    reading.audio_over_until = now + AUDIO_OVER_HOLD_SEC
            reading.audio = meter_fall(reading.audio, audio, dt)
            cut = reading.limiter_block.add(now, opacity_cut(float(layer.limiter_gain)))
            if cut is not None:
                reading.limiter_cut = cut

    def _show_light(self, slot: str, light: float, now: float, dt: float) -> None:
        reading = self._readings.setdefault(slot, MeterReading())
        if light > self._light_max.get(slot, 0.0):
            self._light_max[slot] = light
        reading.light = meter_fall(reading.light, light, dt)
        reading.light_peak, reading.light_peak_at = peak_hold(
            reading.light_peak, reading.light_peak_at, light, now, dt
        )


@dataclass(frozen=True)
class LimiterReading:
    """What the Output card shows of the limiter while it is live."""

    envelope: float
    bus_gain: float
    threshold: float
