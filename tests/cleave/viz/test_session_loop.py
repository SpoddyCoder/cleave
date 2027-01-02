"""Session loop: one window, switch, failure, and quit."""

from __future__ import annotations

import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from cleave.open_target import OpenTarget, OpenTargetKind
from cleave.viz.file_picker import PickerMode
from cleave.viz.session_loop import NEW_PROJECT_TITLE, run_editor_sessions


def _window() -> MagicMock:
    window = MagicMock()
    window.quit_requested = False
    window.video_quit = False
    return window


def _wait_for_progress(
    window: MagicMock, title: str, body: str, fraction: float
) -> None:
    """Block the job until the window draws *body* under *title*."""
    drawn = threading.Event()

    def show_progress(*args: object, **_kwargs: object) -> None:
        if args == (title, body, fraction):
            drawn.set()

    window.show_progress.side_effect = show_progress
    assert drawn.wait(5.0)


def _audio(path: Path | None = None) -> OpenTarget:
    return OpenTarget(path=path or Path("/song.wav"), kind=OpenTargetKind.AUDIO)


def _project(path: Path | None = None) -> OpenTarget:
    return OpenTarget(path=path or Path("/projects/song"), kind=OpenTargetKind.PROJECT)


def test_switch_relaunches_without_closing_between_sessions() -> None:
    window = _window()
    audio = _audio()
    project_dir = Path("/projects/song")
    switched = _project(project_dir)
    launches: list[Path] = []

    def separate(path: Path, **kwargs: object) -> Path:
        assert window.close.call_count == 0
        assert path == audio.path
        assert kwargs["beat_detection_stem"] == "vocals"
        assert threading.current_thread() is not threading.main_thread()
        kwargs["on_progress"]("Separating stems…", 0.5)
        _wait_for_progress(window, NEW_PROJECT_TITLE, "Separating stems…", 0.5)
        return project_dir

    def launch(host: MagicMock, project: Path, *, config: Path | None = None) -> OpenTarget | None:
        assert host is window
        assert window.close.call_count == 0
        assert config == Path("viz.yaml")
        launches.append(project)
        if len(launches) == 1:
            return switched
        return None

    with (
        patch("cleave.separate_job.run_separate_in_child", side_effect=separate) as run_separate,
        patch("cleave.viz.continue_launch", side_effect=launch),
        patch("cleave.viz.file_picker_host.run_file_picker") as picker,
    ):
        run_editor_sessions(
            window,
            audio,
            config=Path("viz.yaml"),
            beat_detection_stem="vocals",
        )

    assert launches == [project_dir, switched.path]
    run_separate.assert_called_once()
    picker.assert_not_called()
    window.ensure_imgui.assert_called()
    window.close.assert_called_once()


def test_separate_failure_returns_to_new_project_picker() -> None:
    window = _window()
    audio = _audio()

    def show_error(host: MagicMock, message: str) -> bool:
        assert host.close.call_count == 0
        assert message == "demucs blew up"
        return True

    with (
        patch("cleave.separate_job.run_separate_in_child", side_effect=RuntimeError("demucs blew up")),
        patch("cleave.viz.continue_launch") as launch,
        patch("cleave.viz.file_picker_host.show_picker_error", side_effect=show_error),
        patch("cleave.viz.file_picker_host.run_file_picker", return_value=None) as picker,
    ):
        run_editor_sessions(window, audio, config=None)

    launch.assert_not_called()
    picker.assert_called_once_with(window, mode=PickerMode.NEW_PROJECT)
    window.close.assert_called_once()


def test_launch_failure_returns_to_open_project_picker() -> None:
    from cleave.viz import LaunchError

    window = _window()
    project = _project()

    def show_error(host: MagicMock, message: str) -> bool:
        assert host.close.call_count == 0
        assert message == "no projectM"
        return True

    with (
        patch("cleave.separate_job.run_separate_in_child") as separate,
        patch("cleave.viz.continue_launch", side_effect=LaunchError("no projectM")),
        patch("cleave.viz.file_picker_host.show_picker_error", side_effect=show_error),
        patch("cleave.viz.file_picker_host.run_file_picker", return_value=None) as picker,
    ):
        run_editor_sessions(window, project, config=None)

    separate.assert_not_called()
    picker.assert_called_once_with(window, mode=PickerMode.OPEN_PROJECT)
    window.close.assert_called_once()


