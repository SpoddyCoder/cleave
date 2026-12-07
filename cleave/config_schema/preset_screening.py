"""Preset check settings in the user config (app-wide, not per project).

``vet_load_errors``, ``vet_compile_errors``, ``vet_shader_errors``,
``vet_missing_textures``, ``vet_too_dark``, ``vet_whiteout``, and ``vet_faded``
check presets that Populate list, Generate, and a new project's first fill pick, and swap
out the ones that fail. ``dark_level`` names how dim a preset must be for
the too-dark check to fail it, and ``dark_threshold`` the percentage of the
watched time it must be that dim. ``whiteout_threshold`` is the percentage of the
frame that must be white for the whiteout check, and ``whiteout_duration`` how
long it must stay that way. ``faded_brightness`` is how bright a frame must be
for the faded check, ``faded_contrast`` the most detail it may have relative to
its brightness, and ``faded_threshold`` the percentage of the watched time it
must be that faded. They apply to scans and picks alike. ``rates`` holds the measured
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

FADED_BRIGHTNESS_MIN = 20
FADED_BRIGHTNESS_MAX = 90
FADED_BRIGHTNESS_STEP = 5
"""Faded brightness range and step, in percent of full white (mean luma)."""

FADED_CONTRAST_MIN = 2
FADED_CONTRAST_MAX = 20
"""Faded contrast range, in whole percent: the spread of 16 px block brightness
as a percentage of the frame's mean brightness."""

FADED_THRESHOLD_MIN = 50
FADED_THRESHOLD_MAX = 100
FADED_THRESHOLD_STEP = 5
"""Faded threshold range and step, in percent of the watched time."""

DEFAULT_VET_LOAD_ERRORS = False
DEFAULT_VET_COMPILE_ERRORS = False
DEFAULT_VET_SHADER_ERRORS = False
DEFAULT_VET_MISSING_TEXTURES = False
DEFAULT_VET_TOO_DARK = False
DEFAULT_VET_WHITEOUT = False
DEFAULT_VET_FADED = False
DEFAULT_DARK_LEVEL: DarkLevel = "very-dim"
DEFAULT_DARK_THRESHOLD = 90
DEFAULT_WHITEOUT_THRESHOLD = 90
DEFAULT_WHITEOUT_DURATION = 5
DEFAULT_FADED_BRIGHTNESS = 45
DEFAULT_FADED_CONTRAST = 8
DEFAULT_FADED_THRESHOLD = 70


@dataclass(frozen=True)
class ScreeningSettings:
    vet_load_errors: bool = DEFAULT_VET_LOAD_ERRORS
    vet_compile_errors: bool = DEFAULT_VET_COMPILE_ERRORS
    vet_shader_errors: bool = DEFAULT_VET_SHADER_ERRORS
    vet_missing_textures: bool = DEFAULT_VET_MISSING_TEXTURES
    vet_too_dark: bool = DEFAULT_VET_TOO_DARK
    vet_whiteout: bool = DEFAULT_VET_WHITEOUT
    vet_faded: bool = DEFAULT_VET_FADED
    dark_level: DarkLevel = DEFAULT_DARK_LEVEL
    dark_threshold: int = DEFAULT_DARK_THRESHOLD
    whiteout_threshold: int = DEFAULT_WHITEOUT_THRESHOLD
    whiteout_duration: int = DEFAULT_WHITEOUT_DURATION
    faded_brightness: int = DEFAULT_FADED_BRIGHTNESS
    faded_contrast: int = DEFAULT_FADED_CONTRAST
    faded_threshold: int = DEFAULT_FADED_THRESHOLD
    rates: dict[str, float] = field(default_factory=dict)


