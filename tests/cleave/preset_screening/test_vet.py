"""Tests for vet on pick: swapping failed picks for fresh ones from their pool."""

from __future__ import annotations

from dataclasses import replace

import random
import sys
import time
from pathlib import Path

from cleave.config_schema.preset_screening import ScreeningSettings
from cleave.preset_screening.scan import ScanWork
from cleave.preset_screening.vet import (
    Pick,
    VetResult,
    VetSession,
    vet_notification,
    vetted_checks,
)
from cleave.preset_library import CheckVerdict, PresetLibrary, preset_hash
from cleave.viz import pick_vet_controls
from cleave.viz.modal import ModalHost
from cleave.viz.pick_vet_controls import PickVetController

KEYS = {"load_error": "k"}
FAKE = [sys.executable, str(Path(__file__).with_name("fake_worker.py"))]


ALL_OFF = ScreeningSettings(
    vet_load_errors=False,
    vet_compile_errors=False,
    vet_shader_errors=False,
    vet_missing_textures=False,
    vet_too_dark=False,
    vet_whiteout=False,
    vet_faded=False,
)


def _library(tmp_path: Path, *names: str) -> tuple[PresetLibrary, dict[str, Path]]:
    root = tmp_path / "presets"
    root.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name in names:
        path = root / name
        path.write_text(name, encoding="utf-8")
        paths[name] = path.resolve()
    library = PresetLibrary.in_memory()
    library.index(root)
    return library, paths


def vet_blocking(session: VetSession, run_round) -> VetResult:
    """Drive *session* to the end, running each round with *run_round*."""
    while True:
        work = session.batch()
        if work is None:
            return session.result()
        verdicts = run_round(work)
        names = {job.job.hash: Path(job.job.path).name for job in work.jobs}
        session.take(verdicts, names)


class _Runner:
    """Fails presets whose name starts with ``bad``; records what it ran."""

    def __init__(self) -> None:
        self.ran: list[str] = []

    def __call__(self, work: ScanWork) -> list[CheckVerdict]:
        out = []
        for job in work.jobs:
            name = Path(job.job.path).name
            self.ran.append(name)
            out.append(
                CheckVerdict(job.job.hash, "load_error", "k", not name.startswith("bad"), "x")
            )
        return out


def test_failures_are_swapped_from_the_pool_and_blacklisted(tmp_path: Path) -> None:
    library, p = _library(tmp_path, "bad1.milk", "good1.milk", "good2.milk", "good3.milk")
    pool = tuple(p.values())
    picks = [Pick(p["bad1.milk"], pool), Pick(p["good1.milk"], pool)]
    runner = _Runner()
    result = vet_blocking(
        VetSession(picks, library, ("load_error",), KEYS, rng=random.Random(1)), runner
    )
    assert len(result.picks) == 2
    assert p["bad1.milk"] not in result.picks
    assert p["good1.milk"] in result.picks
    assert result.failed == {"load_error": 1} and result.dropped == 0
    assert library.blacklist_reason(p["bad1.milk"]) == ("load_error", "x")
    assert vet_notification(result) == (
        "Replaced 1 preset that failed screening (1 load error); "
        "review them in preset curation mode"
    )


def test_an_exhausted_pool_keeps_the_shorter_list(tmp_path: Path) -> None:
    library, p = _library(tmp_path, "bad1.milk", "bad2.milk", "good.milk")
    pool = tuple(p.values())
    picks = [Pick(p["bad1.milk"], pool), Pick(p["good.milk"], (p["good.milk"],))]
    picks[0] = Pick(p["bad1.milk"], (p["bad1.milk"], p["bad2.milk"]))
    result = vet_blocking(VetSession(picks, library, ("load_error",), KEYS), _Runner())
    assert result.aligned == [None, p["good.milk"]]
    assert result.failed == {"load_error": 2}
    assert result.dropped == 1
    assert "had no replacement" in (vet_notification(result) or "")


def test_cached_passes_are_not_run_again(tmp_path: Path) -> None:
    library, p = _library(tmp_path, "a.milk", "b.milk")
    library.apply_verdicts(
        [(CheckVerdict(preset_hash(p["a.milk"]), "load_error", "k", True), "a.milk")]
    )
    runner = _Runner()
    picks = [Pick(p["a.milk"]), Pick(p["b.milk"])]
    result = vet_blocking(VetSession(picks, library, ("load_error",), KEYS), runner)
    assert runner.ran == ["b.milk"]
    assert result.picks == [p["a.milk"], p["b.milk"]]
    assert vet_notification(result) is None


def test_each_setting_gates_its_check() -> None:
    assert vetted_checks(ALL_OFF) == ()
    assert vetted_checks(replace(ALL_OFF, vet_load_errors=True)) == ("load_error",)
    assert vetted_checks(replace(ALL_OFF, vet_compile_errors=True)) == ("compile_error",)
    assert vetted_checks(replace(ALL_OFF, vet_too_dark=True)) == ("too_dark",)
    assert vetted_checks(replace(ALL_OFF, vet_whiteout=True)) == ("whiteout",)
    assert vetted_checks(replace(ALL_OFF, vet_faded=True)) == ("faded",)


def test_editor_vetter_answers_at_once_when_off_and_runs_the_child_when_on(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(pick_vet_controls, "current_cache_keys", lambda c, _s, _t=(): {x: "k" for x in ("load_error", *c)})
    library, p = _library(tmp_path, "bad.milk", "good.milk", "spare.milk")
    pool = tuple(p.values())
    settings = ALL_OFF
    modal = ModalHost()
    vetter = PickVetController(
        library, modal, settings=lambda: settings, texture_paths=(), command=FAKE
    )
    got: list[VetResult] = []
    picks = [Pick(p["bad.milk"], pool), Pick(p["good.milk"], pool)]

    vetter.vet(picks, got.append)
    assert got and got[0].picks == [p["bad.milk"], p["good.milk"]]
    assert not vetter.busy

    settings = replace(ALL_OFF, vet_load_errors=True)
    got.clear()
    vetter.vet(picks, got.append)
    assert vetter.busy and modal.active
    deadline = time.monotonic() + 10
    while vetter.busy:
        assert time.monotonic() < deadline
        vetter.tick()
        time.sleep(0.005)
    assert not modal.active
    assert got[0].failed == {"load_error": 1}
    assert p["bad.milk"] not in got[0].picks and len(got[0].picks) == 2
    assert library.is_blacklisted(p["bad.milk"])
