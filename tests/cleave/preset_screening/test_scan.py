"""Tests for picking presets to check and running the checker child."""

from __future__ import annotations

import sys
import threading
from pathlib import Path

import pytest

from cleave.config_schema.preset_screening import ScreeningSettings
from cleave.preset_screening.checks import DETAIL_CRASHED, DETAIL_TIMED_OUT
from cleave.preset_screening.scan import (
    CheckRun,
    CheckRunError,
    apply_to_library,
    select_work,
)
from cleave.preset_library import CheckVerdict, PresetLibrary, preset_hash

FAKE = [sys.executable, str(Path(__file__).with_name("fake_worker.py"))]
KEYS = {
    "load_error": "k1",
    "compile_error": "c1",
    "shader_error": "s1",
    "missing_texture": "t1",
    "too_dark": "d1",
}


def _library(tmp_path: Path, *names: str) -> tuple[PresetLibrary, list[Path]]:
    root = tmp_path / "presets"
    root.mkdir(parents=True, exist_ok=True)
    paths = []
    for name in names:
        path = root / name
        path.write_text(name, encoding="utf-8")
        paths.append(path.resolve())
    library = PresetLibrary.in_memory()
    library.index(root)
    return library, paths


def test_select_work_skips_manual_exempt_cached_and_duplicates(tmp_path: Path) -> None:
    library, (a, b, c, d, e) = _library(tmp_path, "a.milk", "b.milk", "c.milk", "d.milk", "e.milk")
    library.set_blacklisted(a, True)
    library.set_blacklisted(b, True, reason="load_error")
    library.set_blacklisted(b, False)
    library.apply_verdicts([(CheckVerdict(preset_hash(c), "load_error", "k1", True), "c.milk")])
    dup = tmp_path / "presets" / "sub" / "e-copy.milk"
    dup.parent.mkdir()
    dup.write_text("e.milk", encoding="utf-8")

    work = select_work(library, (a, b, c, d, e, dup.resolve()), ("load_error",), KEYS)
    assert [job.job.path for job in work.jobs] == [str(d), str(e)]
    assert work.pending == {"load_error": 2}

    stale = select_work(library, (c,), ("load_error",), {"load_error": "k2"})
    assert stale.total == 1
    rescreened = select_work(library, (a, b, c), ("load_error",), KEYS, rescreen=True)
    assert [job.job.path for job in rescreened.jobs] == [str(c)]


def _run(library: PresetLibrary, paths: list[Path], **kwargs):
    work = select_work(library, paths, ("load_error",), KEYS)
    run = CheckRun(work, KEYS, command=FAKE, **kwargs)
    got: list[tuple[str, CheckVerdict]] = []

    def on_result(job, verdicts) -> None:
        got.extend((Path(job.path).name, v) for v in verdicts)
        apply_to_library(library, [(job, verdicts)])

    return run, run.run(on_result), got


@pytest.mark.parametrize("jobs", [1, 2])
def test_a_crash_and_a_hang_fail_and_the_scan_carries_on(tmp_path: Path, jobs: int) -> None:
    library, paths = _library(
        tmp_path, "a.milk", "bad.milk", "crash.milk", "hang.milk", "z.milk"
    )
    _, result, got = _run(library, paths, timeout_sec=0.5, jobs=jobs)

    by_name = {name: v for name, v in got}
    assert set(by_name) == {"a.milk", "bad.milk", "crash.milk", "hang.milk", "z.milk"}
    assert by_name["a.milk"].passed and by_name["z.milk"].passed
    assert by_name["crash.milk"].detail == DETAIL_CRASHED
    assert by_name["hang.milk"].detail == DETAIL_TIMED_OUT
    assert result.checked == 5
    assert result.failed == {"load_error": 3}
    assert result.restarts == 2
    assert library.blacklist_reason(paths[2]) == ("load_error", DETAIL_CRASHED)
    assert not library.is_blacklisted(paths[0])


