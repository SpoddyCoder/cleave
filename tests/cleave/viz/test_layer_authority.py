"""Session is the live authority for creative layer state; cfg.layers is bootstrap only."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from cleave.viz.session import set_layer_order
from cleave.layer_order import POST_FX_LINE
from cleave.config import LayerConfig
from cleave.config_schema.persist import persisted_session_payload
from cleave.preset_playlist import PresetPlaylist
from cleave.viz.layer import StemLayer
from cleave.viz.layer_pipeline import LayerFramePipeline
from cleave.viz.session import (
    add_layer_to_session,
    new_layer_runtime,
    session_from_cfg,
)
from cleave.viz.wiring import LayerManager
from tests.support.config import saved_layer
from tests.support.text_cards import CARD_1, add_cards, card
from tests.support.viz import make_playlist, make_test_cfg


def _playlists_for_cfg(cfg) -> dict[str, PresetPlaylist]:
    return {slot: make_playlist(slot) for slot in cfg.layers}


def test_persisted_layers_ignore_poisoned_cfg() -> None:
    cfg = make_test_cfg(("layer_1",))
    session = session_from_cfg(cfg, _playlists_for_cfg(cfg))
    runtime = session.layers["layer_1"]
    runtime.opacity_pct = 37
    runtime.blend_mode = "add"
    runtime.stem = "vocals"
    runtime.audio_gain = 0.25
    extra = new_layer_runtime(
        "layer_2",
        make_playlist("layer_2"),
        cfg.paths.preset_root,
        1.5,
    )
    add_layer_to_session(session, "layer_2", extra)
    set_layer_order(session, [POST_FX_LINE, "layer_2", "layer_1"])

    cfg.layers.clear()
    cfg.layers["layer_1"] = LayerConfig(
        preset=Path("/tmp/poisoned.milk"),
        stem="drums",
        opacity=0.01,
        blend_mode="screen",
        enabled=False,
        audio_gain=5.0,
    )
    cfg.layer_order[:] = ["layer_1"]

    payload = persisted_session_payload(cfg, session)
    assert [layer["id"] for layer in payload["layers"]] == [POST_FX_LINE, "layer_2", "layer_1"]
    layer_1 = saved_layer(payload, "layer_1")
    assert layer_1["opacity"] == 0.37
    assert layer_1["blend_mode"] == "add"
    assert layer_1["stem"] == "vocals"
    assert layer_1["audio_gain"] == 0.25
    layer_2 = saved_layer(payload, "layer_2")
    assert layer_2["stem"] == "full_mix"
    assert layer_2["audio_gain"] == 1.5


@patch("cleave.viz.layer_pipeline.apply_preset_switching")
@patch("cleave.viz.layer_pipeline.ProjectM")
def test_build_seeds_fbo_from_session_not_cfg(
    project_m: MagicMock,
    _apply_preset_switching: MagicMock,
) -> None:
    cfg = make_test_cfg(("layer_1",))
    session = session_from_cfg(cfg, _playlists_for_cfg(cfg))
    runtime = session.layers["layer_1"]
    runtime.opacity_pct = 40
    runtime.blend_mode = "add"
    runtime.enabled = False
    runtime.audio_gain = 0.5

    cfg.layers["layer_1"] = LayerConfig(
        preset=cfg.layers["layer_1"].preset,
        stem="drums",
        opacity=1.0,
        blend_mode="screen",
        enabled=True,
        audio_gain=5.0,
    )

    compositor = MagicMock(content_width=1600, content_height=900)
    fbo = MagicMock()
    compositor.create_layer_fbo.return_value = fbo
    pm = MagicMock()
    project_m.return_value = pm

    LayerFramePipeline.build(
        cfg,
        compositor,
        {slot: session.layers[slot].playlist for slot in session.layer_z_order},
        session,
        projectm_fps=30,
        preview_resolutions=False,
    )

    compositor.create_layer_fbo.assert_called_once()
    kwargs = compositor.create_layer_fbo.call_args.kwargs
    assert kwargs["opacity"] == 0.4
    assert kwargs["blend_mode"] == "add"
    assert fbo.enabled is False
    pm.set_audio_gain.assert_called_once_with(0.5)


@patch("cleave.viz.wiring.LayerFramePipeline.build_single")
@patch("cleave.viz.wiring.scan_single_layer")
def test_add_layer_save_round_trip_leaves_cfg_layers_untouched(
    scan_single_layer: MagicMock,
    build_single: MagicMock,
) -> None:
    cfg = make_test_cfg(("layer_1",))
    playlists = _playlists_for_cfg(cfg)
    session = session_from_cfg(cfg, playlists)
    cfg_layers_before = dict(cfg.layers)
    cfg_order_before = list(cfg.layer_z_order)
    existing = StemLayer(
        slot="layer_1",
        pm=MagicMock(),
        fbo=MagicMock(width=1280, height=720),
        playlist=playlists["layer_1"],
    )
    existing.fbo.width = 1280
    existing.fbo.height = 720

    playlist = PresetPlaylist(
        current_dir=Path("/tmp/presets/layer_2"),
        paths=(Path("/tmp/presets/layer_2/preset-0.milk"),),
        index=0,
    )
    scan_single_layer.return_value = playlist
    stem_layer = StemLayer(
        slot="layer_2",
        pm=MagicMock(),
        fbo=MagicMock(width=1280, height=720),
        playlist=playlist,
    )
    stem_layer.fbo.width = 1280
    stem_layer.fbo.height = 720
    build_single.return_value = stem_layer

    manager = LayerManager(
        cfg=cfg,
        session=session,
        compositor=MagicMock(content_width=1600, content_height=900),
        layers=[existing],
        layers_by_slot={"layer_1": existing},
        playlists={"layer_1": playlists["layer_1"]},
        preset_root=cfg.paths.preset_root,
        project_dir=Path("/tmp/projects/test"),
        projectm_fps=30,
        texture_paths=[],
    )
    slot = manager.add_layer("full_mix", "")

    assert slot == "layer_2"
    assert cfg.layers == cfg_layers_before
    assert list(cfg.layer_z_order) == cfg_order_before
    payload = persisted_session_payload(cfg, session)
    assert [layer["id"] for layer in payload["layers"]] == [POST_FX_LINE, "layer_1", "layer_2"]
    assert saved_layer(payload, "layer_2")["stem"] == "full_mix"


def test_view_state_reflects_session_mutation_without_block_writes() -> None:
    from dataclasses import fields, replace

    from cleave.viz.row_kinds import RowDescriptor, RowKind
    from cleave.viz.row_spec import format_row_value
    from cleave.viz.tuning_view_state import TextLayerBlock, TrackBlock
    from tests.support.viz import make_controls

    controls = make_controls(("layer_1",))
    add_cards(controls.session)
    runtime = controls.session.layers["layer_1"]
    runtime.opacity_pct = 41
    runtime.blend_mode = "add"
    edit = card(controls.session)
    edit.placement = replace(edit.placement, scale=1.5)

    view = controls.build_view_state(paused=False)
    block = view.tracks["layer_1"]
    assert block.runtime is runtime
    assert view.text.text_layer(CARD_1).layer is (
        controls.session.text.text_layers[0]
    )
    assert {field.name for field in fields(TrackBlock)} == {
        "runtime",
        "preset_dir_label",
        "preset_dir_crumbs",
        "preset_dir_position",
        "preset_dir_can_go_up",
        "preset_dir_can_go_down",
        "preset_label",
        "preset_position",
        "preset_markers",
        "preset_tags",
        "preset_blacklist",
        "preset_dir_problem",
        "preset_problem",
        "preset_list_problems",
        "stem_silent",
        "preset_list_labels",
        "preset_list_markers",
        "preset_list_tags",
        "preset_list_blacklist",
        "preset_list_clip_starts",
        "preset_list_first_times",
        "preset_empty",
        "on_screen",
        "switched_off",
        "active_preset_list_index",
        "mixer_level_pct",
        "mixer_clip_blend",
        "muted",
    }
    assert {field.name for field in fields(TextLayerBlock)} == {
        "layer",
        "group",
        "song_duration",
        "on_screen",
    }
    assert format_row_value(
        view, RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    ) == "41%"
    assert format_row_value(
        view, RowDescriptor(RowKind.TRACK_MIXER_NOTE, slot="layer_1")
    ) == "add, 41%"
    assert format_row_value(
        view,
        RowDescriptor(RowKind.TEXT_LAYER_SCALE, text_layer=CARD_1),
    ) == "150%"


def test_browsing_with_switching_on_does_not_change_the_saved_preset() -> None:
    cfg = make_test_cfg(("layer_1",))
    session = session_from_cfg(cfg, _playlists_for_cfg(cfg))
    runtime = session.layers["layer_1"]
    saved = saved_layer(persisted_session_payload(cfg, session), "layer_1")["preset"]

    runtime.preset_switching = "on"
    runtime.preset_switching_trigger = "timer"
    runtime.playlist.next()
    assert saved_layer(persisted_session_payload(cfg, session), "layer_1")["preset"] == saved

    runtime.preset_switching = "off"
    runtime.preset_switching_trigger = "off"
    browsed = saved_layer(persisted_session_payload(cfg, session), "layer_1")["preset"]
    assert browsed != saved
    assert browsed.endswith("preset-1.milk")
