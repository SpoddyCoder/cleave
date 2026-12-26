"""Tests for shared content-frame finish."""

from __future__ import annotations

import math

from unittest.mock import MagicMock, patch

import pytest

from cleave.output_encoding import OutputEncoding
from cleave.viz.frame_finish import _composite_one_overlay_card, finish_content_frame
from cleave.viz.session import default_layout_runtime
from tests.support.config import default_post_fx_runtime
from tests.support.config import post_fx_runtime_all_off


def _make_core() -> MagicMock:
    core = MagicMock()
    core.seed.session.borrowed_slot = None
    core.seed.width = 1280
    core.seed.height = 720
    core.seed.duration_sec = 60.0
    core.seed.session.layout = default_layout_runtime()
    core.compositor.content_texture_id = 42
    core.compositor.content_width = 1280
    core.compositor.content_height = 720
    core.compositor.content_fbo_id = 99
    return core


def test_overlay_card_layout_uses_output_size() -> None:
    core = _make_core()
    core.compositor.content_width = 540
    core.compositor.content_height = 960
    card_cfg = MagicMock()

    with (
        patch("cleave.viz.frame_finish.live_overlay_alpha", return_value=1.0),
        patch("cleave.viz.frame_finish.composite_overlay_with_alpha") as composite,
    ):
        _composite_one_overlay_card(
            core,
            1.0,
            card_cfg=card_cfg,
            enabled=True,
            overlay_preview=False,
            panel_cache=None,
            song_duration=60.0,
            output_size=(1080, 1920),
        )

    composite.assert_called_once()
    assert composite.call_args.args[3:5] == (1080, 1920)


def test_finish_content_frame_applies_highlight_rolloff_when_active() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    hr = core.seed.session.layout.highlight_rolloff
    hr.mode = "composite"
    hr.curve = "rolloff"
    hr.threshold_pct = 80
    hr.ceiling_pct = 60
    hr.strength_pct = 65
    hr.softness_pct = 35

    with (
        patch("cleave.viz.frame_finish.apply_display_transform") as transform,
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0)

    transform.assert_called_once_with(core.post_process, 42, 1280, 720)
    core.post_process.apply_highlight_rolloff.assert_called_once_with(
        42,
        1280,
        720,
        0.8,
        0.6,
        0.65,
        0.35,
        0,
    )


def test_finish_content_frame_passes_highlight_rolloff_curve_index() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    hr = core.seed.session.layout.highlight_rolloff
    hr.mode = "composite"
    hr.curve = "aces_fit"

    with (
        patch("cleave.viz.frame_finish.apply_display_transform"),
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0)

    core.post_process.apply_highlight_rolloff.assert_called_once()
    assert core.post_process.apply_highlight_rolloff.call_args.args[-1] == 2


def test_finish_content_frame_rolloff_ignores_post_fx_solo() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    core.seed.session.layout.highlight_rolloff.mode = "composite"

    with (
        patch("cleave.viz.frame_finish.apply_display_transform"),
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0, post_fx_solo=True)

    core.post_process.apply_highlight_rolloff.assert_called_once()


def test_finish_content_frame_skips_highlight_rolloff_when_disabled() -> None:
    core = _make_core()
    core.seed.session.post_fx = post_fx_runtime_all_off()
    core.seed.session.layout.highlight_rolloff.mode = "composite"
    core.seed.session.layout.highlight_rolloff.enabled = False

    with (
        patch("cleave.viz.frame_finish.apply_display_transform"),
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0)

    core.post_process.apply_highlight_rolloff.assert_not_called()


def test_finish_content_frame_call_order_rolloff_fade_overlay_present() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    core.seed.session.layout.highlight_rolloff.mode = "composite"
    call_order: list[str] = []

    core.post_process.apply_highlight_rolloff.side_effect = (
        lambda *_a, **_k: call_order.append("highlight_rolloff")
    )
    core.compositor.apply_frame_fade.side_effect = (
        lambda *_a, **_k: call_order.append("frame_fade")
    )
    core.compositor.present_content.side_effect = (
        lambda: call_order.append("present_content")
    )

    with (
        patch("cleave.viz.frame_finish.apply_display_transform"),
        patch(
            "cleave.viz.frame_finish._composite_overlay",
            side_effect=lambda *_a, **_k: call_order.append("overlay"),
        ),
    ):
        finish_content_frame(core, 1.0)

    assert call_order == [
        "highlight_rolloff",
        "frame_fade",
        "overlay",
        "present_content",
    ]


