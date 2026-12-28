"""Tests for Cleave YAML config parsing and serialization."""

from __future__ import annotations

import ast
from dataclasses import replace
import io
from pathlib import Path

import pytest
import yaml

from cleave.config_schema.render.overlays import DEFAULT_RENDER_OVERLAY_PLACEMENT
from cleave.placement import CARD_SCALE_MAX, CardPlacement
from cleave.config import (
    VIZ_CONFIG_FILENAME,
    CleaveConfig,
    FadeConfig,
    FadeSideConfig,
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
    TimelineConfig,
    TimelineFadeGroupConfig,
    TimelineCutsConfig,
    VisualLimiterConfig,
    EditorConfig,
    clamp_audio_gain,
    clamp_effect_pct,
    dump_yaml,
    bundled_viz_template_path,
    ensure_project_viz_config,
    find_config_path,
    load_config,
    missing_preset_anchor_notification,
    project_viz_config_path,
    render_fps,
    project_resolution,
    _parse_layers,
)
from tests.support.config import default_highlight_rolloff_config, default_post_fx_config
from cleave.config_schema.descriptors import (
    ParseCtx,
    PersistCtx,
    parse_hex_colour,
)
from cleave.config_schema.editor import (
    DEFAULT_FULL_MIX_AUDIO_GAIN,
    DEFAULT_STEM_AUDIO_GAIN,
    DEFAULT_HELP_WIDTH,
    DEFAULT_INSPECTOR_WIDTH,
    DEFAULT_NOTIFICATION_DISPLAY_SEC,
    DEFAULT_HELP_SIDE,
    DEFAULT_NAVIGATOR_SIDE,
    DEFAULT_EDITOR_PREVIEW_QUALITY,
    DEFAULT_UI_SCALE,
    UI_SCALE_MAX,
    UI_SCALE_MIN,
    clamp_notification_display_sec,
    dump_editor_section,
    editor_config_from_settings,
    notification_display_label,
    parse_editor_section,
)
from cleave.config_schema.layers import (
    DEFAULT_LAYER_SLOTS,
    MAX_LAYER_COUNT,
    next_layer_slot,
    template_layer_entry,
)
from cleave.config_schema.project_render import (
    DEFAULT_RENDER_FPS,
)
from cleave.config_schema.project_resolution import (
    DEFAULT_RESOLUTION_HEIGHT,
    DEFAULT_RESOLUTION_WIDTH,
)
from cleave.config_schema.render import (
    FADE_CURVES,
    parse_render_section,
    persist_render,
)
from cleave.config_schema.timeline import parse_timeline_section, persist_timeline
from cleave.user_config import EditorSettings, user_config_path
from cleave.viz.session import (
    TuningSession,
    post_fx_runtime_from_cfg,
    timeline_runtime_from_cfg,
)
from cleave.paths import default_preset_root, default_texture_paths, repo_root
from cleave.stems import FOUR_STEM_NAMES
from cleave.timeline import SlotCue, TimelineLane
from tests.support.config import (
    TEST_LAYER_STEMS,
    slot_for_stem,
    write_minimal_config,
    write_user_config_file,
)

_LONG_PRESET = (
    "presets-cream-of-the-crop/Drawing/Dunes/"
    "LuxXx - Melt down the Engine inz+.milk"
)


def _preset_lines(dumped: str) -> list[str]:
    lines: list[str] = []
    collecting = False
    for line in dumped.splitlines():
        if line.strip().startswith("preset:"):
            collecting = True
            lines.append(line)
        elif collecting and line.startswith("      "):
            lines.append(line)
        elif collecting:
            break
    return lines


def _timeline_parse_ctx(
    slots: tuple[str, ...] = DEFAULT_LAYER_SLOTS,
) -> ParseCtx:
    return ParseCtx(layer_slots=slots)


def _layer_slots_raw(slots: list[str]) -> dict:
    stem_cycle = ["drums", "bass", "vocals", "other"]
    layers: dict = {}
    for slot in slots:
        stem = TEST_LAYER_STEMS.get(
            slot, stem_cycle[(int(slot.split("_")[1]) - 1) % len(stem_cycle)]
        )
        layers[slot] = {
            **template_layer_entry(slot, stem=stem),
            "preset": f"{stem}/{stem}.milk",
        }
    return layers


def _write_config_with_slots(
    project_dir: Path, preset_root: Path, slots: list[str], **overrides
) -> Path:
    data_overrides = {
        "layers": _layer_slots_raw(slots),
        "layer_z_order": list(slots),
    }
    data_overrides.update(overrides)
    return write_minimal_config(project_dir, preset_root, **data_overrides)


def _minimal_layers_raw(*, locked_slot: str | None = None) -> dict:
    layers: dict = {}
    for slot in DEFAULT_LAYER_SLOTS:
        stem = TEST_LAYER_STEMS[slot]
        entry: dict = {
            **template_layer_entry(slot, stem=stem),
            "preset": f"{stem}/anchor.milk",
        }
        if slot == locked_slot:
            entry["locked"] = True
        layers[slot] = entry
    return layers


def test_dump_yaml_keeps_long_preset_on_one_line() -> None:
    data = {"layers": {"layer_1": {"stem": "drums", "preset": _LONG_PRESET}}}
    buf = io.StringIO()
    dump_yaml(data, buf)
    dumped = buf.getvalue()

    assert len(_preset_lines(dumped)) == 1
    loaded = yaml.safe_load(dumped)["layers"]["layer_1"]["preset"]
    assert loaded == _LONG_PRESET


def test_parse_layers_reads_locked_true() -> None:
    preset_root = Path("/tmp/presets")
    layers, _ = _parse_layers(
        {"layers": _minimal_layers_raw(locked_slot="layer_1")},
        preset_root,
    )
    assert layers["layer_1"].locked is True
    for slot in DEFAULT_LAYER_SLOTS:
        if slot != "layer_1":
            assert layers[slot].locked is False


def test_clamp_effect_pct() -> None:
    assert clamp_effect_pct(-5) == 0
    assert clamp_effect_pct(150) == 100
    assert clamp_effect_pct(42.4) == 42


def test_clamp_audio_gain() -> None:
    assert clamp_audio_gain(-1) == 0
    assert clamp_audio_gain(3.0) == 3.0
    assert clamp_audio_gain(6.0) == 5.0
    assert clamp_audio_gain(1.25) == 1.25


def test_clamp_notification_display_sec() -> None:
    assert clamp_notification_display_sec(5) == 5
    assert clamp_notification_display_sec(-1) == 0
    assert clamp_notification_display_sec(99) == 20
    assert notification_display_label(0) == "until dismissed"
    assert notification_display_label(5) == "5s"


def test_editor_config_from_settings_defaults() -> None:
    cfg = editor_config_from_settings()
    assert not hasattr(cfg, "upscale")
    assert cfg.preview_quality == DEFAULT_EDITOR_PREVIEW_QUALITY
    assert cfg.notification_display_sec == DEFAULT_NOTIFICATION_DISPLAY_SEC
    assert cfg.inspector_width == DEFAULT_INSPECTOR_WIDTH == 600
    assert cfg.help_width == DEFAULT_HELP_WIDTH == DEFAULT_INSPECTOR_WIDTH
    assert cfg.navigator_side == DEFAULT_NAVIGATOR_SIDE == "right"
    assert cfg.help_side == DEFAULT_HELP_SIDE == "right"


def test_editor_config_from_settings_uses_user_editor() -> None:
    editor = EditorSettings(
        preview_quality="performance",
        notification_display_sec=5,
        audio_latency_ms=0,
        inspector_width=640,
        help_width=360,
        navigator_height=300,
        ui_scale=150,
        navigator_side="right",
        help_side="left",
    )
    cfg = editor_config_from_settings(editor)
    assert cfg.preview_quality == "performance"
    assert cfg.notification_display_sec == 5
    assert cfg.inspector_width == 640
    assert cfg.help_width == 360
    assert cfg.navigator_height == 300
    assert cfg.ui_scale == 150
    assert cfg.navigator_side == "right"
    assert cfg.help_side == "left"


def test_parse_editor_section_clamps_ui_scale() -> None:
    assert parse_editor_section({}).ui_scale == DEFAULT_UI_SCALE
    assert parse_editor_section({"editor": {"ui_scale": 130}}).ui_scale == 130
    assert parse_editor_section({"editor": {"ui_scale": 10}}).ui_scale == UI_SCALE_MIN
    assert parse_editor_section({"editor": {"ui_scale": 900}}).ui_scale == UI_SCALE_MAX


def test_persisted_session_payload_omits_editor() -> None:
    cfg = CleaveConfig(
        paths=PathsConfig(
            preset_root=Path("/tmp/presets"),
            texture_paths=(Path("/tmp/textures"),),
        ),
        layers={},
        editor=EditorConfig(
            preview_quality="performance",
        ),
        config_path=Path("/tmp/cleave-viz.yaml"),
        user_config_path=user_config_path(),
        layer_z_order=[],
        render=RenderConfig(),
        timeline=None,
    )
    from cleave.config_schema.persist import persisted_session_payload

    out = persisted_session_payload(cfg, TuningSession(layer_z_order=[]))
    assert "editor" not in out
    assert "layer_z_order" in out
    assert "layers" in out


