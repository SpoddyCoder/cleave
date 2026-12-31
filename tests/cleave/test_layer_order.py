"""The one order of a project's layers: its rules, and how a project file holds it."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from cleave.config import _parse_layers
from cleave.config_snapshot import persisted_session_payload
from cleave.layer_order import (
    POST_FX_LINE,
    SPLIT_SCREEN,
    complete_layer_order,
    moved_among,
    visualizer_slots,
)
from cleave.viz.session import (
    TuningSession,
    add_text_layer_to_session,
    set_layer_order,
)
from tests.support.text_cards import text_clip, text_layer
from tests.support.viz import make_controls

A, B = "text_layer:text_1", "text_layer:text_2"
LINE = {"id": "post_fx", "type": "post_fx"}
WORDS = {"id": "text_1", "type": "text"}


def _visualizer(slot: str) -> dict:
    return {"id": slot, "type": "visualizer", "preset": "drums/drums.milk"}


@pytest.mark.parametrize(
    ("order", "texts", "full"),
    [
        ([], [], [POST_FX_LINE]),
        (["layer_1"], [], [POST_FX_LINE, "layer_1"]),
        (["layer_1"], ["text_1", "text_2"], [A, B, POST_FX_LINE, "layer_1"]),
        # What the order does have keeps its place.
        (
            ["layer_1", A, POST_FX_LINE, "layer_2"],
            ["text_1", "text_2"],
            [B, "layer_1", A, POST_FX_LINE, "layer_2"],
        ),
    ],
)
def test_what_an_order_leaves_out_goes_where_it_always_was(order, texts, full) -> None:
    assert complete_layer_order(order, texts) == full


@pytest.mark.parametrize(
    ("key", "target", "after"),
    [
        ("1", 1, [A, POST_FX_LINE, "2", "1", B, "3"]),
        ("1", 2, [A, POST_FX_LINE, "2", B, "3", "1"]),
        ("3", 0, [A, "3", "1", POST_FX_LINE, "2", B]),
        ("2", 1, [A, "1", POST_FX_LINE, "2", B, "3"]),
    ],
)
def test_a_move_leaves_every_other_layer_and_the_line_alone(key, target, after) -> None:
    order = [A, "1", POST_FX_LINE, "2", B, "3"]
    moved = moved_among(order, visualizer_slots(order), key, target)
    assert moved == after


def test_an_order_must_hold_every_layer_and_the_line_once() -> None:
    session = make_controls(text_layers=[text_layer(layer_id="text_1")]).session
    good = ["layer_2", POST_FX_LINE, A, "layer_1"]
    for bad in (good[1:], [*good, "layer_1"], [*good, POST_FX_LINE], [*good, B]):
        with pytest.raises(ValueError, match="not an order"):
            set_layer_order(session, bad)
    set_layer_order(session, good)
    assert session.layer_order == good
    assert session.layer_z_order == ("layer_2", "layer_1")


def test_the_text_layers_follow_the_order() -> None:
    texts = [text_layer(layer_id="text_1"), text_layer(layer_id="text_2")]
    session = make_controls(text_layers=texts).session
    set_layer_order(session, [B, "layer_1", POST_FX_LINE, A, "layer_2"])
    assert [layer.id for layer in session.text.text_layers] == ["text_2", "text_1"]


def test_new_text_goes_just_above_the_line_or_behind_the_layer_named() -> None:
    session = make_controls().session
    set_layer_order(session, ["layer_1", POST_FX_LINE, "layer_2"])
    add_text_layer_to_session(session, text_layer(layer_id="text_1"))
    assert session.layer_order == ["layer_1", A, POST_FX_LINE, "layer_2"]
    set_layer_order(session, ["layer_1", POST_FX_LINE, A, "layer_2"])
    add_text_layer_to_session(session, text_layer(layer_id="text_2"), behind=A)
    assert session.layer_order == ["layer_1", POST_FX_LINE, A, B, "layer_2"]


def test_which_side_of_the_line_a_layer_is_on() -> None:
    session: TuningSession = make_controls(text_layers=[text_layer(layer_id="text_1")]).session
    session.layout.mode = "split"
    session.layers["layer_1"].in_split = False
    set_layer_order(session, ["layer_1", POST_FX_LINE, A, "layer_2"])
    assert session.above_post_fx("layer_1")
    assert not any(session.above_post_fx(key) for key in (A, "layer_2", "gone"))
    assert [session.layer_in_split(slot) for slot in ("layer_1", "layer_2")] == [
        False,
        True,
    ]
    assert session.drawn_layers(above_post_fx=True) == ("layer_1",)
    assert session.drawn_layers(above_post_fx=False) == (A, SPLIT_SCREEN)
    # One preset is judged plainly: no text, and no line.
    session.settings.editor_mode = "preset_curation"
    assert not session.above_post_fx("layer_1")
    assert session.drawn_layers(above_post_fx=True) == ()
    assert session.drawn_layers(above_post_fx=False) == ("layer_1", "layer_2")


@pytest.mark.parametrize(
    ("entries", "order"),
    [
        # A project with no line looks as it did: Post-FX on every visualizer
        # and no text.
        (
            [WORDS, _visualizer("layer_1"), _visualizer("layer_2")],
            [A, POST_FX_LINE, "layer_1", "layer_2"],
        ),
        (
            [_visualizer("layer_2"), WORDS, LINE, _visualizer("layer_1")],
            ["layer_2", A, POST_FX_LINE, "layer_1"],
        ),
        ([LINE, WORDS, _visualizer("layer_1")], [POST_FX_LINE, A, "layer_1"]),
        ([_visualizer("layer_1"), WORDS, LINE], ["layer_1", A, POST_FX_LINE]),
    ],
)
def test_a_project_file_gives_the_order(entries, order, tmp_path: Path) -> None:
    assert _parse_layers({"layers": entries}, tmp_path)[2] == order


@pytest.mark.parametrize(
    "order",
    [
        [A, POST_FX_LINE, "layer_1", "layer_2"],
        ["layer_2", A, POST_FX_LINE, "layer_1"],
        ["layer_2", "layer_1", A, POST_FX_LINE],
        [POST_FX_LINE, "layer_2", A, "layer_1"],
    ],
)
def test_the_order_survives_a_save(order: list[str]) -> None:
    controls = make_controls(text_layers=[text_layer(text_clip(1, 2, "x"), layer_id="text_1")])
    set_layer_order(controls.session, order)
    data = yaml.safe_load(
        yaml.safe_dump(persisted_session_payload(controls.cfg, controls.session))
    )
    ids = [key.removeprefix("text_layer:") for key in order]
    assert [entry["id"] for entry in data["layers"]] == ids
    assert _parse_layers(data, controls.cfg.paths.preset_root)[2] == order
