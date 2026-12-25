"""Tests for the measuring script's signals, formulas, and results file."""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "measure_preset_traits.py"
_SPEC = importlib.util.spec_from_file_location("measure_preset_traits", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
measure = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = measure
_SPEC.loader.exec_module(measure)


@pytest.mark.parametrize(("name", "seconds"), measure.SEQUENCE)
def test_every_segment_is_stereo_at_the_clip_rate(name: str, seconds: int) -> None:
    pcm = [measure.segment_pcm(name, seconds, f) for f in range(seconds * measure.CHECK_FPS)]
    assert {len(frame) for frame in pcm} == {2 * measure.SAMPLES}
    joined = np.concatenate(pcm)
    assert np.abs(joined).max() <= 1.0
    assert (np.abs(joined).max() == 0.0) == (name == "silence")


def test_kicks_and_hats_hit_twice_a_second() -> None:
    for name in ("kicks", "hats"):
        level = [
            float(np.abs(measure.segment_pcm(name, 6, f)).mean()) for f in range(30)
        ]
        assert level[0] > 5 * level[14]
        assert level[15] > 5 * level[14]


def test_colour_is_read_from_the_visible_area() -> None:
    rgb = np.zeros((90, 160, 3), dtype=np.float32)
    rgb[:30] = (0.0, 0.5, 1.0)
    meter = measure.ColourMeter()
    meter.feed(rgb, measure.frame_luma(rgb))
    traits = meter.traits()
    assert traits["saturation"] == pytest.approx(1.0)
    assert traits["hue"] == pytest.approx(210.0, abs=10.0)
    assert traits["hue_share"] == pytest.approx(1.0)
    assert measure.ColourMeter().traits()["hue"] is None


def test_only_results_of_this_measurement_count_as_done(tmp_path: Path) -> None:
    path = tmp_path / "traits.jsonl"
    rows = [
        {"version": measure.MEASURE_VERSION, "hash": "a", "fill": 0.5},
        {"version": measure.MEASURE_VERSION - 1, "hash": "b", "fill": 0.5},
    ]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    assert set(measure.read_results(path)) == {"a"}
    assert measure.read_results(tmp_path / "none.jsonl") == {}


def test_each_preset_is_measured_once_blacklisted_ones_included(tmp_path: Path) -> None:
    db = tmp_path / "cleave.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        """
        CREATE TABLE files (path TEXT, hash TEXT);
        CREATE TABLE favourites (hash TEXT);
        CREATE TABLE blacklist (hash TEXT);
        INSERT INTO files VALUES ('/a.milk', 'a'), ('/copy.milk', 'a'), ('/b.milk', 'b'), ('/c.milk', 'c');
        INSERT INTO favourites VALUES ('b');
        INSERT INTO blacklist VALUES ('c');
        """
    )
    conn.close()
    assert [j.hash for j in measure.library_jobs(db, favourites=False)] == ["a", "b", "c"]
    assert [j.hash for j in measure.library_jobs(db, favourites=True)] == ["b"]


def test_the_shipped_file_holds_every_trait_of_the_presets_measured(tmp_path: Path) -> None:
    row = {name: index / 10 for index, name in enumerate(measure.TRAITS)}
    results = {"b": {**row, "hue": None}, "a": row, "broken": {"error": "failed to load"}}
    path = tmp_path / "preset-traits.json"
    assert measure.write_shipped(results, path) == 2
    data = json.loads(path.read_text())
    assert data["version"] == measure.MEASURE_VERSION
    assert list(data["presets"]) == ["a", "b"]
    assert dict(zip(data["traits"], data["presets"]["a"])) == row
