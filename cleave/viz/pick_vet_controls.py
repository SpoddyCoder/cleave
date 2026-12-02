"""Vet on pick in the editor: check what Populate list and Generate picked.

Each round of :class:`~cleave.preset_checks.vet.VetSession` runs on a
worker thread under a progress dialog; its verdicts are applied on the main
thread before the next round starts. Cancel keeps the picks as they are.
With every vet setting off, :meth:`PickVetController.vet` answers at once.
"""

from __future__ import annotations

import queue
from collections.abc import Callable, Sequence
from pathlib import Path

from cleave.config_schema.preset_checks import PresetCheckSettings
from cleave.preset_checks.checks import dark_level
from cleave.preset_checks.scan import VET_JOBS, CheckRun, current_cache_keys
from cleave.preset_checks.vet import Pick, VetResult, VetSession, vetted_checks
from cleave.preset_library import CheckVerdict, PresetLibrary
from cleave.viz.modal import ModalHost
from cleave.viz.preset_check_controls import (
    CANCELLING_MESSAGE,
    progress_lines,
    CheckFinished,
    CheckResultEvent,
    CheckWorker,
)

PROGRESS_TITLE = "Check picked presets"
FAILED_TITLE = "Could not check picked presets"
_ABORT_JOIN_SEC = 1.0


class PickVetController:
    """Runs vet on pick for the editor. Call :meth:`tick` every frame."""

    def __init__(
        self,
        library: PresetLibrary,
        modal_host: ModalHost,
        *,
        settings: Callable[[], PresetCheckSettings],
        texture_paths: Sequence[Path],
        command: Sequence[str] | None = None,
    ) -> None:
        self._library = library
        self._modal = modal_host
        self._settings = settings
        self._textures = tuple(str(path) for path in texture_paths)
        self._command = command
        self._session: VetSession | None = None
        self._on_done: Callable[[VetResult], None] | None = None
        self._worker: CheckWorker | None = None
        self._keys: dict = {}
        self._dark_level = 0.0
        self._verdicts: list[CheckVerdict] = []
        self._names: dict[str, str] = {}
        self._cancelled = False
        self._round_total = 0
        self._current_name = ""

    @property
    def busy(self) -> bool:
        return self._session is not None

    def vet(self, picks: Sequence[Pick], on_done: Callable[[VetResult], None]) -> None:
        """Vet *picks*, then call *on_done* (at once when nothing needs a check)."""
        settings = self._settings()
        checks = vetted_checks(settings)
        if self.busy or not checks or not picks:
            on_done(VetResult(aligned=[pick.source for pick in picks]))
            return
        self._keys = current_cache_keys(checks, settings)
        self._dark_level = dark_level(settings)
        self._session = VetSession(picks, self._library, checks, self._keys)
        self._on_done = on_done
        self._cancelled = False
        self._next_round(first=True)

    def _next_round(self, *, first: bool = False) -> None:
        session = self._session
        assert session is not None
        work = None if self._cancelled else session.batch()
        if work is None:
            self._finish(session.result(cancelled=self._cancelled))
            return
        self._verdicts = []
        self._names = {job.job.hash: Path(job.job.path).name for job in work.jobs}
        self._round_total = work.total
        self._current_name = ""
        if first or not self._modal.active:
            self._modal.prompt_progress(
                PROGRESS_TITLE,
                labeled_lines=progress_lines(0, work.total, ""),
                on_cancel=self._cancel,
            )
        run = CheckRun(
            work,
            self._keys,
            texture_paths=self._textures,
            command=self._command,
            jobs=VET_JOBS,
            dark_level=self._dark_level,
        )
        self._worker = CheckWorker(run)

    def tick(self) -> None:
        worker = self._worker
        if worker is None:
            return
        while True:
            try:
                event = worker.events.get_nowait()
            except queue.Empty:
                return
            if isinstance(event, CheckResultEvent):
                self._verdicts.extend(event.verdicts)
            elif isinstance(event, CheckFinished):
                self._worker = None
                self._round_done(event)
                return
            elif not self._cancelled:
                if event.current is not None:
                    self._current_name = event.current.name
                fraction = event.done / event.total if event.total else 0.0
                self._modal.update_progress(
                    fraction,
                    labeled_lines=progress_lines(event.done, event.total, self._current_name),
                )

    def _round_done(self, event: CheckFinished) -> None:
        session = self._session
        assert session is not None
        if event.error is not None:
            self._finish(session.result(cancelled=True))
            self._modal.prompt_notice(FAILED_TITLE, body=event.error)
            return
        if self._cancelled:
            # Keep the picks as they are, but keep what was learned too.
            self._library.apply_verdicts(
                (v, self._names.get(v.hash, v.hash)) for v in self._verdicts
            )
            self._finish(session.result(cancelled=True))
            return
        session.take(self._verdicts, self._names)
        self._next_round()

    def _cancel(self) -> None:
        worker = self._worker
        self._cancelled = True
        if worker is not None:
            worker.run.cancel.set()
            self._modal.prompt_progress(PROGRESS_TITLE, body=CANCELLING_MESSAGE)

    def _finish(self, result: VetResult) -> None:
        on_done = self._on_done
        self._session = None
        self._on_done = None
        self._worker = None
        if self._modal.active:
            self._modal.dismiss()
        if on_done is not None:
            on_done(result)

    def abort(self) -> None:
        """Stop without calling back (the window is closing)."""
        worker = self._worker
        if worker is not None:
            worker.run.cancel.set()
            worker.join(_ABORT_JOIN_SEC)
        self._session = None
        self._on_done = None
        self._worker = None
