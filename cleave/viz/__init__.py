"""Live visualizer: overlay, controls, and app loop."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from cleave.open_target import OpenTarget
    from cleave.viz.loading import LoadingWindow

__all__ = [
    "LaunchError",
    "LoadingWindow",
    "VisualizerApp",
    "build_runtime_base",
    "continue_launch",
    "launch",
    "open_loading_window",
    "render",
]

OPENING_TITLE = "Opening project"
"""Progress dialog title while a project loads."""

LOADING_MESSAGE = "Loading…"
"""Opening status while the project's files load."""

REINDEX_MESSAGE = "New Milkdrop presets found, re-indexing…"
"""Opening status while the preset folder's top level has changed."""


def __getattr__(name: str) -> Any:
    if name == "LoadingWindow":
        from cleave.viz.loading import LoadingWindow as _LoadingWindow

        return _LoadingWindow
    if name == "VisualizerApp":
        from cleave.viz.app import VisualizerApp as _VisualizerApp

        return _VisualizerApp
    if name == "build_runtime_base":
        from cleave.viz.app import build_runtime_base as _build_runtime_base

        return _build_runtime_base
    if name == "render":
        from cleave.viz.render import render as _render

        return _render
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


class LaunchError(RuntimeError):
    """Editor boot failed. The caller decides between exiting and retrying."""


def open_loading_window() -> LoadingWindow:
    """Open the pygame/GL window at the saved size and draw the loading screen."""
    from cleave.viz.loading import open_loading_window as _open_loading_window

    return _open_loading_window()


def continue_launch(
    window: LoadingWindow,
    project_dir: Path,
    *,
    config: Path | None = None,
    open_layer: str | None = None,
) -> OpenTarget | None:
    """Finish editor boot into an already-open loading window, on the page of
    the visualizer *open_layer* when it is given.

    Returns a switch request, or None when the session quit. Raises
    :class:`LaunchError` when boot fails, so a CLI target can exit while a
    picker-driven attempt returns to the picker on the same window.
    """
    from cleave.config import load_config
    from cleave.paths import library_db_path, resource_dir
    from cleave.preset_library import PresetLibrary, PresetLibraryError
    from cleave.preset_playlist import scan_all_layers
    from cleave.projectm import ProjectMLibraryError
    from cleave.viz.app import VisualizerApp, VisualizerSeed, build_runtime_base
    from cleave.viz.bootstrap import resolve_config_path, resolve_mix_path
    from cleave.viz.loading_job import JobProgress, run_loading_job
    from cleave.viz.user_presets import cleanup_unreferenced_user_presets

    audio_path = resolve_mix_path(project_dir)
    config_path = resolve_config_path(config, project_dir)

    def load(progress: JobProgress) -> VisualizerSeed | None:
        cfg = load_config(config_path, resource_dir())
        # Only once the project has loaded: one that fails to keeps its presets.
        cleanup_unreferenced_user_presets(project_dir)
        library = PresetLibrary.open(library_db_path())
        if not library.load_index(cfg.paths.preset_root):
            progress(REINDEX_MESSAGE, None)
            if not library.index(
                cfg.paths.preset_root,
                lambda done, total: progress(
                    REINDEX_MESSAGE, done / total if total else None
                ),
            ):
                return None
            progress(LOADING_MESSAGE, None)
        if progress.cancelled:
            return None
        playlists = scan_all_layers(cfg, catalog=library)
        return build_runtime_base(cfg, project_dir, audio_path, playlists, library)

    try:
        seed = run_loading_job(window, OPENING_TITLE, load, body=LOADING_MESSAGE)
        if seed is None or window.quit_requested:
            return None
        return VisualizerApp(seed).run(window, open_layer=open_layer)
    except (
        ProjectMLibraryError,
        PresetLibraryError,
        FileNotFoundError,
        ValueError,
    ) as exc:
        raise LaunchError(str(exc)) from exc


def launch(
    project_dir: Path,
    *,
    config: Path | None = None,
) -> None:
    """Entry for `python -m cleave play` and programmatic launch."""
    from cleave.open_target import OpenTarget, OpenTargetKind
    from cleave.viz.session_loop import run_editor_sessions

    from cleave.user_config import apply_pending_fresh_install
    from cleave.viz.loading import show_splash

    apply_pending_fresh_install()
    window = open_loading_window()
    show_splash(window)
    if window.quit_requested:
        window.close()
        return
    run_editor_sessions(
        window,
        OpenTarget(path=project_dir, kind=OpenTargetKind.PROJECT),
        config=config,
    )
