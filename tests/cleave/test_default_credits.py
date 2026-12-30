"""The credits a new project starts with."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from cleave.config import (
    bundled_viz_template_path,
    ensure_project_viz_config,
    load_config,
    project_viz_config_path,
)
from cleave.config_schema.descriptors import ParseCtx
from cleave.config_schema.layers import parse_layers_section
from cleave.default_credits import add_default_credits_clips, default_credits_clips
from cleave.separate import run_separate
from cleave.stems import StemCount


@pytest.mark.parametrize(
    ("song_sec", "expected"),
    [
        # The credits end on the last whole second.
        (225.7, [("Your Track Title", 5.0, 35.0), ("Credits", 195.0, 225.0)]),
        (65.0, [("Your Track Title", 5.0, 35.0), ("Credits", 35.0, 65.0)]),
        (64.9, [("Your Track Title", 5.0, 35.0)]),
        (35.0, [("Your Track Title", 5.0, 35.0)]),
        (34.9, []),
    ],
)
def test_clips_that_do_not_fit_are_left_out(
    song_sec: float, expected: list[tuple[str, float, float]]
) -> None:
    clips = default_credits_clips(song_sec)
    assert [(clip.title, clip.start, clip.end) for clip in clips] == expected


@pytest.mark.parametrize("stem_count", [4, 6])
def test_a_new_project_has_one_text_layer_of_credits(tmp_path: Path, stem_count: StemCount) -> None:
    project = tmp_path / "song"
    ensure_project_viz_config(project, stem_count)
    (project / "signals.json").write_text(json.dumps({"duration_sec": 200.4}))
    add_default_credits_clips(project)

    data = yaml.safe_load(project_viz_config_path(project).read_text(encoding="utf-8"))
    _visualizers, (credits,), _order = parse_layers_section(data, ParseCtx(preset_root=tmp_path))
    assert credits.name == "Credits"
    assert credits.clips == default_credits_clips(200.4)


def test_the_template_credits_load_without_clips() -> None:
    (credits,) = load_config(config_path=bundled_viz_template_path()).text_layers
    assert credits.clips == ()


def test_a_failed_split_leaves_the_config_for_the_next_try(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    monkeypatch.setattr("cleave.separate.stem_split_available", lambda: True)
    audio = tmp_path / "song.flac"
    audio.write_bytes(b"audio")
    project = tmp_path / "projects" / "song"

    def analyse(project_dir: Path, **_kwargs: object) -> None:
        project_dir.mkdir(parents=True, exist_ok=True)
        (project_dir / "signals.json").write_text(json.dumps({"duration_sec": 100.0}))

    with patch("cleave.separate._run_demucs", side_effect=RuntimeError("no network")):
        with pytest.raises(RuntimeError, match="no network"):
            run_separate(audio)
    assert not project_viz_config_path(project).exists()

    with patch("cleave.separate._run_demucs"), patch(
        "cleave.analyse.run_analyse", side_effect=analyse
    ):
        run_separate(audio)
    (credits,) = load_config(project_root=project).text_layers
    assert credits.clips == default_credits_clips(100.0)
