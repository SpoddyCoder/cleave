"""OpenGL integration: GPU section times come back without waiting."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pygame = pytest.importorskip("pygame")
from OpenGL.GL import GL_COLOR_BUFFER_BIT, glClear, glFinish  # noqa: E402

from cleave import gl_timer  # noqa: E402
from cleave.gl_timer import MAX_FRAMES_IN_FLIGHT, GpuTimer  # noqa: E402

_REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def timer():
    pygame.init()
    pygame.display.set_mode((64, 64), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    timer = GpuTimer(sample_every=1)
    try:
        if not gl_timer._timestamps_supported():
            pytest.skip("no timestamp queries")
        yield timer
    finally:
        timer.reset()
        pygame.quit()


def _nested_frame(timer: GpuTimer) -> None:
    timer.begin("composite")
    glClear(GL_COLOR_BUFFER_BIT)
    timer.begin("mixer_meters")
    glClear(GL_COLOR_BUFFER_BIT)
    timer.end()
    timer.end()


def _print_real_times() -> None:
    """Time one frame and print it as JSON. Run in a process of its own."""
    pygame.init()
    pygame.display.set_mode((64, 64), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    timer = GpuTimer(sample_every=1)
    _nested_frame(timer)
    glFinish()
    print(json.dumps(timer.end_frame()))
    timer.reset()
    pygame.quit()


def test_a_finished_frame_reports_every_section() -> None:
    """Real timestamps, from Mesa's software driver where there is Mesa.

    Its D3D12 driver (WSL) has a clock that never moves. Mesa picks a driver
    once per process, so this needs its own. Other drivers ignore the variable.
    """
    code = f"from {__name__} import _print_real_times; _print_real_times()"
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=_REPO_ROOT,
        env={**os.environ, "GALLIUM_DRIVER": "llvmpipe"},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    (times,) = json.loads(result.stdout.splitlines()[-1])
    assert set(times) == {"composite", "mixer_meters"}
    assert all(ms >= 0.0 for ms in times.values())


def test_nested_time_is_not_counted_twice(timer, monkeypatch) -> None:
    clock = iter(range(1000))
    stamps: dict[int, int] = {}
    stamp = timer._stamp

    def ticking() -> int:
        query = stamp()
        stamps[query] = next(clock) * 1_000_000
        return query

    monkeypatch.setattr(timer, "_stamp", ticking)
    monkeypatch.setattr(gl_timer, "_query_ns", stamps.__getitem__)
    _nested_frame(timer)
    glFinish()
    assert timer.end_frame() == [{"composite": 2.0, "mixer_meters": 1.0}]


def test_unfinished_frames_are_skipped_not_waited_for(timer, monkeypatch) -> None:
    monkeypatch.setattr(gl_timer, "_query_ready", lambda _query: False)
    for _ in range(MAX_FRAMES_IN_FLIGHT + 3):
        _nested_frame(timer)
        assert timer.end_frame() == []
    assert len(timer._in_flight) == MAX_FRAMES_IN_FLIGHT

    monkeypatch.undo()
    clock = iter(range(1000))
    monkeypatch.setattr(gl_timer, "_query_ns", lambda _query: next(clock))
    glFinish()
    assert len(timer.end_frame()) == MAX_FRAMES_IN_FLIGHT


def test_queries_are_reused(timer: GpuTimer) -> None:
    for _ in range(40):
        _nested_frame(timer)
        glFinish()
        timer.end_frame()
    assert len(timer._all) == gl_timer._QUERY_BATCH


def test_a_clock_that_never_advances_reports_nothing(timer, monkeypatch) -> None:
    monkeypatch.setattr(gl_timer, "_query_ns", lambda _query: 1_798_061_876)
    _nested_frame(timer)
    glFinish()
    assert timer.end_frame() == []


def test_only_one_frame_in_every_few_is_timed(monkeypatch, timer) -> None:
    clock = iter(range(1000))
    monkeypatch.setattr(gl_timer, "_query_ns", lambda _query: next(clock))
    sampled = GpuTimer(sample_every=3)
    finished = 0
    for _ in range(9):
        _nested_frame(sampled)
        glFinish()
        finished += len(sampled.end_frame())
    sampled.reset()
    assert finished == 3
