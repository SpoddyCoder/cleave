"""Tests for Cleave config snapshot writing."""

from __future__ import annotations

import tempfile
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from cleave.config import (
    CleaveConfig,
    LayerConfig,
    PathsConfig,
    RenderOverlayAnimationConfig,
    RenderOverlayBackgroundConfig,
    RenderOverlayBorderConfig,
    RenderConfig,
    RenderOverlayCardConfig,
    RenderOverlayClosingAnimationConfig,
    RenderOverlaysConfig,
    RenderOverlayTextBlockConfig,
    RenderPostFxConfig,
    EditorConfig,
    _parse_layers,
    load_config,
)
from cleave.config_schema.descriptors import (
    ParseCtx,
)
from cleave.config_schema.editor import (
    DEFAULT_FULL_MIX_AUDIO_GAIN,
    DEFAULT_STEM_AUDIO_GAIN,
)
from cleave.config_schema.layers import (
    DEFAULT_LAYER_SLOTS,
    template_layer_entry,
)
from cleave.config_schema.render import parse_render_section
from cleave.config_schema.timeline import parse_timeline_section
from cleave.paths import resource_dir
from cleave.project import AudioGainSettings, write_manifest
from cleave.preset_list_entry import PresetListEntry
from tests.support.config import (
    TEST_LAYER_STEMS,
    default_post_fx_config,
    default_post_fx_runtime,
    layer_configs,
    layer_runtimes,
    make_preset_dirs,
    slot_for_stem,
    write_minimal_config,
)
from tests.support.overlay_cards import text_track
from cleave.placement import CardPlacement
from cleave.config_snapshot import (
    persisted_session_payload,
    persisted_session_signature,
    write_session_snapshot,
)
from cleave.stems import FOUR_STEM_NAMES
from cleave.preset_playlist import playlist_at_dir
from cleave.text_tracks import TextClip
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.session import (
    LayerRuntime,
    OverlayAnimationRuntime,
    OverlayClosingAnimationRuntime,
    OverlaysRuntime,
    ProjectRuntime,
    TuningSession,
    default_overlay_card_runtime,
    overlays_runtime_from_cfg,
    session_from_cfg,
)


def _minimal_snapshot_session(
    root: Path, config_path: Path
) -> tuple[CleaveConfig, TuningSession]:
    preset_root = root / "presets"
    make_preset_dirs(preset_root)
    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=preset_root, texture_paths=(root / "tex",)),
        layers={
            slot: LayerConfig(
                preset=preset_root / TEST_LAYER_STEMS[slot] / "anchor.milk",
                stem=TEST_LAYER_STEMS[slot],
            )
            for slot in DEFAULT_LAYER_SLOTS
        },
        editor=EditorConfig(),
        config_path=config_path,
        user_config_path=root / "user-config.yaml",
    )
    session = TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        layers={
            slot: LayerRuntime(
                stem=TEST_LAYER_STEMS[slot],
                playlist=playlist_at_dir(
                    preset_root / TEST_LAYER_STEMS[slot], index=0
                ),
                browse_floor=preset_root / TEST_LAYER_STEMS[slot],
            )
            for slot in DEFAULT_LAYER_SLOTS
        },
    )
    return cfg, session


def test_write_session_snapshot_omits_paths_when_source_has_none(
    tmp_path: Path,
) -> None:
    config_path = tmp_path / "cleave.config.yaml"
    config_path.write_text("layers: {}\n", encoding="utf-8")
    cfg, session = _minimal_snapshot_session(tmp_path, config_path)

    out_path = tmp_path / "snapshot.yaml"
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    assert "paths" not in data


def test_write_session_snapshot_includes_paths_when_source_has_paths(
    tmp_path: Path,
) -> None:
    preset_root = tmp_path / "presets"
    texture_path = tmp_path / "textures"
    texture_path.mkdir()
    make_preset_dirs(preset_root)

    source_paths = {
        "preset_root": str(preset_root),
        "texture_paths": [str(texture_path)],
    }
    config_path = tmp_path / "cleave.config.yaml"
    config_path.write_text(
        yaml.safe_dump({"layers": {}, "paths": source_paths}),
        encoding="utf-8",
    )
    cfg, session = _minimal_snapshot_session(tmp_path, config_path)

    out_path = tmp_path / "snapshot.yaml"
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    assert data["paths"] == source_paths


def test_write_session_snapshot_omits_editor_section(
    tmp_path: Path,
) -> None:
    config_path = tmp_path / "cleave.config.yaml"
    config_path.write_text("layers: {}\n", encoding="utf-8")
    cfg, session = _minimal_snapshot_session(tmp_path, config_path)
    cfg = CleaveConfig(
        paths=cfg.paths,
        layers=cfg.layers,
        editor=EditorConfig(
            preview_quality="performance",
        ),
        config_path=cfg.config_path,
        user_config_path=cfg.user_config_path,
    )

    out_path = tmp_path / "snapshot.yaml"
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    assert "editor" not in data


def test_write_session_snapshot_includes_locked() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        preset_root = root / "presets"
        make_preset_dirs(preset_root)

        config_path = root / "cleave.config.yaml"
        config_path.write_text("layers: {}\n")

        cfg = CleaveConfig(
            paths=PathsConfig(preset_root=preset_root, texture_paths=(root / "tex",)),
            layers={
                slot: LayerConfig(
                preset=preset_root / TEST_LAYER_STEMS[slot] / "anchor.milk",
                stem=TEST_LAYER_STEMS[slot],
            )
            for slot in DEFAULT_LAYER_SLOTS
            },
            editor=EditorConfig(),
            config_path=config_path,
            user_config_path=root / "user-config.yaml",
        )

        session = TuningSession(
            layer_z_order=list(DEFAULT_LAYER_SLOTS),
            layers={
                slot: LayerRuntime(
                    stem=TEST_LAYER_STEMS[slot],
                    playlist=playlist_at_dir(
                        preset_root / TEST_LAYER_STEMS[slot], index=0
                    ),
                    browse_floor=preset_root / TEST_LAYER_STEMS[slot],
                    locked=(slot == "layer_2"),
                )
                for slot in DEFAULT_LAYER_SLOTS
            },
        )

        out_path = root / "snapshot.yaml"
        write_session_snapshot(out_path, cfg=cfg, session=session)

        data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
        assert data["layers"]["layer_2"]["locked"] is True
        for slot in DEFAULT_LAYER_SLOTS:
            if slot != "layer_2":
                assert data["layers"][slot]["locked"] is False


