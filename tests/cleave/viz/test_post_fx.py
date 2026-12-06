"""Tests for live render post-FX fade."""

from __future__ import annotations

import pytest

from cleave.easing import fade_alpha
from cleave.viz.post_fx import (
    apply_chroma_boost_rgb,
    chroma_boost_active,
    compress_highlight_luminance,
    effective_hdr_compositing,
    highlight_rolloff_active,
    live_frame_fade_alpha,
)
from cleave.viz.session import default_layout_runtime
from tests.support.config import default_post_fx_runtime

HIGHLIGHT_ROLLOFF_CURVES = ("rolloff", "smoothstep", "aces_fit")


def test_live_frame_fade_alpha_enabled() -> None:
    fade = default_post_fx_runtime().fade
    alpha = live_frame_fade_alpha(15.0, 100.0, fade, enabled=True, solo=False)
    assert alpha == fade_alpha(15.0, 100.0, 30.0, 4.0)
    alpha_out = live_frame_fade_alpha(98.0, 100.0, fade, enabled=True, solo=False)
    assert alpha_out == fade_alpha(98.0, 100.0, 30.0, 4.0)


def test_live_frame_fade_alpha_disabled() -> None:
    fade = default_post_fx_runtime().fade
    assert (
        live_frame_fade_alpha(0.0, 100.0, fade, enabled=False, solo=False)
        == 1.0
    )


def test_live_frame_fade_alpha_solo() -> None:
    fade = default_post_fx_runtime().fade
    assert live_frame_fade_alpha(0.0, 100.0, fade, enabled=True, solo=True) == 1.0


def test_highlight_rolloff_active_only_while_stacked() -> None:
    layout = default_layout_runtime()
    layout.highlight_rolloff.mode = "composite"
    assert highlight_rolloff_active(layout) is True
    layout.mode = "split"
    assert highlight_rolloff_active(layout) is False
    layout.mode = "stack"
    layout.highlight_rolloff.enabled = False
    assert highlight_rolloff_active(layout) is False


def test_compress_highlight_luminance_below_threshold() -> None:
    assert compress_highlight_luminance(0.5, 0.78, 0.65, 0.7, 0.4) == 0.5


def test_compress_highlight_luminance_reduces_bright_highlights() -> None:
    compressed = compress_highlight_luminance(0.95, 0.78, 0.65, 1.0, 0.4)
    assert compressed < 0.95
    assert compressed >= 0.65


def test_compress_highlight_luminance_full_strength_maps_white_to_ceiling() -> None:
    result = compress_highlight_luminance(1.0, 0.78, 0.65, 1.0, 0.4)
    assert abs(result - 0.65) < 0.01


def test_compress_highlight_luminance_strength_above_100_more_aggressive() -> None:
    at_100 = compress_highlight_luminance(1.0, 0.78, 0.65, 1.0, 0.4)
    at_200 = compress_highlight_luminance(1.0, 0.78, 0.65, 2.0, 0.4)
    assert at_200 <= at_100


def test_compress_highlight_luminance_ceiling_clamped_to_threshold() -> None:
    result = compress_highlight_luminance(1.0, 0.78, 0.90, 1.0, 0.4)
    assert result <= 0.78


@pytest.mark.parametrize("curve", HIGHLIGHT_ROLLOFF_CURVES)
def test_compress_highlight_luminance_reduces_bright_highlights_per_curve(
    curve: str,
) -> None:
    compressed = compress_highlight_luminance(0.95, 0.78, 0.65, 1.0, 0.4, curve=curve)
    assert compressed < 0.95
    assert compressed >= 0.65


@pytest.mark.parametrize("curve", HIGHLIGHT_ROLLOFF_CURVES)
def test_compress_highlight_luminance_full_strength_maps_white_to_ceiling_per_curve(
    curve: str,
) -> None:
    result = compress_highlight_luminance(1.0, 0.78, 0.65, 1.0, 0.4, curve=curve)
    assert abs(result - 0.65) < 0.01


def test_compress_highlight_luminance_curves_differ_at_same_inputs() -> None:
    results = {
        curve: compress_highlight_luminance(0.9, 0.78, 0.65, 1.0, 0.0, curve=curve)
        for curve in HIGHLIGHT_ROLLOFF_CURVES
    }
    assert len(set(results.values())) == len(HIGHLIGHT_ROLLOFF_CURVES)