def test_finish_content_frame_applies_chroma_boost_when_active() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    cb = core.seed.session.layout.chroma_boost
    cb.enabled = True
    cb.mode = "composite"
    cb.variant = "vibrance"
    cb.amount_pct = 40

    with (
        patch("cleave.viz.frame_finish.apply_display_transform"),
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0)

    core.post_process.apply_chroma_boost.assert_called_once_with(
        42,
        1280,
        720,
        40,
        1,
    )


def test_finish_content_frame_skips_chroma_boost_when_disabled() -> None:
    core = _make_core()
    core.seed.session.post_fx = post_fx_runtime_all_off()
    core.seed.session.layout.chroma_boost.enabled = False
    core.seed.session.layout.chroma_boost.mode = "composite"
    core.seed.session.layout.chroma_boost.amount_pct = 25

    with (
        patch("cleave.viz.frame_finish.apply_display_transform"),
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0)

    core.post_process.apply_chroma_boost.assert_not_called()


def test_finish_content_frame_skips_every_guard_while_washout_guards_are_off() -> None:
    core = _make_core()
    core.seed.session.settings.editor_mode = "visualizer"
    core.seed.session.post_fx = post_fx_runtime_all_off()
    layout = core.seed.session.layout
    layout.washout_guards = False
    layout.highlight_rolloff.enabled = True
    layout.highlight_rolloff.mode = "composite"
    layout.chroma_boost.enabled = True
    layout.chroma_boost.mode = "composite"
    layout.chroma_boost.amount_pct = 25

    with (
        patch("cleave.viz.frame_finish.apply_display_transform") as transform,
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0)

    transform.assert_called_once_with(core.post_process, 42, 1280, 720)
    core.post_process.apply_highlight_rolloff.assert_not_called()
    core.post_process.apply_chroma_boost.assert_not_called()


def test_finish_content_frame_call_order_rolloff_chroma_fade_overlay_present() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    core.seed.session.layout.highlight_rolloff.mode = "composite"
    core.seed.session.layout.chroma_boost.enabled = True
    core.seed.session.layout.chroma_boost.amount_pct = 25
    call_order: list[str] = []

    core.post_process.apply_highlight_rolloff.side_effect = (
        lambda *_a, **_k: call_order.append("highlight_rolloff")
    )
    core.post_process.apply_chroma_boost.side_effect = (
        lambda *_a, **_k: call_order.append("chroma_boost")
    )
    core.compositor.apply_frame_fade.side_effect = (
        lambda *_a, **_k: call_order.append("frame_fade")
    )
    core.compositor.present_content.side_effect = (
        lambda: call_order.append("present_content")
    )

    with (
        patch("cleave.viz.frame_finish.apply_display_transform"),
        patch(
            "cleave.viz.frame_finish._composite_overlay",
            side_effect=lambda *_a, **_k: call_order.append("overlay"),
        ),
    ):
        finish_content_frame(core, 1.0)

    assert call_order == [
        "highlight_rolloff",
        "chroma_boost",
        "frame_fade",
        "overlay",
        "present_content",
    ]


def test_finish_content_frame_skips_composite_rolloff_when_per_layer() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    hr = core.seed.session.layout.highlight_rolloff
    hr.mode = "per_layer"

    with (
        patch("cleave.viz.frame_finish.apply_display_transform"),
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0)

    core.post_process.apply_highlight_rolloff.assert_not_called()


def test_finish_content_frame_applies_display_transform_without_rolloff() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    core.seed.session.layout.highlight_rolloff.mode = "off"

    with (
        patch("cleave.viz.frame_finish.apply_display_transform") as transform,
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0)

    transform.assert_called_once_with(core.post_process, 42, 1280, 720)
    core.post_process.apply_highlight_rolloff.assert_not_called()


def test_finish_content_frame_display_transform_then_rolloff_then_dither() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    core.seed.session.layout.highlight_rolloff.mode = "composite"
    call_order: list[str] = []

    with (
        patch(
            "cleave.viz.frame_finish.apply_display_transform",
            side_effect=lambda *_a, **_k: call_order.append("display_transform"),
        ),
        patch(
            "cleave.viz.frame_finish._composite_overlay",
            side_effect=lambda *_a, **_k: call_order.append("overlay"),
        ),
    ):
        core.post_process.apply_highlight_rolloff.side_effect = (
            lambda *_a, **_k: call_order.append("highlight_rolloff")
        )
        core.compositor.apply_frame_fade.side_effect = (
            lambda *_a, **_k: call_order.append("frame_fade")
        )
        core.post_process.apply_output_dither.side_effect = (
            lambda *_a, **_k: call_order.append("output_dither")
        )
        core.compositor.present_content.side_effect = (
            lambda: call_order.append("present_content")
        )
        finish_content_frame(core, 1.0)

    assert call_order == [
        "display_transform",
        "highlight_rolloff",
        "frame_fade",
        "output_dither",
        "overlay",
        "present_content",
    ]


