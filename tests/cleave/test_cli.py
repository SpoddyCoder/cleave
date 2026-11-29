"""Tests for the Cleave CLI."""

from __future__ import annotations

import argparse
import importlib
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import ANY, MagicMock, patch

import pytest

from cleave.build_version import display_version
from cleave.cli import (
    COMMANDS,
    _exit_error,
    _fatal_message_box,
    _format_elapsed,
    build_parser,
    cmd_backup,
    cmd_play,
    cmd_render,
    cmd_restore,
    cmd_separate,
    main,
    normalise_argv,
    owns_console,
)
from cleave.viz.render import RenderResult
from cleave.stems import FOUR_STEM_NAMES, stems_dir
from cleave.project import write_manifest


def _write_stub_stems(project: Path) -> None:
    base = stems_dir(project)
    base.mkdir(parents=True, exist_ok=True)
    for name in FOUR_STEM_NAMES:
        (base / f"{name}.wav").write_bytes(b"wav")


def _mock_loading_window() -> MagicMock:
    window = MagicMock()
    window.quit_requested = False
    return window


@pytest.fixture(autouse=True)
def _separate_in_process(monkeypatch: pytest.MonkeyPatch) -> None:
    """The editor splits in a child process; these tests split in this one."""

    def in_process(target: Path, **kwargs: object) -> Path:
        from cleave import separate

        return separate.run_separate(target, **kwargs)

    monkeypatch.setattr("cleave.separate_job.run_separate_in_child", in_process)


@pytest.fixture(autouse=True)
def _skip_welcome(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "cleave.first_run.welcome_needed", lambda _needed, _state, **_kw: False
    )


@pytest.fixture(autouse=True)
def _skip_splash(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("cleave.viz.loading.show_splash", lambda _window: None)


def test_format_elapsed() -> None:
    assert _format_elapsed(0.4) == "0 mins 0 secs"
    assert _format_elapsed(65.4) == "1 mins 5 secs"
    assert _format_elapsed(3723.6) == "62 mins 4 secs"


def test_cli_beat_detection_stem_choices_match_stems() -> None:
    from cleave import cli
    from cleave.stems import BEAT_DETECTION_STEM_CHOICES

    assert cli.BEAT_DETECTION_STEM_CHOICES == BEAT_DETECTION_STEM_CHOICES


def test_cli_import_and_build_parser_stay_light() -> None:
    """Fresh process: import cli + build_parser must not load pygame/torch/librosa."""
    repo_root = Path(__file__).resolve().parents[2]
    script = """
import sys
from cleave.cli import build_parser

build_parser()
heavy = [name for name in ("pygame", "torch", "librosa") if name in sys.modules]
if heavy:
    raise SystemExit(f"unexpected heavy imports: {heavy}")
"""
    env = {**os.environ, "PYTHONPATH": str(repo_root)}
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        env=env,
        cwd=str(repo_root),
    )
    assert result.returncode == 0, result.stderr


def test_import_separate_does_not_import_torch() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    script = """
import sys
import cleave.separate

if "torch" in sys.modules:
    raise SystemExit("unexpected torch import")
if "cleave.analyse" in sys.modules:
    raise SystemExit("unexpected analyse import")
"""
    env = {**os.environ, "PYTHONPATH": str(repo_root)}
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        env=env,
        cwd=str(repo_root),
    )
    assert result.returncode == 0, result.stderr