def test_load_config_uses_project_slug_from_manifest(minimal_project: Path) -> None:
    from datetime import datetime, timezone

    from cleave.project import write_manifest

    write_manifest(
        minimal_project,
        slug="cleave-test",
        mix_filename="cleave-test.wav",
        original_path=minimal_project / "cleave-test.wav",
        demucs_model="htdemucs",
        separated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    cfg = load_config(project_root=minimal_project)
    assert cfg.project_slug == "cleave-test"


def test_load_config_defaults_project_slug_without_manifest(
    minimal_project: Path,
) -> None:
    cfg = load_config(project_root=minimal_project)
    assert cfg.project_slug == "render"


def test_layers_in_z_order_matches_reversed_layer_z_order() -> None:
    layer_z_order = ["layer_4", "layer_2", "layer_3", "layer_1"]
    cfg = CleaveConfig(
        paths=PathsConfig(
            preset_root=Path("/tmp/presets"),
            texture_paths=(Path("/tmp/textures"),),
        ),
        layers={
            slot: LayerConfig(
                preset=Path(
                    f"/tmp/presets/{TEST_LAYER_STEMS[slot]}/anchor.milk"
                ),
                stem=TEST_LAYER_STEMS[slot],
            )
            for slot in DEFAULT_LAYER_SLOTS
        },
        editor=EditorConfig(),
        config_path=Path("/tmp/cleave.config.yaml"),
        user_config_path=user_config_path(),
        layer_z_order=layer_z_order,
    )
    names = [name for name, _ in cfg.layers_in_z_order()]
    assert names == list(reversed(layer_z_order))


def test_load_config_clamps_audio_gain(tmp_path: Path) -> None:
    from datetime import datetime, timezone

    from cleave.project import save_audio_gain_settings, write_manifest

    preset_root = tmp_path / "presets"
    project_dir = tmp_path / "project"
    write_minimal_config(project_dir, preset_root)
    cfg_path = project_dir / VIZ_CONFIG_FILENAME
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    data["layers"]["layer_1"]["audio_gain"] = -1
    with cfg_path.open("w", encoding="utf-8") as handle:
        dump_yaml(data, handle)
    write_manifest(
        project_dir,
        slug="project",
        mix_filename="project.wav",
        original_path=tmp_path / "source.wav",
        demucs_model="htdemucs",
        separated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    save_audio_gain_settings(project_dir, full_mix=6.0, stems=-1.0)

    cfg = load_config(project_root=project_dir)
    assert cfg.full_mix_audio_gain == 5.0
    assert cfg.stem_audio_gain == 0.0
    assert cfg.layers["layer_1"].audio_gain == 0.0


def test_load_config_reads_mix_blend_and_the_mixer_audio_line(tmp_path: Path) -> None:
    preset_root = tmp_path / "presets"
    project_dir = tmp_path / "project"
    write_minimal_config(project_dir, preset_root)
    cfg_path = project_dir / VIZ_CONFIG_FILENAME
    cfg = load_config(project_root=project_dir)
    assert cfg.layers["layer_1"].mix_blend_pct == 0
    assert cfg.mixer_audio_line is False
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    data["layers"]["layer_1"]["mix_blend"] = 150
    data["mixer"] = {"audio_line": True}
    with cfg_path.open("w", encoding="utf-8") as handle:
        dump_yaml(data, handle)
    cfg = load_config(project_root=project_dir)
    assert cfg.layers["layer_1"].mix_blend_pct == 100
    assert cfg.mixer_audio_line is True


def test_parse_layers_reads_effects() -> None:
    preset_root = Path("/tmp/presets")
    layers_raw = _minimal_layers_raw()
    layers_raw["layer_1"]["effects"] = {"pulse": {"onset": 75}}
    layers, _ = _parse_layers({"layers": layers_raw}, preset_root)
    assert layers["layer_1"].effects == {"pulse": {"onset": 75}}
    assert layers["layer_2"].effects == {}


def test_parse_layers_rejects_invalid_effect() -> None:
    preset_root = Path("/tmp/presets")
    layers_raw = _minimal_layers_raw()
    layers_raw["layer_1"]["effects"] = {"ripple": {"onset": 10}}
    with pytest.raises(ValueError, match="unknown effect"):
        _parse_layers({"layers": layers_raw}, preset_root)


def test_find_config_path_cli_override_wins(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    project_config = project / VIZ_CONFIG_FILENAME
    project_config.write_text("editor: {}\n", encoding="utf-8")

    override = tmp_path / "override.yaml"
    override.write_text("editor: {}\n", encoding="utf-8")

    found = find_config_path(config_path=override, project_root=project)
    assert found == override.resolve()


def test_find_config_path_project_config(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    project_config = project / VIZ_CONFIG_FILENAME
    project_config.write_text("editor: {}\n", encoding="utf-8")

    found = find_config_path(project_root=project)
    assert found == project_config.resolve()


def test_find_config_path_missing_project_config_returns_none(tmp_path: Path) -> None:
    found = find_config_path(project_root=tmp_path / "no-config-here")
    assert found is None


def test_load_config_missing_project_config_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="no cleave-viz.yaml found"):
        load_config(project_root=tmp_path / "no-config-here")


def test_bundled_template_is_not_repo_root() -> None:
    template = bundled_viz_template_path()
    assert template == (repo_root() / "assets" / "project-templates" / VIZ_CONFIG_FILENAME).resolve()
    assert template.is_file()
    assert not (repo_root() / VIZ_CONFIG_FILENAME).is_file()


def test_find_config_path_does_not_use_bundled_template() -> None:
    template = bundled_viz_template_path()
    assert find_config_path(project_root=repo_root()) is None
    assert find_config_path(project_root=template.parent) is None
    assert find_config_path(config_path=template) == template.resolve()


def test_load_config_defaults_follow_data_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path / "data"))
    user_cfg_path = tmp_path / "user-config.yaml"
    project_dir = tmp_path / "project"
    write_minimal_config(project_dir, tmp_path / "unused-presets")
    cfg_path = project_dir / VIZ_CONFIG_FILENAME
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    del data["paths"]
    with cfg_path.open("w", encoding="utf-8") as handle:
        dump_yaml(data, handle)

    cfg = load_config(project_root=project_dir, user_config_path=user_cfg_path)
    assert cfg.paths.preset_root == default_preset_root()
    assert cfg.paths.texture_paths == default_texture_paths()


def test_load_config_project_paths_override_user_paths(tmp_path: Path) -> None:
    user_preset = tmp_path / "user-presets"
    user_texture = tmp_path / "user-textures"
    user_texture.mkdir()
    user_preset.mkdir()

    project_preset = tmp_path / "project-presets"
    project_texture = tmp_path / "project-textures"

    user_cfg_path = tmp_path / "user-config.yaml"
    write_user_config_file(
        user_cfg_path,
        preset_root=user_preset,
        texture_paths=(user_texture,),
    )

    project_dir = tmp_path / "project"
    write_minimal_config(
        project_dir,
        project_preset,
        paths={
            "preset_root": str(project_preset),
            "texture_paths": [str(project_texture)],
        },
    )

    cfg = load_config(project_root=project_dir, user_config_path=user_cfg_path)
    assert cfg.paths.preset_root == project_preset.resolve()
    assert cfg.paths.texture_paths == (project_texture.resolve(),)


def test_load_config_user_paths_when_project_omits_paths(tmp_path: Path) -> None:
    user_preset = tmp_path / "user-presets"
    user_texture = tmp_path / "user-textures"
    user_texture.mkdir()

    user_cfg_path = tmp_path / "user-config.yaml"
    write_user_config_file(
        user_cfg_path,
        preset_root=user_preset,
        texture_paths=(user_texture,),
    )

    project_dir = tmp_path / "project"
    write_minimal_config(project_dir, user_preset)
    cfg_path = project_dir / VIZ_CONFIG_FILENAME
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    del data["paths"]
    with cfg_path.open("w", encoding="utf-8") as handle:
        dump_yaml(data, handle)

    cfg = load_config(project_root=project_dir, user_config_path=user_cfg_path)
    assert cfg.paths.preset_root == user_preset.resolve()
    assert cfg.paths.texture_paths == (user_texture.resolve(),)


def test_load_config_editor_settings_from_user_config(tmp_path: Path) -> None:
    editor = EditorSettings(
        preview_quality="performance",
        notification_display_sec=5,
        audio_latency_ms=0,
    )
    user_cfg_path = tmp_path / "user-config.yaml"
    write_user_config_file(user_cfg_path, editor=editor)

    project_dir = tmp_path / "project"
    preset_root = tmp_path / "presets"
    write_minimal_config(project_dir, preset_root)

    cfg = load_config(project_root=project_dir, user_config_path=user_cfg_path)
    assert cfg.editor.preview_quality == "performance"
    assert cfg.editor.notification_display_sec == 5
    assert cfg.user_config_path == user_cfg_path.resolve()


def test_load_config_ignores_editor_fields_in_project_yaml(tmp_path: Path) -> None:
    user_editor = EditorSettings(
        preview_quality="performance",
        notification_display_sec=5,
        audio_latency_ms=0,
    )
    user_cfg_path = tmp_path / "user-config.yaml"
    write_user_config_file(user_cfg_path, editor=user_editor)

    project_dir = tmp_path / "project"
    preset_root = tmp_path / "presets"
    write_minimal_config(
        project_dir,
        preset_root,
        editor={
            "name": "cleave-test",
            "audio_gain": 4.0,
            "preview_quality": "ultra-performance",
            "width": 640,
            "height": 360,
            "upscale": 3.0,
        },
    )

    cfg = load_config(project_root=project_dir, user_config_path=user_cfg_path)
    assert cfg.editor.preview_quality == "performance"
    assert cfg.full_mix_audio_gain == DEFAULT_FULL_MIX_AUDIO_GAIN
    assert cfg.stem_audio_gain == DEFAULT_STEM_AUDIO_GAIN


def test_load_config_round_trip(minimal_project: Path) -> None:
    cfg = load_config(project_root=minimal_project)
    assert cfg.config_path == (minimal_project / VIZ_CONFIG_FILENAME).resolve()
    assert set(cfg.layers) == set(DEFAULT_LAYER_SLOTS)
    assert cfg.paths.preset_root.is_dir()
    for slot in DEFAULT_LAYER_SLOTS:
        assert cfg.layers[slot].preset.is_file()


def test_repo_template_omits_editor_section_and_paths() -> None:
    data = yaml.safe_load(bundled_viz_template_path().read_text(encoding="utf-8"))
    assert "editor" not in data
    assert "paths" not in data
    assert "layers" in data
    assert "render" in data
    assert "hdr_compositing" not in data.get("render", {})


def test_load_config_repo_template() -> None:
    cfg = load_config(config_path=bundled_viz_template_path())
    assert cfg.layers["layer_1"].preset_switching == "on"
    assert cfg.layers["layer_1"].preset_switching_trigger == "projectm"
    for layer in cfg.layers.values():
        assert layer.preset_switching in ("off", "on")


@pytest.mark.parametrize("stem_count", [4, 6])
def test_new_projects_start_in_the_split_layout(stem_count: int) -> None:
    template = bundled_viz_template_path(stem_count)
    data = yaml.safe_load(template.read_text(encoding="utf-8"))
    assert data["render"]["layout"]["mode"] == "split"


def test_split_template_mode_loads() -> None:
    cfg = load_config(config_path=bundled_viz_template_path())
    assert cfg.render.layout.mode == "split"


def test_ensure_project_viz_config_copies_template_without_editor(
    tmp_path: Path,
) -> None:
    project = tmp_path / "projects" / "song"
    dst = ensure_project_viz_config(project)
    assert dst == project_viz_config_path(project)
    assert dst.is_file()
    data = yaml.safe_load(dst.read_text(encoding="utf-8"))
    assert "editor" not in data
    assert "paths" not in data


def test_ensure_project_viz_config_is_loadable(tmp_path: Path) -> None:
    project = tmp_path / "projects" / "song"
    ensure_project_viz_config(project)
    cfg = load_config(project_root=project)
    assert cfg.layers["layer_1"].preset_switching == "on"
    assert cfg.layers["layer_1"].preset_switching_trigger == "projectm"


def test_ensure_project_viz_config_skips_existing(tmp_path: Path) -> None:
    project = tmp_path / "projects" / "song"
    project.mkdir(parents=True)
    existing = project / VIZ_CONFIG_FILENAME
    existing.write_text("custom: true\n", encoding="utf-8")

    dst = ensure_project_viz_config(project)
    assert dst == existing.resolve()
    assert existing.read_text(encoding="utf-8") == "custom: true\n"


def _write_invalid_config(project_dir: Path, preset_root: Path, **overrides) -> Path:
    return write_minimal_config(project_dir, preset_root, **overrides)


@pytest.mark.parametrize(
    ("overrides", "match"),
    [
        (
            {"layer_z_order": ["layer_1", "layer_2", "layer_3"]},
            "layer_z_order must contain exactly",
        ),
        (
            {
                "layers": {
                    **{
                        slot: {
                            **template_layer_entry(slot, stem=TEST_LAYER_STEMS[slot]),
                            "preset": (
                                f"{TEST_LAYER_STEMS[slot]}/"
                                f"{TEST_LAYER_STEMS[slot]}.milk"
                            ),
                        }
                        for slot in DEFAULT_LAYER_SLOTS
                    },
                    "guitars": {"stem": "drums", "preset": "guitars/guitars.milk"},
                }
            },
            "invalid layer key",
        ),
        (
            {"layers": {}},
            "layers section must contain at least one layer",
        ),
        (
            {
                "layers": {
                    "layer_0": {
                        **template_layer_entry("layer_1", stem="drums"),
                        "preset": "drums/drums.milk",
                    }
                }
            },
            "invalid layer key 'layer_0'",
        ),
        (
            {
                "layers": {
                    "layer_9": {
                        **template_layer_entry("layer_1", stem="drums"),
                        "preset": "drums/drums.milk",
                    }
                }
            },
            "invalid layer key 'layer_9'",
        ),
        (
            {
                "layers": {
                    slot: {
                        **template_layer_entry(slot, stem=TEST_LAYER_STEMS[slot]),
                        "preset": (
                            f"{TEST_LAYER_STEMS[slot]}/"
                            f"{TEST_LAYER_STEMS[slot]}.milk"
                        ),
                        "blend_mode": "overlay" if slot == "layer_1" else "screen",
                    }
                    for slot in DEFAULT_LAYER_SLOTS
                }
            },
            "blend_mode must be one of",
        ),
    ],
)
def test_load_config_validation_errors(
    tmp_path: Path, overrides: dict, match: str
) -> None:
    preset_root = tmp_path / "presets"
    project_dir = tmp_path / "project"
    _write_invalid_config(project_dir, preset_root, **overrides)
    with pytest.raises(ValueError, match=match):
        load_config(project_root=project_dir)


_OVERLAY_YAML = """\
render:
  overlays:
    opening-card:
      enabled: true
      title:
        content: |
          Cleave Final Render
        font-size: 24
        font-colour: "#ffffff"
        background-colour: "#3333ff"
        margin-bottom: 10
      body:
        content: |
          Place anything you like here
          Like musician names, year of release etc.
          Edit the cleave-viz.yaml to modify this message, colours etc.
        font-size: 18
        colour: "#ffffff"
        background-colour: "#3333ff"
      animation:
        type: fade
        slide-direction: left
        appear-at: 10
        display-time: 30
      placement:
        anchor: bottom-left
        x: 0.1
        y: 1.02
        scale: 9
      background:
        padding: 20
        colour: "#000000"
        opacity: 0.7
        border:
          colour: "#ffffff"
          width: 4
    closing-card:
      enabled: true
      title:
        content: |
          Closing
        font-size: 24
        font-colour: "#ffffff"
      body:
        content: |
          End credits
        font-size: 18
        colour: "#ffffff"
      animation:
        type: fade
        slide-direction: left
        ends-at: end
        display-time: 30
      placement:
        anchor: bottom-left
        x: 0.1
        y: 1.02
        scale: 9
      background:
        padding: 20
        colour: "#000000"
        opacity: 0.7
        border:
          colour: "#ffffff"
          width: 4
"""


def _expected_opening_card() -> RenderOverlayCardConfig:
    return RenderOverlayCardConfig(
        enabled=True,
        title=RenderOverlayTextBlockConfig(
            content="Cleave Final Render",
            font="monospace",
            font_size=24,
            colour=(255, 255, 255),
            background_colour=(51, 51, 255),
            margin_bottom=10,
        ),
        body=RenderOverlayTextBlockConfig(
            content=(
                "Place anything you like here\n"
                "Like musician names, year of release etc.\n"
                "Edit the cleave-viz.yaml to modify this message, colours etc."
            ),
            font="monospace",
            font_size=18,
            colour=(255, 255, 255),
            background_colour=(51, 51, 255),
        ),
        animation=RenderOverlayAnimationConfig(
            type="fade",
            slide_direction="left",
            duration=0.8,
            easing="expo",
            appear_at=10.0,
            display_time=30.0,
        ),
        # The scale is held to its range, and y may hang the card off the frame.
        placement=CardPlacement("bottom-left", 0.1, 1.02, CARD_SCALE_MAX),
        background=RenderOverlayBackgroundConfig(
            padding=20,
            colour=(0, 0, 0),
            opacity=0.7,
            border=RenderOverlayBorderConfig(colour=(255, 255, 255), width=4),
        ),
    )


def test_parse_overlay_full_template() -> None:
    data = yaml.safe_load(_OVERLAY_YAML)
    render = parse_render_section(data)
    assert render is not None
    overlays = render.overlays
    assert overlays is not None
    assert overlays.opening_card == _expected_opening_card()
    assert overlays.closing_card.animation == RenderOverlayClosingAnimationConfig(
        type="fade",
        slide_direction="left",
        duration=0.8,
        easing="expo",
        ends_at=None,
        display_time=30.0,
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("#123", (0x11, 0x22, 0x33)),
        ("#ffaa00", (255, 170, 0)),
        ("#223344", (34, 51, 68)),
    ],
)
def testparse_hex_colour(value: str, expected: tuple[int, int, int]) -> None:
    assert parse_hex_colour(value, "test.colour") == expected