def test_finish_content_frame_dithers_the_content_frame() -> None:
    core = _make_core()
    core.seed.session.post_fx = post_fx_runtime_all_off()

    with (
        patch("cleave.viz.frame_finish.apply_display_transform"),
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0)

    core.post_process.apply_output_dither.assert_called_once_with(
        42, 1280, 720, bits=8
    )


def test_finish_content_frame_dithers_10bit_renders_at_10bit_steps() -> None:
    core = _make_core()
    core.seed.session.post_fx = post_fx_runtime_all_off()

    with (
        patch("cleave.viz.frame_finish.apply_display_transform"),
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0, output=OutputEncoding(bits=10))

    core.post_process.apply_output_dither.assert_called_once_with(
        42, 1280, 720, bits=10
    )


def test_finish_content_frame_skips_stack_passes_under_split() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    core.seed.session.layout.mode = "split"
    core.seed.session.layout.highlight_rolloff.mode = "composite"
    cb = core.seed.session.layout.chroma_boost
    cb.enabled = True
    cb.mode = "composite"
    cb.amount_pct = 40

    with (
        patch("cleave.viz.frame_finish.apply_display_transform") as transform,
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0)

    transform.assert_called_once_with(core.post_process, 42, 1280, 720)
    core.post_process.apply_highlight_rolloff.assert_not_called()
    core.post_process.apply_chroma_boost.assert_not_called()


def test_finish_content_frame_display_transform_with_every_effect_off() -> None:
    core = _make_core()
    core.seed.session.post_fx = post_fx_runtime_all_off()
    core.seed.session.layout.highlight_rolloff.enabled = False

    with (
        patch("cleave.viz.frame_finish.apply_display_transform") as transform,
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0)

    transform.assert_called_once_with(core.post_process, 42, 1280, 720)
    core.post_process.apply_highlight_rolloff.assert_not_called()


def test_finish_content_frame_post_fx_solo_still_applies_display_transform() -> None:
    """Post-FX solo leaves the Stack passes running: they are not Post-FX."""
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    core.seed.session.layout.highlight_rolloff.mode = "composite"
    cb = core.seed.session.layout.chroma_boost
    cb.enabled = True
    cb.mode = "composite"
    cb.amount_pct = 40

    with (
        patch("cleave.viz.frame_finish.apply_display_transform") as transform,
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0, post_fx_solo=True)

    transform.assert_called_once_with(core.post_process, 42, 1280, 720)
    core.post_process.apply_highlight_rolloff.assert_called_once()
    core.post_process.apply_chroma_boost.assert_called_once()


def test_finish_content_frame_skips_render_sections_in_curation() -> None:
    from cleave.viz.frame_finish import _composite_overlay

    core = _make_core()
    core.seed.session.settings.editor_mode = "preset_curation"
    core.seed.session.overlays.opening_card.enabled = True
    core.seed.session.post_fx = default_post_fx_runtime()
    core.seed.session.layout.highlight_rolloff.mode = "composite"
    core.seed.session.layout.chroma_boost.mode = "composite"
    core.seed.session.layout.chroma_boost.amount_pct = 40
    core.seed.session.post_fx.fade.fade_in.end = 2.0
    core.seed.session.post_fx.fade.fade_out.start = 2.0

    with (
        patch("cleave.viz.frame_finish.apply_display_transform") as transform,
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0)

    transform.assert_called_once_with(core.post_process, 42, 1280, 720)
    core.post_process.apply_highlight_rolloff.assert_not_called()
    core.post_process.apply_chroma_boost.assert_not_called()
    core.compositor.apply_frame_fade.assert_called_once_with(1.0)

    with (
        patch(
            "cleave.viz.frame_finish.resolve_overlay_configs",
            return_value=(MagicMock(), MagicMock()),
        ),
        patch(
            "cleave.viz.frame_finish.live_overlay_alpha",
            return_value=0.0,
        ) as alpha,
        patch("cleave.viz.frame_finish.composite_overlay_with_alpha"),
    ):
        _composite_overlay(
            core,
            1.0,
            core.seed.session,
            overlay_preview=False,
            panel_cache=None,
            song_duration=core.seed.duration_sec,
        )
    assert alpha.call_count == 2
    assert all(call.kwargs["enabled"] is False for call in alpha.call_args_list)