def test_cold_start_audio_failure_returns_to_new_project_picker() -> None:
    window = _window()

    def show_error(host: MagicMock, _message: str) -> bool:
        assert host.close.call_count == 0
        return True

    with (
        patch(
            "cleave.viz.file_picker_host.run_file_picker",
            side_effect=[_audio(), None],
        ) as picker,
        patch("cleave.separate_job.run_separate_in_child", side_effect=RuntimeError("nope")),
        patch("cleave.viz.file_picker_host.show_picker_error", side_effect=show_error),
        patch("cleave.viz.continue_launch") as launch,
    ):
        run_editor_sessions(window, None, config=None)

    launch.assert_not_called()
    assert picker.call_args_list[0].kwargs["mode"] is PickerMode.COLD_START
    assert picker.call_args_list[1].kwargs["mode"] is PickerMode.NEW_PROJECT
    window.close.assert_called_once()


def test_quit_closes_the_window_once() -> None:
    window = _window()
    project = _project()

    with (
        patch("cleave.viz.continue_launch", return_value=None) as launch,
        patch("cleave.viz.file_picker_host.run_file_picker") as picker,
        patch("cleave.separate_job.run_separate_in_child") as separate,
    ):
        run_editor_sessions(window, project, config=None)

    launch.assert_called_once_with(window, project.path, config=None)
    picker.assert_not_called()
    separate.assert_not_called()
    window.close.assert_called_once()


def test_cold_start_cancel_closes_once_and_does_not_launch() -> None:
    window = _window()

    with (
        patch("cleave.viz.file_picker_host.run_file_picker", return_value=None) as picker,
        patch("cleave.viz.continue_launch") as launch,
        patch("cleave.separate_job.run_separate_in_child") as separate,
    ):
        run_editor_sessions(window, None, config=None)

    picker.assert_called_once_with(window, mode=PickerMode.COLD_START)
    launch.assert_not_called()
    separate.assert_not_called()
    window.close.assert_called_once()


def test_video_quit_during_launch_reraises_without_closing() -> None:
    window = _window()

    def launch(*_args: object, **_kwargs: object) -> None:
        window.video_quit = True
        raise RuntimeError("display dead")

    with (
        patch("cleave.viz.continue_launch", side_effect=launch),
        patch("cleave.viz.file_picker_host.show_picker_error") as show_error,
        pytest.raises(RuntimeError, match="display dead"),
    ):
        run_editor_sessions(window, _project(), config=None)

    show_error.assert_not_called()
    window.close.assert_not_called()


def test_new_project_asks_stem_count_and_splits_with_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = _window()
    monkeypatch.setattr(
        "cleave.viz.loading_modal.choose_split", lambda _w, _default: 6
    )

    with (
        patch("cleave.separate_job.run_separate_in_child", return_value=Path("/projects/song")) as run_separate,
        patch("cleave.viz.continue_launch", return_value=None),
    ):
        run_editor_sessions(window, _audio(), config=None)

    assert run_separate.call_args.kwargs["stem_count"] == 6
    assert run_separate.call_args.kwargs["force"] is False


def test_stem_count_cancel_returns_to_new_project_picker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = _window()
    monkeypatch.setattr("cleave.viz.loading_modal.choose_split", lambda _w, _default: None)

    with (
        patch("cleave.separate_job.run_separate_in_child") as run_separate,
        patch("cleave.viz.file_picker_host.run_file_picker", return_value=None) as picker,
    ):
        run_editor_sessions(window, _audio(), config=None)

    run_separate.assert_not_called()
    picker.assert_called_once_with(window, mode=PickerMode.NEW_PROJECT)


def test_audio_with_stem_count_skips_the_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = _window()

    def no_prompt(_window: object, _default: object) -> None:
        raise AssertionError("prompted")

    monkeypatch.setattr("cleave.viz.loading_modal.choose_split", no_prompt)
    target = OpenTarget(Path("/song.wav"), OpenTargetKind.AUDIO, stem_count=4)
    with (
        patch("cleave.separate_job.run_separate_in_child", return_value=Path("/projects/song")) as run_separate,
        patch("cleave.viz.continue_launch", return_value=None),
    ):
        run_editor_sessions(window, target, config=None)

    assert run_separate.call_args.kwargs["stem_count"] == 4