def test_write_session_snapshot_sparse_effects() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        preset_root = root / "presets"
        make_preset_dirs(preset_root)

        config_path = root / "cleave.config.yaml"
        config_path.write_text("layers: {}\n")

        cfg = CleaveConfig(
            paths=PathsConfig(preset_root=preset_root, texture_paths=(root / "tex",)),
            layers={
                slot: LayerConfig(
                preset=preset_root / TEST_LAYER_STEMS[slot] / "anchor.milk",
                stem=TEST_LAYER_STEMS[slot],
            )
            for slot in DEFAULT_LAYER_SLOTS
            },
            editor=EditorConfig(),
            config_path=config_path,
            user_config_path=root / "user-config.yaml",
        )

        session = TuningSession(
            layer_z_order=list(DEFAULT_LAYER_SLOTS),
            layers={
                slot: LayerRuntime(
                    stem=TEST_LAYER_STEMS[slot],
                    playlist=playlist_at_dir(
                        preset_root / TEST_LAYER_STEMS[slot], index=0
                    ),
                    browse_floor=preset_root / TEST_LAYER_STEMS[slot],
                    effects={"pulse": {"onset": 60}} if slot == "layer_1" else {},
                )
                for slot in DEFAULT_LAYER_SLOTS
            },
        )

        out_path = root / "snapshot.yaml"
        write_session_snapshot(out_path, cfg=cfg, session=session)

        data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
        assert data["layers"]["layer_1"]["effects"] == {"pulse": {"onset": 60}}
        assert "effects" not in data["layers"]["layer_2"]


def test_write_session_snapshot_sparse_all_effect_types() -> None:
    """Non-zero effect keys persist; zero drivers and empty effect groups are omitted."""
    session_effects: dict[str, dict[str, dict[str, int]]] = {
        "layer_1": {
            "pulse": {"onset": 35},
            "flash": {"onset": 15},
            "grit": {"onset": 10},
        },
        "layer_2": {
            "pulse": {"sub_bass": 40, "mid_bass": 0},
            "flash": {"sub_bass": 10},
            "grit": {"sub_bass": 5},
        },
        "layer_3": {
            "pulse": {"rms": 45},
            "hue": {"pitch": 25},
            "flash": {"rms": 10},
            "grit": {"rms": 0},
        },
        "layer_4": {
            "pulse": {"centroid": 30},
            "flash": {"centroid": 0},
            "grit": {"centroid": 5},
        },
    }
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        preset_root = root / "presets"
        make_preset_dirs(preset_root)

        config_path = root / "cleave.config.yaml"
        config_path.write_text("layers: {}\n")

        cfg = CleaveConfig(
            paths=PathsConfig(preset_root=preset_root, texture_paths=(root / "tex",)),
            layers={
                slot: LayerConfig(
                preset=preset_root / TEST_LAYER_STEMS[slot] / "anchor.milk",
                stem=TEST_LAYER_STEMS[slot],
            )
            for slot in DEFAULT_LAYER_SLOTS
            },
            editor=EditorConfig(),
            config_path=config_path,
            user_config_path=root / "user-config.yaml",
        )

        session = TuningSession(
            layer_z_order=list(DEFAULT_LAYER_SLOTS),
            layers={
                slot: LayerRuntime(
                    stem=TEST_LAYER_STEMS[slot],
                    playlist=playlist_at_dir(
                        preset_root / TEST_LAYER_STEMS[slot], index=0
                    ),
                    browse_floor=preset_root / TEST_LAYER_STEMS[slot],
                    effects=session_effects[slot],
                )
                for slot in DEFAULT_LAYER_SLOTS
            },
        )

        out_path = root / "snapshot.yaml"
        write_session_snapshot(out_path, cfg=cfg, session=session)

        data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
        assert data["layers"]["layer_1"]["effects"] == session_effects["layer_1"]
        assert data["layers"]["layer_2"]["effects"] == {
            "pulse": {"sub_bass": 40},
            "flash": {"sub_bass": 10},
            "grit": {"sub_bass": 5},
        }
        assert data["layers"]["layer_3"]["effects"] == {
            "pulse": {"rms": 45},
            "hue": {"pitch": 25},
            "flash": {"rms": 10},
        }
        assert data["layers"]["layer_4"]["effects"] == {
            "pulse": {"centroid": 30},
            "grit": {"centroid": 5},
        }

        round_trip, _ = _parse_layers({"layers": data["layers"]}, preset_root)
        assert round_trip["layer_1"].effects == session_effects["layer_1"]
        assert round_trip["layer_2"].effects["pulse"] == {"sub_bass": 40}
        assert round_trip["layer_3"].effects["hue"] == {"pitch": 25}


def _stem_for_snapshot_slot(slot: str) -> str:
    return TEST_LAYER_STEMS.get(slot, "full_mix")


def _snapshot_round_trip_layer_count(layer_count: int) -> None:
    slots = [f"layer_{i}" for i in range(1, layer_count + 1)]
    session_order = list(reversed(slots))
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        preset_root = root / "presets"
        make_preset_dirs(preset_root)

        config_path = root / "cleave.config.yaml"
        config_path.write_text("layers: {}\n")

        cfg = CleaveConfig(
            paths=PathsConfig(preset_root=preset_root, texture_paths=(root / "tex",)),
            layers={
                slot: LayerConfig(
                    preset=preset_root
                    / _stem_for_snapshot_slot(slot)
                    / "anchor.milk",
                    stem=_stem_for_snapshot_slot(slot),
                )
                for slot in slots
            },
            editor=EditorConfig(),
            config_path=config_path,
            user_config_path=root / "user-config.yaml",
            layer_z_order=list(slots),
        )

        session = TuningSession(
            layer_z_order=session_order,
            layers={
                slot: LayerRuntime(
                    stem=_stem_for_snapshot_slot(slot),
                    playlist=playlist_at_dir(
                        preset_root / _stem_for_snapshot_slot(slot), index=0
                    ),
                    browse_floor=preset_root / _stem_for_snapshot_slot(slot),
                )
                for slot in slots
            },
        )

        out_path = root / "snapshot.yaml"
        write_session_snapshot(out_path, cfg=cfg, session=session)

        data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
        assert set(data["layers"]) == set(slots)
        assert data["layer_z_order"] == session_order

        round_trip, ctx = _parse_layers({"layers": data["layers"]}, preset_root)
        assert set(round_trip) == set(slots)
        assert ctx.layer_slots == tuple(sorted(slots, key=lambda s: int(s.split("_")[1])))


@pytest.mark.parametrize("layer_count", [3, 6])
def test_write_session_snapshot_persist_layers_round_trip(layer_count: int) -> None:
    _snapshot_round_trip_layer_count(layer_count)


def test_write_session_snapshot_uses_session_z_order_when_valid() -> None:
    session_order = ["layer_4", "layer_1", "layer_2", "layer_3"]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        preset_root = root / "presets"
        make_preset_dirs(preset_root)

        config_path = root / "cleave.config.yaml"
        config_path.write_text("layers: {}\n")

        cfg = CleaveConfig(
            paths=PathsConfig(preset_root=preset_root, texture_paths=(root / "tex",)),
            layers={
                slot: LayerConfig(
                preset=preset_root / TEST_LAYER_STEMS[slot] / "anchor.milk",
                stem=TEST_LAYER_STEMS[slot],
            )
            for slot in DEFAULT_LAYER_SLOTS
            },
            editor=EditorConfig(),
            config_path=config_path,
            user_config_path=root / "user-config.yaml",
            layer_z_order=list(DEFAULT_LAYER_SLOTS),
        )

        session = TuningSession(
            layer_z_order=session_order,
            layers={
                slot: LayerRuntime(
                    stem=TEST_LAYER_STEMS[slot],
                    playlist=playlist_at_dir(
                        preset_root / TEST_LAYER_STEMS[slot], index=0
                    ),
                    browse_floor=preset_root / TEST_LAYER_STEMS[slot],
                )
                for slot in DEFAULT_LAYER_SLOTS
            },
        )

        out_path = root / "snapshot.yaml"
        write_session_snapshot(out_path, cfg=cfg, session=session)

        data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
        assert data["layer_z_order"] == session_order


