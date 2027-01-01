"""Text clips stay in order, apart, and inside the song through every edit."""

from __future__ import annotations

from dataclasses import replace

import pytest

from cleave.text_layers import (
    add_text_clip,
    fill_text_clip,
    look_for_new_clip,
    lyric_lines,
    lyric_room,
    move_text_clips,
    ordered_clips,
    paste_text_clip,
    remove_text_clip,
    roll_text_clips,
    set_text_clip_title,
    split_text_clip,
    text_clip_at,
    trim_text_clip,
)
from cleave.timeline import MIN_CLIP_SEC
from tests.support.text_cards import text_clip

SONG = 20.0
A = text_clip(1.0, 3.0, "a")
B = text_clip(3.0, 5.0, "b")  # touches A
C = text_clip(8.0, 10.0, "c")
CLIPS = (A, B, C)


def test_the_clip_at_a_time() -> None:
    assert text_clip_at((), 1.0) is None
    found = {t: text_clip_at(CLIPS, t) for t in (0.9, 1.0, 2.99, 3.0, 5.0, 8.0, 10.0)}
    assert found == {0.9: None, 1.0: A, 2.99: A, 3.0: B, 5.0: None, 8.0: C, 10.0: None}


def test_clips_are_sorted_and_may_touch() -> None:
    assert ordered_clips([C, B, A]) == CLIPS


def test_overlapping_clips_are_refused() -> None:
    with pytest.raises(ValueError, match="overlap"):
        ordered_clips([A, text_clip(2.5, 4.0, "x")])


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
    new = add_text_clip(CLIPS, text_clip(start, end, "new"), SONG)
    if added is None:
        assert new == CLIPS
    else:
        clip = text_clip(*added, "new")
        assert new == ordered_clips([*CLIPS, clip])


def test_removing_a_clip() -> None:
    assert remove_text_clip(CLIPS, B) == (A, C)


@pytest.mark.parametrize(
    ("shift", "moved"),
    [(3.0, (6.0, 8.0)), (-3.0, (3.0, 5.0)), (4.5, (6.0, 8.0)), (1.5, (4.5, 6.5))],
)
def test_a_moved_clip_stops_at_its_neighbours(shift: float, moved: tuple) -> None:
    assert move_text_clips(CLIPS, [B], shift, SONG) == (A, text_clip(*moved, "b"), C)


def test_a_moved_clip_stays_inside_the_song() -> None:
    assert move_text_clips(CLIPS, [A], -5.0, SONG)[0] == text_clip(0.0, 2.0, "a")
    assert move_text_clips(CLIPS, [C], 99.0, SONG)[2] == text_clip(18.0, 20.0, "c")


def test_clips_moved_together_keep_their_gaps_and_stop_together() -> None:
    assert move_text_clips(CLIPS, [A, B], 99.0, SONG) == (
        text_clip(4.0, 6.0, "a"),
        text_clip(6.0, 8.0, "b"),
        C,
    )
    assert move_text_clips(CLIPS, [A, C], 99.0, SONG) == CLIPS  # B is in the way


def test_moved_clips_that_meet_touch_exactly() -> None:
    """Else the shared boundary could not be rolled, or the clips would overlap."""
    clips = (text_clip(0.1, 0.4, "a"), text_clip(0.7, 1.1, "b"), text_clip(1.9, 2.3, "c"))
    right = move_text_clips(clips, clips[:2], 99.0, SONG)
    assert right[1].end == clips[2].start
    left = move_text_clips(clips, clips[1:], -99.0, SONG)
    assert left[0].end == left[1].start
    assert ordered_clips(right) == right and ordered_clips(left) == left


def test_a_clip_with_no_spare_room_does_not_move() -> None:
    packed = (A, B, text_clip(5.0, 6.0, "c"))
    assert move_text_clips(packed, [B], 4.0, SONG) == packed


@pytest.mark.parametrize(
    ("t", "edge"),
    [(4.0, 4.0), (0.0, 1.0 + MIN_CLIP_SEC), (9.0, 5.0 - MIN_CLIP_SEC)],
)
def test_rolling_a_shared_boundary(t: float, edge: float) -> None:
    assert roll_text_clips(CLIPS, A, t) == (
        text_clip(1.0, edge, "a"),
        text_clip(edge, 5.0, "b"),
        C,
    )


def test_a_boundary_with_a_gap_does_not_roll() -> None:
    assert roll_text_clips(CLIPS, B, 6.0) == CLIPS
    assert roll_text_clips(CLIPS, C, 6.0) == CLIPS


