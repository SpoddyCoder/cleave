"""Tests for running loading work on a worker thread."""

from __future__ import annotations

import threading
from unittest.mock import MagicMock

import pytest

from cleave.viz.loading_job import JobProgress, run_loading_job


def _window(pump_results: list[bool] | None = None) -> MagicMock:
    window = MagicMock()
    results = iter(pump_results or [])
    window.pump.side_effect = lambda: next(results, True)
    return window


def test_job_progress_stores_latest_step() -> None:
    progress = JobProgress("Loading…")
    assert progress.latest() == ("Loading…", None)
    assert progress("Separating stems…", 0.4) is True
    assert progress.latest() == ("Separating stems…", 0.4)


def test_job_progress_reports_cancel() -> None:
    progress = JobProgress()
    progress.cancel()
    assert progress.cancelled
    assert progress("Step", None) is False


def test_runs_job_off_the_main_thread_and_returns_result() -> None:
    window = _window()
    seen: list[threading.Thread] = []

    def job(progress: JobProgress) -> int:
        seen.append(threading.current_thread())
        return 7

    assert run_loading_job(window, "Opening project", job) == 7
    assert seen and seen[0] is not threading.main_thread()


def test_draws_frames_while_the_job_runs() -> None:
    window = _window()
    release = threading.Event()
    frames = 0

    def show_progress(*_args: object, **_kwargs: object) -> None:
        nonlocal frames
        frames += 1
        if frames >= 3:
            release.set()

    window.show_progress.side_effect = show_progress

    def job(progress: JobProgress) -> None:
        progress("Separating stems…", 0.5)
        assert release.wait(5.0)

    run_loading_job(window, "Creating project", job, body="Loading…")
    assert frames >= 3
    title, body, fraction = window.show_progress.call_args.args
    assert title == "Creating project"
    assert (body, fraction) == ("Separating stems…", 0.5)


def test_reraises_job_error_on_the_caller() -> None:
    def job(progress: JobProgress) -> None:
        raise ValueError("bad stems")

    with pytest.raises(ValueError, match="bad stems"):
        run_loading_job(_window(), "Opening project", job)


def test_closing_the_window_cancels_but_waits_for_the_job() -> None:
    window = _window([False])
    finished = threading.Event()

    def job(progress: JobProgress) -> bool:
        while not progress.cancelled:
            pass
        finished.set()
        return progress.cancelled

    assert run_loading_job(window, "Opening project", job) is True
    assert finished.is_set()
