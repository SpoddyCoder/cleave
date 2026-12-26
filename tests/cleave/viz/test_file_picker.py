"""File picker navigation, listing, and drives."""

from __future__ import annotations

from pathlib import Path, PureWindowsPath

import pytest

from cleave.open_target import OpenTargetKind
from cleave.paths import drive_roots, install_dir
from cleave.project import PROJECT_FILENAME
from cleave.viz.file_picker import (
    MAX_ROWS,
    ROOT_CRUMB_LABEL,
    TITLE,
    FilePicker,
    PickerAction,
    PickerCrumb,
    PickerFocus,
    PickerMode,
    PickerRowKind,
    picker_crumbs,
    picker_mode_rejection,
    picker_shortcuts,
)


@pytest.fixture
def data_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path / "cleave"))
    return tmp_path


def _project(parent: Path, name: str) -> Path:
    path = parent / name
    path.mkdir(parents=True)
    (path / PROJECT_FILENAME).write_text("slug: x\n")
    return path


def _wav(parent: Path, name: str) -> Path:
    path = parent / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"RIFF")
    return path


def _labels(picker: FilePicker) -> list[str]:
    return [row.label for row in picker.rows]


def _shortcut_index(picker: FilePicker, label: str) -> int:
    return next(
        index
        for index, shortcut in enumerate(picker.shortcuts)
        if shortcut.label == label
    )


def test_starts_in_projects_dir_and_creates_it(data_root: Path) -> None:
    from cleave.paths import projects_dir

    picker = FilePicker()
    assert picker.current == projects_dir()
    assert projects_dir().is_dir()
    assert picker.view_state().active_shortcut == 0
    assert picker.shortcuts[0].label == "Projects"
    assert picker.selected_shortcut == _shortcut_index(picker, "Projects")
    assert picker.view_state().title == TITLE


def test_open_project_starts_in_projects_dir(data_root: Path) -> None:
    from cleave.paths import projects_dir

    picker = FilePicker(mode=PickerMode.OPEN_PROJECT)
    assert picker.current == projects_dir()
    assert projects_dir().is_dir()
    assert picker.selected_shortcut == _shortcut_index(picker, "Projects")
    assert picker.view_state().title == "Open a Cleave project"


def test_new_project_starts_at_home_without_creating_projects(
    data_root: Path,
    home_dir: Path,
) -> None:
    from cleave.paths import projects_dir

    picker = FilePicker(mode=PickerMode.NEW_PROJECT)
    assert picker.current == home_dir
    assert picker.selected_shortcut == _shortcut_index(picker, "Home")
    assert picker.view_state().title == (
        "Select an audio file to create a new project"
    )
    assert not projects_dir().exists()


def test_open_project_listing_omits_audio_and_marks_projects(tmp_path: Path) -> None:
    _project(tmp_path, "song")
    (tmp_path / "plain").mkdir()
    _wav(tmp_path, "tune.wav")

    picker = FilePicker(current=tmp_path, mode=PickerMode.OPEN_PROJECT)
    kinds = {row.label: row.kind for row in picker.rows}
    assert "tune.wav" not in kinds
    assert kinds["song"] is PickerRowKind.PROJECT
    assert kinds["plain"] is PickerRowKind.DIRECTORY


def test_new_project_lists_audio_and_project_dirs_as_directories(
    tmp_path: Path,
) -> None:
    _project(tmp_path, "song")
    _wav(tmp_path, "tune.wav")

    picker = FilePicker(current=tmp_path, mode=PickerMode.NEW_PROJECT)
    kinds = {row.label: row.kind for row in picker.rows}
    assert kinds["tune.wav"] is PickerRowKind.AUDIO
    assert kinds["song"] is PickerRowKind.DIRECTORY


def test_new_project_accepts_audio_and_enters_a_project_dir(tmp_path: Path) -> None:
    song = _wav(tmp_path, "song.wav")
    project = _project(tmp_path, "album")

    picker = FilePicker(current=tmp_path, mode=PickerMode.NEW_PROJECT)
    audio = next(index for index, row in enumerate(picker.rows) if row.target == song)
    picker.select_row(audio)
    target = picker.open_row()
    assert target is not None
    assert target.kind is OpenTargetKind.AUDIO
    assert target.path == song

    picker = FilePicker(current=tmp_path, mode=PickerMode.NEW_PROJECT)
    album = next(
        index for index, row in enumerate(picker.rows) if row.target == project
    )
    assert picker.rows[album].kind is PickerRowKind.DIRECTORY
    picker.select_row(album)
    assert picker.open_row() is None
    assert picker.current == project
    assert picker.status == ""


