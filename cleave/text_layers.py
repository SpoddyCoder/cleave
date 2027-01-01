"""Clips of a text layer: a title, a body, or both, with a start and an end.

A layer's clips are a tuple in time order. They may touch but never overlap,
and every edit keeps them inside the song. An edit that has no room leaves the
clips as they were. Each clip has its own look, which goes where the clip does.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from cleave.placement import CardPlacement
from cleave.timeline import MIN_CLIP_SEC, ClipEdge

if TYPE_CHECKING:
    # ``cleave.config`` imports this module.
    from cleave.config import (
        TextBackgroundConfig,
        TextLayerAnimationConfig,
        TextLayerBodyConfig,
        TextLayerTitleConfig,
    )


@dataclass(frozen=True)
class TextLook:
    """How a clip looks, where it sits, and how it comes and goes."""

    title: TextLayerTitleConfig
    body: TextLayerBodyConfig
    background: TextBackgroundConfig
    animation: TextLayerAnimationConfig
    placement: CardPlacement


@dataclass(frozen=True)
class TextClip:
    """Text on screen from ``start`` up to, but not at, ``end``. It has a
    ``body``, a ``title`` above it, or both: either may be empty, but not both."""

    start: float
    end: float
    body: str
    title: str = ""
    look: TextLook = field(kw_only=True)


TextClips = tuple[TextClip, ...]


def look_for_new_clip(clips: Sequence[TextClip], start: float) -> TextLook | None:
    """The look a clip added at *start* takes: that of the clip before it, or
    else the one after it. None when it is the first."""
    if not clips:
        return None
    index = bisect_right(clips, start, key=lambda clip: clip.start)
    return clips[max(0, index - 1)].look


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


def clean_clip_title(title: str) -> str:
    """*title* as ``clean_clip_text`` has it. One of only spaces is no title."""
    return clean_clip_text(title) if title.strip() else ""


# Ends closer than this are the same time.
_TOUCH_SEC = 1e-6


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


# Add clip passes over a gap shorter than this: its words would only flash by.
_LEAST_FREE_SEC = 1.0


def free_clip_start(
    clips: Sequence[TextClip], t_sec: float, duration_sec: float
) -> float | None:
    """Where a new clip can start: *t_sec*, or the first gap after it with room
    for words. None when there is none before the end of the song."""
    start = max(0.0, t_sec)
    for clip in clips:
        if clip.end <= start:
            continue
        if clip.start - start >= _LEAST_FREE_SEC:
            return start
        start = clip.end
    return start if duration_sec - start >= _LEAST_FREE_SEC else None


def remove_text_clip(clips: Sequence[TextClip], clip: TextClip) -> TextClips:
    return _swap(clips, clip)


def text_clips_move_bounds(
    clips: Sequence[TextClip], group: Sequence[TextClip], duration_sec: float
) -> tuple[float, float]:
    """The least and most seconds *group* can shift by, together, before one of
    them reaches a clip that stays put or the end of the song."""
    low, high = float("-inf"), float("inf")
    for index, clip in enumerate(clips):
        if clip not in group:
            continue
        before = clips[index - 1] if index > 0 else None
        after = clips[index + 1] if index + 1 < len(clips) else None
        if before is None or before not in group:
            low = max(low, (0.0 if before is None else before.end) - clip.start)
        if after is None or after not in group:
            high = min(high, (duration_sec if after is None else after.start) - clip.end)
    return low, high


def move_text_clips(
    clips: Sequence[TextClip],
    group: Sequence[TextClip],
    shift: float,
    duration_sec: float,
) -> TextClips:
    """Shift *group* by *shift* seconds at the same lengths and order, stopping
    at the clips that stay put and at the song's ends."""
    low, high = text_clips_move_bounds(clips, group, duration_sec)
    if high < low:
        return tuple(clips)
    shift = max(low, min(high, shift))
    moved: list[TextClip] = []
    for index, clip in enumerate(clips):
        if clip in group:
            clip = replace(
                clip,
                start=max(0.0, clip.start + shift),
                end=min(duration_sec, clip.end + shift),
            )
            # Adding can miss the next clip by a rounding error. Clips that
            # reach each other touch exactly.
            if moved and abs(clip.start - moved[-1].end) < _TOUCH_SEC:
                clip = replace(clip, start=moved[-1].end)
            after = clips[index + 1] if index + 1 < len(clips) else None
            if (
                after is not None
                and after not in group
                and abs(clip.end - after.start) < _TOUCH_SEC
            ):
                clip = replace(clip, end=after.start)
        moved.append(clip)
    return tuple(moved)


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


