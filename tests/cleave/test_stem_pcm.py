"""Tests for cleave.stem_pcm."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import soundfile as sf

from cleave.stems import FOUR_STEM_NAMES, stems_dir
from cleave.pcm_io import SAMPLE_RATE_HZ
from cleave.project import write_manifest
from cleave.stem_pcm import (
    StemPcmBank,
    fold_pcm_to_max_samples,
    load_stem_pcm,
    samples_per_frame,
)


def _make_bank(*, duration_samples: int = 4410) -> StemPcmBank:
    pcm = {
        stem: np.arange(duration_samples, dtype=np.float32) + float(i)
        for i, stem in enumerate(FOUR_STEM_NAMES)
    }
    channels = {stem: 1 for stem in FOUR_STEM_NAMES}
    return StemPcmBank(
        project_dir=Path("/tmp/test-project"),
        duration_sec=duration_samples / SAMPLE_RATE_HZ,
        _pcm=pcm,
        _channels=channels,
    )


def _bank_with_mix(*, stem_channels: int, mix_channels: int) -> StemPcmBank:
    n = 8
    return StemPcmBank(
        project_dir=Path("/tmp/test-project"),
        duration_sec=n / SAMPLE_RATE_HZ,
        _pcm={
            "vocals": np.full(n * stem_channels, 0.5, dtype=np.float32),
            "full_mix": np.tile(np.array([0.2, 0.6], dtype=np.float32), n)[: n * mix_channels]
            if mix_channels == 2
            else np.full(n, 0.4, dtype=np.float32),
        },
        _channels={"vocals": stem_channels, "full_mix": mix_channels},
    )


def test_layer_feed_at_zero_blend_is_the_stem_slice() -> None:
    bank = _bank_with_mix(stem_channels=1, mix_channels=2)
    np.testing.assert_array_equal(
        bank.layer_feed("vocals", 0, 0.0, 4), bank.slice_pcm("vocals", 0.0, 4)
    )


def test_layer_feed_adds_the_mix_averaged_to_a_mono_stem() -> None:
    bank = _bank_with_mix(stem_channels=1, mix_channels=2)
    out = bank.layer_feed("vocals", 50, 0.0, 4)
    # Stereo mix (0.2, 0.6) averages to 0.4; half of it on top of 0.5.
    np.testing.assert_allclose(out, np.full(4, 0.7, dtype=np.float32))
    assert out.dtype == np.float32


def test_layer_feed_keeps_a_stereo_stem_stereo_and_does_not_clamp() -> None:
    bank = _bank_with_mix(stem_channels=2, mix_channels=2)
    out = bank.layer_feed("vocals", 100, 0.0, 2)
    np.testing.assert_allclose(out, np.array([0.7, 1.1, 0.7, 1.1], dtype=np.float32))


def test_layer_feed_upmixes_a_mono_mix_for_a_stereo_stem() -> None:
    bank = _bank_with_mix(stem_channels=2, mix_channels=1)
    out = bank.layer_feed("vocals", 100, 0.0, 2)
    np.testing.assert_allclose(out, np.full(4, 0.9, dtype=np.float32))


def test_layer_feed_ignores_blend_on_a_full_mix_layer() -> None:
    bank = _bank_with_mix(stem_channels=1, mix_channels=2)
    np.testing.assert_array_equal(
        bank.layer_feed("full_mix", 100, 0.0, 4), bank.slice_pcm("full_mix", 0.0, 4)
    )


def test_slice_pcm_mid_buffer() -> None:
    bank = _make_bank(duration_samples=10000)
    t_sec = 0.1
    out = bank.slice_pcm("drums", t_sec=t_sec, n_samples=10)
    start = int(t_sec * SAMPLE_RATE_HZ)
    expected = bank._pcm["drums"][start : start + 10]
    np.testing.assert_array_equal(out, expected)


def test_slice_pcm_past_end_zero_pads() -> None:
    bank = _make_bank(duration_samples=1000)
    start = int(0.02 * SAMPLE_RATE_HZ)
    n_samples = 500
    out = bank.slice_pcm("bass", t_sec=0.02, n_samples=n_samples)
    take = min(n_samples, 1000 - start)
    assert out.shape == (n_samples,)
    assert out.dtype == np.float32
    np.testing.assert_array_equal(out[:take], bank._pcm["bass"][start : start + take])
    assert np.all(out[take:] == 0.0)


def test_slice_pcm_past_end_when_start_beyond_buffer() -> None:
    bank = _make_bank(duration_samples=50)
    out = bank.slice_pcm("vocals", t_sec=1.0, n_samples=16)
    assert out.shape == (16,)
    assert np.all(out == 0.0)


@pytest.mark.parametrize("n_samples", [0, -1, -10])
def test_slice_pcm_non_positive_n_samples(n_samples: int) -> None:
    bank = _make_bank()
    out = bank.slice_pcm("other", t_sec=0.0, n_samples=n_samples)
    assert out.size == 0
    assert out.dtype == np.float32


def test_samples_per_frame_matches_sample_rate_over_fps() -> None:
    assert samples_per_frame(fps=30) == SAMPLE_RATE_HZ // 30
    assert samples_per_frame(fps=60) == SAMPLE_RATE_HZ // 60


def test_samples_per_frame_ignores_libprojectm_max_chunk() -> None:
    mock_lib = MagicMock()
    mock_lib.projectm_pcm_get_max_samples.return_value = 480
    with patch("cleave.projectm._get_lib", return_value=mock_lib):
        assert samples_per_frame(fps=30) == SAMPLE_RATE_HZ // 30


def _write_wav(path: Path, data: np.ndarray) -> None:
    sf.write(path, data, SAMPLE_RATE_HZ, subtype="FLOAT")


def _write_pcm_project(project: Path) -> None:
    stem_root = stems_dir(project)
    stem_root.mkdir(parents=True, exist_ok=True)
    for i, name in enumerate(FOUR_STEM_NAMES):
        _write_wav(
            stem_root / f"{name}.wav",
            np.full(100, float(i + 1), dtype=np.float32),
        )
    mix_path = project / "mix.wav"
    _write_wav(mix_path, np.full(100, 9.0, dtype=np.float32))
    write_manifest(
        project,
        slug="test-project",
        mix_filename="mix.wav",
        original_path=mix_path,
        demucs_model="htdemucs",
    )


def test_load_stem_pcm_includes_full_mix(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    _write_pcm_project(project)

    bank = load_stem_pcm(project)

    assert "full_mix" in bank._pcm
    out = bank.slice_pcm("full_mix", t_sec=0.0, n_samples=5)
    np.testing.assert_array_equal(out, np.full(5, 9.0, dtype=np.float32))


def test_load_stem_pcm_missing_mix_raises(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    stem_root = stems_dir(project)
    stem_root.mkdir(parents=True, exist_ok=True)
    for name in FOUR_STEM_NAMES:
        _write_wav(stem_root / f"{name}.wav", np.zeros(10, dtype=np.float32))
    write_manifest(
        project,
        slug="test-project",
        mix_filename="missing.wav",
        original_path=project / "missing.wav",
        demucs_model="htdemucs",
    )

    with pytest.raises(FileNotFoundError, match="missing mix wav"):
        load_stem_pcm(project)


def test_slice_pcm_stereo_interleaved() -> None:
    stereo_pcm = np.array([1.0, 10.0, 2.0, 20.0, 3.0, 30.0], dtype=np.float32)
    bank = StemPcmBank(
        project_dir=Path("/tmp/test-project"),
        duration_sec=3 / SAMPLE_RATE_HZ,
        _pcm={"drums": stereo_pcm},
        _channels={"drums": 2},
    )
    out = bank.slice_pcm("drums", t_sec=1.0 / SAMPLE_RATE_HZ, n_samples=2)
    np.testing.assert_array_equal(out, np.array([2.0, 20.0, 3.0, 30.0], dtype=np.float32))


def test_load_stem_pcm_stereo_preserves_channels(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    stem_root = stems_dir(project)
    stem_root.mkdir(parents=True, exist_ok=True)
    stereo = np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32)
    for name in FOUR_STEM_NAMES:
        sf.write(stem_root / f"{name}.wav", stereo, SAMPLE_RATE_HZ, subtype="FLOAT")
    mix_path = project / "mix.wav"
    sf.write(mix_path, np.full(100, 9.0, dtype=np.float32), SAMPLE_RATE_HZ, subtype="FLOAT")
    write_manifest(
        project,
        slug="test-project",
        mix_filename="mix.wav",
        original_path=mix_path,
        demucs_model="htdemucs",
    )

    bank = load_stem_pcm(project)

    assert bank.channels("drums") == 2
    np.testing.assert_array_equal(
        bank.pcm("drums"),
        np.array([1.0, 2.0, 3.0, 4.0], dtype=np.float32),
    )


def test_fold_pcm_to_max_samples_identity_when_short() -> None:
    pcm = np.linspace(0.0, 1.0, 100, dtype=np.float32)
    out = fold_pcm_to_max_samples(pcm, channels=1, max_samples=480)
    np.testing.assert_array_equal(out, pcm)


def test_fold_pcm_to_max_samples_mono_30fps_length() -> None:
    n_pcm = samples_per_frame(fps=30)
    assert n_pcm == 1470
    pcm = np.zeros(n_pcm, dtype=np.float32)
    out = fold_pcm_to_max_samples(pcm, channels=1, max_samples=480)
    assert out.shape == (480,)
    assert out.dtype == np.float32


def test_fold_pcm_to_max_samples_stereo_interleaved_length() -> None:
    n_pcm = samples_per_frame(fps=30)
    pcm = np.zeros(n_pcm * 2, dtype=np.float32)
    out = fold_pcm_to_max_samples(pcm, channels=2, max_samples=480)
    assert out.shape == (480 * 2,)
    assert out.dtype == np.float32


def test_fold_pcm_to_max_samples_preserves_early_spike() -> None:
    n_pcm = samples_per_frame(fps=30)
    pcm = np.zeros(n_pcm, dtype=np.float32)
    spike_idx = n_pcm // 6
    pcm[spike_idx] = 1.0
    out = fold_pcm_to_max_samples(pcm, channels=1, max_samples=480)
    assert np.max(np.abs(out)) == 1.0
    assert np.any(out == 1.0)


def test_fold_pcm_to_max_samples_stereo_early_spike_per_channel() -> None:
    n_pcm = samples_per_frame(fps=30)
    pcm = np.zeros(n_pcm * 2, dtype=np.float32)
    pcm[0] = 0.9
    pcm[1] = -0.8
    out = fold_pcm_to_max_samples(pcm, channels=2, max_samples=480)
    assert out[0] == 0.9
    assert out[1] == -0.8


def test_fold_pcm_to_max_samples_noop_when_max_non_positive() -> None:
    pcm = np.arange(1000, dtype=np.float32)
    out = fold_pcm_to_max_samples(pcm, channels=1, max_samples=0)
    np.testing.assert_array_equal(out, pcm)


def test_fold_pcm_captures_early_spike_lost_by_tail_only_feed() -> None:
    """At 30 fps only the last 480 samples reach projectM without folding."""
    n_pcm = samples_per_frame(fps=30)
    max_pcm = 480
    pcm = np.zeros(n_pcm, dtype=np.float32)
    spike_idx = n_pcm // 6
    pcm[spike_idx] = 1.0

    tail_only = pcm[-max_pcm:]
    assert np.max(np.abs(tail_only)) == 0.0

    folded = fold_pcm_to_max_samples(pcm, channels=1, max_samples=max_pcm)
    assert np.max(np.abs(folded)) == 1.0
