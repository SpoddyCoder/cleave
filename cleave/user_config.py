"""User-level Cleave preferences (~/.config/cleave/config.yaml)."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from cleave.config import CleaveConfig, EditorConfig, dump_yaml
from cleave.paths import WINDOWS_APP_FOLDER, XDG_APP_FOLDER
from cleave.config_schema.editor import (
    DEFAULT_HELP_WIDTH,
    DEFAULT_NAVIGATOR_HEIGHT,
    DEFAULT_TIMELINE_HEIGHT,
    DEFAULT_THEME,
    DEFAULT_UI_SCALE,
    DEFAULT_INSPECTOR_WIDTH,
    DEFAULT_HELP_SIDE,
    DEFAULT_HIGHLIGHT_NEW_PAGE,
    DEFAULT_SHOW_FPS,
    DEFAULT_SHOW_TIMELINE_STRIP,
    DEFAULT_SHOW_TOOLTIPS,
    DEFAULT_ANIMATED_SPLASH,
    DEFAULT_SPLASH_PRESET,
    DEFAULT_CHECK_FOR_UPDATES,
    DEFAULT_CRASH_LOG,
    DEFAULT_HOLD_SPLASH,
    DEFAULT_HIGH_PRECISION_RENDERING,
    DEFAULT_SIMULATED_SCREEN,
    SimulatedScreen,
    DEFAULT_NAVIGATOR_EXPAND_CLICK,
    DEFAULT_NAVIGATOR_SECTIONS,
    HighPrecisionRendering,
    SplashPreset,
    NavigatorExpandClick,
    NavigatorSections,
    DEFAULT_NAVIGATOR_SIDE,
    DEFAULT_EDITOR_PREVIEW_QUALITY,
    DEFAULT_NOTIFICATION_DISPLAY_SEC,
    DEFAULT_AUDIO_LATENCY_MS,
    DEFAULT_TAP_LATENCY_MS,
    ColumnSide,
    EditorPreviewQuality,
    dump_editor_section,
    parse_editor_section,
)
from cleave.config_schema.first_run import (
    FIRST_RUN_SECTION_KEY,
    FirstRunState,
    dump_first_run_section,
    parse_first_run_section,
)
from cleave.config_schema.preset_screening import (
    SCREENING_SECTION_KEY,
    ScreeningSettings,
    dump_screening_section,
    parse_screening_section,
)
from cleave.config_schema.update_check import (
    UPDATE_CHECK_SECTION_KEY,
    UpdateCheckState,
    dump_update_check_section,
    parse_update_check_section,
)
from cleave.config_schema.window import (
    WINDOW_SECTION_KEY,
    WindowGeometry,
    dump_window_section,
    parse_window_section,
)

USER_CONFIG_FILENAME = "config.yaml"


def user_config_path() -> Path:
    """Return the default user config file path.

    Windows: ``%APPDATA%\\Cleave\\config.yaml``. Linux: XDG
    (``XDG_CONFIG_HOME/cleave`` or ``~/.config/cleave``).
    """
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return (Path(appdata) / WINDOWS_APP_FOLDER / USER_CONFIG_FILENAME).resolve()
        return (
            Path.home() / "AppData" / "Roaming" / WINDOWS_APP_FOLDER / USER_CONFIG_FILENAME
        ).resolve()
    xdg_config_home = os.environ.get("XDG_CONFIG_HOME")
    if xdg_config_home:
        return (Path(xdg_config_home) / XDG_APP_FOLDER / USER_CONFIG_FILENAME).resolve()
    return (Path.home() / ".config" / XDG_APP_FOLDER / USER_CONFIG_FILENAME).resolve()


@dataclass(frozen=True)
class EditorSettings:
    preview_quality: EditorPreviewQuality
    notification_display_sec: int
    audio_latency_ms: int
    tap_latency_ms: int = DEFAULT_TAP_LATENCY_MS
    inspector_width: int = DEFAULT_INSPECTOR_WIDTH
    help_width: int = DEFAULT_HELP_WIDTH
    navigator_height: int = DEFAULT_NAVIGATOR_HEIGHT
    timeline_height: int = DEFAULT_TIMELINE_HEIGHT
    theme: str = DEFAULT_THEME
    ui_scale: int = DEFAULT_UI_SCALE
    navigator_side: ColumnSide = DEFAULT_NAVIGATOR_SIDE
    help_side: ColumnSide = DEFAULT_HELP_SIDE
    navigator_sections: NavigatorSections = DEFAULT_NAVIGATOR_SECTIONS
    navigator_expand_click: NavigatorExpandClick = DEFAULT_NAVIGATOR_EXPAND_CLICK
    highlight_new_page: bool = DEFAULT_HIGHLIGHT_NEW_PAGE
    show_tooltips: bool = DEFAULT_SHOW_TOOLTIPS
    show_fps: bool = DEFAULT_SHOW_FPS
    show_timeline_strip: bool = DEFAULT_SHOW_TIMELINE_STRIP
    animated_splash: bool = DEFAULT_ANIMATED_SPLASH
    splash_preset: SplashPreset = DEFAULT_SPLASH_PRESET
    check_for_updates: bool = DEFAULT_CHECK_FOR_UPDATES
    crash_log: bool = DEFAULT_CRASH_LOG
    hold_splash: bool = DEFAULT_HOLD_SPLASH
    high_precision_rendering: HighPrecisionRendering = DEFAULT_HIGH_PRECISION_RENDERING
    simulated_screen: SimulatedScreen = DEFAULT_SIMULATED_SCREEN


@dataclass(frozen=True)
class UserConfig:
    editor: EditorSettings
    preset_root: Path | None
    texture_paths: tuple[Path, ...] | None
    path: Path


def default_editor_settings() -> EditorSettings:
    return EditorSettings(
        preview_quality=DEFAULT_EDITOR_PREVIEW_QUALITY,
        notification_display_sec=DEFAULT_NOTIFICATION_DISPLAY_SEC,
        audio_latency_ms=DEFAULT_AUDIO_LATENCY_MS,
        tap_latency_ms=DEFAULT_TAP_LATENCY_MS,
        inspector_width=DEFAULT_INSPECTOR_WIDTH,
        help_width=DEFAULT_HELP_WIDTH,
        navigator_height=DEFAULT_NAVIGATOR_HEIGHT,
        timeline_height=DEFAULT_TIMELINE_HEIGHT,
        theme=DEFAULT_THEME,
        ui_scale=DEFAULT_UI_SCALE,
        navigator_side=DEFAULT_NAVIGATOR_SIDE,
        help_side=DEFAULT_HELP_SIDE,
        navigator_sections=DEFAULT_NAVIGATOR_SECTIONS,
        navigator_expand_click=DEFAULT_NAVIGATOR_EXPAND_CLICK,
        highlight_new_page=DEFAULT_HIGHLIGHT_NEW_PAGE,
        show_tooltips=DEFAULT_SHOW_TOOLTIPS,
        show_fps=DEFAULT_SHOW_FPS,
        show_timeline_strip=DEFAULT_SHOW_TIMELINE_STRIP,
        animated_splash=DEFAULT_ANIMATED_SPLASH,
        splash_preset=DEFAULT_SPLASH_PRESET,
        check_for_updates=DEFAULT_CHECK_FOR_UPDATES,
        crash_log=DEFAULT_CRASH_LOG,
        hold_splash=DEFAULT_HOLD_SPLASH,
        high_precision_rendering=DEFAULT_HIGH_PRECISION_RENDERING,
        simulated_screen=DEFAULT_SIMULATED_SCREEN,
    )


def _expand_path(path: Path | str) -> Path:
    return Path(os.path.expanduser(str(path))).resolve()


def _parse_paths_section(
    data: dict[str, Any],
) -> tuple[Path | None, tuple[Path, ...] | None]:
    if "paths" not in data:
        return None, None
    paths = data["paths"]
    if not isinstance(paths, dict):
        raise ValueError("paths must be a mapping")

    preset_root: Path | None = None
    if "preset_root" in paths:
        preset_root = _expand_path(paths["preset_root"])

    texture_paths: tuple[Path, ...] | None = None
    if "texture_paths" in paths:
        raw = paths["texture_paths"]
        if not isinstance(raw, list):
            raise ValueError("paths.texture_paths must be a list")
        texture_paths = tuple(_expand_path(entry) for entry in raw)

    return preset_root, texture_paths


def load_user_config(path: Path | None = None) -> UserConfig:
    resolved = (path or user_config_path()).resolve()
    if not resolved.is_file():
        return UserConfig(
            editor=default_editor_settings(),
            preset_root=None,
            texture_paths=None,
            path=resolved,
        )

    with resolved.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValueError(f"user config root must be a mapping: {resolved}")

    preset_root, texture_paths = _parse_paths_section(data)
    return UserConfig(
        editor=parse_editor_section(data),
        preset_root=preset_root,
        texture_paths=texture_paths,
        path=resolved,
    )


def saved_editor_settings(path: Path | None = None) -> EditorSettings:
    """The saved editor settings, for the window before the project config loads.

    An unreadable user config falls back to the defaults; the full config load
    reports that error in the window.
    """
    try:
        return load_user_config(path).editor
    except (OSError, ValueError, yaml.YAMLError):
        return default_editor_settings()


def editor_settings_from_config(cfg: EditorConfig) -> EditorSettings:
    return EditorSettings(
        preview_quality=cfg.preview_quality,
        notification_display_sec=cfg.notification_display_sec,
        audio_latency_ms=cfg.audio_latency_ms,
        tap_latency_ms=cfg.tap_latency_ms,
        inspector_width=cfg.inspector_width,
        help_width=cfg.help_width,
        navigator_height=cfg.navigator_height,
        timeline_height=cfg.timeline_height,
        theme=cfg.theme,
        ui_scale=cfg.ui_scale,
        navigator_side=cfg.navigator_side,
        help_side=cfg.help_side,
        navigator_sections=cfg.navigator_sections,
        navigator_expand_click=cfg.navigator_expand_click,
        highlight_new_page=cfg.highlight_new_page,
        show_tooltips=cfg.show_tooltips,
        show_fps=cfg.show_fps,
        show_timeline_strip=cfg.show_timeline_strip,
        animated_splash=cfg.animated_splash,
        splash_preset=cfg.splash_preset,
        check_for_updates=cfg.check_for_updates,
        crash_log=cfg.crash_log,
        hold_splash=cfg.hold_splash,
        high_precision_rendering=cfg.high_precision_rendering,
        simulated_screen=cfg.simulated_screen,
    )


def persist_editor_settings(cfg: CleaveConfig) -> None:
    write_user_config(
        editor_settings_from_config(cfg.editor),
        cfg.user_config_path,
    )


def _write_user_config_section(path: Path, key: str, section: dict[str, Any]) -> None:
    """Replace one top-level section and keep the rest of the file."""
    data: dict[str, Any] = {}
    if path.is_file():
        with path.open(encoding="utf-8") as fh:
            existing = yaml.safe_load(fh)
        if isinstance(existing, dict):
            data = existing
        elif existing is not None:
            raise ValueError(f"user config root must be a mapping: {path}")

    data[key] = section
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        dump_yaml(data, fh)


def write_user_config(editor: EditorSettings, path: Path) -> None:
    _write_user_config_section(path, "editor", dump_editor_section(editor))


def saved_window_geometry(path: Path | None = None) -> WindowGeometry | None:
    """The saved window size and maximised state, before any project loads.

    None when nothing is saved yet (first launch) or the user config or its
    ``window:`` section is unreadable, so the window takes its first-launch size.
    """
    resolved = (path or user_config_path()).resolve()
    try:
        if not resolved.is_file():
            return None
        with resolved.open(encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        if not isinstance(data, dict) or WINDOW_SECTION_KEY not in data:
            return None
        return parse_window_section(data)
    except (OSError, ValueError, yaml.YAMLError):
        return None


def persist_window_geometry(
    geometry: WindowGeometry, path: Path | None = None
) -> None:
    """Write only the ``window:`` section of the user config."""
    resolved = (path or user_config_path()).resolve()
    _write_user_config_section(
        resolved, WINDOW_SECTION_KEY, dump_window_section(geometry)
    )


def saved_first_run_state(path: Path | None = None) -> FirstRunState:
    """The saved first-run state. A missing or unreadable user config gives the default."""
    resolved = (path or user_config_path()).resolve()
    try:
        if not resolved.is_file():
            return FirstRunState()
        with resolved.open(encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        if not isinstance(data, dict):
            return FirstRunState()
        return parse_first_run_section(data)
    except (OSError, ValueError, yaml.YAMLError):
        return FirstRunState()


def persist_first_run_state(
    state: FirstRunState, path: Path | None = None
) -> None:
    """Write only the ``first_run:`` section of the user config."""
    resolved = (path or user_config_path()).resolve()
    _write_user_config_section(
        resolved, FIRST_RUN_SECTION_KEY, dump_first_run_section(state)
    )


def saved_update_check_state(path: Path | None = None) -> UpdateCheckState:
    """The last update check. A missing or unreadable user config gives the default."""
    resolved = (path or user_config_path()).resolve()
    try:
        if not resolved.is_file():
            return UpdateCheckState()
        with resolved.open(encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        if not isinstance(data, dict):
            return UpdateCheckState()
        return parse_update_check_section(data)
    except (OSError, ValueError, yaml.YAMLError):
        return UpdateCheckState()


def persist_update_check_state(
    state: UpdateCheckState, path: Path | None = None
) -> None:
    """Write only the ``update_check:`` section of the user config."""
    resolved = (path or user_config_path()).resolve()
    _write_user_config_section(
        resolved, UPDATE_CHECK_SECTION_KEY, dump_update_check_section(state)
    )


def saved_screening_settings(path: Path | None = None) -> ScreeningSettings:
    """The saved preset check settings. A missing or unreadable user config gives the default."""
    resolved = (path or user_config_path()).resolve()
    try:
        if not resolved.is_file():
            return ScreeningSettings()
        with resolved.open(encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        if not isinstance(data, dict):
            return ScreeningSettings()
        return parse_screening_section(data)
    except (OSError, ValueError, yaml.YAMLError):
        return ScreeningSettings()


def persist_screening_settings(
    settings: ScreeningSettings, path: Path | None = None
) -> None:
    """Write only the ``preset_screening:`` section of the user config."""
    resolved = (path or user_config_path()).resolve()
    _write_user_config_section(
        resolved, SCREENING_SECTION_KEY, dump_screening_section(settings)
    )


# Top-level key marking a requested reset to a fresh install. The reset runs
# at the next start-up, so the settings Cleave writes as it closes are wiped too.
FRESH_INSTALL_KEY = "fresh_install_next_start"
# Sections a fresh install keeps: where the presets and textures live.
_FRESH_INSTALL_KEEP_SECTIONS = ("paths",)
FRESH_INSTALL_BACKUP_PREFIX = "config-"


def _read_user_config_mapping(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"user config root must be a mapping: {path}")
    return data


def back_up_user_config(backups: Path, path: Path | None = None) -> Path | None:
    """Copy the user config into *backups* as ``config-<time>.yaml``.

    None when there is no user config to copy.
    """
    import shutil
    from datetime import datetime

    resolved = (path or user_config_path()).resolve()
    if not resolved.is_file():
        return None
    backups.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = backups / f"{FRESH_INSTALL_BACKUP_PREFIX}{stamp}.yaml"
    suffix = 1
    while target.exists():
        suffix += 1
        target = backups / f"{FRESH_INSTALL_BACKUP_PREFIX}{stamp}-{suffix}.yaml"
    shutil.copy2(resolved, target)
    return target


def fresh_install_pending(path: Path | None = None) -> bool:
    """True when a reset to a fresh install waits for the next start-up."""
    resolved = (path or user_config_path()).resolve()
    try:
        return _read_user_config_mapping(resolved).get(FRESH_INSTALL_KEY) is True
    except (OSError, ValueError, yaml.YAMLError):
        return False


def request_fresh_install(backups: Path, path: Path | None = None) -> Path | None:
    """Back up the user config, then mark it to reset at the next start-up.

    Returns the backup, or None when there was no config to copy.
    """
    resolved = (path or user_config_path()).resolve()
    backup = back_up_user_config(backups, resolved)
    data = _read_user_config_mapping(resolved)
    data[FRESH_INSTALL_KEY] = True
    resolved.parent.mkdir(parents=True, exist_ok=True)
    with resolved.open("w", encoding="utf-8") as fh:
        dump_yaml(data, fh)
    return backup


def cancel_fresh_install(path: Path | None = None) -> None:
    """Drop a pending reset to a fresh install."""
    resolved = (path or user_config_path()).resolve()
    data = _read_user_config_mapping(resolved)
    if data.pop(FRESH_INSTALL_KEY, None) is None:
        return
    with resolved.open("w", encoding="utf-8") as fh:
        dump_yaml(data, fh)


def reset_to_fresh_install(path: Path | None = None) -> None:
    """Put the user config back to a new install's.

    Drops the saved window size, the editor settings, the first-run steps,
    the last update check, and the preset check settings. Keeps ``paths:`` and the simulated screen
    (``editor.simulated_screen``), so a simulated first launch can follow.
    Projects, presets, curation, and downloads are not in this file.
    """
    resolved = (path or user_config_path()).resolve()
    data = _read_user_config_mapping(resolved)
    kept: dict[str, Any] = {
        key: data[key] for key in _FRESH_INSTALL_KEEP_SECTIONS if key in data
    }
    editor = data.get("editor")
    if isinstance(editor, dict) and "simulated_screen" in editor:
        kept["editor"] = {"simulated_screen": editor["simulated_screen"]}
    if not kept:
        if resolved.is_file():
            resolved.unlink()
        return
    with resolved.open("w", encoding="utf-8") as fh:
        dump_yaml(kept, fh)


def apply_pending_fresh_install(path: Path | None = None) -> bool:
    """Run a reset to a fresh install that the last session asked for.

    Call before anything reads the user config. True when it reset.
    An unreadable config is left for the config load to report.
    """
    resolved = (path or user_config_path()).resolve()
    if not fresh_install_pending(resolved):
        return False
    try:
        reset_to_fresh_install(resolved)
    except (OSError, ValueError, yaml.YAMLError):
        return False
    return True