def test_parse_overlay_empty_background_colour() -> None:
    data = yaml.safe_load(_OVERLAY_YAML)
    data["render"]["overlays"]["opening-card"]["body"]["background-colour"] = ""
    render = parse_render_section(data)
    assert render is not None
    assert render.overlays is not None
    assert render.overlays.opening_card.body.background_colour is None
    assert render.overlays.opening_card.title.background_colour == (51, 51, 255)


def test_parse_overlay_missing_background_colour() -> None:
    data = yaml.safe_load(_OVERLAY_YAML)
    del data["render"]["overlays"]["opening-card"]["title"]["background-colour"]
    render = parse_render_section(data)
    assert render is not None
    assert render.overlays is not None
    assert render.overlays.opening_card.title.background_colour is None


def test_parse_overlay_rejects_invalid_anchor() -> None:
    data = yaml.safe_load(_OVERLAY_YAML)
    data["render"]["overlays"]["opening-card"]["placement"]["anchor"] = "middle"
    with pytest.raises(ValueError, match="render.overlays.opening-card.placement.anchor must be one of"):
        parse_render_section(data)


def test_a_card_without_placement_sits_at_the_default_spot() -> None:
    """A project from before placement: its position and margin are skipped."""
    data = yaml.safe_load(_OVERLAY_YAML)
    card = data["render"]["overlays"]["opening-card"]
    del card["placement"]
    card["position"] = "top-right"
    card["background"]["margin"] = 40
    render = parse_render_section(data)
    assert render is not None and render.overlays is not None
    assert render.overlays.opening_card.placement == DEFAULT_RENDER_OVERLAY_PLACEMENT


