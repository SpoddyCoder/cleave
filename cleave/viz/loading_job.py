"""Run blocking work off the main thread while the loading window keeps drawing.

The window only animates (the projectM backdrop, the splash crossfade) when the
main thread presents a frame. :func:`run_loading_job` runs the work on a
worker thread and presents the progress dialog at a steady rate until it ends.
The worker never touches pygame or OpenGL: it reports through
:class:`JobProgress`, which only stores the latest step.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import TYPE_CHECKING, TypeVar

import pygame

if TYPE_CHECKING:
    from cleave.viz.loading import LoadingWindow

T = TypeVar("T")

_FPS = 60


class JobProgress:
    """The latest step a loading job reported, shared with the drawing thread.

    Calling it records a step and returns False once the user has closed the
    window, so a job that can stop early checks the result (or :attr:`cancelled`)
    and returns.
    """

    def __init__(self, body: str | None = None) -> None:
        self._lock = threading.Lock()
        self._body = body
        self._fraction: float | None = None
        self._cancelled = threading.Event()

    def __call__(self, message: str | None, fraction: float | None = None) -> bool:
        with self._lock:
            self._body = message
            self._fraction = fraction
        return not self._cancelled.is_set()

    @property
    def cancelled(self) -> bool:
        return self._cancelled.is_set()

    def cancel(self) -> None:
        self._cancelled.set()

    def latest(self) -> tuple[str | None, float | None]:
        with self._lock:
            return self._body, self._fraction


def run_loading_job(
    window: LoadingWindow,
    title: str,
    job: Callable[[JobProgress], T],
    *,
    body: str | None = None,
) -> T:
    """Run *job* on a worker thread and show its progress under *title*.

    Returns what *job* returns and re-raises what it raises. Closing the
    window sets ``window.quit_requested`` and cancels the progress; the dialog
    keeps drawing until the job returns, so a job that cannot stop early
    still finishes cleanly.
    """
    progress = JobProgress(body)
    outcome: list[T] = []
    failure: list[BaseException] = []

    def work() -> None:
        try:
            outcome.append(job(progress))
        except BaseException as exc:  # noqa: BLE001 - re-raised on the main thread
            failure.append(exc)

    worker = threading.Thread(target=work, name="cleave-loading-job", daemon=True)
    worker.start()
    clock = pygame.time.Clock()
    dt = 1.0 / _FPS
    while worker.is_alive():
        if not window.pump():
            progress.cancel()
        step, fraction = progress.latest()
        window.show_progress(title, step, fraction, dt=dt)
        dt = clock.tick(_FPS) / 1000.0
    worker.join()
    if failure:
        raise failure[0]
    return outcome[0]
