"""Tests for running the stem split in a child process."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from cleave.separate_job import (
    format_event,
    parse_event,
    run_separate_in_child,
    run_worker,
    separate_worker_argv,
)


def test_event_round_trips() -> None:
    line = format_event("progress", message="Separating stems…", fraction=0.5)
    assert parse_event(line + "\n") == {
        "event": "progress",
        "message": "Separating stems…",
        "fraction": 0.5,
    }


@pytest.mark.parametrize(
    "line", ["", "Separating 50%", "CLEAVE_SEPARATE not json", 'CLEAVE_SEPARATE {"x": 1}']
)
def test_parse_event_ignores_other_lines(line: str) -> None:
    assert parse_event(line) is None


def test_worker_argv_carries_every_option() -> None:
    argv = separate_worker_argv(
        Path("/music/song.wav"),
        high_quality=True,
        force=True,
        stem_count=6,
        beat_detection_stem="drums",
        frozen=False,
        executable="python",
    )
    assert argv == [
        "python", "-m", "cleave", "separate", "/music/song.wav", "--worker",
        "--high-quality", "--force", "--stems", "6", "--beat-detection-stem", "drums",
    ]  # fmt: skip


def test_frozen_worker_argv_runs_the_exe() -> None:
    argv = separate_worker_argv(
        "song",
        high_quality=False,
        force=False,
        stem_count=None,
        beat_detection_stem=None,
        frozen=True,
        executable="cleave.exe",
    )
    assert argv == ["cleave.exe", "separate", "song", "--worker"]


def test_worker_parser_accepts_worker_flag() -> None:
    from cleave.cli import build_parser

    args = build_parser().parse_args(["separate", "song", "--worker", "--stems", "6"])
    assert args.worker is True
    assert args.stems == 6


def _worker(side_effect: object) -> tuple[int, list[dict[str, object]]]:
    out = io.StringIO()
    with patch("cleave.separate.run_separate", side_effect=side_effect):
        code = run_worker(
            "song",
            high_quality=False,
            force=False,
            stem_count=None,
            beat_detection_stem=None,
            out=out,
        )
    events = [parse_event(line) for line in out.getvalue().splitlines()]
    return code, [event for event in events if event is not None]


def test_worker_reports_progress_then_done() -> None:
    def separate(_target: object, **kwargs: object) -> Path:
        kwargs["on_progress"]("Extracting signals…", None)  # type: ignore[operator]
        return Path("/projects/song")

    code, events = _worker(separate)
    assert code == 0
    assert events == [
        {"event": "progress", "message": "Extracting signals…", "fraction": None},
        {"event": "done", "project_dir": "/projects/song"},
    ]


def test_worker_reports_a_known_error_by_its_message() -> None:
    code, events = _worker(RuntimeError("demucs blew up"))
    assert code == 1
    assert events == [{"event": "error", "message": "demucs blew up"}]


def _child(script: str) -> list[str]:
    return [sys.executable, "-c", script]


def _run_fake_child(script: str) -> tuple[Path, list[tuple[str, float | None]]]:
    progress: list[tuple[str, float | None]] = []
    with patch("cleave.separate_job.separate_worker_argv", return_value=_child(script)):
        result = run_separate_in_child(
            "song", on_progress=lambda message, fraction: progress.append((message, fraction))
        )
    return result, progress


def test_parent_relays_child_progress_and_returns_its_project() -> None:
    script = (
        "import sys\n"
        "from cleave.separate_job import format_event\n"
        "print('noise from a library')\n"
        "print('a progress bar', file=sys.stderr)\n"
        "print(format_event('progress', message='Separating stems…', fraction=0.25))\n"
        "print(format_event('done', project_dir='/projects/song'))\n"
    )
    result, progress = _run_fake_child(script)
    assert result == Path("/projects/song")
    assert progress == [("Separating stems…", 0.25)]


def test_parent_raises_the_child_error_message() -> None:
    script = (
        "import sys\n"
        "from cleave.separate_job import format_event\n"
        "print(format_event('error', message='Stem split is not in this build'))\n"
        "sys.exit(1)\n"
    )
    with pytest.raises(RuntimeError, match="Stem split is not in this build"):
        _run_fake_child(script)


def test_parent_explains_a_child_that_dies_without_an_event() -> None:
    script = "import sys\nprint('Segmentation fault', file=sys.stderr)\nsys.exit(3)\n"
    with pytest.raises(RuntimeError, match="Stem split failed: Segmentation fault"):
        _run_fake_child(script)