def test_cli_version_prints_and_exits_zero(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"cleave {display_version()}"


def test_no_args_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "usage: cleave" in out
    assert "play" in out
    assert "separate" in out


def test_bare_unknown_arg_still_errors(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["definitely-not-a-project-or-file"])
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "invalid choice" in err or "the following arguments are required" in err


def test_normalise_argv_empty_and_known_commands() -> None:
    parser = build_parser()
    choices = next(
        action.choices
        for action in parser._actions
        if getattr(action, "choices", None) and action.dest == "command"
    )
    assert set(COMMANDS) == set(choices)
    assert normalise_argv([]) == []
    assert normalise_argv(["--version"]) == ["--version"]
    assert normalise_argv(["play", "song"]) == ["play", "song"]
    assert normalise_argv(["separate", "song"]) == ["separate", "song"]
    assert normalise_argv(["render", "song"]) == ["render", "song"]
    assert normalise_argv(["nope"]) == ["nope"]
    assert normalise_argv(["foo", "bar"]) == ["foo", "bar"]


def test_normalise_argv_prepends_play_for_file(tmp_path: Path) -> None:
    audio = tmp_path / "song.flac"
    audio.write_bytes(b"audio")
    assert normalise_argv([str(audio)]) == ["play", str(audio)]


def test_normalise_argv_prepends_play_for_directory(tmp_path: Path) -> None:
    folder = tmp_path / "project"
    folder.mkdir()
    assert normalise_argv([str(folder)]) == ["play", str(folder)]


def test_normalise_argv_prepends_play_for_slug(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    (tmp_path / "projects" / "song").mkdir(parents=True)
    assert normalise_argv(["song"]) == ["play", "song"]


def test_owns_console_false_off_windows() -> None:
    if sys.platform == "win32":
        pytest.skip("Linux/macOS gate only")
    assert owns_console() is False


def test_error_does_not_pause_when_not_frozen() -> None:
    with patch("builtins.input") as pause_input:
        with pytest.raises(SystemExit):
            main(["definitely-not-a-project-or-file"])
    pause_input.assert_not_called()


def test_error_pauses_when_frozen_and_owns_console(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("cleave.cli.is_frozen", lambda: True)
    monkeypatch.setattr("cleave.cli.owns_console", lambda: True)
    with patch("builtins.input") as pause_input:
        with pytest.raises(SystemExit) as exc:
            main(["definitely-not-a-project-or-file"])
        assert exc.value.code != 0
    pause_input.assert_called_once_with("Press Enter to close…")


def test_error_does_not_pause_when_frozen_in_terminal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("cleave.cli.is_frozen", lambda: True)
    monkeypatch.setattr("cleave.cli.owns_console", lambda: False)
    with patch("builtins.input") as pause_input:
        with pytest.raises(SystemExit):
            main(["definitely-not-a-project-or-file"])
    pause_input.assert_not_called()


def test_error_does_not_pause_when_frozen_without_console(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("cleave.cli.is_frozen", lambda: True)
    monkeypatch.setattr("cleave.cli.owns_console", lambda: False)
    monkeypatch.setattr("cleave.cli.attach_parent_console", lambda: False)
    with patch("builtins.input") as pause_input:
        with patch("cleave.cli._fatal_message_box") as box:
            with pytest.raises(SystemExit) as exc:
                main(["definitely-not-a-project-or-file"])
            assert exc.value.code == 1
    pause_input.assert_not_called()
    box.assert_called_once()


def test_exit_error_calls_fatal_message_box() -> None:
    with patch("cleave.cli._fatal_message_box") as box:
        with pytest.raises(SystemExit) as exc:
            _exit_error("boom")
    assert exc.value.code == 1
    box.assert_called_once_with("boom")


def test_fatal_message_box_when_frozen_without_console(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr("cleave.cli.is_frozen", lambda: True)
    monkeypatch.setattr("cleave.cli._parent_console_attached", False)
    windll = MagicMock()
    with patch("ctypes.windll", windll, create=True):
        _fatal_message_box("boom")
    windll.user32.MessageBoxW.assert_called_once_with(0, "boom", "Cleave", 0x10)


def test_fatal_message_box_skipped_when_console_attached(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr("cleave.cli.is_frozen", lambda: True)
    monkeypatch.setattr("cleave.cli._parent_console_attached", True)
    windll = MagicMock()
    with patch("ctypes.windll", windll, create=True):
        _fatal_message_box("boom")
    windll.user32.MessageBoxW.assert_not_called()


def test_fatal_message_box_skipped_when_not_frozen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr("cleave.cli.is_frozen", lambda: False)
    monkeypatch.setattr("cleave.cli._parent_console_attached", False)
    windll = MagicMock()
    with patch("ctypes.windll", windll, create=True):
        _fatal_message_box("boom")
    windll.user32.MessageBoxW.assert_not_called()


def test_version_does_not_pause_when_frozen(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("cleave.cli.is_frozen", lambda: True)
    monkeypatch.setattr("cleave.cli.owns_console", lambda: True)
    with patch("builtins.input") as pause_input:
        with pytest.raises(SystemExit) as exc:
            main(["--version"])
        assert exc.value.code == 0
    pause_input.assert_not_called()
    assert capsys.readouterr().out.strip() == f"cleave {display_version()}"


def test_frozen_no_args_opens_the_picker_without_pausing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("cleave.cli.is_frozen", lambda: True)
    monkeypatch.setattr("cleave.cli.owns_console", lambda: True)
    with (
        patch("cleave.cli.cmd_play") as play,
        patch("builtins.input") as pause_input,
    ):
        main([])
    play.assert_called_once()
    pause_input.assert_not_called()
    assert "usage: cleave" not in capsys.readouterr().out


def test_handled_error_pauses_when_frozen_and_owns_console(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    monkeypatch.setattr("cleave.cli.is_frozen", lambda: True)
    monkeypatch.setattr("cleave.cli.owns_console", lambda: True)
    window = _mock_loading_window()
    with (
        patch("cleave.viz.open_loading_window", return_value=window),
        patch("cleave.viz.continue_launch"),
        patch("cleave.viz.file_picker_host.show_picker_error") as show_picker_error,
        patch("builtins.input") as pause_input,
    ):
        with pytest.raises(SystemExit) as exc:
            main(["play", "missing-project"])
        assert exc.value.code == 1
    pause_input.assert_called_once_with("Press Enter to close…")
    show_picker_error.assert_called_once()


def test_separate_parser_uses_target_arg() -> None:
    parser = build_parser()
    args = parser.parse_args(["separate", "my-track.flac"])
    assert args.target == "my-track.flac"
    assert not args.high_quality
    assert not args.force
    assert args.beat_detection_stem is None


def test_separate_parser_accepts_beat_detection_stem() -> None:
    parser = build_parser()
    args = parser.parse_args(
        ["separate", "my-track.flac", "-bds", "drums"]
    )
    assert args.beat_detection_stem == "drums"
    long_args = parser.parse_args(
        ["separate", "song", "--beat-detection-stem", "full-mix"]
    )
    assert long_args.beat_detection_stem == "full-mix"
    play_args = parser.parse_args(["play", "song", "-bds", "bass"])
    assert play_args.beat_detection_stem == "bass"


def test_cmd_separate_noop_when_complete(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "song"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / "song.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="song",
        mix_filename="song.flac",
        original_path=tmp_path / "song.flac",
        demucs_model="htdemucs",
    )
    (project / "signals.json").write_text('{"version": 4}')
    (project / "cleave-viz.yaml").write_text("layers: {}\n")

    with patch("cleave.separate.run_separate") as run_separate:
        cmd_separate(build_parser().parse_args(["separate", "song"]))

    run_separate.assert_not_called()
    out = capsys.readouterr().out
    assert "has stems and signals" in out
    assert "--force" in out


def test_cmd_separate_does_not_noop_when_beat_stem_differs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "song"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / "song.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="song",
        mix_filename="song.flac",
        original_path=tmp_path / "song.flac",
        demucs_model="htdemucs",
    )
    (project / "signals.json").write_text(
        '{"version": 4, "beat_detection_stem": "full_mix"}'
    )

    with patch("cleave.separate.run_separate", return_value=project.resolve()) as run_separate:
        cmd_separate(
            build_parser().parse_args(["separate", "song", "-bds", "drums"])
        )

    run_separate.assert_called_once_with(
        Path("song"),
        high_quality=False,
        force=False,
        stem_count=None,
        beat_detection_stem="drums",
    )


def test_cmd_separate_analyse_only_message(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / "my-track.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "my-track.flac",
        demucs_model="htdemucs",
    )
    signals_path = project / "signals.json"

    with patch("cleave.separate.run_separate", return_value=project.resolve()):
        cmd_separate(build_parser().parse_args(["separate", "my-track"]))

    out = capsys.readouterr().out
    assert f"Wrote signals to {signals_path}" in out
    assert "my-track.flac audio separated and analysed, in" in out
    assert "high-quality mode" not in out


def test_cmd_separate_force_message(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "song"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / "song.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="song",
        mix_filename="song.flac",
        original_path=tmp_path / "song.flac",
        demucs_model="htdemucs",
    )
    (project / "signals.json").write_text("{}")

    with patch("cleave.separate.run_separate", return_value=project.resolve()):
        cmd_separate(build_parser().parse_args(["separate", "song", "--force"]))

    out = capsys.readouterr().out
    assert "Re-separated and analysed" in out
    assert "song.flac audio separated and analysed, in" in out


def test_play_parser_uses_target_arg() -> None:
    parser = build_parser()
    args = parser.parse_args(["play", "my-track.flac"])
    assert args.target == "my-track.flac"
    assert not args.high_quality
    assert args.config is None


def test_render_parser_uses_project_dir_and_options() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "render",
            "my-project",
            "-c",
            "cfg.yaml",
            "-o",
            "out.mp4",
        ]
    )
    assert args.project_dir == "my-project"
    assert args.config == Path("cfg.yaml")
    assert args.output == Path("out.mp4")
    assert not args.viz_quality


def test_render_parser_accepts_viz_quality_short_flag() -> None:
    parser = build_parser()
    args = parser.parse_args(["render", "my-project", "-vq"])
    assert args.viz_quality is True


def _complete_project(tmp_path: Path, slug: str = "my-track") -> Path:
    project = tmp_path / "projects" / slug
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / f"{slug}.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug=slug,
        mix_filename=f"{slug}.flac",
        original_path=tmp_path / f"{slug}.flac",
        demucs_model="htdemucs",
    )
    (project / "signals.json").write_text('{"version": 4}')
    return project


def test_cmd_play_opens_window_before_separate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    audio = tmp_path / "song.flac"
    audio.write_bytes(b"audio")
    window = _mock_loading_window()
    order: list[str] = []

    def open_win() -> MagicMock:
        order.append("window")
        return window

    def separate(*_args: object, **_kwargs: object) -> Path:
        order.append("separate")
        return project.resolve()

    def cont(*_args: object, **_kwargs: object) -> None:
        order.append("continue")

    with (
        patch("cleave.viz.open_loading_window", side_effect=open_win),
        patch("cleave.separate.run_separate", side_effect=separate) as run_separate,
        patch("cleave.viz.continue_launch", side_effect=cont) as continue_launch,
    ):
        cmd_play(build_parser().parse_args(["play", str(audio)]))

    assert order == ["window", "separate", "continue"]
    continue_launch.assert_called_once_with(window, project.resolve(), config=None)
    on_progress = run_separate.call_args.kwargs["on_progress"]
    on_progress("Separating stems…", 0.5)
    assert on_progress.latest() == ("Separating stems…", 0.5)


def test_cmd_play_continues_into_existing_project(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    window = _mock_loading_window()

    with (
        patch("cleave.viz.open_loading_window", return_value=window),
        patch("cleave.viz.continue_launch") as continue_launch,
    ):
        cmd_play(build_parser().parse_args(["play", "my-track"]))

    continue_launch.assert_called_once_with(
        window,
        project.resolve(),
        config=None,
    )


def test_bare_path_runs_play(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    window = _mock_loading_window()

    with (
        patch("cleave.viz.open_loading_window", return_value=window),
        patch("cleave.viz.continue_launch") as continue_launch,
    ):
        main(["my-track"])

    continue_launch.assert_called_once_with(
        window,
        project.resolve(),
        config=None,
    )


def test_bare_file_runs_play(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "song.flac"
    audio.write_bytes(b"audio")
    project = tmp_path / "projects" / "song"
    window = _mock_loading_window()

    with (
        patch("cleave.separate.run_separate", return_value=project.resolve()) as run_separate,
        patch("cleave.viz.open_loading_window", return_value=window),
        patch("cleave.viz.continue_launch") as continue_launch,
    ):
        main([str(audio)])

    run_separate.assert_called_once_with(
        Path(str(audio)),
        high_quality=False,
        force=False,
        stem_count=4,
        beat_detection_stem=None,
        on_progress=ANY,
    )
    continue_launch.assert_called_once_with(window, project.resolve(), config=None)


def test_cmd_play_existing_project_does_not_import_torch(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    _complete_project(tmp_path)
    script = """
import os
import sys
from unittest.mock import MagicMock, patch
from cleave.cli import build_parser, cmd_play

window = MagicMock()
window.quit_requested = False
with (
    patch("cleave.viz.open_loading_window", return_value=window),
    patch("cleave.viz.continue_launch"),
    patch("cleave.first_run.welcome_needed", return_value=False),
    patch("cleave.viz.loading.show_splash"),
):
    cmd_play(build_parser().parse_args(["play", "my-track"]))
if "torch" in sys.modules:
    raise SystemExit("unexpected torch import")
"""
    env = {**os.environ, "PYTHONPATH": str(repo_root), "CLEAVE_DATA": str(tmp_path)}
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        env=env,
        cwd=str(repo_root),
    )
    assert result.returncode == 0, result.stderr


def test_cmd_play_missing_torch_on_raw_audio(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    monkeypatch.setattr("cleave.separate.stem_split_available", lambda: False)
    monkeypatch.setattr("cleave.separate.is_frozen", lambda: True)
    audio = tmp_path / "song.flac"
    audio.write_bytes(b"audio")
    window = _mock_loading_window()

    with (
        patch("cleave.viz.open_loading_window", return_value=window),
        patch("cleave.viz.continue_launch") as continue_launch,
        patch(
            "cleave.viz.file_picker_host.show_picker_error", return_value=False
        ) as show_error,
    ):
        cmd_play(build_parser().parse_args(["play", str(audio)]))
    assert "not in this Windows build" in show_error.call_args.args[1]
    continue_launch.assert_not_called()
    window.close.assert_called_once()


def test_cmd_separate_high_quality_completion_message(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "song"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / "song.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="song",
        mix_filename="song.flac",
        original_path=tmp_path / "song.flac",
        demucs_model="htdemucs",
    )

    with patch("cleave.separate.run_separate", return_value=project.resolve()):
        cmd_separate(build_parser().parse_args(["separate", "song", "-hq"]))

    out = capsys.readouterr().out
    assert "song.flac audio separated and analysed, in high-quality mode, in" in out


def test_cmd_render_high_quality_completion_message(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    render_result = RenderResult(
        output_path=(project / "renders" / "out.mp4").resolve(),
        output_width=2560,
        output_height=1440,
        mix_filename="my-track.flac",
    )

    with patch.object(
        importlib.import_module("cleave.viz.render"),
        "render",
        return_value=render_result,
    ):
        cmd_render(build_parser().parse_args(["render", "my-track", "--hq"]))

    out = capsys.readouterr().out
    assert (
        "my-track.flac final render at 2560x1440 completed, "
        "in high-quality mode, in"
    ) in out


def test_cmd_render_calls_render(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    output = tmp_path / "video.mp4"

    render_result = RenderResult(
        output_path=output.resolve(),
        output_width=1280,
        output_height=720,
        mix_filename="my-track.flac",
    )
    with patch.object(
        importlib.import_module("cleave.viz.render"),
        "render",
        return_value=render_result,
    ) as render:
        cmd_render(
            build_parser().parse_args(
                [
                    "render",
                    "my-track",
                    "-c",
                    "cfg.yaml",
                    "-o",
                    "video.mp4",
                ]
            )
        )

    render.assert_called_once_with(
        project.resolve(),
        config=Path("cfg.yaml"),
        output=Path("video.mp4"),
        high_quality=False,
        viz_quality=False,
        start_sec=None,
        end_sec=None,
        width=None,
        height=None,
        fps=None,
        on_progress=ANY,
    )
    out = capsys.readouterr().out
    assert f"Rendered to {output.resolve()}" in out
    assert (
        "my-track.flac final render at 1280x720 completed, in" in out
    )
    assert "high-quality mode" not in out


def test_cmd_render_passes_high_quality_flag(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    _complete_project(tmp_path)

    render_result = RenderResult(
        output_path=(tmp_path / "out.mp4").resolve(),
        output_width=2560,
        output_height=1440,
        mix_filename="my-track.flac",
    )
    with patch.object(
        importlib.import_module("cleave.viz.render"),
        "render",
        return_value=render_result,
    ) as render:
        cmd_render(
            build_parser().parse_args(["render", "my-track", "--hq"]),
        )

    render.assert_called_once()
    assert render.call_args.kwargs["high_quality"] is True


def test_cmd_render_passes_start_and_end(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    _complete_project(tmp_path)

    render_result = RenderResult(
        output_path=(tmp_path / "out.mp4").resolve(),
        output_width=1280,
        output_height=720,
        mix_filename="my-track.flac",
    )
    with patch.object(
        importlib.import_module("cleave.viz.render"),
        "render",
        return_value=render_result,
    ) as render:
        cmd_render(
            build_parser().parse_args(
                ["render", "my-track", "--start", "10", "--end", "20"]
            ),
        )

    render.assert_called_once_with(
        (tmp_path / "projects" / "my-track").resolve(),
        config=None,
        output=None,
        high_quality=False,
        viz_quality=False,
        start_sec=10,
        end_sec=20,
        width=None,
        height=None,
        fps=None,
        on_progress=ANY,
    )


def test_cmd_render_passes_viz_quality_flag(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    _complete_project(tmp_path)

    render_result = RenderResult(
        output_path=(tmp_path / "out.mp4").resolve(),
        output_width=1280,
        output_height=720,
        mix_filename="my-track.flac",
    )
    with patch.object(
        importlib.import_module("cleave.viz.render"),
        "render",
        return_value=render_result,
    ) as render:
        cmd_render(
            build_parser().parse_args(["render", "my-track", "--viz-quality"]),
        )

    assert render.call_args.kwargs["viz_quality"] is True


def test_cmd_render_viz_quality_completion_message(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    render_result = RenderResult(
        output_path=(project / "renders" / "out.mp4").resolve(),
        output_width=1280,
        output_height=720,
        mix_filename="my-track.flac",
    )

    with patch.object(
        importlib.import_module("cleave.viz.render"),
        "render",
        return_value=render_result,
    ):
        cmd_render(build_parser().parse_args(["render", "my-track", "-vq"]))

    out = capsys.readouterr().out
    assert (
        "my-track.flac final render at 1280x720 completed, "
        "in viz-quality mode, in"
    ) in out


def test_cmd_render_segment_completion_message(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from cleave.viz.render import RenderSegment

    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    render_result = RenderResult(
        output_path=(project / "renders" / "out.mp4").resolve(),
        output_width=1280,
        output_height=720,
        mix_filename="my-track.flac",
        segment=RenderSegment(
            start_sec=10,
            end_label_sec=20,
            end_explicit=True,
            start_frame=300,
            end_frame_exclusive=600,
            frame_count=300,
        ),
    )

    with patch.object(
        importlib.import_module("cleave.viz.render"),
        "render",
        return_value=render_result,
    ):
        cmd_render(
            build_parser().parse_args(["render", "my-track", "--start", "10", "--end", "20"])
        )

    out = capsys.readouterr().out
    assert "my-track.flac segment render 10-20s at 1280x720 completed, in" in out


def test_cmd_render_errors_when_project_incomplete(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / "my-track.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "my-track.flac",
        demucs_model="htdemucs",
    )

    with pytest.raises(SystemExit) as exc_info:
        cmd_render(build_parser().parse_args(["render", "my-track"]))

    assert exc_info.value.code == 1
    assert "signals.json" in capsys.readouterr().err


def test_cmd_play_existing_project_skips_separate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / "my-track.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "my-track.flac",
        demucs_model="htdemucs",
    )
    window = _mock_loading_window()

    with (
        patch("cleave.separate.run_separate") as run_separate,
        patch("cleave.viz.open_loading_window", return_value=window) as open_win,
        patch("cleave.viz.continue_launch") as continue_launch,
    ):
        cmd_play(build_parser().parse_args(["play", "my-track"]))

    open_win.assert_called_once_with()
    run_separate.assert_not_called()
    continue_launch.assert_called_once_with(window, project.resolve(), config=None)


def test_cmd_play_forwards_high_quality_to_run_separate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    audio = tmp_path / "song.flac"
    audio.write_bytes(b"audio")
    window = _mock_loading_window()

    with (
        patch("cleave.separate.run_separate", return_value=project.resolve()) as run_separate,
        patch("cleave.viz.open_loading_window", return_value=window),
        patch("cleave.viz.continue_launch"),
    ):
        cmd_play(build_parser().parse_args(["play", str(audio), "--high-quality"]))

    run_separate.assert_called_once_with(
        audio,
        high_quality=True,
        force=False,
        stem_count=4,
        beat_detection_stem=None,
        on_progress=ANY,
    )


def test_cmd_play_forwards_beat_detection_stem(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    audio = tmp_path / "song.flac"
    audio.write_bytes(b"audio")
    window = _mock_loading_window()

    with (
        patch("cleave.separate.run_separate", return_value=project.resolve()) as run_separate,
        patch("cleave.viz.open_loading_window", return_value=window),
        patch("cleave.viz.continue_launch"),
    ):
        cmd_play(
            build_parser().parse_args(["play", str(audio), "-bds", "vocals"])
        )

    run_separate.assert_called_once_with(
        audio,
        high_quality=False,
        force=False,
        stem_count=4,
        beat_detection_stem="vocals",
        on_progress=ANY,
    )


def test_cmd_play_quit_during_separate_skips_continue(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    audio = tmp_path / "song.flac"
    audio.write_bytes(b"audio")
    window = _mock_loading_window()

    def separate(*_args: object, **_kwargs: object) -> Path:
        window.quit_requested = True
        return project.resolve()

    with (
        patch("cleave.viz.open_loading_window", return_value=window),
        patch("cleave.separate.run_separate", side_effect=separate),
        patch("cleave.viz.continue_launch") as continue_launch,
    ):
        cmd_play(build_parser().parse_args(["play", str(audio)]))

    continue_launch.assert_not_called()
    window.close.assert_called_once()


def test_launch_opens_window_then_continues(tmp_path: Path) -> None:
    from cleave import viz

    window = _mock_loading_window()
    project = tmp_path / "proj"
    with (
        patch.object(viz, "open_loading_window", return_value=window) as open_win,
        patch.object(viz, "continue_launch") as continue_launch,
    ):
        viz.launch(project, config=None)

    open_win.assert_called_once_with()
    continue_launch.assert_called_once_with(window, project, config=None)


def test_backup_parser_uses_project_dir_destination_and_options() -> None:
    parser = build_parser()
    args = parser.parse_args(
        ["backup", "my-project", "/tmp/backups", "--force"]
    )
    assert args.project_dir == "my-project"
    assert args.destination == "/tmp/backups"
    assert args.force


def test_restore_parser_uses_archive_and_options() -> None:
    parser = build_parser()
    args = parser.parse_args(
        ["restore", "song.cleave-tar.gz", "--as", "song-copy", "--force"]
    )
    assert args.archive == "song.cleave-tar.gz"
    assert args.as_slug == "song-copy"
    assert args.force


def test_cmd_backup_calls_backup_project(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    archive = tmp_path / "song.cleave-tar.gz"

    with patch("cleave.archive.backup_project", return_value=archive.resolve()) as backup:
        cmd_backup(
            build_parser().parse_args(["backup", "my-track", str(tmp_path / "backups")])
        )

    backup.assert_called_once_with(
        project.resolve(),
        Path(tmp_path / "backups"),
        force=False,
    )
    out = capsys.readouterr().out
    assert f"Backed up to {archive.resolve()}" in out


def test_cmd_backup_passes_force_flag(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    archive = tmp_path / "song.cleave-tar.gz"

    with patch("cleave.archive.backup_project", return_value=archive) as backup:
        cmd_backup(
            build_parser().parse_args(
                ["backup", "my-track", str(tmp_path / "backups"), "--force"]
            )
        )

    backup.assert_called_once_with(
        project.resolve(),
        Path(tmp_path / "backups"),
        force=True,
    )


def test_cmd_restore_calls_restore_project(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    archive = tmp_path / "song.cleave-tar.gz"
    restored = tmp_path / "projects" / "song"

    with patch("cleave.archive.restore_project", return_value=restored.resolve()) as restore:
        cmd_restore(
            build_parser().parse_args(
                ["restore", str(archive), "--as", "song-copy", "--force"]
            )
        )

    restore.assert_called_once_with(
        Path(archive),
        as_slug="song-copy",
        force=True,
    )
    out = capsys.readouterr().out
    assert f"Restored to {restored.resolve()}" in out


def test_shortcut_flags() -> None:
    parser = build_parser()
    assert parser.parse_args(["separate", "song", "-hq", "-f"]).high_quality
    assert parser.parse_args(["separate", "song", "-hq", "-f"]).force
    assert parser.parse_args(["play", "song", "-hq"]).high_quality
    assert parser.parse_args(["play", "song", "-c", "cfg.yaml"]).config == Path(
        "cfg.yaml"
    )
    assert (
        parser.parse_args(["separate", "song", "-bds", "other"]).beat_detection_stem
        == "other"
    )
    render_args = parser.parse_args(
        ["render", "song", "-c", "cfg.yaml", "-o", "out.mp4", "--start", "5"]
    )
    assert render_args.config == Path("cfg.yaml")
    assert render_args.output == Path("out.mp4")
    assert render_args.start == 5
    assert render_args.end is None


def test_module_help_lists_subcommands() -> None:
    # argparse wraps help to the terminal width; pin it so output is stable.
    env = {**os.environ, "COLUMNS": "200"}
    root = subprocess.run(
        [sys.executable, "-m", "cleave", "--help"],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    out = root.stdout
    assert "separate" in out
    assert "analyse" not in out
    assert "play" in out
    assert "render" in out
    assert "backup" in out
    assert "restore" in out
    assert out.startswith("usage: cleave [-h] <command> target")
    assert "target                Source audio file or cleave project" in out
    assert "{separate,play}" not in out
    assert "pygame" not in out.lower()

    play = subprocess.run(
        [sys.executable, "-m", "cleave", "play", "--help"],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    assert play.stdout.startswith(
        "usage: cleave play [-h] [-hq] [--stems {4,6}] "
        "[-bds {drums,full-mix,bass,vocals,guitar,piano,other}]"
    )

    render = subprocess.run(
        [sys.executable, "-m", "cleave", "render", "--help"],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    render_usage = render.stdout.split("positional arguments:")[0]
    assert "usage: cleave render [-h] [-c CONFIG] [-o OUTPUT]" in render_usage
    assert "project_dir" in render_usage
    assert "project_dir" in render.stdout
    assert "Cleave project directory" in render.stdout
    assert "-c, --config CONFIG" in render.stdout
    assert "-o, --output OUTPUT" in render.stdout
    assert "--start SEC" in render.stdout
    assert "--end SEC" in render.stdout
    assert "--width PX" in render.stdout
    assert "--height PX" in render.stdout
    assert "--fps N" in render.stdout
    assert "-hq" in render.stdout


def _audio_target(path: Path):
    from cleave.open_target import OpenTarget, OpenTargetKind

    return OpenTarget(path=path, kind=OpenTargetKind.AUDIO)


def test_play_parser_target_is_optional() -> None:
    args = build_parser().parse_args(["play"])
    assert args.target is None


def test_play_help_mentions_the_picker() -> None:
    play = subprocess.run(
        [sys.executable, "-m", "cleave", "play", "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    help_text = " ".join(play.stdout.split())
    assert "[target]" in help_text
    assert "Omit to browse" in help_text


def test_checkout_empty_argv_still_prints_help(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with patch("cleave.cli.is_frozen", return_value=False):
        with pytest.raises(SystemExit) as exc:
            main([])
    assert exc.value.code == 0
    assert "usage:" in capsys.readouterr().out


def test_frozen_empty_argv_becomes_play_with_no_target() -> None:
    with (
        patch("cleave.cli.is_frozen", return_value=True),
        patch("cleave.cli.cmd_play") as play,
    ):
        main([])
    args = play.call_args.args[0]
    assert args.target is None


def test_cmd_play_without_target_uses_picker(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    window = _mock_loading_window()
    song = tmp_path / "song.wav"
    song.write_bytes(b"RIFF")

    with (
        patch("cleave.viz.open_loading_window", return_value=window),
        patch(
            "cleave.viz.file_picker_host.run_file_picker",
            return_value=_audio_target(song),
        ) as picker,
        patch("cleave.separate.run_separate", return_value=project.resolve()),
        patch("cleave.viz.continue_launch") as continue_launch,
    ):
        cmd_play(build_parser().parse_args(["play"]))

    from cleave.viz.file_picker import PickerMode

    picker.assert_called_once_with(window, mode=PickerMode.COLD_START)
    continue_launch.assert_called_once()
    assert continue_launch.call_args.args[1] == project.resolve()


def test_cmd_play_picker_cancel_closes_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    window = _mock_loading_window()

    with (
        patch("cleave.viz.open_loading_window", return_value=window),
        patch("cleave.viz.file_picker_host.run_file_picker", return_value=None),
        patch("cleave.viz.continue_launch") as continue_launch,
    ):
        cmd_play(build_parser().parse_args(["play"]))

    continue_launch.assert_not_called()
    window.close.assert_called_once()


def test_cmd_play_picker_separate_failure_returns_to_picker(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    window = _mock_loading_window()
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"RIFF")
    good = tmp_path / "good.wav"
    good.write_bytes(b"RIFF")

    def separate(target: Path, **_kwargs: object) -> Path:
        if Path(target).name == "bad.wav":
            raise RuntimeError("demucs blew up")
        return project.resolve()

    with (
        patch("cleave.viz.open_loading_window", return_value=window),
        patch(
            "cleave.viz.file_picker_host.run_file_picker",
            side_effect=[_audio_target(bad), _audio_target(good)],
        ) as picker,
        patch(
            "cleave.viz.file_picker_host.show_picker_error", return_value=True
        ) as error,
        patch("cleave.separate.run_separate", side_effect=separate),
        patch("cleave.viz.continue_launch") as continue_launch,
    ):
        cmd_play(build_parser().parse_args(["play"]))

    from cleave.viz.file_picker import PickerMode

    assert picker.call_count == 2
    assert picker.call_args_list[0].kwargs["mode"] is PickerMode.COLD_START
    assert picker.call_args_list[1].kwargs["mode"] is PickerMode.NEW_PROJECT
    assert "demucs blew up" in error.call_args.args[1]
    continue_launch.assert_called_once()
    window.close.assert_called_once()


def test_cmd_play_picker_error_dismissed_by_quit_closes_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    window = _mock_loading_window()
    song = tmp_path / "song.wav"
    song.write_bytes(b"RIFF")

    with (
        patch("cleave.viz.open_loading_window", return_value=window),
        patch(
            "cleave.viz.file_picker_host.run_file_picker",
            return_value=_audio_target(song),
        ),
        patch("cleave.viz.file_picker_host.show_picker_error", return_value=False),
        patch("cleave.separate.run_separate", side_effect=RuntimeError("nope")),
        patch("cleave.viz.continue_launch") as continue_launch,
    ):
        cmd_play(build_parser().parse_args(["play"]))

    continue_launch.assert_not_called()
    window.close.assert_called_once()


def test_cmd_play_picker_launch_failure_returns_to_picker(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from cleave.viz import LaunchError

    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    window = _mock_loading_window()
    song = tmp_path / "song.wav"
    song.write_bytes(b"RIFF")

    with (
        patch("cleave.viz.open_loading_window", return_value=window),
        patch(
            "cleave.viz.file_picker_host.run_file_picker",
            side_effect=[_audio_target(song), None],
        ) as picker,
        patch(
            "cleave.viz.file_picker_host.show_picker_error", return_value=True
        ) as error,
        patch("cleave.separate.run_separate", return_value=project.resolve()),
        patch(
            "cleave.viz.continue_launch", side_effect=LaunchError("no projectM")
        ),
    ):
        cmd_play(build_parser().parse_args(["play"]))

    from cleave.viz.file_picker import PickerMode

    assert picker.call_count == 2
    assert picker.call_args_list[0].kwargs["mode"] is PickerMode.COLD_START
    assert picker.call_args_list[1].kwargs["mode"] is PickerMode.NEW_PROJECT
    assert "no projectM" in error.call_args.args[1]


def test_cmd_play_argv_project_launch_failure_returns_to_open_picker(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from cleave.viz import LaunchError
    from cleave.viz.file_picker import PickerMode

    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    _complete_project(tmp_path)
    window = _mock_loading_window()

    with (
        patch("cleave.viz.open_loading_window", return_value=window),
        patch("cleave.separate.run_separate") as separate,
        patch(
            "cleave.viz.continue_launch", side_effect=LaunchError("no projectM")
        ),
        patch(
            "cleave.viz.file_picker_host.show_picker_error", return_value=True
        ) as error,
        patch("cleave.viz.file_picker_host.run_file_picker", return_value=None) as picker,
    ):
        cmd_play(build_parser().parse_args(["play", "my-track"]))

    separate.assert_not_called()
    assert "no projectM" in error.call_args.args[1]
    picker.assert_called_once_with(window, mode=PickerMode.OPEN_PROJECT)
    window.close.assert_called_once()


def test_cmd_play_open_gl_failure_exits() -> None:
    from cleave.viz import LaunchError

    with patch(
        "cleave.viz.open_loading_window",
        side_effect=LaunchError("failed to open OpenGL window: no gl"),
    ):
        with pytest.raises(SystemExit) as exc:
            cmd_play(build_parser().parse_args(["play"]))
    assert exc.value.code == 1


def test_cmd_play_runs_welcome_when_needed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    monkeypatch.setattr(
        "cleave.first_run.welcome_needed", lambda _needed, _state, **_kw: True
    )
    project = _complete_project(tmp_path)
    window = _mock_loading_window()

    with (
        patch("cleave.viz.open_loading_window", return_value=window),
        patch("cleave.viz.welcome_host.run_welcome") as welcome,
        patch("cleave.separate.run_separate", return_value=project.resolve()),
        patch("cleave.viz.continue_launch") as continue_launch,
    ):
        cmd_play(build_parser().parse_args(["play", "my-track"]))

    welcome.assert_called_once()
    assert welcome.call_args.args[0] is window
    continue_launch.assert_called_once()


def test_cmd_play_welcome_quit_closes_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    monkeypatch.setattr(
        "cleave.first_run.welcome_needed", lambda _needed, _state, **_kw: True
    )
    window = _mock_loading_window()

    def welcome(host_window: MagicMock, _items: object) -> None:
        host_window.quit_requested = True

    with (
        patch("cleave.viz.open_loading_window", return_value=window),
        patch("cleave.viz.welcome_host.run_welcome", side_effect=welcome),
        patch("cleave.viz.continue_launch") as continue_launch,
        patch("cleave.separate.run_separate") as separate,
    ):
        cmd_play(build_parser().parse_args(["play", "my-track"]))

    continue_launch.assert_not_called()
    separate.assert_not_called()
    window.close.assert_called_once()


def test_main_exits_quietly_on_keyboard_interrupt(monkeypatch, capsys) -> None:
    import pytest

    from cleave import cli

    def interrupt(_args) -> None:
        raise KeyboardInterrupt

    parser = cli.build_parser()
    args = parser.parse_args(["play"])
    monkeypatch.setattr(cli, "attach_parent_console", lambda: False)
    monkeypatch.setattr(cli, "build_parser", lambda: parser)
    monkeypatch.setattr(parser, "parse_args", lambda _raw: argparse.Namespace(**{**vars(args), "func": interrupt}))
    with pytest.raises(SystemExit) as exc:
        cli.main(["play"])
    assert exc.value.code == 130
    assert "Traceback" not in capsys.readouterr().err


def test_cmd_separate_stems_change_resplits_complete_project(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)

    with patch("cleave.separate.run_separate", return_value=project.resolve()) as run_separate:
        cmd_separate(build_parser().parse_args(["separate", "my-track", "--stems", "6"]))

    assert run_separate.call_args.kwargs["stem_count"] == 6


def test_cmd_play_stems_on_a_project_reseparates_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from cleave.open_target import OpenTargetKind

    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _complete_project(tmp_path)
    window = _mock_loading_window()

    with (
        patch("cleave.viz.open_loading_window", return_value=window),
        patch("cleave.viz.session_loop.run_editor_sessions") as sessions,
    ):
        cmd_play(build_parser().parse_args(["play", str(project), "--stems", "6"]))
        target = sessions.call_args.args[1]
        assert target.kind is OpenTargetKind.RESEPARATE
        assert target.stem_count == 6

        cmd_play(build_parser().parse_args(["play", str(project), "--stems", "4"]))
        assert sessions.call_args.args[1].kind is OpenTargetKind.PROJECT


def test_cli_preset_curation_backup_and_restore_round_trip(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from cleave.paths import backups_dir, default_preset_root, library_db_path
    from cleave.preset_library import PresetLibrary

    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path / "old"))
    preset = default_preset_root() / "pack" / "a.milk"
    preset.parent.mkdir(parents=True)
    preset.write_text("a", encoding="utf-8")
    library = PresetLibrary.open(library_db_path())
    library.index(default_preset_root())
    library.set_role(preset, "accent")
    library.close()

    cmd_backup(build_parser().parse_args(["backup", "--presets"]))
    (backup,) = backups_dir().glob("*.json")
    assert "1 preset: 0 favourites, 1 role, 0 blacklisted" in capsys.readouterr().out

    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path / "new"))
    cmd_restore(build_parser().parse_args(["restore", str(backup)]))
    assert "Merged 1 preset" in capsys.readouterr().out
    library = PresetLibrary.open(library_db_path())
    try:
        assert [entry.role for entry in library.curation_entries()] == ["accent"]
    finally:
        library.close()


def test_cli_reset_blacklists_by_reason_backs_up_first(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from cleave.cli import cmd_reset_blacklists
    from cleave.paths import backups_dir, default_preset_root, library_db_path
    from cleave.preset_library import PresetLibrary

    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    preset = default_preset_root() / "pack" / "a.milk"
    preset.parent.mkdir(parents=True)
    preset.write_text("a", encoding="utf-8")
    library = PresetLibrary.open(library_db_path())
    library.index(default_preset_root())
    library.set_blacklisted(preset, True)
    library.close()

    cmd_reset_blacklists(
        build_parser().parse_args(["reset-blacklists", "--manual", "--dry-run"])
    )
    assert "Would take 1 off the blacklist: blacklisted by you" in capsys.readouterr().out
    assert not backups_dir().exists()

    cmd_reset_blacklists(build_parser().parse_args(["reset-blacklists", "--load-errors"]))
    assert "0 presets taken off" not in capsys.readouterr().out

    cmd_reset_blacklists(build_parser().parse_args(["reset-blacklists"]))
    out = capsys.readouterr().out
    assert "Reset blacklists: 1 preset taken off the blacklist" in out
    (backup,) = backups_dir().glob("*.json")
    assert str(backup) in out
    library = PresetLibrary.open(library_db_path())
    try:
        assert not library.is_blacklisted(preset)
    finally:
        library.close()


def test_cli_backup_without_presets_needs_project_and_destination() -> None:
    with pytest.raises(SystemExit):
        cmd_backup(build_parser().parse_args(["backup", "my-track"]))