def test_open_project_rejects_an_audio_file(tmp_path: Path) -> None:
    song = _wav(tmp_path, "song.wav")
    picker = FilePicker(current=tmp_path)
    audio = next(index for index, row in enumerate(picker.rows) if row.target == song)
    picker.select_row(audio)
    picker.mode = PickerMode.OPEN_PROJECT

    assert picker.open_row() is None
    assert picker.current == tmp_path
    assert picker.status == picker_mode_rejection(PickerMode.OPEN_PROJECT, song)
    assert picker.status == f"select a Cleave project, not {song.name}"


def test_cold_start_accepts_audio_and_project(tmp_path: Path) -> None:
    song = _wav(tmp_path, "song.wav")
    project = _project(tmp_path, "album")

    picker = FilePicker(current=tmp_path, mode=PickerMode.COLD_START)
    audio = next(index for index, row in enumerate(picker.rows) if row.target == song)
    picker.select_row(audio)
    target = picker.open_row()
    assert target is not None
    assert target.kind is OpenTargetKind.AUDIO
    assert target.path == song

    picker = FilePicker(current=tmp_path)
    album = next(
        index for index, row in enumerate(picker.rows) if row.target == project
    )
    assert picker.rows[album].kind is PickerRowKind.PROJECT
    picker.select_row(album)
    target = picker.open_row()
    assert target is not None
    assert target.kind is OpenTargetKind.PROJECT
    assert target.path == project


def test_open_project_accepts_a_project_directory(tmp_path: Path) -> None:
    project = _project(tmp_path, "album")
    picker = FilePicker(current=tmp_path, mode=PickerMode.OPEN_PROJECT)
    album = next(
        index for index, row in enumerate(picker.rows) if row.target == project
    )
    picker.select_row(album)
    target = picker.open_row()
    assert target is not None
    assert target.kind is OpenTargetKind.PROJECT
    assert target.path == project


def test_listing_order_directories_then_audio(tmp_path: Path) -> None:
    (tmp_path / "beta").mkdir()
    (tmp_path / "alpha").mkdir()
    _wav(tmp_path, "zz.wav")
    _wav(tmp_path, "aa.wav")
    _wav(tmp_path, "notes.txt")

    picker = FilePicker(current=tmp_path)
    assert _labels(picker) == ["..", "alpha", "beta", "aa.wav", "zz.wav"]


def test_listing_includes_supported_audio_in_name_order(tmp_path: Path) -> None:
    for name in (
        "tune.ogg",
        "SONG.MP3",
        "clip.aif",
        "track.FLAC",
        "voice.m4a",
        "radio.aac",
        "live.aiff",
        "mix.wav",
        "notes.txt",
        "video.mp4",
    ):
        _wav(tmp_path, name)

    picker = FilePicker(current=tmp_path)
    assert _labels(picker) == [
        "..",
        "clip.aif",
        "live.aiff",
        "mix.wav",
        "radio.aac",
        "SONG.MP3",
        "track.FLAC",
        "tune.ogg",
        "voice.m4a",
    ]


def test_dotfiles_skipped(tmp_path: Path) -> None:
    (tmp_path / ".hidden").mkdir()
    _wav(tmp_path, ".secret.wav")
    _wav(tmp_path, "song.wav")

    picker = FilePicker(current=tmp_path)
    assert _labels(picker) == ["..", "song.wav"]


def test_project_directories_tagged(tmp_path: Path) -> None:
    _project(tmp_path, "song")
    (tmp_path / "plain").mkdir()

    picker = FilePicker(current=tmp_path)
    kinds = {row.label: row.kind for row in picker.rows}
    assert kinds["song"] is PickerRowKind.PROJECT
    assert kinds["plain"] is PickerRowKind.DIRECTORY