def test_write_session_snapshot_uses_session_z_order_when_membership_diverges() -> None:
    cfg_order = ["layer_1", "layer_3", "layer_2", "layer_4"]
    session_order = ["layer_1", "layer_2"]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        preset_root = root / "presets"
        make_preset_dirs(preset_root)

        config_path = root / "cleave.config.yaml"
        config_path.write_text("layers: {}\n")

        cfg = CleaveConfig(
            paths=PathsConfig(preset_root=preset_root, texture_paths=(root / "tex",)),
            layers={
                slot: LayerConfig(
                preset=preset_root / TEST_LAYER_STEMS[slot] / "anchor.milk",
                stem=TEST_LAYER_STEMS[slot],
            )
            for slot in DEFAULT_LAYER_SLOTS
            },
            editor=EditorConfig(),
            config_path=config_path,
            user_config_path=root / "user-config.yaml",
            layer_z_order=cfg_order,
        )

        session = TuningSession(
            layer_z_order=session_order,
            layers={
                slot: LayerRuntime(
                    stem=TEST_LAYER_STEMS[slot],
                    playlist=playlist_at_dir(
                        preset_root / TEST_LAYER_STEMS[slot], index=0
                    ),
                    browse_floor=preset_root / TEST_LAYER_STEMS[slot],
                )
                for slot in session_order
            },
        )

        out_path = root / "snapshot.yaml"
        write_session_snapshot(out_path, cfg=cfg, session=session)

        data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
        assert data["layer_z_order"] == session_order


def test_write_session_snapshot_omits_window_size() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        preset_root = root / "presets"
        make_preset_dirs(preset_root)

        config_path = root / "cleave.config.yaml"
        config_path.write_text("layers: {}\n")

        cfg = CleaveConfig(
            paths=PathsConfig(preset_root=preset_root, texture_paths=(root / "tex",)),
            layers={
                slot: LayerConfig(
                preset=preset_root / TEST_LAYER_STEMS[slot] / "anchor.milk",
                stem=TEST_LAYER_STEMS[slot],
            )
            for slot in DEFAULT_LAYER_SLOTS
            },
            editor=EditorConfig(ui_scale=150),
            config_path=config_path,
            user_config_path=root / "user-config.yaml",
        )

        session = TuningSession(
            layer_z_order=list(DEFAULT_LAYER_SLOTS),
            layers={
                slot: LayerRuntime(
                    stem=TEST_LAYER_STEMS[slot],
                    playlist=playlist_at_dir(
                        preset_root / TEST_LAYER_STEMS[slot], index=0
                    ),
                    browse_floor=preset_root / TEST_LAYER_STEMS[slot],
                )
                for slot in DEFAULT_LAYER_SLOTS
            },
        )

        out_path = root / "snapshot.yaml"
        write_session_snapshot(out_path, cfg=cfg, session=session)

        data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
        assert "editor" not in data


def test_write_session_snapshot_sparse_audio_gain() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        preset_root = root / "presets"
        make_preset_dirs(preset_root)

        config_path = root / "cleave.config.yaml"
        config_path.write_text("layers: {}\n")

        cfg = CleaveConfig(
            paths=PathsConfig(preset_root=preset_root, texture_paths=(root / "tex",)),
            layers={
                slot: LayerConfig(
                preset=preset_root / TEST_LAYER_STEMS[slot] / "anchor.milk",
                stem=TEST_LAYER_STEMS[slot],
            )
            for slot in DEFAULT_LAYER_SLOTS
            },
            editor=EditorConfig(),
            config_path=config_path,
            user_config_path=root / "user-config.yaml",
        )

        session = TuningSession(
            layer_z_order=list(DEFAULT_LAYER_SLOTS),
            layers={
                slot: LayerRuntime(
                    stem=TEST_LAYER_STEMS[slot],
                    playlist=playlist_at_dir(
                        preset_root / TEST_LAYER_STEMS[slot], index=0
                    ),
                    browse_floor=preset_root / TEST_LAYER_STEMS[slot],
                    audio_gain=(
                        1.75
                        if slot == "layer_2"
                        else ProjectRuntime().default_audio_gain(
                            TEST_LAYER_STEMS[slot]
                        )
                    ),
                    mix_blend_pct=20 if slot == "layer_2" else 0,
                )
                for slot in DEFAULT_LAYER_SLOTS
            },
            mixer_audio_line=True,
        )

        out_path = root / "snapshot.yaml"
        write_session_snapshot(out_path, cfg=cfg, session=session)

        data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
        assert "editor" not in data
        assert "audio_gain" not in data["layers"]["layer_1"]
        assert data["layers"]["layer_2"]["audio_gain"] == 1.75
        assert "mix_blend" not in data["layers"]["layer_1"]
        assert data["layers"]["layer_2"]["mix_blend"] == 20
        assert data["mixer"] == {"audio_line": True}


def test_write_session_snapshot_omits_all_zero_effects() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        preset_root = root / "presets"
        make_preset_dirs(preset_root)

        config_path = root / "cleave.config.yaml"
        config_path.write_text("layers: {}\n")

        cfg = CleaveConfig(
            paths=PathsConfig(preset_root=preset_root, texture_paths=(root / "tex",)),
            layers={
                slot: LayerConfig(
                preset=preset_root / TEST_LAYER_STEMS[slot] / "anchor.milk",
                stem=TEST_LAYER_STEMS[slot],
            )
            for slot in DEFAULT_LAYER_SLOTS
            },
            editor=EditorConfig(),
            config_path=config_path,
            user_config_path=root / "user-config.yaml",
        )

        session = TuningSession(
            layer_z_order=list(DEFAULT_LAYER_SLOTS),
            layers={
                slot: LayerRuntime(
                    stem=TEST_LAYER_STEMS[slot],
                    playlist=playlist_at_dir(
                        preset_root / TEST_LAYER_STEMS[slot], index=0
                    ),
                    browse_floor=preset_root / TEST_LAYER_STEMS[slot],
                    effects=(
                        {"pulse": {"onset": 0}}
                        if slot == "layer_3"
                        else {}
                    ),
                )
                for slot in DEFAULT_LAYER_SLOTS
            },
        )

        out_path = root / "snapshot.yaml"
        write_session_snapshot(out_path, cfg=cfg, session=session)

        data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
        assert "effects" not in data["layers"]["layer_3"]


