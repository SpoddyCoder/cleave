"""Parent side of preset screening, shared by the editor and the CLI.

:func:`select_work` decides which presets need checking. :class:`CheckRun`
runs them through several checker child processes at once, replaces one after
a crash or a hang, and hands each preset's verdicts to a callback as they arrive.
"""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from cleave.config_schema.preset_screening import ScreeningSettings
from cleave.paths import is_frozen
from cleave.preset_screening.checks import (
    CHECK_IDS,
    DETAIL_CRASHED,
    DETAIL_TIMED_OUT,
    LOAD_DEPENDENT_CHECKS,
    CheckId,
    cache_key,
    dark_share,
    faded_brightness,
    faded_contrast,
    faded_share,
    timeout_for,
    visible_level,
    white_share,
    with_load_check,
)
from cleave.preset_screening.protocol import (
    CheckRequest,
    PresetJob,
    ProtocolError,
    WorkerEvent,
    decode_event,
    encode_job,
    encode_request,
)
from cleave.preset_library import CheckVerdict, PresetLibrary

_POLL_SEC = 0.1
_KILL_WAIT_SEC = 2.0

MAX_JOBS = 3
"""Most checker processes a scan runs at once; each holds its own projectM."""

VET_JOBS = 2
"""Checkers for vet on pick: its batches are small and a child costs startup time."""