def test_a_pasted_clip_covers_what_was_there() -> None:
    new = text_clip(2.0, 4.0, "new")
    assert paste_text_clip(CLIPS, new, SONG) == (
        text_clip(1.0, 2.0, "a"),
        new,
        text_clip(4.0, 5.0, "b"),
        C,
    )
    # Inside one clip, its words stay on both sides.
    inside = text_clip(8.5, 9.5, "new")
    assert paste_text_clip((C,), inside, SONG) == (
        text_clip(8.0, 8.5, "c"),
        inside,
        text_clip(9.5, 10.0, "c"),
    )
    assert paste_text_clip(CLIPS, text_clip(0.0, 9.95, "new"), SONG) == (
        text_clip(0.0, 9.95, "new"),
    )


def test_a_pasted_clip_ends_with_the_song_or_does_not_land() -> None:
    assert paste_text_clip((), text_clip(19.0, 25.0, "n"), SONG)[0].end == SONG
    assert paste_text_clip(CLIPS, text_clip(19.95, 25.0, "n"), SONG) == CLIPS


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
    assert trim_text_clip(CLIPS, B, edge, t, SONG) == (A, text_clip(*span, "b"), C)


def test_trimming_stops_at_the_ends_of_the_song() -> None:
    assert trim_text_clip(CLIPS, A, "start", -1.0, SONG)[0].start == 0.0
    assert trim_text_clip(CLIPS, C, "end", 99.0, SONG)[2].end == SONG


BIG = text_clip(3.0, 5.0, "b", font_size=80)


def test_a_clips_look_goes_with_it_through_every_edit() -> None:
    clips = (A, BIG, C)
    for edited in (
        split_text_clip(clips, BIG, 4.0)[1:3],
        move_text_clips(clips, (BIG,), 1.0, SONG)[1:2],
        trim_text_clip(clips, BIG, "end", 6.0, SONG)[1:2],
        roll_text_clips(clips, A, 3.5)[1:2],
        # Pasted over, it keeps the part outside.
        paste_text_clip(clips, text_clip(4.0, 5.0, "new"), SONG)[1:2],
    ):
        assert edited and all(clip.look == BIG.look for clip in edited)


def test_a_new_clip_takes_the_look_of_the_one_before_or_else_after() -> None:
    clips = (A, BIG, text_clip(8.0, 10.0, "c", font_size=12))
    looks = [look_for_new_clip(clips, t) for t in (0.0, 6.0, 12.0)]
    assert looks == [A.look, BIG.look, clips[2].look]
    assert look_for_new_clip((), 1.0) is None


def test_splitting_copies_the_words() -> None:
    assert split_text_clip(CLIPS, B, 4.0) == (
        A,
        text_clip(3.0, 4.0, "b"),
        text_clip(4.0, 5.0, "b"),
        C,
    )
    assert split_text_clip(CLIPS, B, 3.05) == CLIPS
    assert split_text_clip(CLIPS, B, 9.0) == CLIPS


def test_a_title_of_only_spaces_is_none() -> None:
    plain = text_clip(0.0, 1.0, "one")
    (blank,) = set_text_clip_title((plain,), plain, " \n")
    assert blank.title == ""


def test_lyrics_leave_out_blank_lines_and_section_headings() -> None:
    text = "[Verse 1]\r\n one\ttwo \n\n \u200b\n[Chorus]\n(oh) [x2]\n"
    assert lyric_lines(text) == ("one two", "(oh) [x2]")
    assert lyric_lines(" \n[Intro]") == ()


def test_filling_a_clip_shares_its_time_between_the_lines() -> None:
    wide = replace(text_clip(5.0, 8.0, "old"), title="Name")
    filled = fill_text_clip((B, wide, C), wide, ("x", "y", "z"))
    assert [(c.start, c.end, c.body, c.title) for c in filled[1:4]] == [
        (5.0, 6.0, "x", ""),
        (6.0, 7.0, "y", ""),
        (7.0, 8.0, "z", ""),
    ]
    assert (filled[0], filled[-1]) == (B, C)
    assert all(c.look == wide.look for c in filled[1:4])


def test_filled_lines_touch_and_keep_the_ends_of_the_clip() -> None:
    clip = text_clip(1.23456, 11.23456, "old")
    filled = fill_text_clip((clip,), clip, tuple("abcdefg"))
    assert (filled[0].start, filled[-1].end) == (clip.start, clip.end)
    assert all(a.end == b.start for a, b in zip(filled, filled[1:]))


def test_a_clip_takes_a_line_for_each_second() -> None:
    # 0.1 + 3.0 is a rounding error over 3 seconds, and 2.3 to 5.3 one under.
    for start in (0.1, 2.3):
        clip = text_clip(start, start + 3.0, "old")
        assert lyric_room(clip) == 3
        assert len(fill_text_clip((clip,), clip, ("a", "b", "c"))) == 3
        assert fill_text_clip((clip,), clip, ("a", "b", "c", "d")) == (clip,)
        assert fill_text_clip((clip,), clip, ()) == (clip,)
    assert lyric_room(text_clip(1.0, 1.9, "old")) == 0
