"""Project > Back up and Project > Restore.

Back up says what it will save and where, offering to save unsaved changes
first, then compresses the project folder into a dated ``.cleave-tar.gz`` in the
backups folder on a worker thread, behind a progress dialog. Restore picks a
backup in the file picker, asks whether to keep both or replace when a project
of the same name exists, then leaves the session to unpack and open it in the
loading window (:func:`cleave.viz.session_loop`).
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from cleave.archive import (
    ArchiveCancelled,
    BACKUP_STEP,
    backup_file_name,
    backup_project,
    free_project_slug,
    project_size_bytes,
    read_archive_slug,
)
from cleave.paths import project_dir as project_dir_for_slug
from cleave.project import load_manifest
from cleave.viz.loading_job import JobProgress
from cleave.viz.modal import ButtonRole, ModalHost, ModalLabeledLine, ModalOption

BACK_UP_TITLE = "Back up project"
BACK_UP_LABEL = "Back up"
BACK_UP_BODY = (
    "Saves the whole project folder (stems, song analysis, and settings) to a "
    "new file in the backups folder. Copy the file to another computer and use "
    "Project > Restore there to bring the project back. Preset packs are not "
    "included."
)
UNSAVED_BODY = (
    "This project has unsaved changes. A backup holds the project as saved, so "
    "save first to include them."
)
SAVE_AND_BACK_UP_LABEL = "Save and back up"
BACK_UP_SAVED_LABEL = "Back up saved version"
BACKED_UP_TITLE = "Project backed up"
BACKUP_FAILED_TITLE = "Could not back up project"
BACKUP_CANCELLED = "Project backup cancelled"
RESTORE_TITLE = "Restore project"
RESTORE_LABEL = "Restore and open"
RESTORE_BODY = (
    "Unpacks the backup into your projects folder and opens it. Cleave asks to "
    "save unsaved changes first."
)
RESTORE_CLASH_BODY = (
    "A project with this name already exists. Keep both restores the backup "
    "under a new name. Replace deletes the existing project and puts the backup "
    "in its place."
)
RESTORE_CLASH_OPEN_BODY = (
    "This backup is of the project you have open. Keep both restores it under a "
    "new name. Replace deletes the open project, with any unsaved changes, and "
    "puts the backup in its place."
)
KEEP_BOTH_LABEL = "Keep both"
REPLACE_LABEL = "Replace"
RESTORE_FAILED_TITLE = "Could not restore project"
SHOW_IN_FOLDER = "Show in folder"


def size_label(size_bytes: int) -> str:
    """A file size in KB, MB, or GB, for a dialog line."""
    for unit, scale in (("GB", 1 << 30), ("MB", 1 << 20)):
        if size_bytes >= scale:
            return f"{size_bytes / scale:.1f} {unit}"
    return f"{max(1, round(size_bytes / 1024))} KB"


class _BackupJob:
    """One backup running on a worker thread."""

    def __init__(self, project_dir: Path, output: Path) -> None:
        self.progress = JobProgress(BACKUP_STEP)
        self.output = output
        self.error: str | None = None
        self.cancelled = False
        self._thread = threading.Thread(
            target=self._run,
            args=(project_dir,),
            name="cleave-project-backup",
            daemon=True,
        )
        self._thread.start()

    def _run(self, project_dir: Path) -> None:
        try:
            backup_project(
                project_dir, self.output, force=False, on_progress=self.progress
            )
        except ArchiveCancelled:
            self.cancelled = True
        except (FileNotFoundError, FileExistsError, ValueError, OSError) as exc:
            self.error = str(exc)

    @property
    def done(self) -> bool:
        return not self._thread.is_alive()


class ProjectBackupController:
    """Back up the open project and restore one from a backup.

    ``prompt_pick_backup`` opens the file picker and calls back with the
    chosen file; ``request_restore`` leaves the session to unpack a backup
    under a slug (None keeps its own) and open it. ``save`` writes the project,
    ``config_dirty`` and ``can_save`` say whether there is anything to save and
    whether saving is allowed now (not while a layer is soloed).
    """

    def __init__(
        self,
        modal_host: ModalHost,
        *,
        project_dir: Path | None,
        backups_dir: Callable[[], Path],
        config_dirty: Callable[[], bool],
        can_save: Callable[[], bool],
        save: Callable[[], None],
        prompt_pick_backup: Callable[[Callable[[Path], None]], None],
        request_restore: Callable[[Path, str | None], None],
        open_folder: Callable[[Path], None],
        on_notification: Callable[[str], None],
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._modal = modal_host
        self._project_dir = project_dir
        self._backups_dir = backups_dir
        self._config_dirty = config_dirty
        self._can_save = can_save
        self._save = save
        self._prompt_pick_backup = prompt_pick_backup
        self._request_restore = request_restore
        self._open_folder = open_folder
        self._notify = on_notification
        self._now = now
        self._job: _BackupJob | None = None

    @property
    def busy(self) -> bool:
        """True while a backup is being written."""
        return self._job is not None

    def prompt_back_up(self) -> None:
        """Say what the backup holds and where it goes; Back up writes it."""
        project_dir = self._project_dir
        if project_dir is None or self._modal.active or self.busy:
            return
        lines = (
            ModalLabeledLine("Project", project_dir.name),
            ModalLabeledLine("Size", size_label(project_size_bytes(project_dir))),
            ModalLabeledLine("Folder", str(self._backups_dir())),
        )
        if not self._config_dirty():
            self._modal.prompt_confirm(
                BACK_UP_TITLE,
                BACK_UP_LABEL,
                self._start,
                body=BACK_UP_BODY,
                labeled_lines=lines,
            )
            return
        cancel = ModalOption("Cancel", lambda: None)
        if self._can_save():
            options = [
                ModalOption(
                    SAVE_AND_BACK_UP_LABEL, self._save_and_start, ButtonRole.PRIMARY
                ),
                ModalOption(BACK_UP_SAVED_LABEL, self._start),
                cancel,
            ]
        else:
            options = [
                ModalOption(BACK_UP_SAVED_LABEL, self._start, ButtonRole.PRIMARY),
                cancel,
            ]
        self._modal.prompt_buttons(
            BACK_UP_TITLE,
            options,
            body=f"{UNSAVED_BODY} {BACK_UP_BODY}",
            labeled_lines=lines,
        )

    def _save_and_start(self) -> None:
        self._save()
        self._start()

    def _start(self) -> None:
        project_dir = self._project_dir
        if project_dir is None or self.busy:
            return
        try:
            slug = load_manifest(project_dir).slug
        except (FileNotFoundError, ValueError, OSError) as exc:
            self._modal.prompt_notice(BACKUP_FAILED_TITLE, body=str(exc))
            return
        output = self._backups_dir() / backup_file_name(slug, self._now())
        job = _BackupJob(project_dir, output)
        self._job = job
        self._modal.prompt_progress(
            BACK_UP_TITLE,
            body=BACKUP_STEP,
            labeled_lines=(ModalLabeledLine("File", output.name),),
            on_cancel=job.progress.cancel,
        )

    def tick(self) -> None:
        """Move the bar, and say how the backup ended once it has."""
        job = self._job
        if job is None:
            return
        if not job.done:
            if not job.progress.cancelled:
                _step, fraction = job.progress.latest()
                self._modal.update_progress(fraction)
            return
        self._job = None
        if job.cancelled:
            self._notify(BACKUP_CANCELLED)
            return
        if job.error is not None:
            self._modal.prompt_notice(BACKUP_FAILED_TITLE, body=job.error)
            return
        folder = job.output.parent
        self._modal.prompt_buttons(
            BACKED_UP_TITLE,
            [
                ModalOption(SHOW_IN_FOLDER, lambda: self._show_folder(folder)),
                ModalOption("OK", lambda: None, ButtonRole.PRIMARY),
            ],
            initial_focus_index=1,
            body=f"Saved {size_label(job.output.stat().st_size)}.",
            labeled_lines=(ModalLabeledLine("File", str(job.output)),),
        )

    def prompt_restore(self) -> None:
        if self._modal.active or self.busy:
            return
        self._prompt_pick_backup(self.restore_from)

    def restore_from(self, archive: Path) -> None:
        """Ask how to restore *archive*, then leave the session to unpack it."""
        try:
            slug = read_archive_slug(archive)
        except (FileNotFoundError, ValueError) as exc:
            self._modal.prompt_notice(RESTORE_FAILED_TITLE, body=str(exc))
            return
        lines = [
            ModalLabeledLine("File", archive.name),
            ModalLabeledLine("Project", slug),
        ]
        if not project_dir_for_slug(slug).exists():
            self._modal.prompt_confirm(
                RESTORE_TITLE,
                RESTORE_LABEL,
                lambda: self._request_restore(archive, None),
                body=RESTORE_BODY,
                labeled_lines=lines,
            )
            return
        copy_slug = free_project_slug(slug)
        lines.append(ModalLabeledLine("Keep both as", copy_slug))
        is_open = (
            self._project_dir is not None
            and self._project_dir.resolve() == project_dir_for_slug(slug).resolve()
        )
        self._modal.prompt_buttons(
            RESTORE_TITLE,
            [
                ModalOption(
                    KEEP_BOTH_LABEL,
                    lambda: self._request_restore(archive, copy_slug),
                    ButtonRole.PRIMARY,
                ),
                ModalOption(
                    REPLACE_LABEL,
                    lambda: self._request_restore(archive, None),
                    ButtonRole.DANGER,
                ),
                ModalOption("Cancel", lambda: None),
            ],
            body=RESTORE_CLASH_OPEN_BODY if is_open else RESTORE_CLASH_BODY,
            labeled_lines=tuple(lines),
        )

    def _show_folder(self, folder: Path) -> None:
        try:
            self._open_folder(folder)
        except OSError as exc:
            self._notify(f"Could not open the backups folder: {exc}")