def _screen_stack(
    layer_rgbs: tuple[tuple[float, float, float], ...],
    *,
    clamp: bool,
) -> tuple[float, float, float]:
    """Simulate screen compositing: out = src + dst * (1 - src) per channel."""
    dst = [0.0, 0.0, 0.0]
    for src in layer_rgbs:
        out = [src[i] + dst[i] * (1.0 - src[i]) for i in range(3)]
        if clamp:
            out = [max(0.0, min(1.0, c)) for c in out]
        dst = out
    return (dst[0], dst[1], dst[2])


def _channel_spread(rgb: tuple[float, float, float]) -> float:
    return max(rgb) - min(rgb)


_BRIGHT_STACK_LAYERS = (
    (1.5, 0.4, 0.2),
    (0.3, 1.3, 0.2),
    (0.2, 0.3, 1.5),
)


def test_screen_stack_8bit_clamps_chroma_reference() -> None:
    rgb = _screen_stack(_BRIGHT_STACK_LAYERS, clamp=True)
    assert rgb == pytest.approx((1.0, 1.0, 1.0), abs=1e-6)
    assert _channel_spread(rgb) == pytest.approx(0.0, abs=1e-6)


def test_screen_stack_float_retains_chroma_reference() -> None:
    rgb = _screen_stack(_BRIGHT_STACK_LAYERS, clamp=False)
    assert _channel_spread(rgb) > 0.1
    assert max(rgb) > 1.0


def test_apply_highlight_rolloff_rgb_display_shoulder_on_hot_hdr() -> None:
    import numpy as np

    from cleave.viz.post_fx import (
        DISPLAY_SHOULDER_CEILING,
        DISPLAY_SHOULDER_CURVE,
        DISPLAY_SHOULDER_SOFTNESS,
        DISPLAY_SHOULDER_STRENGTH,
        DISPLAY_SHOULDER_THRESHOLD,
        apply_highlight_rolloff_rgb,
    )

    hot_hdr = (1.05, 1.0, 0.95)
    rgb = np.array([[hot_hdr]], dtype=np.float32)
    out = apply_highlight_rolloff_rgb(
        rgb,
        DISPLAY_SHOULDER_THRESHOLD,
        DISPLAY_SHOULDER_CEILING,
        DISPLAY_SHOULDER_STRENGTH,
        DISPLAY_SHOULDER_SOFTNESS,
        DISPLAY_SHOULDER_CURVE,
    )
    pixel = tuple(out[0, 0])
    assert max(hot_hdr) > 1.0
    assert max(pixel) < 1.0
    assert _channel_spread(pixel) > 0.0


def _oklab_of_display(rgb):
    import numpy as np

    from cleave.viz.post_fx import linear_to_oklab

    return linear_to_oklab(np.asarray(rgb, dtype=np.float64) ** 2.2)


def test_highlight_rolloff_leaves_pixels_under_the_threshold_alone() -> None:
    import numpy as np

    from cleave.viz.post_fx import apply_highlight_rolloff_rgb

    rgb = np.array([[[0.5, 0.4, 0.3], [0.2, 0.6, 0.1]]], dtype=np.float32)
    out = apply_highlight_rolloff_rgb(rgb, 0.78, 0.65, 0.7, 0.4)
    assert np.allclose(out, rgb)


def test_highlight_rolloff_brings_grey_down_by_the_luma_curve() -> None:
    import numpy as np

    from cleave.viz.post_fx import apply_highlight_rolloff_rgb

    for level in (1.0, 0.9):
        rgb = np.array([[[level, level, level]]], dtype=np.float32)
        out = apply_highlight_rolloff_rgb(rgb, 0.78, 0.65, 0.7, 0.4)
        expected = compress_highlight_luminance(level, 0.78, 0.65, 0.7, 0.4)
        assert np.allclose(out[0, 0], expected, atol=1e-4)


def test_highlight_rolloff_keeps_hue_and_colour_as_it_darkens() -> None:
    import numpy as np

    from cleave.viz.post_fx import apply_highlight_rolloff_rgb

    bright = np.array([[[1.0, 0.85, 0.45]]], dtype=np.float32)
    lum = float(bright[0, 0] @ np.array([0.2126, 0.7152, 0.0722]))
    ratio = compress_highlight_luminance(lum, 0.78, 0.65, 1.0, 0.4) / lum
    out = apply_highlight_rolloff_rgb(bright, 0.78, 0.65, 1.0, 0.4)

    assert np.all((out >= 0.0) & (out <= 1.0))
    before = _oklab_of_display(bright[0, 0])
    after = _oklab_of_display(out[0, 0])
    # Darker, same hue, and at least the chroma it had.
    assert after[0] < before[0]
    assert np.arctan2(after[2], after[1]) == pytest.approx(
        np.arctan2(before[2], before[1]), abs=0.02
    )
    assert np.hypot(after[1], after[2]) >= np.hypot(before[1], before[2]) - 1e-3
    # Scaling the RGB, as the rolloff once did, loses chroma with the light.
    scaled = _oklab_of_display(bright[0, 0] * ratio)
    assert np.hypot(after[1], after[2]) > np.hypot(scaled[1], scaled[2])


