"""Settings > Check presets: find broken presets and blacklist them.

The dialog picks a scope and checks and shows how long they will take. The
scan runs the checker child process (``cleave.preset_checks.scan``) on a
worker thread under a progress dialog with Cancel; verdicts and blacklist
marks are written on the main thread as they arrive, so Cancel keeps
everything checked so far and the next scan carries on from there.
"""

from __future__ import annotations

import os
import queue
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from cleave.config_schema.preset_checks import PresetCheckSettings
from cleave.preset_checks.checks import CHECK_IDS, CHECK_LABEL, CheckId, count_phrase
from cleave.preset_checks.estimate import (
    estimate_scan,
    format_duration,
    format_elapsed,
    learned_rates,
    rate_for,
    remaining_seconds,
)
from cleave.preset_checks.protocol import PresetJob
from cleave.preset_checks.scan import (
    CheckProgress,
    CheckRun,
    CheckRunError,
    CheckRunResult,
    ScanWork,
    current_cache_keys,
    select_work,
)
from cleave.preset_library import CheckVerdict, PresetLibrary
from cleave.preset_playlist import PresetPlaylist
from cleave.viz.modal import (
    ButtonRole,
    FormField,
    FormSpec,
    FormValues,
    ModalHost,
    ModalLabeledLine,
    ModalOption,
)

DIALOG_TITLE = "Check presets"
PROGRESS_TITLE = "Check presets"
CANCELLING_MESSAGE = "Cancelling…"
FAILED_TITLE = "Could not check presets"
DONE_TITLE = "Presets checked"
REVIEW_LABEL = "Review in curation mode"
NOTHING_TO_CHECK = "Every preset here was checked before"
_ABORT_JOIN_SEC = 1.0

SCOPE_SECTION = "Scope"
CHECKS_SECTION = "Checks"
SCOPE_ALL = "All presets"
SCOPE_LAYER = "This layer's folder"
_OFF_ON = ("Off", "On")


def summary_text(result: CheckRunResult, total: int) -> str:
    """Such as ``Checked 9,812 presets in 41 min. Blacklisted 213: 120 load errors.``"""
    checked = f"Checked {result.checked:,} presets in {format_elapsed(result.elapsed)}."
    if result.cancelled:
        checked = (
            f"Checked {result.checked:,} of {total:,} presets in "
            f"{format_elapsed(result.elapsed)} before you cancelled."
        )
    found = sum(result.failed.values())
    if not found:
        return f"{checked} No problems found."
    parts = ", ".join(
        count_phrase(check, result.failed[check]) for check in CHECK_IDS if result.failed.get(check)
    )
    return f"{checked} Blacklisted {found:,}: {parts}."


LIVE_FAILURE_TEXT = "Blacklisted {name}: it failed to load. Review it in preset curation mode"


def blacklist_live_failure(
    library: PresetLibrary, settings: PresetCheckSettings, path: Path, message: str
) -> bool:
    """With load errors vetted, blacklist a preset that failed to load during
    playback. False when the setting is off, or the preset is already
    blacklisted or exempt from checks."""
    if not settings.vet_load_errors:
        return False
    if library.is_blacklisted(path) or library.is_check_exempt(path):
        return False
    if library.hash_of(path) is None:
        return False
    library.set_blacklisted(path, True, reason="load_error", detail=message)
    return True


STARTING_PRESET = "starting the checker…"


def progress_lines(
    done: int, total: int, name: str, time_left: str | None = None
) -> tuple[ModalLabeledLine, ...]:
    """Progress dialog lines. The dialog shortens each value to fit, and the
    line count stays fixed, so a long preset name never resizes the panel."""
    lines = [
        ModalLabeledLine("Checked", f"{done:,} / {total:,}"),
        ModalLabeledLine("Preset", name or STARTING_PRESET),
    ]
    if time_left is not None:
        lines.append(ModalLabeledLine("Time left", time_left))
    return tuple(lines)


@dataclass(frozen=True)
class CheckResultEvent:
    job: PresetJob
    verdicts: list[CheckVerdict]


@dataclass(frozen=True)
class CheckFinished:
    result: CheckRunResult | None
    error: str | None = None


_Event = CheckResultEvent | CheckProgress | CheckFinished


class CheckWorker:
    def __init__(self, run: CheckRun) -> None:
        self.run = run
        self.events: queue.SimpleQueue[_Event] = queue.SimpleQueue()
        self._thread = threading.Thread(target=self._go, name="cleave-preset-check", daemon=True)
        self._thread.start()

    def _go(self) -> None:
        try:
            result = self.run.run(
                lambda job, verdicts: self.events.put(CheckResultEvent(job, verdicts)),
                self.events.put,
            )
        except CheckRunError as exc:
            self.events.put(CheckFinished(None, str(exc)))
            return
        except OSError as exc:
            self.events.put(CheckFinished(None, str(exc) or type(exc).__name__))
            return
        self.events.put(CheckFinished(result))

    def join(self, timeout: float) -> None:
        self._thread.join(timeout)


