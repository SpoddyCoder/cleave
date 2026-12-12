"""The test clip every check plays: 30 s of real music, the same on every machine."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np

from cleave.paths import resource_dir

CLIP_NAME = "preset-screening-audio.flac"


def clip_path() -> Path:
    return resource_dir() / "assets" / "preset-screening" / CLIP_NAME


@lru_cache(maxsize=1)
def _clip() -> tuple[np.ndarray, int]:
    import soundfile as sf

    data, rate = sf.read(str(clip_path()), dtype="float32", always_2d=True)
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    return np.ascontiguousarray(data[:, :2]), int(rate)


def frame_pcm(frame_index: int, fps: int) -> np.ndarray:
    """Interleaved stereo samples for one frame; loops past the clip's end."""
    data, rate = _clip()
    per_frame = rate // fps
    start = (frame_index * per_frame) % max(1, len(data) - per_frame)
    return data[start : start + per_frame].ravel()
