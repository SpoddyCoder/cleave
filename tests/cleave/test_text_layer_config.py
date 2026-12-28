"""Text layers in a project file: defaults, order, and values it refuses."""

from __future__ import annotations

from typing import Any

import pytest

from cleave.config import RenderTextLayerConfig
from cleave.config_schema.descriptors import ParseCtx
from cleave.config_schema.render.overlays import (
    DEFAULT_RENDER_OVERLAY_PLACEMENT,
    new_card_layer,
    parse_render_overlays_section,
)
from cleave.placement import CARD_SCALE_MAX, CardPlacement
from cleave.text_layers import TextClip
from cleave.viz.session import OverlaysRuntime


def _layers(*layers: Any) -> tuple[RenderTextLayerConfig, ...]:
    return parse_render_overlays_section({"text-layers": list(layers)}).text_layers


def test_a_new_project_has_none() -> None:
    assert parse_render_overlays_section({}).text_layers == ()
    assert OverlaysRuntime().text_layers == []


def test_a_layer_needs_only_an_id() -> None:
    (layer,) = _layers({"id": "text_1"})
    assert layer.enabled
    assert layer.clips == ()
    assert layer.text.align == "centre"
    assert layer.placement == DEFAULT_RENDER_OVERLAY_PLACEMENT


def test_tracks_keep_their_order_and_clips_are_sorted() -> None:
    first, second = _layers(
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
    ("layer", "message"),
    [
        ("words", "must be a mapping"),
        ({}, r"text-layers\[0\]\.id is required"),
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
def test_bad_values_are_refused(layer: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _layers(layer)


def test_two_tracks_cannot_share_an_id() -> None:
    with pytest.raises(ValueError, match="'a' is already in use"):
        _layers({"id": "a"}, {"id": "a"})


def test_the_tracks_must_be_a_list() -> None:
    with pytest.raises(ValueError, match="text-layers must be a list"):
        parse_render_overlays_section({"text-layers": {"id": "a"}})


def test_titles_are_off_until_turned_on_and_clips_keep_theirs() -> None:
    plain, titled = _layers(
        {"id": "a", "clips": [{"start": 1, "end": 2, "text": "x", "title": "T"}]},
        {"id": "b", "title": {"enabled": True, "font-size": 40, "colour": "#ff0000"}},
    )
    assert not plain.title.enabled
    assert plain.clips == (TextClip(1.0, 2.0, "x", "T"),)
    assert titled.title.enabled
    assert (titled.title.font_size, titled.title.colour) == (40, (255, 0, 0))


def _at(length: float | None, clip: dict[str, Any]) -> TextClip:
    ctx = ParseCtx(song_duration=lambda: length)
    layers = [{"id": "a", "clips": [clip]}]
    parsed = parse_render_overlays_section({"text-layers": layers}, ctx)
    return parsed.text_layers[0].clips[0]


def test_a_clip_can_be_timed_from_the_songs_end() -> None:
    clip = {"start": "end-30", "end": "end", "text": "bye"}
    # The last whole second, so the clip ends inside the song.
    assert _at(225.7, clip) == TextClip(195.0, 225.0, "bye")
    # A song that has no known length yet is taken to be four minutes.
    assert _at(None, clip) == TextClip(210.0, 240.0, "bye")
    # A song shorter than the clip has it from its start.
    assert _at(12.5, clip) == TextClip(0.0, 12.0, "bye")


# --- opening and closing cards of an older project


def _card(**animation: Any) -> dict[str, Any]:
    return {
        "enabled": True,
        "title": {
            "content": "Name\n",
            "font": "dejavusans",
            "font-size": 24,
            "font-colour": "#ff0000",
            "background-colour": "#0000ff",
            "margin-bottom": 6,
        },
        "body": {"content": "One\nTwo\n", "font-size": 18, "colour": "#00ff00"},
        "animation": {
            "type": "cascade",
            "slide-direction": "right",
            "duration": 1.5,
            "easing": "back",
            **animation,
        },
        "placement": {"anchor": "top-right", "x": 0.9, "y": 0.1, "scale": 99},
        "background": {
            "padding": 9,
            "colour": "#010203",
            "opacity": 0.75,
            "border": {"colour": "#040506", "width": 4},
        },
    }


def _converted(length: float = 200.4, **overlays: Any) -> Any:
    return parse_render_overlays_section(
        {key.replace("_", "-"): value for key, value in overlays.items()},
        ParseCtx(song_duration=lambda: length),
    )


def test_cards_become_text_layers_with_their_look_and_times() -> None:
    overlays = _converted(
        opening_card=_card(**{"appear-at": 10, "display-time": 30}),
        closing_card=_card(**{"ends-at": "end", "display-time": 20}),
        text_layers=[{"id": "text_1", "name": "Verse"}],
        locked=True,
    )
    assert overlays.locked
    opening, closing, verse = overlays.text_layers
    assert [t.name for t in overlays.text_layers] == [
        "Opening Card",
        "Closing Card",
        "Verse",
    ]
    assert opening.clips == (TextClip(10.0, 40.0, "One\nTwo", "Name"),)
    assert closing.clips == (TextClip(180.0, 200.0, "One\nTwo", "Name"),)
    title, text = opening.title, opening.text
    assert title.enabled and opening.enabled
    assert (title.font, title.font_size, title.margin_bottom) == ("dejavusans", 24, 6)
    assert (title.colour, title.background_colour) == ((255, 0, 0), (0, 0, 255))
    assert (text.font_size, text.colour, text.align) == (18, (0, 255, 0), "left")
    assert text.background_colour is None
    animation = opening.animation
    assert (animation.type, animation.slide_direction) == ("cascade", "right")
    assert (animation.duration, animation.easing) == (1.5, "back")
    assert opening.placement == CardPlacement("top-right", 0.9, 0.1, CARD_SCALE_MAX)
    assert (opening.background.padding, opening.background.opacity) == (9, 0.75)
    assert opening.background.border.width == 4


def test_a_closing_card_keeps_a_set_end_time() -> None:
    (closing,) = _converted(
        closing_card=_card(**{"ends-at": 100.7, "display-time": 20})
    ).text_layers
    (clip,) = closing.clips
    assert (clip.start, clip.end) == pytest.approx((80.7, 100.7))


def test_a_card_that_never_showed_stays_hidden() -> None:
    off = {**_card(), "enabled": False}
    no_time = _card(**{"display-time": 0})
    for card in (off, no_time):
        (layer,) = _converted(opening_card=card).text_layers
        assert not layer.enabled
        assert layer.clips


def test_a_bad_card_is_refused_and_a_bare_one_gets_defaults() -> None:
    bad = _card()
    bad["placement"]["anchor"] = "middle"
    with pytest.raises(ValueError, match="placement.anchor must be one of"):
        _converted(opening_card=bad)
    (layer,) = _converted(opening_card={}).text_layers
    assert layer.enabled
    assert layer.placement == DEFAULT_RENDER_OVERLAY_PLACEMENT
    assert (layer.clips[0].start, layer.clips[0].end) == (10.0, 40.0)


def test_a_card_already_converted_is_not_added_twice() -> None:
    overlays = _converted(
        opening_card=_card(), text_layers=[{"id": "opening_card", "name": "Mine"}]
    )
    assert [layer.name for layer in overlays.text_layers] == ["Mine"]


def test_a_new_card_shows_its_title() -> None:
    clip = TextClip(1.0, 2.0, "x", "T")
    layer = new_card_layer("text_1", "Card 1", (clip,))
    assert layer.title.enabled and layer.clips == (clip,)
