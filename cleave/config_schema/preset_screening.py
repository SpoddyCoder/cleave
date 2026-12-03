"""Preset check settings in the user config (app-wide, not per project).

``vet_load_errors``, ``vet_too_dark``, ``vet_whiteout``, and ``vet_flat`` check presets
that Populate list, Generate, and a new project's first fill pick, and swap
out the ones that fail. ``dark_level`` names how dim a preset must be for
the too-dark check to fail it, and ``dark_threshold`` the percentage of the
watched time it must be that dim. ``whiteout_threshold`` is the percentage of the
frame that must be white for the whiteout check, and ``whiteout_duration`` how
long it must stay that way. ``flat_brightness`` is how bright a frame must be
for the flat check, ``flat_contrast`` the most detail it may have relative to
its brightness, and ``flat_threshold`` the percentage of the watched time it
must be that flat. They apply to scans and picks alike. ``rates`` holds the measured
seconds per preset for each check, written after every scan so estimates
match this machine.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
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

SCREENING_SECTION_KEY = "preset_screening"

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

FLAT_BRIGHTNESS_MIN = 20
FLAT_BRIGHTNESS_MAX = 90
FLAT_BRIGHTNESS_STEP = 5
"""Flat brightness range and step, in percent of full white (mean luma)."""

FLAT_CONTRAST_MIN = 2
FLAT_CONTRAST_MAX = 20
"""Flat contrast range, in whole percent: the spread of 16 px block brightness
as a percentage of the frame's mean brightness."""

FLAT_THRESHOLD_MIN = 50
FLAT_THRESHOLD_MAX = 100
FLAT_THRESHOLD_STEP = 5
"""Flat threshold range and step, in percent of the watched time."""

DEFAULT_VET_LOAD_ERRORS = False
DEFAULT_VET_TOO_DARK = False
DEFAULT_VET_WHITEOUT = False
DEFAULT_VET_FLAT = False
DEFAULT_DARK_LEVEL: DarkLevel = "very-dim"
DEFAULT_DARK_THRESHOLD = 90
DEFAULT_WHITEOUT_THRESHOLD = 90
DEFAULT_WHITEOUT_DURATION = 5
DEFAULT_FLAT_BRIGHTNESS = 45
DEFAULT_FLAT_CONTRAST = 8
DEFAULT_FLAT_THRESHOLD = 70


@dataclass(frozen=True)
class ScreeningSettings:
    vet_load_errors: bool = DEFAULT_VET_LOAD_ERRORS
    vet_too_dark: bool = DEFAULT_VET_TOO_DARK
    vet_whiteout: bool = DEFAULT_VET_WHITEOUT
    vet_flat: bool = DEFAULT_VET_FLAT
    dark_level: DarkLevel = DEFAULT_DARK_LEVEL
    dark_threshold: int = DEFAULT_DARK_THRESHOLD
    whiteout_threshold: int = DEFAULT_WHITEOUT_THRESHOLD
    whiteout_duration: int = DEFAULT_WHITEOUT_DURATION
    flat_brightness: int = DEFAULT_FLAT_BRIGHTNESS
    flat_contrast: int = DEFAULT_FLAT_CONTRAST
    flat_threshold: int = DEFAULT_FLAT_THRESHOLD
    rates: dict[str, float] = field(default_factory=dict)


SCREENING_DIAL_FIELDS: tuple[str, ...] = (
    "dark_level",
    "dark_threshold",
    "whiteout_threshold",
    "whiteout_duration",
    "flat_brightness",
    "flat_contrast",
    "flat_threshold",
)
"""The settings that say what each render test counts as a problem (not the
Screen as you go switches or the learned rates)."""


def with_default_dials(settings: ScreeningSettings) -> ScreeningSettings:
    """*settings* with every test setting back at its default."""
    defaults = ScreeningSettings()
    return replace(
        settings, **{name: getattr(defaults, name) for name in SCREENING_DIAL_FIELDS}
    )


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