def test_enter_directory_and_parent_restores_highlight(tmp_path: Path) -> None:
    child = tmp_path / "music"
    _wav(child, "song.wav")

    picker = FilePicker(current=tmp_path)
    picker.handle(PickerAction.MOVE_DOWN)
    picker.handle(PickerAction.ENTER)
    assert picker.current == child

    picker.handle(PickerAction.PARENT)
    assert picker.current == tmp_path
    assert picker.selected_row is not None
    assert picker.selected_row.label == "music"


def test_parent_row_walks_up(tmp_path: Path) -> None:
    child = tmp_path / "music"
    child.mkdir()

    picker = FilePicker(current=child)
    assert picker.selected_row is not None
    assert picker.selected_row.kind is PickerRowKind.PARENT
    picker.handle(PickerAction.ACCEPT)
    assert picker.current == tmp_path


def test_accept_mp3_returns_audio_target(tmp_path: Path) -> None:
    song = _wav(tmp_path, "song.mp3")

    picker = FilePicker(current=tmp_path)
    picker.handle(PickerAction.MOVE_DOWN)
    target = picker.handle(PickerAction.ACCEPT)
    assert target is not None
    assert target.kind is OpenTargetKind.AUDIO
    assert target.path == song


def test_accept_wav_returns_audio_target(tmp_path: Path) -> None:
    song = _wav(tmp_path, "song.wav")

    picker = FilePicker(current=tmp_path)
    picker.handle(PickerAction.MOVE_DOWN)
    target = picker.handle(PickerAction.ACCEPT)
    assert target is not None
    assert target.kind is OpenTargetKind.AUDIO
    assert target.path == song


def test_accept_project_returns_project_target(tmp_path: Path) -> None:
    project = _project(tmp_path, "song")

    picker = FilePicker(current=tmp_path)
    picker.handle(PickerAction.MOVE_DOWN)
    target = picker.handle(PickerAction.ACCEPT)
    assert target is not None
    assert target.kind is OpenTargetKind.PROJECT
    assert target.path == project


def test_right_enters_project_without_accepting(tmp_path: Path) -> None:
    project = _project(tmp_path, "song")

    picker = FilePicker(current=tmp_path)
    picker.handle(PickerAction.MOVE_DOWN)
    assert picker.handle(PickerAction.ENTER) is None
    assert picker.current == project


def test_accept_plain_directory_enters_it(tmp_path: Path) -> None:
    plain = tmp_path / "Documents"
    plain.mkdir()

    picker = FilePicker(current=tmp_path)
    picker.handle(PickerAction.MOVE_DOWN)
    assert picker.handle(PickerAction.ACCEPT) is None
    assert picker.current == plain



def test_a_listing_selects_its_first_entry_not_the_parent(tmp_path: Path) -> None:
    (tmp_path / "album").mkdir()
    _wav(tmp_path, "song.wav")
    picker = FilePicker(current=tmp_path)
    assert picker.selected_row is not None
    assert picker.selected_row.label == "album"

    picker.navigate_to(tmp_path / "album")
    assert picker.selected_index == 0
    assert picker.selected_row is not None
    assert picker.selected_row.kind is PickerRowKind.PARENT

    picker.go_parent()
    assert picker.selected_row is not None
    assert picker.selected_row.label == "album"

def test_cancel_sets_flag(tmp_path: Path) -> None:
    picker = FilePicker(current=tmp_path)
    picker.handle(PickerAction.CANCEL)
    assert picker.cancelled


def test_select_row_moves_the_selection_without_opening(tmp_path: Path) -> None:
    _wav(tmp_path, "song.wav")
    picker = FilePicker(current=tmp_path)
    picker.select_row(1)
    assert picker.selected_index == 1
    assert picker.current == tmp_path
    assert not picker.cancelled


def test_move_clamps_to_listing(tmp_path: Path) -> None:
    _wav(tmp_path, "song.wav")
    picker = FilePicker(current=tmp_path)
    last = len(picker.rows) - 1

    for _ in range(last + 5):
        picker.handle(PickerAction.MOVE_DOWN)
    assert picker.selected_index == last
    assert picker.focus is PickerFocus.LIST
    for _ in range(last):
        picker.handle(PickerAction.MOVE_UP)
    assert picker.selected_index == 0
    assert picker.focus is PickerFocus.LIST