def test_finish_content_frame_skips_bloom_while_off() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()

    with patch("cleave.viz.frame_finish._composite_overlay"):
        finish_content_frame(core, 1.0)

    core.post_process.apply_post_fx_bloom.assert_not_called()


def test_finish_content_frame_blooms_before_fade() -> None:
    core = _make_core()
    pp = default_post_fx_runtime()
    pp.bloom.enabled = True
    pp.bloom.threshold_pct = 70
    pp.bloom.radius_pct = 2.0
    pp.bloom.strength_pct = 80
    pp.bloom.blend = "add"
    core.seed.session.post_fx = pp
    call_order: list[str] = []
    core.post_process.apply_post_fx_bloom.side_effect = (
        lambda *_a, **_k: call_order.append("bloom")
    )
    core.compositor.apply_frame_fade.side_effect = (
        lambda *_a, **_k: call_order.append("frame_fade")
    )

    with patch("cleave.viz.frame_finish._composite_overlay"):
        finish_content_frame(core, 1.0)

    assert call_order == ["bloom", "frame_fade"]
    call = core.post_process.apply_post_fx_bloom.call_args
    assert call.args == (42, 1280, 720)
    assert call.kwargs["threshold"] == pytest.approx(0.7)
    assert call.kwargs["radius_px"] == pytest.approx(14.4)
    assert call.kwargs["strength"] == pytest.approx(0.8)
    assert call.kwargs["blend"] == 1


def test_finish_content_frame_skips_bloom_in_post_fx_solo() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    core.seed.session.post_fx.bloom.enabled = True

    with patch("cleave.viz.frame_finish._composite_overlay"):
        finish_content_frame(core, 1.0, post_fx_solo=True)

    core.post_process.apply_post_fx_bloom.assert_not_called()


def test_finish_content_frame_skips_mirror_while_off() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()

    with patch("cleave.viz.frame_finish._composite_overlay"):
        finish_content_frame(core, 1.0)

    core.post_process.apply_post_fx_mirror.assert_not_called()


def test_finish_content_frame_mirrors_before_bloom() -> None:
    core = _make_core()
    pp = default_post_fx_runtime()
    pp.mirror.enabled = True
    pp.mirror.mode = "kaleidoscope"
    pp.mirror.segments = 8
    pp.mirror.rotation_deg = 30
    pp.mirror.spin_deg_per_sec = 10
    pp.mirror.zoom_pct = 150
    pp.bloom.enabled = True
    core.seed.session.post_fx = pp
    call_order: list[str] = []
    core.post_process.apply_post_fx_mirror.side_effect = (
        lambda *_a, **_k: call_order.append("mirror")
    )
    core.post_process.apply_post_fx_bloom.side_effect = (
        lambda *_a, **_k: call_order.append("bloom")
    )

    with patch("cleave.viz.frame_finish._composite_overlay"):
        finish_content_frame(core, 2.0)

    assert call_order == ["mirror", "bloom"]
    call = core.post_process.apply_post_fx_mirror.call_args
    assert call.args == (42, 1280, 720)
    assert call.kwargs["mode"] == 3
    assert call.kwargs["segments"] == 8
    assert call.kwargs["angle_rad"] == pytest.approx(math.radians(50))
    assert call.kwargs["zoom"] == pytest.approx(1.5)


def test_finish_content_frame_skips_mirror_in_post_fx_solo() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    core.seed.session.post_fx.mirror.enabled = True

    with patch("cleave.viz.frame_finish._composite_overlay"):
        finish_content_frame(core, 1.0, post_fx_solo=True)

    core.post_process.apply_post_fx_mirror.assert_not_called()


def test_finish_content_frame_skips_colour_while_off() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    core.seed.session.post_fx.colour.saturation_pct = 50

    with patch("cleave.viz.frame_finish._composite_overlay"):
        finish_content_frame(core, 1.0)

    core.post_process.apply_post_fx_colour.assert_not_called()


def test_finish_content_frame_grades_colour_after_bloom() -> None:
    core = _make_core()
    pp = default_post_fx_runtime()
    pp.bloom.enabled = True
    pp.colour.enabled = True
    pp.colour.saturation_pct = 50
    pp.colour.brightness_pct = 100
    core.seed.session.post_fx = pp
    call_order: list[str] = []
    core.post_process.apply_post_fx_bloom.side_effect = (
        lambda *_a, **_k: call_order.append("bloom")
    )
    core.post_process.apply_post_fx_colour.side_effect = (
        lambda *_a, **_k: call_order.append("colour")
    )

    with patch("cleave.viz.frame_finish._composite_overlay"):
        finish_content_frame(core, 1.0)

    assert call_order == ["bloom", "colour"]
    call = core.post_process.apply_post_fx_colour.call_args
    assert call.args == (42, 1280, 720)
    assert call.kwargs["saturation"] == pytest.approx(0.5)
    assert call.kwargs["exposure"] == pytest.approx(2.0)


