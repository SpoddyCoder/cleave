"""Clips of a text track: words with a start and an end.

A track's clips are a tuple in time order. They may touch but never overlap,
and every edit keeps them inside the song. An edit that has no room leaves the
clips as they were. The track's look is in ``RenderTextTrackConfig``.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from cleave.timeline import MIN_CLIP_SEC, ClipEdge


@dataclass(frozen=True)
class TextClip:
    """Words on screen from ``start`` up to, but not at, ``end``."""

    start: float
    end: float
    text: str


TextClips = tuple[TextClip, ...]


def ordered_clips(clips: Iterable[TextClip]) -> TextClips:
    """*clips* in time order. Raises ``ValueError`` when two of them overlap."""
    ordered = tuple(sorted(clips, key=lambda clip: clip.start))
    for before, after in zip(ordered, ordered[1:]):
        if after.start < before.end:
            raise ValueError(
                f"clips overlap: one ends at {before.end:g}s, "
                f"the next starts at {after.start:g}s"
            )
    return ordered


def text_clip_at(clips: Sequence[TextClip], t_sec: float) -> TextClip | None:
    """The clip on screen at *t_sec*. Where two touch, it is the later one."""
    index = bisect_right(clips, t_sec, key=lambda clip: clip.start) - 1
    if index >= 0 and t_sec < clips[index].end:
        return clips[index]
    return None


def nearest_text_clip(clips: Sequence[TextClip], t_sec: float) -> TextClip | None:
    """The clip on screen at *t_sec*, or in a gap the one closest to it."""
    return min(
        clips,
        key=lambda clip: (max(clip.start - t_sec, t_sec - clip.end, 0.0), -clip.start),
        default=None,
    )


def clean_clip_text(text: str) -> str:
    """*text* without the characters that cannot be drawn: tabs become spaces."""
    return text.replace("\r\n", "\n").replace("\t", " ").replace("\0", "")


def _room(
    clips: Sequence[TextClip], clip: TextClip, duration_sec: float
) -> tuple[float, float]:
    """The span *clip* may fill: up to its neighbours, or the song's ends."""
    index = clips.index(clip)
    low = clips[index - 1].end if index > 0 else 0.0
    high = clips[index + 1].start if index + 1 < len(clips) else duration_sec
    return low, high


def _swap(clips: Sequence[TextClip], clip: TextClip, *new: TextClip) -> TextClips:
    index = clips.index(clip)
    return (*clips[:index], *new, *clips[index + 1 :])


def add_text_clip(
    clips: Sequence[TextClip], clip: TextClip, duration_sec: float
) -> TextClips:
    """Add *clip*, cut short at the next clip or the end of the song.

    Unchanged when it starts inside another clip or has no room.
    """
    start = max(0.0, clip.start)
    index = bisect_right(clips, start, key=lambda other: other.start)
    after = clips[index].start if index < len(clips) else duration_sec
    end = min(clip.end, after, duration_sec)
    if text_clip_at(clips, start) is not None or end - start < MIN_CLIP_SEC:
        return tuple(clips)
    added = replace(clip, start=start, end=end)
    return (*clips[:index], added, *clips[index:])


def remove_text_clip(clips: Sequence[TextClip], clip: TextClip) -> TextClips:
    return _swap(clips, clip)


def move_text_clip(
    clips: Sequence[TextClip], clip: TextClip, start: float, duration_sec: float
) -> TextClips:
    """Move *clip* to *start* at its own length, stopping at its neighbours."""
    low, high = _room(clips, clip, duration_sec)
    length = clip.end - clip.start
    if high - low <= length:
        return tuple(clips)
    if start + length >= high:
        # The end is set, not added up, so the clip touches the next exactly.
        return _swap(clips, clip, replace(clip, start=high - length, end=high))
    start = max(low, start)
    return _swap(clips, clip, replace(clip, start=start, end=start + length))


def text_clip_trim_limits(
    clips: Sequence[TextClip], clip: TextClip, edge: ClipEdge, duration_sec: float
) -> tuple[float, float]:
    """The earliest and latest *edge* of *clip* can go."""
    low, high = _room(clips, clip, duration_sec)
    if edge == "start":
        # A clip already shorter than the shortest keeps its edge.
        return low, max(clip.start, clip.end - MIN_CLIP_SEC)
    return min(clip.end, clip.start + MIN_CLIP_SEC), high


def trim_text_clip(
    clips: Sequence[TextClip],
    clip: TextClip,
    edge: ClipEdge,
    t_sec: float,
    duration_sec: float,
) -> TextClips:
    """Move one edge of *clip*, stopping at its neighbour and at the shortest clip."""
    earliest, latest = text_clip_trim_limits(clips, clip, edge, duration_sec)
    if edge == "start":
        return _swap(clips, clip, replace(clip, start=max(earliest, min(latest, t_sec))))
    return _swap(clips, clip, replace(clip, end=min(latest, max(earliest, t_sec))))


def set_text_clip_text(
    clips: Sequence[TextClip], clip: TextClip, text: str
) -> TextClips:
    return _swap(clips, clip, replace(clip, text=clean_clip_text(text)))


def split_text_clip(
    clips: Sequence[TextClip], clip: TextClip, t_sec: float
) -> TextClips:
    """Split *clip* at *t_sec*, with its words on both parts.

    Unchanged when either part would be too short.
    """
    if not clip.start + MIN_CLIP_SEC <= t_sec <= clip.end - MIN_CLIP_SEC:
        return tuple(clips)
    return _swap(clips, clip, replace(clip, end=t_sec), replace(clip, start=t_sec))