def test_parse_overlay_closing_ends_at_keeps_fractions() -> None:
    data = yaml.safe_load(_OVERLAY_YAML)
    data["render"]["overlays"]["closing-card"]["animation"]["ends-at"] = 200.7
    render = parse_render_section(data)
    assert render is not None and render.overlays is not None
    assert render.overlays.closing_card.animation.ends_at == 200.7


def test_parse_overlay_closing_ends_at_defaults_to_end() -> None:
    data = yaml.safe_load(_OVERLAY_YAML)
    del data["render"]["overlays"]["closing-card"]["animation"]["ends-at"]
    render = parse_render_section(data)
    assert render is not None and render.overlays is not None
    assert render.overlays.closing_card.animation.ends_at is None


def test_parse_overlay_locked_defaults_false() -> None:
    data = yaml.safe_load(_OVERLAY_YAML)
    render = parse_render_section(data)
    assert render is not None and render.overlays is not None
    assert render.overlays.locked is False


def test_parse_overlay_locked_true() -> None:
    data = yaml.safe_load(_OVERLAY_YAML)
    data["render"]["overlays"]["locked"] = True
    render = parse_render_section(data)
    assert render is not None and render.overlays is not None
    assert render.overlays.locked is True


def test_parse_post_fx_locked_true() -> None:
    render = parse_render_section({"render": {"post_fx": {"locked": True}}})
    assert render is not None and render.post_fx is not None
    assert render.post_fx.locked is True


def test_parse_render_section_ignores_legacy_size_keys() -> None:
    render = parse_render_section(
        {"render": {"fps": 24, "width": 640, "height": 360}}
    )
    assert render is not None
    assert not hasattr(render, "width")
    assert not hasattr(render, "height")
    assert not hasattr(render, "fps")


def test_load_config_render_size_defaults_without_project_yaml(
    minimal_project: Path,
) -> None:
    cfg = load_config(project_root=minimal_project)
    assert cfg.resolution_width == DEFAULT_RESOLUTION_WIDTH
    assert cfg.resolution_height == DEFAULT_RESOLUTION_HEIGHT
    assert cfg.render_fps == DEFAULT_RENDER_FPS
    assert project_resolution(cfg) == (DEFAULT_RESOLUTION_WIDTH, DEFAULT_RESOLUTION_HEIGHT)
    assert render_fps(cfg) == DEFAULT_RENDER_FPS