def test_reseparate_splits_with_force_then_reopens_the_project() -> None:
    from cleave.viz.session_loop import RESEPARATE_PROGRESS_TITLE

    window = _window()
    project_dir = Path("/projects/song")
    target = OpenTarget(project_dir, OpenTargetKind.RESEPARATE, stem_count=6)

    def separate(path: Path, **kwargs: object) -> Path:
        assert path == project_dir
        assert kwargs["force"] is True
        assert kwargs["stem_count"] == 6
        kwargs["on_progress"]("Separating stems…", 0.25)
        _wait_for_progress(
            window, RESEPARATE_PROGRESS_TITLE, "Separating stems…", 0.25
        )
        return project_dir

    with (
        patch("cleave.separate_job.run_separate_in_child", side_effect=separate),
        patch("cleave.viz.continue_launch", return_value=None) as launch,
    ):
        run_editor_sessions(window, target, config=None)

    launch.assert_called_once_with(window, project_dir, config=None)


def test_reseparate_failure_reopens_the_project() -> None:
    window = _window()
    project = Path("/projects/song")
    target = OpenTarget(
        project, OpenTargetKind.RESEPARATE, stem_count=4, stem_pick=("layer_1", "vocals")
    )

    with (
        patch("cleave.separate_job.run_separate_in_child", side_effect=RuntimeError("boom")),
        patch("cleave.viz.file_picker_host.show_picker_error", return_value=True) as error,
        patch("cleave.viz.continue_launch", return_value=None) as launch,
    ):
        run_editor_sessions(window, target, config=None)

    error.assert_called_once_with(window, "boom")
    launch.assert_called_once_with(window, project, config=None)


def test_a_picked_stem_drives_its_visualizer_when_the_project_reopens(
    tmp_path: Path,
) -> None:
    import yaml

    from cleave.config import VIZ_CONFIG_FILENAME

    config = tmp_path / VIZ_CONFIG_FILENAME
    config.write_text(
        yaml.safe_dump(
            {"layers": [{"id": "layer_1", "stem": "full_mix", "effects": {"pulse": {}}}]}
        )
    )
    target = OpenTarget(
        tmp_path, OpenTargetKind.RESEPARATE, stem_count=4, stem_pick=("layer_1", "vocals")
    )

    with (
        patch("cleave.separate_job.run_separate_in_child", return_value=tmp_path),
        patch("cleave.viz.continue_launch", return_value=None) as launch,
    ):
        window = _window()
        run_editor_sessions(window, target, config=None)

    launch.assert_called_once_with(window, tmp_path, config=None, open_layer="layer_1")
    assert yaml.safe_load(config.read_text())["layers"] == [
        {"id": "layer_1", "stem": "vocals"}
    ]


def test_project_archive_restores_then_opens_the_project() -> None:
    from cleave.viz.session_loop import RESTORE_PROGRESS_TITLE

    window = _window()
    archive = Path("/backups/song.cleave-tar.gz")
    restored = Path("/projects/song-2")
    target = OpenTarget(archive, OpenTargetKind.PROJECT_ARCHIVE, restore_slug="song-2")

    def restore(path: Path, **kwargs: object) -> Path:
        assert path == archive
        assert kwargs["as_slug"] == "song-2"
        assert kwargs["force"] is True
        kwargs["on_progress"]("Unpacking project files…", 0.5)
        _wait_for_progress(
            window, RESTORE_PROGRESS_TITLE, "Unpacking project files…", 0.5
        )
        return restored

    with (
        patch("cleave.archive.restore_project", side_effect=restore),
        patch("cleave.viz.continue_launch", return_value=None) as launch,
    ):
        run_editor_sessions(window, target, config=None)

    launch.assert_called_once_with(window, restored, config=None)


def test_project_archive_failure_returns_to_open_project_picker() -> None:
    import tarfile

    window = _window()
    target = OpenTarget(
        Path("/backups/song.cleave-tar.gz"), OpenTargetKind.PROJECT_ARCHIVE
    )

    with (
        patch("cleave.archive.restore_project", side_effect=tarfile.ReadError("bad")),
        patch("cleave.viz.file_picker_host.show_picker_error", return_value=True) as error,
        patch("cleave.viz.file_picker_host.run_file_picker", return_value=None) as picker,
    ):
        run_editor_sessions(window, target, config=None)

    assert "could not restore song.cleave-tar.gz" in error.call_args.args[1]
    picker.assert_called_once_with(window, mode=PickerMode.OPEN_PROJECT)