def test_highlight_rolloff_gives_up_chroma_only_to_stay_on_screen() -> None:
    import numpy as np

    from cleave.viz.post_fx import fit_gamut, oklab_to_linear

    lab = np.array([[0.7, 0.4, 0.0]])  # far more red than the screen shows
    assert np.any(oklab_to_linear(lab) < 0.0)
    fitted = fit_gamut(lab)
    assert np.all((fitted >= -1e-3) & (fitted <= 1.0 + 1e-3))
    in_gamut = np.array([[0.7, 0.05, 0.0]])
    assert np.allclose(fit_gamut(in_gamut), oklab_to_linear(in_gamut))


def test_chroma_boost_active_only_while_stacked() -> None:
    layout = default_layout_runtime()
    layout.chroma_boost.enabled = True
    layout.chroma_boost.amount_pct = 25
    assert chroma_boost_active(layout) is True
    layout.mode = "split"
    assert chroma_boost_active(layout) is False
    layout.mode = "stack"
    layout.chroma_boost.enabled = False
    assert chroma_boost_active(layout) is False
    layout.chroma_boost.enabled = True
    layout.chroma_boost.amount_pct = 0
    assert chroma_boost_active(layout) is False


def test_apply_chroma_boost_rgb_saturation_increases_spread() -> None:
    import numpy as np

    rgb = np.array([[[0.4, 0.5, 0.6]]], dtype=np.float32)
    out = apply_chroma_boost_rgb(rgb, 50, "saturation")
    spread_in = float(np.max(rgb) - np.min(rgb))
    spread_out = float(np.max(out) - np.min(out))
    assert spread_out > spread_in


def test_apply_chroma_boost_rgb_vibrance_spares_saturated_pixels() -> None:
    import numpy as np

    saturated = np.array([[[1.0, 0.1, 0.1]]], dtype=np.float32)
    saturated_sat = apply_chroma_boost_rgb(saturated, 50, "saturation")
    saturated_vib = apply_chroma_boost_rgb(saturated, 50, "vibrance")

    saturated_sat_delta = float(np.abs(saturated_sat - saturated).sum())
    saturated_vib_delta = float(np.abs(saturated_vib - saturated).sum())
    assert saturated_vib_delta < saturated_sat_delta


def test_effective_hdr_compositing_only_while_guards_live_outside_curation() -> None:
    layout = default_layout_runtime()
    assert effective_hdr_compositing(True, "visualizer", layout) is True
    assert effective_hdr_compositing(True, "preset_curation", layout) is False
    assert effective_hdr_compositing(False, "visualizer", layout) is False
    layout.mode = "split"
    assert effective_hdr_compositing(True, "visualizer", layout) is False
    layout.mode = "stack"
    layout.washout_guards = False
    assert effective_hdr_compositing(True, "visualizer", layout) is False


def test_washout_guards_switch_gates_rolloff_and_chroma_boost() -> None:
    layout = default_layout_runtime()
    layout.highlight_rolloff.enabled = True
    layout.chroma_boost.enabled = True
    layout.chroma_boost.amount_pct = 25
    assert highlight_rolloff_active(layout) is True
    assert chroma_boost_active(layout) is True
    layout.washout_guards = False
    assert highlight_rolloff_active(layout) is False
    assert chroma_boost_active(layout) is False
    # Each guard keeps its own switch.
    assert layout.highlight_rolloff.enabled is True
    assert layout.chroma_boost.enabled is True



def test_child_switches_gate_their_passes() -> None:
    from cleave.viz.post_fx import live_frame_fade_alpha

    pp = default_post_fx_runtime()
    assert live_frame_fade_alpha(0.0, 100.0, pp.fade, enabled=True, solo=False) < 1.0
    pp.fade.enabled = False
    assert live_frame_fade_alpha(0.0, 100.0, pp.fade, enabled=True, solo=False) == 1.0