@pytest.mark.parametrize("jobs", [1, 3])
def test_cancel_keeps_finished_verdicts(tmp_path: Path, jobs: int) -> None:
    library, paths = _library(tmp_path, *(f"slow{i}.milk" for i in range(12)))
    work = select_work(library, paths, ("load_error",), KEYS)
    run = CheckRun(work, KEYS, command=FAKE, jobs=jobs)
    done: list[str] = []

    def on_result(job, verdicts) -> None:
        apply_to_library(library, [(job, verdicts)])
        done.append(job.hash)
        if len(done) == 2:
            threading.Timer(0.05, run.cancel.set).start()

    result = run.run(on_result)
    assert result.cancelled
    assert 2 <= result.checked < 12
    left = select_work(library, paths, ("load_error",), KEYS)
    assert left.total == 12 - result.checked


def test_parallel_checkers_check_each_preset_once(tmp_path: Path) -> None:
    names = [f"slow{i}.milk" for i in range(6)] + [f"p{i}.milk" for i in range(5)] + ["bad.milk"]
    library, paths = _library(tmp_path, *names)
    _, result, got = _run(library, paths, jobs=3)

    assert sorted(name for name, _ in got) == sorted(names)
    assert result.checked == 12
    assert result.failed == {"load_error": 1}
    assert result.restarts == 0
    assert select_work(library, paths, ("load_error",), KEYS).total == 0


def test_parallel_checkers_are_faster_than_one(tmp_path: Path) -> None:
    library, paths = _library(tmp_path, *(f"slow{i}.milk" for i in range(6)))
    _, one, _ = _run(library, paths, jobs=1)
    library, paths = _library(tmp_path / "again", *(f"slow{i}.milk" for i in range(6)))
    _, three, _ = _run(library, paths, jobs=3)
    # Six 0.3 s presets: about 1.8 s on one checker, about 0.6 s on three.
    assert three.elapsed < one.elapsed * 0.75


@pytest.mark.parametrize("jobs", [1, 2])
def test_a_checker_that_cannot_start_raises(tmp_path: Path, jobs: int) -> None:
    library, paths = _library(tmp_path, "a.milk", "b.milk")
    work = select_work(library, paths, ("load_error",), KEYS)
    run = CheckRun(work, KEYS, command=[sys.executable, "-c", "pass"], jobs=jobs)
    with pytest.raises(CheckRunError):
        run.run(lambda job, verdicts: None)


def test_a_dark_job_carries_the_load_check_until_it_is_current(tmp_path: Path) -> None:
    library, (a, b, c) = _library(tmp_path, "a.milk", "b.milk", "c.milk")
    library.apply_verdicts(
        [
            (CheckVerdict(preset_hash(b), "load_error", "k1", True), "b.milk"),
            (CheckVerdict(preset_hash(c), "load_error", "k1", False, "parse error"), "c.milk"),
        ]
    )
    work = select_work(library, (a, b, c), ("too_dark",), KEYS)
    # c failed to load, so the dark check skips it; b's load verdict is current.
    assert [(Path(job.job.path).name, job.checks) for job in work.jobs] == [
        ("a.milk", ("load_error", "too_dark")),
        ("b.milk", ("too_dark",)),
    ]
    assert work.pending == {"too_dark": 2}