def clamp_flat_brightness(value: int | float) -> int:
    return max(FLAT_BRIGHTNESS_MIN, min(FLAT_BRIGHTNESS_MAX, int(round(value))))


def clamp_flat_contrast(value: int | float) -> int:
    return max(FLAT_CONTRAST_MIN, min(FLAT_CONTRAST_MAX, int(round(value))))


def clamp_flat_threshold(value: int | float) -> int:
    return max(FLAT_THRESHOLD_MIN, min(FLAT_THRESHOLD_MAX, int(round(value))))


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


SCREENING_FIELDS: tuple[FieldDescriptor, ...] = (
    FieldDescriptor("vet_load_errors", DEFAULT_VET_LOAD_ERRORS, _parse_bool, dump_scalar),
    FieldDescriptor("vet_too_dark", DEFAULT_VET_TOO_DARK, _parse_bool, dump_scalar),
    FieldDescriptor("vet_whiteout", DEFAULT_VET_WHITEOUT, _parse_bool, dump_scalar),
    FieldDescriptor("vet_flat", DEFAULT_VET_FLAT, _parse_bool, dump_scalar),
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
    FieldDescriptor(
        "flat_brightness",
        DEFAULT_FLAT_BRIGHTNESS,
        _whole_in_range(FLAT_BRIGHTNESS_MIN, FLAT_BRIGHTNESS_MAX, "percentage"),
        dump_scalar,
    ),
    FieldDescriptor(
        "flat_contrast",
        DEFAULT_FLAT_CONTRAST,
        _whole_in_range(FLAT_CONTRAST_MIN, FLAT_CONTRAST_MAX, "percentage"),
        dump_scalar,
    ),
    FieldDescriptor(
        "flat_threshold",
        DEFAULT_FLAT_THRESHOLD,
        _whole_in_range(FLAT_THRESHOLD_MIN, FLAT_THRESHOLD_MAX, "percentage"),
        dump_scalar,
    ),
    FieldDescriptor("rates", {}, _parse_rates, _dump_rates),
)


def parse_screening_section(data: dict[str, Any]) -> ScreeningSettings:
    section = as_mapping(data.get(SCREENING_SECTION_KEY), SCREENING_SECTION_KEY)
    ctx = ParseCtx()
    parsed = {
        f.yaml_key: parse_field(section, f, ctx, SCREENING_SECTION_KEY)
        for f in SCREENING_FIELDS
    }
    return ScreeningSettings(
        vet_load_errors=parsed["vet_load_errors"],
        vet_too_dark=parsed["vet_too_dark"],
        vet_whiteout=parsed["vet_whiteout"],
        vet_flat=parsed["vet_flat"],
        dark_level=parsed["dark_level"],
        dark_threshold=parsed["dark_threshold"],
        whiteout_threshold=parsed["whiteout_threshold"],
        whiteout_duration=parsed["whiteout_duration"],
        flat_brightness=parsed["flat_brightness"],
        flat_contrast=parsed["flat_contrast"],
        flat_threshold=parsed["flat_threshold"],
        rates=dict(parsed["rates"]),
    )


def dump_screening_section(settings: ScreeningSettings) -> dict[str, Any]:
    values = {
        "vet_load_errors": settings.vet_load_errors,
        "vet_too_dark": settings.vet_too_dark,
        "vet_whiteout": settings.vet_whiteout,
        "vet_flat": settings.vet_flat,
        "dark_level": settings.dark_level,
        "dark_threshold": settings.dark_threshold,
        "whiteout_threshold": settings.whiteout_threshold,
        "whiteout_duration": settings.whiteout_duration,
        "flat_brightness": settings.flat_brightness,
        "flat_contrast": settings.flat_contrast,
        "flat_threshold": settings.flat_threshold,
        "rates": settings.rates,
    }
    return dump_fields(SCREENING_FIELDS, values, PersistCtx(cfg=None, session=None))
