"""Tests for cleave.analyse."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from cleave.analyse import run_analyse
from cleave.signals import load_signals
from cleave.stems import FOUR_STEM_NAMES, stems_dir
from cleave.project import write_manifest


def _stub_signal(length: int = 4) -> tuple[np.ndarray, np.ndarray]:
    values = np.linspace(0.0, 1.0, length, dtype=np.float64)
    times = np.arange(length, dtype=np.float64) * 0.01
    return values, times


def _stub_bass() -> dict[str, tuple[np.ndarray, np.ndarray]]:
    signal = _stub_signal()
    return {"rms": signal, "sub_bass": signal, "mid_bass": signal}


def _stub_vocals() -> dict[str, tuple[np.ndarray, np.ndarray]]:
    values, times = _stub_signal()
    return {"rms": (values, times), "pitch_hz": (values, times)}


def _stub_other() -> dict[str, tuple[np.ndarray, np.ndarray]]:
    signal = _stub_signal()
    return {"spectral_centroid": signal, "rms": signal}


def _write_project(project: Path) -> None:
    project.mkdir()
    stem_root = stems_dir(project)
    stem_root.mkdir(parents=True, exist_ok=True)
    for name in FOUR_STEM_NAMES:
        (stem_root / f"{name}.wav").write_bytes(b"wav")
    mix = project / "mix.wav"
    mix.write_bytes(b"wav")
    write_manifest(
        project,
        slug="test-project",
        mix_filename="mix.wav",
        original_path=mix,
        demucs_model="htdemucs",
    )


@patch("cleave.analyse.extract_mix_rms", return_value=_stub_signal())
@patch("cleave.analyse.extract_mix_onset", return_value=_stub_signal())
@patch("cleave.analyse.extract_other", return_value=_stub_other())
@patch("cleave.analyse.extract_vocals", return_value=_stub_vocals())
@patch("cleave.analyse.extract_bass", return_value=_stub_bass())
@patch(
    "cleave.analyse.extract_beats_downbeats",
    return_value=(np.array([0.5, 1.0, 1.5]), np.array([0.5, 1.5])),
)
@patch("cleave.analyse.extract_drums_onset", return_value=_stub_signal())
@patch("cleave.analyse._stem_duration_sec", return_value=1.0)
def test_run_analyse_writes_version_4_full_mix(
    _duration: object,
    _drums: object,
    beats_downbeats: object,
    _bass: object,
    _vocals: object,
    _other: object,
    _mix_onset: object,
    _mix_rms: object,
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    _write_project(project)

    signals_path = run_analyse(project)
    data = json.loads(signals_path.read_text(encoding="utf-8"))

    assert data["version"] == 4
    assert data["beat_detection_stem"] == "full_mix"
    assert "mix_onset_strength" not in data["drums"]
    assert set(data["full_mix"]) == {"onset_strength", "rms"}
    assert set(data["other"]) == {"spectral_centroid", "rms"}
    assert len(data["full_mix"]["onset_strength"]) > 0
    assert len(data["full_mix"]["rms"]) > 0
    assert len(data["other"]["rms"]) > 0
    assert data["beat_times"] == [0.5, 1.0, 1.5]
    assert data["downbeat_times"] == [0.5, 1.5]
    beats_downbeats.assert_called_once_with(
        project / "mix.wav", on_progress=None
    )


@patch("cleave.analyse.extract_mix_rms", return_value=_stub_signal())
@patch("cleave.analyse.extract_mix_onset", return_value=_stub_signal())
@patch("cleave.analyse.extract_other", return_value=_stub_other())
@patch("cleave.analyse.extract_vocals", return_value=_stub_vocals())
@patch("cleave.analyse.extract_bass", return_value=_stub_bass())
@patch(
    "cleave.analyse.extract_beats_downbeats",
    return_value=(np.array([0.5, 1.0]), np.array([0.5])),
)
@patch("cleave.analyse.extract_drums_onset", return_value=_stub_signal())
@patch("cleave.analyse._stem_duration_sec", return_value=1.0)
def test_run_analyse_uses_beat_detection_stem_path(
    _duration: object,
    _drums: object,
    beats_downbeats: object,
    _bass: object,
    _vocals: object,
    _other: object,
    _mix_onset: object,
    _mix_rms: object,
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    _write_project(project)

    signals_path = run_analyse(
        project, beat_detection_stem="drums"
    )
    data = json.loads(signals_path.read_text(encoding="utf-8"))

    assert data["beat_detection_stem"] == "drums"
    beats_downbeats.assert_called_once_with(
        stems_dir(project) / "drums.wav", on_progress=None
    )


@patch("cleave.analyse.extract_mix_rms", return_value=_stub_signal())
@patch("cleave.analyse.extract_mix_onset", return_value=_stub_signal())
@patch("cleave.analyse.extract_other", return_value=_stub_other())
@patch("cleave.analyse.extract_vocals", return_value=_stub_vocals())
@patch("cleave.analyse.extract_bass", return_value=_stub_bass())
@patch(
    "cleave.analyse.extract_beats_downbeats",
    return_value=(np.array([]), np.array([])),
)
@patch("cleave.analyse.extract_drums_onset", return_value=_stub_signal())
@patch("cleave.analyse._stem_duration_sec", return_value=1.0)
def test_run_analyse_empty_beats_warns_and_persists_empty(
    _duration: object,
    _drums: object,
    _beats_downbeats: object,
    _bass: object,
    _vocals: object,
    _other: object,
    _mix_onset: object,
    _mix_rms: object,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    project = tmp_path / "project"
    _write_project(project)

    signals_path = run_analyse(project)
    data = json.loads(signals_path.read_text(encoding="utf-8"))

    assert data["beat_times"] == []
    assert data["downbeat_times"] == []
    assert data["beat_detection_stem"] == "full_mix"
    out = capsys.readouterr().out
    assert "full-mix beat detection produced no useful data" in out
    assert "full-mix downbeat detection produced no useful data" in out


@patch("cleave.analyse.extract_mix_rms", return_value=_stub_signal())
@patch("cleave.analyse.extract_mix_onset", return_value=_stub_signal())
@patch("cleave.analyse.extract_other", return_value=_stub_other())
@patch("cleave.analyse.extract_vocals", return_value=_stub_vocals())
@patch("cleave.analyse.extract_bass", return_value=_stub_bass())
@patch(
    "cleave.analyse.extract_beats_downbeats",
    return_value=(np.array([0.5, 1.0, 1.5]), np.array([0.5, 1.5])),
)
@patch("cleave.analyse.extract_drums_onset", return_value=_stub_signal())
@patch("cleave.analyse._stem_duration_sec", return_value=1.0)
def test_run_analyse_reports_progress_fraction(
    _duration: object,
    _drums: object,
    _beats: object,
    _bass: object,
    _vocals: object,
    _other: object,
    _mix_onset: object,
    _mix_rms: object,
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    _write_project(project)

    reports: list[tuple[str, float | None]] = []

    def on_progress(message: str, fraction: float | None) -> None:
        reports.append((message, fraction))

    run_analyse(project, on_progress=on_progress)

    msg = "Extracting signals…"
    fracs = [f for m, f in reports if m == msg and f is not None]
    assert len(fracs) >= 2
    assert fracs[0] == 0.0
    assert fracs[-1] == 1.0
    assert all(isinstance(f, float) for f in fracs)
    assert all(a <= b for a, b in zip(fracs, fracs[1:]))


@patch(
    "cleave.extract._rms_envelope",
    return_value=(np.array([0.1, 0.2, 0.3]), np.array([0.0, 0.02, 0.04])),
)
@patch("cleave.extract._load", return_value=(np.zeros(22050), 44100.0))
def test_extract_mix_rms_returns_matching_lengths(
    _load: object,
    _rms: object,
    tmp_path: Path,
) -> None:
    from cleave.extract import extract_mix_rms

    path = tmp_path / "mix.wav"
    path.write_bytes(b"wav")
    values, times = extract_mix_rms(path)
    assert len(values) == len(times)
    assert len(values) > 0
    _load.assert_called_once_with(path)
    _rms.assert_called_once()


@patch("cleave.analyse.extract_mix_rms", return_value=_stub_signal())
@patch("cleave.analyse.extract_mix_onset", return_value=_stub_signal())
@patch("cleave.analyse.extract_other", return_value=_stub_other())
@patch("cleave.analyse.extract_vocals", return_value=_stub_vocals())
@patch("cleave.analyse.extract_bass", return_value=_stub_bass())
@patch(
    "cleave.analyse.extract_beats_downbeats",
    return_value=(np.array([0.5]), np.array([0.5])),
)
@patch("cleave.analyse.extract_drums_onset", return_value=_stub_signal())
@patch("cleave.analyse._stem_duration_sec", return_value=1.0)
def test_run_analyse_six_stem_project_writes_guitar_and_piano(
    _duration: object,
    _drums: object,
    _beats: object,
    _bass: object,
    _vocals: object,
    other: MagicMock,
    _mix_onset: object,
    _mix_rms: object,
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    _write_project(project)
    for name in ("guitar", "piano"):
        (stems_dir(project) / f"{name}.wav").write_bytes(b"wav")
    write_manifest(
        project,
        slug="test-project",
        mix_filename="mix.wav",
        original_path=project / "mix.wav",
        demucs_model="htdemucs_6s",
    )

    data = json.loads(run_analyse(project).read_text())

    for name in ("guitar", "piano", "other"):
        assert set(data[name]) == {"spectral_centroid", "rms"}
    assert [c.args[0].stem for c in other.call_args_list] == [
        "guitar",
        "piano",
        "other",
    ]
    load_signals(project)


@patch("cleave.analyse.extract_mix_rms", return_value=_stub_signal())
@patch("cleave.analyse.extract_mix_onset", return_value=_stub_signal())
@patch(
    "cleave.analyse.extract_beats_downbeats",
    return_value=(np.array([0.5]), np.array([0.5])),
)
@patch("cleave.analyse._stem_duration_sec", return_value=1.0)
def test_run_analyse_full_mix_project_writes_only_the_mix(
    _duration: MagicMock,
    _beats: MagicMock,
    _onset: MagicMock,
    _rms: MagicMock,
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "mix.wav").write_bytes(b"wav")
    write_manifest(
        project,
        slug="p",
        mix_filename="mix.wav",
        original_path=project / "mix.wav",
        demucs_model=None,
    )

    signals = load_signals(run_analyse(project))

    assert set(signals.stems) == {"full_mix"}
    assert signals.beat_times == (0.5,)
