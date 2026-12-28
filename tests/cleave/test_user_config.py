"""Tests for user-level Cleave config (~/.config/cleave/config.yaml)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

from cleave.config_schema.editor import (
    DEFAULT_HELP_WIDTH,
    DEFAULT_INSPECTOR_WIDTH,
    DEFAULT_HELP_SIDE,
    DEFAULT_NAVIGATOR_SIDE,
    DEFAULT_EDITOR_PREVIEW_QUALITY,
    DEFAULT_NOTIFICATION_DISPLAY_SEC,
    DEFAULT_AUDIO_LATENCY_MS,
    MIN_COLUMN_WIDTH,
    MIN_HELP_WIDTH,
    MIN_INSPECTOR_WIDTH,
)
from dataclasses import replace

from cleave.config import EditorConfig
from cleave.user_config import (
    EditorSettings,
    default_editor_settings,
    editor_settings_from_config,
    load_user_config,
    persist_editor_settings,
    user_config_path,
    write_user_config,
)
from tests.support.viz import make_test_cfg


def test_load_user_config_missing_file_returns_defaults(tmp_path: Path) -> None:
    missing = tmp_path / "config.yaml"
    cfg = load_user_config(missing)

    assert cfg.path == missing.resolve()
    assert cfg.preset_root is None
    assert cfg.texture_paths is None
    assert cfg.editor.preview_quality == DEFAULT_EDITOR_PREVIEW_QUALITY
    assert cfg.editor.notification_display_sec == DEFAULT_NOTIFICATION_DISPLAY_SEC
    assert cfg.editor.audio_latency_ms == DEFAULT_AUDIO_LATENCY_MS
    assert cfg.editor.inspector_width == DEFAULT_INSPECTOR_WIDTH == 600
    assert cfg.editor.help_width == DEFAULT_HELP_WIDTH == DEFAULT_INSPECTOR_WIDTH
    assert cfg.editor.navigator_side == DEFAULT_NAVIGATOR_SIDE == "right"
    assert cfg.editor.help_side == DEFAULT_HELP_SIDE == "right"


def test_default_editor_settings_matches_schema_defaults() -> None:
    editor = default_editor_settings()
    assert editor.preview_quality == DEFAULT_EDITOR_PREVIEW_QUALITY
    assert editor.notification_display_sec == DEFAULT_NOTIFICATION_DISPLAY_SEC
    assert editor.audio_latency_ms == DEFAULT_AUDIO_LATENCY_MS
    assert editor.inspector_width == DEFAULT_INSPECTOR_WIDTH == 600
    assert editor.help_width == DEFAULT_HELP_WIDTH == DEFAULT_INSPECTOR_WIDTH
    assert editor.navigator_side == DEFAULT_NAVIGATOR_SIDE == "right"
    assert editor.help_side == DEFAULT_HELP_SIDE == "right"


def test_load_user_config_empty_file_returns_defaults(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text("", encoding="utf-8")

    cfg = load_user_config(config_path)

    assert cfg.path == config_path.resolve()
    assert cfg.editor == default_editor_settings()
    assert cfg.preset_root is None
    assert cfg.texture_paths is None


def test_load_user_config_rejects_non_mapping_root(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text("not a mapping\n", encoding="utf-8")

    with pytest.raises(ValueError, match="user config root must be a mapping"):
        load_user_config(config_path)


def test_load_user_config_parses_editor_and_paths(tmp_path: Path) -> None:
    preset_root = tmp_path / "presets"
    texture_a = tmp_path / "tex-a.png"
    texture_b = tmp_path / "tex-b.png"
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "editor": {
                    "preview_quality": "performance",
                },
                "paths": {
                    "preset_root": str(preset_root),
                    "texture_paths": [str(texture_a), str(texture_b)],
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    cfg = load_user_config(config_path)

    assert cfg.editor.preview_quality == "performance"
    assert cfg.editor.notification_display_sec == DEFAULT_NOTIFICATION_DISPLAY_SEC
    assert cfg.preset_root == preset_root.resolve()
    assert cfg.texture_paths == (texture_a.resolve(), texture_b.resolve())


def test_write_user_config_preserves_paths_and_rewrites_editor(tmp_path: Path) -> None:
    preset_root = tmp_path / "presets"
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "editor": {
                    "preview_quality": "balanced",
                },
                "paths": {
                    "preset_root": str(preset_root),
                    "texture_paths": [str(tmp_path / "tex.png")],
                },
                "future_key": {"keep": True},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    new_editor = EditorSettings(
        preview_quality="ultra-performance",
        notification_display_sec=12,
        audio_latency_ms=210,
    )
    write_user_config(new_editor, config_path)

    with config_path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)

    assert "upscale" not in data["editor"]
    assert data["editor"]["preview_quality"] == "ultra-performance"
    assert "ui_fade" not in data["editor"]
    assert data["editor"]["notification_display_sec"] == 12
    assert data["editor"]["audio_latency_ms"] == 210
    assert data["paths"]["preset_root"] == str(preset_root)
    assert data["paths"]["texture_paths"] == [str(tmp_path / "tex.png")]
    assert data["future_key"] == {"keep": True}


def test_editor_settings_from_config() -> None:
    vis = EditorConfig(
        preview_quality="performance",
        notification_display_sec=8,
        audio_latency_ms=150,
        inspector_width=640,
        help_width=360,
        navigator_side="right",
        help_side="left",
    )
    editor = editor_settings_from_config(vis)
    assert editor == EditorSettings(
        preview_quality="performance",
        notification_display_sec=8,
        audio_latency_ms=150,
        inspector_width=640,
        help_width=360,
        navigator_side="right",
        help_side="left",
    )


def test_persist_editor_settings_writes_visualizer_editor_fields(
    tmp_path: Path,
) -> None:
    user_path = tmp_path / "config.yaml"
    cfg = replace(
        make_test_cfg(("layer_1",)),
        user_config_path=user_path,
        editor=EditorConfig(
            preview_quality="ultra-performance",
            notification_display_sec=3,
            audio_latency_ms=200,
            inspector_width=640,
            help_width=360,
            navigator_side="right",
            help_side="left",
        ),
    )

    persist_editor_settings(cfg)

    loaded = load_user_config(user_path)
    assert loaded.editor.preview_quality == "ultra-performance"
    assert loaded.editor.notification_display_sec == 3
    assert loaded.editor.audio_latency_ms == 200
    assert loaded.editor.inspector_width == 640
    assert loaded.editor.help_width == 360
    assert loaded.editor.navigator_side == "right"
    assert loaded.editor.help_side == "left"


def test_shell_column_settings_round_trip(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    editor = replace(
        default_editor_settings(),
        inspector_width=640,
        help_width=360,
        navigator_side="right",
        help_side="left",
    )
    write_user_config(editor, config_path)

    loaded = load_user_config(config_path)
    assert loaded.editor.inspector_width == 640
    assert loaded.editor.help_width == 360
    assert loaded.editor.navigator_side == "right"
    assert loaded.editor.help_side == "left"
    saved = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert "navigator_width" not in saved["editor"]


def test_shell_column_settings_absent_keys_use_defaults(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump({"editor": {"preview_quality": "balanced"}}, sort_keys=False),
        encoding="utf-8",
    )

    cfg = load_user_config(config_path)
    assert cfg.editor.inspector_width == DEFAULT_INSPECTOR_WIDTH == 600
    assert cfg.editor.help_width == DEFAULT_HELP_WIDTH == DEFAULT_INSPECTOR_WIDTH
    assert cfg.editor.navigator_side == DEFAULT_NAVIGATOR_SIDE == "right"
    assert cfg.editor.help_side == DEFAULT_HELP_SIDE == "right"


def test_shell_column_widths_clamp_and_reject_bad_values(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {"editor": {"navigator_width": 10, "inspector_width": 0, "help_width": 5}},
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    cfg = load_user_config(config_path)
    assert cfg.editor.inspector_width == MIN_INSPECTOR_WIDTH
    assert cfg.editor.help_width == MIN_HELP_WIDTH

    config_path.write_text(
        yaml.safe_dump({"editor": {"inspector_width": 4000}}, sort_keys=False),
        encoding="utf-8",
    )
    assert load_user_config(config_path).editor.inspector_width == 4000

    config_path.write_text(
        yaml.safe_dump({"editor": {"help_width": 4000}}, sort_keys=False),
        encoding="utf-8",
    )
    assert load_user_config(config_path).editor.help_width == 4000

    config_path.write_text(
        yaml.safe_dump(
            {"editor": {"navigator_width": "wide", "inspector_width": 640}},
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    ignored = load_user_config(config_path)
    assert ignored.editor.inspector_width == 640
    write_user_config(ignored.editor, config_path)
    saved = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert "navigator_width" not in saved["editor"]

    config_path.write_text(
        yaml.safe_dump({"editor": {"inspector_width": -1}}, sort_keys=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="editor.inspector_width must be non-negative"):
        load_user_config(config_path)


def test_column_side_rejects_unknown_value(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {"editor": {"navigator_side": "floating"}},
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="editor.navigator_side must be one of"):
        load_user_config(config_path)

    config_path.write_text(
        yaml.safe_dump(
            {"editor": {"help_side": "floating"}},
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="editor.help_side must be one of"):
        load_user_config(config_path)


def test_user_config_path_respects_xdg_config_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    expected = (tmp_path / "cleave" / "config.yaml").resolve()
    assert user_config_path() == expected


def test_user_config_path_linux_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    expected = (Path.home() / ".config" / "cleave" / "config.yaml").resolve()
    assert user_config_path() == expected


def test_user_config_path_windows_appdata(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    appdata = tmp_path / "AppData" / "Roaming"
    monkeypatch.setenv("APPDATA", str(appdata))
    expected = (appdata / "Cleave" / "config.yaml").resolve()
    assert user_config_path() == expected


def test_user_config_path_windows_without_appdata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("APPDATA", raising=False)
    expected = (
        Path.home() / "AppData" / "Roaming" / "Cleave" / "config.yaml"
    ).resolve()
    assert user_config_path() == expected


def test_window_geometry_is_none_when_unsaved_or_unreadable(tmp_path: Path) -> None:
    from cleave.user_config import saved_window_geometry

    assert saved_window_geometry(tmp_path / "missing.yaml") is None
    editor_only = tmp_path / "editor_only.yaml"
    write_user_config(default_editor_settings(), editor_only)
    assert saved_window_geometry(editor_only) is None
    broken = tmp_path / "broken.yaml"
    broken.write_text("window: [not, a, mapping]\n", encoding="utf-8")
    assert saved_window_geometry(broken) is None
    bad_yaml = tmp_path / "bad.yaml"
    bad_yaml.write_text("window: {width: [\n", encoding="utf-8")
    assert saved_window_geometry(bad_yaml) is None


def test_window_geometry_round_trip_keeps_other_sections(tmp_path: Path) -> None:
    from cleave.config_schema.window import WindowGeometry
    from cleave.user_config import persist_window_geometry, saved_window_geometry

    config_path = tmp_path / "config.yaml"
    write_user_config(
        replace(default_editor_settings(), ui_scale=150), config_path
    )
    persist_window_geometry(
        WindowGeometry(width=1600, height=900, maximised=True), config_path
    )
    assert saved_window_geometry(config_path) == WindowGeometry(
        width=1600, height=900, maximised=True
    )
    # A later settings write keeps the window section.
    write_user_config(default_editor_settings(), config_path)
    saved = saved_window_geometry(config_path)
    assert saved is not None and saved.width == 1600
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert data["window"] == {"width": 1600, "height": 900, "maximised": True}
    assert "width" not in data["editor"]


def test_editor_size_keys_are_ignored(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "editor": {
                    "width": 640,
                    "height": 360,
                    "visualiser_width": 1280,
                    "visualiser_height": 720,
                }
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    cfg = load_user_config(config_path)
    assert cfg.editor == default_editor_settings()


def test_output_preview_quality_round_trips(tmp_path: Path) -> None:
    user_path = tmp_path / "config.yaml"
    cfg = replace(
        make_test_cfg(("layer_1",)),
        user_config_path=user_path,
        editor=EditorConfig(preview_quality="output"),
    )

    persist_editor_settings(cfg)

    assert load_user_config(user_path).editor.preview_quality == "output"


def test_highlight_new_page_defaults_on_round_trips_and_rejects_non_bool(
    tmp_path: Path,
) -> None:
    from cleave.config_schema.editor import DEFAULT_HIGHLIGHT_NEW_PAGE

    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump({"editor": {"preview_quality": "balanced"}}, sort_keys=False),
        encoding="utf-8",
    )
    assert load_user_config(config_path).editor.highlight_new_page is True
    assert DEFAULT_HIGHLIGHT_NEW_PAGE is True

    write_user_config(
        replace(default_editor_settings(), highlight_new_page=False), config_path
    )
    saved = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert saved["editor"]["highlight_new_page"] is False
    assert load_user_config(config_path).editor.highlight_new_page is False

    config_path.write_text(
        yaml.safe_dump({"editor": {"highlight_new_page": "yes"}}, sort_keys=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="editor.highlight_new_page must be true or false"):
        load_user_config(config_path)


def test_show_tooltips_defaults_on_round_trips_and_rejects_non_bool(
    tmp_path: Path,
) -> None:
    from cleave.config_schema.editor import DEFAULT_SHOW_TOOLTIPS

    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump({"editor": {"preview_quality": "balanced"}}, sort_keys=False),
        encoding="utf-8",
    )
    assert load_user_config(config_path).editor.show_tooltips is True
    assert DEFAULT_SHOW_TOOLTIPS is True

    write_user_config(replace(default_editor_settings(), show_tooltips=False), config_path)
    saved = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert saved["editor"]["show_tooltips"] is False
    assert load_user_config(config_path).editor.show_tooltips is False

    config_path.write_text(
        yaml.safe_dump({"editor": {"show_tooltips": "yes"}}, sort_keys=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="editor.show_tooltips must be true or false"):
        load_user_config(config_path)


def test_animated_splash_defaults_on_round_trips_and_rejects_non_bool(
    tmp_path: Path,
) -> None:
    from cleave.config_schema.editor import DEFAULT_ANIMATED_SPLASH

    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump({"editor": {"preview_quality": "balanced"}}, sort_keys=False),
        encoding="utf-8",
    )
    assert load_user_config(config_path).editor.animated_splash is True
    assert DEFAULT_ANIMATED_SPLASH is True

    write_user_config(
        replace(default_editor_settings(), animated_splash=False), config_path
    )
    saved = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert saved["editor"]["animated_splash"] is False
    assert load_user_config(config_path).editor.animated_splash is False

    config_path.write_text(
        yaml.safe_dump({"editor": {"animated_splash": "yes"}}, sort_keys=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="editor.animated_splash must be true or false"):
        load_user_config(config_path)


def test_show_fps_defaults_off_round_trips_and_rejects_non_bool(
    tmp_path: Path,
) -> None:
    from cleave.config_schema.editor import DEFAULT_SHOW_FPS

    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump({"editor": {"preview_quality": "balanced"}}, sort_keys=False),
        encoding="utf-8",
    )
    assert load_user_config(config_path).editor.show_fps is False
    assert DEFAULT_SHOW_FPS is False

    write_user_config(
        replace(default_editor_settings(), show_fps=True), config_path
    )
    saved = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert saved["editor"]["show_fps"] is True
    assert load_user_config(config_path).editor.show_fps is True

    config_path.write_text(
        yaml.safe_dump({"editor": {"show_fps": "yes"}}, sort_keys=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="editor.show_fps must be true or false"):
        load_user_config(config_path)


def test_show_timeline_strip_defaults_on_round_trips_and_rejects_non_bool(
    tmp_path: Path,
) -> None:
    from cleave.config_schema.editor import DEFAULT_SHOW_TIMELINE_STRIP

    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump({"editor": {"preview_quality": "balanced"}}, sort_keys=False),
        encoding="utf-8",
    )
    assert load_user_config(config_path).editor.show_timeline_strip is True
    assert DEFAULT_SHOW_TIMELINE_STRIP is True

    write_user_config(
        replace(default_editor_settings(), show_timeline_strip=False), config_path
    )
    saved = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert saved["editor"]["show_timeline_strip"] is False
    assert load_user_config(config_path).editor.show_timeline_strip is False

    config_path.write_text(
        yaml.safe_dump({"editor": {"show_timeline_strip": "yes"}}, sort_keys=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="editor.show_timeline_strip must be true or false"):
        load_user_config(config_path)


def test_crash_log_defaults_off_round_trips_and_rejects_non_bool(
    tmp_path: Path,
) -> None:
    from cleave.config_schema.editor import DEFAULT_CRASH_LOG

    config_path = tmp_path / "config.yaml"
    assert load_user_config(config_path).editor.crash_log is False
    assert DEFAULT_CRASH_LOG is False

    write_user_config(replace(default_editor_settings(), crash_log=True), config_path)
    saved = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert saved["editor"]["crash_log"] is True
    assert load_user_config(config_path).editor.crash_log is True

    config_path.write_text(
        yaml.safe_dump({"editor": {"crash_log": "yes"}}, sort_keys=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="editor.crash_log must be true or false"):
        load_user_config(config_path)


def test_hold_splash_defaults_off_round_trips_and_rejects_non_bool(
    tmp_path: Path,
) -> None:
    from cleave.config_schema.editor import DEFAULT_HOLD_SPLASH

    config_path = tmp_path / "config.yaml"
    assert load_user_config(config_path).editor.hold_splash is False
    assert DEFAULT_HOLD_SPLASH is False

    write_user_config(replace(default_editor_settings(), hold_splash=True), config_path)
    saved = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert saved["editor"]["hold_splash"] is True
    assert load_user_config(config_path).editor.hold_splash is True

    config_path.write_text(
        yaml.safe_dump({"editor": {"hold_splash": "yes"}}, sort_keys=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="editor.hold_splash must be true or false"):
        load_user_config(config_path)


def test_splash_preset_defaults_random_round_trips_and_rejects_unknown(
    tmp_path: Path,
) -> None:
    from cleave.config_schema.editor import DEFAULT_SPLASH_PRESET

    config_path = tmp_path / "config.yaml"
    assert DEFAULT_SPLASH_PRESET == "random"
    assert load_user_config(config_path).editor.splash_preset == "random"

    write_user_config(
        replace(default_editor_settings(), splash_preset="default"), config_path
    )
    saved = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert saved["editor"]["splash_preset"] == "default"
    assert load_user_config(config_path).editor.splash_preset == "default"

    config_path.write_text(
        yaml.safe_dump({"editor": {"splash_preset": "logo"}}, sort_keys=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="editor.splash_preset must be one of"):
        load_user_config(config_path)


def test_first_run_state_defaults_when_missing_or_unreadable(tmp_path: Path) -> None:
    from cleave.config_schema.first_run import FirstRunState
    from cleave.user_config import saved_first_run_state

    assert saved_first_run_state(tmp_path / "missing.yaml") == FirstRunState()
    broken = tmp_path / "broken.yaml"
    broken.write_text("first_run: {welcome_done: maybe}\n", encoding="utf-8")
    assert saved_first_run_state(broken) == FirstRunState()


def test_first_run_state_round_trip_keeps_other_sections(tmp_path: Path) -> None:
    from cleave.config_schema.first_run import FirstRunState
    from cleave.config_schema.window import WindowGeometry
    from cleave.user_config import (
        persist_first_run_state,
        persist_window_geometry,
        saved_first_run_state,
        saved_window_geometry,
    )

    config_path = tmp_path / "config.yaml"
    write_user_config(replace(default_editor_settings(), ui_scale=150), config_path)
    persist_window_geometry(WindowGeometry(width=1600, height=900), config_path)
    state = FirstRunState(
        welcome_done=True, latency_setup_done=True, preview_quality_detected=True
    )
    persist_first_run_state(state, config_path)

    assert saved_first_run_state(config_path) == state
    assert saved_window_geometry(config_path) == WindowGeometry(
        width=1600, height=900
    )
    assert load_user_config(config_path).editor.ui_scale == 150
    write_user_config(default_editor_settings(), config_path)
    assert saved_first_run_state(config_path) == state


def test_navigator_expand_click_defaults_round_trips_and_rejects_unknown(
    tmp_path: Path,
) -> None:
    from cleave.config_schema.editor import DEFAULT_NAVIGATOR_EXPAND_CLICK

    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump({"editor": {"preview_quality": "balanced"}}, sort_keys=False),
        encoding="utf-8",
    )
    assert DEFAULT_NAVIGATOR_EXPAND_CLICK == "dbl-click"
    assert (
        load_user_config(config_path).editor.navigator_expand_click
        == DEFAULT_NAVIGATOR_EXPAND_CLICK
    )

    write_user_config(
        replace(default_editor_settings(), navigator_expand_click="button-only"),
        config_path,
    )
    saved = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert saved["editor"]["navigator_expand_click"] == "button-only"
    assert load_user_config(config_path).editor.navigator_expand_click == "button-only"

    config_path.write_text(
        yaml.safe_dump({"editor": {"navigator_expand_click": "hover"}}, sort_keys=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="editor.navigator_expand_click must be one of"):
        load_user_config(config_path)


def test_theme_defaults_round_trips_and_rejects_blank(tmp_path: Path) -> None:
    from cleave.config_schema.editor import DEFAULT_THEME
    from cleave.user_config import saved_editor_settings

    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump({"editor": {"preview_quality": "balanced"}}, sort_keys=False),
        encoding="utf-8",
    )
    assert load_user_config(config_path).editor.theme == DEFAULT_THEME

    write_user_config(replace(default_editor_settings(), theme="dusk"), config_path)
    saved = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert saved["editor"]["theme"] == "dusk"
    assert load_user_config(config_path).editor.theme == "dusk"
    assert saved_editor_settings(config_path).theme == "dusk"

    config_path.write_text(
        yaml.safe_dump({"editor": {"theme": "  "}}, sort_keys=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="editor.theme must be a theme name"):
        load_user_config(config_path)
    assert saved_editor_settings(config_path).theme == DEFAULT_THEME


def test_tap_latency_defaults_zero_round_trips_negative_and_clamps(
    tmp_path: Path,
) -> None:
    from cleave.config_schema.editor import (
        DEFAULT_TAP_LATENCY_MS,
        MAX_TAP_LATENCY_MS,
        MIN_TAP_LATENCY_MS,
    )

    config_path = tmp_path / "config.yaml"
    assert load_user_config(config_path).editor.tap_latency_ms == 0
    assert DEFAULT_TAP_LATENCY_MS == 0

    write_user_config(replace(default_editor_settings(), tap_latency_ms=-40), config_path)
    saved = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert saved["editor"]["tap_latency_ms"] == -40
    assert load_user_config(config_path).editor.tap_latency_ms == -40

    config_path.write_text(
        yaml.safe_dump({"editor": {"tap_latency_ms": -900}}, sort_keys=False),
        encoding="utf-8",
    )
    assert load_user_config(config_path).editor.tap_latency_ms == MIN_TAP_LATENCY_MS
    config_path.write_text(
        yaml.safe_dump({"editor": {"tap_latency_ms": 5000}}, sort_keys=False),
        encoding="utf-8",
    )
    assert load_user_config(config_path).editor.tap_latency_ms == MAX_TAP_LATENCY_MS


def test_old_residual_latency_key_is_ignored(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump({"editor": {"residual_latency_ms": 120}}, sort_keys=False),
        encoding="utf-8",
    )
    editor = load_user_config(config_path).editor
    assert editor.audio_latency_ms == 0
    assert editor.tap_latency_ms == 0


def test_simulated_screen_defaults_off_round_trips_and_rejects_unknown(
    tmp_path: Path,
) -> None:
    config_path = tmp_path / "config.yaml"
    assert load_user_config(config_path).editor.simulated_screen == "off"
    write_user_config(
        replace(default_editor_settings(), simulated_screen="2560x1440"), config_path
    )
    assert load_user_config(config_path).editor.simulated_screen == "2560x1440"
    config_path.write_text(
        yaml.safe_dump({"editor": {"simulated_screen": "800x600"}}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="editor.simulated_screen must be one of"):
        load_user_config(config_path)


def test_fresh_install_request_backs_up_then_resets_on_the_next_start(
    tmp_path: Path,
) -> None:
    from cleave.config_schema.window import WindowGeometry
    from cleave.user_config import (
        apply_pending_fresh_install,
        fresh_install_pending,
        persist_window_geometry,
        request_fresh_install,
        saved_first_run_state,
        saved_window_geometry,
    )

    config_path = tmp_path / "config.yaml"
    backups = tmp_path / "backups"
    write_user_config(
        replace(default_editor_settings(), ui_scale=150, simulated_screen="3440x1440"),
        config_path,
    )
    persist_window_geometry(WindowGeometry(width=1500, height=900), config_path)
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    data["paths"] = {"preset_root": str(tmp_path / "presets")}
    data["first_run"] = {"latency_setup_done": True}
    config_path.write_text(yaml.safe_dump(data), encoding="utf-8")
    before = config_path.read_text(encoding="utf-8")

    backup = request_fresh_install(backups, config_path)
    assert backup is not None and backup.parent == backups
    assert backup.read_text(encoding="utf-8") == before
    assert fresh_install_pending(config_path)

    # Closing the editor writes its settings and window size again.
    write_user_config(
        replace(default_editor_settings(), ui_scale=150, simulated_screen="3440x1440"),
        config_path,
    )
    persist_window_geometry(WindowGeometry(width=1600, height=900), config_path)
    assert fresh_install_pending(config_path)

    assert apply_pending_fresh_install(config_path) is True
    assert not fresh_install_pending(config_path)
    assert saved_window_geometry(config_path) is None
    assert saved_first_run_state(config_path).latency_setup_done is False
    loaded = load_user_config(config_path)
    assert loaded.editor == replace(
        default_editor_settings(), simulated_screen="3440x1440"
    )
    assert loaded.preset_root == (tmp_path / "presets").resolve()
    assert apply_pending_fresh_install(config_path) is False


def test_fresh_install_cancel_keeps_the_settings(tmp_path: Path) -> None:
    from cleave.user_config import (
        apply_pending_fresh_install,
        cancel_fresh_install,
        fresh_install_pending,
        request_fresh_install,
    )

    config_path = tmp_path / "config.yaml"
    write_user_config(replace(default_editor_settings(), ui_scale=150), config_path)
    request_fresh_install(tmp_path / "backups", config_path)
    cancel_fresh_install(config_path)
    assert not fresh_install_pending(config_path)
    assert apply_pending_fresh_install(config_path) is False
    assert load_user_config(config_path).editor.ui_scale == 150


def test_fresh_install_without_a_config_has_no_backup(tmp_path: Path) -> None:
    from cleave.user_config import apply_pending_fresh_install, request_fresh_install

    config_path = tmp_path / "config.yaml"
    assert request_fresh_install(tmp_path / "backups", config_path) is None
    assert apply_pending_fresh_install(config_path) is True
    assert not config_path.exists()


def test_navigator_sections_defaults_round_trips_and_rejects_unknown(
    tmp_path: Path,
) -> None:
    config_path = tmp_path / "config.yaml"
    assert default_editor_settings().navigator_sections == "keep-open"
    write_user_config(
        replace(default_editor_settings(), navigator_sections="compact"),
        config_path,
    )
    assert load_user_config(config_path).editor.navigator_sections == "compact"
    config_path.write_text(
        yaml.safe_dump({"editor": {"navigator_sections": "tiny"}}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="editor.navigator_sections must be one of"):
        load_user_config(config_path)