SCREENING_DIAL_FIELDS: tuple[str, ...] = (
    "dark_level",
    "dark_threshold",
    "whiteout_threshold",
    "whiteout_duration",
    "faded_brightness",
    "faded_contrast",
    "faded_threshold",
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


def clamp_faded_brightness(value: int | float) -> int:
    return max(FADED_BRIGHTNESS_MIN, min(FADED_BRIGHTNESS_MAX, int(round(value))))


def clamp_faded_contrast(value: int | float) -> int:
    return max(FADED_CONTRAST_MIN, min(FADED_CONTRAST_MAX, int(round(value))))


def clamp_faded_threshold(value: int | float) -> int:
    return max(FADED_THRESHOLD_MIN, min(FADED_THRESHOLD_MAX, int(round(value))))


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
    FieldDescriptor(
        "vet_compile_errors", DEFAULT_VET_COMPILE_ERRORS, _parse_bool, dump_scalar
    ),
    FieldDescriptor(
        "vet_shader_errors", DEFAULT_VET_SHADER_ERRORS, _parse_bool, dump_scalar
    ),
    FieldDescriptor(
        "vet_missing_textures", DEFAULT_VET_MISSING_TEXTURES, _parse_bool, dump_scalar
    ),
    FieldDescriptor("vet_too_dark", DEFAULT_VET_TOO_DARK, _parse_bool, dump_scalar),
    FieldDescriptor("vet_whiteout", DEFAULT_VET_WHITEOUT, _parse_bool, dump_scalar),
    FieldDescriptor("vet_faded", DEFAULT_VET_FADED, _parse_bool, dump_scalar),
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
        "faded_brightness",
        DEFAULT_FADED_BRIGHTNESS,
        _whole_in_range(FADED_BRIGHTNESS_MIN, FADED_BRIGHTNESS_MAX, "percentage"),
        dump_scalar,
    ),
    FieldDescriptor(
        "faded_contrast",
        DEFAULT_FADED_CONTRAST,
        _whole_in_range(FADED_CONTRAST_MIN, FADED_CONTRAST_MAX, "percentage"),
        dump_scalar,
    ),
    FieldDescriptor(
        "faded_threshold",
        DEFAULT_FADED_THRESHOLD,
        _whole_in_range(FADED_THRESHOLD_MIN, FADED_THRESHOLD_MAX, "percentage"),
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
        vet_compile_errors=parsed["vet_compile_errors"],
        vet_shader_errors=parsed["vet_shader_errors"],
        vet_missing_textures=parsed["vet_missing_textures"],
        vet_too_dark=parsed["vet_too_dark"],
        vet_whiteout=parsed["vet_whiteout"],
        vet_faded=parsed["vet_faded"],
        dark_level=parsed["dark_level"],
        dark_threshold=parsed["dark_threshold"],
        whiteout_threshold=parsed["whiteout_threshold"],
        whiteout_duration=parsed["whiteout_duration"],
        faded_brightness=parsed["faded_brightness"],
        faded_contrast=parsed["faded_contrast"],
        faded_threshold=parsed["faded_threshold"],
        rates=dict(parsed["rates"]),
    )


def dump_screening_section(settings: ScreeningSettings) -> dict[str, Any]:
    values = {
        "vet_load_errors": settings.vet_load_errors,
        "vet_compile_errors": settings.vet_compile_errors,
        "vet_shader_errors": settings.vet_shader_errors,
        "vet_missing_textures": settings.vet_missing_textures,
        "vet_too_dark": settings.vet_too_dark,
        "vet_whiteout": settings.vet_whiteout,
        "vet_faded": settings.vet_faded,
        "dark_level": settings.dark_level,
        "dark_threshold": settings.dark_threshold,
        "whiteout_threshold": settings.whiteout_threshold,
        "whiteout_duration": settings.whiteout_duration,
        "faded_brightness": settings.faded_brightness,
        "faded_contrast": settings.faded_contrast,
        "faded_threshold": settings.faded_threshold,
        "rates": settings.rates,
    }
    return dump_fields(SCREENING_FIELDS, values, PersistCtx(cfg=None, session=None))