def test_load_config_resolution_and_fps_from_project_yaml(tmp_path: Path) -> None:
    from datetime import datetime, timezone

    from cleave.project import (
        ProjectRenderSettings,
        save_render_settings,
        save_resolution_settings,
        write_manifest,
    )

    preset_root = tmp_path / "presets"
    project_dir = tmp_path / "project"
    write_minimal_config(project_dir, preset_root)
    write_manifest(
        project_dir,
        slug="project",
        mix_filename="project.wav",
        original_path=tmp_path / "source.wav",
        demucs_model="htdemucs",
        separated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    save_resolution_settings(project_dir, width=3840, height=2160)
    save_render_settings(
        project_dir,
        ProjectRenderSettings(
            fps=24,
            quality="high",
            format="hdr10",
            hdr_peak_nits=1600,
            sdr_white_nits=250,
        ),
    )

    cfg = load_config(project_root=project_dir)
    assert cfg.resolution_width == 3840
    assert cfg.resolution_height == 2160
    assert cfg.render_fps == 24
    assert cfg.render_quality == "high"
    assert cfg.render_format == "hdr10"
    assert cfg.render_hdr_peak_nits == 1600
    assert cfg.render_sdr_white_nits == 250
    assert project_resolution(cfg) == (3840, 2160)
    assert render_fps(cfg) == 24


def test_parse_post_fx_defaults() -> None:
    data = yaml.safe_load(
        """\
render:
  post_fx:
    fade:
      fade_in:
        start: 0
        end: 12
      fade_out:
        start: 3
        end: 0
"""
    )
    render = parse_render_section(data)
    assert render == RenderConfig(
        overlays=None,
        post_fx=default_post_fx_config(
            fade=FadeConfig(
                enabled=True,
                fade_in=FadeSideConfig(start=0.0, end=12.0, type="smoothstep"),
                fade_out=FadeSideConfig(start=3.0, end=0.0, type="smoothstep"),
            ),
        ),
    )


def test_parse_post_fx_fade_enforces_window() -> None:
    data = yaml.safe_load(
        """\
render:
  post_fx:
    fade:
      fade_in:
        start: 10
        end: 4
      fade_out:
        start: 1
        end: 3
"""
    )
    render = parse_render_section(data)
    assert render is not None
    assert render.post_fx is not None
    fade = render.post_fx.fade
    assert fade.fade_in.start == 10.0
    assert fade.fade_in.end == 10.0
    assert fade.fade_out.end == 3.0
    assert fade.fade_out.start == 3.0


@pytest.mark.parametrize("curve", FADE_CURVES)
def test_parse_post_fx_fade_valid_curves(curve: str) -> None:
    data = yaml.safe_load(
        f"""\
render:
  post_fx:
    fade:
      fade_in:
        type: {curve}
"""
    )
    render = parse_render_section(data)
    assert render is not None
    assert render.post_fx is not None
    assert render.post_fx.fade.fade_in.type == curve


def test_parse_post_fx_fade_rejects_invalid_curve() -> None:
    data = yaml.safe_load(
        """\
render:
  post_fx:
    fade:
      fade_in:
        type: ease_out_back
"""
    )
    with pytest.raises(ValueError, match="type must be one of"):
        parse_render_section(data)


def test_post_fx_runtime_from_cfg_copies_fade() -> None:
    from types import SimpleNamespace

    post_fx = default_post_fx_config(
        fade=FadeConfig(
            enabled=False,
            fade_in=FadeSideConfig(start=1.0, end=8.0, type="linear"),
            fade_out=FadeSideConfig(start=6.0, end=2.0, type="ease_out_expo"),
        ),
    )
    cfg = SimpleNamespace(render=SimpleNamespace(post_fx=post_fx))
    runtime = post_fx_runtime_from_cfg(cfg)
    assert runtime.fade.fade_in.start == 1.0
    assert runtime.fade.fade_in.end == 8.0
    assert runtime.fade.fade_in.type == "linear"
    assert runtime.fade.fade_out.start == 6.0
    assert runtime.fade.fade_out.end == 2.0
    assert runtime.fade.fade_out.type == "ease_out_expo"
    assert runtime.fade.enabled is False


def test_parse_layout_highlight_rolloff_defaults() -> None:
    data = yaml.safe_load(
        """\
render:
  layout:
    highlight_rolloff:
      threshold_pct: 82
"""
    )
    render = parse_render_section(data)
    assert render is not None
    assert render.layout is not None
    hr = render.layout.highlight_rolloff
    assert hr.mode == "composite"
    assert hr.curve == "rolloff"
    assert hr.threshold_pct == 82
    assert hr.ceiling_pct == 80
    assert hr.strength_pct == 70
    assert hr.softness_pct == 40


def test_parse_layout_chroma_boost_defaults() -> None:
    data = yaml.safe_load(
        """\
render:
  layout:
    chroma_boost:
      amount_pct: 40
"""
    )
    render = parse_render_section(data)
    assert render is not None
    assert render.layout is not None
    cb = render.layout.chroma_boost
    assert cb.enabled is False
    assert cb.mode == "composite"
    assert cb.variant == "vibrance"
    assert cb.amount_pct == 40


@pytest.mark.parametrize("variant", ("saturation", "vibrance"))
def test_parse_layout_chroma_boost_valid_variants(variant: str) -> None:
    data = yaml.safe_load(
        f"""\
render:
  layout:
    chroma_boost:
      variant: {variant}
"""
    )
    render = parse_render_section(data)
    assert render is not None
    assert render.layout is not None
    assert render.layout.chroma_boost.variant == variant


@pytest.mark.parametrize("mode", ("per_layer", "composite"))
def test_parse_layout_chroma_boost_valid_modes(mode: str) -> None:
    data = yaml.safe_load(
        f"""\
render:
  layout:
    chroma_boost:
      mode: {mode}
"""
    )
    render = parse_render_section(data)
    assert render is not None
    assert render.layout is not None
    assert render.layout.chroma_boost.mode == mode


@pytest.mark.parametrize("curve", ("rolloff", "smoothstep", "aces_fit"))
def test_parse_layout_highlight_rolloff_valid_curves(curve: str) -> None:
    data = yaml.safe_load(
        f"""\
render:
  layout:
    highlight_rolloff:
      curve: {curve}
"""
    )
    render = parse_render_section(data)
    assert render is not None
    assert render.layout is not None
    assert render.layout.highlight_rolloff.curve == curve


@pytest.mark.parametrize("mode", ("per_layer", "composite"))
def test_parse_layout_highlight_rolloff_valid_modes(mode: str) -> None:
    data = yaml.safe_load(
        f"""\
render:
  layout:
    highlight_rolloff:
      mode: {mode}
"""
    )
    render = parse_render_section(data)
    assert render is not None
    assert render.layout is not None
    assert render.layout.highlight_rolloff.mode == mode


def test_parse_layout_highlight_rolloff_rejects_invalid_curve() -> None:
    data = yaml.safe_load(
        """\
render:
  layout:
    highlight_rolloff:
      curve: reinhard
"""
    )
    with pytest.raises(ValueError, match="curve must be one of"):
        parse_render_section(data)


def test_parse_layout_highlight_rolloff_rejects_invalid_mode() -> None:
    data = yaml.safe_load(
        """\
render:
  layout:
    highlight_rolloff:
      mode: reinhard
"""
    )
    with pytest.raises(ValueError, match="mode must be one of"):
        parse_render_section(data)


@pytest.mark.parametrize(
    "block,section", (("layout", "highlight_rolloff"), ("layout", "chroma_boost"))
)
def test_parse_mode_off_points_to_enabled(block: str, section: str) -> None:
    data = yaml.safe_load(
        f"""\
render:
  {block}:
    {section}:
      mode: off
"""
    )
    with pytest.raises(ValueError, match=rf"{section}\.enabled: false"):
        parse_render_section(data)


@pytest.mark.parametrize(
    "block,section",
    (
        ("post_fx", "fade"),
        ("layout", "highlight_rolloff"),
        ("layout", "chroma_boost"),
        ("layout", "limiter"),
    ),
)
def test_parse_child_enabled(block: str, section: str) -> None:
    data = yaml.safe_load(
        f"""\
render:
  {block}:
    {section}:
      enabled: false
"""
    )
    render = parse_render_section(data)
    assert render is not None and getattr(render, block) is not None
    assert getattr(getattr(render, block), section).enabled is False


def test_parse_layout_highlight_rolloff_clamps() -> None:
    data = yaml.safe_load(
        """\
render:
  layout:
    highlight_rolloff:
      threshold_pct: 10
      ceiling_pct: 80
      strength_pct: 250
      softness_pct: -5
"""
    )
    render = parse_render_section(data)
    assert render is not None
    hr = render.layout.highlight_rolloff
    assert hr.threshold_pct == 10
    assert hr.ceiling_pct == 10
    assert hr.strength_pct == 200
    assert hr.softness_pct == 0


def test_load_config_render_none_without_overlay_section(
    minimal_project: Path,
) -> None:
    cfg = load_config(project_root=minimal_project)
    assert cfg.render is None


def test_load_config_missing_preset_file(tmp_path: Path) -> None:
    preset_root = tmp_path / "presets"
    project_dir = tmp_path / "project"
    write_minimal_config(project_dir, preset_root)
    cfg_path = project_dir / VIZ_CONFIG_FILENAME
    text = cfg_path.read_text(encoding="utf-8").replace(
        "drums/drums.milk", "drums/missing.milk"
    )
    cfg_path.write_text(text, encoding="utf-8")
    cfg = load_config(project_root=project_dir)
    assert not cfg.layers["layer_1"].preset.exists()
    assert missing_preset_anchor_notification(
        {slot: layer.preset for slot, layer in cfg.layers.items()},
        cfg.layer_z_order,
    ) == (
        f"Layer {cfg.layer_z_order.index('layer_1') + 1}: missing preset anchor"
    )


def test_missing_preset_anchor_notification_plural(tmp_path: Path) -> None:
    from cleave.config import missing_preset_anchors

    layers = {
        "layer_1": LayerConfig(preset=tmp_path / "a.milk", stem="drums"),
        "layer_2": LayerConfig(preset=tmp_path / "b.milk", stem="bass"),
    }
    paths = {slot: layer.preset for slot, layer in layers.items()}
    assert missing_preset_anchors(paths) == [
        ("layer_1", layers["layer_1"].preset),
        ("layer_2", layers["layer_2"].preset),
    ]
    assert missing_preset_anchor_notification(paths, ["layer_2", "layer_1"]) == (
        "Layers 1, 2: missing preset anchors"
    )
    assert missing_preset_anchor_notification(
        paths, ["layer_3", "layer_2", "layer_4", "layer_1"]
    ) == ("Layers 2, 4: missing preset anchors")


def test_parse_timeline_defaults_enabled_true() -> None:
    timeline = parse_timeline_section(
        {"timeline": {}},
        _timeline_parse_ctx(),
    )
    assert timeline == TimelineConfig(enabled=True, lanes={})
    assert timeline.locked is False
    assert timeline.cuts == TimelineCutsConfig()
    assert timeline.placement_snap == "beat"


def test_parse_timeline_centres_soft_fades_unless_told_not_to() -> None:
    def cuts(raw: dict) -> TimelineCutsConfig:
        timeline = parse_timeline_section(
            {"timeline": {"cuts": {"hard": raw, "soft": raw}}}, _timeline_parse_ctx()
        )
        return timeline.cuts

    unset = cuts({"enabled": True})
    assert (unset.hard.crossfade, unset.soft.crossfade) == (False, True)
    assert cuts({"crossfade": False}).soft.crossfade is False


def test_parse_timeline_reads_cuts() -> None:
    timeline = parse_timeline_section(
        {
            "timeline": {
                "cuts": {
                    "hard": {
                        "enabled": True,
                        "fade_in": 1.5,
                        "fade_out": 3.0,
                        "fade_unit": "seconds",
                        "crossfade": True,
                    },
                    "soft": {
                        "enabled": False,
                        "fade_in": 0.5,
                        "fade_out": 4.0,
                        "fade_unit": "seconds",
                        "crossfade": False,
                    },
                }
            }
        },
        _timeline_parse_ctx(),
    )
    assert timeline is not None
    assert timeline.cuts == TimelineCutsConfig(
        hard=TimelineFadeGroupConfig(
            enabled=True,
            fade_in=1.5,
            fade_out=3.0,
            fade_unit="seconds",
            crossfade=True,
        ),
        soft=TimelineFadeGroupConfig(
            enabled=False,
            fade_in=0.5,
            fade_out=4.0,
            fade_unit="seconds",
            crossfade=False,
        ),
    )


def test_parse_timeline_lengths_default_to_beats() -> None:
    parsed = parse_timeline_section(
        {"timeline": {"glide": 2.2, "cuts": {"hard": {"fade_in": 0.2}}}},
        _timeline_parse_ctx(),
    )
    assert parsed is not None
    assert (parsed.glide_unit, parsed.glide) == ("beats", 2.0)
    assert (parsed.cuts.hard.fade_unit, parsed.cuts.hard.fade_in) == ("beats", 0.25)
    with pytest.raises(ValueError, match="timeline.glide_unit must be one of"):
        parse_timeline_section(
            {"timeline": {"glide_unit": "minutes"}}, _timeline_parse_ctx()
        )


def test_persist_timeline_levels_round_trip() -> None:
    from cleave.viz.session import TimelineFadeGroupRuntime, TimelineRuntime

    session = TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        timeline=TimelineRuntime(
            enabled=True,
            hard_cut_fades=TimelineFadeGroupRuntime(
                enabled=True,
                fade_in=1.5,
                fade_out=3.0,
                fade_unit="seconds",
                crossfade=True,
            ),
            soft_cut_fades=TimelineFadeGroupRuntime(
                enabled=False,
                fade_in=0.5,
                fade_out=4.0,
                fade_unit="seconds",
                crossfade=False,
            ),
        ),
    )
    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=Path("/tmp"), texture_paths=()),
        layers={},
        editor=EditorConfig(),
        config_path=Path("/tmp/cleave-viz.yaml"),
        user_config_path=Path("/tmp/user.yaml"),
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
    )
    payload = persist_timeline(PersistCtx(cfg=cfg, session=session, cfg_dir=None))
    assert payload["cuts"] == {
        "hard": {
            "enabled": True,
            "fade_in": 1.5,
            "fade_out": 3.0,
            "fade_unit": "seconds",
            "crossfade": True,
        },
        "soft": {
            "enabled": False,
            "fade_in": 0.5,
            "fade_out": 4.0,
            "fade_unit": "seconds",
            "crossfade": False,
        },
    }
    round_trip = parse_timeline_section(
        {"timeline": payload},
        _timeline_parse_ctx(),
    )
    assert round_trip is not None
    assert round_trip.cuts == TimelineCutsConfig(
        hard=TimelineFadeGroupConfig(
            enabled=True,
            fade_in=1.5,
            fade_out=3.0,
            fade_unit="seconds",
            crossfade=True,
        ),
        soft=TimelineFadeGroupConfig(
            enabled=False,
            fade_in=0.5,
            fade_out=4.0,
            fade_unit="seconds",
            crossfade=False,
        ),
    )


def test_persist_timeline_placement_snap_round_trip() -> None:
    from cleave.viz.session import TimelineRuntime

    session = TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        timeline=TimelineRuntime(
            enabled=True,
            placement_snap="bar",
            marker_snap=True,
            markers_move_clips=False,
            bar_phase_offset=3,
            show_bar_grid=True,
            show_preset_names=False,
        ),
    )
    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=Path("/tmp"), texture_paths=()),
        layers={},
        editor=EditorConfig(),
        config_path=Path("/tmp/cleave-viz.yaml"),
        user_config_path=Path("/tmp/user.yaml"),
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
    )
    payload = persist_timeline(PersistCtx(cfg=cfg, session=session, cfg_dir=None))
    assert payload["placement_snap"] == "bar"
    assert payload["marker_snap"] is True
    assert payload["bar_phase"] == 3
    assert payload["show_bar_grid"] is True
    round_trip = parse_timeline_section(
        {"timeline": payload},
        _timeline_parse_ctx(),
    )
    assert round_trip is not None
    assert round_trip.placement_snap == "bar"
    assert round_trip.bar_phase == 3
    assert round_trip.show_bar_grid is True
    runtime = timeline_runtime_from_cfg(replace(cfg, timeline=round_trip))
    assert runtime.bar_phase_offset == 3
    assert runtime.show_bar_grid is True
    assert runtime.marker_snap is True
    assert runtime.markers_move_clips is False
    assert runtime.show_preset_names is False