def default_jobs() -> int:
    """About half the CPU cores, capped at :data:`MAX_JOBS`."""
    return max(1, min((os.cpu_count() or 2) // 2, MAX_JOBS))


class CheckRunError(RuntimeError):
    """The checker could not start (no OpenGL, no libprojectM, bad install)."""


def current_cache_keys(
    checks: Iterable[CheckId],
    settings: ScreeningSettings,
    texture_paths: Sequence[Path | str] = (),
) -> dict[CheckId, str]:
    """Cache keys for *checks*, plus ``load_error``, which the others settle too.

    *texture_paths* are the configured texture folders (not a project's own
    ``textures/`` copy), which the missing-texture key carries.
    """
    from cleave.projectm import library_version_string

    version = library_version_string()
    wanted = set(checks) | {"load_error"}
    return {
        check: cache_key(check, version, settings, texture_paths)
        for check in CHECK_IDS
        if check in wanted
    }


@dataclass(frozen=True)
class CheckJob:
    """One preset to run, with the checks it still needs.

    A job with a load-dependent check (any but load errors) also
    carries ``load_error`` while that has no current verdict: those checks
    only judge presets that load, and a preset
    that fails to load, crashes, or hangs is filed as a load error.
    """

    job: PresetJob
    checks: tuple[CheckId, ...]


@dataclass(frozen=True)
class ScanWork:
    jobs: tuple[CheckJob, ...]
    pending: dict[CheckId, int]
    """How many presets still need each requested check."""

    @property
    def total(self) -> int:
        return len(self.jobs)


def select_work(
    library: PresetLibrary,
    paths: Iterable[Path],
    checks: Sequence[CheckId],
    cache_keys: dict[CheckId, str],
    *,
    rescreen: bool = False,
) -> ScanWork:
    """Presets in *paths* that need any of *checks*, one per content hash.

    Skips presets the user blacklisted, presets exempt from checks, and,
    unless *rescreen*, presets with a current verdict for every check.
    Load-dependent checks skip presets whose current load-error verdict
    failed; their jobs carry ``load_error`` when it is not current (see
    :class:`CheckJob`).
    *pending* counts only the requested *checks*.
    """
    manual = library.manual_blacklist_hashes()
    exempt = library.check_exempt_hashes()
    wanted = with_load_check(checks)
    dependent = [check for check in wanted if check in LOAD_DEPENDENT_CHECKS]
    stored = {
        check: (
            {}
            if rescreen and check in checks
            else library.stored_verdicts(check, cache_keys[check])
        )
        for check in wanted
    }
    loads = stored.get("load_error", {})
    seen: set[str] = set()
    jobs: list[CheckJob] = []
    pending = {check: 0 for check in checks}
    for path in paths:
        digest = library.hash_of(path)
        if digest is None or digest in seen or digest in manual or digest in exempt:
            continue
        seen.add(digest)
        load_failed = digest in loads and not loads[digest].passed
        need = tuple(
            check
            for check in checks
            if digest not in stored[check] and not (check in dependent and load_failed)
        )
        if not need:
            continue
        run = need
        if any(check in dependent for check in need) and "load_error" not in need:
            if digest not in stored["load_error"]:
                run = with_load_check(need)
        jobs.append(CheckJob(PresetJob(hash=digest, path=str(path)), run))
        for check in need:
            pending[check] += 1
    return ScanWork(jobs=tuple(jobs), pending=pending)


def worker_command() -> list[str]:
    if is_frozen():
        return [sys.executable, "screen-presets", "--worker"]
    return [sys.executable, "-m", "cleave", "screen-presets", "--worker"]


@dataclass(frozen=True)
class CheckProgress:
    done: int
    total: int
    current: Path | None
    elapsed: float


@dataclass
class CheckRunResult:
    checked: int = 0
    failed: dict[CheckId, int] = field(default_factory=dict)
    cancelled: bool = False
    elapsed: float = 0.0
    restarts: int = 0


ResultCallback = Callable[[PresetJob, list[CheckVerdict]], None]
ProgressCallback = Callable[[CheckProgress], None]


class _Child:
    """One checker process and a thread turning its stdout into events.

    Stdin stays open: the request line goes first, then one preset line at a
    time through :meth:`send`.
    """

    def __init__(self, command: Sequence[str], request: CheckRequest) -> None:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        self.proc = subprocess.Popen(
            list(command),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=flags,
        )
        self.events: queue.SimpleQueue[WorkerEvent | None] = queue.SimpleQueue()
        self._write(encode_request(request))
        threading.Thread(target=self._read, name="cleave-check-reader", daemon=True).start()

    def _write(self, line: str) -> bool:
        stream = self.proc.stdin
        assert stream is not None
        try:
            stream.write(line + "\n")
            stream.flush()
        except (OSError, ValueError):
            return False
        return True

    def send(self, job: PresetJob) -> bool:
        return self._write(encode_job(job))

    def _read(self) -> None:
        stream = self.proc.stdout
        assert stream is not None
        try:
            for line in stream:
                line = line.strip()
                if not line:
                    continue
                try:
                    self.events.put(decode_event(line))
                except ProtocolError:
                    continue
        except (OSError, ValueError):
            pass
        self.events.put(None)

    def kill(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
        try:
            self.proc.wait(_KILL_WAIT_SEC)
        except subprocess.TimeoutExpired:
            pass
        try:
            if self.proc.stdin is not None:
                self.proc.stdin.close()
        except OSError:
            pass


@dataclass(frozen=True)
class _Started:
    job: CheckJob


@dataclass(frozen=True)
class _Finished:
    job: CheckJob
    verdicts: list[CheckVerdict]
    restarted: bool = False
    """The child crashed or hung on this preset and was replaced."""


@dataclass(frozen=True)
class _StartFailed:
    message: str
    fatal: bool


@dataclass(frozen=True)
class _LaneEnded:
    pass


_LaneEvent = _Started | _Finished | _StartFailed | _LaneEnded


class CheckRun:
    """Check *work* in checker child processes; blocking, cancellable from any thread.

    *jobs* children run at once (default :func:`default_jobs`), each taking
    the next preset from a shared queue. A crash or hang fails the preset a
    child was on and replaces only that child. Callbacks run on the thread
    that called :meth:`run`.
    """

    def __init__(
        self,
        work: ScanWork,
        cache_keys: dict[CheckId, str],
        *,
        texture_paths: Sequence[str] = (),
        command: Sequence[str] | None = None,
        timeout_sec: float | None = None,
        jobs: int | None = None,
        settings: ScreeningSettings | None = None,
    ) -> None:
        self._work = work
        self._keys = cache_keys
        self._textures = tuple(texture_paths)
        self._command = tuple(command or worker_command())
        self._timeout = timeout_sec if timeout_sec is not None else timeout_for(self._checks())
        # Thresholds the render checks judge by; they match the cache keys.
        self._settings = settings or ScreeningSettings()
        self._jobs = max(1, jobs or default_jobs())
        self.cancel = threading.Event()
        self._stop = threading.Event()
        self._ready = threading.Event()

    def _checks(self) -> tuple[CheckId, ...]:
        wanted = {check for job in self._work.jobs for check in job.checks}
        return tuple(check for check in CHECK_IDS if check in wanted)

    def _stopping(self) -> bool:
        return self.cancel.is_set() or self._stop.is_set()

    def _failures(self, job: CheckJob, detail: str) -> list[CheckVerdict]:
        """A crash or hang fails the load-error check alone when the job has it."""
        checks = ("load_error",) if "load_error" in job.checks else job.checks
        return [
            CheckVerdict(job.job.hash, check, self._keys[check], False, detail)
            for check in checks
        ]

    def _start_failed(self, message: str) -> _StartFailed:
        return _StartFailed(message, fatal=not self._ready.is_set())

    def _lane(
        self,
        todo: queue.SimpleQueue[CheckJob],
        post: Callable[[_LaneEvent], None],
        request: CheckRequest,
    ) -> None:
        try:
            while not self._stopping() and not todo.empty():
                try:
                    child = _Child(self._command, request)
                except OSError as exc:
                    post(_StartFailed(f"could not start the checker: {exc}", fatal=True))
                    return
                try:
                    if not self._drive(child, todo, post):
                        return
                finally:
                    child.kill()
        except Exception as exc:  # noqa: BLE001 - surfaces as a scan error, not a silent stop
            post(_StartFailed(f"the checker failed: {exc}", fatal=True))
        finally:
            post(_LaneEnded())

    def _drive(
        self,
        child: _Child,
        todo: queue.SimpleQueue[CheckJob],
        post: Callable[[_LaneEvent], None],
    ) -> bool:
        """Feed *child* presets until the queue empties; True to restart it."""
        last_event = time.monotonic()
        while True:
            try:
                event = child.events.get(timeout=_POLL_SEC)
            except queue.Empty:
                if self._stopping():
                    return False
                if time.monotonic() - last_event > self._timeout:
                    post(self._start_failed("the checker did not start in time"))
                    return False
                continue
            last_event = time.monotonic()
            if event is None:
                post(self._start_failed("the checker stopped before it started"))
                return False
            if event.type == "error":
                post(_StartFailed(event.message or "the checker failed", fatal=True))
                return False
            if event.type == "ready":
                break
        self._ready.set()
        while not self._stopping():
            try:
                job = todo.get_nowait()
            except queue.Empty:
                return False
            since = time.monotonic()
            ended = "" if child.send(job.job) else DETAIL_CRASHED
            while not ended:
                try:
                    event = child.events.get(timeout=_POLL_SEC)
                except queue.Empty:
                    if self._stopping():
                        return False
                    if time.monotonic() - since > self._timeout:
                        ended = DETAIL_TIMED_OUT
                    continue
                if event is None:
                    ended = DETAIL_CRASHED
                elif event.type == "error":
                    post(_StartFailed(event.message or "the checker failed", fatal=True))
                    return False
                elif event.type == "start" and event.hash == job.job.hash:
                    since = time.monotonic()
                    post(_Started(job))
                elif event.type == "result" and event.hash == job.job.hash:
                    verdicts = [
                        CheckVerdict(
                            job.job.hash, o.check, self._keys[o.check], o.passed, o.detail
                        )
                        for o in event.outcomes
                        if o.check in job.checks
                    ]
                    post(_Finished(job, verdicts))
                    break
            if ended:
                post(_Finished(job, self._failures(job, ended), restarted=True))
                return True
        return False

    def run(
        self,
        on_result: ResultCallback,
        on_progress: ProgressCallback | None = None,
    ) -> CheckRunResult:
        result = CheckRunResult()
        started = time.monotonic()
        total = len(self._work.jobs)
        request = CheckRequest(
            checks=self._checks(),
            texture_paths=self._textures,
            dark_level=visible_level(self._settings),
            dark_share=dark_share(self._settings),
            white_share=white_share(self._settings),
            white_run_sec=float(self._settings.whiteout_duration),
            faded_brightness=faded_brightness(self._settings),
            faded_contrast=faded_contrast(self._settings),
            faded_share=faded_share(self._settings),
        )
        todo: queue.SimpleQueue[CheckJob] = queue.SimpleQueue()
        for job in self._work.jobs:
            todo.put(job)
        events: queue.SimpleQueue[_LaneEvent] = queue.SimpleQueue()

        def report(current: Path | None) -> None:
            if on_progress is not None:
                on_progress(
                    CheckProgress(result.checked, total, current, time.monotonic() - started)
                )

        report(None)
        lanes = [
            threading.Thread(
                target=self._lane,
                args=(todo, events.put, request),
                name=f"cleave-check-lane-{index}",
                daemon=True,
            )
            for index in range(min(self._jobs, total))
        ]
        for lane in lanes:
            lane.start()
        alive = len(lanes)
        fatal = ""
        retired = ""
        try:
            while alive:
                try:
                    # A timeout keeps Ctrl+C working on Windows.
                    event = events.get(timeout=_POLL_SEC)
                except queue.Empty:
                    continue
                if isinstance(event, _LaneEnded):
                    alive -= 1
                elif isinstance(event, _Started):
                    report(Path(event.job.job.path))
                elif isinstance(event, _Finished):
                    result.checked += 1
                    if event.restarted:
                        result.restarts += 1
                    for verdict in event.verdicts:
                        if not verdict.passed:
                            result.failed[verdict.check_id] = (
                                result.failed.get(verdict.check_id, 0) + 1
                            )
                    on_result(event.job.job, event.verdicts)
                    report(None)
                elif event.fatal:
                    fatal = fatal or event.message
                    self._stop.set()
                else:
                    retired = retired or event.message
        finally:
            self._stop.set()
            for lane in lanes:
                lane.join()
        if fatal:
            raise CheckRunError(fatal)
        if not self.cancel.is_set() and result.checked < total:
            raise CheckRunError(retired or "the checker stopped before it finished")
        result.cancelled = self.cancel.is_set() and result.checked < total
        result.elapsed = time.monotonic() - started
        return result


def apply_to_library(
    library: PresetLibrary, results: Iterable[tuple[PresetJob, list[CheckVerdict]]]
) -> list[CheckVerdict]:
    """Store verdicts and blacklist failures; returns the new blacklist marks."""
    return library.apply_verdicts(
        (verdict, Path(job.path).name) for job, verdicts in results for verdict in verdicts
    )
