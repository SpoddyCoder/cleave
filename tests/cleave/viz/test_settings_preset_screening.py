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


def test_faded_brightness_steps_by_five_and_clamps() -> None:
    controls, saved = _controls(ScreeningSettings(faded_brightness=87))
    controls.adjust_faded_brightness(forward=True)
    assert saved[-1].faded_brightness == 90
    controls.adjust_faded_brightness(forward=True)
    assert saved[-1].faded_brightness == 90
    controls.adjust_faded_brightness(forward=False)
    assert saved[-1].faded_brightness == 85
    controls.set_faded_brightness(5)
    assert saved[-1].faded_brightness == 20


def test_faded_contrast_steps_by_one_and_clamps() -> None:
    controls, saved = _controls(ScreeningSettings(faded_contrast=19))
    controls.adjust_faded_contrast(forward=True)
    controls.adjust_faded_contrast(forward=True)
    assert saved[-1].faded_contrast == 20
    controls.adjust_faded_contrast(forward=False)
    assert saved[-1].faded_contrast == 19
    controls.set_faded_contrast(0)
    assert saved[-1].faded_contrast == 2


def test_faded_threshold_steps_by_five_and_clamps() -> None:
    controls, saved = _controls(ScreeningSettings(faded_threshold=50))
    controls.adjust_faded_threshold(forward=False)
    assert saved[-1].faded_threshold == 50
    controls.adjust_faded_threshold(forward=True)
    assert saved[-1].faded_threshold == 55
    controls.set_faded_threshold(120)
    assert saved[-1].faded_threshold == 100


def test_vet_faded_turns_on_and_off() -> None:
    controls, saved = _controls(ScreeningSettings())
    controls.set_vet_faded(True)
    assert saved[-1].vet_faded
    controls.set_vet_faded(False)
    assert not saved[-1].vet_faded


_TUNED = ScreeningSettings(
    vet_faded=True,
    vet_whiteout=True,
    dark_level="murky",
    dark_threshold=60,
    whiteout_threshold=75,
    whiteout_duration=8,
    faded_brightness=60,
    faded_contrast=12,
    faded_threshold=50,
    rates={"faded": 1.5},
)


def test_reset_puts_test_settings_back_and_keeps_switches_and_rates() -> None:
    controls, saved = _controls(_TUNED)
    assert not controls.screening_dials_at_defaults()
    controls.reset_screening_dials()
    expected = ScreeningSettings(vet_faded=True, vet_whiteout=True, rates={"faded": 1.5})
    assert saved[-1] == expected
    assert controls.screening_dials_at_defaults()
    count = len(saved)
    controls.reset_screening_dials()
    assert len(saved) == count


def _reset_harness(settings: ScreeningSettings):
    from types import SimpleNamespace

    from cleave.viz.modal import ModalHost

    controls, saved = _controls(settings)
    notes: list[str] = []
    tuning = SimpleNamespace(
        settings=controls, modal_host=ModalHost(), show_notification=notes.append
    )
    return tuning, saved, notes


def test_reset_command_asks_then_resets() -> None:
    from cleave.viz.commands import (
        RESET_SCREENING_DONE,
        RESET_SCREENING_LABEL,
        RESET_SCREENING_TITLE,
        command_by_id,
    )

    tuning, saved, notes = _reset_harness(_TUNED)
    command_by_id("presets.reset_screening").run(tuning)
    view = tuning.modal_host.view_state()
    assert view is not None and view.message == RESET_SCREENING_TITLE
    assert saved[-1] == _TUNED
    tuning.modal_host.activate_option(view.options.index(RESET_SCREENING_LABEL))
    assert tuning.settings.screening_dials_at_defaults()
    assert notes == [RESET_SCREENING_DONE]


def test_reset_command_cancel_changes_nothing() -> None:
    from cleave.viz.commands import command_by_id

    tuning, saved, notes = _reset_harness(_TUNED)
    command_by_id("presets.reset_screening").run(tuning)
    view = tuning.modal_host.view_state()
    assert view is not None
    tuning.modal_host.activate_option(view.options.index("Cancel"))
    assert saved[-1] == _TUNED and notes == []


def test_reset_command_at_defaults_only_says_so() -> None:
    from cleave.viz.commands import RESET_SCREENING_ALREADY, command_by_id

    tuning, _saved, notes = _reset_harness(ScreeningSettings())
    command_by_id("presets.reset_screening").run(tuning)
    assert tuning.modal_host.view_state() is None
    assert notes == [RESET_SCREENING_ALREADY]


def test_each_screening_setting_helps_with_lenient_normal_and_strict() -> None:
    from cleave.viz.row_kinds import RowKind
    from cleave.viz.row_spec import row_spec

    for kind in (
        RowKind.PRESETS_DARK_LEVEL,
        RowKind.PRESETS_DARK_THRESHOLD,
        RowKind.PRESETS_WHITEOUT_THRESHOLD,
        RowKind.PRESETS_WHITEOUT_DURATION,
        RowKind.PRESETS_FADED_BRIGHTNESS,
        RowKind.PRESETS_FADED_CONTRAST,
        RowKind.PRESETS_FADED_THRESHOLD,
    ):
        entries = row_spec(kind).help_mode_entries or ()
        assert [key for key, _ in entries] == ["lenient", "normal", "strict"], kind