def test_post_fx_bloom_gated_by_its_switch_strength_and_solo() -> None:
    from cleave.viz.post_fx import post_fx_bloom_active

    pp = default_post_fx_runtime()
    assert post_fx_bloom_active(pp.bloom, enabled=True, solo=False) is False
    pp.bloom.enabled = True
    assert post_fx_bloom_active(pp.bloom, enabled=True, solo=False) is True
    assert post_fx_bloom_active(pp.bloom, enabled=False, solo=False) is False
    assert post_fx_bloom_active(pp.bloom, enabled=True, solo=True) is False
    pp.bloom.strength_pct = 0
    assert post_fx_bloom_active(pp.bloom, enabled=True, solo=False) is False


def test_bloom_radius_follows_frame_height() -> None:
    from cleave.viz.post_fx import bloom_radius_px

    assert bloom_radius_px(3.0, 1080) == pytest.approx(32.4)
    assert bloom_radius_px(3.0, 2160) == pytest.approx(2 * bloom_radius_px(3.0, 1080))


def test_bloom_downsample_keeps_small_glows_finer() -> None:
    from cleave.gl_post_process import (
        BLOOM_DOWNSAMPLE_COARSE,
        BLOOM_DOWNSAMPLE_FINE,
        bloom_downsample,
    )

    assert bloom_downsample(4.0) == BLOOM_DOWNSAMPLE_FINE
    assert bloom_downsample(32.0) == BLOOM_DOWNSAMPLE_COARSE


def test_post_fx_mirror_gated_by_its_switch_and_solo() -> None:
    from cleave.viz.post_fx import post_fx_mirror_active

    pp = default_post_fx_runtime()
    assert post_fx_mirror_active(pp.mirror, enabled=True, solo=False) is False
    pp.mirror.enabled = True
    assert post_fx_mirror_active(pp.mirror, enabled=True, solo=False) is True
    assert post_fx_mirror_active(pp.mirror, enabled=False, solo=False) is False
    assert post_fx_mirror_active(pp.mirror, enabled=True, solo=True) is False


def test_mirror_angle_follows_rotation_and_spin_over_song_time() -> None:
    import math

    from cleave.viz.post_fx import mirror_angle_rad

    mirror = default_post_fx_runtime().mirror
    mirror.rotation_deg = 90
    assert mirror_angle_rad(mirror, 5.0) == pytest.approx(math.pi / 2)
    mirror.spin_deg_per_sec = -30
    assert mirror_angle_rad(mirror, 4.0) == pytest.approx(math.radians(330))
    mirror.spin_deg_per_sec = 90
    assert mirror_angle_rad(mirror, 3.0) == pytest.approx(0.0)


def test_post_fx_colour_gated_by_its_switch_neutral_and_solo() -> None:
    from cleave.viz.post_fx import post_fx_colour_active

    pp = default_post_fx_runtime()
    pp.colour.enabled = True
    # Switched on but neutral: nothing to do.
    assert post_fx_colour_active(pp.colour, enabled=True, solo=False) is False
    pp.colour.saturation_pct = 80
    assert post_fx_colour_active(pp.colour, enabled=True, solo=False) is True
    assert post_fx_colour_active(pp.colour, enabled=False, solo=False) is False
    assert post_fx_colour_active(pp.colour, enabled=True, solo=True) is False
    pp.colour.enabled = False
    assert post_fx_colour_active(pp.colour, enabled=True, solo=False) is False


def test_colour_shader_values_are_identity_when_neutral() -> None:
    from cleave.viz.post_fx import colour_shader_values

    values = colour_shader_values(default_post_fx_runtime().colour)
    assert values == {
        "white_balance": (1.0, 1.0, 1.0),
        "lift": 0.0,
        "gamma_exp": 1.0,
        "gain": 1.0,
        "exposure": 1.0,
        "contrast": 1.0,
        "hue_rad": 0.0,
        "saturation": 1.0,
    }


def test_colour_shader_values_span_a_stop_each_way() -> None:
    import math

    from cleave.viz.post_fx import colour_shader_values

    colour = default_post_fx_runtime().colour
    colour.brightness_pct = 100
    colour.contrast_pct = -100
    colour.midtones_pct = 100
    colour.hue_deg = -90
    colour.temperature_pct = 50
    values = colour_shader_values(colour)
    assert values["exposure"] == pytest.approx(2.0)
    assert values["contrast"] == pytest.approx(0.5)
    # Raising midtones lowers the power, brightening them.
    assert values["gamma_exp"] == pytest.approx(0.5)
    assert values["hue_rad"] == pytest.approx(-math.pi / 2)
    r, g, b = values["white_balance"]
    assert r > 1.0 and g == 1.0 and b < 1.0
