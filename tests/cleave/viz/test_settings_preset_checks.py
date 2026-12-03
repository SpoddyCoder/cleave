"""Tests for the preset check threshold rows' mutations."""

from __future__ import annotations

from typing import Any

import pytest

from cleave.config_schema.preset_checks import PresetCheckSettings
from cleave.viz.settings_controls import SettingsControls


def _controls(settings: PresetCheckSettings) -> tuple[SettingsControls, list[Any]]:
    saved = [settings]

    def save(new: PresetCheckSettings) -> None:
        saved.append(new)

    controls = SettingsControls(
        None,  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
        preset_check_settings=lambda: saved[-1],
        save_preset_check_settings=save,
    )
    return controls, saved


@pytest.mark.parametrize(
    ("start", "forward", "expected"),
    [(90, True, 95), (90, False, 85), (87, True, 90), (87, False, 85), (95, True, 95), (70, False, 70)],
)
def test_whiteout_threshold_steps_by_five_and_clamps(start: int, forward: bool, expected: int) -> None:
    controls, saved = _controls(PresetCheckSettings(whiteout_threshold=start))
    controls.adjust_whiteout_threshold(forward=forward)
    assert saved[-1].whiteout_threshold == expected


def test_typed_whiteout_threshold_is_clamped() -> None:
    controls, saved = _controls(PresetCheckSettings())
    controls.set_whiteout_threshold(99)
    assert saved[-1].whiteout_threshold == 95
    controls.set_whiteout_threshold(82)
    assert saved[-1].whiteout_threshold == 82


def test_dark_level_steps_through_the_levels_and_clamps() -> None:
    controls, saved = _controls(PresetCheckSettings())
    controls.step_dark_level(forward=True)
    assert saved[-1].dark_level == "dim"
    controls.step_dark_level(forward=True)
    controls.step_dark_level(forward=True)
    assert saved[-1].dark_level == "murky"
    for _ in range(4):
        controls.step_dark_level(forward=False)
    assert saved[-1].dark_level == "near-black"


def test_dark_threshold_steps_by_five_and_clamps() -> None:
    controls, saved = _controls(PresetCheckSettings(dark_threshold=100))
    controls.adjust_dark_threshold(forward=True)
    assert saved[-1].dark_threshold == 100
    controls.adjust_dark_threshold(forward=False)
    assert saved[-1].dark_threshold == 95
    controls.set_dark_threshold(10)
    assert saved[-1].dark_threshold == 50


def test_whiteout_duration_step_by_one_and_clamp() -> None:
    controls, saved = _controls(PresetCheckSettings(whiteout_duration=9))
    controls.adjust_whiteout_duration(forward=True)
    controls.adjust_whiteout_duration(forward=True)
    assert saved[-1].whiteout_duration == 10
    controls.set_whiteout_duration(0)
    assert saved[-1].whiteout_duration == 2
