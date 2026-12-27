"""Tests for live preview layer resolution from preview quality and z-order."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from cleave.config import CleaveConfig, LayerConfig, PathsConfig, EditorConfig
from cleave.config_schema.layers import DEFAULT_LAYER_SLOTS
from cleave.viz.layer_preview_resolution import (
    LIVE_CONTENT_MIN_WIDTH,
    LIVE_CONTENT_WIDTH_STEP,
    PLACED_CANVAS_MIN_PIXELS,
    PREVIEW_MIN_VIZ_SCALE,
    canvas_sizes_for_session,
    layer_canvas_size,
    live_content_size,
    preview_layer_size,
)
from cleave.placement import Placement
from cleave.viz.session import LayerRuntime, TuningSession
from cleave.user_config import user_config_path
from tests.support.config import TEST_LAYER_STEMS
from tests.support.viz import make_playlist


def _layer_cfg(*, slot: str = "layer_1") -> LayerConfig:
    return LayerConfig(
        preset=Path(f"/tmp/presets/{slot}/preset.milk"),
        stem=TEST_LAYER_STEMS[slot],
    )


BASE = (1280, 720)


def _editor(preview_quality: str = "balanced") -> EditorConfig:
    return EditorConfig(preview_quality=preview_quality)  # type: ignore[arg-type]


def _session(
    slots: tuple[str, ...] = ("layer_1", "layer_2", "layer_3", "layer_4"),
    *,
    size: tuple[int, int] = BASE,
) -> TuningSession:
    preset_root = Path("/tmp/presets")
    session = TuningSession(
        layer_z_order=list(slots),
        layers={
            slot: LayerRuntime(
                playlist=make_playlist(slot),
                browse_floor=preset_root / slot,
                stem=TEST_LAYER_STEMS[slot],
            )
            for slot in slots
        },
    )
    session.project.resolution.width, session.project.resolution.height = size
    return session


def _cfg(
    *,
    preview_quality: str = "balanced",
    slots: tuple[str, ...] = ("layer_1", "layer_2", "layer_3", "layer_4"),
) -> CleaveConfig:
    preset_root = Path("/tmp/presets")
    layers = {
        slot: _layer_cfg(slot=slot)
        for slot in DEFAULT_LAYER_SLOTS
    }
    return CleaveConfig(
        paths=PathsConfig(preset_root=preset_root, texture_paths=()),
        layers=layers,
        layer_z_order=list(slots),
        editor=_editor(preview_quality),
        resolution_width=BASE[0],
        resolution_height=BASE[1],
        config_path=Path("/tmp/test/cleave.config.yaml"),
        user_config_path=user_config_path(),
    )


@pytest.mark.parametrize(
    ("preview_quality", "z_index", "expected"),
    [
        ("full-quality", 0, (1280, 720)),
        ("full-quality", 3, (1280, 720)),
        ("balanced", 0, (1280, 720)),
        ("balanced", 1, (1088, 612)),
        ("balanced", 2, (896, 504)),
        ("balanced", 3, (704, 396)),
        ("balanced", 4, (512, 288)),
        ("performance", 0, (960, 540)),
        ("performance", 1, (704, 396)),
        ("performance", 2, (512, 288)),
        ("performance", 3, (384, 216)),
        ("ultra-performance", 0, (640, 360)),
        ("ultra-performance", 1, (448, 252)),
        ("ultra-performance", 2, (320, 180)),
        ("ultra-performance", 3, (320, 180)),
    ],
)
def test_preview_layer_size_table_scales(
    preview_quality: str,
    z_index: int,
    expected: tuple[int, int],
) -> None:
    size = preview_layer_size(
        preview_quality,  # type: ignore[arg-type]
        z_index,
        BASE,
    )
    assert size == expected


def test_balanced_floor_boundary_index_5_uses_base_floor() -> None:
    base = (1920, 1080)
    size = preview_layer_size("balanced", 5, base)
    min_w = round(base[0] * PREVIEW_MIN_VIZ_SCALE)
    min_h = round(base[1] * PREVIEW_MIN_VIZ_SCALE)
    assert size == (min_w, min_h)


def test_performance_floor_boundary_index_4_uses_base_floor() -> None:
    base = (1920, 1080)
    size = preview_layer_size("performance", 4, base)
    min_w = round(base[0] * PREVIEW_MIN_VIZ_SCALE)
    min_h = round(base[1] * PREVIEW_MIN_VIZ_SCALE)
    assert size == (min_w, min_h)


def test_ultra_performance_floor_boundary_index_3_uses_base_floor() -> None:
    base = (1920, 1080)
    size = preview_layer_size("ultra-performance", 3, base)
    min_w = round(base[0] * PREVIEW_MIN_VIZ_SCALE)
    min_h = round(base[1] * PREVIEW_MIN_VIZ_SCALE)
    assert size == (min_w, min_h)


def test_floor_clamp_preserves_base_aspect() -> None:
    base = (1920, 1080)
    size = preview_layer_size("balanced", 5, base)
    min_w = round(base[0] * PREVIEW_MIN_VIZ_SCALE)
    assert size[0] == min_w
    assert size[0] / size[1] == pytest.approx(
        base[0] / base[1], rel=0.02
    )


def test_full_quality_returns_base_size() -> None:
    assert preview_layer_size("full-quality", 0, (1600, 900)) == (1600, 900)


def test_canvas_sizes_for_session_keys_slots_with_z_order_indices() -> None:
    cfg = _cfg(preview_quality="balanced")
    session = _session(("layer_2", "layer_1"))
    sizes = canvas_sizes_for_session(cfg.editor.preview_quality, session, BASE)

    assert set(sizes) == {"layer_2", "layer_1"}
    assert sizes["layer_2"] == preview_layer_size("balanced", 0, BASE)
    assert sizes["layer_1"] == preview_layer_size("balanced", 1, BASE)


def test_canvas_sizes_for_session_scale_from_passed_base() -> None:
    cfg = _cfg(preview_quality="full-quality")
    session = _session(("layer_1",), size=(1080, 1920))
    assert canvas_sizes_for_session(cfg.editor.preview_quality, session, (540, 960))["layer_1"] == (
        540,
        960,
    )


def test_canvas_sizes_for_session_follows_cfg_preview_quality() -> None:
    cfg = replace(_cfg(), editor=_editor("performance"))
    session = _session(("layer_1",))
    sizes = canvas_sizes_for_session(cfg.editor.preview_quality, session, (1280, 720))
    assert sizes["layer_1"] == (960, 540)


def test_output_quality_returns_base_size_for_every_layer() -> None:
    assert preview_layer_size("output", 0, (1600, 900)) == (1600, 900)
    assert preview_layer_size("output", 5, (1600, 900)) == (1600, 900)


def test_live_content_size_fits_width_limited_rect() -> None:
    size = live_content_size((3840, 2160), (1600, 1200), "full-quality")
    assert size == (1600, 900)


def test_live_content_size_fits_height_limited_rect() -> None:
    # 16:9 inside a tall-ish rect limited by height: 900 * 16 / 9 = 1600.
    size = live_content_size((3840, 2160), (2400, 900), "full-quality")
    assert size == (1600, 900)


def test_live_content_size_rounds_width_up_to_step() -> None:
    width, height = live_content_size((3840, 2160), (1601, 2000), "full-quality")
    assert width == 1664
    assert width % LIVE_CONTENT_WIDTH_STEP == 0
    assert height == round(1664 * 2160 / 3840)


def test_live_content_size_keeps_project_aspect() -> None:
    width, height = live_content_size((1080, 1920), (1700, 700), "balanced")
    assert width % LIVE_CONTENT_WIDTH_STEP == 0
    assert width / height == pytest.approx(1080 / 1920, rel=0.01)
    assert height >= 700


def test_live_content_size_never_exceeds_project() -> None:
    assert live_content_size((1280, 720), (5120, 1440), "full-quality") == (
        1280,
        720,
    )


def test_live_content_size_floor() -> None:
    width, _height = live_content_size((3840, 2160), (40, 30), "full-quality")
    assert width == LIVE_CONTENT_MIN_WIDTH


def test_live_content_size_output_and_unknown_draw_use_project() -> None:
    assert live_content_size((3840, 2160), (1600, 900), "output") == (3840, 2160)
    assert live_content_size((3840, 2160), None, "full-quality") == (3840, 2160)



QUARTER = Placement(0.2, 0.2, 0.25, 0.25)


def test_a_placed_canvas_is_the_box_in_pixels() -> None:
    assert layer_canvas_size("output", 0, (1920, 1080), QUARTER) == (480, 270)
    assert layer_canvas_size("output", 0, (3840, 2160), QUARTER) == (960, 540)


def test_a_placed_layer_skips_the_scale_for_lower_layers() -> None:
    box = Placement(0.5, 0.5, 0.5, 0.5)
    base = (1920, 1080)
    assert layer_canvas_size("balanced", 4, base, box) == (960, 540)
    assert layer_canvas_size("full-quality", 4, base, box) == (960, 540)
    assert layer_canvas_size("performance", 0, base, box) == (720, 405)
    assert layer_canvas_size("ultra-performance", 0, base, box) == (480, 270)


@pytest.mark.parametrize("size", [(0.05, 0.05), (1.0, 0.05), (0.05, 1.0)])
def test_a_small_box_renders_at_the_minimum_and_keeps_its_shape(
    size: tuple[float, float],
) -> None:
    box = Placement(0.5, 0.5, *size)
    width, height = layer_canvas_size("output", 0, (640, 360), box)
    assert width * height == pytest.approx(PLACED_CANVAS_MIN_PIXELS, rel=0.03)
    assert width / height == pytest.approx((640 * size[0]) / (360 * size[1]), rel=0.04)


def test_canvas_sizes_follow_each_layers_placement() -> None:
    session = _session(("layer_1", "layer_2"))
    session.layout.mode = "stack"
    session.layers["layer_1"].placement = QUARTER
    full = canvas_sizes_for_session("output", session, (1920, 1080))
    assert full == {"layer_1": (1920, 1080), "layer_2": (1920, 1080)}
    session.layers["layer_1"].placed = True
    placed = canvas_sizes_for_session("output", session, (1920, 1080))
    assert placed == {"layer_1": (480, 270), "layer_2": (1920, 1080)}
