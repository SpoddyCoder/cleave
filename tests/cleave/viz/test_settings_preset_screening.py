"""Tests for the preset check threshold rows' mutations."""

from __future__ import annotations

from typing import Any

import pytest

from cleave.config_schema.preset_screening import ScreeningSettings
from cleave.viz.settings_controls import SettingsControls


def _controls(settings: ScreeningSettings) -> tuple[SettingsControls, list[Any]]:
    saved = [settings]

    def save(new: ScreeningSettings) -> None:
        saved.append(new)

    controls = SettingsControls(
        None,  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
        screening_settings=lambda: saved[-1],
        save_screening_settings=save,
    )
    return controls, saved


@pytest.mark.parametrize(
    ("start", "forward", "expected"),
    [(90, True, 95), (90, False, 85), (87, True, 90), (87, False, 85), (95, True, 95), (70, False, 70)],
)
def test_whiteout_threshold_steps_by_five_and_clamps(start: int, forward: bool, expected: int) -> None:
    controls, saved = _controls(ScreeningSettings(whiteout_threshold=start))
    controls.adjust_whiteout_threshold(forward=forward)
    assert saved[-1].whiteout_threshold == expected


def test_typed_whiteout_threshold_is_clamped() -> None:
    controls, saved = _controls(ScreeningSettings())
    controls.set_whiteout_threshold(99)
    assert saved[-1].whiteout_threshold == 95
    controls.set_whiteout_threshold(82)
    assert saved[-1].whiteout_threshold == 82


def test_dark_level_steps_through_the_levels_and_clamps() -> None:
    controls, saved = _controls(ScreeningSettings())
    controls.step_dark_level(forward=True)
    assert saved[-1].dark_level == "dim"
    controls.step_dark_level(forward=True)
    controls.step_dark_level(forward=True)
    assert saved[-1].dark_level == "murky"
    for _ in range(4):
        controls.step_dark_level(forward=False)
    assert saved[-1].dark_level == "near-black"


def test_dark_threshold_steps_by_five_and_clamps() -> None:
    controls, saved = _controls(ScreeningSettings(dark_threshold=100))
    controls.adjust_dark_threshold(forward=True)
    assert saved[-1].dark_threshold == 100
    controls.adjust_dark_threshold(forward=False)
    assert saved[-1].dark_threshold == 95
    controls.set_dark_threshold(10)
    assert saved[-1].dark_threshold == 50


def test_whiteout_duration_step_by_one_and_clamp() -> None:
    controls, saved = _controls(ScreeningSettings(whiteout_duration=9))
    controls.adjust_whiteout_duration(forward=True)
    controls.adjust_whiteout_duration(forward=True)
    assert saved[-1].whiteout_duration == 10
    controls.set_whiteout_duration(0)
    assert saved[-1].whiteout_duration == 2


def test_flat_brightness_steps_by_five_and_clamps() -> None:
    controls, saved = _controls(ScreeningSettings(flat_brightness=87))
    controls.adjust_flat_brightness(forward=True)
    assert saved[-1].flat_brightness == 90
    controls.adjust_flat_brightness(forward=True)
    assert saved[-1].flat_brightness == 90
    controls.adjust_flat_brightness(forward=False)
    assert saved[-1].flat_brightness == 85
    controls.set_flat_brightness(5)
    assert saved[-1].flat_brightness == 20


def test_flat_contrast_steps_by_one_and_clamps() -> None:
    controls, saved = _controls(ScreeningSettings(flat_contrast=19))
    controls.adjust_flat_contrast(forward=True)
    controls.adjust_flat_contrast(forward=True)
    assert saved[-1].flat_contrast == 20
    controls.adjust_flat_contrast(forward=False)
    assert saved[-1].flat_contrast == 19
    controls.set_flat_contrast(0)
    assert saved[-1].flat_contrast == 2


def test_flat_threshold_steps_by_five_and_clamps() -> None:
    controls, saved = _controls(ScreeningSettings(flat_threshold=50))
    controls.adjust_flat_threshold(forward=False)
    assert saved[-1].flat_threshold == 50
    controls.adjust_flat_threshold(forward=True)
    assert saved[-1].flat_threshold == 55
    controls.set_flat_threshold(120)
    assert saved[-1].flat_threshold == 100


def test_vet_flat_turns_on_and_off() -> None:
    controls, saved = _controls(ScreeningSettings())
    controls.set_vet_flat(True)
    assert saved[-1].vet_flat
    controls.set_vet_flat(False)
    assert not saved[-1].vet_flat
