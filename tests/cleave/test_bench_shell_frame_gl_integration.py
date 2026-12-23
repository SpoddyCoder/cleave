"""scripts/bench_shell_frame.py still runs against the current shell."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("pygame")

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "bench_shell_frame.py"


def test_benchmark_runs(capsys: pytest.CaptureFixture[str]) -> None:
    spec = importlib.util.spec_from_file_location("bench_shell_frame", _SCRIPT)
    assert spec is not None and spec.loader is not None
    bench = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bench)
    argv = ["--frames", "2", "--warmup", "1", "--size", "1280x720"]
    argv += ["--preset-list", "3", "--folder-presets", "5"]
    assert bench.main([*argv, "--page", "layer:layer_1:preset_list"]) == 0
    assert "ImGui build" in capsys.readouterr().out
