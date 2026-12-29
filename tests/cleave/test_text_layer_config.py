"""Text layers in a project file: defaults, order, and values it refuses."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from cleave.config import RenderTextLayerConfig, load_config
from cleave.config_schema.descriptors import ParseCtx
from cleave.config_schema.layers import parse_layers_section
from cleave.config_schema.render.overlays import (
    DEFAULT_RENDER_OVERLAY_PLACEMENT,
    new_card_layer,
)
from cleave.text_layers import TextClip
from cleave.viz.session import OverlaysRuntime, overlays_runtime_from_cfg
from tests.support.config import write_minimal_config


def _layers(*layers: Any) -> tuple[RenderTextLayerConfig, ...]:
    """*layers* as read from a project with one visualizer behind them."""
    visualizer = {"id": "layer_1", "type": "visualizer", "preset": "a.milk"}
    _visualizers, texts = parse_layers_section(
        {"layers": [*layers, visualizer]}, ParseCtx(preset_root=Path("/presets"))
    )
    return texts


def _text(**keys: Any) -> dict[str, Any]:
    return {"id": "text_1", "type": "text", **keys}


def test_a_project_can_have_none() -> None:
    assert _layers() == ()
    assert OverlaysRuntime().text_layers == []


def test_a_layer_needs_only_an_id_and_a_type() -> None:
    (layer,) = _layers(_text())
    assert layer.enabled and not layer.locked
    assert layer.clips == ()
    assert layer.text.align == "centre"
    assert layer.placement == DEFAULT_RENDER_OVERLAY_PLACEMENT


def test_tracks_keep_their_order_and_clips_are_sorted() -> None:
    first, second = _layers(
        {
            "id": "text_2",
            "type": "text",
            "clips": [
                {"start": 4, "end": 5, "text": "later"},
                {"start": 1, "end": 4, "text": "first\nline two\n"},
            ],
        },
        _text(),
    )
    assert (first.id, second.id) == ("text_2", "text_1")
    assert first.clips == (
        TextClip(1.0, 4.0, "first\nline two"),
        TextClip(4.0, 5.0, "later"),
    )


@pytest.mark.parametrize(
    ("layer", "message"),
    [
        ("words", "must be a mapping"),
        ({}, r"layers\[0\]\.id is required"),
        (_text(id=3), r"layers\[0\]\.id is required"),
        (_text(name=" "), "name must be a non-empty string"),
        (_text(text={"align": "middle"}), "align must be one of"),
        (_text(animation={"type": "spin"}), "type must be one of"),
        (_text(clips={}), "clips must be a list"),
        (_text(clips=[{"end": 2}]), r"clips\[0\]\.start must be a number"),
        (_text(clips=[{"start": "1", "end": 2}]), "start must be a number"),
        (_text(clips=[{"start": -1, "end": 2}]), "start must be a time"),
        (
            _text(clips=[{"start": 1, "end": float("nan")}]),
            "end must be a time",
        ),
        (_text(clips=[{"start": 2, "end": 2}]), "end must be after its start"),
        (
            _text(clips=[{"start": 1, "end": 3}, {"start": 2, "end": 4}]),
            "clips overlap",
        ),
    ],
)
def test_bad_values_are_refused(layer: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _layers(layer)


def test_plain_text_keeps_its_clips_titles_and_its_title_look() -> None:
    clips = [{"start": 1, "end": 2, "text": "x", "title": "T"}]
    title = {"font_size": 40, "colour": "#ff0000"}
    (layer,) = _layers(_text(clips=clips, title=title))
    assert layer.type == "text"
    assert layer.clips == (TextClip(1.0, 2.0, "x", "T"),)
    assert (layer.title.font_size, layer.title.colour) == (40, (255, 0, 0))


def test_a_new_card_is_a_card() -> None:
    clip = TextClip(1.0, 2.0, "x", "T")
    layer = new_card_layer("text_1", "Card 1", (clip,))
    assert (layer.type, layer.clips) == ("card", (clip,))


def _overlay_locked(tmp_path: Path, *layers: dict[str, Any]) -> bool:
    config = write_minimal_config(tmp_path / "song", tmp_path / "presets")
    data = yaml.safe_load(config.read_text(encoding="utf-8"))
    data["layers"][:0] = layers
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    return overlays_runtime_from_cfg(load_config(config)).locked


def test_the_overlay_opens_locked_only_when_every_text_layer_is(tmp_path: Path) -> None:
    first, second = _text(locked=True), _text(id="text_2", locked=True)
    assert _overlay_locked(tmp_path, first, second)
    assert not _overlay_locked(tmp_path, first, {**second, "locked": False})
    assert not _overlay_locked(tmp_path)
