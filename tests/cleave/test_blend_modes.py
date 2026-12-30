"""Tests for compositor blend mode registry and config parsing."""

from __future__ import annotations

from cleave.config_schema.validators import parse_blend_mode
from cleave.blend_modes import BLEND_MODES, SHADER_BLEND_MODES, is_shader_blend
from tests.support.viz import make_controls


def test_blend_modes_cycle_order() -> None:
    assert BLEND_MODES == (
        "colour",
        "screen",
        "add",
        "lighten",
        "multiply",
        "difference",
        "cover",
        "solid",
    )


def test_parse_blend_mode_accepts_all_modes() -> None:
    for mode in BLEND_MODES:
        assert parse_blend_mode("layer_1", "drums", {"blend_mode": mode}) == mode


def test_parse_blend_mode_rejects_unknown() -> None:
    try:
        parse_blend_mode("layer_1", "drums", {"blend_mode": "overlay"})
    except ValueError as exc:
        assert "blend_mode must be one of" in str(exc)
    else:
        raise AssertionError("expected ValueError for unknown blend mode")


def test_step_blend_stops_at_last_mode() -> None:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.blend_mode = "solid"

    controls.layer_mutations.step_blend("layer_1", delta=1)
    assert layer.blend_mode == "solid"


def test_step_blend_steps_backward() -> None:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.blend_mode = "add"

    controls.layer_mutations.step_blend("layer_1", delta=-1)
    assert layer.blend_mode == "screen"


def test_step_blend_recovers_from_unknown_mode() -> None:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.blend_mode = "legacy"  # type: ignore[assignment]

    controls.layer_mutations.step_blend("layer_1", delta=1)
    assert layer.blend_mode == "screen"


def test_shader_blend_modes() -> None:
    assert SHADER_BLEND_MODES == {"colour", "cover"}
    assert SHADER_BLEND_MODES <= set(BLEND_MODES)
    assert not is_shader_blend("screen")
    assert not is_shader_blend("legacy")
