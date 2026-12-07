"""Screen presets: find broken presets and blacklist them.

The dialog picks a scope (``preset_screening_scope``) and tests and shows how
long they will take. Presets > Screening opens it on a choice of scope
groups (all presets, layers, packs, favourites, roles), each with a second
field for which one; a right-click on a layer's folder or preset list, or on
a folder or collection in the preset browser, opens it on that alone. The
scan runs the checker child process (``cleave.preset_screening.scan``) on a
worker thread under a progress dialog with Cancel; verdicts and blacklist
marks are written on the main thread as they arrive, so Cancel keeps
everything screened so far and the next scan carries on from there.
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from cleave.config_schema.preset_screening import ScreeningSettings
from cleave.preset_screening.checks import (
    CHECK_IDS,
    CHECK_LABEL,
    DEFAULT_CHECKS,
    DETAIL_CRASHED,
    DETAIL_TIMED_OUT,
    CheckId,
    count_phrase,
)
from cleave.preset_screening.estimate import (
    estimate_scan,
    format_duration,
    format_elapsed,
    learned_rates,
    rate_for,
    remaining_seconds,
)
from cleave.preset_screening.protocol import PresetJob
from cleave.preset_screening.scan import (
    CheckProgress,
    CheckRun,
    CheckRunError,
    CheckRunResult,
    ScanWork,
    current_cache_keys,
    select_work,
)
from cleave.preset_library import CheckVerdict, PresetLibrary
from cleave.viz.preset_screening_scope import ScopeGroup, ScreeningScope, fixed_scope_group
from cleave.viz.modal import (
    ButtonRole,
    FormField,
    FormSpec,
    FormValues,
    InfoTable,
    ModalHost,
    ModalLabeledLine,
    ModalOption,
)

DIALOG_TITLE = "Screen presets"
PROGRESS_TITLE = "Screen presets"
CANCELLING_MESSAGE = "Cancelling…"
FAILED_TITLE = "Could not screen presets"
DONE_TITLE = "Presets screened"
REVIEW_LABEL = "Review in curation mode"
NOTHING_TO_SCREEN = "Every preset here was screened before"
NO_PRESETS = "No presets here"
TABLE_TO_SCREEN = "To screen"
TABLE_TOTAL = "Total"
_ABORT_JOIN_SEC = 1.0

SCOPE_SECTION = "Scope"
SCREEN_FOR_SECTION = "Screen for"
_OFF_ON = ("Off", "On")


def summary_text(result: CheckRunResult, total: int, new: int) -> str:
    """Such as ``Screened 9,812 presets in 41 min. Blacklisted 213 (180 new): 213 load errors.``

    *new* counts the presets this run put on the blacklist; the rest of the
    failures were blacklisted by an earlier screening (a re-screen finds them again).
    """
    checked = f"Screened {result.checked:,} presets in {format_elapsed(result.elapsed)}."
    if result.cancelled:
        checked = (
            f"Screened {result.checked:,} of {total:,} presets in "
            f"{format_elapsed(result.elapsed)} before you cancelled."
        )
    found = sum(result.failed.values())
    if not found:
        return f"{checked} No problems found."
    parts = ", ".join(
        count_phrase(check, result.failed[check]) for check in CHECK_IDS if result.failed.get(check)
    )
    return f"{checked} Blacklisted {found:,} ({new:,} new): {parts}."


STARTING_PRESET = "starting…"
NONE_BLACKLISTED = "none yet"

_CRASHED = "crashed"
_TIMED_OUT = "timed out"


def failure_reason(verdict: CheckVerdict) -> str:
    """What a failed verdict is counted under while a scan runs: a crash or a
    hang by itself, otherwise its test."""
    if verdict.detail == DETAIL_CRASHED:
        return _CRASHED
    if verdict.detail == DETAIL_TIMED_OUT:
        return _TIMED_OUT
    return verdict.check_id


def blacklisted_text(reasons: dict[str, int]) -> str:
    """Such as ``12: 9 load errors, 2 timed out, 1 crashed``."""
    found = sum(reasons.values())
    if not found:
        return NONE_BLACKLISTED
    parts = [count_phrase(check, reasons[check]) for check in CHECK_IDS if reasons.get(check)]
    parts += [
        f"{reasons[reason]:,} {reason}" for reason in (_TIMED_OUT, _CRASHED) if reasons.get(reason)
    ]
    return f"{found:,}: {', '.join(parts)}"


def progress_lines(
    done: int,
    total: int,
    name: str,
    time_left: str | None = None,
    reasons: dict[str, int] | None = None,
) -> tuple[ModalLabeledLine, ...]:
    """Progress dialog lines. The dialog shortens each value to fit, and the
    line count stays fixed, so a long preset name never resizes the panel."""
    lines = [
        ModalLabeledLine("Screened", f"{done:,} / {total:,}"),
        ModalLabeledLine("Preset", name or STARTING_PRESET),
        ModalLabeledLine("Blacklisted", blacklisted_text(reasons or {})),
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
        self._thread = threading.Thread(target=self._go, name="cleave-preset-screening", daemon=True)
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


class PresetScreeningController:
    """The Screen presets dialog, scan, and summary. Call :meth:`tick` every frame.

    ``scopes`` gives the scope groups for a dialog opened without one
    (``preset_screening_scope.dialog_scope_groups``). ``on_review`` enters preset curation mode
    (through the unsaved-changes prompt).
    """

    def __init__(
        self,
        library: PresetLibrary,
        modal_host: ModalHost,
        *,
        scopes: Callable[[], tuple[ScopeGroup, ...]],
        texture_paths: Sequence[Path],
        load_settings: Callable[[], ScreeningSettings],
        save_settings: Callable[[ScreeningSettings], None],
        hold_playback: Callable[[], Callable[[], None]],
        on_review: Callable[[], None],
        command: Sequence[str] | None = None,
    ) -> None:
        self._library = library
        self._modal = modal_host
        self._scopes = scopes
        # The scope groups the open dialog offers, and each scope's paths
        # once gathered, by (group, option).
        self._open_groups: tuple[ScopeGroup, ...] = ()
        self._scope_paths: dict[tuple[int, int], tuple[Path, ...]] = {}
        self._fixed_scope = False
        # The group, and each group's option, last confirmed, for the next dialog.
        self._chosen_group_id: str | None = None
        self._chosen_options: dict[str, str] = {}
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
        # Presets this run added to the blacklist.
        self._newly_blacklisted = 0
        # Failures this run found, by :func:`failure_reason`.
        self._reasons: dict[str, int] = {}
        self._draft: FormValues = {"rescreen": 0} | {
            c: int(c in DEFAULT_CHECKS) for c in CHECK_IDS
        }
        self._keys: dict[CheckId, str] = {}
        self._run_settings = ScreeningSettings()
        self._work_cache: dict[tuple[tuple[int, int], int, tuple[CheckId, ...]], ScanWork] = {}

    @property
    def busy(self) -> bool:
        return self._worker is not None

    # Dialog -------------------------------------------------------------

    def _chosen(self, values: FormValues) -> tuple[int, int]:
        """The (group, option) the draft values pick."""
        group = values["scope"]
        return group, values.get(_option_field(self._open_groups[group]), 0)

    def _scope_for(self, values: FormValues) -> ScreeningScope:
        group, option = self._chosen(values)
        return self._open_groups[group].options[option][1]

    def _paths_for(self, values: FormValues) -> tuple[Path, ...]:
        chosen = self._chosen(values)
        paths = self._scope_paths.get(chosen)
        if paths is None:
            paths = self._scope_for(values).paths()
            self._scope_paths[chosen] = paths
        return paths

    def _work_for(self, values: FormValues) -> ScanWork:
        checks = tuple(check for check in CHECK_IDS if values.get(check))
        scope = self._chosen(values)
        key = (scope, values["rescreen"], checks)
        work = self._work_cache.get(key)
        if work is None:
            work = select_work(
                self._library,
                self._paths_for(values),
                checks,
                self._keys,
                rescreen=bool(values["rescreen"]),
            )
            self._work_cache[key] = work
        return work

    def _info(self, values: FormValues) -> str | None:
        """A line only when there is nothing to screen; the table says the rest."""
        if not self._paths_for(values):
            return NO_PRESETS
        if not self._work_for(values).jobs:
            return NOTHING_TO_SCREEN
        return None

    def _table(self, values: FormValues) -> InfoTable | None:
        """How many presets need screening, then about how long each test and
        the whole run take. A test that needs fewer presets than the run,
        because it screened some before, says how many."""
        if not self._paths_for(values):
            return None
        work = self._work_for(values)
        if not work.jobs:
            return None
        estimate = estimate_scan(work, self._load_settings().rates)
        rows = [(TABLE_TO_SCREEN, (_presets_phrase(work.total),))]
        for check in CHECK_IDS:
            if check not in work.pending:
                continue
            time = format_duration(estimate.per_check[check])
            count = work.pending[check]
            if count != work.total:
                time = f"{time} for {_presets_phrase(count)}"
            rows.append((CHECK_LABEL[check], (time,)))
        rows.append((TABLE_TOTAL, (format_duration(estimate.total),)))
        return InfoTable(rows=tuple(rows), emphasis=(TABLE_TO_SCREEN, TABLE_TOTAL))

    def prompt(self, scope: ScreeningScope | None = None) -> None:
        """Open the dialog. With *scope* it screens only that, and says so;
        without, it offers the choice from ``scopes``."""
        if self.busy:
            return
        settings = self._load_settings()
        self._keys = current_cache_keys(CHECK_IDS, settings, self._textures)
        self._run_settings = settings
        self._work_cache = {}
        self._scope_paths = {}
        self._fixed_scope = scope is not None
        self._open_groups = (fixed_scope_group(scope),) if scope is not None else self._scopes()
        group_ids = [group.id for group in self._open_groups]
        chosen = (
            group_ids.index(self._chosen_group_id)
            if self._chosen_group_id in group_ids
            else 0
        )
        draft = dict(self._draft)
        fields = [
            FormField(
                "scope",
                "Presets",
                tuple(group.label for group in self._open_groups),
                value=chosen,
                section=SCOPE_SECTION,
                locked=scope is not None,
                help=(
                    "The presets this screening looks at."
                    if scope is not None
                    else "Which presets to screen: your whole library, the layers' "
                    "folders and preset lists, one preset pack, your favourites, "
                    "or a role. The field under it picks which one.",
                ),
            ),
            *(
                self._option_field(index, group)
                for index, group in enumerate(self._open_groups)
                if group.field_label is not None
            ),
            FormField(
                "rescreen",
                "Re-screen presets screened before",
                _OFF_ON,
                value=draft["rescreen"],
                section=SCOPE_SECTION,
                help=(
                    "Screen presets again even when they have a result. "
                    "Presets you restored from the blacklist are still skipped.",
                ),
            ),
            *(
                FormField(
                    check,
                    CHECK_LABEL[check],
                    _OFF_ON,
                    value=draft[check],
                    section=SCREEN_FOR_SECTION,
                    help=_CHECK_HELP[check],
                )
                for check in CHECK_IDS
            ),
        ]
        self._modal.prompt_form(
            FormSpec(
                title=DIALOG_TITLE,
                fields=tuple(fields),
                confirm_label="Screen",
                on_confirm=self._confirm,
                info=self._info,
                table=self._table,
                help=(
                    "Finds presets that are broken and blacklists them, with the reason. "
                    "Review and restore them in preset curation mode.",
                ),
            )
        )

    def _option_field(self, index: int, group: ScopeGroup) -> FormField:
        """The second scope field for *group*, shown while it is picked."""
        ids = [scope.id for _, scope in group.options]
        remembered = self._chosen_options.get(group.id)
        return FormField(
            _option_field(group),
            group.field_label or "",
            tuple(label for label, _ in group.options),
            value=ids.index(remembered) if remembered in ids else 0,
            visible=lambda values, index=index: values["scope"] == index,
            section=SCOPE_SECTION,
            help=(group.help,) if group.help else (),
        )

    def _confirm(self, values: FormValues) -> None:
        self._draft = {
            key: value for key, value in values.items() if not key.startswith("scope")
        }
        if not self._fixed_scope:
            group = self._open_groups[values["scope"]]
            self._chosen_group_id = group.id
            self._chosen_options[group.id] = self._scope_for(values).id
        work = self._work_for(values)
        if not work.jobs:
            self._modal.prompt_notice(DONE_TITLE, body=f"{NOTHING_TO_SCREEN}. No problems found.")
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
        self._newly_blacklisted = 0
        self._reasons = {}
        rates = self._load_settings().rates
        self._modal.prompt_progress(
            PROGRESS_TITLE,
            labeled_lines=progress_lines(
                0, work.total, "", format_duration(estimate_scan(work, rates).total)
            ),
            on_cancel=self._cancel,
        )
        run = CheckRun(
            work,
            self._keys,
            texture_paths=self._textures,
            command=self._command,
            settings=self._run_settings,
        )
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
                for verdict in event.verdicts:
                    if not verdict.passed:
                        reason = failure_reason(verdict)
                        self._reasons[reason] = self._reasons.get(reason, 0) + 1
            elif isinstance(event, CheckProgress):
                self._latest = event
                if event.current is not None:
                    self._current_name = event.current.name
            else:
                finished = event
                break
        if results:
            self._newly_blacklisted += len(self._library.apply_verdicts(results))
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
                progress.done,
                progress.total,
                self._current_name,
                format_duration(left),
                self._reasons,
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
            self._modal.prompt_notice(FAILED_TITLE, body=event.error or "Screening stopped")
            return
        result = event.result
        total = work.total if work is not None else result.checked
        if work is not None and not result.cancelled:
            settings = self._load_settings()
            rates = learned_rates(settings.rates, work, result.checked, result.elapsed)
            if rates != settings.rates:
                self._save_settings(replace(settings, rates=rates))
        body = summary_text(result, total, self._newly_blacklisted)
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


def _option_field(group: ScopeGroup) -> str:
    """The form field id of the option field under *group*."""
    return f"scope.{group.id}"


def _presets_phrase(count: int) -> str:
    return f"{count:,} preset" if count == 1 else f"{count:,} presets"


_CHECK_HELP: dict[CheckId, tuple[str, ...]] = {
    "load_error": (
        "Presets that libprojectM cannot load: a parse error, an unreadable file, "
        "or one that crashes or hangs it.",
    ),
    "compile_error": (
        "Presets that load, but with some of their code broken, so projectM "
        "skips it: the start-up (init), per-frame, or per-pixel code. These "
        "often sit still or look plain. A broken custom wave or shape only "
        "loses that one shape, so it passes.",
        "Needs no playback, so it is as fast as the load error test. A preset "
        "that fails to load is counted as a load error instead.",
    ),
    "shader_error": (
        "Presets whose warp or composite shader is broken, so projectM draws "
        "that part with a plain shader instead. They still play, and some "
        "still look good, so this test is off until you tick it.",
        "Look through Blacklisted > Shader errors afterwards and unblacklist "
        "the ones you like; screening leaves them alone after that. As fast "
        "as the load error test.",
    ),
    "missing_texture": (
        "Presets that ask for a texture image that is not in your texture "
        "folders. They still play without it, and many still look good, so "
        "this test is off until you tick it.",
        "Look through Blacklisted > Missing textures afterwards and "
        "unblacklist the ones you like. Changing your texture folders screens "
        "these presets again. As fast as the load error test.",
    ),
    "too_dark": (
        "Presets that show nothing: they stay black, or so dim that nothing "
        "reads. A thin bright line on black is kept.",
        "Each preset plays for a few seconds with test music. A preset that "
        "fails to load is counted as a load error instead.",
        "How dim counts as too dark, and for how much of the time, are the "
        "level and threshold settings under Too dark on Presets > Screening.",
    ),
    "whiteout": (
        "Presets that wash out to white and stay there (5 seconds by default). "
        "A preset that flashes white on beats and recovers is kept.",
        "Each preset plays for about 10 to 15 seconds with test music, run "
        "faster than real time, so this is the slowest test. A preset that "
        "fails to load is counted as a load error instead.",
        "How much of the picture must be white, and for how long, are the "
        "threshold and duration settings under Whiteout on Presets > Screening.",
    ),
    "faded": (
        "Presets that stay pale, dull, or a plain field of colour, with "
        "little to see. Thin lines on a pale field still count as faded. A "
        "preset that turns fully white is counted as a whiteout instead.",
        "Each preset plays for up to 15 seconds with test music, run faster "
        "than real time; it shares that run with the whiteout test. A preset "
        "that fails to load is counted as a load error instead.",
        "How bright, how plain, and for how much of the time are the "
        "brightness, contrast, and threshold settings under Faded on "
        "Presets > Screening.",
    ),
}
