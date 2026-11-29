"""Typing a value into a number stepper row."""

from __future__ import annotations

import pygame
import pytest

from cleave.viz.numeric_entry import (
    NumericEntry,
    begin_numeric_entry,
    entry_error,
    format_entry_number,
    parse_entry_number,
)
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import ROW_SPECS, row_spec
from tests.support.viz import keydown, make_controls, press_layer_row

_OPACITY = RowDescriptor(RowKind.TRACK_OPACITY, slot="layer_1")


def _entry(**kwargs) -> NumericEntry:
    return NumericEntry(read=lambda _c, _d: 0.0, write=lambda _c, _d, _v: None, **kwargs)


def _type(controls, text: str) -> None:
    """Clear the open field and type *text*."""
    edit = controls.inline_edit
    view = edit.text_view()
    assert view is not None
    for _ in view.draft:
        edit.handle_keydown(keydown(pygame.K_BACKSPACE))
    edit.handle_text_input(text)


@pytest.mark.parametrize(
    ("text", "unit", "value"),
    [
        ("45", "%", 45.0),
        ("45%", "%", 45.0),
        (" 45 % ", "%", 45.0),
        ("+20 ms", "ms", 20.0),
        ("-30ms", "ms", -30.0),
        ("1:30", "s", 90.0),
        ("01:02.50", "s", 62.5),
        ("2.5s", "s", 2.5),
        ("1/2", "beats", 0.5),
        ("1 beat", "beats", 1.0),
        ("3.0:1", ":1", 3.0),
    ],
)
def test_parse_accepts_number_with_or_without_unit(
    text: str, unit: str, value: float
) -> None:
    assert parse_entry_number(text, unit) == pytest.approx(value)


@pytest.mark.parametrize("text", ["", "abc", "nan", "inf", "1/0", "5px", "1:75"])
def test_parse_rejects_non_numbers(text: str) -> None:
    assert parse_entry_number(text, "s") is None


def test_error_names_the_range_with_its_unit() -> None:
    entry = _entry(minimum=0, maximum=100, unit="%")
    assert entry_error("50", entry, (0, 100)) is None
    assert entry_error("101", entry, (0, 100)) == "Enter a number from 0% to 100%"
    assert entry_error("x", entry, (0, 100)) == "Enter a number from 0% to 100%"


def test_whole_number_rows_reject_fractions() -> None:
    entry = _entry(minimum=0, maximum=100, unit="%")
    assert entry_error("12.5", entry, (0, 100)) == "Enter a whole number"


def test_open_ended_range_reads_or_more() -> None:
    entry = _entry(minimum=1, unit="px")
    assert entry_error("0", entry, (1, None)) == "Enter 1px or more"


def test_allowed_values_list_the_choices() -> None:
    entry = _entry(decimals=2)
    allowed = (0.0, 0.25, 0.5, 1.0)
    assert entry_error("1/4", entry, (None, None), allowed, "beats") is None
    assert (
        entry_error("0.3", entry, (None, None), allowed, "beats")
        == "Enter one of 0, 1/4, 1/2, 1 beats"
    )


def test_format_drops_trailing_zeros() -> None:
    assert format_entry_number(1.5, 2) == "1.5"
    assert format_entry_number(2.0, 1) == "2"
    assert format_entry_number(0.65, 2) == "0.65"


def test_every_number_stepper_has_an_entry() -> None:
    missing = [
        kind
        for kind, spec in ROW_SPECS.items()
        if spec.affordance is RowAffordance.VALUE_STEP
        and spec.choice is None
        and spec.apply_horizontal is not None
        and spec.numeric is None
        and kind is not RowKind.TIMELINE_CLIP_PRESET
    ]
    assert missing == []


def test_enter_opens_field_with_current_value_and_commits() -> None:
    controls = make_controls()
    press_layer_row(controls, _OPACITY, keydown(pygame.K_RETURN))
    view = controls.inline_edit.text_view()
    assert controls.inline_edit.text_target == _OPACITY
    assert view is not None and view.draft == "50"
    _type(controls, "75%")
    controls.inline_edit.handle_keydown(keydown(pygame.K_RETURN))
    assert not controls.inline_edit.active
    assert controls.session.layers["layer_1"].opacity_pct == 75


def test_out_of_range_entry_stays_open_with_an_error() -> None:
    controls = make_controls()
    press_layer_row(controls, _OPACITY, keydown(pygame.K_RETURN))
    _type(controls, "150")
    controls.inline_edit.handle_keydown(keydown(pygame.K_RETURN))
    view = controls.inline_edit.text_view()
    assert view is not None and view.error == "Enter a number from 0% to 100%"
    assert controls.session.layers["layer_1"].opacity_pct == 50
    controls.inline_edit.handle_keydown(keydown(pygame.K_ESCAPE))
    assert controls.session.layers["layer_1"].opacity_pct == 50


def test_seconds_row_takes_minutes_and_seconds() -> None:
    controls = make_controls()
    desc = RowDescriptor(RowKind.TRACK_PRESET_DURATION, slot="layer_1")
    entry = row_spec(desc.kind).numeric
    assert entry is not None
    begin_numeric_entry(controls, desc, entry)
    _type(controls, "1:30")
    controls.inline_edit.handle_keydown(keydown(pygame.K_RETURN))
    assert controls.session.layers["layer_1"].preset_duration == 90.0


def test_limiter_threshold_enters_as_percent() -> None:
    controls = make_controls()
    desc = RowDescriptor(RowKind.POST_FX_LIMITER_THRESHOLD)
    entry = row_spec(desc.kind).numeric
    assert entry is not None
    begin_numeric_entry(controls, desc, entry)
    _type(controls, "80")
    controls.inline_edit.handle_keydown(keydown(pygame.K_RETURN))
    assert controls.session.post_fx.limiter.threshold == pytest.approx(0.80)
