"""Tests for Project > Back up and Project > Restore."""

from __future__ import annotations

import shutil
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest

from cleave.archive import backup_project
from cleave.paths import projects_dir
from cleave.project import write_manifest
from cleave.viz.modal import ModalHost, ModalKind
from cleave.viz.project_backup_controls import (
    BACK_UP_LABEL,
    BACK_UP_SAVED_LABEL,
    BACK_UP_TITLE,
    BACKED_UP_TITLE,
    BACKUP_CANCELLED,
    KEEP_BOTH_LABEL,
    REPLACE_LABEL,
    RESTORE_CLASH_OPEN_BODY,
    RESTORE_FAILED_TITLE,
    RESTORE_LABEL,
    RESTORE_TITLE,
    SAVE_AND_BACK_UP_LABEL,
    SHOW_IN_FOLDER,
    ProjectBackupController,
    size_label,
)

_NOW = datetime(2026, 12, 6, 14, 5, 12)


def _project(slug: str = "song") -> Path:
    project = projects_dir() / slug
    project.mkdir(parents=True)
    (project / f"{slug}.flac").write_bytes(b"mix" * 1000)
    write_manifest(
        project,
        slug=slug,
        mix_filename=f"{slug}.flac",
        original_path=project / f"{slug}.flac",
        demucs_model="htdemucs",
    )
    return project


class _Harness:
    def __init__(
        self,
        project: Path | None,
        backups: Path,
        *,
        dirty: bool = False,
        can_save: bool = True,
    ) -> None:
        self.modal = ModalHost()
        self.notes: list[str] = []
        self.opened: list[Path] = []
        self.saves = 0
        self.picks: list[Callable[[Path], None]] = []
        self.restores: list[tuple[Path, str | None]] = []
        self.controller = ProjectBackupController(
            self.modal,
            project_dir=project,
            backups_dir=lambda: backups,
            config_dirty=lambda: dirty,
            can_save=lambda: can_save,
            save=self._save,
            prompt_pick_backup=self.picks.append,
            request_restore=lambda archive, slug: self.restores.append((archive, slug)),
            open_folder=self.opened.append,
            on_notification=self.notes.append,
            now=lambda: _NOW,
        )

    def _save(self) -> None:
        self.saves += 1

    def options(self) -> tuple[str, ...]:
        view = self.modal.view_state()
        assert view is not None
        return view.options

    def press(self, label: str) -> None:
        self.modal.activate_option(self.options().index(label))

    def finish(self) -> None:
        deadline = time.monotonic() + 10.0
        while self.controller.busy:
            self.controller.tick()
            assert time.monotonic() < deadline
            time.sleep(0.01)


@pytest.fixture(autouse=True)
def _data(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path / "data"))


def test_size_label_picks_a_unit() -> None:
    assert size_label(10) == "1 KB"
    assert size_label(5 * 1024) == "5 KB"
    assert size_label(3 * (1 << 20)) == "3.0 MB"
    assert size_label(int(1.5 * (1 << 30))) == "1.5 GB"


def test_back_up_confirms_then_writes_a_dated_archive(tmp_path: Path) -> None:
    backups = tmp_path / "backups"
    harness = _Harness(_project(), backups)

    harness.controller.prompt_back_up()
    view = harness.modal.view_state()
    assert view is not None
    assert view.message == BACK_UP_TITLE
    assert [line.label for line in view.labeled_lines] == ["Project", "Size", "Folder"]
    harness.press(BACK_UP_LABEL)

    assert harness.controller.busy
    view = harness.modal.view_state()
    assert view is not None
    assert view.kind is ModalKind.PROGRESS
    harness.finish()

    output = backups / "song-2026-12-06-140512.cleave-tar.gz"
    assert output.is_file()
    view = harness.modal.view_state()
    assert view is not None
    assert view.message == BACKED_UP_TITLE
    assert view.labeled_lines[0].value == str(output)
    harness.press(SHOW_IN_FOLDER)
    assert harness.opened == [backups]


def test_unsaved_changes_offer_to_save_first(tmp_path: Path) -> None:
    harness = _Harness(_project(), tmp_path / "backups", dirty=True)

    harness.controller.prompt_back_up()
    assert harness.options() == (SAVE_AND_BACK_UP_LABEL, BACK_UP_SAVED_LABEL, "Cancel")
    harness.press(SAVE_AND_BACK_UP_LABEL)

    assert harness.saves == 1
    harness.finish()


def test_back_up_saved_version_does_not_save(tmp_path: Path) -> None:
    harness = _Harness(_project(), tmp_path / "backups", dirty=True)

    harness.controller.prompt_back_up()
    harness.press(BACK_UP_SAVED_LABEL)

    assert harness.saves == 0
    harness.finish()
    assert (tmp_path / "backups" / "song-2026-12-06-140512.cleave-tar.gz").is_file()


def test_unsaved_changes_while_soloed_only_back_up_saved(tmp_path: Path) -> None:
    harness = _Harness(_project(), tmp_path / "backups", dirty=True, can_save=False)

    harness.controller.prompt_back_up()

    assert harness.options() == (BACK_UP_SAVED_LABEL, "Cancel")


def test_cancelled_backup_notifies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from cleave.archive import ArchiveCancelled

    def slow_backup(_project: Path, _dest: Path, *, force: bool, on_progress) -> Path:
        while on_progress("Compressing project files…", 0.5):
            time.sleep(0.01)
        raise ArchiveCancelled

    monkeypatch.setattr(
        "cleave.viz.project_backup_controls.backup_project", slow_backup
    )
    harness = _Harness(_project(), tmp_path / "backups")

    harness.controller.prompt_back_up()
    harness.press(BACK_UP_LABEL)
    harness.press("Cancel")
    harness.finish()

    assert harness.notes == [BACKUP_CANCELLED]
    assert harness.modal.view_state() is None


def test_restore_without_a_clash_confirms_then_requests_it(tmp_path: Path) -> None:
    source = _project("song")
    archive = backup_project(source, tmp_path / "backups", force=False)
    shutil.rmtree(source)
    harness = _Harness(None, tmp_path / "backups")

    harness.controller.prompt_restore()
    assert len(harness.picks) == 1
    harness.picks[0](archive)
    view = harness.modal.view_state()
    assert view is not None
    assert view.message == RESTORE_TITLE
    harness.press(RESTORE_LABEL)

    assert harness.restores == [(archive, None)]


def test_restore_over_the_open_project_offers_keep_both_or_replace(
    tmp_path: Path,
) -> None:
    project = _project("song")
    archive = backup_project(project, tmp_path / "backups", force=False)
    harness = _Harness(project, tmp_path / "backups")

    harness.controller.restore_from(archive)
    view = harness.modal.view_state()
    assert view is not None
    assert view.options == (KEEP_BOTH_LABEL, REPLACE_LABEL, "Cancel")
    assert view.body == RESTORE_CLASH_OPEN_BODY
    assert view.labeled_lines[-1].value == "song-2"
    harness.press(KEEP_BOTH_LABEL)
    assert harness.restores == [(archive, "song-2")]

    harness.controller.restore_from(archive)
    harness.press(REPLACE_LABEL)
    assert harness.restores[-1] == (archive, None)


def test_restore_of_a_bad_file_says_why(tmp_path: Path) -> None:
    bogus = tmp_path / "bogus.cleave-tar.gz"
    bogus.write_bytes(b"nope")
    harness = _Harness(None, tmp_path / "backups")

    harness.controller.restore_from(bogus)

    view = harness.modal.view_state()
    assert view is not None
    assert view.message == RESTORE_FAILED_TITLE
    assert harness.restores == []
