"""Tests for Demucs separation and project layout."""

from __future__ import annotations

import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import yaml

from cleave.config import VIZ_CONFIG_FILENAME
from cleave.stems import FOUR_STEM_NAMES, stems_dir
from cleave.paths import model_cache_dir
from cleave.project import (
    PROJECT_FILENAME,
    load_manifest,
    rewrite_manifest_slug,
    write_manifest,
)
from cleave.model_weights import WeightDownloadError
from cleave.separate import (
    _decode_mix,
    _run_demucs,
    _save_stem_wav,
    _write_demucs_stems,
    BASS_LOWPASS_STOP_HZ,
    clean_stem,
    project_stems_complete,
    resolve_separate_target,
    run_separate,
    signals_complete,
    TORCHCODEC_AUDIO_IO_ERROR,
)


@pytest.fixture(autouse=True)
def _ffmpeg_on_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """Checkout ffmpeg lookup finds a binary whether or not the host has one.

    Demucs runs check ffmpeg before the weight download. Tests that need a
    specific path patch ``ffmpeg_executable`` or go frozen, which skips PATH.
    """
    monkeypatch.setattr("cleave.ffmpeg.shutil.which", lambda _name: "/usr/bin/ffmpeg")


def _write_stub_stems(project: Path) -> None:
    base = stems_dir(project)
    base.mkdir(parents=True, exist_ok=True)
    for name in FOUR_STEM_NAMES:
        (base / f"{name}.wav").write_bytes(b"wav")


@contextmanager
def _mock_demucs_writes_stems() -> Iterator[dict[str, MagicMock]]:
    """Stub the Demucs Python API so stem wavs are written without torchaudio."""
    model_obj = MagicMock()
    model_obj.sources = ["drums", "bass", "other", "vocals"]
    model_obj.audio_channels = 2
    model_obj.samplerate = 44100

    def fake_save_stem(_wav: object, dest: Path, _samplerate: int, *, name: str) -> None:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"wav")

    with (
        patch("cleave.separate.ensure_weight_files") as ensure,
        patch("torch.hub.set_dir") as set_dir,
        patch("torch.cuda.is_available", return_value=False),
        patch("cleave.separate._load_demucs_bag", return_value=model_obj) as load_bag,
        patch("cleave.separate._decode_mix", return_value=MagicMock()) as decode_mix,
        patch("demucs.apply.apply_model", return_value=[MagicMock()]),
        patch("cleave.separate._save_stem_wav", side_effect=fake_save_stem),
    ):
        yield {
            "ensure": ensure,
            "set_dir": set_dir,
            "load_bag": load_bag,
            "decode_mix": decode_mix,
            "model": model_obj,
        }


def test_project_stems_complete_false_when_missing(tmp_path: Path) -> None:
    project = tmp_path / "my-track"
    project.mkdir()
    assert project_stems_complete(project) is False


def test_project_stems_complete_true_when_all_present(tmp_path: Path) -> None:
    project = tmp_path / "my-track"
    project.mkdir()
    _write_stub_stems(project)
    assert project_stems_complete(project) is True


def test_signals_complete_false_when_missing(tmp_path: Path) -> None:
    project = tmp_path / "my-track"
    project.mkdir()
    assert signals_complete(project) is False


def test_signals_complete_true_when_current_version(tmp_path: Path) -> None:
    project = tmp_path / "my-track"
    project.mkdir()
    (project / "signals.json").write_text('{"version": 4}')
    assert signals_complete(project) is True


def test_signals_complete_false_when_stale_version(tmp_path: Path) -> None:
    project = tmp_path / "my-track"
    project.mkdir()
    (project / "signals.json").write_text('{"version": 2}')
    assert signals_complete(project) is False


def test_signals_complete_false_when_corrupt(tmp_path: Path) -> None:
    project = tmp_path / "my-track"
    project.mkdir()
    (project / "signals.json").write_text("not-json")
    assert signals_complete(project) is False


def test_signals_complete_false_when_missing_version(tmp_path: Path) -> None:
    project = tmp_path / "my-track"
    project.mkdir()
    (project / "signals.json").write_text("{}")
    assert signals_complete(project) is False


def test_resolve_separate_target_audio_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "song.flac"
    audio.write_bytes(b"audio")

    project_dir, audio_path = resolve_separate_target(audio)

    assert project_dir == (tmp_path / "projects" / "song").resolve()
    assert audio_path == audio.resolve()


def test_resolve_separate_target_project_slug(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    mix = project / "my-track.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "my-track.flac",
        demucs_model="htdemucs",
    )

    project_dir, audio_path = resolve_separate_target("my-track")

    assert project_dir == project.resolve()
    assert audio_path == mix.resolve()