def roll_text_clips(
    clips: Sequence[TextClip], clip: TextClip, t_sec: float
) -> TextClips:
    """Move the boundary *clip* shares with the next clip, stopping where
    either would be too short. Unchanged when they do not touch."""
    index = clips.index(clip) + 1
    if index >= len(clips) or clips[index].start != clip.end:
        return tuple(clips)
    after = clips[index]
    low = min(clip.end, clip.start + MIN_CLIP_SEC)
    high = max(clip.end, after.end - MIN_CLIP_SEC)
    t_sec = max(low, min(high, t_sec))
    return (
        *clips[: index - 1],
        replace(clip, end=t_sec),
        replace(after, start=t_sec),
        *clips[index + 1 :],
    )


def set_text_clip_body(
    clips: Sequence[TextClip], clip: TextClip, body: str
) -> TextClips:
    return _swap(clips, clip, replace(clip, body=clean_clip_text(body)))


def set_text_clip_title(
    clips: Sequence[TextClip], clip: TextClip, title: str
) -> TextClips:
    return _swap(clips, clip, replace(clip, title=clean_clip_title(title)))


def split_text_clip(
    clips: Sequence[TextClip], clip: TextClip, t_sec: float
) -> TextClips:
    """Split *clip* at *t_sec*, with its words and look on both parts.

    Unchanged when either part would be too short.
    """
    if not clip.start + MIN_CLIP_SEC <= t_sec <= clip.end - MIN_CLIP_SEC:
        return tuple(clips)
    return _swap(clips, clip, replace(clip, end=t_sec), replace(clip, start=t_sec))


# The shortest clip a line of lyrics gets.
LYRIC_LINE_MIN_SEC = 1.0
# A line that only names a section, such as [Chorus].
_SECTION_HEADING = re.compile(r"\[[^\[\]]*\]")
# Invisible characters that come along with text copied from a web page.
_INVISIBLE = str.maketrans("", "", "\u200b\u2060\ufeff")


def lyric_lines(text: str) -> tuple[str, ...]:
    """The lines of *text* to sing: no blank ones, and no section headings."""
    lines = (
        line.translate(_INVISIBLE).strip()
        for line in clean_clip_text(text).splitlines()
    )
    return tuple(
        line for line in lines if line and not _SECTION_HEADING.fullmatch(line)
    )


def lyric_room(clip: TextClip) -> int:
    """The most lines *clip* can be filled with."""
    return int((clip.end - clip.start + _TOUCH_SEC) / LYRIC_LINE_MIN_SEC)


def fill_text_clip(
    clips: Sequence[TextClip], clip: TextClip, lines: Sequence[str]
) -> TextClips:
    """Put a clip for each of *lines* in place of *clip*, sharing its time
    equally, in its look and with no title. Unchanged with no lines, or more
    than it has room for."""
    if not 0 < len(lines) <= lyric_room(clip):
        return tuple(clips)
    step = (clip.end - clip.start) / len(lines)
    edges = [
        clip.start,
        *(round(clip.start + step * index, 3) for index in range(1, len(lines))),
        clip.end,
    ]
    return _swap(
        clips,
        clip,
        *(
            TextClip(start, end, line, look=clip.look)
            for line, start, end in zip(lines, edges, edges[1:])
        ),
    )


def paste_text_clip(
    clips: Sequence[TextClip], clip: TextClip, duration_sec: float
) -> TextClips:
    """Put *clip* over what is there: a clip it covers goes, and one it crosses
    keeps the part outside it, unless that is too short to keep."""
    clip = replace(clip, end=min(clip.end, duration_sec))
    if clip.end - clip.start < MIN_CLIP_SEC:
        return tuple(clips)
    kept = [clip]
    for other in clips:
        if other.end <= clip.start or other.start >= clip.end:
            kept.append(other)
            continue
        for part in (
            replace(other, end=clip.start),
            replace(other, start=clip.end),
        ):
            if part.end - part.start >= MIN_CLIP_SEC:
                kept.append(part)
    return ordered_clips(kept)
