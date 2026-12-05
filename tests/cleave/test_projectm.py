"""Tests for cleave.projectm PCM feeding."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import numpy as np

from cleave.projectm import PROJECTM_MONO, PROJECTM_STEREO, ProjectM


def _mock_lib(*, max_samples: int = 480) -> MagicMock:
    lib = MagicMock()
    lib.projectm_pcm_get_max_samples.return_value = max_samples
    return lib


def test_feed_pcm_chunks_above_max_samples() -> None:
    lib = _mock_lib(max_samples=480)
    pm = ProjectM.__new__(ProjectM)
    pm._handle = MagicMock()
    pm._audio_gain = 1.0
    pm._pcm_channels = 1
    samples = np.ones(1470, dtype=np.float32)

    with patch("cleave.projectm._get_lib", return_value=lib):
        pm.feed_pcm(samples)

    assert lib.projectm_pcm_add_float.call_count == 4
    counts = [call.args[2].value for call in lib.projectm_pcm_add_float.call_args_list]
    assert counts == [480, 480, 480, 30]
    for call in lib.projectm_pcm_add_float.call_args_list:
        assert call.args[3].value == PROJECTM_MONO


def test_feed_pcm_stereo_chunks_on_even_boundaries() -> None:
    lib = _mock_lib(max_samples=480)
    pm = ProjectM.__new__(ProjectM)
    pm._handle = MagicMock()
    pm._audio_gain = 1.0
    pm._pcm_channels = 1
    samples = np.ones(1470, dtype=np.float32)

    with patch("cleave.projectm._get_lib", return_value=lib):
        pm.feed_pcm(samples, channels=2)

    assert lib.projectm_pcm_add_float.call_count == 4
    counts = [call.args[2].value for call in lib.projectm_pcm_add_float.call_args_list]
    assert counts == [240, 240, 240, 15]
    for call in lib.projectm_pcm_add_float.call_args_list:
        assert call.args[3].value == PROJECTM_STEREO


def test_feed_pcm_skips_empty() -> None:
    lib = _mock_lib()
    pm = ProjectM.__new__(ProjectM)
    pm._handle = MagicMock()
    pm._audio_gain = 1.0
    pm._pcm_channels = 1

    with patch("cleave.projectm._get_lib", return_value=lib):
        pm.feed_pcm(np.array([], dtype=np.float32))

    lib.projectm_pcm_add_float.assert_not_called()


def test_feed_pcm_scales_by_audio_gain() -> None:
    lib = _mock_lib(max_samples=480)
    pm = ProjectM.__new__(ProjectM)
    pm._handle = MagicMock()
    pm._audio_gain = 2.0
    pm._pcm_channels = 1
    samples = np.full(4, 0.5, dtype=np.float32)

    with patch("cleave.projectm._get_lib", return_value=lib):
        pm.feed_pcm(samples)

    sent = lib.projectm_pcm_add_float.call_args.args[1]
    expected = np.full(4, 1.0, dtype=np.float32)
    np.testing.assert_array_almost_equal(
        np.ctypeslib.as_array(sent, shape=(4,)),
        expected,
    )


def test_flush_pcm_uses_last_channel_layout() -> None:
    lib = _mock_lib(max_samples=480)
    pm = ProjectM.__new__(ProjectM)
    pm._handle = MagicMock()
    pm._audio_gain = 1.0
    pm._pcm_channels = 2

    with patch("cleave.projectm._get_lib", return_value=lib):
        pm.flush_pcm()

    call = lib.projectm_pcm_add_float.call_args
    assert call.args[2].value == 240
    assert call.args[3].value == PROJECTM_STEREO


def test_set_audio_gain_clamps_and_stores() -> None:
    pm = ProjectM.__new__(ProjectM)
    pm._audio_gain = 1.0

    pm.set_audio_gain(3.0)
    assert pm.get_audio_gain() == 3.0
    pm.set_audio_gain(6.0)
    assert pm.get_audio_gain() == 5.0