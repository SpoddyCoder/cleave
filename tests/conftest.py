"""Shared pytest fixtures for Cleave tests."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pygame
import pytest

import cleave.viz.controls  # noqa: F401 - preload before effects.runtime imports
from cleave.stems import FOUR_STEM_NAMES, stems_dir
from cleave.signals import Signals
from tests.support.config import write_minimal_config
from tests.support.signals import make_onset_signals, make_signals
from tests.support.viz import use_preset_root

_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(autouse=True)
def _pygame_ready() -> None:
    """Give every test an initialized pygame, display, and font module.

    GL integration tests end with ``pygame.quit()``, so a test cannot count
    on an earlier one having left pygame running; a filtered run (``-k``)
    would otherwise fail where the full suite passes.
    """
    if not pygame.get_init():
        pygame.init()
    if not pygame.display.get_init():
        pygame.display.init()
    if not pygame.font.get_init():
        pygame.font.init()


@pytest.fixture(autouse=True)
def _isolated_user_config(tmp_path_factory, monkeypatch) -> None:
    """Point the default user config at a temp dir, so tests never write the real one."""
    config_home = tmp_path_factory.mktemp("user_config")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config_home))
    monkeypatch.setenv("APPDATA", str(config_home))


@pytest.fixture(autouse=True)
def _scratch_preset_root(tmp_path_factory) -> None:
    """Give each test an empty preset folder for the shared layer helpers to build under."""
    use_preset_root(tmp_path_factory.mktemp("presets"))


@pytest.fixture(autouse=True)
def _no_user_themes_between_tests() -> Iterator[None]:
    """Drop themes a test loaded from a themes folder (the real one, on app setup)."""
    from cleave.viz.theme import set_user_palettes

    yield
    set_user_palettes(())


@pytest.fixture(autouse=True)
def _new_project_stem_prompt_picks_four(monkeypatch) -> None:
    """The window's new-project split prompt takes the button it starts on.

    That is 4 stems, or 4 stems HQ after ``play -hq``; tests that drive it repatch.
    """
    monkeypatch.setattr(
        "cleave.viz.loading_modal.choose_split", lambda _window, default: default
    )


@pytest.fixture
def signals_onset() -> Signals:
    return make_onset_signals([0.0, 1.0, 0.0])


@pytest.fixture
def minimal_signals() -> Signals:
    return make_signals("drums", "onset_strength", [0.0, 0.5, 1.0])


@pytest.fixture
def minimal_signals_json_path() -> Path:
    return _FIXTURES_DIR / "minimal_signals.json"


@pytest.fixture
def minimal_project(tmp_path: Path) -> Path:
    preset_root = tmp_path / "presets"
    project_dir = tmp_path / "project"
    write_minimal_config(project_dir, preset_root)
    stem_root = stems_dir(project_dir)
    stem_root.mkdir(parents=True, exist_ok=True)
    for stem in FOUR_STEM_NAMES:
        (stem_root / f"{stem}.wav").write_bytes(b"wav")
    return project_dir
