"""Parent side of preset checks, shared by the editor and the CLI.

:func:`select_work` decides which presets need checking. :class:`CheckRun`
runs them through the checker child process, restarts it after a crash or a
hang, and hands each preset's verdicts to a callback as they arrive.
"""

from __future__ import annotations

import queue
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from cleave.paths import is_frozen
from cleave.preset_checks.checks import (
    CHECK_IDS,
    DETAIL_CRASHED,
    DETAIL_TIMED_OUT,
    PRESET_TIMEOUT_SEC,
    CheckId,
    cache_key,
)
from cleave.preset_checks.protocol import (
    CheckRequest,
    PresetJob,
    ProtocolError,
    WorkerEvent,
    decode_event,
    encode_request,
)
from cleave.preset_library import CheckVerdict, PresetLibrary

_POLL_SEC = 0.1
_KILL_WAIT_SEC = 2.0


class CheckRunError(RuntimeError):
    """The checker could not start (no OpenGL, no libprojectM, bad install)."""


def current_cache_keys(checks: Iterable[CheckId]) -> dict[CheckId, str]:
    from cleave.projectm import library_version_string

    version = library_version_string()
    return {check: cache_key(check, version) for check in checks}


@dataclass(frozen=True)
class CheckJob:
    """One preset to run, with the requested checks it still needs."""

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
    recheck: bool = False,
) -> ScanWork:
    """Presets in *paths* that need any of *checks*, one per content hash.

    Skips presets the user blacklisted, presets exempt from checks, and,
    unless *recheck*, presets with a current verdict for every check.
    """
    manual = library.manual_blacklist_hashes()
    exempt = library.check_exempt_hashes()
    stored = {
        check: (set() if recheck else set(library.stored_verdicts(check, cache_keys[check])))
        for check in checks
    }
    seen: set[str] = set()
    jobs: list[CheckJob] = []
    pending = {check: 0 for check in checks}
    for path in paths:
        digest = library.hash_of(path)
        if digest is None or digest in seen or digest in manual or digest in exempt:
            continue
        seen.add(digest)
        need = tuple(check for check in checks if digest not in stored[check])
        if not need:
            continue
        jobs.append(CheckJob(PresetJob(hash=digest, path=str(path)), need))
        for check in need:
            pending[check] += 1
    return ScanWork(jobs=tuple(jobs), pending=pending)


def worker_command() -> list[str]:
    if is_frozen():
        return [sys.executable, "check-presets", "--worker"]
    return [sys.executable, "-m", "cleave", "check-presets", "--worker"]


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
    """One checker process and a thread turning its stdout into events."""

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
        assert self.proc.stdin is not None
        try:
            self.proc.stdin.write(encode_request(request) + "\n")
            self.proc.stdin.close()
        except OSError:
            pass
        threading.Thread(target=self._read, name="cleave-check-reader", daemon=True).start()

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


class CheckRun:
    """Check *work* in the child process; blocking, cancellable from any thread."""

    def __init__(
        self,
        work: ScanWork,
        cache_keys: dict[CheckId, str],
        *,
        texture_paths: Sequence[str] = (),
        command: Sequence[str] | None = None,
        timeout_sec: float = PRESET_TIMEOUT_SEC,
    ) -> None:
        self._work = work
        self._keys = cache_keys
        self._textures = tuple(texture_paths)
        self._command = tuple(command or worker_command())
        self._timeout = timeout_sec
        self.cancel = threading.Event()

    def _checks(self) -> tuple[CheckId, ...]:
        wanted = {check for job in self._work.jobs for check in job.checks}
        return tuple(check for check in CHECK_IDS if check in wanted)

    def run(
        self,
        on_result: ResultCallback,
        on_progress: ProgressCallback | None = None,
    ) -> CheckRunResult:
        result = CheckRunResult()
        started = time.monotonic()
        jobs = list(self._work.jobs)
        by_hash = {job.job.hash: job for job in jobs}
        checks = self._checks()
        total = len(jobs)
        position = 0

        def report(current: Path | None) -> None:
            if on_progress is not None:
                on_progress(
                    CheckProgress(result.checked, total, current, time.monotonic() - started)
                )

        def deliver(job: CheckJob, verdicts: list[CheckVerdict]) -> None:
            result.checked += 1
            for verdict in verdicts:
                if not verdict.passed:
                    result.failed[verdict.check_id] = result.failed.get(verdict.check_id, 0) + 1
            on_result(job.job, verdicts)

        def failures(job: CheckJob, detail: str) -> list[CheckVerdict]:
            return [
                CheckVerdict(job.job.hash, check, self._keys[check], False, detail)
                for check in job.checks
            ]

        report(None)
        while position < total and not self.cancel.is_set():
            remaining = jobs[position:]
            request = CheckRequest(
                presets=tuple(job.job for job in remaining),
                checks=checks,
                texture_paths=self._textures,
            )
            try:
                child = _Child(self._command, request)
            except OSError as exc:
                raise CheckRunError(f"could not start the checker: {exc}") from exc
            child_start = position
            current: CheckJob | None = None
            ready = False
            last_event = time.monotonic()
            current_since = last_event
            ended = ""
            try:
                while not self.cancel.is_set():
                    try:
                        event = child.events.get(timeout=_POLL_SEC)
                    except queue.Empty:
                        now = time.monotonic()
                        if current is not None and now - current_since > self._timeout:
                            ended = DETAIL_TIMED_OUT
                            break
                        if current is None and now - last_event > self._timeout:
                            ended = DETAIL_TIMED_OUT
                            break
                        continue
                    last_event = time.monotonic()
                    if event is None:
                        ended = DETAIL_CRASHED
                        break
                    if event.type == "error":
                        raise CheckRunError(event.message or "the checker failed")
                    if event.type == "ready":
                        ready = True
                    elif event.type == "start":
                        current = by_hash.get(event.hash)
                        current_since = last_event
                        if current is not None:
                            report(Path(current.job.path))
                    elif event.type == "result":
                        job = by_hash.get(event.hash)
                        if job is None:
                            continue
                        verdicts = [
                            CheckVerdict(
                                job.job.hash, o.check, self._keys[o.check], o.passed, o.detail
                            )
                            for o in event.outcomes
                            if o.check in job.checks
                        ]
                        deliver(job, verdicts)
                        position += 1
                        current = None
                        report(None)
                    elif event.type == "done":
                        break
            finally:
                child.kill()
            if self.cancel.is_set():
                break
            if not ended:
                break
            if current is None:
                if not ready or position == child_start:
                    raise CheckRunError("the checker stopped before it started")
                # Exited between presets: carry on from the next one.
                result.restarts += 1
                continue
            deliver(current, failures(current, ended))
            position += 1
            result.restarts += 1
            report(None)
        result.cancelled = self.cancel.is_set() and position < total
        result.elapsed = time.monotonic() - started
        return result


def apply_to_library(
    library: PresetLibrary, results: Iterable[tuple[PresetJob, list[CheckVerdict]]]
) -> list[CheckVerdict]:
    """Store verdicts and blacklist failures; returns the new blacklist marks."""
    return library.apply_verdicts(
        (verdict, Path(job.path).name) for job, verdicts in results for verdict in verdicts
    )
