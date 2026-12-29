"""Words for the credits a new project starts with.

The template has their look and place, but no clips, since their times
depend on the song. ``separate`` adds them once the song is analysed.
"""

from __future__ import annotations

import math
from pathlib import Path

import yaml

from cleave.config import dump_yaml, project_viz_config_path
from cleave.config_schema.text_layers import TEXT_TYPE
from cleave.signals import analysed_song_duration
from cleave.text_layers import TextClip, TextClips

_OPENING_START_SEC = 5.0
_CLIP_SEC = 30.0
_WORDS = "Artist Name  ·  Album  ·  2026"


def default_credits_clips(song_sec: float) -> TextClips:
    """The track's title near the start and the credits at the end. One that
    does not fit is left out."""
    # The last whole second, so the credits have animated off before the song stops.
    end = float(math.floor(song_sec))
    opening_end = _OPENING_START_SEC + _CLIP_SEC
    clips: list[TextClip] = []
    if opening_end <= end:
        clips.append(
            TextClip(_OPENING_START_SEC, opening_end, _WORDS, "Your Track Title")
        )
    if end - _CLIP_SEC >= opening_end:
        clips.append(TextClip(end - _CLIP_SEC, end, _WORDS, "Credits"))
    return tuple(clips)


def add_default_credits_clips(project_dir: Path) -> None:
    """Put the default clips on a new project's one text layer. Does nothing
    before the song is analysed."""
    duration = analysed_song_duration(project_dir)
    if duration is None:
        return
    path = project_viz_config_path(project_dir)
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    (credits,) = (layer for layer in data["layers"] if layer["type"] == TEXT_TYPE)
    credits["clips"] = [
        {"start": clip.start, "end": clip.end, "title": clip.title, "text": clip.text}
        for clip in default_credits_clips(duration)
    ]
    with path.open("w", encoding="utf-8") as fh:
        dump_yaml(data, fh)
