"""Text layers in a project file: defaults, order, and values it refuses."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml

from cleave.config import (
    TextLayerConfig,
    load_config,
)
from cleave.config_schema.descriptors import ParseCtx, PersistCtx
from cleave.config_schema.layers import parse_layers_section
from cleave.config_schema.text_layers import (
    DEFAULT_TEXT_PLACEMENT,
    dump_text_clips,
    new_text_look,
)
from cleave.default_credits import default_credits_clips
from cleave.viz.session import TextLayersRuntime, text_layers_runtime_from_cfg
from tests.support.config import write_minimal_config
from tests.support.text_cards import text_clip


def _layers(*layers: Any) -> tuple[TextLayerConfig, ...]:
    """*layers* as read from a project with one visualizer behind them."""
    visualizer = {"id": "layer_1", "type": "visualizer", "preset": "a.milk"}
    _visualizers, texts, _order = parse_layers_section(
        {"layers": [*layers, visualizer]}, ParseCtx(preset_root=Path("/presets"))
    )
    return texts


def _text(**keys: Any) -> dict[str, Any]:
    return {"id": "text_1", "type": "text", **keys}


def _clip(**keys: Any) -> dict[str, Any]:
    return {"start": 1, "end": 2, "body": "x", **keys}


def test_a_project_can_have_none() -> None:
    assert _layers() == ()
    assert TextLayersRuntime().text_layers == []


def test_a_layer_needs_only_an_id_and_a_type() -> None:
    (layer,) = _layers(_text())
    assert layer.enabled and not layer.locked
    assert layer.clips == ()


def test_a_clip_with_no_look_has_the_defaults() -> None:
    (layer,) = _layers(_text(clips=[{"start": 1, "end": 2, "body": "x"}]))
    (clip,) = layer.clips
    assert clip.look.body.align == "centre"
    assert clip.look.placement == DEFAULT_TEXT_PLACEMENT


@pytest.mark.parametrize(
    "key", ["title", "body", "background", "animation", "placement"]
)
def test_a_look_on_the_layer_is_refused(key: str) -> None:
    with pytest.raises(ValueError, match=rf"layers\.text_1\.{key} is not a setting"):
        _layers(_text(**{key: {}}))


def test_tracks_keep_their_order_and_clips_are_sorted() -> None:
    first, second = _layers(
        {
            "id": "text_2",
            "type": "text",
            "clips": [
                {"start": 4, "end": 5, "body": "later"},
                {"start": 1, "end": 4, "body": "first\nline two\n"},
            ],
        },
        _text(),
    )
    assert (first.id, second.id) == ("text_2", "text_1")
    assert [(clip.start, clip.end, clip.body) for clip in first.clips] == [
        (1.0, 4.0, "first\nline two"),
        (4.0, 5.0, "later"),
    ]


@pytest.mark.parametrize(
    ("layer", "message"),
    [
        ("words", "must be a mapping"),
        ({}, r"layers\[0\]\.id is required"),
        (_text(id=3), r"layers\[0\]\.id is required"),
        (_text(type="card"), "type must be one of: visualizer, text"),
        (_text(name=3), "name must be a string"),
        (
            _text(clips=[_clip(look={"body": {"align": "middle"}})]),
            r"clips\[0\]\.look\.body\.align must be one of",
        ),
        (
            _text(clips=[_clip(look={"animation": {"type": "spin"}})]),
            "type must be one of",
        ),
        (_text(clips=[_clip(look=3)]), "look must be a mapping"),
        (_text(clips=[_clip(text="x")]), r"clips\[0\]\.text is not a setting"),
        (_text(clips=[_clip(look={"text": {}})]), r"look\.text is not a setting"),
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


def test_a_clips_title_and_the_title_look_are_read() -> None:
    title = {"font_size": 40, "colour": "#ff0000"}
    (layer,) = _layers(_text(clips=[_clip(title="T", look={"title": title})]))
    (clip,) = layer.clips
    assert (clip.title, clip.body) == ("T", "x")
    assert (clip.look.title.font_size, clip.look.title.colour) == (40, (255, 0, 0))


def test_added_text_looks_like_a_new_projects_credits() -> None:
    credits, added = default_credits_clips(100.0)[0].look, new_text_look()
    assert added == replace(credits, placement=added.placement)
    assert (added.placement.x, added.placement.y) == (0.5, 0.5)
    assert credits.placement == DEFAULT_TEXT_PLACEMENT


def test_each_clips_look_is_the_same_after_a_save_and_reload() -> None:
    clips = (
        text_clip(1.0, 2.0, "x", "T", font_size=12, background_colour=(1, 2, 3)),
        text_clip(2.0, 3.0, "y", animation_type="wipe", align="right"),
    )
    saved = yaml.safe_dump(dump_text_clips(clips, PersistCtx(None, None)))
    assert _layers(_text(clips=yaml.safe_load(saved)))[0].clips == clips


def test_each_text_layer_opens_with_its_own_lock(tmp_path: Path) -> None:
    config = write_minimal_config(tmp_path / "song", tmp_path / "presets")
    data = yaml.safe_load(config.read_text(encoding="utf-8"))
    data["layers"][:0] = [_text(locked=True), _text(id="text_2")]
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    layers = text_layers_runtime_from_cfg(load_config(config)).text_layers
    assert [layer.locked for layer in layers] == [True, False]
