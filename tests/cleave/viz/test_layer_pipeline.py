"""Unit tests for LayerFramePipeline add/remove helpers."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from cleave.preset_playlist import PresetPlaylist
from cleave.viz.layer import StemLayer
from cleave.viz.layer_pipeline import (
    PAUSED_PRESET_WARMUP_FRAMES,
    LayerFramePipeline,
    paused_preset_pending,
)
from cleave.viz.layer_preview_resolution import (
    preview_layer_size,
)
from cleave.viz.session import LayerRuntime, TuningSession
from tests.support.config import TEST_LAYER_STEMS, default_post_fx_runtime
from tests.support.config import post_fx_runtime_all_off
from tests.support.viz import make_test_cfg


def _stem_layer(slot: str, *, width: int = 1280, height: int = 720) -> StemLayer:
    current_dir = Path(f"/tmp/presets/{slot}")
    fbo = MagicMock()
    fbo.width = width
    fbo.height = height
    fbo.full_frame_width = width
    pm = MagicMock()
    pm.consume_preset_changed.return_value = False
    return StemLayer(
        slot=slot,
        pm=pm,
        fbo=fbo,
        playlist=PresetPlaylist(
            current_dir=current_dir,
            paths=(current_dir / "preset.milk",),
            index=0,
        ),
    )


def _sized_compositor(width: int, height: int) -> MagicMock:
    compositor = MagicMock()
    compositor.content_width = width
    compositor.content_height = height
    return compositor


def _session(slots: tuple[str, ...]) -> TuningSession:
    preset_root = Path("/tmp/presets")
    return TuningSession(
        layer_z_order=list(slots),
        layers={
            slot: LayerRuntime(
                playlist=PresetPlaylist(
                    current_dir=preset_root / slot,
                    paths=(preset_root / slot / "preset.milk",),
                    index=0,
                ),
                browse_floor=preset_root / slot,
                stem=TEST_LAYER_STEMS.get(slot, "drums"),
            )
            for slot in slots
        },
    )


def test_destroy_single_tears_down_gl_and_updates_collections() -> None:
    layer = _stem_layer("layer_5")
    layers = [layer]
    layers_by_slot = {"layer_5": layer}
    compositor = MagicMock()

    LayerFramePipeline.destroy_single("layer_5", layers, layers_by_slot, compositor)

    assert layers == []
    assert layers_by_slot == {}
    layer.pm.destroy.assert_called_once()
    compositor.remove_layer_fbo.assert_called_once_with("layer_5")


def test_destroy_drops_every_layer_fbo_from_the_compositor() -> None:
    first = _stem_layer("layer_1")
    second = _stem_layer("layer_2")
    second.projectm_playlist = MagicMock()
    compositor = MagicMock()

    LayerFramePipeline.destroy([first, second], compositor)

    first.pm.destroy.assert_called_once()
    second.pm.destroy.assert_called_once()
    second.projectm_playlist.destroy.assert_called_once()
    assert [c.args for c in compositor.remove_layer_fbo.call_args_list] == [
        ("layer_1",),
        ("layer_2",),
    ]


def test_resize_layer_updates_projectm_and_compositor() -> None:
    layer = _stem_layer("layer_1")
    compositor = MagicMock()

    LayerFramePipeline.resize_layer(layer, compositor, 960, 540)

    layer.pm.set_window_size.assert_called_once_with(960, 540)
    compositor.resize_layer_fbo.assert_called_once_with("layer_1", 960, 540)


def test_apply_preview_resolutions_resizes_when_size_changes() -> None:
    layer = _stem_layer("layer_1")
    base_cfg = make_test_cfg(("layer_1",))
    cfg = replace(base_cfg, editor=replace(base_cfg.editor, preview_quality="performance"))
    session = _session(("layer_1",))
    compositor = _sized_compositor(1280, 720)
    preview_w, preview_h = preview_layer_size("performance", 0, (1280, 720))

    LayerFramePipeline.apply_preview_resolutions(
        cfg, session, {"layer_1": layer}, compositor
    )

    layer.pm.set_window_size.assert_called_once_with(preview_w, preview_h)
    compositor.resize_layer_fbo.assert_called_once_with("layer_1", preview_w, preview_h)


def test_apply_preview_resolutions_skips_when_unchanged() -> None:
    base_cfg = make_test_cfg(("layer_1",))
    cfg = replace(base_cfg, editor=replace(base_cfg.editor, preview_quality="performance"))
    session = _session(("layer_1",))
    preview_w, preview_h = preview_layer_size("performance", 0, (1280, 720))
    layer = _stem_layer("layer_1", width=preview_w, height=preview_h)
    compositor = _sized_compositor(1280, 720)

    LayerFramePipeline.apply_preview_resolutions(
        cfg, session, {"layer_1": layer}, compositor
    )

    layer.pm.set_window_size.assert_not_called()
    compositor.resize_layer_fbo.assert_not_called()


@patch.object(LayerFramePipeline, "build_single")
def test_build_preview_resolutions_false_uses_render_output_size(
    build_single: MagicMock,
) -> None:
    slot = "layer_1"
    stem_layer = _stem_layer(slot)
    build_single.return_value = stem_layer
    base_cfg = make_test_cfg((slot,))
    cfg = replace(
        base_cfg,
        resolution_width=1920,
        resolution_height=1080,
        editor=replace(base_cfg.editor, preview_quality="performance"),
    )
    compositor = MagicMock()
    playlist = stem_layer.playlist

    layers, layers_by_slot = LayerFramePipeline.build(
        cfg,
        compositor,
        {slot: playlist},
        _session((slot,)),
        projectm_fps=30,
        preview_resolutions=False,
    )

    assert layers == [stem_layer]
    assert layers_by_slot == {slot: stem_layer}
    build_single.assert_called_once()
    assert build_single.call_args.kwargs["width"] == 1920
    assert build_single.call_args.kwargs["height"] == 1080
    compositor.resize_layer_fbo.assert_not_called()
    stem_layer.pm.set_window_size.assert_not_called()


@patch.object(LayerFramePipeline, "build_single")
def test_build_reports_each_layer_built(build_single: MagicMock) -> None:
    slots = ("layer_1", "layer_2", "layer_3")
    layers = {slot: _stem_layer(slot) for slot in slots}

    def build(slot: str, *_args: object, **kwargs: object) -> StemLayer:
        kwargs["on_projectm_ready"]()
        return layers[slot]

    build_single.side_effect = build
    progress: list[tuple[float, int]] = []

    LayerFramePipeline.build(
        make_test_cfg(slots),
        MagicMock(),
        {slot: layers[slot].playlist for slot in slots},
        _session(slots),
        projectm_fps=30,
        preview_resolutions=False,
        on_layer_built=lambda done, total: progress.append((done, total)),
    )

    assert progress == [(0.5, 3), (1, 3), (1.5, 3), (2, 3), (2.5, 3), (3, 3)]


def _build_one(runtime: LayerRuntime, pm: MagicMock) -> StemLayer:
    with patch("cleave.viz.layer_pipeline.ProjectM", return_value=pm):
        return LayerFramePipeline.build_single(
            "layer_1",
            runtime,
            MagicMock(),
            runtime.playlist,
            30,
            [],
            width=640,
            height=360,
            preset_root=Path("/tmp/presets"),
            on_projectm_ready=lambda: pm.load_preset.assert_not_called(),
        )


def test_build_single_loads_only_the_switching_list_preset() -> None:
    from cleave.preset_list_entry import PresetListEntry

    pm = MagicMock()
    listed = "/tmp/project/presets/listed.milk"
    runtime = replace(
        _session(("layer_1",)).layers["layer_1"],
        preset_switching="on",
        preset_switching_trigger="timer",
        preset_list=[PresetListEntry(path=listed)],
    )

    _build_one(runtime, pm)

    pm.load_preset.assert_called_once_with(Path(listed), smooth=False)


def test_build_single_loads_the_browse_preset_without_switching() -> None:
    pm = MagicMock()
    runtime = replace(
        _session(("layer_1",)).layers["layer_1"], preset_switching="off"
    )

    _build_one(runtime, pm)

    pm.load_preset.assert_called_once_with(runtime.playlist.current, smooth=False)


@patch.object(LayerFramePipeline, "build_single")
def test_build_preview_resolutions_false_uses_output_size_at_mismatched_aspect(
    build_single: MagicMock,
) -> None:
    slots = ("layer_1", "layer_2")
    layers = {slot: _stem_layer(slot) for slot in slots}
    build_single.side_effect = lambda slot, *_args, **_kwargs: layers[slot]
    base_cfg = make_test_cfg(slots)
    cfg = replace(
        base_cfg,
        resolution_width=1080,
        resolution_height=1920,
        editor=replace(base_cfg.editor, preview_quality="performance"),
    )
    compositor = MagicMock()
    playlists = {slot: layers[slot].playlist for slot in slots}

    built, by_slot = LayerFramePipeline.build(
        cfg,
        compositor,
        playlists,
        _session(slots),
        projectm_fps=30,
        preview_resolutions=False,
    )

    assert built == [layers[slot] for slot in slots]
    assert by_slot == layers
    assert build_single.call_count == 2
    for build_call in build_single.call_args_list:
        assert build_call.kwargs["width"] == 1080
        assert build_call.kwargs["height"] == 1920
    compositor.resize_layer_fbo.assert_not_called()


@patch.object(LayerFramePipeline, "apply_preview_resolutions")
@patch.object(LayerFramePipeline, "build_single")
def test_build_preview_resolutions_true_builds_at_preview_size(
    build_single: MagicMock,
    apply_preview_resolutions: MagicMock,
) -> None:
    slot = "layer_1"
    stem_layer = _stem_layer(slot)
    build_single.return_value = stem_layer
    base_cfg = make_test_cfg((slot,))
    cfg = replace(base_cfg, editor=replace(base_cfg.editor, preview_quality="performance"))
    session = _session((slot,))
    compositor = _sized_compositor(1600, 900)
    playlist = stem_layer.playlist

    LayerFramePipeline.build(
        cfg,
        compositor,
        {slot: playlist},
        session,
        projectm_fps=30,
        preview_resolutions=True,
    )

    build_single.assert_called_once()
    preview_w, preview_h = preview_layer_size("performance", 0, (1600, 900))
    assert build_single.call_args.kwargs["width"] == preview_w
    assert build_single.call_args.kwargs["height"] == preview_h
    apply_preview_resolutions.assert_called_once_with(
        cfg, session, {slot: stem_layer}, compositor
    )


def test_render_frame_applies_per_layer_highlight_rolloff_when_playing() -> None:
    layer = _stem_layer("layer_1")
    layer.fbo.enabled = True
    layer.fbo.texture_id = 11
    session = _session(("layer_1",))
    session.post_fx = default_post_fx_runtime()
    hr = session.layout.highlight_rolloff
    hr.mode = "per_layer"
    compositor = MagicMock()
    compositor.rolloff_source_texture_id.return_value = 22
    post_process = MagicMock()
    pcm_bank = MagicMock()
    pcm_bank.layer_feed.return_value = b""
    pcm_bank.channels.return_value = 2
    effect_runtime = MagicMock()
    effect_runtime.modifiers.return_value = {"layer_1": MagicMock(
        opacity=1.0, flash_alpha=0.0, bloom_strength=0.0, hue_rgb=(1, 1, 1),
        hue_mix=0.0, grit_strength=0.0, aberration_px=0.0,
    )}

    with (
        patch("cleave.viz.layer_pipeline._render_layer_fbo"),
        patch(
            "cleave.viz.layer_pipeline.pcm_max_samples_per_channel",
            return_value=2048,
        ),
    ):
        LayerFramePipeline.render_frame(
            session,
            [layer],
            {"layer_1": layer},
            pcm_bank,
            post_process,
            effect_runtime,
            None,
            1.0,
            paused=False,
            pm_time_sec=1.0,
            compositor=compositor,
        )

    compositor.copy_layer_to_rolloff_source.assert_called_once()
    post_process.apply_highlight_rolloff.assert_called_once()
    assert post_process.apply_highlight_rolloff.call_args.kwargs["source_texture_id"] == 22


def test_render_frame_skips_per_layer_highlight_rolloff_when_disabled() -> None:
    layer = _stem_layer("layer_1")
    layer.fbo.enabled = True
    layer.fbo.texture_id = 11
    session = _session(("layer_1",))
    session.post_fx = post_fx_runtime_all_off()
    session.layout.highlight_rolloff.enabled = False
    session.layout.highlight_rolloff.mode = "per_layer"
    compositor = MagicMock()
    post_process = MagicMock()
    effect_runtime = MagicMock()
    effect_runtime.modifiers.return_value = {"layer_1": MagicMock(
        opacity=1.0, flash_alpha=0.0, bloom_strength=0.0, hue_rgb=(1, 1, 1),
        hue_mix=0.0, grit_strength=0.0, aberration_px=0.0,
    )}

    with (
        patch("cleave.viz.layer_pipeline._render_layer_fbo"),
        patch(
            "cleave.viz.layer_pipeline.pcm_max_samples_per_channel",
            return_value=2048,
        ),
    ):
        LayerFramePipeline.render_frame(
            session,
            [layer],
            {"layer_1": layer},
            MagicMock(),
            post_process,
            effect_runtime,
            None,
            1.0,
            paused=False,
            pm_time_sec=1.0,
            compositor=compositor,
        )

    compositor.copy_layer_to_rolloff_source.assert_not_called()
    post_process.apply_highlight_rolloff.assert_not_called()


def test_render_frame_skips_per_layer_highlight_rolloff_under_split() -> None:
    layer = _stem_layer("layer_1")
    layer.fbo.enabled = True
    layer.fbo.texture_id = 11
    session = _session(("layer_1",))
    session.post_fx = post_fx_runtime_all_off()
    session.layout.mode = "split"
    session.layout.highlight_rolloff.mode = "per_layer"
    compositor = MagicMock()
    post_process = MagicMock()
    effect_runtime = MagicMock()
    effect_runtime.modifiers.return_value = {"layer_1": MagicMock(
        opacity=1.0, flash_alpha=0.0, bloom_strength=0.0, hue_rgb=(1, 1, 1),
        hue_mix=0.0, grit_strength=0.0, aberration_px=0.0,
    )}

    with (
        patch("cleave.viz.layer_pipeline._render_layer_fbo"),
        patch(
            "cleave.viz.layer_pipeline.pcm_max_samples_per_channel",
            return_value=2048,
        ),
    ):
        LayerFramePipeline.render_frame(
            session,
            [layer],
            {"layer_1": layer},
            MagicMock(),
            post_process,
            effect_runtime,
            None,
            1.0,
            paused=False,
            pm_time_sec=1.0,
            compositor=compositor,
        )

    compositor.copy_layer_to_rolloff_source.assert_not_called()
    post_process.apply_highlight_rolloff.assert_not_called()


def test_render_frame_paused_per_layer_uses_frozen_rolloff_source() -> None:
    layer = _stem_layer("layer_1")
    layer.fbo.enabled = True
    layer.fbo.texture_id = 11
    session = _session(("layer_1",))
    session.post_fx = default_post_fx_runtime()
    hr = session.layout.highlight_rolloff
    hr.mode = "per_layer"
    compositor = MagicMock()
    compositor.rolloff_source_texture_id.return_value = 22
    post_process = MagicMock()
    effect_runtime = MagicMock()
    effect_runtime.modifiers.return_value = {"layer_1": MagicMock(
        opacity=1.0, flash_alpha=0.0, bloom_strength=0.0, hue_rgb=(1, 1, 1),
        hue_mix=0.0, grit_strength=0.0, aberration_px=0.0,
    )}

    with patch("cleave.viz.layer_pipeline._render_layer_fbo") as render_fbo:
        LayerFramePipeline.render_frame(
            session,
            [layer],
            {"layer_1": layer},
            MagicMock(),
            post_process,
            effect_runtime,
            None,
            1.0,
            paused=True,
            pm_time_sec=1.0,
            compositor=compositor,
        )

    render_fbo.assert_not_called()
    compositor.copy_layer_to_rolloff_source.assert_not_called()
    post_process.apply_highlight_rolloff.assert_called_once()
    assert post_process.apply_highlight_rolloff.call_args.kwargs["source_texture_id"] == 22


def _plain_modifiers(*slots: str) -> MagicMock:
    effect_runtime = MagicMock()
    effect_runtime.modifiers.return_value = {
        slot: MagicMock(
            opacity=1.0, flash_alpha=0.0, bloom_strength=0.0, hue_rgb=(1, 1, 1),
            hue_mix=0.0, grit_strength=0.0, aberration_px=0.0,
        )
        for slot in slots
    }
    return effect_runtime


def test_render_frame_paused_warms_up_only_a_layer_whose_preset_changed() -> None:
    changed = _stem_layer("layer_1")
    held = _stem_layer("layer_2")
    for layer in (changed, held):
        layer.fbo.enabled = True
        layer.fbo.bloom_strength = 0.0
        layer.fbo.grit_strength = 0.0
    changed.pm.consume_preset_changed.return_value = True
    session = _session(("layer_1", "layer_2"))
    session.post_fx = post_fx_runtime_all_off()
    session.layout.highlight_rolloff.enabled = False
    pcm_bank = MagicMock()
    pcm_bank.channels.return_value = 2

    with (
        patch("cleave.viz.layer_pipeline._render_layer_fbo") as render_fbo,
        patch(
            "cleave.viz.layer_pipeline.pcm_max_samples_per_channel",
            return_value=0,
        ),
    ):
        LayerFramePipeline.render_frame(
            session,
            [changed, held],
            {"layer_1": changed, "layer_2": held},
            pcm_bank,
            MagicMock(),
            _plain_modifiers("layer_1", "layer_2"),
            None,
            30.0,
            paused=True,
            pm_time_sec=5.0,
        )

    assert render_fbo.call_count == PAUSED_PRESET_WARMUP_FRAMES
    assert {call.args[0].slot for call in render_fbo.call_args_list} == {"layer_1"}
    times = [call.args[0] for call in changed.pm.set_frame_time.call_args_list]
    assert times == sorted(times)
    assert times[-1] == 5.0
    assert pcm_bank.layer_feed.call_args_list[-1].args[2] == 30.0
    held.pm.set_frame_time.assert_not_called()
    held.pm.feed_pcm.assert_not_called()


def test_paused_preset_pending_reads_each_layer_flag() -> None:
    layers = [_stem_layer("layer_1"), _stem_layer("layer_2")]
    for layer in layers:
        layer.pm.preset_changed = False
    assert paused_preset_pending(layers) is False
    layers[1].pm.preset_changed = True
    assert paused_preset_pending(layers) is True


def test_render_frame_applies_per_layer_chroma_boost_when_playing() -> None:
    layer = _stem_layer("layer_1")
    layer.fbo.enabled = True
    layer.fbo.texture_id = 11
    session = _session(("layer_1",))
    session.post_fx = default_post_fx_runtime()
    cb = session.layout.chroma_boost
    cb.enabled = True
    cb.mode = "per_layer"
    cb.amount_pct = 30
    compositor = MagicMock()
    compositor.chroma_source_texture_id.return_value = 33
    post_process = MagicMock()
    effect_runtime = MagicMock()
    effect_runtime.modifiers.return_value = {"layer_1": MagicMock(
        opacity=1.0, flash_alpha=0.0, bloom_strength=0.0, hue_rgb=(1, 1, 1),
        hue_mix=0.0, grit_strength=0.0, aberration_px=0.0,
    )}

    with (
        patch("cleave.viz.layer_pipeline._render_layer_fbo"),
        patch(
            "cleave.viz.layer_pipeline.pcm_max_samples_per_channel",
            return_value=2048,
        ),
    ):
        LayerFramePipeline.render_frame(
            session,
            [layer],
            {"layer_1": layer},
            MagicMock(),
            post_process,
            effect_runtime,
            None,
            1.0,
            paused=False,
            pm_time_sec=1.0,
            compositor=compositor,
        )

    compositor.copy_layer_to_chroma_source.assert_called_once()
    post_process.apply_chroma_boost.assert_called_once()
    assert post_process.apply_chroma_boost.call_args.kwargs["source_texture_id"] == 33


@pytest.mark.parametrize(
    "amount_pct,mode", ((0, "stack"), (30, "split")), ids=("amount_zero", "split")
)
def test_render_frame_skips_per_layer_chroma_boost(amount_pct: int, mode: str) -> None:
    layer = _stem_layer("layer_1")
    layer.fbo.enabled = True
    session = _session(("layer_1",))
    session.post_fx = default_post_fx_runtime()
    session.layout.mode = mode
    cb = session.layout.chroma_boost
    cb.enabled = True
    cb.mode = "per_layer"
    cb.amount_pct = amount_pct
    compositor = MagicMock()
    post_process = MagicMock()
    effect_runtime = MagicMock()
    effect_runtime.modifiers.return_value = {"layer_1": MagicMock(
        opacity=1.0, flash_alpha=0.0, bloom_strength=0.0, hue_rgb=(1, 1, 1),
        hue_mix=0.0, grit_strength=0.0, aberration_px=0.0,
    )}

    with (
        patch("cleave.viz.layer_pipeline._render_layer_fbo"),
        patch(
            "cleave.viz.layer_pipeline.pcm_max_samples_per_channel",
            return_value=2048,
        ),
    ):
        LayerFramePipeline.render_frame(
            session,
            [layer],
            {"layer_1": layer},
            MagicMock(),
            post_process,
            effect_runtime,
            None,
            1.0,
            paused=False,
            pm_time_sec=1.0,
            compositor=compositor,
        )

    compositor.copy_layer_to_chroma_source.assert_not_called()
    post_process.apply_chroma_boost.assert_not_called()



def test_layer_bloom_and_aberration_scale_to_output_pixels() -> None:
    from cleave.gl_post_process import BLOOM_BLUR_RADIUS
    from cleave.viz.layer_pipeline import _apply_layer_bloom, _apply_layer_grit

    layer = _stem_layer("layer_1", width=960, height=540)
    layer.fbo.bloom_strength = 0.5
    layer.fbo.grit_strength = 0.2
    layer.fbo.aberration_px = 4.0
    post = MagicMock()

    _apply_layer_bloom(layer, post, 1920)
    _apply_layer_grit(layer, post, 1920)

    assert post.apply_bloom.call_args.kwargs["blur_radius"] == BLOOM_BLUR_RADIUS / 2
    assert post.apply_grit.call_args.args[4] == 2.0

    post.reset_mock()
    _apply_layer_bloom(layer, post, 960)
    _apply_layer_grit(layer, post, 960)
    assert post.apply_bloom.call_args.kwargs["blur_radius"] == BLOOM_BLUR_RADIUS
    assert post.apply_grit.call_args.args[4] == 4.0


def test_render_frame_draws_every_layer_then_runs_post_passes_in_one_batch() -> None:
    slots = ("layer_1", "layer_2")
    layers = [_stem_layer(slot) for slot in slots]
    for index, layer in enumerate(layers):
        layer.fbo.enabled = True
        layer.fbo.texture_id = 11 + index
        layer.fbo.bloom_strength = 0.5
    session = _session(slots)
    session.post_fx = default_post_fx_runtime()
    events: list[str] = []
    post_process = MagicMock()
    post_process.batch.return_value.__enter__.side_effect = lambda: events.append(
        "batch"
    )
    post_process.batch.return_value.__exit__.side_effect = lambda *a: events.append(
        "end"
    )
    post_process.apply_bloom.side_effect = lambda tex, *a, **k: events.append(
        f"bloom {tex}"
    )
    pcm_bank = MagicMock()
    pcm_bank.layer_feed.return_value = b""
    pcm_bank.channels.return_value = 2
    effect_runtime = MagicMock()
    effect_runtime.modifiers.return_value = {
        slot: MagicMock(
            opacity=1.0, flash_alpha=0.0, bloom_strength=0.5, hue_rgb=(1, 1, 1),
            hue_mix=0.0, grit_strength=0.0, aberration_px=0.0,
        )
        for slot in slots
    }

    with (
        patch(
            "cleave.viz.layer_pipeline._render_layer_fbo",
            side_effect=lambda layer, _pm: events.append(f"draw {layer.slot}"),
        ),
        patch(
            "cleave.viz.layer_pipeline.pcm_max_samples_per_channel",
            return_value=2048,
        ),
    ):
        LayerFramePipeline.render_frame(
            session,
            layers,
            {layer.slot: layer for layer in layers},
            pcm_bank,
            post_process,
            effect_runtime,
            None,
            1.0,
            paused=False,
            pm_time_sec=1.0,
            compositor=MagicMock(),
        )

    assert events == [
        "draw layer_1",
        "draw layer_2",
        "batch",
        "bloom 11",
        "bloom 12",
        "end",
    ]


def test_render_frame_toasts_in_curation_and_a_failed_load_last() -> None:
    from cleave.projectm import PROJECTM_LOG_LEVEL_ERROR, PresetLoadFailure, ProjectMLogLine

    layer = _stem_layer("layer_1")
    layer.pm.drain_preset_failures.return_value = [
        PresetLoadFailure(filename="/p/bad.milk", message="[PerFrameContext] Could not compile")
    ]
    layer.pm.drain_log_lines.return_value = [
        ProjectMLogLine(PROJECTM_LOG_LEVEL_ERROR, "[PerFrameContext] Could not compile")
    ]
    session = _session(("layer_1",))
    session.settings.editor_mode = "preset_curation"
    effect_runtime = MagicMock()
    effect_runtime.modifiers.return_value = {"layer_1": MagicMock(
        opacity=1.0, flash_alpha=0.0, bloom_strength=0.0, hue_rgb=(1, 1, 1),
        hue_mix=0.0, grit_strength=0.0, aberration_px=0.0,
    )}
    pcm_bank = MagicMock()
    pcm_bank.layer_feed.return_value = b""
    pcm_bank.channels.return_value = 2
    toasts: list[str] = []
    with (
        patch("cleave.viz.layer_pipeline._render_layer_fbo"),
        patch("cleave.viz.layer_pipeline.pcm_max_samples_per_channel", return_value=2048),
    ):
        LayerFramePipeline.render_frame(
            session, [layer], {"layer_1": layer}, pcm_bank, MagicMock(),
            effect_runtime, None, 1.0, paused=False, pm_time_sec=1.0,
            compositor=MagicMock(), on_panel_notification=toasts.append,
        )
    # Curation shows projectM's toasts too; the failure is the one left showing.
    assert toasts[-1] == "Visualizer 1: Failed to load bad.milk: Could not compile"
    assert any(toast.startswith("Visualizer 1: projectM: ") for toast in toasts)

    session.settings.editor_mode = "visualizer"
    toasts.clear()
    session.preset_failure_notify_tracker.last_notify.clear()
    with (
        patch("cleave.viz.layer_pipeline._render_layer_fbo"),
        patch("cleave.viz.layer_pipeline.pcm_max_samples_per_channel", return_value=2048),
    ):
        LayerFramePipeline.render_frame(
            session, [layer], {"layer_1": layer}, pcm_bank, MagicMock(),
            effect_runtime, None, 1.0, paused=False, pm_time_sec=1.0,
            compositor=MagicMock(), on_panel_notification=toasts.append,
        )
    assert toasts[-1] == "Visualizer 1: Failed to load bad.milk: Could not compile"


def test_borrowed_layer_hears_the_full_mix_and_drops_its_look() -> None:
    from cleave.viz.layer_pipeline import _feed_layer_pcm, apply_effect_modifiers
    from cleave.viz.session import LayerAudition

    session = _session(("layer_1", "layer_2"))
    runtime = session.layers["layer_1"]
    runtime.stem = "drums"
    runtime.mix_blend_pct = 40
    runtime.opacity_pct = 10
    layer = _stem_layer("layer_1")
    layer.fbo.enabled = True
    bank = MagicMock()
    bank.channels.return_value = 1
    with patch(
        "cleave.viz.layer_pipeline.pcm_max_samples_per_channel", return_value=0
    ):
        _feed_layer_pcm(layer, session, bank, 1.0)
        assert bank.layer_feed.call_args.args[:2] == ("drums", 40)
        session.audition = LayerAudition("layer_1")
        _feed_layer_pcm(layer, session, bank, 1.0)
        assert bank.layer_feed.call_args.args[:2] == ("drums", 40)
        session.audition = LayerAudition("layer_1", borrowed=True)
        _feed_layer_pcm(layer, session, bank, 1.0)
        assert bank.layer_feed.call_args.args[:2] == ("full_mix", 0)
        assert runtime.stem == "drums"
    effects = MagicMock()
    apply_effect_modifiers(session, {"layer_1": layer}, effects, None, 1.0)
    effects.modifiers.assert_not_called()
    assert layer.fbo.opacity == 1.0
    assert layer.fbo.blend_mode == "screen"


def test_layer_feed_is_the_untouched_window_at_the_playhead() -> None:
    """projectM hears the song as it is: one full window, never compressed."""
    from cleave.stem_pcm import StemPcmBank
    from cleave.viz.layer_pipeline import _feed_layer_pcm

    left = np.arange(44100, dtype=np.float32)
    song = np.column_stack((left, -left)).ravel()
    bank = StemPcmBank(
        project_dir=Path("/tmp/test-project"),
        duration_sec=1.0,
        _pcm={"drums": song},
        _channels={"drums": 2},
    )
    session = _session(("layer_1",))
    session.layers["layer_1"].stem = "drums"
    session.layers["layer_1"].mix_blend_pct = 0
    layer = _stem_layer("layer_1")
    with patch(
        "cleave.viz.layer_pipeline.pcm_max_samples_per_channel", return_value=576
    ):
        _feed_layer_pcm(layer, session, bank, 0.5)
    fed = layer.pm.feed_pcm.call_args
    np.testing.assert_array_equal(fed.args[0], song[22050 * 2 : (22050 + 576) * 2])
    assert fed.kwargs["channels"] == 2
