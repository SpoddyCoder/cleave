"""Preloaded per-stem PCM at 44.1 kHz for libprojectM audio feed."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from cleave.stems import StemSource, stem_paths
from cleave.pcm_io import SAMPLE_RATE_HZ, load_wav_pcm_44k
from cleave.project import mix_path


# Peak below which a stem counts as silent (about -80 dBFS).
SILENT_STEM_PEAK = 1e-4


@dataclass
class StemPcmBank:
    project_dir: Path
    duration_sec: float
    _pcm: dict[str, np.ndarray] = field(repr=False)
    _channels: dict[str, int] = field(repr=False)
    sample_rate_hz: int = SAMPLE_RATE_HZ

    @property
    def sources(self) -> tuple[StemSource, ...]:
        """Loaded sources: the project's stems, then ``full_mix``."""
        return tuple(self._pcm)  # type: ignore[arg-type]

    def pcm(self, stem: StemSource) -> np.ndarray:
        """Preloaded float32 PCM for *stem* (mono 1D or interleaved stereo)."""
        return self._pcm[stem]

    def channels(self, stem: StemSource) -> int:
        """Channel count for *stem* (1 mono, 2 interleaved stereo)."""
        return self._channels[stem]

    def silent_stems(self) -> frozenset[StemSource]:
        """Sources whose peak never reaches ``SILENT_STEM_PEAK``.

        Reads the highest and lowest sample in place: ``np.abs`` would copy
        the whole song's PCM for each source.
        """
        return frozenset(
            stem
            for stem, pcm in self._pcm.items()
            if pcm.size == 0
            or max(float(pcm.max()), -float(pcm.min())) < SILENT_STEM_PEAK
        )

    def slice_pcm(self, stem: StemSource, t_sec: float, n_samples: int) -> np.ndarray:
        """Return per-channel *n_samples* of float32 PCM from *t_sec*, zero-padded past end."""
        pcm = self._pcm[stem]
        ch = self._channels[stem]
        if n_samples <= 0:
            return np.array([], dtype=np.float32)

        t_sec = max(t_sec, 0.0)
        start_frame = int(t_sec * self.sample_rate_hz)
        n_out = n_samples * ch
        out = np.zeros(n_out, dtype=np.float32)
        start = start_frame * ch
        if start >= len(pcm):
            return out

        take = min(n_out, len(pcm) - start)
        out[:take] = pcm[start : start + take]
        return out

    def layer_feed(
        self, stem: StemSource, mix_blend_pct: int, t_sec: float, n_samples: int
    ) -> np.ndarray:
        """What a layer on *stem* feeds projectM: its stem plus a share of the mix.

        Adds *mix_blend_pct* percent of the full mix to the stem, in the stem's
        channel count (a stereo mix averages to mono for a mono stem). Linear,
        like audio gain: nothing clamps the sum. A ``full_mix`` layer, or a
        blend of 0, gets the stem slice as it is.
        """
        pcm = self.slice_pcm(stem, t_sec, n_samples)
        if mix_blend_pct <= 0 or stem == "full_mix" or "full_mix" not in self._pcm:
            return pcm
        mix = self.slice_pcm("full_mix", t_sec, n_samples)
        stem_ch = self._channels[stem]
        mix_ch = self._channels["full_mix"]
        if mix_ch == 2 and stem_ch == 1:
            mix = mix.reshape(-1, 2).mean(axis=1, dtype=np.float32)
        elif mix_ch == 1 and stem_ch == 2:
            mix = np.repeat(mix, 2)
        out = pcm + np.float32(mix_blend_pct / 100.0) * mix
        return np.ascontiguousarray(out, dtype=np.float32)


# Nominal projectM frame rate for the live preview.
LIVE_PROJECTM_FPS = 60


def load_stem_pcm(project_dir: Path) -> StemPcmBank:
    """Load the project's stems and its mix from *project_dir* into memory."""
    project_dir = project_dir.resolve()
    paths = stem_paths(project_dir)
    missing = [name for name, path in paths.items() if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            f"missing stem wav(s) in {project_dir}: {', '.join(missing)}"
        )

    mix = mix_path(project_dir)
    if not mix.is_file():
        raise FileNotFoundError(f"missing mix wav in {project_dir}: {mix.name}")

    pcm: dict[str, np.ndarray] = {}
    channels: dict[str, int] = {}
    for name in paths:
        pcm[name], channels[name] = load_wav_pcm_44k(paths[name])
    pcm["full_mix"], channels["full_mix"] = load_wav_pcm_44k(mix)

    duration_sec = max(len(pcm[s]) // channels[s] for s in pcm) / SAMPLE_RATE_HZ
    return StemPcmBank(
        project_dir=project_dir,
        duration_sec=duration_sec,
        _pcm=pcm,
        _channels=channels,
    )
