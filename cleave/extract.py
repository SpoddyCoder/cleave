"""Per-stem feature extraction at native analysis rates."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TypedDict

import librosa
import numpy as np

HOP_LENGTH = 512
BASS_RMS_HOP_MS = 0.02
BASS_SPLIT_HZ = 120.0
N_FFT = 2048
# Vocal pitch counts only where the vocal stem is within this many dB of its
# loud passages (95th percentile RMS). Quieter frames are breaths, bleed, or
# silence, where yin still guesses a pitch.
VOCAL_GATE_DB = -30.0
VOCAL_GATE_PERCENTILE = 95.0
# A stem whose loud passages are below this RMS (about -80 dBFS) has no vocal.
VOCAL_SILENT_RMS = 1e-4


class BassSignals(TypedDict):
    rms: tuple[np.ndarray, np.ndarray]
    sub_bass: tuple[np.ndarray, np.ndarray]
    mid_bass: tuple[np.ndarray, np.ndarray]


class VocalSignals(TypedDict):
    rms: tuple[np.ndarray, np.ndarray]
    pitch_hz: tuple[np.ndarray, np.ndarray]


class OtherSignals(TypedDict):
    spectral_centroid: tuple[np.ndarray, np.ndarray]
    rms: tuple[np.ndarray, np.ndarray]


def _load(path: Path | str) -> tuple[np.ndarray, float]:
    y, sr = librosa.load(path, sr=None, mono=True)
    return y, float(sr)


def _frame_times(n_frames: int, sr: float, hop_length: int) -> np.ndarray:
    return librosa.frames_to_time(np.arange(n_frames), sr=sr, hop_length=hop_length)


def _rms_envelope(y: np.ndarray, sr: float, hop_length: int) -> tuple[np.ndarray, np.ndarray]:
    values = librosa.feature.rms(y=y, hop_length=hop_length)[0]
    times = _frame_times(len(values), sr, hop_length)
    return values, times


def _stft_band_filter(
    y: np.ndarray,
    sr: float,
    *,
    low_hz: float | None = None,
    high_hz: float | None = None,
) -> np.ndarray:
    stft = librosa.stft(y, n_fft=N_FFT, hop_length=HOP_LENGTH)
    freqs = librosa.fft_frequencies(sr=sr, n_fft=N_FFT)
    mask = np.ones(len(freqs), dtype=np.float64)
    if low_hz is not None:
        mask[freqs < low_hz] = 0.0
    if high_hz is not None:
        mask[freqs > high_hz] = 0.0
    filtered = librosa.istft(stft * mask[:, np.newaxis], hop_length=HOP_LENGTH, length=len(y))
    return filtered


def extract_drums_onset(path: Path | str) -> tuple[np.ndarray, np.ndarray]:
    """Onset strength envelope from the drum stem."""
    y, sr = _load(path)
    values = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP_LENGTH)
    times = _frame_times(len(values), sr, HOP_LENGTH)
    return values, times


def extract_beats_downbeats(
    path: Path | str,
    *,
    on_progress: Callable[[str, float | None], None] | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Beat and downbeat times in seconds from a wav path.

    Loads *path* with librosa/soundfile, then runs Beat This! (`Audio2Beats`).
    Does not pass a file path into Beat This (that path uses TorchCodec I/O).
    """
    import torch
    from beat_this.inference import Audio2Beats

    from cleave.model_weights import beat_this_weight_spec, ensure_weight_files
    from cleave.paths import model_cache_dir

    torch.hub.set_dir(str(model_cache_dir()))
    ensure_weight_files(beat_this_weight_spec(), on_progress=on_progress)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    signal, sr = _load(path)
    try:
        audio2beats = Audio2Beats(checkpoint_path="final0", device=device, dbn=False)
        beats, downbeats = audio2beats(signal, sr)
    except Exception as exc:
        text = f"{type(exc).__name__}: {exc}".lower()
        if "torchcodec" in text or "libtorchcodec" in text:
            raise RuntimeError(
                "Could not finish beat detection: audio I/O tried to load "
                "TorchCodec, which this Windows build does not ship."
            ) from exc
        raise RuntimeError(f"beat detection failed for {path}: {exc}") from exc
    return (
        np.asarray(beats, dtype=np.float64),
        np.asarray(downbeats, dtype=np.float64),
    )


def extract_mix_onset(path: Path | str) -> tuple[np.ndarray, np.ndarray]:
    """Onset strength envelope from the mixed source track."""
    return extract_drums_onset(path)


def extract_mix_rms(path: Path | str) -> tuple[np.ndarray, np.ndarray]:
    """RMS envelope from the mixed source track."""
    y, sr = _load(path)
    hop = max(1, int(sr * BASS_RMS_HOP_MS))
    return _rms_envelope(y, sr, hop)


def extract_bass(path: Path | str) -> BassSignals:
    """RMS envelopes for full bass, sub-bass (<=120 Hz), and mid-bass (>120 Hz)."""
    y, sr = _load(path)
    hop = max(1, int(sr * BASS_RMS_HOP_MS))

    rms = _rms_envelope(y, sr, hop)
    sub_y = _stft_band_filter(y, sr, high_hz=BASS_SPLIT_HZ)
    mid_y = _stft_band_filter(y, sr, low_hz=BASS_SPLIT_HZ)
    sub_bass = _rms_envelope(sub_y, sr, hop)
    mid_bass = _rms_envelope(mid_y, sr, hop)

    return {
        "rms": rms,
        "sub_bass": sub_bass,
        "mid_bass": mid_bass,
    }


def gate_quiet_pitch(pitch: np.ndarray, rms: np.ndarray) -> np.ndarray:
    """*pitch* with frames well below the stem's loud passages set to NaN.

    *rms* is the stem's RMS envelope on the same frames as *pitch*.
    """
    gated = pitch.astype(np.float64, copy=True)
    n = min(len(gated), len(rms))
    if n == 0:
        return gated
    gated[n:] = np.nan
    loud = float(np.percentile(rms[:n], VOCAL_GATE_PERCENTILE))
    if loud < VOCAL_SILENT_RMS:
        gated[:] = np.nan
        return gated
    floor = loud * 10.0 ** (VOCAL_GATE_DB / 20.0)
    gated[:n][rms[:n] < floor] = np.nan
    return gated


def extract_vocals(path: Path | str) -> VocalSignals:
    """RMS envelope and pitch (Hz); unvoiced and quiet frames are NaN."""
    y, sr = _load(path)
    rms = _rms_envelope(y, sr, HOP_LENGTH)

    fmin = librosa.note_to_hz("C2")
    fmax = librosa.note_to_hz("C7")

    f0 = librosa.yin(y, fmin=fmin, fmax=fmax, sr=sr, hop_length=HOP_LENGTH)
    pitch = f0.astype(np.float64)
    pitch[(pitch <= 0) | (pitch < fmin) | (pitch > fmax)] = np.nan
    pitch = gate_quiet_pitch(pitch, rms[0])

    times = _frame_times(len(pitch), sr, HOP_LENGTH)
    return {
        "rms": rms,
        "pitch_hz": (pitch, times),
    }


def extract_other(path: Path | str) -> OtherSignals:
    """Spectral centroid and RMS envelope over time."""
    y, sr = _load(path)
    centroid = librosa.feature.spectral_centroid(
        y=y, sr=sr, hop_length=HOP_LENGTH, n_fft=N_FFT
    )[0]
    centroid_times = _frame_times(len(centroid), sr, HOP_LENGTH)
    return {
        "spectral_centroid": (centroid, centroid_times),
        "rms": _rms_envelope(y, sr, HOP_LENGTH),
    }
