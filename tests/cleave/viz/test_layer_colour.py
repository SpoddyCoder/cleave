"""A layer's own colour: its settings, saving, and the paused frame."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from cleave.config_schema.layers import _parse_colour, _persist_colour
from cleave.layer_colour import NEUTRAL_LAYER_COLOUR, LayerColour
from cleave.viz.layer_pipeline import _apply_layer_colour, _apply_plain_layer_modifiers
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import format_row_value, row_available, row_panel_label, row_spec
from tests.support.viz import make_controls

SLOT = "layer_1"
PINK = (255, 79, 216)


def _row(kind: RowKind) -> RowDescriptor:
    return RowDescriptor(kind, slot=SLOT)


def test_colour_round_trips_and_is_left_out_while_default() -> None:
    assert _persist_colour(NEUTRAL_LAYER_COLOUR) is None
    assert _parse_colour(SLOT, {}) == NEUTRAL_LAYER_COLOUR
    colour = LayerColour(hue_deg=-90, saturation_pct=150, tint=PINK, tint_amount_pct=40)
    assert _parse_colour(SLOT, {"colour": _persist_colour(colour)}) == colour


def test_colour_is_clamped_and_checked_on_load() -> None:
    colour = _parse_colour(
        SLOT, {"colour": {"hue": 900, "saturation": -5, "tint_amount": 300}}
    )
    assert colour == LayerColour(180, 0, None, 100)
    with pytest.raises(ValueError, match="layers.layer_1.colour.tint"):
        _parse_colour(SLOT, {"colour": {"tint": "pink"}})
    with pytest.raises(ValueError, match="layers.layer_1.colour.hue"):
        _parse_colour(SLOT, {"colour": {"hue": "green"}})


def test_a_tint_at_zero_or_an_amount_with_no_tint_is_neutral() -> None:
    assert LayerColour(tint=PINK, tint_amount_pct=0).neutral
    assert LayerColour(tint_amount_pct=50).neutral
    assert not LayerColour(tint=PINK).neutral


def test_rows_step_type_and_show_one_layers_colour() -> None:
    controls = make_controls((SLOT, "layer_2"))
    hue = _row(RowKind.TRACK_COLOUR_HUE)
    row_spec(hue.kind).apply_horizontal(controls, hue, True, True)
    layer = controls.session.layers[SLOT]
    assert layer.colour.hue_deg == 15
    assert controls.session.layers["layer_2"].colour == NEUTRAL_LAYER_COLOUR
    assert format_row_value(controls.build_view_state(paused=False), hue) == "+15°"
    row_spec(hue.kind).numeric.write(controls, hue, -120)
    assert layer.colour.hue_deg == -120


def test_tint_amount_waits_for_a_tint() -> None:
    controls = make_controls((SLOT,))
    layer = controls.session.layers[SLOT]
    amount, tint = _row(RowKind.TRACK_COLOUR_TINT_AMOUNT), _row(RowKind.TRACK_COLOUR_TINT)
    state = controls.build_view_state(paused=False)
    assert not row_available(state, amount)
    assert format_row_value(state, tint) == "none"
    row_spec(amount.kind).apply_horizontal(controls, amount, False, True)
    assert layer.colour == NEUTRAL_LAYER_COLOUR

    row_spec(tint.kind).colour_target(controls, tint).apply(PINK)
    state = controls.build_view_state(paused=False)
    assert row_available(state, amount)
    assert format_row_value(state, tint) == "#ff4fd8"
    row_spec(amount.kind).apply_horizontal(controls, amount, False, True)
    assert layer.colour.tint_amount_pct == 90
    row_spec(tint.kind).colour_target(controls, tint).apply(None)
    assert layer.colour.neutral


def test_the_vocals_hue_effect_reads_pitch_tint() -> None:
    def label(effect_id: str, driver: str) -> str:
        desc = RowDescriptor(
            RowKind.TRACK_EFFECT, slot=SLOT, effect_id=effect_id, driver_slug=driver
        )
        return row_panel_label(desc.kind, desc)

    assert label("hue", "pitch") == "pitch tint"
    assert label("pulse", "rms") == "pulse (rms)"


def test_changing_the_stem_keeps_the_colour() -> None:
    controls = make_controls((SLOT,))
    controls.layer_mutations.set_colour_hue(SLOT, 60)
    controls.layer_mutations.step_stem(SLOT, delta=1)
    assert controls.session.layers[SLOT].colour.hue_deg == 60


def _layer(colour: LayerColour) -> SimpleNamespace:
    return SimpleNamespace(
        slot=SLOT,
        fbo=SimpleNamespace(
            enabled=True,
            texture_id=1,
            width=8,
            height=8,
            colour=colour,
            drawn_colour=NEUTRAL_LAYER_COLOUR,
        ),
    )


def test_a_paused_layer_is_coloured_again_from_the_same_picture() -> None:
    layer, post, comp = _layer(LayerColour(hue_deg=30)), MagicMock(), MagicMock()
    assert _apply_layer_colour(layer, post, comp, drawn=True)
    assert not _apply_layer_colour(layer, post, comp, drawn=False)
    layer.fbo.colour = LayerColour(hue_deg=60)
    assert _apply_layer_colour(layer, post, comp, drawn=False)
    layer.fbo.colour = NEUTRAL_LAYER_COLOUR
    assert _apply_layer_colour(layer, post, comp, drawn=False)
    # The uncoloured picture is kept once, not taken from a coloured one.
    comp.copy_layer_to_colour_source.assert_called_once()
    assert post.apply_layer_colour.call_count == 3


def test_a_neutral_layer_costs_no_pass() -> None:
    layer, post, comp = _layer(LayerColour(tint_amount_pct=20)), MagicMock(), MagicMock()
    assert not _apply_layer_colour(layer, post, comp, drawn=True)
    assert not post.mock_calls and not comp.mock_calls


def test_presets_judged_plainly_keep_their_own_colours() -> None:
    layer = _layer(LayerColour(hue_deg=30))
    _apply_plain_layer_modifiers({SLOT: layer})
    assert layer.fbo.colour == NEUTRAL_LAYER_COLOUR