class PresetCheckController:
    """The Check presets dialog, scan, and summary. Call :meth:`tick` every frame.

    ``layer_playlist`` gives the selected layer's browse location, for the
    *This layer's folder* scope. ``on_review`` enters preset curation mode
    (through the unsaved-changes prompt).
    """

    def __init__(
        self,
        library: PresetLibrary,
        modal_host: ModalHost,
        *,
        layer_playlist: Callable[[], PresetPlaylist | None],
        texture_paths: Sequence[Path],
        load_settings: Callable[[], PresetCheckSettings],
        save_settings: Callable[[PresetCheckSettings], None],
        hold_playback: Callable[[], Callable[[], None]],
        on_review: Callable[[], None],
        command: Sequence[str] | None = None,
    ) -> None:
        self._library = library
        self._modal = modal_host
        self._layer_playlist = layer_playlist
        self._textures = tuple(str(path) for path in texture_paths)
        self._load_settings = load_settings
        self._save_settings = save_settings
        self._hold_playback = hold_playback
        self._on_review = on_review
        self._command = command
        self._worker: CheckWorker | None = None
        self._work: ScanWork | None = None
        self._resume: Callable[[], None] | None = None
        self._cancelling = False
        self._latest: CheckProgress | None = None
        self._current_name = ""
        self._draft: FormValues = {"scope": 0, "recheck": 0} | {c: 1 for c in CHECK_IDS}
        self._keys: dict[CheckId, str] = {}
        self._work_cache: dict[tuple[int, int], ScanWork] = {}

    @property
    def busy(self) -> bool:
        return self._worker is not None

    # Dialog -------------------------------------------------------------

    def _scope_paths(self, scope: int) -> tuple[Path, ...]:
        if scope == 0:
            return self._library.indexed_paths()
        playlist = self._layer_playlist()
        if playlist is None:
            return ()
        if playlist.collection is not None:
            return self._library.collection_paths(playlist.collection)
        folder = playlist.current_dir.resolve()
        prefix = os.path.join(str(folder), "")
        return tuple(p for p in self._library.indexed_paths() if str(p).startswith(prefix))

    def _work_for(self, values: FormValues) -> ScanWork:
        checks = tuple(check for check in CHECK_IDS if values.get(check))
        scope = values["scope"]
        key = (scope, values["recheck"])
        full = self._work_cache.get(key)
        if full is None:
            full = select_work(
                self._library,
                self._scope_paths(scope),
                CHECK_IDS,
                self._keys,
                recheck=bool(values["recheck"]),
            )
            self._work_cache[key] = full
        jobs = tuple(
            replace(job, checks=tuple(c for c in job.checks if c in checks))
            for job in full.jobs
            if any(c in checks for c in job.checks)
        )
        return ScanWork(jobs=jobs, pending={c: full.pending.get(c, 0) for c in checks})

    def _info(self, values: FormValues) -> str | None:
        work = self._work_for(values)
        rates = self._load_settings().rates
        estimate = estimate_scan(work, rates)
        lines = [
            f"{CHECK_LABEL[check]}: {work.pending[check]:,} presets, "
            f"{format_duration(estimate.per_check[check])}"
            for check in CHECK_IDS
            if check in work.pending
        ]
        if not work.jobs:
            lines.append(NOTHING_TO_CHECK)
        else:
            lines.append(
                f"Total: {work.total:,} presets, {format_duration(estimate.total)}"
            )
        return "\n".join(lines)

    def prompt(self) -> None:
        if self.busy:
            return
        self._keys = current_cache_keys(CHECK_IDS)
        self._work_cache = {}
        has_layer = self._layer_playlist() is not None
        scope_options = (SCOPE_ALL, SCOPE_LAYER) if has_layer else (SCOPE_ALL,)
        draft = dict(self._draft)
        draft["scope"] = min(draft["scope"], len(scope_options) - 1)
        fields = [
            FormField(
                "scope",
                "Presets",
                scope_options,
                value=draft["scope"],
                section=SCOPE_SECTION,
                locked=not has_layer,
                help=(
                    "Which presets to check: every preset in your library, or "
                    "only the folder or collection the selected layer is browsing.",
                    "With no layer selected, it checks all presets.",
                ),
                option_help=(
                    "every preset in your library",
                    "the selected layer's folder or collection",
                )
                if has_layer
                else (),
            ),
            FormField(
                "recheck",
                "Re-check presets checked before",
                _OFF_ON,
                value=draft["recheck"],
                section=SCOPE_SECTION,
                help=(
                    "Check presets again even when they have a result. "
                    "Presets you restored from the blacklist are still skipped.",
                ),
            ),
            *(
                FormField(
                    check,
                    CHECK_LABEL[check],
                    _OFF_ON,
                    value=draft[check],
                    section=CHECKS_SECTION,
                    help=_CHECK_HELP[check],
                )
                for check in CHECK_IDS
            ),
        ]
        self._modal.prompt_form(
            FormSpec(
                title=DIALOG_TITLE,
                fields=tuple(fields),
                confirm_label="Check",
                on_confirm=self._confirm,
                info=self._info,
                help=(
                    "Finds presets that are broken and blacklists them, with the reason. "
                    "Review and restore them in preset curation mode.",
                ),
            )
        )

    def _confirm(self, values: FormValues) -> None:
        self._draft = dict(values)
        work = self._work_for(values)
        if not work.jobs:
            self._modal.prompt_notice(DONE_TITLE, body=f"{NOTHING_TO_CHECK}. No problems found.")
            return
        self.start(work)

    # Scan ---------------------------------------------------------------

    def start(self, work: ScanWork) -> None:
        if self._worker is not None:
            return
        self._work = work
        self._resume = self._hold_playback()
        self._cancelling = False
        self._latest = None
        self._current_name = ""
        rates = self._load_settings().rates
        self._modal.prompt_progress(
            PROGRESS_TITLE,
            labeled_lines=progress_lines(
                0, work.total, "", format_duration(estimate_scan(work, rates).total)
            ),
            on_cancel=self._cancel,
        )
        run = CheckRun(work, self._keys, texture_paths=self._textures, command=self._command)
        self._worker = CheckWorker(run)

    def tick(self) -> None:
        worker = self._worker
        if worker is None:
            return
        results: list[tuple[CheckVerdict, str]] = []
        finished: CheckFinished | None = None
        while True:
            try:
                event = worker.events.get_nowait()
            except queue.Empty:
                break
            if isinstance(event, CheckResultEvent):
                name = Path(event.job.path).name
                results.extend((verdict, name) for verdict in event.verdicts)
            elif isinstance(event, CheckProgress):
                self._latest = event
                if event.current is not None:
                    self._current_name = event.current.name
            else:
                finished = event
                break
        if results:
            self._library.apply_verdicts(results)
        if finished is not None:
            self._finish(finished)
            return
        self._show_progress()

    def _show_progress(self) -> None:
        progress = self._latest
        if progress is None or self._cancelling or self._work is None:
            return
        rates = self._load_settings().rates
        fallback = max(rate_for(c, rates) for j in self._work.jobs for c in j.checks)
        left = remaining_seconds(progress.done, progress.total, progress.elapsed, fallback)
        fraction = progress.done / progress.total if progress.total else 0.0
        self._modal.update_progress(
            fraction,
            labeled_lines=progress_lines(
                progress.done, progress.total, self._current_name, format_duration(left)
            ),
        )

    def abort(self) -> None:
        """Stop the child and drop what has not been written (the window is closing)."""
        worker = self._worker
        if worker is None:
            return
        worker.run.cancel.set()
        worker.join(_ABORT_JOIN_SEC)
        self._end()

    def _cancel(self) -> None:
        worker = self._worker
        if worker is None:
            return
        worker.run.cancel.set()
        self._cancelling = True
        self._modal.prompt_progress(PROGRESS_TITLE, body=CANCELLING_MESSAGE)

    def _finish(self, event: CheckFinished) -> None:
        work = self._work
        self._end()
        if event.error is not None or event.result is None:
            self._modal.prompt_notice(FAILED_TITLE, body=event.error or "The checker stopped")
            return
        result = event.result
        total = work.total if work is not None else result.checked
        if work is not None and not result.cancelled:
            settings = self._load_settings()
            rates = learned_rates(settings.rates, work, result.checked, result.elapsed)
            if rates != settings.rates:
                self._save_settings(replace(settings, rates=rates))
        body = summary_text(result, total)
        if not sum(result.failed.values()):
            self._modal.prompt_notice(DONE_TITLE, body=body)
            return
        self._modal.prompt_buttons(
            DONE_TITLE,
            [
                ModalOption(REVIEW_LABEL, self._on_review, ButtonRole.PRIMARY),
                ModalOption("Close", lambda: None),
            ],
            body=body,
        )

    def _end(self) -> None:
        self._worker = None
        self._work = None
        self._cancelling = False
        if self._modal.active:
            self._modal.dismiss()
        resume = self._resume
        self._resume = None
        if resume is not None:
            resume()


_CHECK_HELP: dict[CheckId, tuple[str, ...]] = {
    "load_error": (
        "Presets that libprojectM cannot load: a parse error, an unreadable file, "
        "or one that crashes or hangs it.",
    ),
}
