"""Shared pytest fixtures for Cleave tests."""

from __future__ import annotations

import atexit
import os
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

# Set for the whole run, before any cleave import: a background thread can
# outlive its test, and must not find the real folders once the per-test
# overrides below are undone.
_RUN_DIR = Path(tempfile.mkdtemp(prefix="cleave-tests-"))
atexit.register(shutil.rmtree, _RUN_DIR, ignore_errors=True)
os.environ["CLEAVE_DATA"] = str(_RUN_DIR / "data")
os.environ["XDG_CONFIG_HOME"] = str(_RUN_DIR / "config")
os.environ["APPDATA"] = str(_RUN_DIR / "config")

import pygame
import pytest

import cleave.viz.controls  # noqa: F401 - preload before effects.runtime imports
from cleave.stems import FOUR_STEM_NAMES, stems_dir
from cleave.signals import Signals
from cleave.viz import material_icons, overlay_primitives
from tests.support.config import write_minimal_config
from tests.support.signals import make_onset_signals, make_signals
from tests.support.viz import use_preset_root

_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"

_pygame_quit = pygame.quit


def _quit_and_drop_fonts() -> None:
    """Quit pygame and empty the font caches, whose fonts stop working with it.

    Done at the quit, not in a fixture: a module-scoped GL fixture can restart
    pygame before any per-test fixture sees that it stopped.
    """
    overlay_primitives._font_cache.clear()
    material_icons._font_cache.clear()
    _pygame_quit()


pygame.quit = _quit_and_drop_fonts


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
def _isolated_user_folders(tmp_path_factory, monkeypatch) -> None:
    """Give each test its own data and config folders, so none sees another's files."""
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path_factory.mktemp("user_data") / "cleave"))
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
def _new_project_stem_prompt_takes_the_default(monkeypatch) -> None:
    """The window's new-project split prompt takes the button it starts on.

    That is the full mix; tests that drive it repatch.
    """
    monkeypatch.setattr(
        "cleave.viz.loading_modal.choose_split", lambda _window, default: default
    )


@pytest.fixture
def home_dir(tmp_path_factory, monkeypatch) -> Path:
    """A temporary home folder, so a test never lists the real one."""
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setattr(Path, "home", lambda: home)
    return home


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
