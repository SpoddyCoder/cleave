"""Text clips stay in order, apart, and inside the song through every edit."""

from __future__ import annotations

import pytest

from cleave.text_tracks import (
    TextClip,
    add_text_clip,
    move_text_clip,
    ordered_clips,
    remove_text_clip,
    split_text_clip,
    text_clip_at,
    trim_text_clip,
)
from cleave.timeline import MIN_CLIP_SEC

SONG = 20.0
A = TextClip(1.0, 3.0, "a")
B = TextClip(3.0, 5.0, "b")  # touches A
C = TextClip(8.0, 10.0, "c")
CLIPS = (A, B, C)


def test_the_clip_at_a_time() -> None:
    assert text_clip_at((), 1.0) is None
    found = {t: text_clip_at(CLIPS, t) for t in (0.9, 1.0, 2.99, 3.0, 5.0, 8.0, 10.0)}
    assert found == {0.9: None, 1.0: A, 2.99: A, 3.0: B, 5.0: None, 8.0: C, 10.0: None}


def test_clips_are_sorted_and_may_touch() -> None:
    assert ordered_clips([C, B, A]) == CLIPS


def test_overlapping_clips_are_refused() -> None:
    with pytest.raises(ValueError, match="overlap"):
        ordered_clips([A, TextClip(2.5, 4.0, "x")])


@pytest.mark.parametrize(
    ("start", "end", "added"),
    [
        (6.0, 7.0, (6.0, 7.0)),
        (5.0, 8.0, (5.0, 8.0)),
        (6.0, 9.0, (6.0, 8.0)),  # cut at the next clip
        (-1.0, 0.5, (0.0, 0.5)),
        (19.0, 25.0, (19.0, SONG)),
        (2.0, 6.0, None),  # starts inside a clip
        (3.0, 6.0, None),
        (7.95, 9.0, None),  # no room before the next
        (SONG, 25.0, None),
    ],
)
def test_adding_a_clip(start: float, end: float, added: tuple | None) -> None:
    new = add_text_clip(CLIPS, TextClip(start, end, "new"), SONG)
    if added is None:
        assert new == CLIPS
    else:
        clip = TextClip(*added, "new")
        assert new == ordered_clips([*CLIPS, clip])


def test_removing_a_clip() -> None:
    assert remove_text_clip(CLIPS, B) == (A, C)


@pytest.mark.parametrize(
    ("start", "moved"),
    [(6.0, (6.0, 8.0)), (0.0, (3.0, 5.0)), (7.5, (6.0, 8.0)), (4.5, (4.5, 6.5))],
)
def test_a_moved_clip_stops_at_its_neighbours(start: float, moved: tuple) -> None:
    assert move_text_clip(CLIPS, B, start, SONG) == (A, TextClip(*moved, "b"), C)


def test_a_moved_clip_stays_inside_the_song() -> None:
    assert move_text_clip(CLIPS, A, -5.0, SONG)[0] == TextClip(0.0, 2.0, "a")
    assert move_text_clip(CLIPS, C, 99.0, SONG)[2] == TextClip(18.0, 20.0, "c")


def test_a_clip_with_no_spare_room_does_not_move() -> None:
    packed = (A, B, TextClip(5.0, 6.0, "c"))
    assert move_text_clip(packed, B, 4.0, SONG) == packed


@pytest.mark.parametrize(
    ("edge", "t", "span"),
    [
        ("start", 2.0, (3.0, 5.0)),  # the clip before it is in the way
        ("start", 4.0, (4.0, 5.0)),
        ("start", 9.0, (5.0 - MIN_CLIP_SEC, 5.0)),
        ("end", 7.0, (3.0, 7.0)),
        ("end", 9.0, (3.0, 8.0)),
        ("end", 0.0, (3.0, 3.0 + MIN_CLIP_SEC)),
    ],
)
def test_trimming_a_clip(edge, t: float, span: tuple) -> None:
    assert trim_text_clip(CLIPS, B, edge, t, SONG) == (A, TextClip(*span, "b"), C)


def test_trimming_stops_at_the_ends_of_the_song() -> None:
    assert trim_text_clip(CLIPS, A, "start", -1.0, SONG)[0].start == 0.0
    assert trim_text_clip(CLIPS, C, "end", 99.0, SONG)[2].end == SONG


def test_splitting_copies_the_words() -> None:
    assert split_text_clip(CLIPS, B, 4.0) == (
        A,
        TextClip(3.0, 4.0, "b"),
        TextClip(4.0, 5.0, "b"),
        C,
    )
    assert split_text_clip(CLIPS, B, 3.05) == CLIPS
    assert split_text_clip(CLIPS, B, 9.0) == CLIPS