def _overlay_card_cfg(
    *,
    closing: bool = False,
    content_title: str = "My Title",
    content_body: str = "Line one\nLine two",
) -> RenderOverlayCardConfig:
    if closing:
        animation: (
            RenderOverlayAnimationConfig | RenderOverlayClosingAnimationConfig
        ) = RenderOverlayClosingAnimationConfig(
            type="fade",
            slide_direction="left",
            duration=0.8,
            easing="expo",
            ends_at=None,
            display_time=30.0,
        )
    else:
        animation = RenderOverlayAnimationConfig(
            type="fade",
            slide_direction="left",
            duration=0.8,
            easing="expo",
            appear_at=10.0,
            display_time=30.0,
        )
    return RenderOverlayCardConfig(
        enabled=True,
        title=RenderOverlayTextBlockConfig(
            content=content_title,
            font="monospace",
            font_size=24,
            colour=(255, 255, 255),
            background_colour=(51, 51, 255),
            margin_bottom=10,
        ),
        body=RenderOverlayTextBlockConfig(
            content=content_body,
            font="monospace",
            font_size=18,
            colour=(255, 255, 255),
            background_colour=(51, 51, 255),
        ),
        animation=animation,
        placement=CardPlacement("bottom-left", 0.05, 0.95),
        background=RenderOverlayBackgroundConfig(
            padding=10,
            colour=(34, 51, 68),
            opacity=1.0,
            border=RenderOverlayBorderConfig(colour=(34, 51, 68), width=2),
        ),
    )


def _overlays_cfg() -> RenderOverlaysConfig:
    return RenderOverlaysConfig(
        opening_card=_overlay_card_cfg(),
        closing_card=_overlay_card_cfg(
            closing=True, content_title="Closing", content_body="End"
        ),
    )


def _opening_card_yaml() -> dict:
    return {
        "enabled": True,
        "title": {
            "content": "My Title",
            "font-size": 24,
            "font-colour": "#ffffff",
            "background-colour": "#3333ff",
            "margin-bottom": 10,
        },
        "body": {
            "content": "Line one\nLine two\n",
            "font-size": 18,
            "colour": "#ffffff",
            "background-colour": "#3333ff",
        },
        "animation": {
            "type": "fade",
            "slide-direction": "left",
            "appear-at": 10,
            "display-time": 30,
        },
        "placement": {
                                "anchor": "bottom-left",
                                "x": 0.05,
                                "y": 0.95,
                                "scale": 1.0,
                                "wrap": True,
                                "wrap-width": 0.4,
                            },
        "background": {
            "padding": 10,
            "colour": "#223344",
            "opacity": 1.0,
            "border": {"colour": "#223344", "width": 2},
        },
    }


def _snapshot_fixture(tmp_path: Path) -> tuple[CleaveConfig, TuningSession, Path]:
    root = tmp_path
    preset_root = root / "presets"
    make_preset_dirs(preset_root)

    config_path = root / "cleave.config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "layers": {
                    slot: {
                        **template_layer_entry(slot),
                        "preset": f"presets/{TEST_LAYER_STEMS[slot]}/anchor.milk",
                    }
                    for slot in DEFAULT_LAYER_SLOTS
                },
                "render": {
                    "fps": 30,
                    "post_fx": {
                        "enabled": True,
                        "fade": {
                            "fade_in": {
                                "start": 0,
                                "end": 30,
                                "type": "smoothstep",
                            },
                            "fade_out": {
                                "start": 4,
                                "end": 0,
                                "type": "smoothstep",
                            },
                        },
                    },
                    "overlays": {
                        "opening-card": _opening_card_yaml(),
                        "closing-card": {
                            "enabled": True,
                            "title": {
                                "content": "Closing",
                                "font-size": 24,
                                "font-colour": "#ffffff",
                            },
                            "body": {
                                "content": "End\n",
                                "font-size": 18,
                                "colour": "#ffffff",
                            },
                            "animation": {
                                "type": "fade",
                                "slide-direction": "left",
                                "ends-at": "end",
                                "display-time": 30,
                            },
                            "placement": {
                                "anchor": "bottom-left",
                                "x": 0.05,
                                "y": 0.95,
                                "scale": 1.0,
                                "wrap": True,
                                "wrap-width": 0.4,
                            },
                            "background": {
                                "padding": 10,
                                "colour": "#223344",
                                "opacity": 1.0,
                                "border": {"colour": "#223344", "width": 2},
                            },
                        },
                    },
                },
            }
        ),
        encoding="utf-8",
    )

    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=preset_root, texture_paths=(root / "tex",)),
        layers={
            slot: LayerConfig(
                preset=preset_root / TEST_LAYER_STEMS[slot] / "anchor.milk",
                stem=TEST_LAYER_STEMS[slot],
            )
            for slot in DEFAULT_LAYER_SLOTS
        },
        editor=EditorConfig(),
        config_path=config_path,
        user_config_path=root / "user-config.yaml",
        render=RenderConfig(
            overlays=_overlays_cfg(),
            post_fx=default_post_fx_config(),
        ),
    )
    opening = replace(
        default_overlay_card_runtime(),
        enabled=True,
        placement=CardPlacement("top-right", 0.9, 0.1, 1.5),
        title_font_size=14,
        title_font="dejavusans",
        title_margin_bottom=6,
        body_font_size=18,
        body_font="ubuntumono",
        opacity_pct=75,
        border_width=4,
        background_padding=9,
        title_content="My Title",
        body_content="Line one\nLine two",
        animation=OverlayAnimationRuntime(
            type="fade",
            slide_direction="left",
            duration=0.8,
            easing="expo",
            appear_at=20.0,
            display_time=40.0,
        ),
    )
    post_fx_runtime = default_post_fx_runtime()
    session = TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        post_fx=replace(
            post_fx_runtime,
            fade=replace(
                post_fx_runtime.fade,
                fade_in=replace(post_fx_runtime.fade.fade_in, end=12.0),
                fade_out=replace(post_fx_runtime.fade.fade_out, start=3.0),
            ),
        ),
        overlays=OverlaysRuntime(
            opening_card=opening,
            closing_card=default_overlay_card_runtime(closing=True)),
        layers={
            slot: LayerRuntime(
                playlist=playlist_at_dir(preset_root / slot, index=0),
                browse_floor=preset_root / slot,
                stem=TEST_LAYER_STEMS[slot],
            )
            for slot in DEFAULT_LAYER_SLOTS
        },
    )
    return cfg, session, root / "snapshot.yaml"


