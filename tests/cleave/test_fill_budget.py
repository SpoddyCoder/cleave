"""Tests for the fill budget: which bands each preset's time on screen allows."""

from __future__ import annotations

import pytest

from cleave.song_markers import SongSection
from cleave.timeline_presets.fill_budget import ANY, DARK, PresetSpan, lead_bands, plan_fill_bands


def _span(key: str, start: float, end: float, *, leads=(), **kwargs) -> PresetSpan:
    return PresetSpan(key, shown=((start, end),), leads=tuple(leads), **kwargs)


_VERSE = (SongSection(0.0, 100.0, "verse"),)


def test_the_lead_may_be_medium_and_the_rest_mostly_black() -> None:
    bands = plan_fill_bands(
        [_span("lead", 0, 20, leads=[(0, 20)]), _span("bed", 0, 20), _span("late", 10, 30)],
        _VERSE,
    )
    assert bands == {"lead": ("medium",), "bed": DARK, "late": DARK}


def test_a_preset_that_plays_alone_may_be_anything() -> None:
    bands = plan_fill_bands([_span("a", 0, 10), _span("b", 10, 20)], _VERSE)
    assert bands == {"a": ANY, "b": ANY}


def test_of_two_overlapping_leads_the_longer_one_gets_the_place() -> None:
    bands = plan_fill_bands(
        [
            _span("short", 0, 30, leads=[(0, 8)]),
            _span("long", 0, 30, leads=[(8, 30)]),
            _span("later", 31, 40, leads=[(31, 40)]),
            _span("bed", 31, 40),
        ],
        _VERSE,
    )
    assert bands["long"] == ("medium",)
    assert bands["short"] == DARK
    assert bands["later"] == ("medium",)


@pytest.mark.parametrize(
    ("fixed", "expected"), [("full", DARK), ("medium", DARK), ("mostly black", ("medium",))]
)
def test_a_preset_already_chosen_counts_where_it_plays(fixed, expected) -> None:
    bands = plan_fill_bands(
        [_span("kept", 0, 20, fixed=fixed), _span("lead", 5, 20, leads=[(5, 20)])], _VERSE
    )
    assert bands == {"lead": expected}


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("intro", ("mostly black", "medium")),
        ("breakdown", ("mostly black", "medium")),
        ("outro", ("mostly black", "medium")),
        ("verse", ("medium",)),
        ("standard", ("medium",)),
        ("chorus", ("medium", "full")),
        ("drop", ("medium", "full")),
    ],
)
def test_the_section_sets_how_far_the_lead_may_go(kind, expected) -> None:
    assert lead_bands([(0, 20)], [SongSection(0.0, 20.0, kind)]) == expected


def test_a_lead_across_sections_keeps_to_all_of_them() -> None:
    sections = [SongSection(0.0, 20.0, "chorus"), SongSection(20.0, 40.0, "outro")]
    assert lead_bands([(0, 40)], sections) == ("medium",)
    # An edge snapped a little past the marker does not count.
    assert lead_bands([(0, 21)], sections) == ("medium", "full")


def test_a_layer_that_switches_by_itself_never_gets_a_full_preset() -> None:
    chorus = (SongSection(0.0, 100.0, "chorus"),)
    bands = plan_fill_bands(
        [
            _span("timer", 0, 100, leads=[(0, 100)], free_running=True),
            _span("other", 0, 100, free_running=True),
        ],
        chorus,
    )
    assert bands == {"timer": ("medium",), "other": DARK}
