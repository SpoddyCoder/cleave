"""Typing a number into an inspector stepper row.

A row with a ``NumericEntry`` shows the sideways-drag pointer and opens a
text field on double-click or Enter. The field accepts the number with or
without its unit (``45``, ``45s``, ``45 %``). Seconds also take ``M:SS``.
Text that is not a number in range stays open with an error until it is
fixed or Esc cancels it.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from cleave.song_markers import format_marker_time
from cleave.viz.transport_controls import parse_clock_text

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls
    from cleave.viz.row_kinds import RowDescriptor

Limits = tuple[float | None, float | None]

_FRACTION_TEXT = {0.25: "1/4", 0.5: "1/2"}


@dataclass(frozen=True)
class NumericEntry:
    """How a stepper row reads, writes, and bounds its value as a number.

    ``read`` and ``write`` work in the units the row shows (percent for a
    0-1 level shown as a percentage). ``decimals`` is how finely the value
    is kept; 0 takes whole numbers only. ``limits`` replaces the fixed
    range when it depends on other values. ``allowed`` lists the only
    values the row can hold. ``clock`` fills the field as ``MM:SS.cc``.
    ``unit_for`` replaces ``unit`` when the unit is itself a setting.
    """

    read: Callable[[TuningControls, RowDescriptor], float]
    write: Callable[[TuningControls, RowDescriptor, float], None]
    minimum: float | None = None
    maximum: float | None = None
    decimals: int = 0
    unit: str = ""
    clock: bool = False
    limits: Callable[[TuningControls, RowDescriptor], Limits] | None = None
    # Whether it sets several numbers that differ. ``read`` is one of theirs.
    mixed: Callable[[TuningControls, RowDescriptor], bool] = lambda _c, _d: False
    allowed: Callable[[TuningControls, RowDescriptor], tuple[float, ...]] | None = None
    unit_for: Callable[[TuningControls, RowDescriptor], str] | None = None

    def range(self, controls: TuningControls, desc: RowDescriptor) -> Limits:
        if self.limits is not None:
            return self.limits(controls, desc)
        return self.minimum, self.maximum

    def unit_text(self, controls: TuningControls, desc: RowDescriptor) -> str:
        if self.unit_for is not None:
            return self.unit_for(controls, desc)
        return self.unit


def format_entry_number(value: float, decimals: int) -> str:
    """*value* as the field starts or an error names it: *decimals* places at
    most, without trailing zeros."""
    if decimals <= 0 or float(round(value, decimals)).is_integer():
        return str(int(round(value)))
    return f"{value:.{decimals}f}".rstrip("0").rstrip(".")


def _allowed_label(value: float) -> str:
    return _FRACTION_TEXT.get(value, f"{value:g}")


def _strip_unit(text: str, unit: str) -> str:
    """*text* without a trailing *unit*, or its singular (``beat`` for ``beats``)."""
    text = text.strip()
    forms = [unit]
    if len(unit) > 1 and unit.endswith("s"):
        forms.append(unit[:-1])
    for form in forms:
        if form and text.lower().endswith(form.lower()):
            return text[: -len(form)].strip()
    return text


def parse_entry_number(text: str, unit: str = "") -> float | None:
    """A finite number from *text*, with or without *unit*.

    Accepts a leading ``+``, a fraction such as ``1/2``, and for seconds
    ``M:SS``. None when the text is not a number.
    """
    body = _strip_unit(text, unit)
    if not body:
        return None
    if unit == "s" and ":" in body:
        return parse_clock_text(body)
    if "/" in body:
        top, _, bottom = body.partition("/")
        numerator = parse_entry_number(top)
        denominator = parse_entry_number(bottom)
        if numerator is None or not denominator:
            return None
        return numerator / denominator
    try:
        value = float(body)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def entry_error(
    text: str,
    entry: NumericEntry,
    limits: Limits,
    allowed: tuple[float, ...] | None = None,
    unit: str | None = None,
) -> str | None:
    """Why *text* cannot be the row's value, or None when it can."""
    unit = entry.unit if unit is None else unit
    value = parse_entry_number(text, unit)
    if allowed is not None:
        if value is not None and any(math.isclose(value, a) for a in allowed):
            return None
        listed = ", ".join(_allowed_label(a) for a in allowed)
        return f"Enter one of {listed} {unit}".rstrip()
    low, high = limits
    if value is None:
        return _range_message(low, high, entry, unit)
    if entry.decimals <= 0 and not float(value).is_integer():
        return "Enter a whole number"
    value = round(value, max(0, entry.decimals))
    if (low is not None and value < low - 1e-9) or (
        high is not None and value > high + 1e-9
    ):
        return _range_message(low, high, entry, unit)
    return None


def _range_message(
    low: float | None, high: float | None, entry: NumericEntry, unit: str
) -> str:
    if entry.clock:
        if low is not None and high is not None:
            return (
                f"Enter a time from {format_marker_time(low)} "
                f"to {format_marker_time(high)}"
            )
        return "Enter a time as M:SS or seconds"
    sep = " " if unit == "ms" else ""
    if low is not None and high is not None:
        return (
            f"Enter a number from {format_entry_number(low, entry.decimals)}{sep}{unit} "
            f"to {format_entry_number(high, entry.decimals)}{sep}{unit}"
        )
    if low is not None:
        return f"Enter {format_entry_number(low, entry.decimals)}{sep}{unit} or more"
    if high is not None:
        return f"Enter {format_entry_number(high, entry.decimals)}{sep}{unit} or less"
    return "Enter a number"


def begin_numeric_entry(
    controls: TuningControls, desc: RowDescriptor, entry: NumericEntry
) -> None:
    """Open the row's text field, filled with its current value."""
    limits = entry.range(controls, desc)
    unit = entry.unit_text(controls, desc)
    allowed = None if entry.allowed is None else entry.allowed(controls, desc)
    current = entry.read(controls, desc)
    if entry.clock:
        initial = format_marker_time(current)
    elif allowed is not None:
        initial = _allowed_label(current)
    else:
        initial = format_entry_number(current, entry.decimals)

    def commit(text: str) -> None:
        value = parse_entry_number(text, unit)
        if value is None:
            return
        entry.write(controls, desc, round(value, max(0, entry.decimals)))

    controls.inline_edit.begin_text(
        desc,
        initial,
        commit,
        validate=lambda text: entry_error(text, entry, limits, allowed, unit),
        mixed=entry.mixed(controls, desc),
    )