def test_a_dark_run_files_load_failures_and_crashes_as_load_errors(tmp_path: Path) -> None:
    library, paths = _library(tmp_path, "a.milk", "bad.milk", "crash.milk", "dark.milk")
    work = select_work(library, paths, ("too_dark",), KEYS)
    run = CheckRun(
        work, KEYS, command=FAKE, jobs=1, settings=ScreeningSettings(dark_level="dim")
    )
    got: dict[str, list[CheckVerdict]] = {}

    def on_result(job, verdicts) -> None:
        got[Path(job.path).name] = verdicts
        apply_to_library(library, [(job, verdicts)])

    result = run.run(on_result)
    assert result.failed == {"load_error": 2, "too_dark": 1}
    assert [v.check_id for v in got["crash.milk"]] == ["load_error"]
    assert library.blacklist_reason(paths[1]) == ("load_error", "parse error")
    assert library.blacklist_reason(paths[2]) == ("load_error", DETAIL_CRASHED)
    assert library.blacklist_reason(paths[3]) == ("too_dark", "level 0.25")
    assert not library.is_blacklisted(paths[0])
    # Nothing left: the failed loads are skipped by the dark check from now on.
    assert select_work(library, paths, ("too_dark",), KEYS).total == 0


def test_a_dark_pass_lifts_a_too_dark_mark(tmp_path: Path) -> None:
    library, (a,) = _library(tmp_path, "a.milk")
    digest = preset_hash(a)
    library.apply_verdicts([(CheckVerdict(digest, "too_dark", "d1", False, "dim"), "a.milk")])
    assert library.blacklist_reason(a) == ("too_dark", "dim")
    library.apply_verdicts([(CheckVerdict(digest, "too_dark", "d2", True), "a.milk")])
    assert not library.is_blacklisted(a)
    assert not library.is_check_exempt(a)


def test_a_compile_job_carries_the_load_check_and_skips_failed_loads(tmp_path: Path) -> None:
    library, (a, b, c) = _library(tmp_path, "a.milk", "b.milk", "c.milk")
    library.apply_verdicts(
        [
            (CheckVerdict(preset_hash(b), "load_error", "k1", True), "b.milk"),
            (CheckVerdict(preset_hash(c), "load_error", "k1", False, "parse error"), "c.milk"),
        ]
    )
    work = select_work(library, (a, b, c), ("compile_error",), KEYS)
    assert [(Path(job.job.path).name, job.checks) for job in work.jobs] == [
        ("a.milk", ("load_error", "compile_error")),
        ("b.milk", ("compile_error",)),
    ]
    assert work.pending == {"compile_error": 2}


def test_a_compile_run_files_crashes_as_load_errors(tmp_path: Path) -> None:
    library, paths = _library(tmp_path, "a.milk", "broken.milk", "crash.milk")
    work = select_work(library, paths, ("compile_error",), KEYS)
    run = CheckRun(work, KEYS, command=FAKE, jobs=1)
    got: dict[str, list[CheckVerdict]] = {}

    def on_result(job, verdicts) -> None:
        got[Path(job.path).name] = verdicts
        apply_to_library(library, [(job, verdicts)])

    result = run.run(on_result)
    assert result.failed == {"compile_error": 1, "load_error": 1}
    assert [v.check_id for v in got["crash.milk"]] == ["load_error"]
    assert library.blacklist_reason(paths[1])[0] == "compile_error"
    assert library.blacklist_reason(paths[2]) == ("load_error", DETAIL_CRASHED)
    assert not library.is_blacklisted(paths[0])


def test_shader_and_texture_runs_blacklist_with_their_own_reasons(tmp_path: Path) -> None:
    library, paths = _library(tmp_path, "a.milk", "shader.milk", "notex.milk", "bad.milk")
    checks = ("shader_error", "missing_texture")
    work = select_work(library, paths, checks, KEYS)
    assert all(job.checks == ("load_error", *checks) for job in work.jobs)
    run = CheckRun(work, KEYS, command=FAKE, jobs=1)
    result = run.run(lambda job, verdicts: apply_to_library(library, [(job, verdicts)]))
    assert result.failed == {"shader_error": 1, "missing_texture": 1, "load_error": 1}
    assert library.blacklist_reason(paths[1])[0] == "shader_error"
    assert library.blacklist_reason(paths[2])[0] == "missing_texture"
    assert library.blacklist_reason(paths[3])[0] == "load_error"
    assert not library.is_blacklisted(paths[0])