def test_finish_content_frame_skips_colour_in_post_fx_solo() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()
    core.seed.session.post_fx.colour.enabled = True
    core.seed.session.post_fx.colour.hue_deg = 90

    with patch("cleave.viz.frame_finish._composite_overlay"):
        finish_content_frame(core, 1.0, post_fx_solo=True)

    core.post_process.apply_post_fx_colour.assert_not_called()


def _record_finish_order(core: MagicMock, output: OutputEncoding | None) -> list[str]:
    call_order: list[str] = []
    core.compositor.apply_frame_fade.side_effect = (
        lambda *_a, **_k: call_order.append("frame_fade")
    )
    core.post_process.apply_output_dither.side_effect = (
        lambda *_a, bits, **_k: call_order.append(f"dither{bits}")
    )
    core.post_process.apply_hdr_encode.side_effect = (
        lambda *_a, **_k: call_order.append("hdr_encode")
    )
    core.compositor.present_content.side_effect = (
        lambda: call_order.append("present_content")
    )
    kwargs = {} if output is None else {"output": output}
    with (
        patch(
            "cleave.viz.frame_finish.apply_display_transform",
            side_effect=lambda *_a, **_k: call_order.append("display_transform"),
        ),
        patch(
            "cleave.viz.frame_finish._composite_overlay",
            side_effect=lambda *_a, **_k: call_order.append("overlay"),
        ),
    ):
        finish_content_frame(core, 1.0, **kwargs)
    return call_order


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        (None, ["display_transform", "frame_fade", "dither8", "overlay"]),
        (
            OutputEncoding(bits=10),
            ["display_transform", "frame_fade", "dither10", "overlay"],
        ),
        (
            OutputEncoding(bits=10, transfer="pq"),
            ["display_transform", "frame_fade", "overlay", "hdr_encode", "dither10"],
        ),
        (
            OutputEncoding(bits=10, transfer="hlg"),
            ["display_transform", "frame_fade", "overlay", "hdr_encode", "dither10"],
        ),
    ],
)
def test_finish_content_frame_pass_order_per_output_encoding(
    output: OutputEncoding | None, expected: list[str]
) -> None:
    core = _make_core()
    core.seed.session.post_fx = post_fx_runtime_all_off()

    assert _record_finish_order(core, output) == [*expected, "present_content"]


def test_live_finish_never_runs_the_hdr_passes() -> None:
    core = _make_core()
    core.seed.session.post_fx = default_post_fx_runtime()

    with (
        patch("cleave.viz.frame_finish.apply_display_transform") as transform,
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0)

    transform.assert_called_once_with(core.post_process, 42, 1280, 720)
    core.post_process.apply_hdr_encode.assert_not_called()


def test_hdr_finish_scales_the_display_transform_to_the_peak() -> None:
    core = _make_core()
    core.seed.session.post_fx = post_fx_runtime_all_off()
    output = OutputEncoding(bits=10, transfer="pq", peak_nits=1000, sdr_white_nits=203)

    with (
        patch("cleave.viz.frame_finish.apply_display_transform") as transform,
        patch("cleave.viz.frame_finish._composite_overlay"),
    ):
        finish_content_frame(core, 1.0, output=output)

    transform.assert_called_once_with(
        core.post_process, 42, 1280, 720, white=output.display_white
    )
    assert output.display_white == pytest.approx((1000 / 203) ** (1 / 2.2))
    core.post_process.apply_hdr_encode.assert_called_once_with(42, 1280, 720, output)


def test_borrowed_layer_draws_plainly() -> None:
    from cleave.viz.editor_mode_controls import render_sections_active, stack_layout_active
    from cleave.viz.session import LayerAudition, TuningSession

    session = TuningSession(layer_z_order=[])
    assert render_sections_active(session) and stack_layout_active(session)
    session.audition = LayerAudition("layer_1")
    assert render_sections_active(session) and stack_layout_active(session)
    session.audition = LayerAudition("layer_1", borrowed=True)
    assert not render_sections_active(session)
    assert not stack_layout_active(session)
