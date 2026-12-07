"""Vet on pick: check presets as Populate list, Generate, or a new project picks them.

Picked presets without a current verdict go to one checker run. Failures are
blacklisted and swapped for fresh picks from the same pool, and the swaps
are checked in the next round, up to :data:`VET_ROUNDS` rounds. A failure
with nothing left to swap in is dropped, so the list comes out shorter.

:class:`VetSession` is driven one round at a time, so the editor can run each
round's checks on a worker thread and apply them on the main thread;
:func:`vet_blocking` drives it in one go for the CLI and the loading screen.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from cleave.config_schema.preset_screening import ScreeningSettings
from cleave.preset_screening.checks import CHECK_IDS, CheckId, count_phrase
from cleave.preset_screening.scan import ScanWork, select_work
from cleave.preset_library import CheckVerdict, PresetLibrary

VET_ROUNDS = 5

REVIEW_HINT = "review them in preset curation mode"


@dataclass(frozen=True)
class Pick:
    """A picked preset and the pool a replacement may come from."""

    source: Path
    pool: tuple[Path, ...] = ()


def vetted_checks(settings: ScreeningSettings) -> tuple[CheckId, ...]:
    """The checks each vet setting turns on."""
    wanted = {
        "load_error": settings.vet_load_errors,
        "compile_error": settings.vet_compile_errors,
        "shader_error": settings.vet_shader_errors,
        "missing_texture": settings.vet_missing_textures,
        "too_dark": settings.vet_too_dark,
        "whiteout": settings.vet_whiteout,
        "faded": settings.vet_faded,
    }
    return tuple(check for check in CHECK_IDS if wanted.get(check))


@dataclass
class VetResult:
    aligned: list[Path | None]
    """One entry per pick, in order; None where a failure had no replacement."""
    failed: dict[CheckId, int] = field(default_factory=dict)
    dropped: int = 0
    cancelled: bool = False

    @property
    def picks(self) -> list[Path]:
        return [path for path in self.aligned if path is not None]

    @property
    def failed_total(self) -> int:
        return sum(self.failed.values())


def vet_notification(result: VetResult) -> str | None:
    """Such as ``Replaced 3 presets that failed checks (3 load errors); review
    them in preset curation mode``; None when nothing failed."""
    total = result.failed_total
    if not total:
        return None
    reasons = ", ".join(
        count_phrase(check, result.failed[check]) for check in CHECK_IDS if result.failed.get(check)
    )
    replaced = total - result.dropped
    noun = "preset" if replaced == 1 else "presets"
    text = f"Replaced {replaced:,} {noun} that failed screening ({reasons})"
    if result.dropped:
        text += f"; {result.dropped:,} had no replacement, so the list is shorter"
    return f"{text}; {REVIEW_HINT}"


class VetSession:
    """Checks a list of picks round by round. See the module docstring."""

    def __init__(
        self,
        picks: Sequence[Pick],
        library: PresetLibrary,
        checks: Sequence[CheckId],
        cache_keys: dict[CheckId, str],
        *,
        rng: random.Random | None = None,
        rounds: int = VET_ROUNDS,
    ) -> None:
        self._library = library
        self._checks = tuple(checks)
        self._keys = cache_keys
        self._rng = rng or random.Random()
        self._rounds = rounds
        self._round = 0
        self._current: list[Path | None] = [pick.source for pick in picks]
        self._pools = [pick.pool for pick in picks]
        self._failed_hashes: set[str] = set()
        self._result = VetResult(aligned=[])

    def batch(self) -> ScanWork | None:
        """Presets to check this round, or None when vetting is done."""
        if not self._checks or self._round >= self._rounds:
            return None
        work = select_work(
            self._library,
            [path for path in self._current if path is not None],
            self._checks,
            self._keys,
        )
        return work if work.jobs else None

    def take(self, verdicts: Sequence[CheckVerdict], names: dict[str, str]) -> None:
        """Store a round's verdicts, blacklist failures, and swap them out.

        *names* maps each hash to its file name, for the blacklist.
        """
        self._library.apply_verdicts((v, names.get(v.hash, v.hash)) for v in verdicts)
        failed_now: dict[str, CheckId] = {}
        for verdict in verdicts:
            if not verdict.passed and not self._library.is_check_exempt_hash(verdict.hash):
                failed_now.setdefault(verdict.hash, verdict.check_id)
        self._failed_hashes.update(failed_now)
        last = self._round + 1 >= self._rounds
        taken = {
            self._library.hash_of(path) for path in self._current if path is not None
        }
        for index, path in enumerate(self._current):
            if path is None:
                continue
            digest = self._library.hash_of(path)
            if digest not in failed_now:
                continue
            check = failed_now[digest]
            self._result.failed[check] = self._result.failed.get(check, 0) + 1
            swap = None if last else self._replacement(self._pools[index], taken)
            if swap is None:
                self._current[index] = None
                self._result.dropped += 1
                continue
            taken.add(self._library.hash_of(swap))
            self._current[index] = swap
        self._round += 1

    def _replacement(self, pool: Sequence[Path], taken: set[str | None]) -> Path | None:
        candidates = []
        spares = []
        for path in pool:
            digest = self._library.hash_of(path)
            if digest is None or digest in self._failed_hashes:
                continue
            if self._library.is_blacklisted(path):
                continue
            spares.append(path)
            if digest not in taken:
                candidates.append(path)
        choices = candidates or spares
        return self._rng.choice(choices) if choices else None

    def result(self, *, cancelled: bool = False) -> VetResult:
        self._result.aligned = list(self._current)
        self._result.cancelled = cancelled
        return self._result


RunRound = Callable[[ScanWork], list[CheckVerdict]]


def vet_blocking(session: VetSession, run_round: RunRound) -> VetResult:
    """Drive *session* to the end, running each round with *run_round*."""
    while True:
        work = session.batch()
        if work is None:
            return session.result()
        verdicts = run_round(work)
        names = {job.job.hash: Path(job.job.path).name for job in work.jobs}
        session.take(verdicts, names)