def test_listing_capped_with_note(tmp_path: Path) -> None:
    for index in range(MAX_ROWS + 5):
        (tmp_path / f"dir{index:04d}").mkdir()

    picker = FilePicker(current=tmp_path)
    view = picker.view_state()
    assert view.truncated
    assert view.rows[-1].kind is PickerRowKind.NOTE


def test_unreadable_directory_does_not_crash(tmp_path: Path) -> None:
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o000)
    try:
        picker = FilePicker(current=locked)
        assert _labels(picker) == [".."]
    finally:
        locked.chmod(0o755)


def test_volume_root_parent_is_drives_listing() -> None:
    picker = FilePicker(current=Path("/"))
    picker.handle(PickerAction.PARENT)
    assert picker.current is None
    assert picker.view_state().location == "Drives"
    assert all(row.kind is PickerRowKind.DRIVE for row in picker.rows)


def test_crumbs_run_from_drives_to_the_current_folder(tmp_path: Path) -> None:
    inner = tmp_path / "album"
    inner.mkdir()
    crumbs = FilePicker(current=inner).view_state().crumbs
    assert crumbs[0] == PickerCrumb("Drives")
    assert crumbs[1] == PickerCrumb(ROOT_CRUMB_LABEL, Path("/"))
    assert crumbs[-1] == PickerCrumb("album", inner)
    assert [crumb.label for crumb in crumbs[2:]] == list(inner.parts[1:])


def test_crumbs_name_a_windows_drive_by_its_letter() -> None:
    crumbs = picker_crumbs(PureWindowsPath("C:/Users/me"))  # type: ignore[arg-type]
    assert [crumb.label for crumb in crumbs] == ["Drives", "C:", "Users", "me"]


def test_drives_listing_has_one_crumb() -> None:
    picker = FilePicker()
    picker.show_drives()
    assert picker.view_state().crumbs == (PickerCrumb("Drives"),)


def test_goto_crumb_goes_up_and_keeps_the_folder_left(tmp_path: Path) -> None:
    inner = tmp_path / "album" / "disc"
    inner.mkdir(parents=True)
    picker = FilePicker(current=inner)
    crumbs = picker.view_state().crumbs
    picker.goto_crumb(len(crumbs) - 3)
    assert picker.current == tmp_path
    assert picker.selected_row is not None
    assert picker.selected_row.target == tmp_path / "album"
    picker.goto_crumb(0)
    assert picker.current is None


def test_goto_crumb_ignores_the_current_folder(tmp_path: Path) -> None:
    picker = FilePicker(current=tmp_path)
    picker.goto_crumb(len(picker.view_state().crumbs) - 1)
    picker.goto_crumb(99)
    assert picker.current == tmp_path


def test_drives_listing_enters_a_volume() -> None:
    picker = FilePicker()
    picker.show_drives()
    assert picker.rows
    first = picker.rows[0]
    picker.handle(PickerAction.ENTER)
    assert picker.current == first.target


def test_drive_roots_include_filesystem_root() -> None:
    assert Path("/") in drive_roots()


def test_install_dir_is_not_a_shortcut(data_root: Path) -> None:
    targets = {shortcut.target for shortcut in picker_shortcuts()}
    assert install_dir() not in targets


def test_shortcut_focus_left_right_move_selection(
    data_root: Path, tmp_path: Path
) -> None:
    picker = FilePicker(current=tmp_path)
    picker.handle(PickerAction.TOGGLE_FOCUS)
    assert picker.focus is PickerFocus.SHORTCUTS
    assert picker.selected_shortcut == 0

    picker.handle(PickerAction.ENTER)
    assert picker.selected_shortcut == 1
    picker.handle(PickerAction.PARENT)
    assert picker.selected_shortcut == 0
    picker.handle(PickerAction.PARENT)
    assert picker.selected_shortcut == 0
    assert picker.current == tmp_path


