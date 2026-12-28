"""Text tracks in a project file: defaults, order, and values it refuses."""

from __future__ import annotations

from typing import Any

import pytest

from cleave.config import RenderTextTrackConfig
from cleave.config_schema.render.overlays import (
    DEFAULT_RENDER_OVERLAY_PLACEMENT,
    parse_render_overlays_section,
)
from cleave.text_tracks import TextClip
from cleave.viz.session import default_overlays_runtime


def _tracks(*tracks: Any) -> tuple[RenderTextTrackConfig, ...]:
    return parse_render_overlays_section({"text-tracks": list(tracks)}).text_tracks


def test_a_new_project_has_none() -> None:
    assert parse_render_overlays_section({}).text_tracks == ()
    assert default_overlays_runtime().text_tracks == []


def test_a_track_needs_only_an_id() -> None:
    (track,) = _tracks({"id": "text_1"})
    assert track.enabled
    assert track.clips == ()
    assert track.text.align == "centre"
    assert track.placement == DEFAULT_RENDER_OVERLAY_PLACEMENT


def test_tracks_keep_their_order_and_clips_are_sorted() -> None:
    first, second = _tracks(
        {
            "id": "b",
            "clips": [
                {"start": 4, "end": 5, "text": "later"},
                {"start": 1, "end": 4, "text": "first\nline two\n"},
            ],
        },
        {"id": "a"},
    )
    assert (first.id, second.id) == ("b", "a")
    assert first.clips == (
        TextClip(1.0, 4.0, "first\nline two"),
        TextClip(4.0, 5.0, "later"),
    )


@pytest.mark.parametrize(
    ("track", "message"),
    [
        ("words", "must be a mapping"),
        ({}, r"text-tracks\[0\]\.id is required"),
        ({"id": 3}, "id must be a non-empty string"),
        ({"id": "a", "name": " "}, "name must be a non-empty string"),
        ({"id": "a", "text": {"align": "middle"}}, "align must be one of"),
        ({"id": "a", "animation": {"type": "spin"}}, "type must be one of"),
        ({"id": "a", "clips": {}}, "clips must be a list"),
        ({"id": "a", "clips": [{"end": 2}]}, r"clips\[0\]\.start must be a number"),
        ({"id": "a", "clips": [{"start": "1", "end": 2}]}, "start must be a number"),
        ({"id": "a", "clips": [{"start": -1, "end": 2}]}, "start must be a time"),
        (
            {"id": "a", "clips": [{"start": 1, "end": float("nan")}]},
            "end must be a time",
        ),
        ({"id": "a", "clips": [{"start": 2, "end": 2}]}, "end must be after its start"),
        (
            {"id": "a", "clips": [{"start": 1, "end": 3}, {"start": 2, "end": 4}]},
            "clips overlap",
        ),
    ],
)
def test_bad_values_are_refused(track: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _tracks(track)


def test_two_tracks_cannot_share_an_id() -> None:
    with pytest.raises(ValueError, match="'a' is already in use"):
        _tracks({"id": "a"}, {"id": "a"})


def test_the_tracks_must_be_a_list() -> None:
    with pytest.raises(ValueError, match="text-tracks must be a list"):
        parse_render_overlays_section({"text-tracks": {"id": "a"}})