def test_run_separate_writes_project_viz_config(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "my-track.flac"
    audio.write_bytes(b"audio")

    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    (project / "signals.json").write_text('{"version": 4}')

    with patch("cleave.separate._run_demucs") as run_demucs, patch(
        "cleave.analyse.run_analyse"
    ) as run_analyse:
        run_separate(audio)

    viz_config = project / VIZ_CONFIG_FILENAME
    assert viz_config.is_file()
    data = yaml.safe_load(viz_config.read_text(encoding="utf-8"))
    assert "editor" not in data
    assert "layers" in data
    run_demucs.assert_not_called()
    run_analyse.assert_not_called()


def test_run_separate_noop_when_stems_and_signals_exist(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "my-track.flac"
    audio.write_bytes(b"audio")

    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    (project / "signals.json").write_text('{"version": 4}')

    with patch("cleave.separate._run_demucs") as run_demucs, patch(
        "cleave.analyse.run_analyse"
    ) as run_analyse:
        result = run_separate(audio)

    assert result == project.resolve()
    run_demucs.assert_not_called()
    run_analyse.assert_not_called()


def test_run_separate_complete_project_skips_stem_split_check(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    monkeypatch.setattr("cleave.separate.stem_split_available", lambda: False)
    audio = tmp_path / "my-track.flac"
    audio.write_bytes(b"audio")

    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    (project / "signals.json").write_text('{"version": 4}')

    result = run_separate(audio)
    assert result == project.resolve()


def test_run_separate_missing_torch_message(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    monkeypatch.setattr("cleave.separate.stem_split_available", lambda: False)
    monkeypatch.setattr("cleave.separate.is_frozen", lambda: True)
    audio = tmp_path / "my-track.flac"
    audio.write_bytes(b"audio")

    with pytest.raises(RuntimeError, match="not in this Windows build"):
        run_separate(audio)


def test_run_separate_analyse_only_when_stems_exist_stale_signals(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / "my-track.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "my-track.flac",
        demucs_model="htdemucs",
    )
    (project / "signals.json").write_text('{"version": 2}')

    with patch("cleave.separate._run_demucs") as run_demucs, patch(
        "cleave.analyse.run_analyse", return_value=project / "signals.json"
    ) as run_analyse:
        result = run_separate("my-track")

    assert result == project.resolve()
    run_demucs.assert_not_called()
    run_analyse.assert_called_once_with(
        project.resolve(),
        beat_detection_stem="full_mix",
        on_progress=None,
    )


def test_run_separate_analyse_only_when_stems_exist_no_signals(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / "my-track.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "my-track.flac",
        demucs_model="htdemucs",
    )

    with patch("cleave.separate._run_demucs") as run_demucs, patch(
        "cleave.analyse.run_analyse", return_value=project / "signals.json"
    ) as run_analyse:
        result = run_separate("my-track")

    assert result == project.resolve()
    run_demucs.assert_not_called()
    run_analyse.assert_called_once_with(
        project.resolve(),
        beat_detection_stem="full_mix",
        on_progress=None,
    )


def test_run_separate_reports_progress_phases(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "song.flac"
    audio.write_bytes(b"audio")
    messages: list[tuple[str, float | None]] = []
    fake_analyse = MagicMock()

    def on_progress(message: str, fraction: float | None) -> None:
        messages.append((message, fraction))

    with (
        patch("cleave.separate._run_demucs") as run_demucs,
        patch("cleave.separate.require_stem_split"),
        patch.dict("sys.modules", {"cleave.analyse": fake_analyse}),
    ):
        run_separate(audio, on_progress=on_progress)

    assert messages == [
        ("Preparing audio…", None),
        ("Extracting signals…", None),
        ("Filling preset lists…", None),
    ]
    assert run_demucs.call_args.kwargs["on_progress"] is on_progress
    fake_analyse.run_analyse.assert_called_once()
    assert fake_analyse.run_analyse.call_args.kwargs["on_progress"] is on_progress


def test_write_demucs_stems_reports_progress_phases(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """on_progress receives fractional updates through model, track, apply, save."""
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    model_obj = MagicMock()
    model_obj.sources = ["drums", "bass", "other", "vocals"]
    model_obj.audio_channels = 2
    model_obj.samplerate = 44100
    audio = tmp_path / "mix.wav"
    audio.write_bytes(b"RIFF")
    dest_paths = {
        name: tmp_path / "stems" / f"{name}.wav" for name in model_obj.sources
    }

    def fake_save_stem(_wav: object, dest: Path, _samplerate: int, *, name: str) -> None:
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(b"wav")

    messages: list[tuple[str, float | None]] = []

    def on_progress(message: str, fraction: float | None) -> None:
        messages.append((message, fraction))

    with (
        patch("cleave.separate.ensure_weight_files"),
        patch("torch.hub.set_dir"),
        patch("torch.cuda.is_available", return_value=False),
        patch("cleave.separate._load_demucs_bag", return_value=model_obj),
        patch("cleave.separate._decode_mix", return_value=MagicMock()),
        patch("demucs.apply.apply_model", return_value=[MagicMock()]),
        patch("cleave.separate._save_stem_wav", side_effect=fake_save_stem),
    ):
        _write_demucs_stems(audio, dest_paths, model="htdemucs", on_progress=on_progress)

    msg = "Separating stems…"
    fractions = [f for m, f in messages if m == msg]
    assert fractions[0] == 0.0
    assert fractions[-1] == 1.0
    assert all(isinstance(f, float) for f in fractions)
    assert all(a <= b for a, b in zip(fractions, fractions[1:]))


def test_intercept_demucs_tqdm_reports_fraction() -> None:
    """The tqdm wrapper forwards iteration progress into the callback."""
    from cleave.separate import _intercept_demucs_tqdm

    reports: list[tuple[str, float]] = []

    def on_progress(message: str, fraction: float | None) -> None:
        if fraction is not None:
            reports.append((message, fraction))

    items = list(range(10))
    with _intercept_demucs_tqdm(on_progress, "Working…", 0.2, 0.8):
        import tqdm as tqdm_mod

        collected = list(tqdm_mod.tqdm(items))

    assert collected == items
    assert len(reports) > 0
    assert all(m == "Working…" for m, _ in reports)
    assert reports[0][1] >= 0.2
    assert reports[-1][1] <= 0.8
    assert all(a <= b for (_, a), (_, b) in zip(reports, reports[1:]))


def test_intercept_demucs_tqdm_noop_without_callback() -> None:
    """No-op when on_progress is None; tqdm stays unchanged."""
    from cleave.separate import _intercept_demucs_tqdm

    import tqdm as tqdm_mod

    original = tqdm_mod.tqdm
    with _intercept_demucs_tqdm(None, "msg", 0.0, 1.0):
        assert tqdm_mod.tqdm is original
    assert tqdm_mod.tqdm is original


def test_intercept_demucs_tqdm_restores_on_exception() -> None:
    """Original tqdm is restored even when the body raises."""
    from cleave.separate import _intercept_demucs_tqdm

    import tqdm as tqdm_mod

    original = tqdm_mod.tqdm

    def on_progress(m: str, f: float | None) -> None:
        pass

    try:
        with _intercept_demucs_tqdm(on_progress, "msg", 0.0, 1.0):
            assert tqdm_mod.tqdm is not original
            raise ValueError("boom")
    except ValueError:
        pass
    assert tqdm_mod.tqdm is original


def test_run_separate_reanalyses_on_explicit_beat_stem_mismatch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / "my-track.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "my-track.flac",
        demucs_model="htdemucs",
    )
    (project / "signals.json").write_text(
        '{"version": 4, "beat_detection_stem": "full_mix"}'
    )

    with patch("cleave.separate._run_demucs") as run_demucs, patch(
        "cleave.analyse.run_analyse", return_value=project / "signals.json"
    ) as run_analyse:
        result = run_separate("my-track", beat_detection_stem="drums")

    assert result == project.resolve()
    run_demucs.assert_not_called()
    run_analyse.assert_called_once_with(
        project.resolve(),
        beat_detection_stem="drums",
        on_progress=None,
    )


def test_run_separate_skips_when_explicit_beat_stem_matches_stored(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "my-track.flac"
    audio.write_bytes(b"audio")

    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    (project / "signals.json").write_text(
        '{"version": 4, "beat_detection_stem": "drums"}'
    )

    with patch("cleave.separate._run_demucs") as run_demucs, patch(
        "cleave.analyse.run_analyse"
    ) as run_analyse:
        result = run_separate(audio, beat_detection_stem="drums")

    assert result == project.resolve()
    run_demucs.assert_not_called()
    run_analyse.assert_not_called()


def test_run_separate_skips_when_flag_omitted_even_if_stored_is_drums(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "my-track.flac"
    audio.write_bytes(b"audio")

    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    (project / "signals.json").write_text(
        '{"version": 4, "beat_detection_stem": "drums"}'
    )

    with patch("cleave.separate._run_demucs") as run_demucs, patch(
        "cleave.analyse.run_analyse"
    ) as run_analyse:
        result = run_separate(audio)

    assert result == project.resolve()
    run_demucs.assert_not_called()
    run_analyse.assert_not_called()


def test_run_demucs_skips_copy_when_mix_in_project(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    (project / "renders").mkdir()
    mix = project / "my-track.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=mix,
        demucs_model="htdemucs",
    )

    with _mock_demucs_writes_stems() as mocks:
        _run_demucs(mix, project, force=True, stem_count=4)

    mocks["load_bag"].assert_called_once_with("htdemucs")
    mocks["set_dir"].assert_called_once_with(str(model_cache_dir()))
    mocks["ensure"].assert_called_once()
    assert mocks["ensure"].call_args.args[0].label == "Demucs htdemucs"
    assert mix.read_bytes() == b"mix"
    mocks["decode_mix"].assert_called_once()
    assert mocks["decode_mix"].call_args.args[0] == mix
    for name in FOUR_STEM_NAMES:
        assert (stems_dir(project) / f"{name}.wav").is_file()


def test_run_demucs_wraps_model_load_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    mix = project / "my-track.wav"
    mix.write_bytes(b"mix")

    with (
        patch("cleave.separate.ensure_weight_files"),
        patch("torch.hub.set_dir"),
        patch("torch.cuda.is_available", return_value=False),
        patch("cleave.separate._load_demucs_bag", side_effect=RuntimeError("weights corrupt")),
        patch("cleave.separate._decode_mix"),
        patch("demucs.apply.apply_model"),
        pytest.raises(RuntimeError, match="demucs failed"),
    ):
        _run_demucs(mix, project, force=True, stem_count=4)


def test_run_demucs_propagates_weight_download_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    mix = project / "my-track.wav"
    mix.write_bytes(b"mix")
    err = WeightDownloadError(
        "Failed to download Demucs htdemucs. "
        "A network connection is required the first time."
    )

    with (
        patch("cleave.separate.ensure_weight_files", side_effect=err),
        patch("torch.hub.set_dir"),
        patch("torch.cuda.is_available", return_value=False),
        patch("cleave.separate._load_demucs_bag"),
        pytest.raises(WeightDownloadError, match="network connection is required"),
    ):
        _run_demucs(mix, project, force=True, stem_count=4)


def test_run_demucs_raises_when_stems_not_written(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    mix = project / "my-track.wav"
    mix.write_bytes(b"mix")
    model_obj = MagicMock()
    model_obj.sources = ["drums", "bass", "other", "vocals"]

    with (
        patch("cleave.separate.ensure_weight_files"),
        patch("torch.hub.set_dir"),
        patch("torch.cuda.is_available", return_value=False),
        patch("cleave.separate._load_demucs_bag", return_value=model_obj),
        patch("cleave.separate._decode_mix", return_value=MagicMock()),
        patch("demucs.apply.apply_model", return_value=[MagicMock()]),
        patch("cleave.separate._save_stem_wav"),
        pytest.raises(RuntimeError, match="missing stem files"),
    ):
        _run_demucs(mix, project, force=True, stem_count=4)


def test_run_separate_force_runs_demucs_and_analyse(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / "my-track.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "elsewhere.flac",
        demucs_model="htdemucs",
    )
    (project / "signals.json").write_text("{}")

    with patch("cleave.separate._run_demucs") as run_demucs, patch(
        "cleave.analyse.run_analyse", return_value=project / "signals.json"
    ) as run_analyse:
        result = run_separate("my-track", force=True)

    assert result == project.resolve()
    run_demucs.assert_called_once_with(
        mix.resolve(),
        project.resolve(),
        force=True,
        stem_count=4,
        on_progress=None,
    )
    run_analyse.assert_called_once_with(
        project.resolve(),
        beat_detection_stem="full_mix",
        on_progress=None,
    )


def test_run_separate_force_uses_stored_beat_detection_stem(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / "my-track.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "elsewhere.flac",
        demucs_model="htdemucs",
    )
    (project / "signals.json").write_text(
        '{"version": 4, "beat_detection_stem": "drums"}'
    )

    with patch("cleave.separate._run_demucs") as run_demucs, patch(
        "cleave.analyse.run_analyse", return_value=project / "signals.json"
    ) as run_analyse:
        result = run_separate("my-track", force=True)

    assert result == project.resolve()
    run_demucs.assert_called_once()
    run_analyse.assert_called_once_with(
        project.resolve(),
        beat_detection_stem="drums",
        on_progress=None,
    )


def test_run_separate_force_explicit_beat_stem_overrides_stored(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / "my-track.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "elsewhere.flac",
        demucs_model="htdemucs",
    )
    (project / "signals.json").write_text(
        '{"version": 4, "beat_detection_stem": "drums"}'
    )

    with patch("cleave.separate._run_demucs") as run_demucs, patch(
        "cleave.analyse.run_analyse", return_value=project / "signals.json"
    ) as run_analyse:
        result = run_separate(
            "my-track", force=True, beat_detection_stem="bass"
        )

    assert result == project.resolve()
    run_demucs.assert_called_once()
    run_analyse.assert_called_once_with(
        project.resolve(),
        beat_detection_stem="bass",
        on_progress=None,
    )


def _fake_ffmpeg_run(payload: bytes = b"RIFF"):
    def fake_run(cmd: list[str], **_kwargs: object) -> MagicMock:
        out = Path(cmd[-1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(payload)
        result = MagicMock()
        result.returncode = 0
        result.stderr = b""
        return result

    return fake_run


def test_run_separate_creates_project_and_renders(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "song.flac"
    audio.write_bytes(b"audio")

    project = tmp_path / "projects" / "song"
    seen: dict[str, list[str]] = {}

    def fake_run(cmd: list[str], **kwargs: object) -> MagicMock:
        seen["cmd"] = cmd
        return _fake_ffmpeg_run()(cmd, **kwargs)

    with (
        _mock_demucs_writes_stems() as mocks,
        patch("cleave.analyse.run_analyse", return_value=project / "signals.json"),
        patch("cleave.ffmpeg.ffmpeg_executable", return_value="ffmpeg"),
        patch("cleave.separate.subprocess.run", side_effect=fake_run),
    ):
        result = run_separate(audio)

    assert result == project.resolve()
    assert project.is_dir()
    assert (project / "renders").is_dir()
    assert stems_dir(project).is_dir()
    assert not (project / "song.flac").exists()
    assert (project / "song.wav").read_bytes() == b"RIFF"
    assert not (project / ".song.ingest.wav").exists()
    assert (project / PROJECT_FILENAME).is_file()
    manifest = load_manifest(project)
    assert manifest.slug == "song"
    assert manifest.mix_filename == "song.wav"
    assert manifest.original_path == str(audio.resolve())
    assert manifest.demucs_model == "htdemucs"
    for name in FOUR_STEM_NAMES:
        assert (stems_dir(project) / f"{name}.wav").is_file()
    cmd = seen["cmd"]
    assert cmd[:8] == [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(audio.resolve()),
    ]
    assert cmd[8:] == [
        "-vn",
        "-acodec",
        "pcm_s16le",
        str(project.resolve() / ".song.ingest.wav"),
    ]
    mocks["decode_mix"].assert_called_once()
    assert mocks["decode_mix"].call_args.args[0] == project.resolve() / "song.wav"


def test_run_separate_force_deletes_stale_mix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "song"
    project.mkdir(parents=True)
    (project / "renders").mkdir()
    _write_stub_stems(project)
    (project / "old-name.flac").write_bytes(b"old")
    write_manifest(
        project,
        slug="song",
        mix_filename="old-name.flac",
        original_path=tmp_path / "old-name.flac",
        demucs_model="htdemucs",
    )

    new_audio = tmp_path / "song.wav"
    new_audio.write_bytes(b"new")

    with _mock_demucs_writes_stems(), patch(
        "cleave.analyse.run_analyse", return_value=project / "signals.json"
    ):
        run_separate(new_audio, force=True)

    assert not (project / "old-name.flac").exists()
    assert (project / "song.wav").read_bytes() == b"new"
    manifest = load_manifest(project)
    assert manifest.mix_filename == "song.wav"
    assert manifest.original_path == str(new_audio.resolve())


def test_run_separate_force_preserves_song_markers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "song"
    project.mkdir(parents=True)
    (project / "renders").mkdir()
    _write_stub_stems(project)
    mix = project / "song.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="song",
        mix_filename="song.flac",
        original_path=tmp_path / "elsewhere.flac",
        demucs_model="htdemucs",
        song_markers=(12.5, 64.0, 120.0),
    )
    rewrite_manifest_slug(project, "song", restored_from="archived-slug")

    with _mock_demucs_writes_stems(), patch(
        "cleave.analyse.run_analyse", return_value=project / "signals.json"
    ):
        run_separate("song", force=True)

    manifest = load_manifest(project)
    assert [m.time for m in manifest.song_markers] == [12.5, 64.0, 120.0]
    assert all(m.marker_type == "standard" for m in manifest.song_markers)
    assert manifest.restored_from == "archived-slug"
    assert manifest.demucs_model == "htdemucs"
    assert manifest.mix_filename == "song.flac"
    assert manifest.original_path == str((tmp_path / "elsewhere.flac").resolve())


def test_run_demucs_frozen_missing_ffmpeg_names_sidecar(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    exe = tmp_path / "cleave.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setattr(sys, "platform", "win32")
    mix = tmp_path / "song.wav"
    mix.write_bytes(b"RIFF")
    project = tmp_path / "projects" / "song"
    with pytest.raises(FileNotFoundError, match=r"ffmpeg\.exe"):
        _run_demucs(mix, project, force=True, stem_count=4)


def test_write_demucs_stems_frozen_decodes_with_the_sidecar(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    exe = tmp_path / "cleave.exe"
    sidecar = tmp_path / "ffmpeg.exe"
    sidecar.write_bytes(b"")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setattr(sys, "platform", "win32")

    model_obj = MagicMock()
    model_obj.sources = ["drums", "bass", "other", "vocals"]
    model_obj.audio_channels = 2
    model_obj.samplerate = 44100
    seen: dict[str, object] = {}

    def fake_load_bag(_name: str) -> MagicMock:
        return model_obj

    def fake_run(cmd: list[str], **_kwargs: object) -> MagicMock:
        seen["ffmpeg_cmd"] = cmd
        result = MagicMock()
        result.stdout = b"\x00\x00\xcd\xcc\xcc\x3d" * 4
        result.returncode = 0
        return result

    def fake_save_stem(_wav: object, dest: Path, _samplerate: int, *, name: str) -> None:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"wav")

    audio = tmp_path / "mix.wav"
    audio.write_bytes(b"RIFF")
    dest_paths = {
        name: tmp_path / "stems" / f"{name}.wav" for name in model_obj.sources
    }

    with (
        patch("cleave.separate.ensure_weight_files"),
        patch("torch.hub.set_dir"),
        patch("torch.cuda.is_available", return_value=False),
        patch("cleave.separate._load_demucs_bag", side_effect=fake_load_bag),
        patch("demucs.apply.apply_model", return_value=[MagicMock()]),
        patch("demucs.audio.save_audio") as save_audio,
        patch("cleave.separate._save_stem_wav", side_effect=fake_save_stem),
        patch("cleave.separate.subprocess.run", side_effect=fake_run),
    ):
        _write_demucs_stems(audio, dest_paths, model="htdemucs")

    save_audio.assert_not_called()
    cmd = seen["ffmpeg_cmd"]
    assert isinstance(cmd, list)
    assert cmd[0] == str(sidecar.resolve())


def test_decode_mix_checkout_uses_path_ffmpeg(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.setattr("cleave.ffmpeg.shutil.which", lambda _name: "/usr/bin/ffmpeg")
    audio = tmp_path / "mix.wav"
    result = MagicMock()
    result.stdout = b"\x00\x00\x80\x3f" * 4
    with patch("cleave.separate.subprocess.run", return_value=result) as run:
        wav = _decode_mix(audio, 2, 44100)
    cmd = run.call_args.args[0]
    assert cmd[0] == "/usr/bin/ffmpeg"
    assert cmd[cmd.index("-i") + 1] == str(audio)
    assert tuple(wav.shape) == (2, 2)


def test_separate_module_does_not_use_torchaudio_or_save_audio() -> None:
    import ast

    source = Path(__file__).resolve().parents[2] / "cleave" / "separate.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".", 1)[0])
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
    assert "save_audio" not in names
    assert "torchaudio" not in names


def test_save_stem_wav_writes_pcm_without_torchaudio(tmp_path: Path) -> None:
    import soundfile as sf
    import torch

    wav = torch.zeros(2, 64)
    wav[0, 0] = 0.5
    dest = tmp_path / "drums.wav"
    with patch("torchaudio.save") as ta_save:
        _save_stem_wav(wav, dest, 44100, name="drums")
    ta_save.assert_not_called()
    data, sr = sf.read(dest, always_2d=True)
    assert sr == 44100
    assert data.shape == (64, 2)


def test_write_demucs_stems_skips_save_audio(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    model_obj = MagicMock()
    model_obj.sources = ["drums", "bass", "other", "vocals"]
    model_obj.audio_channels = 2
    model_obj.samplerate = 44100
    audio = tmp_path / "mix.wav"
    audio.write_bytes(b"RIFF")
    dest_paths = {
        name: tmp_path / "stems" / f"{name}.wav" for name in model_obj.sources
    }

    def fake_save_stem(_wav: object, dest: Path, _samplerate: int, *, name: str) -> None:
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(b"wav")

    with (
        patch("cleave.separate.ensure_weight_files"),
        patch("torch.hub.set_dir"),
        patch("torch.cuda.is_available", return_value=False),
        patch("cleave.separate._load_demucs_bag", return_value=model_obj),
        patch("cleave.separate._decode_mix", return_value=MagicMock()),
        patch("demucs.apply.apply_model", return_value=[MagicMock()]),
        patch("demucs.audio.save_audio") as save_audio,
        patch("cleave.separate._save_stem_wav", side_effect=fake_save_stem) as save_stem,
    ):
        _write_demucs_stems(audio, dest_paths, model="htdemucs")

    save_audio.assert_not_called()
    assert save_stem.call_count == 4


def test_write_demucs_stems_torchcodec_error_is_friendly(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    model_obj = MagicMock()
    model_obj.sources = ["drums", "bass", "other", "vocals"]
    model_obj.audio_channels = 2
    model_obj.samplerate = 44100
    audio = tmp_path / "mix.wav"
    audio.write_bytes(b"RIFF")
    dest_paths = {
        name: tmp_path / "stems" / f"{name}.wav" for name in model_obj.sources
    }

    with (
        patch("cleave.separate.ensure_weight_files"),
        patch("torch.hub.set_dir"),
        patch("torch.cuda.is_available", return_value=False),
        patch("cleave.separate._load_demucs_bag", return_value=model_obj),
        patch("cleave.separate._decode_mix", return_value=MagicMock()),
        patch("demucs.apply.apply_model", return_value=[MagicMock()]),
        patch(
            "cleave.separate._save_stem_wav",
            side_effect=RuntimeError(
                "Could not load libtorchcodec. Failed to load dynlib/dll "
                "libtorchcodec_core8.dll"
            ),
        ),
        pytest.raises(RuntimeError, match="this Windows build does not ship") as caught,
    ):
        _write_demucs_stems(audio, dest_paths, model="htdemucs")

    assert str(caught.value) == TORCHCODEC_AUDIO_IO_ERROR


def test_run_separate_copies_wav_without_ffmpeg(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"RIFFDATA")
    project = tmp_path / "projects" / "song"

    with (
        _mock_demucs_writes_stems() as mocks,
        patch("cleave.analyse.run_analyse", return_value=project / "signals.json"),
        patch("cleave.separate.subprocess.run") as run,
    ):
        run_separate(audio)

    run.assert_not_called()
    assert audio.read_bytes() == b"RIFFDATA"
    assert (project / "song.wav").read_bytes() == b"RIFFDATA"
    assert not (project / ".song.ingest.wav").exists()
    manifest = load_manifest(project)
    assert manifest.mix_filename == "song.wav"
    assert manifest.original_path == str(audio.resolve())
    mocks["decode_mix"].assert_called_once()
    assert mocks["decode_mix"].call_args.args[0] == project.resolve() / "song.wav"


def test_run_separate_preparing_precedes_demucs_on_compressed_input(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"mp3")
    project = tmp_path / "projects" / "song"
    messages: list[tuple[str, float | None]] = []

    def on_progress(message: str, fraction: float | None) -> None:
        messages.append((message, fraction))

    with (
        _mock_demucs_writes_stems() as mocks,
        patch("cleave.analyse.run_analyse", return_value=project / "signals.json"),
        patch("cleave.ffmpeg.ffmpeg_executable", return_value="ffmpeg"),
        patch("cleave.separate.subprocess.run", side_effect=_fake_ffmpeg_run(b"PCM")),
    ):
        run_separate(audio, on_progress=on_progress)

    preparing = [i for i, (message, _) in enumerate(messages) if message == "Preparing audio…"]
    separating = [i for i, (message, _) in enumerate(messages) if message == "Separating stems…"]
    assert preparing
    assert separating
    assert preparing[0] < separating[0]
    assert (project / "song.wav").read_bytes() == b"PCM"
    assert mocks["decode_mix"].call_args.args[0] == project.resolve() / "song.wav"
    manifest = load_manifest(project)
    assert manifest.mix_filename == "song.wav"
    assert manifest.original_path == str(audio.resolve())


def test_run_separate_existing_mix_skips_prepare_status(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "song"
    project.mkdir(parents=True)
    _write_stub_stems(project)
    mix = project / "song.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="song",
        mix_filename="song.flac",
        original_path=tmp_path / "elsewhere.flac",
        demucs_model="htdemucs",
    )
    messages: list[str] = []

    def on_progress(message: str, _fraction: float | None) -> None:
        messages.append(message)

    with patch("cleave.separate._run_demucs"), patch(
        "cleave.analyse.run_analyse", return_value=project / "signals.json"
    ):
        run_separate("song", force=True, on_progress=on_progress)

    assert messages[0] == "Separating stems…"
    assert "Preparing audio…" not in messages


def test_resolve_separate_target_rejects_unsupported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    notes = tmp_path / "notes.txt"
    notes.write_text("hello")
    with pytest.raises(ValueError, match="unsupported audio format: notes.txt"):
        resolve_separate_target(notes)


def test_run_demucs_rejects_unsupported_before_ffmpeg(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "song.wma"
    audio.write_bytes(b"wma")
    project = tmp_path / "projects" / "song"
    with (
        patch("cleave.separate.subprocess.run") as run,
        pytest.raises(ValueError, match="unsupported audio format: song.wma"),
    ):
        _run_demucs(audio, project, force=False, stem_count=4)
    run.assert_not_called()
    assert not (project / "song.wav").exists()


def test_ffmpeg_failure_removes_partial_and_keeps_existing_mix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"mp3")
    project = tmp_path / "projects" / "song"
    project.mkdir(parents=True)
    (project / "song.wav").write_bytes(b"keep")

    def fake_run(cmd: list[str], **_kwargs: object) -> MagicMock:
        Path(cmd[-1]).write_bytes(b"partial")
        raise subprocess.CalledProcessError(1, cmd, stderr=b"Invalid data found")

    with (
        patch("cleave.ffmpeg.ffmpeg_executable", return_value="/opt/ffmpeg"),
        patch("cleave.separate.subprocess.run", side_effect=fake_run),
        pytest.raises(RuntimeError, match="ffmpeg failed to convert") as caught,
    ):
        _run_demucs(audio, project, force=True, stem_count=4)

    message = str(caught.value)
    assert str(audio.resolve()) in message
    assert "/opt/ffmpeg" in message
    assert "Invalid data found" in message
    assert (project / "song.wav").read_bytes() == b"keep"
    assert not (project / ".song.ingest.wav").exists()
    assert not (project / PROJECT_FILENAME).is_file()


def test_wav_copy_failure_removes_partial(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"RIFFDATA")
    project = tmp_path / "projects" / "song"
    project.mkdir(parents=True)
    (project / "song.wav").write_bytes(b"old")

    def fake_copy(_source: Path, dest: Path) -> None:
        Path(dest).write_bytes(b"partial")
        raise OSError("disk full")

    with (
        patch("cleave.separate.shutil.copy2", side_effect=fake_copy),
        pytest.raises(OSError, match="disk full"),
    ):
        _run_demucs(audio, project, force=True, stem_count=4)

    assert (project / "song.wav").read_bytes() == b"old"
    assert not (project / ".song.ingest.wav").exists()


def test_force_new_compressed_source_replaces_mix_and_preserves_markers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = tmp_path / "projects" / "song"
    project.mkdir(parents=True)
    (project / "renders").mkdir()
    _write_stub_stems(project)
    (project / "song.flac").write_bytes(b"old-mix")
    write_manifest(
        project,
        slug="song",
        mix_filename="song.flac",
        original_path=tmp_path / "song.flac",
        demucs_model="htdemucs",
        song_markers=(3.0, 9.5),
    )
    audio = tmp_path / "song.ogg"
    audio.write_bytes(b"ogg")

    with (
        _mock_demucs_writes_stems() as mocks,
        patch("cleave.analyse.run_analyse", return_value=project / "signals.json"),
        patch("cleave.ffmpeg.ffmpeg_executable", return_value="ffmpeg"),
        patch("cleave.separate.subprocess.run", side_effect=_fake_ffmpeg_run(b"NEWWAV")),
    ):
        run_separate(audio, force=True)

    assert not (project / "song.flac").exists()
    assert (project / "song.wav").read_bytes() == b"NEWWAV"
    manifest = load_manifest(project)
    assert manifest.mix_filename == "song.wav"
    assert manifest.original_path == str(audio.resolve())
    assert [marker.time for marker in manifest.song_markers] == [3.0, 9.5]
    assert mocks["decode_mix"].call_args.args[0] == project.resolve() / "song.wav"


_SIX_SOURCES = ["drums", "bass", "other", "vocals", "guitar", "piano"]


def _six_stem_project(tmp_path: Path) -> tuple[Path, Path]:
    project = tmp_path / "projects" / "my-track"
    project.mkdir(parents=True)
    mix = project / "my-track.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=mix,
        demucs_model="htdemucs",
    )
    return project, mix


def test_run_demucs_six_stems_loads_htdemucs_6s_and_writes_six_wavs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project, mix = _six_stem_project(tmp_path)

    with _mock_demucs_writes_stems() as mocks:
        mocks["model"].sources = _SIX_SOURCES
        _run_demucs(mix, project, force=True, stem_count=6)

    mocks["load_bag"].assert_called_once_with("htdemucs_6s")
    assert load_manifest(project).demucs_model == "htdemucs_6s"
    written = sorted(p.stem for p in stems_dir(project).glob("*.wav"))
    assert written == sorted(_SIX_SOURCES)


def test_run_demucs_four_stems_removes_guitar_and_piano(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project, mix = _six_stem_project(tmp_path)
    base = stems_dir(project)
    base.mkdir()
    for name in ("guitar", "piano"):
        (base / f"{name}.wav").write_bytes(b"wav")

    with _mock_demucs_writes_stems(), patch("cleave.analyse.run_analyse"):
        run_separate("my-track", force=True, stem_count=4)

    written = sorted(p.stem for p in base.glob("*.wav"))
    assert written == sorted(FOUR_STEM_NAMES)


def test_run_separate_new_six_stem_project_gets_six_layer_template(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"RIFF")

    with patch("cleave.separate._run_demucs") as run_demucs, patch(
        "cleave.analyse.run_analyse"
    ):
        project = run_separate(audio, stem_count=6)

    assert run_demucs.call_args.kwargs["stem_count"] == 6
    data = yaml.safe_load((project / VIZ_CONFIG_FILENAME).read_text())
    assert [
        layer["stem"] for layer in data["layers"] if layer["type"] == "visualizer"
    ] == [
        "drums",
        "bass",
        "vocals",
        "guitar",
        "piano",
        "other",
    ]


def test_run_separate_stem_count_change_resplits_and_remaps_layers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project, _mix = _six_stem_project(tmp_path)
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "song.flac",
        demucs_model="htdemucs_6s",
    )
    base = stems_dir(project)
    base.mkdir()
    for name in _SIX_SOURCES:
        (base / f"{name}.wav").write_bytes(b"wav")
    (project / "signals.json").write_text(
        '{"version": 4, "beat_detection_stem": "guitar"}'
    )
    (project / VIZ_CONFIG_FILENAME).write_text(
        yaml.safe_dump(
            {
                "layers": [
                    {"id": "text_1", "type": "text"},
                    {"id": "layer_1", "stem": "guitar", "effects": {"pulse": {"centroid": 0}}},
                    {"id": "layer_2", "stem": "drums", "effects": {"pulse": {"onset": 0}}},
                ]
            }
        )
    )

    def fake_run_demucs(*_args: object, **kwargs: object) -> None:
        write_manifest(
            project,
            slug="my-track",
            mix_filename="my-track.flac",
            original_path=tmp_path / "song.flac",
            demucs_model="htdemucs",
        )

    with patch("cleave.separate._run_demucs", side_effect=fake_run_demucs) as run_demucs, patch(
        "cleave.analyse.run_analyse"
    ) as run_analyse:
        run_separate("my-track", stem_count=4)

    assert run_demucs.call_args.kwargs["stem_count"] == 4
    assert run_analyse.call_args.kwargs["beat_detection_stem"] == "full_mix"
    layers = yaml.safe_load((project / VIZ_CONFIG_FILENAME).read_text())["layers"]
    assert layers == [
        {"id": "text_1", "type": "text"},
        {"id": "layer_1", "stem": "other"},
        {"id": "layer_2", "stem": "drums", "effects": {"pulse": {"onset": 0}}},
    ]


def test_run_separate_same_stem_count_is_a_noop(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project, _mix = _six_stem_project(tmp_path)
    _write_stub_stems(project)
    (project / "signals.json").write_text('{"version": 4}')

    with patch("cleave.separate._run_demucs") as run_demucs:
        run_separate("my-track", stem_count=4)

    run_demucs.assert_not_called()


def test_run_separate_rejects_six_stem_beat_stem_on_four_stem_project(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    _six_stem_project(tmp_path)

    with pytest.raises(ValueError, match="needs a 6-stem project"):
        run_separate("my-track", beat_detection_stem="piano")


def _tone(freq_hz: float, sr: int = 44100, seconds: float = 1.0) -> np.ndarray:
    t = np.arange(int(sr * seconds)) / sr
    return (0.25 * np.sin(2.0 * np.pi * freq_hz * t)).astype(np.float32)


# Filtering smears the ends of a tone that starts at full level; compare inside.
_EDGE = slice(4410, -4410)


def _rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))


def test_clean_stem_removes_dc_from_every_channel() -> None:
    tone = _tone(220.0)
    stereo = np.stack([tone + 0.04, tone - 0.03], axis=1)
    out = clean_stem(stereo, "drums", 44100)
    assert out.shape == stereo.shape
    expected = np.stack([tone, tone], axis=1)
    assert np.allclose(out[_EDGE].mean(axis=0), 0.0, atol=1e-4)
    assert np.allclose(out[_EDGE], expected[_EDGE], atol=1e-3)


def test_clean_stem_removes_dc_that_drifts() -> None:
    sr = 44100
    tone = _tone(220.0, sr, 4.0)
    drift = np.where(np.arange(len(tone)) < len(tone) // 2, 0.03, 0.01)
    out = clean_stem((tone + drift).astype(np.float32), "vocals", sr)
    first, second = out[sr // 2 : sr + sr // 2], out[-sr - sr // 2 : -sr // 2]
    assert abs(float(first.mean())) < 1e-3
    assert abs(float(second.mean())) < 1e-3


def test_clean_stem_lowpasses_bass_only() -> None:
    low = _tone(1000.0)
    high = _tone(BASS_LOWPASS_STOP_HZ + 2000.0)
    stereo = np.stack([low + high, low + high], axis=1)
    bass = clean_stem(stereo, "bass", 44100)
    assert np.allclose(bass[_EDGE, 0], low[_EDGE], atol=1e-3)
    assert _rms(bass[_EDGE, 0] - low[_EDGE]) < 1e-3 * _rms(high)
    other = clean_stem(stereo, "other", 44100)
    assert np.allclose(other[_EDGE, 0], (low + high)[_EDGE], atol=1e-3)


def test_write_demucs_stems_leaves_mix_mean_out_of_stems(tmp_path: Path) -> None:
    import torch

    mix = torch.full((2, 400), 0.5)
    mix[:, ::2] = -0.3
    model_obj = MagicMock()
    model_obj.sources = ["bass"]
    model_obj.audio_channels = 2
    model_obj.samplerate = 44100
    seen: dict[str, float] = {}

    def fake_apply(_model, wav, **_kwargs):
        return wav.clone()[None].expand(1, 1, *wav.shape[1:]).clone()

    def fake_save_stem(wav, dest: Path, _sr: int, *, name: str) -> None:
        seen[name] = float(wav.mean())
        Path(dest).write_bytes(b"wav")

    dest = tmp_path / "bass.wav"
    with (
        patch("cleave.separate.ensure_weight_files"),
        patch("torch.hub.set_dir"),
        patch("torch.cuda.is_available", return_value=False),
        patch("cleave.separate._load_demucs_bag", return_value=model_obj),
        patch("cleave.separate._decode_mix", return_value=mix),
        patch("demucs.apply.apply_model", side_effect=fake_apply),
        patch("cleave.separate._save_stem_wav", side_effect=fake_save_stem),
    ):
        _write_demucs_stems(tmp_path / "mix.wav", {"bass": dest}, model="htdemucs")
    assert abs(seen["bass"]) < 1e-6


def _full_mix_project(tmp_path: Path) -> Path:
    project = tmp_path / "projects" / "song"
    project.mkdir(parents=True)
    (project / "song.wav").write_bytes(b"mix")
    write_manifest(
        project,
        slug="song",
        mix_filename="song.wav",
        original_path=tmp_path / "song.wav",
        demucs_model=None,
    )
    (project / "signals.json").write_text('{"version": 4}')
    (project / VIZ_CONFIG_FILENAME).write_text("layers: []\n")
    return project


def test_full_mix_project_never_loads_demucs_and_gets_one_layer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"RIFF")

    with (
        patch("cleave.separate._write_demucs_stems") as demucs,
        patch("cleave.analyse.run_analyse") as analyse,
    ):
        project = run_separate(audio, stem_count=0)

    demucs.assert_not_called()
    analyse.assert_called_once()
    assert load_manifest(project).demucs_model is None
    assert not stems_dir(project).exists()
    assert project_stems_complete(project)
    data = yaml.safe_load((project / VIZ_CONFIG_FILENAME).read_text())
    assert data["render"]["layout"]["mode"] == "stack"
    assert [
        (layer["stem"], layer["opacity"])
        for layer in data["layers"]
        if layer["type"] == "visualizer"
    ] == [("full_mix", 1.0)]


@pytest.mark.parametrize(
    "fails", ["cleave.separate._write_demucs_stems", "cleave.analyse.run_analyse"]
)
def test_a_split_that_fails_leaves_the_full_mix_project_openable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fails: str
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project = _full_mix_project(tmp_path)
    before = (project / "project.yaml").read_bytes()

    with (
        _mock_demucs_writes_stems(),
        patch("cleave.analyse.run_analyse"),
        patch(fails, side_effect=RuntimeError("boom")),
        pytest.raises(RuntimeError, match="boom"),
    ):
        run_separate("song", force=True, stem_count=4)

    assert (project / "project.yaml").read_bytes() == before
    assert project_stems_complete(project)
    assert not (project / "stems.partial").exists()


def test_asking_for_the_full_mix_keeps_a_separated_projects_stems(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    project, _mix = _six_stem_project(tmp_path)
    _write_stub_stems(project)
    (project / "signals.json").write_text('{"version": 4}')

    with patch("cleave.separate._run_demucs") as run_demucs:
        run_separate("my-track", stem_count=0)

    run_demucs.assert_not_called()