def test_write_session_snapshot_persists_overlay(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    overlays = data["render"]["overlays"]
    opening = overlays["opening-card"]
    assert "overlay" not in data["render"]
    assert "width" not in data["render"]
    assert "height" not in data["render"]
    assert "fps" not in data["render"]
    assert opening["enabled"] is True
    assert opening["title"]["content"] == "My Title"
    assert opening["body"]["content"] == "Line one\nLine two\n"
    assert opening["animation"]["appear-at"] == 20.0
    assert opening["animation"]["display-time"] == 40.0
    assert opening["placement"] == {
        "anchor": "top-right",
        "x": 0.9,
        "y": 0.1,
        "scale": 1.5,
        "wrap": False,
        # Unset now, so the width the file had must not come back.
        "wrap-width": None,
    }
    assert opening["title"]["font-size"] == 14
    assert opening["title"]["font"] == "dejavusans"
    assert opening["title"]["margin-bottom"] == 6
    assert opening["body"]["font-size"] == 18
    assert opening["body"]["font"] == "ubuntumono"
    assert opening["title"]["font-colour"] == "#ffffff"
    assert opening["body"]["colour"] == "#ffffff"
    assert opening["background"]["padding"] == 9
    assert opening["background"]["colour"] == "#000000"
    assert opening["background"]["opacity"] == 0.75
    assert opening["background"]["border"]["colour"] == "#ffffff"
    assert opening["background"]["border"]["width"] == 4
    assert "closing-card" in overlays

    round_trip = parse_render_section(data)
    assert round_trip is not None
    assert round_trip.overlays is not None
    assert round_trip.overlays.opening_card.enabled is True
    assert round_trip.overlays.opening_card.animation.appear_at == 20.0
    assert round_trip.overlays.opening_card.title.font_size == 14
    assert round_trip.overlays.opening_card.title.font == "dejavusans"
    assert round_trip.overlays.opening_card.title.margin_bottom == 6
    assert round_trip.overlays.opening_card.body.font_size == 18
    assert round_trip.overlays.opening_card.body.font == "ubuntumono"
    assert round_trip.overlays.opening_card.placement == CardPlacement(
        "top-right", 0.9, 0.1, 1.5
    )
    assert round_trip.overlays.opening_card.background.padding == 9
    assert round_trip.overlays.opening_card.background.opacity == 0.75
    assert round_trip.overlays.opening_card.background.border.width == 4


def test_write_session_snapshot_strips_legacy_overlay_font(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    config_path = tmp_path / "cleave.config.yaml"
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    data["render"]["overlays"]["opening-card"]["font"] = {
        "size": 10,
        "colour": "#ffaa00",
    }
    config_path.write_text(yaml.safe_dump(data), encoding="utf-8")
    write_session_snapshot(out_path, cfg=cfg, session=session)

    snapshot = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    assert "font" not in snapshot["render"]["overlays"]["opening-card"]
    assert "overlay" not in snapshot["render"]


def test_write_session_snapshot_persists_post_fx(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    post_fx = data["render"]["post_fx"]
    assert "enabled" not in post_fx
    assert "fade_in" not in post_fx
    assert "fade_out" not in post_fx
    fade = post_fx["fade"]
    assert fade["fade_in"] == {"start": 0.0, "end": 12.0, "type": "smoothstep"}
    assert fade["fade_out"] == {"start": 3.0, "end": 0.0, "type": "smoothstep"}
    assert "expanded" not in fade
    assert "expanded" not in fade["fade_in"]
    assert "expanded" not in fade["fade_out"]

    round_trip = parse_render_section(data)
    assert round_trip is not None
    assert round_trip.post_fx is not None
    assert round_trip.post_fx.fade.fade_in.start == 0.0
    assert round_trip.post_fx.fade.fade_in.end == 12.0
    assert round_trip.post_fx.fade.fade_out.start == 3.0
    assert round_trip.post_fx.fade.fade_out.end == 0.0
    assert "highlight_rolloff" not in post_fx
    assert "limiter" not in post_fx
    hr = data["render"]["layout"]["highlight_rolloff"]
    assert hr["mode"] == "composite"
    assert hr["curve"] == "rolloff"
    assert hr["threshold_pct"] == 82
    assert round_trip.layout.highlight_rolloff.threshold_pct == 82
    assert round_trip.layout.highlight_rolloff.mode == "composite"
    assert round_trip.layout.highlight_rolloff.curve == "rolloff"


def test_write_session_snapshot_persists_highlight_rolloff_curve(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    session.layout.highlight_rolloff.curve = "aces_fit"
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    hr = data["render"]["layout"]["highlight_rolloff"]
    assert hr["curve"] == "aces_fit"

    round_trip = parse_render_section(data)
    assert round_trip is not None
    assert round_trip.post_fx is not None
    assert round_trip.layout.highlight_rolloff.curve == "aces_fit"


def test_write_session_snapshot_persists_chroma_boost_under_layout(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    cb = session.layout.chroma_boost
    cb.enabled = True
    cb.mode = "per_layer"
    cb.variant = "saturation"
    cb.amount_pct = 60
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    assert "chroma_boost" not in data["render"]["post_fx"]
    assert data["render"]["layout"]["chroma_boost"] == {
        "enabled": True,
        "mode": "per_layer",
        "variant": "saturation",
        "amount_pct": 60,
    }
    round_trip = parse_render_section(data)
    assert round_trip is not None and round_trip.layout is not None
    assert round_trip.layout.chroma_boost.amount_pct == 60


def test_post_fx_rolloff_and_limiter_are_dropped_for_layout(tmp_path: Path) -> None:
    """A project saved with them under post_fx loads defaults and saves them under layout."""
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    data = {
        "render": {
            "post_fx": {
                "highlight_rolloff": {"enabled": False, "threshold_pct": 40},
                "limiter": {"enabled": False},
            }
        }
    }
    render = parse_render_section(data)
    assert render is not None
    assert render.layout is None
    write_session_snapshot(out_path, cfg=cfg, session=session)
    saved = yaml.safe_load(out_path.read_text(encoding="utf-8"))["render"]
    assert "highlight_rolloff" not in saved["post_fx"]
    assert "limiter" not in saved["post_fx"]
    assert "chroma_boost" not in saved["post_fx"]
    assert saved["layout"]["highlight_rolloff"]["enabled"] is True
    assert saved["layout"]["chroma_boost"]["enabled"] is False
    assert saved["layout"]["limiter"]["enabled"] is True


def _without_stack_guards(layout: dict) -> dict:
    """The layout block minus the Washout Guards page's blocks, tested on their own."""
    return {
        k: v
        for k, v in layout.items()
        if k not in ("highlight_rolloff", "chroma_boost", "limiter")
    }


def test_write_session_snapshot_persists_layout(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    pm = session.layout
    pm.mode = "split"
    pm.locked = True
    pm.pattern = "plasma"
    pm.density = 3.5
    pm.feather_pct = 100
    pm.invert = True
    pm.transition = 1.0
    pm.seed = 77
    pm.washout_guards = False
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    layout = data["render"]["layout"]
    assert _without_stack_guards(layout) == {
        "mode": "split",
        "locked": True,
        "pattern": "plasma",
        "density": 3.5,
        "feather_pct": 100,
        "invert": True,
        "transition_unit": "beats",
        "transition": 1.0,
        "auto_visibility": True,
        "stem_sensitivity": 50,
        "stem_hold_bars": 2,
        "stem_hold_sec": 2.0,
        "stem_snap": "bar",
        "seed": 77,
        "washout_guards": False,
    }

    round_trip = parse_render_section(data)
    assert round_trip is not None
    assert round_trip.layout is not None
    assert round_trip.layout.mode == "split"
    assert round_trip.layout.locked is True
    assert round_trip.layout.pattern == "plasma"
    assert round_trip.layout.density == 3.5
    assert round_trip.layout.feather_pct == 100
    assert round_trip.layout.invert is True
    assert round_trip.layout.transition == 1.0
    assert round_trip.layout.transition_unit == "beats"
    assert round_trip.layout.seed == 77
    assert round_trip.layout.washout_guards is False


def test_write_session_snapshot_persists_layout_stack(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    session.layout.mode = "stack"
    session.layout.density = 4.0
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    layout = data["render"]["layout"]
    assert layout["mode"] == "stack"
    assert layout["density"] == 4.0


def test_write_session_snapshot_overwrites_stale_layout(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    config_path = tmp_path / "cleave.config.yaml"
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    data["render"]["layout"] = {
        "mode": "split",
        "pattern": "radial",
        "density": 8.0,
        "feather_pct": 100,
        "invert": True,
        "transition": 2.0,
        "seed": 1,
        "locked": True,
    }
    config_path.write_text(yaml.safe_dump(data), encoding="utf-8")

    session.layout.mode = "stack"
    session.layout.pattern = "strips"
    session.layout.density = 1.5
    session.layout.feather_pct = 0
    session.layout.invert = False
    session.layout.transition = 0.0
    session.layout.seed = 0
    session.layout.locked = False
    write_session_snapshot(out_path, cfg=cfg, session=session)

    snapshot = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    assert _without_stack_guards(snapshot["render"]["layout"]) == {
        "mode": "stack",
        "locked": False,
        "pattern": "strips",
        "density": 1.5,
        "feather_pct": 0,
        "invert": False,
        "transition_unit": "beats",
        "transition": 0.0,
        "auto_visibility": True,
        "stem_sensitivity": 50,
        "stem_hold_bars": 2,
        "stem_hold_sec": 2.0,
        "stem_snap": "bar",
        "seed": 0,
        "washout_guards": True,
    }


def test_write_session_snapshot_persists_full_render_payload(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    session.overlays.locked = True
    session.post_fx.locked = True
    session.layout.highlight_rolloff.ceiling_pct = 40
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    assert data["render"]["overlays"]["locked"] is True
    assert data["render"]["post_fx"]["locked"] is True
    hr = data["render"]["layout"]["highlight_rolloff"]
    assert hr["ceiling_pct"] == 40
    assert "desaturation_pct" not in hr

    round_trip = parse_render_section(data)
    assert round_trip is not None
    assert round_trip.overlays is not None
    assert round_trip.overlays.locked is True
    assert round_trip.post_fx is not None
    assert round_trip.post_fx.locked is True
    assert round_trip.layout.highlight_rolloff.ceiling_pct == 40


def test_write_session_snapshot_preserves_unknown_render_keys(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    config_path = tmp_path / "cleave.config.yaml"
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    data["render"]["experimental_flag"] = True
    config_path.write_text(yaml.safe_dump(data), encoding="utf-8")
    write_session_snapshot(out_path, cfg=cfg, session=session)

    snapshot = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    assert snapshot["render"]["experimental_flag"] is True


def test_write_session_snapshot_post_fx_solo_does_not_affect_enabled(
    tmp_path: Path,
) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    session.post_fx.fade.enabled = False
    session.post_fx_solo = True
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    assert data["render"]["post_fx"]["fade"]["enabled"] is False
    assert "post_fx_solo" not in yaml.safe_dump(data)


def test_write_session_snapshot_overlay_preview_does_not_affect_enabled(
    tmp_path: Path,
) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    session.overlays.opening_card.enabled = False
    session.overlay_preview = True
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    assert data["render"]["overlays"]["opening-card"]["enabled"] is False
    assert "overlay_preview" not in yaml.safe_dump(data)


def test_write_session_snapshot_overlay_without_cfg_render(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    cfg = CleaveConfig(
        paths=cfg.paths,
        layers=cfg.layers,
        editor=cfg.editor,
        config_path=cfg.config_path,
        user_config_path=cfg.user_config_path,
        render=None,
    )
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    opening = data["render"]["overlays"]["opening-card"]
    assert opening["title"]["content"] == "My Title"
    assert opening["placement"] == {
        "anchor": "top-right",
        "x": 0.9,
        "y": 0.1,
        "scale": 1.5,
        "wrap": False,
        # Unset now, so the width the file had must not come back.
        "wrap-width": None,
    }
    assert opening["title"]["font-size"] == 14


def test_write_session_snapshot_persists_timeline_at_bottom(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    session.timeline.enabled = True
    session.timeline.lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=[SlotCue(t=2.5, level=1.0)],
        ),
        "layer_2": TimelineLane(
            baseline=0.0,
            cues=[SlotCue(t=2.5, level=1.0)],
        ),
        "layer_3": TimelineLane(
            baseline=1.0,
            cues=[SlotCue(t=10.0, level=0.0)],
        ),
    }
    write_session_snapshot(out_path, cfg=cfg, session=session)

    raw = out_path.read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    assert list(data.keys())[-1] == "timeline"
    assert data["timeline"]["enabled"] is True
    assert data["timeline"]["lanes"] == {
        "layer_1": {"baseline": 0.0, "cues": [{"t": 2.5, "level": 1.0}]},
        "layer_2": {"baseline": 0.0, "cues": [{"t": 2.5, "level": 1.0}]},
        "layer_3": {"baseline": 1.0, "cues": [{"t": 10.0, "level": 0.0}]},
    }

    timeline = parse_timeline_section(
        data,
        ParseCtx(layer_slots=tuple(cfg.layer_z_order)),
    )
    assert timeline is not None
    playlists = _round_trip_playlists(cfg.paths.preset_root)
    cfg_with_timeline = CleaveConfig(
        paths=cfg.paths,
        layers=cfg.layers,
        editor=cfg.editor,
        config_path=out_path,
        user_config_path=cfg.user_config_path,
        render=cfg.render,
        timeline=timeline,
    )
    session2 = session_from_cfg(cfg_with_timeline, playlists)
    assert session2.timeline.enabled is True
    assert session2.timeline.lanes["layer_1"] == session.timeline.lanes["layer_1"]
    assert session2.timeline.lanes["layer_2"] == session.timeline.lanes["layer_2"]
    assert session2.timeline.lanes["layer_3"] == session.timeline.lanes["layer_3"]


def test_write_session_snapshot_round_trips_lane_baseline_and_cues(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    session.timeline.enabled = True
    session.timeline.lanes = {
        "layer_1": TimelineLane(
            baseline=1.0,
            cues=[SlotCue(t=12.0, level=0.0)],
        ),
    }
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    assert data["timeline"]["lanes"] == {
        "layer_1": {
            "baseline": 1.0,
            "cues": [{"t": 12.0, "level": 0.0}],
        },
    }

    timeline = parse_timeline_section(
        data,
        ParseCtx(layer_slots=tuple(cfg.layer_z_order)),
    )
    assert timeline is not None
    playlists = _round_trip_playlists(cfg.paths.preset_root)
    cfg_with_timeline = CleaveConfig(
        paths=cfg.paths,
        layers=cfg.layers,
        editor=cfg.editor,
        config_path=out_path,
        user_config_path=cfg.user_config_path,
        render=cfg.render,
        timeline=timeline,
    )
    session2 = session_from_cfg(cfg_with_timeline, playlists)
    assert session2.timeline.lanes["layer_1"] == session.timeline.lanes["layer_1"]


def test_write_session_snapshot_round_trips_cue_blend_and_role(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    session.timeline.enabled = True
    session.timeline.lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=[
                SlotCue(t=2.5, level=1.0, blend="add", role="pulse"),
                SlotCue(t=5.0, level=0.0),
            ],
        ),
    }
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    assert data["timeline"]["lanes"]["layer_1"]["cues"] == [
        {"t": 2.5, "level": 1.0, "blend": "add", "role": "pulse"},
        {"t": 5.0, "level": 0.0},
    ]

    timeline = parse_timeline_section(
        data,
        ParseCtx(layer_slots=tuple(cfg.layer_z_order)),
    )
    assert timeline is not None
    playlists = _round_trip_playlists(cfg.paths.preset_root)
    cfg_with_timeline = CleaveConfig(
        paths=cfg.paths,
        layers=cfg.layers,
        editor=cfg.editor,
        config_path=out_path,
        user_config_path=cfg.user_config_path,
        render=cfg.render,
        timeline=timeline,
    )
    session2 = session_from_cfg(cfg_with_timeline, playlists)
    assert session2.timeline.lanes["layer_1"] == session.timeline.lanes["layer_1"]


def test_persisted_session_signature_moves_when_cue_blend_changes(
    tmp_path: Path,
) -> None:
    cfg, session, _out_path = _snapshot_fixture(tmp_path)
    session.timeline.enabled = True
    session.timeline.lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=[SlotCue(t=1.0, level=1.0)],
        ),
    }
    before = persisted_session_signature(cfg, session)
    session.timeline.lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=[SlotCue(t=1.0, level=1.0, blend="add")],
        ),
    }
    assert persisted_session_signature(cfg, session) != before


def test_write_session_snapshot_level_only_cues_omit_blend_role_keys(
    tmp_path: Path,
) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    session.timeline.enabled = True
    session.timeline.lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=[SlotCue(t=2.5, level=1.0)],
        ),
    }
    write_session_snapshot(out_path, cfg=cfg, session=session)
    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    cues = data["timeline"]["lanes"]["layer_1"]["cues"]
    assert cues == [{"t": 2.5, "level": 1.0}]
    assert "blend" not in cues[0]
    assert "role" not in cues[0]


def test_write_session_snapshot_persists_timeline_disabled_without_cues(
    tmp_path: Path,
) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    session.timeline.enabled = False
    session.timeline.lanes = {}
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    assert data["timeline"] == {
        "enabled": False,
        "locked": False,
        "placement_snap": "beat",
        "marker_snap": True,
        "markers_move_clips": True,
        "bar_phase": 0,
        "show_bar_grid": False,
        "show_preset_names": True,
        "glide": 4.0,
        "glide_unit": "beats",
            "cuts": {
                "hard": {
                    "enabled": False,
                    "fade_in": 1.0,
                    "fade_out": 1.0,
                    "fade_unit": "beats",
                    "crossfade": False,
                },
                "soft": {
                    "enabled": False,
                    "fade_in": 4.0,
                    "fade_out": 4.0,
                    "fade_unit": "beats",
                    "crossfade": True,
                },
            },
    }


def test_write_session_snapshot_leaves_generate_choices_out(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    session.timeline.timeline_preset_density = "dense"
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    assert "preset" not in data["timeline"]


def _round_trip_preset_dirs(root: Path) -> Path:
    preset_root = root / "presets"
    make_preset_dirs(preset_root)
    return preset_root


def _round_trip_playlists(preset_root: Path) -> dict[str, object]:
    return {
        slot: playlist_at_dir(preset_root / TEST_LAYER_STEMS[slot], index=0)
        for slot in DEFAULT_LAYER_SLOTS
    }


def test_session_snapshot_full_round_trip(tmp_path: Path) -> None:
    root = tmp_path
    preset_root = _round_trip_preset_dirs(root)
    texture_path = root / "textures"
    texture_path.mkdir()

    config_path = root / "cleave-viz.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "paths": {
                    "preset_root": str(preset_root),
                    "texture_paths": [str(texture_path)],
                },
                "layer_z_order": ["layer_3", "layer_1", "layer_4", "layer_2"],
                "layers": {
                    "layer_1": {
                        "stem": "drums",
                        "preset": "drums/anchor.milk",
                        "enabled": True,
                        "opacity": 0.9,
                        "blend_mode": "add",
                        "locked": True,
                        "effects": {"pulse": {"onset": 40}},
                    },
                    "layer_2": {
                        "stem": "bass",
                        "preset": "bass/anchor.milk",
                        "enabled": True,
                        "opacity": 1.0,
                        "blend_mode": "screen",
                        "audio_gain": 1.8,
                    },
                    "layer_3": {
                        "stem": "vocals",
                        "preset": "vocals/anchor.milk",
                        "enabled": False,
                        "opacity": 0.5,
                        "blend_mode": "screen",
                        "effects": {"hue": {"pitch": 25}},
                    },
                    "layer_4": {
                        "stem": "other",
                        "preset": "other/anchor.milk",
                        "enabled": True,
                        "opacity": 1.0,
                        "blend_mode": "screen",
                    },
                },
                "render": {
                    "fps": 30,
                    "post_fx": {
                        "enabled": True,
                        "fade": {
                            "fade_in": {
                                "start": 0,
                                "end": 30,
                                "type": "smoothstep",
                            },
                            "fade_out": {
                                "start": 4,
                                "end": 0,
                                "type": "smoothstep",
                            },
                        },
                    },
                    "overlays": {
                        "opening-card": {
                            "enabled": True,
                            "animation": {
                                "type": "fade",
                                "slide-direction": "left",
                                "appear-at": 10,
                                "display-time": 30,
                            },
                            "placement": {
                                "anchor": "bottom-left",
                                "x": 0.05,
                                "y": 0.95,
                                "scale": 1.0,
                                "wrap": True,
                                "wrap-width": 0.4,
                            },
                            "title": {
                                "content": "Round Trip Title",
                                "font-size": 24,
                                "font-colour": "#ffffff",
                                "margin-bottom": 10,
                            },
                            "body": {
                                "content": "Round trip body",
                                "font-size": 18,
                                "colour": "#ffffff",
                            },
                            "background": {
                                "margin": 40,
                                "padding": 20,
                                "colour": "#000000",
                                "opacity": 0.7,
                                "border": {"colour": "#ffffff", "width": 4},
                            },
                        },
                        "closing-card": {
                            "enabled": True,
                            "animation": {
                                "type": "fade",
                                "slide-direction": "left",
                                "ends-at": "end",
                                "display-time": 30,
                            },
                            "placement": {
                                "anchor": "bottom-left",
                                "x": 0.05,
                                "y": 0.95,
                                "scale": 1.0,
                                "wrap": True,
                                "wrap-width": 0.4,
                            },
                            "title": {
                                "content": "Closing",
                                "font-size": 24,
                                "font-colour": "#ffffff",
                            },
                            "body": {
                                "content": "End",
                                "font-size": 18,
                                "colour": "#ffffff",
                            },
                            "background": {
                                "margin": 40,
                                "padding": 20,
                                "colour": "#000000",
                                "opacity": 0.7,
                                "border": {"colour": "#ffffff", "width": 4},
                            },
                        },
                    },
                },
                "timeline": {
                    "enabled": True,
                    "lanes": {
                        "layer_1": {
                            "baseline": 0.0,
                            "cues": [{"t": 1.0, "level": 0.0}],
                        },
                        "layer_2": {
                            "baseline": 0.0,
                            "cues": [{"t": 1.0, "level": 1.0}],
                        },
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    (root / "project.yaml").write_text(
        yaml.safe_dump(
            {
                "version": 1,
                "slug": "round-trip-test",
                "mix": {"filename": "mix.wav"},
                "ingest": {
                    "original_path": "/tmp/source.wav",
                    "separated_at": "2026-01-01T00:00:00+00:00",
                    "demucs_model": "htdemucs",
                },
                "audio_gain": {"full_mix": 1.2, "stems": 2.2},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    cfg = load_config(config_path=config_path)
    playlists = _round_trip_playlists(preset_root)
    session = session_from_cfg(cfg, playlists)

    session.layer_z_order = ["layer_4", "layer_1", "layer_2", "layer_3"]
    session.layers["layer_1"].opacity_pct = 65
    session.layers["layer_1"].blend_mode = "screen"
    session.layers["layer_1"].locked = False
    session.layers["layer_2"].audio_gain = 2.5
    session.layers["layer_3"].enabled = True
    session.layers["layer_3"].effects = {"flash": {"rms": 15}}
    session.overlays.opening_card.animation.display_time = 55.0
    session.overlays.opening_card.animation.appear_at = 8.0
    session.overlays.opening_card.position = "top-right"
    session.overlays.opening_card.opacity_pct = 80
    session.post_fx.fade.fade_in.end = 18.0
    session.post_fx.fade.fade_out.start = 2.0
    session.timeline.lanes = {
        "layer_1": TimelineLane(
            baseline=0.0,
            cues=[SlotCue(t=1.0, level=1.0)],
        ),
        "layer_2": TimelineLane(
            baseline=0.0,
            cues=[SlotCue(t=1.0, level=1.0)],
        ),
        "layer_3": TimelineLane(
            baseline=1.0,
            cues=[SlotCue(t=12.5, level=0.0)],
        ),
        "layer_4": TimelineLane(
            baseline=1.0,
            cues=[SlotCue(t=12.5, level=0.0)],
        ),
    }

    expected = persisted_session_payload(cfg, session)
    assert "editor" not in expected
    assert cfg.full_mix_audio_gain == 1.2
    assert cfg.stem_audio_gain == 2.2

    sig_before = persisted_session_signature(cfg, session)
    cfg_editor_changed = CleaveConfig(
        paths=cfg.paths,
        layers=cfg.layers,
        editor=EditorConfig(ui_scale=cfg.editor.ui_scale + 20),
        config_path=cfg.config_path,
        user_config_path=cfg.user_config_path,
        layer_z_order=cfg.layer_z_order,
        render=cfg.render,
        timeline=cfg.timeline,
        full_mix_audio_gain=cfg.full_mix_audio_gain,
        stem_audio_gain=cfg.stem_audio_gain,
        project_slug=cfg.project_slug,
    )
    assert persisted_session_signature(cfg_editor_changed, session) == sig_before

    snapshot_path = root / "snapshot.yaml"
    write_session_snapshot(snapshot_path, cfg=cfg, session=session)

    snapshot_data = yaml.safe_load(snapshot_path.read_text(encoding="utf-8"))
    assert "editor" not in snapshot_data

    cfg2 = load_config(config_path=snapshot_path)
    session2 = session_from_cfg(cfg2, _round_trip_playlists(preset_root))
    actual = persisted_session_payload(cfg2, session2)

    assert actual == expected


def test_load_config_snapshot_resolves_switching_list_and_manifest_from_project(
    tmp_path: Path,
) -> None:
    """Child-process parse: snapshot must live in the project, loaded with project_root."""
    manifest_gain = AudioGainSettings(full_mix=1.5, stems=3.5)
    assert manifest_gain != AudioGainSettings()
    project_dir = tmp_path / "song"
    pack_root = tmp_path / "pack-presets"
    config_path = write_minimal_config(project_dir, pack_root)
    foo = project_dir / "presets" / "foo.milk"
    foo.parent.mkdir(parents=True)
    foo.write_text("MILK\n", encoding="utf-8")
    write_manifest(
        project_dir,
        slug="song",
        mix_filename="song.wav",
        original_path=tmp_path / "source.wav",
        demucs_model="htdemucs",
        separated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        audio_gain=manifest_gain,
    )

    cfg = load_config(config_path, project_dir)
    session = session_from_cfg(cfg, _round_trip_playlists(pack_root))
    session.layers["layer_1"].preset_switching = "on"
    session.layers["layer_1"].preset_list = [
        PresetListEntry(str(foo.resolve()), source="/packs/foo.milk")
    ]

    snapshot_path = project_dir / "cleave-render-snapshot.yaml"
    write_session_snapshot(snapshot_path, cfg=cfg, session=session)

    loaded = load_config(snapshot_path, project_dir)
    assert loaded.layers["layer_1"].preset_switching_list == [
        PresetListEntry(foo.resolve().as_posix(), source="/packs/foo.milk")
    ]
    assert loaded.full_mix_audio_gain == manifest_gain.full_mix
    assert loaded.stem_audio_gain == manifest_gain.stems

    tmp_copy = tmp_path / "outside" / "cleave-render-snapshot.yaml"
    tmp_copy.parent.mkdir()
    tmp_copy.write_text(snapshot_path.read_text(encoding="utf-8"), encoding="utf-8")
    loaded_tmp = load_config(tmp_copy, resource_dir())
    assert loaded_tmp.layers["layer_1"].preset_switching_list == [
        PresetListEntry(
            (tmp_copy.parent / "presets" / "foo.milk").resolve().as_posix(),
            source="/packs/foo.milk",
        )
    ]
    assert loaded_tmp.full_mix_audio_gain == DEFAULT_FULL_MIX_AUDIO_GAIN
    assert loaded_tmp.stem_audio_gain == DEFAULT_STEM_AUDIO_GAIN


def test_text_tracks_survive_a_save(tmp_path: Path) -> None:
    cfg, session, out_path = _snapshot_fixture(tmp_path)
    tracks = [
        text_track(
            TextClip(1.5, 4.25, "Caf\u00e9 au lait: yes"),
            TextClip(4.25, 6.0, "two\nlines\n"),
            TextClip(7.0, 8.0, ""),
            background_colour=(1, 2, 3),
        ),
        text_track(track_id="text_2", enabled=False, align="right"),
    ]
    session.overlays.text_tracks = list(tracks)
    write_session_snapshot(out_path, cfg=cfg, session=session)

    data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
    saved = parse_render_section(data)
    assert saved is not None and saved.overlays is not None
    assert saved.overlays.text_tracks == tuple(tracks)
    reopened = overlays_runtime_from_cfg(replace(cfg, render=saved))
    assert reopened.text_tracks == tracks


def test_deleted_text_tracks_do_not_come_back_from_the_file(tmp_path: Path) -> None:
    cfg, session, _ = _snapshot_fixture(tmp_path)
    session.overlays.text_tracks = [text_track(TextClip(1.0, 2.0, "Gone"))]
    write_session_snapshot(cfg.config_path, cfg=cfg, session=session)
    before = persisted_session_signature(cfg, session)
    session.overlays.text_tracks.clear()
    assert persisted_session_signature(cfg, session) != before
    write_session_snapshot(cfg.config_path, cfg=cfg, session=session)
    data = yaml.safe_load(cfg.config_path.read_text(encoding="utf-8"))
    assert data["render"]["overlays"]["text-tracks"] == []