def test_up_from_first_row_focuses_shortcuts_and_down_returns(
    data_root: Path, tmp_path: Path
) -> None:
    for name in ("a", "b", "c"):
        (tmp_path / name).mkdir()
    picker = FilePicker(current=tmp_path)
    picker.handle(PickerAction.MOVE_DOWN)
    picker.handle(PickerAction.MOVE_DOWN)
    picker.handle(PickerAction.MOVE_DOWN)
    assert picker.selected_index == 3

    picker.handle(PickerAction.TOGGLE_FOCUS)
    picker.handle(PickerAction.MOVE_DOWN)
    assert picker.focus is PickerFocus.LIST
    assert picker.selected_index == 0

    picker.handle(PickerAction.PAGE_UP)
    assert picker.focus is PickerFocus.LIST
    assert picker.selected_index == 0

    assert picker.view_state().title == (
        "Open a Cleave project, or select an audio file to create a new project"
    )
    picker.handle(PickerAction.MOVE_UP)
    assert picker.focus is PickerFocus.SHORTCUTS
    assert picker.selected_shortcut == 0
    picker.handle(PickerAction.MOVE_UP)
    assert picker.focus is PickerFocus.SHORTCUTS
    assert picker.selected_shortcut == 0
    picker.handle(PickerAction.PAGE_DOWN)
    assert picker.focus is PickerFocus.SHORTCUTS

    picker.handle(PickerAction.MOVE_DOWN)
    assert picker.focus is PickerFocus.LIST
    assert picker.selected_index == 0
    assert picker.current == tmp_path


def test_shortcut_focus_and_jump(
    data_root: Path, home_dir: Path, tmp_path: Path
) -> None:
    picker = FilePicker(current=tmp_path)
    picker.handle(PickerAction.TOGGLE_FOCUS)
    assert picker.focus is PickerFocus.SHORTCUTS

    home_index = next(
        index
        for index, shortcut in enumerate(picker.shortcuts)
        if shortcut.label == "Home"
    )
    picker.goto_shortcut(home_index)
    assert picker.current == home_dir
    assert picker.focus is PickerFocus.LIST


def test_shortcut_drives_entry(data_root: Path, tmp_path: Path) -> None:
    picker = FilePicker(current=tmp_path)
    drives_index = next(
        index
        for index, shortcut in enumerate(picker.shortcuts)
        if shortcut.drives
    )
    picker.goto_shortcut(drives_index)
    assert picker.current is None
    assert picker.view_state().active_shortcut == drives_index


def test_active_shortcut_clears_when_not_on_a_shortcut(
    data_root: Path, tmp_path: Path
) -> None:
    picker = FilePicker(current=tmp_path)
    assert picker.view_state().active_shortcut is None


def test_select_row_focuses_without_opening(tmp_path: Path) -> None:
    song = _wav(tmp_path, "song.wav")
    picker = FilePicker(current=tmp_path)
    picker.status = "nope"
    picker.focus = PickerFocus.SHORTCUTS
    picker.select_row(1)

    assert picker.focus is PickerFocus.LIST
    assert picker.selected_index == 1
    assert picker.status == ""
    assert picker.current == tmp_path
    assert picker.selected_row is not None
    assert picker.selected_row.target == song

    picker.select_row(99)
    assert picker.selected_index == 1
    assert picker.current == tmp_path


def test_open_row_audio_returns_target(tmp_path: Path) -> None:
    song = _wav(tmp_path, "song.wav")
    picker = FilePicker(current=tmp_path)
    picker.select_row(1)

    target = picker.open_row()

    assert target is not None
    assert target.kind is OpenTargetKind.AUDIO
    assert target.path == song


def test_open_row_directory_navigates(tmp_path: Path) -> None:
    folder = tmp_path / "music"
    folder.mkdir()
    picker = FilePicker(current=tmp_path)
    assert picker.rows[1].kind is PickerRowKind.DIRECTORY
    picker.select_row(1)

    assert picker.open_row() is None
    assert picker.current == folder


def test_open_row_note_does_nothing(tmp_path: Path) -> None:
    for index in range(MAX_ROWS + 1):
        (tmp_path / f"dir{index:04d}").mkdir()
    picker = FilePicker(current=tmp_path)
    note = len(picker.rows) - 1
    assert picker.rows[note].kind is PickerRowKind.NOTE
    picker.select_row(note)

    assert picker.open_row() is None
    assert picker.current == tmp_path
    assert picker.selected_index == note