def test_persist_layout_limiter_round_trip() -> None:
    from cleave.viz.session import VisualLimiterRuntime

    session = TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
    )
    session.layout.limiter = VisualLimiterRuntime(
        enabled=False,
        threshold=0.32,
        ratio=4.0,
        release=0.6,
    )
    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=Path("/tmp"), texture_paths=()),
        layers={},
        editor=EditorConfig(),
        config_path=Path("/tmp/cleave-viz.yaml"),
        user_config_path=Path("/tmp/user.yaml"),
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
    )
    ctx = PersistCtx(cfg=cfg, session=session, cfg_dir=None)
    timeline_payload = persist_timeline(ctx)
    assert "limiter" not in timeline_payload
    payload = persist_render(ctx)
    assert "limiter" not in payload["post_fx"]
    assert payload["layout"]["limiter"] == {
        "enabled": False,
        "threshold": 0.32,
        "ratio": 4.0,
        "release": 0.6,
    }
    round_trip = parse_render_section({"render": payload})
    assert round_trip is not None
    assert round_trip.layout is not None
    assert round_trip.layout.limiter == VisualLimiterConfig(
        enabled=False,
        threshold=0.32,
        ratio=4.0,
        release=0.6,
    )
    ignored = parse_timeline_section(
        {"timeline": {"enabled": True, "limiter": {"enabled": False, "threshold": 0.4}}},
        _timeline_parse_ctx(),
    )
    assert ignored is not None
    assert not hasattr(ignored, "limiter")


def test_persist_timeline_leaves_generate_choices_out() -> None:
    """Generate timeline choices last for the session; the project keeps none."""
    from cleave.viz.session import TimelineRuntime

    session = TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        timeline=TimelineRuntime(enabled=True, timeline_preset_density="dense"),
    )
    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=Path("/tmp"), texture_paths=()),
        layers={},
        editor=EditorConfig(),
        config_path=Path("/tmp/cleave-viz.yaml"),
        user_config_path=Path("/tmp/user.yaml"),
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
    )
    payload = persist_timeline(PersistCtx(cfg=cfg, session=session, cfg_dir=None))
    assert "preset" not in payload


def test_parse_timeline_ignores_a_saved_preset_block() -> None:
    timeline = parse_timeline_section(
        {"timeline": {"preset": {"character": "pulse", "density": "sparse"}}},
        _timeline_parse_ctx(),
    )
    assert timeline == TimelineConfig(enabled=True, lanes={})


@pytest.mark.parametrize("raw", [4, -1, "1", True])
def test_parse_timeline_rejects_invalid_bar_phase(raw: object) -> None:
    with pytest.raises(ValueError, match="bar_phase"):
        parse_timeline_section(
            {"timeline": {"bar_phase": raw}},
            _timeline_parse_ctx(),
        )


def test_parse_timeline_rejects_invalid_placement_snap() -> None:
    with pytest.raises(ValueError, match="placement_snap"):
        parse_timeline_section(
            {"timeline": {"placement_snap": "onset"}},
            _timeline_parse_ctx(),
        )










def test_parse_timeline_reads_locked() -> None:
    timeline = parse_timeline_section(
        {"timeline": {"enabled": True, "locked": True}},
        _timeline_parse_ctx(),
    )
    assert timeline is not None
    assert timeline.locked is True


def test_parse_timeline_reads_lanes() -> None:
    timeline = parse_timeline_section(
        {
            "timeline": {
                "enabled": True,
                "lanes": {
                    "layer_1": {
                        "baseline": 1.0,
                        "cues": [{"t": 10.0, "level": 0.0}],
                    },
                    "layer_2": {
                        "baseline": 0.0,
                        "cues": [{"t": 2.5, "level": 1.0}],
                    },
                },
            }
        },
        _timeline_parse_ctx(),
    )
    assert timeline is not None
    assert timeline.enabled is True
    assert timeline.lanes["layer_1"] == TimelineLane(
        baseline=1.0,
        cues=[SlotCue(t=10.0, level=0.0)],
    )
    assert timeline.lanes["layer_2"] == TimelineLane(
        baseline=0.0,
        cues=[SlotCue(t=2.5, level=1.0)],
    )


def test_persist_timeline_cue_levels_round_trip() -> None:
    from cleave.viz.session import TimelineRuntime

    session = TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        timeline=TimelineRuntime(
            enabled=True,
            lanes={
                "layer_1": TimelineLane(
                    baseline=1.0,
                    cues=[SlotCue(t=4.0, level=0.5), SlotCue(t=8.0, level=0.0)],
                ),
            },
        ),
    )
    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=Path("/tmp"), texture_paths=()),
        layers={},
        editor=EditorConfig(),
        config_path=Path("/tmp/cleave-viz.yaml"),
        user_config_path=Path("/tmp/user.yaml"),
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
    )
    payload = persist_timeline(PersistCtx(cfg=cfg, session=session, cfg_dir=None))
    assert payload["lanes"]["layer_1"] == {
        "baseline": 1.0,
        "cues": [{"t": 4.0, "level": 0.5}, {"t": 8.0, "level": 0.0}],
    }
    round_trip = parse_timeline_section(
        {"timeline": payload},
        _timeline_parse_ctx(),
    )
    assert round_trip is not None
    assert round_trip.lanes["layer_1"] == session.timeline.lanes["layer_1"]


def test_persist_timeline_cue_blend_role_and_cut_round_trip() -> None:
    from cleave.viz.session import TimelineRuntime

    session = TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        timeline=TimelineRuntime(
            enabled=True,
            lanes={
                "layer_1": TimelineLane(
                    baseline=0.0,
                    cues=[
                        SlotCue(
                            t=1.0, level=1.0, blend="add", role="lead", cut="hard"
                        ),
                        SlotCue(t=2.0, level=0.0, cut="soft"),
                    ],
                ),
            },
        ),
    )
    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=Path("/tmp"), texture_paths=()),
        layers={},
        editor=EditorConfig(),
        config_path=Path("/tmp/cleave-viz.yaml"),
        user_config_path=Path("/tmp/user.yaml"),
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
    )
    payload = persist_timeline(PersistCtx(cfg=cfg, session=session, cfg_dir=None))
    assert payload["lanes"]["layer_1"]["cues"] == [
        {"t": 1.0, "level": 1.0, "blend": "add", "role": "lead", "cut": "hard"},
        {"t": 2.0, "level": 0.0, "cut": "soft"},
    ]
    round_trip = parse_timeline_section(
        {"timeline": payload},
        _timeline_parse_ctx(),
    )
    assert round_trip is not None
    assert round_trip.lanes["layer_1"] == session.timeline.lanes["layer_1"]


def test_parse_timeline_reads_cue_blend_role_and_cut() -> None:
    timeline = parse_timeline_section(
        {
            "timeline": {
                "lanes": {
                    "layer_1": {
                        "baseline": 0.0,
                        "cues": [
                            {
                                "t": 1.0,
                                "level": 1.0,
                                "blend": "screen",
                                "role": "accent",
                                "cut": "soft",
                            },
                        ],
                    },
                },
            }
        },
        _timeline_parse_ctx(),
    )
    assert timeline is not None
    assert timeline.lanes["layer_1"].cues == [
        SlotCue(t=1.0, level=1.0, blend="screen", role="accent", cut="soft"),
    ]


def test_persist_timeline_cue_anchor_and_recast_round_trip() -> None:
    from cleave.viz.session import TimelineRuntime

    session = TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        timeline=TimelineRuntime(
            enabled=True,
            lanes={
                "layer_1": TimelineLane(
                    baseline=1.0,
                    cues=[
                        SlotCue(t=4.0, level=1.0, recast=True),
                        SlotCue(t=8.0, level=1.0, anchor=True),
                    ],
                ),
            },
        ),
    )
    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=Path("/tmp"), texture_paths=()),
        layers={},
        editor=EditorConfig(),
        config_path=Path("/tmp/cleave-viz.yaml"),
        user_config_path=Path("/tmp/user.yaml"),
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
    )
    payload = persist_timeline(PersistCtx(cfg=cfg, session=session, cfg_dir=None))
    assert payload["lanes"]["layer_1"]["cues"] == [
        {"t": 4.0, "level": 1.0, "recast": True},
        {"t": 8.0, "level": 1.0, "anchor": True},
    ]
    round_trip = parse_timeline_section(
        {"timeline": payload},
        _timeline_parse_ctx(),
    )
    assert round_trip is not None
    assert round_trip.lanes["layer_1"] == session.timeline.lanes["layer_1"]


def test_persist_timeline_clip_preset_round_trips_relative_to_the_project(
    tmp_path: Path,
) -> None:
    from cleave.preset_list_entry import PresetListEntry
    from cleave.viz.session import TimelineRuntime

    copy = tmp_path / "presets" / "a.milk"
    preset = PresetListEntry(path=copy.as_posix(), source="/packs/a.milk")
    session = TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        timeline=TimelineRuntime(
            enabled=True,
            lanes={
                "layer_1": TimelineLane(
                    baseline=0.0,
                    cues=[SlotCue(t=0.0, level=1.0, preset=preset)],
                ),
            },
        ),
    )
    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=Path("/tmp"), texture_paths=()),
        layers={},
        editor=EditorConfig(),
        config_path=tmp_path / "cleave-viz.yaml",
        user_config_path=Path("/tmp/user.yaml"),
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
    )
    payload = persist_timeline(
        PersistCtx(cfg=cfg, session=session, cfg_dir=tmp_path)
    )
    assert payload["lanes"]["layer_1"]["cues"] == [
        {
            "t": 0.0,
            "level": 1.0,
            "preset": {"path": "presets/a.milk", "source": "/packs/a.milk"},
        },
    ]
    round_trip = parse_timeline_section(
        {"timeline": payload},
        ParseCtx(layer_slots=DEFAULT_LAYER_SLOTS, cfg_dir=tmp_path),
    )
    assert round_trip is not None
    assert round_trip.lanes["layer_1"] == session.timeline.lanes["layer_1"]


def test_parse_timeline_reads_cue_recast() -> None:
    timeline = parse_timeline_section(
        {
            "timeline": {
                "lanes": {
                    "layer_1": {
                        "baseline": 1.0,
                        "cues": [
                            {"t": 2.0, "level": 1.0, "recast": True},
                        ],
                    },
                },
            }
        },
        _timeline_parse_ctx(),
    )
    assert timeline is not None
    assert timeline.lanes["layer_1"].cues == [
        SlotCue(t=2.0, level=1.0, recast=True),
    ]


