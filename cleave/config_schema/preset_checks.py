"""Preset check settings in the user config (app-wide, not per project).

``vet_load_errors``, ``vet_too_dark``, and ``vet_whiteout`` check presets
that Populate list, Generate, and a new project's first fill pick, and swap
out the ones that fail. ``dark_level`` names how dim a preset must be for
the too-dark check to fail it, and ``dark_threshold`` the percentage of the
watched time it must be that dim. ``whiteout_threshold`` is the percentage of the
frame that must be white for the whiteout check, and ``whiteout_duration`` how
long it must stay that way. They apply to scans and picks alike. ``rates`` holds the measured
seconds per preset for each check, written after every scan so estimates
match this machine.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from cleave.config_schema.descriptors import (
    FieldDescriptor,
    ParseCtx,
    PersistCtx,
    as_mapping,
    dump_fields,
    dump_scalar,
    parse_field,
)

PRESET_CHECKS_SECTION_KEY = "preset_checks"

DarkLevel = Literal["near-black", "very-dim", "dim", "murky"]
DARK_LEVELS: tuple[DarkLevel, ...] = ("near-black", "very-dim", "dim", "murky")
"""Too dark levels, from failing the fewest presets to the most."""

WHITEOUT_THRESHOLD_MIN = 70
WHITEOUT_THRESHOLD_MAX = 95
WHITEOUT_THRESHOLD_STEP = 5
"""Whiteout share range and step, in percent of the frame."""

DARK_THRESHOLD_MIN = 50
DARK_THRESHOLD_MAX = 100
DARK_THRESHOLD_STEP = 5
"""Dark threshold range and step, in percent of the watched time."""

WHITEOUT_DURATION_MIN = 2
WHITEOUT_DURATION_MAX = 10
"""Whiteout run range, in whole seconds. The whiteout render window must hold
the skipped start plus the longest run."""

DEFAULT_VET_LOAD_ERRORS = False
DEFAULT_VET_TOO_DARK = False
DEFAULT_VET_WHITEOUT = False
DEFAULT_DARK_LEVEL: DarkLevel = "very-dim"
DEFAULT_DARK_THRESHOLD = 90
DEFAULT_WHITEOUT_THRESHOLD = 90
DEFAULT_WHITEOUT_DURATION = 5


@dataclass(frozen=True)
class PresetCheckSettings:
    vet_load_errors: bool = DEFAULT_VET_LOAD_ERRORS
    vet_too_dark: bool = DEFAULT_VET_TOO_DARK
    vet_whiteout: bool = DEFAULT_VET_WHITEOUT
    dark_level: DarkLevel = DEFAULT_DARK_LEVEL
    dark_threshold: int = DEFAULT_DARK_THRESHOLD
    whiteout_threshold: int = DEFAULT_WHITEOUT_THRESHOLD
    whiteout_duration: int = DEFAULT_WHITEOUT_DURATION
    rates: dict[str, float] = field(default_factory=dict)


def _parse_bool(raw: Any, _ctx: ParseCtx, label: str) -> bool:
    if not isinstance(raw, bool):
        raise ValueError(f"{label} must be true or false")
    return raw


def dark_level_label(level: str) -> str:
    """How a too dark level reads in the editor: ``very-dim`` as *very dim*."""
    return level.replace("-", " ")


def clamp_whiteout_threshold(value: int | float) -> int:
    return max(WHITEOUT_THRESHOLD_MIN, min(WHITEOUT_THRESHOLD_MAX, int(round(value))))


def clamp_dark_threshold(value: int | float) -> int:
    return max(DARK_THRESHOLD_MIN, min(DARK_THRESHOLD_MAX, int(round(value))))


def clamp_whiteout_duration(value: int | float) -> int:
    return max(WHITEOUT_DURATION_MIN, min(WHITEOUT_DURATION_MAX, int(round(value))))


def step_to_multiple(value: int, step: int, *, forward: bool) -> int:
    """The next multiple of *step* above or below *value*."""
    return (value // step + 1) * step if forward else (value - 1) // step * step


def _parse_dark_level(raw: Any, _ctx: ParseCtx, label: str) -> DarkLevel:
    if raw not in DARK_LEVELS:
        raise ValueError(f"{label} must be one of {', '.join(DARK_LEVELS)}")
    return raw


def _whole_in_range(
    minimum: int, maximum: int, unit: str
) -> Callable[[Any, ParseCtx, str], int]:
    def parse(raw: Any, _ctx: ParseCtx, label: str) -> int:
        if not isinstance(raw, int) or isinstance(raw, bool) or not minimum <= raw <= maximum:
            raise ValueError(f"{label} must be a whole {unit} from {minimum} to {maximum}")
        return raw

    return parse


def _parse_rates(raw: Any, _ctx: ParseCtx, label: str) -> dict[str, float]:
    if not isinstance(raw, dict):
        raise ValueError(f"{label} must be a mapping of check to seconds")
    out: dict[str, float] = {}
    for key, value in raw.items():
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
            raise ValueError(f"{label}.{key} must be a positive number")
        out[str(key)] = float(value)
    return out


def _dump_rates(value: dict[str, float], _ctx: PersistCtx) -> dict[str, float]:
    return dict(sorted(value.items()))


PRESET_CHECKS_FIELDS: tuple[FieldDescriptor, ...] = (
    FieldDescriptor("vet_load_errors", DEFAULT_VET_LOAD_ERRORS, _parse_bool, dump_scalar),
    FieldDescriptor("vet_too_dark", DEFAULT_VET_TOO_DARK, _parse_bool, dump_scalar),
    FieldDescriptor("vet_whiteout", DEFAULT_VET_WHITEOUT, _parse_bool, dump_scalar),
    FieldDescriptor("dark_level", DEFAULT_DARK_LEVEL, _parse_dark_level, dump_scalar),
    FieldDescriptor(
        "dark_threshold",
        DEFAULT_DARK_THRESHOLD,
        _whole_in_range(DARK_THRESHOLD_MIN, DARK_THRESHOLD_MAX, "percentage"),
        dump_scalar,
    ),
    FieldDescriptor(
        "whiteout_threshold",
        DEFAULT_WHITEOUT_THRESHOLD,
        _whole_in_range(WHITEOUT_THRESHOLD_MIN, WHITEOUT_THRESHOLD_MAX, "percentage"),
        dump_scalar,
    ),
    FieldDescriptor(
        "whiteout_duration",
        DEFAULT_WHITEOUT_DURATION,
        _whole_in_range(WHITEOUT_DURATION_MIN, WHITEOUT_DURATION_MAX, "number of seconds"),
        dump_scalar,
    ),
    FieldDescriptor("rates", {}, _parse_rates, _dump_rates),
)


def parse_preset_checks_section(data: dict[str, Any]) -> PresetCheckSettings:
    section = as_mapping(data.get(PRESET_CHECKS_SECTION_KEY), PRESET_CHECKS_SECTION_KEY)
    ctx = ParseCtx()
    parsed = {
        f.yaml_key: parse_field(section, f, ctx, PRESET_CHECKS_SECTION_KEY)
        for f in PRESET_CHECKS_FIELDS
    }
    return PresetCheckSettings(
        vet_load_errors=parsed["vet_load_errors"],
        vet_too_dark=parsed["vet_too_dark"],
        vet_whiteout=parsed["vet_whiteout"],
        dark_level=parsed["dark_level"],
        dark_threshold=parsed["dark_threshold"],
        whiteout_threshold=parsed["whiteout_threshold"],
        whiteout_duration=parsed["whiteout_duration"],
        rates=dict(parsed["rates"]),
    )


def dump_preset_checks_section(settings: PresetCheckSettings) -> dict[str, Any]:
    values = {
        "vet_load_errors": settings.vet_load_errors,
        "vet_too_dark": settings.vet_too_dark,
        "vet_whiteout": settings.vet_whiteout,
        "dark_level": settings.dark_level,
        "dark_threshold": settings.dark_threshold,
        "whiteout_threshold": settings.whiteout_threshold,
        "whiteout_duration": settings.whiteout_duration,
        "rates": settings.rates,
    }
    return dump_fields(PRESET_CHECKS_FIELDS, values, PersistCtx(cfg=None, session=None))
