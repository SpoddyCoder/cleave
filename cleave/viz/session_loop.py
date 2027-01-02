"""One loading window, many editor sessions.

Cold start, an explicit play target, and File > New / Open all come through
here. The window closes once, when the user quits or cancels with nothing
left to open.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from cleave.open_target import OpenTarget, OpenTargetKind
from cleave.stems import NEW_PROJECT_STEM_COUNT, StemCount, StemSource
from cleave.viz.file_picker import PickerMode
from cleave.viz.loading import LoadingWindow
from cleave.viz.loading_job import run_loading_job

NEW_PROJECT_TITLE = "Creating project"
"""Progress dialog title while a new project's song is set up."""
RESEPARATE_PROGRESS_TITLE = "Separating stems"
"""Progress dialog title while an open project's song is split."""
RESTORE_PROGRESS_TITLE = "Restoring project"
"""Progress dialog title while a project backup unpacks."""


def run_editor_sessions(
    window: LoadingWindow,
    target: OpenTarget | None,
    *,
    config: Path | None = None,
    beat_detection_stem: StemSource | None = None,
) -> None:
    """Separate when needed, launch, and repeat when the session switches project.

    ``target`` None starts at the cold-start picker. An audio target is stem-split
    on the loading window. A project target launches that directory. A switch
    request from the live session becomes the next target on the same window.
    """
    try:
        _run_sessions(
            window,
            target,
            config=config,
            beat_detection_stem=beat_detection_stem,
        )
    finally:
        if getattr(window, "video_quit", False) is not True:
            window.close()


def _run_sessions(
    window: LoadingWindow,
    target: OpenTarget | None,
    *,
    config: Path | None,
    beat_detection_stem: StemSource | None,
) -> None:
    from cleave.config import drive_layer_from_stem
    from cleave.viz import continue_launch
    from cleave.viz.bootstrap import resolve_config_path
    from cleave.viz.file_picker_host import run_file_picker, show_picker_error

    current = target
    picker_mode = PickerMode.COLD_START
    while True:
        if current is None:
            current = run_file_picker(window, mode=picker_mode)
            if current is None or window.quit_requested:
                return
        if current.kind is OpenTargetKind.AUDIO and current.stem_count is None:
            chosen = _ask_split(window)
            if window.quit_requested:
                return
            if chosen is None:
                picker_mode = PickerMode.NEW_PROJECT
                current = None
                continue
            current = replace(current, stem_count=chosen)
        try:
            project_dir = _project_dir_for(
                window,
                current,
                beat_detection_stem=beat_detection_stem,
            )
            if project_dir is None:
                return
            opening: dict[str, str] = {}
            if current.stem_pick is not None:
                slot, stem = current.stem_pick
                config_path = resolve_config_path(config, project_dir)
                if config_path is not None and drive_layer_from_stem(
                    config_path, slot, stem
                ):
                    opening["open_layer"] = slot
            request = continue_launch(window, project_dir, config=config, **opening)
        except (FileNotFoundError, ValueError, RuntimeError) as exc:
            if getattr(window, "video_quit", False) is True:
                raise
            if window.quit_requested:
                return
            if not show_picker_error(window, str(exc)):
                return
            if current.kind is OpenTargetKind.RESEPARATE:
                # A split that fails leaves the project as it was.
                current = OpenTarget(current.path, OpenTargetKind.PROJECT)
                continue
            picker_mode = _picker_mode_after_failure(current)
            current = None
            continue
        if isinstance(request, OpenTarget):
            current = request
            continue
        return


def _project_dir_for(
    window: LoadingWindow,
    target: OpenTarget,
    *,
    beat_detection_stem: StemSource | None,
) -> Path | None:
    """Return the project directory, or None when the user closed the window."""
    window.ensure_imgui()
    if target.kind is OpenTargetKind.PROJECT:
        return target.path
    if target.kind is OpenTargetKind.PROJECT_ARCHIVE:
        return _restore_archive(window, target)
    from cleave.separate_job import run_separate_in_child

    reseparate = target.kind is OpenTargetKind.RESEPARATE
    title = RESEPARATE_PROGRESS_TITLE if reseparate else NEW_PROJECT_TITLE
    path = target.path
    stem_count = target.stem_count
    # The split runs in a child process, so its long GIL-holding stretches
    # never stall the window, and runs to the end even if the window closes,
    # so no project is left half written.
    project_dir = run_loading_job(
        window,
        title,
        lambda progress: run_separate_in_child(
            path,
            force=reseparate,
            stem_count=stem_count,
            beat_detection_stem=beat_detection_stem,
            on_progress=progress,
        ),
    )
    if window.quit_requested:
        return None
    return project_dir


def _restore_archive(window: LoadingWindow, target: OpenTarget) -> Path | None:
    """Unpack a project backup, or None when the user closed the window.

    Nothing lands in the projects folder until every file has unpacked, so
    closing the window part way leaves it as it was.
    """
    import tarfile

    from cleave.archive import ArchiveCancelled, restore_project

    archive = target.path
    try:
        project_dir = run_loading_job(
            window,
            RESTORE_PROGRESS_TITLE,
            lambda progress: restore_project(
                archive,
                as_slug=target.restore_slug,
                force=True,
                on_progress=progress,
            ),
        )
    except ArchiveCancelled:
        return None
    except (tarfile.TarError, EOFError, OSError) as exc:
        if isinstance(exc, FileNotFoundError):
            raise
        raise ValueError(f"could not restore {archive.name}: {exc}") from exc
    if window.quit_requested:
        return None
    return project_dir


def _ask_split(window: LoadingWindow) -> StemCount | None:
    """How many stems to split a new project into, or None when the user cancelled.

    The dialog starts on the full mix. Without stem split installed there is nothing
    to choose; the analysis reports that itself, so the default goes through.
    """
    from cleave.separate import stem_split_available
    from cleave.viz.loading_modal import choose_split

    default = NEW_PROJECT_STEM_COUNT
    if not stem_split_available():
        return default
    window.ensure_imgui()
    return choose_split(window, default)


def _picker_mode_after_failure(target: OpenTarget | None) -> PickerMode:
    """Picker mode to offer after a failed open.

    Audio returns to new-project; a project directory or a failed restore to
    open-project (the session picker never unpacks a backup, since only the
    editor asks whether to replace a project of the same name).
    A cold start that never accepted a target stays on cold start.
    """
    if target is None:
        return PickerMode.COLD_START
    if target.kind is OpenTargetKind.AUDIO:
        return PickerMode.NEW_PROJECT
    if target.kind in (
        OpenTargetKind.PROJECT,
        OpenTargetKind.PROJECT_ARCHIVE,
    ):
        return PickerMode.OPEN_PROJECT
    return PickerMode.COLD_START