def test_parse_timeline_rejects_invalid_cue_blend() -> None:
    with pytest.raises(ValueError, match="blend must be one of"):
        parse_timeline_section(
            {
                "timeline": {
                    "lanes": {
                        "layer_1": {
                            "cues": [{"t": 1.0, "level": 1.0, "blend": "glow"}],
                        }
                    }
                }
            },
            _timeline_parse_ctx(),
        )


def test_parse_timeline_rejects_invalid_cue_role() -> None:
    with pytest.raises(ValueError, match="role must be one of"):
        parse_timeline_section(
            {
                "timeline": {
                    "lanes": {
                        "layer_1": {
                            "cues": [{"t": 1.0, "level": 1.0, "role": "solo"}],
                        }
                    }
                }
            },
            _timeline_parse_ctx(),
        )


def test_parse_timeline_rejects_invalid_cue_cut() -> None:
    with pytest.raises(ValueError, match="cut must be one of"):
        parse_timeline_section(
            {
                "timeline": {
                    "lanes": {
                        "layer_1": {
                            "cues": [{"t": 1.0, "level": 1.0, "cut": "sharp"}],
                        }
                    }
                }
            },
            _timeline_parse_ctx(),
        )


def test_parse_timeline_rejects_cue_missing_level() -> None:
    with pytest.raises(ValueError, match="missing level"):
        parse_timeline_section(
            {
                "timeline": {
                    "lanes": {
                        "layer_1": {
                            "cues": [{"t": 1.0}],
                        }
                    }
                }
            },
            _timeline_parse_ctx(),
        )


def test_parse_timeline_ignores_legacy_cues() -> None:
    timeline = parse_timeline_section(
        {
            "timeline": {
                "enabled": True,
                "cues": [{"t": 1.0, "layers": {"layer_1": False}}],
            }
        },
        _timeline_parse_ctx(),
    )
    assert timeline is not None
    assert timeline.lanes == {}


def test_parse_timeline_rejects_unknown_lane_slot() -> None:
    with pytest.raises(ValueError, match="unknown layer keys in timeline.lanes"):
        parse_timeline_section(
            {
                "timeline": {
                    "lanes": {
                        "layer_9": {"baseline": 1.0, "cues": []},
                    }
                }
            },
            _timeline_parse_ctx(),
        )


def test_parse_timeline_rejects_negative_t() -> None:
    with pytest.raises(ValueError, match="timeline.lanes.layer_1.cues\\[0\\].t must be non-negative"):
        parse_timeline_section(
            {
                "timeline": {
                    "lanes": {
                        "layer_1": {
                            "cues": [{"t": -1.0, "level": 0.0}],
                        }
                    }
                }
            },
            _timeline_parse_ctx(),
        )


def test_load_config_reads_timeline(minimal_project: Path) -> None:
    cfg_path = minimal_project / VIZ_CONFIG_FILENAME
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    data["timeline"] = {
        "enabled": True,
        "lanes": {
            "layer_3": {
                "baseline": 1.0,
                "cues": [{"t": 3.0, "level": 0.0}],
            }
        },
    }
    with cfg_path.open("w", encoding="utf-8") as handle:
        dump_yaml(data, handle)

    cfg = load_config(project_root=minimal_project)
    assert cfg.timeline is not None
    assert cfg.timeline.enabled is True
    assert cfg.timeline.lanes["layer_3"] == TimelineLane(
        baseline=1.0,
        cues=[SlotCue(t=3.0, level=0.0)],
    )


def test_next_layer_slot_skips_used_slots() -> None:
    assert next_layer_slot(["layer_1", "layer_2"]) == "layer_3"


def test_next_layer_slot_raises_at_capacity() -> None:
    slots = [f"layer_{i}" for i in range(1, MAX_LAYER_COUNT + 1)]
    with pytest.raises(ValueError, match=f"Maximum {MAX_LAYER_COUNT} layers"):
        next_layer_slot(slots)


@pytest.mark.parametrize("count", [1, 8])
def test_load_config_accepts_variable_layer_count(
    tmp_path: Path, count: int
) -> None:
    preset_root = tmp_path / "presets"
    project_dir = tmp_path / "project"
    slots = [f"layer_{i}" for i in range(1, count + 1)]
    _write_config_with_slots(project_dir, preset_root, slots)
    cfg = load_config(project_root=project_dir)
    assert list(cfg.layers) == slots
    assert cfg.layer_z_order == slots


def test_load_config_rejects_z_order_for_missing_layer(tmp_path: Path) -> None:
    preset_root = tmp_path / "presets"
    project_dir = tmp_path / "project"
    _write_config_with_slots(
        project_dir,
        preset_root,
        ["layer_1", "layer_2", "layer_3"],
        layer_z_order=["layer_1", "layer_2", "layer_4"],
    )
    with pytest.raises(ValueError, match="layer_z_order must contain each of"):
        load_config(project_root=project_dir)


def test_parse_timeline_rejects_layer_not_in_config(tmp_path: Path) -> None:
    preset_root = tmp_path / "presets"
    project_dir = tmp_path / "project"
    _write_config_with_slots(project_dir, preset_root, ["layer_1", "layer_2"])
    cfg_path = project_dir / VIZ_CONFIG_FILENAME
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    data["timeline"] = {
        "lanes": {
            "layer_3": {"baseline": 1.0, "cues": [{"t": 1.0, "level": 1.0}]},
        }
    }
    with cfg_path.open("w", encoding="utf-8") as handle:
        dump_yaml(data, handle)
    with pytest.raises(ValueError, match="unknown layer keys in timeline.lanes"):
        load_config(project_root=project_dir)


def test_cleave_config_layer_z_order_defaults_to_list() -> None:
    cfg = CleaveConfig(
        paths=PathsConfig(
            preset_root=Path("/tmp/presets"),
            texture_paths=(Path("/tmp/textures"),),
        ),
        layers={},
        editor=EditorConfig(),
        config_path=Path("/tmp/cleave.config.yaml"),
        user_config_path=user_config_path(),
    )
    assert isinstance(cfg.layer_z_order, list)
    cfg.layer_z_order.append("layer_5")
    assert "layer_5" in cfg.layer_z_order


_LITERAL_DEFAULT_TYPES = (bool, int, float, str)

# UI / session-only dataclass fields may keep literal defaults. Persisted knobs
# on TuningSession runtimes and view blocks must import config_schema constants.
_UI_ONLY_LITERAL_DEFAULTS = frozenset(
    {
        ("TimelineRuntime", "panel_open"),
        ("TimelineRuntime", "focus_row"),
        ("TimelineRuntime", "recording"),
        ("TimelineRuntime", "selected_clip_serial"),
        ("SettingsRuntime", "editor_mode"),
        ("LayerRuntime", "switching_paused"),
        ("LayerRuntime", "failed_presets_revision"),
        ("TuningSession", "overlay_preview"),
        ("TuningSession", "post_fx_solo"),
        ("TuningSession", "help_visible"),
        ("TrackBlock", "preset_dir_position"),
        ("TrackBlock", "preset_dir_can_go_up"),
        ("TrackBlock", "preset_dir_can_go_down"),
        ("TrackBlock", "preset_position"),
        ("TrackBlock", "preset_markers"),
        ("TrackBlock", "preset_empty"),
        ("TrackBlock", "stem_silent"),
        ("TrackBlock", "visible"),
        ("TrackBlock", "switched_off"),
        ("TrackBlock", "muted"),
        ("TrackBlock", "mute_override"),
        ("TrackBlock", "stem_out"),
        ("LayoutBlock", "has_bars"),
        ("OverlaysBlock", "preview"),
        ("PostFxBlock", "solo"),
        ("SettingsBlock", "editor_mode"),
        ("SettingsBlock", "frame_timer"),
        ("TuningViewState", "persistent_notification_elapsed_sec"),
        ("TuningViewState", "notification_remaining_sec"),
        ("TuningViewState", "notification_elapsed_sec"),
        ("TuningViewState", "config_dirty"),
        ("TuningViewState", "solo_active"),
        ("TuningViewState", "timeline_recording"),
        ("TuningViewState", "timeline_override_active"),
        ("LayerAudition", "borrowed"),
        ("TuningViewState", "help_visible"),
    }
)


def _unwrap_field_literal(node: ast.AST) -> object | None:
    if isinstance(node, ast.Constant) and type(node.value) in _LITERAL_DEFAULT_TYPES:
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = _unwrap_field_literal(node.operand)
        if isinstance(inner, (int, float)) and not isinstance(inner, bool):
            return -inner
        return None
    if isinstance(node, ast.Call):
        func = node.func
        name = (
            func.id
            if isinstance(func, ast.Name)
            else func.attr if isinstance(func, ast.Attribute) else None
        )
        if name == "field":
            for kw in node.keywords:
                if kw.arg == "default":
                    return _unwrap_field_literal(kw.value)
    return None


def _dataclass_literal_defaults(source: str) -> list[tuple[str, str, object]]:
    found: list[tuple[str, str, object]] = []
    tree = ast.parse(source)
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        for stmt in node.body:
            if not isinstance(stmt, ast.AnnAssign) or stmt.value is None:
                continue
            if not isinstance(stmt.target, ast.Name):
                continue
            lit = _unwrap_field_literal(stmt.value)
            if lit is None:
                continue
            found.append((node.name, stmt.target.id, lit))
    return found


