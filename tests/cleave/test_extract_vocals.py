"""Tests for vocal pitch extraction and its loudness gate."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import soundfile

from cleave.extract import extract_vocals, gate_quiet_pitch


def test_gate_keeps_loud_frames_and_drops_quiet_ones() -> None:
    pitch = np.array([220.0, 230.0, 240.0, 250.0])
    rms = np.array([0.5, 0.5, 0.01, 0.5])
    gated = gate_quiet_pitch(pitch, rms)
    assert gated[0] == 220.0
    assert np.isnan(gated[2])
    assert gated[3] == 250.0


def test_gate_keeps_unvoiced_frames_unvoiced() -> None:
    gated = gate_quiet_pitch(np.array([np.nan, 220.0]), np.array([0.5, 0.5]))
    assert np.isnan(gated[0])
    assert gated[1] == 220.0


def test_gate_drops_every_frame_of_a_silent_stem() -> None:
    gated = gate_quiet_pitch(np.full(4, 220.0), np.full(4, 1e-6))
    assert np.isnan(gated).all()


def test_gate_drops_frames_past_the_envelope() -> None:
    gated = gate_quiet_pitch(np.full(3, 220.0), np.full(2, 0.5))
    assert gated[1] == 220.0
    assert np.isnan(gated[2])


def test_extract_vocals_tracks_a_sung_note_and_not_the_quiet_tail(
    tmp_path: Path,
) -> None:
    sr = 22050
    t = np.arange(sr) / sr
    tone = 0.5 * np.sin(2 * np.pi * 220.0 * t)
    rng = np.random.default_rng(0)
    hiss = 0.002 * rng.standard_normal(sr)
    path = tmp_path / "vocals.wav"
    soundfile.write(path, np.concatenate([tone, hiss]).astype(np.float32), sr)

    pitch, times = extract_vocals(path)["pitch_hz"]

    sung = pitch[(times > 0.1) & (times < 0.9)]
    tail = pitch[(times > 1.1) & (times < 1.9)]
    assert np.nanmedian(sung) == pytest.approx(220.0, rel=0.02)
    assert np.isnan(tail).all()