def test_session_and_view_state_persisted_fields_import_default_constants() -> None:
    viz = repo_root() / "cleave" / "viz"
    offenders: list[str] = []
    seen: set[tuple[str, str]] = set()
    for name in ("session.py", "tuning_view_state.py"):
        source = (viz / name).read_text(encoding="utf-8")
        for cls, field, lit in _dataclass_literal_defaults(source):
            key = (cls, field)
            seen.add(key)
            if key not in _UI_ONLY_LITERAL_DEFAULTS:
                offenders.append(f"{name}:{cls}.{field} = {lit!r}")
    assert offenders == [], (
        "persisted session/view defaults must import config_schema constants: "
        + "; ".join(offenders)
    )
    unused = sorted(_UI_ONLY_LITERAL_DEFAULTS - seen)
    assert unused == [], (
        "UI-only literal allowlist entries no longer present: "
        + ", ".join(f"{cls}.{field}" for cls, field in unused)
    )



def _write_six_stem_manifest(project: Path) -> None:
    from cleave.project import write_manifest

    write_manifest(
        project,
        slug="song",
        mix_filename="song.wav",
        original_path=project / "song.wav",
        demucs_model="htdemucs_6s",
    )


def test_six_stem_template_loads_in_a_six_stem_project(tmp_path: Path) -> None:
    project = tmp_path / "projects" / "song"
    ensure_project_viz_config(project, 6)
    _write_six_stem_manifest(project)
    cfg = load_config(project_root=project)
    assert cfg.stem_count == 6
    assert [cfg.layers[slot].stem for slot in cfg.layers] == [
        "drums",
        "bass",
        "vocals",
        "guitar",
        "piano",
        "other",
    ]
    assert find_config_path(project_root=bundled_viz_template_path(6).parent) is None


def test_load_config_rejects_six_stem_layer_in_four_stem_project(
    tmp_path: Path,
) -> None:
    project = tmp_path / "projects" / "song"
    ensure_project_viz_config(project, 6)
    with pytest.raises(ValueError, match="not in this 4-stem project"):
        load_config(project_root=project)


def test_remap_layers_to_four_stems_moves_guitar_and_piano_to_other(
    tmp_path: Path,
) -> None:
    from cleave.config import remap_layers_to_stem_count

    project = tmp_path / "projects" / "song"
    path = ensure_project_viz_config(project, 6)
    data = yaml.safe_load(path.read_text())
    for slot in ("layer_1", "layer_4"):
        data["layers"][slot]["effects"] = {"pulse": {"onset": 0}}
    path.write_text(yaml.safe_dump(data))
    assert remap_layers_to_stem_count(project, 6) is False
    assert remap_layers_to_stem_count(project, 4) is True
    layers = yaml.safe_load((project / VIZ_CONFIG_FILENAME).read_text())["layers"]
    assert layers["layer_4"]["stem"] == "other"
    assert "effects" not in layers["layer_4"]
    assert layers["layer_1"]["effects"]
    assert load_config(project_root=project).stem_count == 4


def test_parse_post_fx_bloom_clamps_and_round_trips() -> None:
    from cleave.config import BloomConfig, CleaveConfig, EditorConfig, PathsConfig
    from cleave.config_schema.descriptors import PersistCtx
    from cleave.config_schema.layers import DEFAULT_LAYER_SLOTS

    data = yaml.safe_load(
        """\
render:
  post_fx:
    bloom:
      enabled: true
      threshold_pct: 130
      radius_pct: 40
      strength_pct: 90
      blend: add
"""
    )
    render = parse_render_section(data)
    assert render is not None and render.post_fx is not None
    assert render.post_fx.bloom == BloomConfig(
        enabled=True, threshold_pct=100, radius_pct=10.0, strength_pct=90, blend="add"
    )

    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=Path("/tmp"), texture_paths=()),
        layers={},
        editor=EditorConfig(),
        config_path=Path("/tmp/cleave-viz.yaml"),
        user_config_path=Path("/tmp/user.yaml"),
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        render=render,
    )
    session = TuningSession(layer_z_order=list(DEFAULT_LAYER_SLOTS))
    session.post_fx = post_fx_runtime_from_cfg(cfg)
    assert session.post_fx.bloom.blend == "add"
    payload = persist_render(PersistCtx(cfg=cfg, session=session, cfg_dir=None))
    assert payload["post_fx"]["bloom"] == {
        "enabled": True,
        "threshold_pct": 100,
        "radius_pct": 10.0,
        "strength_pct": 90,
        "blend": "add",
    }
    round_trip = parse_render_section({"render": payload})
    assert round_trip is not None and round_trip.post_fx is not None
    assert round_trip.post_fx.bloom == render.post_fx.bloom


def test_parse_post_fx_bloom_defaults_off() -> None:
    render = parse_render_section({"render": {"post_fx": {"fade": {"enabled": False}}}})
    assert render is not None and render.post_fx is not None
    assert render.post_fx.bloom.enabled is False
    assert render.post_fx.bloom.blend == "screen"


def test_parse_post_fx_mirror_clamps_and_round_trips() -> None:
    from cleave.config import CleaveConfig, EditorConfig, MirrorConfig, PathsConfig
    from cleave.config_schema.descriptors import PersistCtx
    from cleave.config_schema.layers import DEFAULT_LAYER_SLOTS

    data = yaml.safe_load(
        """\
render:
  post_fx:
    mirror:
      enabled: true
      mode: kaleidoscope
      flip: true
      segments: 40
      rotation_deg: 370
      spin_deg_per_sec: -200
      zoom_pct: 20
"""
    )
    render = parse_render_section(data)
    assert render is not None and render.post_fx is not None
    assert render.post_fx.mirror == MirrorConfig(
        enabled=True,
        mode="kaleidoscope",
        flip=True,
        segments=16,
        rotation_deg=10,
        spin_deg_per_sec=-90,
        zoom_pct=50,
    )

    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=Path("/tmp"), texture_paths=()),
        layers={},
        editor=EditorConfig(),
        config_path=Path("/tmp/cleave-viz.yaml"),
        user_config_path=Path("/tmp/user.yaml"),
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        render=render,
    )
    session = TuningSession(layer_z_order=list(DEFAULT_LAYER_SLOTS))
    session.post_fx = post_fx_runtime_from_cfg(cfg)
    assert session.post_fx.mirror.mode == "kaleidoscope"
    payload = persist_render(PersistCtx(cfg=cfg, session=session, cfg_dir=None))
    assert payload["post_fx"]["mirror"] == {
        "enabled": True,
        "mode": "kaleidoscope",
        "flip": True,
        "segments": 16,
        "rotation_deg": 10,
        "spin_deg_per_sec": -90,
        "zoom_pct": 50,
    }
    round_trip = parse_render_section({"render": payload})
    assert round_trip is not None and round_trip.post_fx is not None
    assert round_trip.post_fx.mirror == render.post_fx.mirror


def test_parse_post_fx_mirror_defaults_off() -> None:
    render = parse_render_section({"render": {"post_fx": {"fade": {"enabled": False}}}})
    assert render is not None and render.post_fx is not None
    assert render.post_fx.mirror.enabled is False
    assert render.post_fx.mirror.mode == "horizontal"
    assert render.post_fx.mirror.segments == 6


def test_parse_post_fx_colour_clamps_and_round_trips() -> None:
    from cleave.config import CleaveConfig, ColourConfig, EditorConfig, PathsConfig
    from cleave.config_schema.descriptors import PersistCtx
    from cleave.config_schema.layers import DEFAULT_LAYER_SLOTS

    data = yaml.safe_load(
        """\
render:
  post_fx:
    colour:
      enabled: true
      brightness_pct: 250
      contrast_pct: -30
      saturation_pct: -5
      hue_deg: 400
      temperature_pct: 20
      shadows_pct: -150
      midtones_pct: 15
      highlights_pct: -10
"""
    )
    render = parse_render_section(data)
    assert render is not None and render.post_fx is not None
    expected = ColourConfig(
        enabled=True,
        brightness_pct=100,
        contrast_pct=-30,
        saturation_pct=0,
        hue_deg=180,
        temperature_pct=20,
        shadows_pct=-100,
        midtones_pct=15,
        highlights_pct=-10,
    )
    assert render.post_fx.colour == expected

    cfg = CleaveConfig(
        paths=PathsConfig(preset_root=Path("/tmp"), texture_paths=()),
        layers={},
        editor=EditorConfig(),
        config_path=Path("/tmp/cleave-viz.yaml"),
        user_config_path=Path("/tmp/user.yaml"),
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        render=render,
    )
    session = TuningSession(layer_z_order=list(DEFAULT_LAYER_SLOTS))
    session.post_fx = post_fx_runtime_from_cfg(cfg)
    assert session.post_fx.colour.hue_deg == 180
    payload = persist_render(PersistCtx(cfg=cfg, session=session, cfg_dir=None))
    assert payload["post_fx"]["colour"]["brightness_pct"] == 100
    assert payload["post_fx"]["colour"]["enabled"] is True
    round_trip = parse_render_section({"render": payload})
    assert round_trip is not None and round_trip.post_fx is not None
    assert round_trip.post_fx.colour == expected


def test_parse_post_fx_colour_defaults_off_and_neutral() -> None:
    render = parse_render_section({"render": {"post_fx": {"fade": {"enabled": False}}}})
    assert render is not None and render.post_fx is not None
    colour = render.post_fx.colour
    assert colour.enabled is False
    assert colour.saturation_pct == 100
    assert (colour.brightness_pct, colour.contrast_pct, colour.hue_deg) == (0, 0, 0)


def test_parse_post_fx_mirror_rejects_unknown_mode() -> None:
    with pytest.raises(ValueError, match="mode must be one of"):
        parse_render_section({"render": {"post_fx": {"mirror": {"mode": "spiral"}}}})


def test_parse_post_fx_bloom_rejects_unknown_blend() -> None:
    with pytest.raises(ValueError, match="blend must be one of"):
        parse_render_section({"render": {"post_fx": {"bloom": {"blend": "glow"}}}})
